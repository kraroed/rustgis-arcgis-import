import tempfile
import unittest
from pathlib import Path

from arcgis_import.aprx_import_executor import build_execution_schedule


class AprxExecutionScheduleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data.gdb").mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def matched(self, name, dataset_type="esriDTFeatureClass", parent_unverified=False):
        return {
            "status": "matched",
            "catalog_name": name,
            "dataset_type": dataset_type,
            "workspace": "data.gdb",
            "feature_dataset_parent_unverified": parent_unverified,
        }

    def test_schedule_uses_stable_keys_and_defers_duplicate_standalone_tables(self):
        group_a = "layers/a.json::$/group"
        group_b = "layers/b.json::$/group"
        layer_a = "layers/a-roads.json::$/layer"
        layer_b = "layers/b-roads.json::$/layer"
        table_a = "tables/inspections.json::$/table"
        plan = {
            "strategy": "append_only",
            "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [
                {
                    "action": "ready",
                    "map_key": "maps/one.json::$",
                    "map_name": "Main",
                    "layers": [
                        {"node_key": group_a, "parent_key": None, "name": "Group", "action": "create_group", "depth": 0, "order_path": [0]},
                        {"node_key": layer_a, "parent_key": group_a, "name": "Roads", "action": "add_layer", "order_path": [0, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                        {"node_key": group_b, "parent_key": None, "name": "Group", "action": "create_group", "depth": 0, "order_path": [1]},
                        {"node_key": layer_b, "parent_key": group_b, "name": "Roads", "action": "add_layer", "order_path": [1, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                    ],
                    "tables": [
                        {"node_key": table_a, "name": "Inspections", "action": "defer_table_import", "deferred_reason": "native_table_add_semantics_not_verified", "workspace": "data.gdb", "source": self.matched("Inspections", "esriDTTable")},
                    ],
                },
                {
                    "action": "ready",
                    "map_key": "maps/two.json::$",
                    "map_name": "Second",
                    "layers": [],
                    "tables": [
                        {"node_key": "tables/inspections-2.json::$/table", "name": "Inspections", "action": "defer_table_import", "deferred_reason": "native_table_add_semantics_not_verified", "workspace": "data.gdb", "source": self.matched("Inspections", "esriDTTable")},
                    ],
                },
            ],
        }
        schedule = build_execution_schedule(plan, self.root)
        ops = schedule["operations"]
        groups = [op for op in ops if op["command"] == "group.add"]
        tables = [op for op in ops if op.get("project_global_table")]
        self.assertEqual(len(groups), 2)
        self.assertEqual([op["name"] for op in groups], ["Group", "Group"])
        # CIM order paths are bottom-to-top; groups are created top-first.
        self.assertEqual(groups[0]["node_key"], group_b)
        self.assertEqual(groups[1]["node_key"], group_a)
        self.assertEqual(groups[0]["layer_node_keys"], [layer_b])
        self.assertEqual(groups[1]["layer_node_keys"], [layer_a])
        self.assertEqual(len(tables), 0)
        self.assertEqual(len(schedule["deferred_resources"]), 2)
        self.assertTrue(all(
            item["resource_type"] == "standalone_table"
            and item["reason"] == "native_table_add_semantics_not_verified"
            for item in schedule["deferred_resources"]
        ))
        self.assertFalse(schedule["execution_enabled"])
        transactions = schedule["transactions"]
        self.assertEqual(transactions[0]["operation_start"], 0)
        self.assertEqual(
            transactions[0]["operation_end"],
            transactions[1]["operation_start"],
        )
        self.assertEqual(transactions[1]["operation_end"], len(ops))
        for transaction in transactions:
            owned = ops[
                transaction["operation_start"]:transaction["operation_end"]
            ]
            self.assertTrue(all(
                operation["map_key"] == transaction["map_key"]
                for operation in owned
            ))
        self.assertTrue(all(
            operation["command"] != "layer.addData"
            or not operation.get("project_global_table")
            for operation in ops
        ))

    def test_nested_group_parent_uses_key_not_display_name(self):
        parent = "groups/parent::$"
        child = "groups/child::$"
        layer = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": parent, "parent_key": None, "name": "Same", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": child, "parent_key": parent, "name": "Same", "action": "create_group", "depth": 1, "order_path": [0, 0]},
                    {"node_key": layer, "parent_key": child, "name": "Roads", "action": "add_layer", "order_path": [0, 0, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        groups = [op for op in schedule["operations"] if op["command"] == "group.add"]
        self.assertEqual(groups[0]["node_key"], parent)
        self.assertEqual(groups[1]["node_key"], child)
        self.assertEqual(groups[1]["parent_key"], parent)

    def test_nested_group_emits_set_parent_by_stable_keys(self):
        parent = "groups/parent::$"
        child = "groups/child::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": parent, "parent_key": None, "name": "Outer", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": child, "parent_key": parent, "name": "Inner", "action": "create_group", "depth": 1, "order_path": [0, 0]},
                    {"node_key": "layers/roads::$", "parent_key": child, "name": "Roads", "action": "add_layer", "order_path": [0, 0, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        parent_ops = [op for op in schedule["operations"] if op["command"] == "group.setParent"]
        self.assertEqual(len(parent_ops), 2)
        child_op = next(op for op in parent_ops if op["group_node_key"] == child)
        self.assertEqual(child_op["parent_node_key"], parent)
        self.assertIsNone(child_op["before_node_key"])

    def test_mixed_outline_order_bottom_group_has_no_before_anchor(self):
        group = "groups/roads::$"
        first = "layers/roads::$"
        following = "layers/parcels::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": group, "parent_key": None, "name": "Roads", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": first, "parent_key": group, "name": "Roads", "action": "add_layer", "order_path": [0, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                    {"node_key": following, "parent_key": None, "name": "Parcels", "action": "add_layer", "order_path": [1], "workspace": "data.gdb", "source": self.matched("Parcels")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        op = next(op for op in schedule["operations"] if op["command"] == "group.setParent")
        self.assertEqual(op["group_node_key"], group)
        self.assertIsNone(op["parent_node_key"])
        self.assertIsNone(op["before_node_key"])

    def test_mixed_outline_order_top_group_anchors_before_previous_layer(self):
        group = "groups/transport::$"
        previous = "layers/roads::$"
        child = "layers/rail::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": previous, "parent_key": None, "name": "Roads", "action": "add_layer", "order_path": [0], "workspace": "data.gdb", "source": self.matched("Roads")},
                    {"node_key": group, "parent_key": None, "name": "Transport", "action": "create_group", "depth": 0, "order_path": [1]},
                    {"node_key": child, "parent_key": group, "name": "Rail", "action": "add_layer", "order_path": [1, 0], "workspace": "data.gdb", "source": self.matched("Rail")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        op = next(op for op in schedule["operations"] if op["command"] == "group.setParent")
        self.assertEqual(op["group_node_key"], group)
        self.assertEqual(op["before_node_key"], previous)

    def test_malformed_sibling_order_path_is_rejected_cleanly(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": "group::$", "parent_key": None, "name": "Group", "action": "create_group", "depth": 0, "order_path": "not-an-array"},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "malformed sibling order path"):
            build_execution_schedule(plan, self.root)

    def test_empty_group_after_nonempty_sibling_is_rejected(self):
        first = "groups/first::$"
        empty = "groups/empty::$"
        layer = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": first, "parent_key": None, "name": "First", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": layer, "parent_key": first, "name": "Roads", "action": "add_layer", "order_path": [0, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                    {"node_key": empty, "parent_key": None, "name": "Empty", "action": "create_group", "depth": 0, "order_path": [1]},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "empty group follows a non-empty sibling"):
            build_execution_schedule(plan, self.root)

    def test_leading_empty_group_before_later_layer_is_allowed(self):
        empty = "groups/empty::$"
        later = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": empty, "parent_key": None, "name": "Empty", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": later, "parent_key": None, "name": "Roads", "action": "add_layer", "order_path": [1], "workspace": "data.gdb", "source": self.matched("Roads")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        self.assertFalse(any(
            op["command"] == "group.setParent" and op["group_node_key"] == empty
            for op in schedule["operations"]
        ))

    def test_empty_group_in_middle_of_siblings_is_rejected(self):
        first = "groups/first::$"
        empty = "groups/empty::$"
        later = "layers/parcels::$"
        road = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": first, "parent_key": None, "name": "First", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": road, "parent_key": first, "name": "Roads", "action": "add_layer", "order_path": [0, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                    {"node_key": empty, "parent_key": None, "name": "Empty", "action": "create_group", "depth": 0, "order_path": [1]},
                    {"node_key": later, "parent_key": None, "name": "Parcels", "action": "add_layer", "order_path": [2], "workspace": "data.gdb", "source": self.matched("Parcels")},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "empty group follows a non-empty sibling"):
            build_execution_schedule(plan, self.root)

    def test_multiple_leading_empty_groups_are_allowed(self):
        first = "groups/first::$"
        empty_one = "groups/empty-one::$"
        empty_two = "groups/empty-two::$"
        road = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": empty_one, "parent_key": None, "name": "Empty One", "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": empty_two, "parent_key": None, "name": "Empty Two", "action": "create_group", "depth": 0, "order_path": [1]},
                    {"node_key": first, "parent_key": None, "name": "First", "action": "create_group", "depth": 0, "order_path": [2]},
                    {"node_key": road, "parent_key": first, "name": "Roads", "action": "add_layer", "order_path": [2, 0], "workspace": "data.gdb", "source": self.matched("Roads")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        group_add_ops = [op for op in schedule["operations"] if op["command"] == "group.add"]
        self.assertEqual(
            [op["node_key"] for op in group_add_ops],
            [first, empty_two, empty_one],
        )
        parent_ops = [op for op in schedule["operations"] if op["command"] == "group.setParent"]
        self.assertEqual(len(parent_ops), 1)
        self.assertIsNone(parent_ops[0]["before_node_key"])

    def test_multiple_empty_groups_at_root_and_nested_levels_are_allowed(self):
        specs = [
            ("root-empty-a", "Root Empty A", [0], None, 0),
            ("root-empty-b", "Root Empty B", [1], None, 0),
            ("container", "Container", [2], None, 0),
            ("nested-empty-a", "Nested Empty A", [2, 0], "container", 1),
            ("nested-empty-b", "Nested Empty B", [2, 1], "container", 1),
        ]
        layers = []
        for key, name, path, parent, depth in specs:
            layers.append({
                "node_key": key, "parent_key": parent, "name": name,
                "action": "create_group", "depth": depth, "order_path": path,
            })
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": layers, "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        added = [
            op["node_key"] for op in schedule["operations"]
            if op["command"] == "group.add"
        ]
        self.assertEqual(
            added,
            ["container", "root-empty-b", "root-empty-a", "nested-empty-b", "nested-empty-a"],
        )
        self.assertFalse(any(
            op["command"] == "group.setParent"
            for op in schedule["operations"]
        ))

    def test_cyclic_group_parent_relationship_is_rejected(self):
        first = "groups/first::$"
        second = "groups/second::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": first, "parent_key": second, "name": "First", "action": "create_group", "depth": 1, "order_path": [0, 0]},
                    {"node_key": second, "parent_key": first, "name": "Second", "action": "create_group", "depth": 0, "order_path": [0]},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "cyclic group-parent"):
            build_execution_schedule(plan, self.root)

    def test_schedule_has_per_map_transaction_ranges_and_partial_commit_semantics(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [
                {
                    "action": "ready", "map_key": "maps/one::$", "map_name": "Duplicate",
                    "transaction": {
                        "transaction_key": "aprx-map:maps/one::$",
                        "scope": "single_map", "commit_state": "not_started", "atomic": False,
                    },
                    "layers": [], "tables": [],
                },
                {
                    "action": "ready", "map_key": "maps/two::$", "map_name": "Duplicate",
                    "transaction": {
                        "transaction_key": "aprx-map:maps/two::$",
                        "scope": "single_map", "commit_state": "not_started", "atomic": False,
                    },
                    "layers": [], "tables": [],
                },
            ],
        }
        schedule = build_execution_schedule(plan, self.root)
        transactions = schedule["transactions"]
        self.assertEqual(len(transactions), 2)
        self.assertNotEqual(
            transactions[0]["transaction_key"],
            transactions[1]["transaction_key"],
        )
        self.assertEqual(
            [item["map_key"] for item in transactions],
            ["maps/one::$", "maps/two::$"],
        )
        self.assertEqual(
            [item["state"] for item in transactions],
            ["planned", "planned"],
        )
        self.assertEqual(
            [item["commit_operation"] for item in transactions],
            ["map.import", "map.import"],
        )
        self.assertTrue(all(item["atomic"] is False for item in transactions))
        self.assertEqual(transactions[0]["operation_start"], 0)
        self.assertEqual(transactions[0]["operation_end"], 1)
        self.assertEqual(transactions[1]["operation_start"], 1)
        self.assertEqual(transactions[1]["operation_end"], 2)
        self.assertFalse(schedule["execution_enabled"])
        self.assertEqual(schedule["schema_version"], 2)

    def test_mismatched_transaction_identity_is_rejected(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "transaction": {
                    "transaction_key": "aprx-map:wrong-map::$",
                    "scope": "single_map", "atomic": False,
                },
                "layers": [], "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "does not match"):
            build_execution_schedule(plan, self.root)

    def test_atomic_or_wrong_scope_transaction_is_rejected(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "transaction": {
                    "transaction_key": "aprx-map:map::$",
                    "scope": "project", "atomic": True,
                },
                "layers": [], "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "single-map, non-atomic"):
            build_execution_schedule(plan, self.root)

    def test_partial_plan_without_schedulable_maps_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "contains no maps"):
            build_execution_schedule({
                "strategy": "append_only", "status": "partial",
                "requires_user_confirmation_before_execution": True, "maps": [],
            }, self.root)

    def test_workspace_path_traversal_is_rejected(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [{
                    "node_key": "layer::$", "parent_key": None, "name": "Roads",
                    "action": "add_layer", "order_path": [0], "workspace": "../outside.gdb",
                    "source": self.matched("Roads"),
                }],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "escapes"):
            build_execution_schedule(plan, self.root)

    def test_missing_parent_group_is_rejected(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [{
                    "node_key": "layer::$", "parent_key": "missing-group::$",
                    "name": "Roads", "action": "add_layer", "order_path": [0],
                    "workspace": "data.gdb", "source": self.matched("Roads"),
                }],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "missing or non-group"):
            build_execution_schedule(plan, self.root)


    def test_empty_order_path_is_rejected_before_schedule(self):
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [{
                    "node_key": "layers/roads::$", "parent_key": None,
                    "name": "Roads", "action": "add_layer", "order_path": [],
                    "workspace": "data.gdb", "source": self.matched("Roads"),
                }],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "missing or malformed sibling order path"):
            build_execution_schedule(plan, self.root)

    def test_parent_inconsistent_order_path_is_rejected(self):
        group = "groups/roads::$"
        layer = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": group, "parent_key": None, "name": "Roads",
                     "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": layer, "parent_key": group, "name": "Roads",
                     "action": "add_layer", "order_path": [1, 0],
                     "workspace": "data.gdb", "source": self.matched("Roads")},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "does not match its parent group"):
            build_execution_schedule(plan, self.root)

    def test_duplicate_sibling_order_paths_are_rejected(self):
        first = "layers/first::$"
        second = "layers/second::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": first, "parent_key": None, "name": "First",
                     "action": "add_layer", "order_path": [0],
                     "workspace": "data.gdb", "source": self.matched("First")},
                    {"node_key": second, "parent_key": None, "name": "Second",
                     "action": "add_layer", "order_path": [0],
                     "workspace": "data.gdb", "source": self.matched("Second")},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "order paths must be unique"):
            build_execution_schedule(plan, self.root)

    def test_declared_group_depth_must_match_parent_chain(self):
        parent = "groups/parent::$"
        child = "groups/child::$"
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": parent, "parent_key": None, "name": "Parent",
                     "action": "create_group", "depth": 0, "order_path": [0]},
                    {"node_key": child, "parent_key": parent, "name": "Child",
                     "action": "create_group", "depth": 2, "order_path": [0, 0]},
                ],
                "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "declared depth does not match"):
            build_execution_schedule(plan, self.root)

    def test_over_depth_deferred_group_is_rejected_before_schedule(self):
        layers = []
        parent = None
        path = []
        for depth in range(9):
            path = [*path, 0]
            layers.append({
                "node_key": f"groups/{depth}", "parent_key": parent,
                "name": f"Group {depth}",
                "cim_type": "CIMGroupLayer",
                "action": "skip_unresolved_reference" if depth == 8 else "create_group",
                "depth": depth, "order_path": path,
                "reference_status": "unresolved" if depth == 8 else "resolved",
            })
            parent = f"groups/{depth}"
        plan = {
            "strategy": "append_only", "status": "partial",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "partial", "map_key": "map::$", "map_name": "Map",
                "layers": layers, "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "maximum group depth of 8"):
            build_execution_schedule(plan, self.root)

    def test_partial_map_schedules_verified_layers_and_defers_unsupported_items(self):
        supported = "layers/roads::$"
        deferred = "layers/unknown::$"
        table = "tables/inspections::$"
        plan = {
            "strategy": "append_only", "status": "partial",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "partial", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": supported, "parent_key": None, "name": "Roads",
                     "action": "add_layer", "order_path": [0],
                     "workspace": "data.gdb", "source": self.matched("Roads")},
                    {"node_key": deferred, "parent_key": None, "name": "Unknown",
                     "action": "skip_unverified_source", "order_path": [1],
                     "source": {"status": "ambiguous", "reason": "duplicate_catalog_names"}},
                ],
                "tables": [{
                    "node_key": table, "name": "Inspections",
                    "action": "skip_unverified_source",
                    "source": {"status": "missing", "reason": "exact_dataset_name_not_found"},
                }],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        self.assertEqual(
            [op["node_key"] for op in schedule["operations"] if op["command"] == "layer.addData"],
            [supported],
        )
        scheduled_keys = {op.get("node_key") for op in schedule["operations"]}
        self.assertNotIn(deferred, scheduled_keys)
        self.assertNotIn(table, scheduled_keys)
        deferred_by_key = {item["node_key"]: item for item in schedule["deferred_resources"]}
        self.assertEqual(deferred_by_key[deferred]["classification"], "ambiguous")
        self.assertEqual(deferred_by_key[table]["classification"], "missing")
        self.assertEqual(len(schedule["transactions"]), 1)
        self.assertFalse(schedule["execution_enabled"])

    def test_skipped_parent_group_defers_descendants_without_commands(self):
        parent = "groups/unresolved::$"
        child = "layers/roads::$"
        plan = {
            "strategy": "append_only", "status": "partial",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "partial", "map_key": "map::$", "map_name": "Map",
                "layers": [
                    {"node_key": parent, "parent_key": None, "name": "Group",
                     "cim_type": "CIMGroupLayer", "action": "skip_unresolved_reference",
                     "depth": 0, "order_path": [0], "reference_status": "unresolved"},
                    {"node_key": child, "parent_key": parent, "name": "Roads",
                     "action": "add_layer", "order_path": [0, 0],
                     "workspace": "data.gdb", "source": self.matched("Roads")},
                ],
                "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        self.assertFalse(any(op["command"] in {"layer.addData", "group.add"} for op in schedule["operations"]))
        self.assertTrue(any(
            item["node_key"] == child and item["classification"] == "deferred_parent_group"
            for item in schedule["deferred_resources"]
        ))

    def test_eight_nested_groups_are_supported(self):
        layers = []
        parent = None
        path = []
        for depth in range(8):
            path = [*path, 0]
            key = f"groups/{depth}"
            layers.append({
                "node_key": key, "parent_key": parent, "name": f"Group {depth}",
                "action": "create_group", "depth": depth, "order_path": path,
            })
            parent = key
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": layers, "tables": [],
            }],
        }
        schedule = build_execution_schedule(plan, self.root)
        self.assertEqual(
            len([op for op in schedule["operations"] if op["command"] == "group.add"]),
            8,
        )

    def test_nine_nested_groups_are_rejected_before_schedule(self):
        layers = []
        parent = None
        path = []
        for depth in range(9):
            path = [*path, 0]
            key = f"groups/{depth}"
            layers.append({
                "node_key": key, "parent_key": parent, "name": f"Group {depth}",
                "action": "create_group", "depth": depth, "order_path": path,
            })
            parent = key
        plan = {
            "strategy": "append_only", "status": "ready",
            "requires_user_confirmation_before_execution": True,
            "maps": [{
                "action": "ready", "map_key": "map::$", "map_name": "Map",
                "layers": layers, "tables": [],
            }],
        }
        with self.assertRaisesRegex(ValueError, "maximum group depth of 8"):
            build_execution_schedule(plan, self.root)


if __name__ == "__main__":
    unittest.main()
