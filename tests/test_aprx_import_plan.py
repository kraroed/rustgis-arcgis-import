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

    def test_plan_rejects_empty_and_malformed_order_paths(self):
        for path in ([], [True], [0, "1"]):
            with self.subTest(path=path):
                graph = self.graph()
                graph["map_layer_references"][0]["layer_order_path"] = path
                with self.assertRaisesRegex(ValueError, "missing or malformed sibling order path"):
                    build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})

    def test_plan_rejects_duplicate_sibling_order_paths(self):
        graph = self.graph()
        graph["map_layer_references"][1]["layer_order_path"] = [0]
        with self.assertRaisesRegex(ValueError, "order paths must be unique"):
            build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})

    def test_plan_rejects_parent_inconsistent_order_paths(self):
        graph = self.graph()
        graph["map_layer_references"] = [
            {
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": "Group", "layer_type": "CIMGroupLayer",
                "layer_part": "layers/group.json", "layer_object_path": "$/group",
                "layer_order_path": [0], "layer_depth": 0,
                "reference_status": "resolved", "data_source_indexes": [],
            },
            {
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": "Roads", "layer_type": "CIMFeatureLayer",
                "layer_part": "layers/roads.json", "layer_object_path": "$/layer",
                "layer_order_path": [1, 0], "layer_depth": 1,
                "parent_layer_part": "layers/group.json",
                "parent_layer_object_path": "$/group",
                "reference_status": "resolved", "data_source_indexes": [0],
            },
        ]
        with self.assertRaisesRegex(ValueError, "does not match its parent group"):
            build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})

    def test_plan_enforces_eight_group_levels_and_accepts_the_boundary(self):
        def group_graph(levels):
            graph = self.graph()
            refs = []
            parent_part = None
            parent_object = None
            path = []
            for depth in range(levels):
                part = f"layers/group-{depth}.json"
                path = [*path, 0]
                refs.append({
                    "map_part": "maps/main.json", "map_object_path": "$",
                    "map_name": "Main Map", "map_reachable": True,
                    "layer_name": f"Group {depth}", "layer_type": "CIMGroupLayer",
                    "layer_part": part, "layer_object_path": "$/group",
                    "layer_order_path": path, "layer_depth": depth,
                    "parent_layer_part": parent_part,
                    "parent_layer_object_path": parent_object,
                    "reference_status": "resolved", "data_source_indexes": [],
                })
                parent_part, parent_object = part, "$/group"
            graph["map_layer_references"] = refs
            graph["map_table_references"] = []
            return graph

        boundary = build_import_plan(group_graph(8))
        self.assertEqual(boundary["counts"]["groups_create_group"], 8)
        with self.assertRaisesRegex(ValueError, "maximum group depth of 8"):
            build_import_plan(group_graph(9))

    def test_multiple_empty_groups_at_root_and_nested_levels_are_preserved(self):
        graph = self.graph()
        specs = [
            ("root-empty-a", "Root Empty A", [0], None),
            ("root-empty-b", "Root Empty B", [1], None),
            ("container", "Container", [2], None),
            ("nested-empty-a", "Nested Empty A", [2, 0], "container"),
            ("nested-empty-b", "Nested Empty B", [2, 1], "container"),
        ]
        by_key = {}
        refs = []
        for key, name, path, parent in specs:
            parent_ref = by_key.get(parent)
            part = f"layers/{key}.json"
            refs.append({
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": name, "layer_type": "CIMGroupLayer",
                "layer_part": part, "layer_object_path": "$/group",
                "layer_order_path": path, "layer_depth": len(path) - 1,
                "parent_layer_part": parent_ref[0] if parent_ref else None,
                "parent_layer_object_path": parent_ref[1] if parent_ref else None,
                "reference_status": "resolved", "data_source_indexes": [],
            })
            by_key[key] = (part, "$/group")
        graph["map_layer_references"] = refs
        graph["map_table_references"] = []
        plan = build_import_plan(graph)
        self.assertEqual(plan["counts"]["groups_create_group"], 5)
        self.assertEqual(
            {item["name"] for item in plan["maps"][0]["layers"]},
            {name for _, name, _, _ in specs},
        )

    def test_multiple_layers_inside_nested_groups_are_preserved(self):
        graph = self.graph()
        root_part = "layers/root-group.json"
        child_part = "layers/child-group.json"
        refs = [
            {
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": "Root", "layer_type": "CIMGroupLayer",
                "layer_part": root_part, "layer_object_path": "$/group",
                "layer_order_path": [0], "layer_depth": 0,
                "reference_status": "resolved", "data_source_indexes": [],
            },
            {
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": "Nested", "layer_type": "CIMGroupLayer",
                "layer_part": child_part, "layer_object_path": "$/group",
                "layer_order_path": [0, 1], "layer_depth": 1,
                "parent_layer_part": root_part, "parent_layer_object_path": "$/group",
                "reference_status": "resolved", "data_source_indexes": [],
            },
        ]
        for index, name in enumerate(("Roads", "Parcels")):
            refs.append({
                "map_part": "maps/main.json", "map_object_path": "$",
                "map_name": "Main Map", "map_reachable": True,
                "layer_name": name, "layer_type": "CIMFeatureLayer",
                "layer_part": f"layers/{name.lower()}.json", "layer_object_path": "$/layer",
                "layer_order_path": [0, 1, index], "layer_depth": 2,
                "parent_layer_part": child_part, "parent_layer_object_path": "$/group",
                "reference_status": "resolved", "data_source_indexes": [0],
            })
        graph["map_layer_references"] = refs
        graph["map_table_references"] = []
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        nested = next(item for item in plan["maps"][0]["layers"] if item["name"] == "Nested")
        children = [item for item in plan["maps"][0]["layers"] if item["parent_key"] == nested["node_key"]]
        self.assertEqual([item["name"] for item in children], ["Roads", "Parcels"])
        self.assertEqual([item["order_path"] for item in children], [[0, 1, 0], [0, 1, 1]])

    def test_external_workspace_is_not_matched_by_dataset_name(self):
        graph = self.graph()
        graph["data_sources"][0]["workspace_status"] = "external"
        plan = build_import_plan(graph, {"data.gdb": ["Roads", "Inspections"]})
        self.assertEqual(plan["counts"]["data_sources_unverified"], 1)
        self.assertEqual(plan["counts"]["layers_skip_unverified_source"], 2)


if __name__ == "__main__":
    unittest.main()
