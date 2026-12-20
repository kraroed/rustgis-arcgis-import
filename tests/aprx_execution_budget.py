"""Test-only conservative execution-budget model for APRX reconstruction.

Requires caller-supplied measured upper bounds and refuses missing costs or source
sizes. It never executes RustGIS commands and is not shipped in the plugin.
"""
from __future__ import annotations

from collections import Counter
import math
import time
from typing import Any, Callable


class ExecutionBudgetError(ValueError):
    """The planned work cannot be shown to fit the desktop command budget."""


def _number(value: Any, label: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExecutionBudgetError(f"{label} must be a finite number.")
    number = float(value)
    if not math.isfinite(number) or number < 0 or (positive and number <= 0):
        raise ExecutionBudgetError(f"{label} must be finite and {'positive' if positive else 'non-negative'}.")
    return number


def estimate_schedule_budget(
    schedule: dict[str, Any],
    *,
    existing_map_count: int,
    source_bytes_by_node: dict[str, int],
    calibration: dict[str, Any],
) -> dict[str, Any]:
    """Estimate a success-path upper bound; unknown costs or sizes fail closed.

    Calibration requires deadline_seconds, cleanup_reserve_seconds,
    preflight_seconds, non_host_overhead_seconds, layer_add_bytes_per_second,
    and seconds_per_command (including file.cleanup). Values must come from
    measured conservative upper bounds before production use.
    """
    if not isinstance(schedule, dict) or schedule.get("execution_enabled") is not False:
        raise ExecutionBudgetError("Only an explicitly disabled planning schedule can be estimated.")
    operations, transactions = schedule.get("operations"), schedule.get("transactions")
    if not isinstance(operations, list) or not isinstance(transactions, list) or not transactions:
        raise ExecutionBudgetError("A non-empty operation and transaction schedule is required.")
    if isinstance(existing_map_count, bool) or not isinstance(existing_map_count, int) or existing_map_count < 1:
        raise ExecutionBudgetError("existing_map_count must be a positive integer.")
    if not isinstance(source_bytes_by_node, dict) or not isinstance(calibration, dict):
        raise ExecutionBudgetError("Source-size estimates and measured calibration are required.")

    deadline = _number(calibration.get("deadline_seconds"), "deadline_seconds", positive=True)
    reserve = _number(calibration.get("cleanup_reserve_seconds"), "cleanup_reserve_seconds")
    preflight = _number(calibration.get("preflight_seconds"), "preflight_seconds")
    overhead = _number(calibration.get("non_host_overhead_seconds"), "non_host_overhead_seconds")
    throughput = _number(calibration.get("layer_add_bytes_per_second"), "layer_add_bytes_per_second", positive=True)
    usable = deadline - reserve
    if usable <= 0:
        raise ExecutionBudgetError("Cleanup reserve consumes the entire internal deadline.")

    costs = calibration.get("seconds_per_command")
    if not isinstance(costs, dict):
        raise ExecutionBudgetError("seconds_per_command calibration is required.")

    counts: Counter[str] = Counter()
    data_seconds = 0.0
    source_bytes_total = 0
    for operation in operations:
        if not isinstance(operation, dict) or not isinstance(operation.get("command"), str):
            raise ExecutionBudgetError("The schedule contains a malformed operation.")
        command = operation["command"]
        counts[command] += 1
        if command == "layer.addData":
            key = operation.get("node_key")
            if not isinstance(key, str) or key not in source_bytes_by_node:
                raise ExecutionBudgetError("A selected layer has no defensible source-size estimate.")
            size = source_bytes_by_node[key]
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise ExecutionBudgetError("Layer source-size estimates must be non-negative integer bytes.")
            source_bytes_total += size
            data_seconds += size / throughput

    maps = len(transactions)
    # Snapshot every existing map, then stage/save/remove/import/verify each new
    # map and restore the original active map. Failure cleanup uses the reserve.
    counts["map.activate"] += existing_map_count + maps + 2
    counts["info.project"] += existing_map_count + 6 * maps + 3
    counts["map.save"] += maps
    counts["map.remove"] += maps
    counts["map.import"] += maps
    counts["file.cleanup"] += maps

    command_seconds: dict[str, float] = {}
    for command, count in sorted(counts.items()):
        if command not in costs:
            raise ExecutionBudgetError(f"No measured upper-bound calibration exists for {command}.")
        command_seconds[command] = count * _number(costs[command], f"seconds_per_command[{command}]")
    command_seconds["layer.addData_bytes"] = data_seconds

    estimate = preflight + overhead + sum(command_seconds.values())
    return {
        "estimated_seconds": estimate,
        "deadline_seconds": deadline,
        "cleanup_reserve_seconds": reserve,
        "usable_budget_seconds": usable,
        "fits": estimate <= usable,
        "existing_map_count": existing_map_count,
        "map_transaction_count": maps,
        "operation_counts": dict(sorted(counts.items())),
        "source_bytes_total": source_bytes_total,
        "command_seconds": command_seconds,
        "components_seconds": {
            "preflight": preflight,
            "non_host_overhead": overhead,
            "commands_and_data": sum(command_seconds.values()),
            "cleanup_reserve": reserve,
        },
    }


def require_schedule_budget(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Refuse the workload before any project mutation unless the estimate fits."""
    result = estimate_schedule_budget(*args, **kwargs)
    if not result["fits"]:
        raise ExecutionBudgetError(
            f"Estimated workload {result['estimated_seconds']:.2f}s exceeds "
            f"the usable {result['usable_budget_seconds']:.2f}s budget; "
            "reduce the selection before starting project mutations."
        )
    return result


class ExecutionDeadline:
    """Stop before a host call unless its upper bound and cleanup reserve fit."""

    def __init__(
        self,
        *,
        deadline_seconds: float,
        cleanup_reserve_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.deadline_seconds = _number(deadline_seconds, "deadline_seconds", positive=True)
        self.cleanup_reserve_seconds = _number(cleanup_reserve_seconds, "cleanup_reserve_seconds")
        if self.cleanup_reserve_seconds >= self.deadline_seconds:
            raise ExecutionBudgetError("Cleanup reserve must be shorter than the deadline.")
        self.clock = clock
        self.deadline_at = clock() + self.deadline_seconds

    def require_time_for(self, command: str, upper_bound_seconds: float) -> None:
        required = _number(upper_bound_seconds, "upper_bound_seconds") + self.cleanup_reserve_seconds
        remaining = self.deadline_at - self.clock()
        if remaining < required:
            raise ExecutionBudgetError(
                f"Refusing to start {command}: {remaining:.2f}s remain, "
                f"but {required:.2f}s is required including cleanup reserve."
            )
