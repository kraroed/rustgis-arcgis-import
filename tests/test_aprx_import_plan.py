import unittest

from arcgis_import.aprx_import_plan import build_import_plan


class AprxImportPlanTests(unittest.TestCase):
    def graph(self):
        return {
            "data_sources": [
                {
                    "workspace_factory": "FileGDB",
                    "workspace_status": "inside_package",
                    "resolved_workspace_relative": "data.gdb",
                    "dataset": "Roads",
                    "dataset_type": "esriDTFeatureClass",
                    "feature_dataset": None,
                },
                {
                    "workspace_factory": "FileGDB",
                    "workspace_status": "inside_package",
                    "resolved_workspace_relative": "data.gdb",
                    "dataset": "Inspections",
                    "dataset_type": "esriDTTable",
                    "feature_dataset": None,
                },
            ],
            "map_layer_references": [
                {
                    "map_part": "maps/main.json",
                    "map_object_path": "$",
                    "map_name": "Main Map",
                    "map_reachable": True,
                    "layer_name": "Roads",
                    "layer_type": "CIMFeatureLayer",
                    "layer_order_path": [0],
                    "layer_depth": 0,
                    "reference_status": "resolved",
                    "data_source_indexes": [0],
                },
                {
                    "map_part": "maps/main.json",
                    "map_object_path": "$",
                    "map_name": "Main Map",
                    "map_reachable": True,
                    "layer_name": "Missing",
                    "layer_type": "CIMFeatureLayer",
                    "layer_order_path": [1],
                    "layer_depth": 0,
                    "reference_status": "resolved",
                    "data_source_indexes": [0],
                },
            ],
            "map_table_references": [
                {
                    "map_part": "maps/main.json",
                    "map_object_path": "$",
                    "map_name": "Main Map",
                    "map_reachable": True,
                    "table_name": "Inspections",
                    "table_order": 0,
                    "reference_status": "resolved",
                    "data_source_indexes": [1],
                }
            ],
        }

    def test_exact_catalog_matches_create_append_only_plan(self):
        plan = build_import_plan(self.graph(), {"data.gdb": ["Roads", "Inspections"]})
        self.assertEqual(plan["status"], "ready")
        self.assertEqual(plan["strategy"], "append_only")
        self.assertTrue(plan["requires_user_confirmation_before_execution"])
        self.assertFalse(plan["modifies_existing_project_during_planning"])
        self.assertEqual(plan["counts"]["layers_add_layer"], 2)
        self.assertEqual(plan["counts"]["tables_defer_table_import"], 1)
        self.assertEqual(plan["maps"][0]["tables"][0]["action"], "defer_table_import")
        self.assertTrue(any(
            item["resource_type"] == "standalone_table"
            and item["classification"] == "deferred"
            for item in plan["deferred_resources"]
        ))
        self.assertEqual(
            plan["maps"][0]["tables"][0]["deferred_reason"],
            "native_table_add_semantics_not_verified",
        )
        self.assertEqual(plan["maps"][0]["layers"][0]["order_path"], [0])

    def test_missing_catalog_entry_is_skipped_not_guessed(self):
        plan = build_import_plan(self.graph(), {"data.gdb": ["Parcels"]})
        self.assertEqual(plan["status"], "partial")
        self.assertEqual(plan["counts"]["layers_skip_unverified_source"], 2)
        self.assertEqual(plan["counts"]["tables_skip_unverified_source"], 1)

    def test_truncated_catalog_never_marks_a_match(self):
        plan = build_import_plan(
            self.graph(),
            {"data.gdb": {"layers": ["Roads", "Inspections"], "leftOut": 3}},
        )
        self.assertEqual(plan["status"], "partial")
        self.assertEqual(plan["counts"]["data_sources_unverified"], 2)

    def test_duplicate_catalog_names_are_ambiguous(self):
        plan = build_import_plan(
            self.graph(), {"data.gdb": ["Roads", "roads", "Inspections"]}
        )
        self.assertEqual(plan["counts"]["data_sources_ambiguous"], 1)
        self.assertEqual(plan["counts"]["layers_skip_unverified_source"], 2)

    def test_feature_dataset_requires_qualified_catalog_name(self):
        graph = self.graph()
        graph["data_sources"][0]["feature_dataset"] = "Transportation"
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        self.assertEqual(plan["counts"]["data_sources_matched"], 2)
        self.assertEqual(
            plan["counts"]["data_sources_feature_dataset_parent_unverified"], 1
        )
        plan = build_import_plan(
            graph, {"data.gdb": ["Transportation/Roads", "Inspections"]}
        )
        self.assertEqual(plan["counts"]["data_sources_matched"], 2)
        self.assertNotIn(
            "data_sources_feature_dataset_parent_unverified", plan["counts"]
        )

    def test_unresolved_reference_and_ambiguous_connections_are_skipped(self):
        graph = self.graph()
        graph["map_layer_references"][0]["reference_status"] = "missing"
        graph["map_layer_references"][1]["data_source_indexes"] = [0, 1]
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        self.assertEqual(plan["counts"]["layers_skip_unresolved_reference"], 1)
        self.assertEqual(plan["counts"]["layers_skip_unverified_source"], 1)

    def test_unreachable_map_resources_are_never_scheduled(self):
        graph = self.graph()
        for ref in graph["map_layer_references"]:
            ref["map_reachable"] = False
        for ref in graph["map_table_references"]:
            ref["map_reachable"] = False
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        self.assertEqual(plan["maps"][0]["action"], "skip_unreachable_map")
        self.assertTrue(all(
            item["action"] == "skip_unreachable_map"
            for item in plan["maps"][0]["layers"] + plan["maps"][0]["tables"]
        ))
        self.assertNotIn("layers_add_layer", plan["counts"])
        self.assertNotIn("tables_add_table", plan["counts"])

    def test_each_map_has_stable_non_atomic_transaction_identity(self):
        graph = self.graph()
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        transaction = plan["maps"][0]["transaction"]
        self.assertEqual(
            transaction["transaction_key"],
            "aprx-map:maps/main.json::$",
        )
        self.assertEqual(transaction["scope"], "single_map")
        self.assertEqual(transaction["commit_state"], "not_started")
        self.assertFalse(transaction["atomic"])

    def test_empty_reachable_map_is_preserved(self):
        plan = build_import_plan({
            "nodes": [{
                "type": "CIMMap",
                "part_path": "maps/empty.json",
                "object_path": "$",
                "name": "Empty Map",
            }],
            "reachable_parts": ["maps/empty.json"],
            "data_sources": [],
            "map_layer_references": [],
            "map_table_references": [],
        })
        self.assertEqual(plan["status"], "ready")
        self.assertEqual(plan["counts"]["maps_total"], 1)
        self.assertEqual(plan["maps"][0]["layers"], [])

    def test_nested_parent_relationship_is_preserved(self):
        graph = self.graph()
        graph["map_layer_references"] = [
            {
                "map_part": "maps/main.json",
                "map_object_path": "$",
                "map_name": "Main Map",
                "map_reachable": True,
                "layer_name": "Group",
                "layer_type": "CIMGroupLayer",
                "layer_order_path": [0],
                "layer_part": "layers/group.json",
                "layer_object_path": "$/groupLayerDefinition",
                "layer_depth": 0,
                "reference_status": "resolved",
                "data_source_indexes": [],
            },
            {
                "map_part": "maps/main.json",
                "map_object_path": "$",
                "map_name": "Main Map",
                "map_reachable": True,
                "layer_name": "Roads",
                "layer_type": "CIMFeatureLayer",
                "layer_part": "layers/roads.json",
                "layer_object_path": "$/featureLayerDefinition",
                "layer_order_path": [0, 2],
                "layer_depth": 1,
                "parent_layer_part": "layers/group.json",
                "parent_layer_object_path": "$/groupLayerDefinition",
                "reference_status": "resolved",
                "data_source_indexes": [0],
            },
        ]
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        group, child = plan["maps"][0]["layers"]
        self.assertEqual(group["action"], "create_group")
        self.assertEqual(group["source"]["status"], "not_required")
        self.assertEqual(plan["counts"]["groups_create_group"], 1)
        self.assertEqual(plan["counts"]["layers_add_layer"], 1)
        self.assertEqual(child["order_path"], [0, 2])
        self.assertEqual(child["parent_name"], "Group")
        self.assertEqual(group["node_key"], "layers/group.json::$/groupLayerDefinition")
        self.assertEqual(child["parent_key"], group["node_key"])


    def test_duplicate_group_names_keep_distinct_parent_identity(self):
        graph = self.graph()
        graph["map_layer_references"] = []
        for order, part in enumerate(("layers/group-a.json", "layers/group-b.json")):
            graph["map_layer_references"].append({
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": "Group", "layer_type": "CIMGroupLayer",
                "layer_part": part, "layer_object_path": "$/groupLayerDefinition",
                "layer_order_path": [order], "layer_depth": 0,
                "reference_status": "resolved", "data_source_indexes": [],
            })
            graph["map_layer_references"].append({
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": "Roads", "layer_type": "CIMFeatureLayer",
                "layer_part": f"layers/roads-{order}.json",
                "layer_object_path": "$/featureLayerDefinition",
                "layer_order_path": [order, 0], "layer_depth": 1,
                "parent_layer_part": part,
                "parent_layer_object_path": "$/groupLayerDefinition",
                "reference_status": "resolved", "data_source_indexes": [0],
            })
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        groups = [item for item in plan["maps"][0]["layers"] if item["action"] == "create_group"]
        children = [item for item in plan["maps"][0]["layers"] if item["name"] == "Roads"]
        self.assertEqual([item["name"] for item in groups], ["Group", "Group"])
        self.assertEqual(children[0]["parent_name"], children[1]["parent_name"])
        self.assertNotEqual(children[0]["parent_key"], children[1]["parent_key"])
        self.assertEqual(
            {item["parent_key"] for item in children},
            {item["node_key"] for item in groups},
        )

    def test_external_workspace_is_not_matched_by_dataset_name(self):
        graph = self.graph()
        graph["data_sources"][0]["workspace_status"] = "external"
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        self.assertEqual(plan["counts"]["data_sources_unverified"], 1)
        self.assertEqual(plan["counts"]["layers_skip_unverified_source"], 2)


if __name__ == "__main__":
    unittest.main()
