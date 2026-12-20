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
            "map.import": 3, "file.cleanup": 0.5,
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
        self.assertEqual(result["operation_counts"]["info.project"], 11)
        self.assertEqual(result["operation_counts"]["map.save"], 1)
        self.assertEqual(result["operation_counts"]["map.remove"], 1)
        self.assertEqual(result["operation_counts"]["map.import"], 1)
        self.assertEqual(result["source_bytes_total"], 10_000_000)
        self.assertTrue(result["fits"])

    def test_missing_source_size_fails_closed(self):
        with self.assertRaisesRegex(ExecutionBudgetError, "no defensible source-size"):
            estimate_schedule_budget(
                make_schedule(), existing_map_count=1,
                source_bytes_by_node={}, calibration=make_calibration(),
            )

    def test_missing_command_calibration_fails_closed(self):
        values = make_calibration()
        del values["seconds_per_command"]["map.import"]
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
                calibration=make_calibration(deadline_seconds=10, cleanup_reserve_seconds=2),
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

    def test_deadline_rejects_reserve_equal_to_deadline(self):
        with self.assertRaises(ExecutionBudgetError):
            ExecutionDeadline(deadline_seconds=30, cleanup_reserve_seconds=30)


if __name__ == "__main__":
    unittest.main()
