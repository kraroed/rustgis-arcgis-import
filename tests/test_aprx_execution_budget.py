import unittest

from aprx_execution_budget import (
    ExecutionBudgetError, ExecutionDeadline,
    estimate_schedule_budget, require_schedule_budget,
)


class FakeClock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def make_schedule():
    return {
        "execution_enabled": False,
        "transactions": [{"map_key": "map-1"}],
        "operations": [
            {"command": "map.new", "map_key": "map-1"},
            {"command": "layer.addData", "map_key": "map-1", "node_key": "layer-1"},
            {"command": "group.add", "map_key": "map-1"},
            {"command": "group.setParent", "map_key": "map-1"},
        ],
    }


def make_calibration(**overrides):
    value = {
        "deadline_seconds": 90, "cleanup_reserve_seconds": 15,
        "preflight_seconds": 2, "non_host_overhead_seconds": 1,
        "layer_add_bytes_per_second": 1_000_000,
        "seconds_per_command": {
            "map.new": 1, "layer.addData": 2, "group.add": 0.5,
            "group.setParent": 0.5, "map.activate": 0.5,
            "info.project": 0.25, "map.save": 2, "map.remove": 1,
            "map.import": 3, "table.remove": 0.5, "file.cleanup": 0.5,
        },
    }
    value.update(overrides)
    return value


class ExecutionBudgetTests(unittest.TestCase):
    def test_estimate_counts_snapshot_and_map_lifecycle_calls(self):
        result = estimate_schedule_budget(
            make_schedule(), existing_map_count=2,
            source_bytes_by_node={"layer-1": 10_000_000},
            calibration=make_calibration(),
        )
        self.assertEqual(result["operation_counts"]["map.activate"], 5)
        self.assertEqual(result["operation_counts"]["info.project"], 20)
        self.assertEqual(result["operation_counts"]["map.save"], 1)
        self.assertEqual(result["operation_counts"]["map.remove"], 1)
        self.assertEqual(result["operation_counts"]["map.import"], 1)
        self.assertEqual(result["operation_counts"]["table.remove"], 1)
        self.assertEqual(result["source_bytes_total"], 10_000_000)
        self.assertTrue(result["fits"])

    def test_missing_source_size_fails_closed(self):
        with self.assertRaisesRegex(ExecutionBudgetError, "no defensible source-size"):
            estimate_schedule_budget(
                make_schedule(), existing_map_count=1,
                source_bytes_by_node={}, calibration=make_calibration(),
            )

    def test_cleanup_reserve_below_conservative_rollback_cost_fails_closed(self):
        with self.assertRaisesRegex(ExecutionBudgetError, "below the conservative"):
            estimate_schedule_budget(
                make_schedule(), existing_map_count=1,
                source_bytes_by_node={"layer-1": 100},
                calibration=make_calibration(cleanup_reserve_seconds=3),
            )

    def test_missing_command_calibration_fails_closed(self):
        values = make_calibration()
        del values["seconds_per_command"]["map.import"]
        with self.assertRaisesRegex(ExecutionBudgetError, "No measured upper-bound"):
            estimate_schedule_budget(
                make_schedule(), existing_map_count=1,
                source_bytes_by_node={"layer-1": 100}, calibration=values,
            )

    def test_missing_table_remove_calibration_fails_closed(self):
        values = make_calibration()
        del values["seconds_per_command"]["table.remove"]
        with self.assertRaisesRegex(ExecutionBudgetError, "No measured upper-bound"):
            estimate_schedule_budget(
                make_schedule(), existing_map_count=1,
                source_bytes_by_node={"layer-1": 100}, calibration=values,
            )

    def test_zero_throughput_fails_closed(self):
        with self.assertRaisesRegex(ExecutionBudgetError, "positive"):
            estimate_schedule_budget(
                make_schedule(), existing_map_count=1,
                source_bytes_by_node={"layer-1": 100},
                calibration=make_calibration(layer_add_bytes_per_second=0),
            )

    def test_invalid_source_sizes_are_rejected(self):
        for size in (-1, 1.5, True):
            with self.subTest(size=size), self.assertRaises(ExecutionBudgetError):
                estimate_schedule_budget(
                    make_schedule(), existing_map_count=1,
                    source_bytes_by_node={"layer-1": size}, calibration=make_calibration(),
                )

    def test_enabled_schedule_is_rejected(self):
        plan = make_schedule()
        plan["execution_enabled"] = True
        with self.assertRaisesRegex(ExecutionBudgetError, "explicitly disabled"):
            estimate_schedule_budget(
                plan, existing_map_count=1,
                source_bytes_by_node={"layer-1": 100}, calibration=make_calibration(),
            )

    def test_over_budget_selection_is_refused(self):
        with self.assertRaisesRegex(ExecutionBudgetError, "exceeds the usable"):
            require_schedule_budget(
                make_schedule(), existing_map_count=3,
                source_bytes_by_node={"layer-1": 10_000_000},
                calibration=make_calibration(deadline_seconds=10, cleanup_reserve_seconds=6),
            )

    def test_within_budget_selection_is_accepted(self):
        result = require_schedule_budget(
            make_schedule(), existing_map_count=1,
            source_bytes_by_node={"layer-1": 100}, calibration=make_calibration(),
        )
        self.assertTrue(result["fits"])
        self.assertLessEqual(result["estimated_seconds"], result["usable_budget_seconds"])

    def test_deadline_stops_before_cleanup_reserve_is_consumed(self):
        clock = FakeClock()
        guard = ExecutionDeadline(deadline_seconds=90, cleanup_reserve_seconds=15, clock=clock)
        guard.require_time_for("layer.addData", 60)
        clock.advance(16)
        with self.assertRaisesRegex(ExecutionBudgetError, "Refusing to start layer.addData"):
            guard.require_time_for("layer.addData", 60)

    def test_deadline_accepts_only_calls_that_fit_with_reserve(self):
        clock = FakeClock()
        guard = ExecutionDeadline(deadline_seconds=90, cleanup_reserve_seconds=15, clock=clock)
        guard.require_time_for("group.add", 75)
        with self.assertRaises(ExecutionBudgetError):
            guard.require_time_for("group.add", 76)

    def test_cleanup_calls_consume_reserved_budget(self):
        clock = FakeClock()
        guard = ExecutionDeadline(deadline_seconds=90, cleanup_reserve_seconds=15, clock=clock)
        clock.advance(80)
        guard.require_time_for("info.project", 0.5, cleanup=True)
        self.assertEqual(guard.cleanup_remaining_seconds, 14.5)
        with self.assertRaisesRegex(ExecutionBudgetError, "cleanup reserve remains"):
            guard.require_time_for("map.remove", 15, cleanup=True)

    def test_normal_calls_cannot_spend_cleanup_reserve_after_elapsed_work(self):
        clock = FakeClock()
        guard = ExecutionDeadline(deadline_seconds=90, cleanup_reserve_seconds=15, clock=clock)
        clock.advance(75)
        with self.assertRaisesRegex(ExecutionBudgetError, "remaining cleanup reserve"):
            guard.require_time_for("map.new", 0.5)
        guard.require_time_for("map.remove", 0.5, cleanup=True)
        self.assertEqual(guard.cleanup_remaining_seconds, 14.5)

    def test_deadline_rejects_reserve_equal_to_deadline(self):
        with self.assertRaises(ExecutionBudgetError):
            ExecutionDeadline(deadline_seconds=30, cleanup_reserve_seconds=30)


class WorkspaceUpperBoundTests(unittest.TestCase):
    def plan(self):
        return {"maps": [{"layers": [
            {"action": "add_layer", "node_key": "roads", "source": {"status": "matched", "workspace": "data.gdb"}},
            {"action": "add_layer", "node_key": "parcels", "workspace": "data.gdb", "source": {"status": "matched"}},
            {"action": "create_group", "node_key": "group", "source": {"status": "not_required"}},
        ]}]}

    def files(self):
        return [
            {"path": "data.gdb/a00000001.gdbtable", "size_bytes": 100, "type": "File geodatabase component"},
            {"path": "data.gdb/a00000001.gdbtablx", "size_bytes": 50, "type": "File geodatabase component"},
            {"path": "other.gdb/a00000001.gdbtable", "size_bytes": 500, "type": "File geodatabase component"},
        ]

    def test_assigns_whole_workspace_upper_bound_to_each_selected_layer(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        self.assertEqual(
            workspace_upper_bounds_by_node(self.plan(), self.files()),
            {"roads": 150, "parcels": 150},
        )

    def test_missing_workspace_inventory_fails_closed(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        with self.assertRaisesRegex(ExecutionBudgetError, "no files for a selected"):
            workspace_upper_bounds_by_node(
                self.plan(), [{"path": "other.gdb/a.gdbtable", "size_bytes": 10, "type": "File geodatabase component"}]
            )

    def test_unsafe_inventory_path_is_rejected(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        with self.assertRaisesRegex(ExecutionBudgetError, "unsafe relative path"):
            workspace_upper_bounds_by_node(
                self.plan(), [{"path": "../data.gdb/a.gdbtable", "size_bytes": 10}]
            )

    def test_case_colliding_inventory_paths_are_rejected(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        with self.assertRaisesRegex(ExecutionBudgetError, "duplicate or case-colliding"):
            workspace_upper_bounds_by_node(self.plan(), [
                {"path": "data.gdb/a.gdbtable", "size_bytes": 10},
                {"path": "DATA.GDB/A.GDBTABLE", "size_bytes": 20, "type": "File geodatabase component"},
            ])

    def test_unverified_source_is_not_estimated(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        plan = self.plan()
        plan["maps"][0]["layers"][0]["source"]["status"] = "unverified"
        with self.assertRaisesRegex(ExecutionBudgetError, "Only verified FileGDB"):
            workspace_upper_bounds_by_node(plan, self.files())

    def test_invalid_workspace_path_is_rejected(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        plan = self.plan()
        plan["maps"][0]["layers"][0]["workspace"] = "../outside.gdb"
        plan["maps"][0]["layers"][0]["source"]["workspace"] = "../outside.gdb"
        with self.assertRaisesRegex(ExecutionBudgetError, "unsafe or non-FileGDB"):
            workspace_upper_bounds_by_node(plan, self.files())

    def test_layer_and_matched_source_workspace_must_agree(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        plan = self.plan()
        plan["maps"][0]["layers"][0]["workspace"] = "other.gdb"
        with self.assertRaisesRegex(ExecutionBudgetError, "disagree about the workspace"):
            workspace_upper_bounds_by_node(plan, self.files())

    def test_duplicate_selected_node_keys_are_rejected(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        plan = self.plan()
        plan["maps"][0]["layers"][1]["node_key"] = "roads"
        with self.assertRaisesRegex(ExecutionBudgetError, "node key is reused"):
            workspace_upper_bounds_by_node(plan, self.files())

    def test_workspace_members_must_be_classified_as_geodatabase_components(self):
        from aprx_execution_budget import workspace_upper_bounds_by_node
        files = self.files()
        files[0]["type"] = "Package resource"
        with self.assertRaisesRegex(ExecutionBudgetError, "not classified as a FileGDB component"):
            workspace_upper_bounds_by_node(self.plan(), files)


if __name__ == "__main__":
    unittest.main()
