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

    def __init__(self, message: str, *, host_call_started: bool = False) -> None:
        super().__init__(message)
        self.host_call_started = host_call_started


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
    for command in ("info.project", "map.activate", "map.remove", "table.remove", "file.cleanup"):
        if command not in costs:
            raise ExecutionBudgetError(f"No measured upper-bound calibration exists for {command}.")
    cleanup_required = (
        7 * _number(costs["info.project"], "seconds_per_command[info.project]")
        + 2 * _number(costs["map.activate"], "seconds_per_command[map.activate]")
        + _number(costs["map.remove"], "seconds_per_command[map.remove]")
        + _number(costs["table.remove"], "seconds_per_command[table.remove]")
        + _number(costs["file.cleanup"], "seconds_per_command[file.cleanup]")
    )
    if reserve < cleanup_required:
        raise ExecutionBudgetError(
            f"Cleanup reserve {reserve:.2f}s is below the conservative "
            f"{cleanup_required:.2f}s rollback/restoration requirement."
        )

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
    counts["info.project"] += existing_map_count + 8 * maps + 6 + 2 * counts["layer.addData"]
    counts["map.save"] += maps
    counts["map.remove"] += maps
    counts["map.import"] += maps
    counts["table.remove"] += 1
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
        "cleanup_required_seconds": cleanup_required,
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
        self._cleanup_remaining_seconds = self.cleanup_reserve_seconds

    @property
    def remaining_seconds(self) -> float:
        return max(0.0, self.deadline_at - self.clock())

    @property
    def cleanup_remaining_seconds(self) -> float:
        return self._cleanup_remaining_seconds

    def require_time_for(
        self, command: str, upper_bound_seconds: float, *, cleanup: bool = False
    ) -> None:
        upper_bound = _number(upper_bound_seconds, "upper_bound_seconds")
        remaining = self.remaining_seconds
        if cleanup:
            if self._cleanup_remaining_seconds < upper_bound:
                raise ExecutionBudgetError(
                    f"Refusing cleanup command {command}: only "
                    f"{self._cleanup_remaining_seconds:.2f}s of cleanup reserve remains, "
                    f"but {upper_bound:.2f}s is required."
                )
            if remaining < upper_bound:
                raise ExecutionBudgetError(
                    f"Refusing cleanup command {command}: only {remaining:.2f}s remain, "
                    f"but {upper_bound:.2f}s is required."
                )
            self._cleanup_remaining_seconds -= upper_bound
            return

        required = upper_bound + self._cleanup_remaining_seconds
        if remaining < required:
            raise ExecutionBudgetError(
                f"Refusing to start {command}: {remaining:.2f}s remain, "
                f"but {required:.2f}s is required including the remaining cleanup reserve."
            )

def workspace_upper_bounds_by_node(plan: dict[str, Any], package_files: list[dict[str, Any]]) -> dict[str, int]:
    """Assign each selected layer its whole FileGDB workspace byte upper bound.

    Package inventory sizes are workspace-level evidence, not per-dataset sizes.
    Reusing the complete workspace total for each selected layer is intentionally
    conservative and can overestimate when multiple layers share a workspace.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get("maps"), list):
        raise ExecutionBudgetError("A valid APRX import plan is required for workspace size estimates.")
    if not isinstance(package_files, list):
        raise ExecutionBudgetError("The extracted package file inventory is required.")

    inventory: dict[str, dict[str, Any]] = {}
    for entry in package_files:
        if not isinstance(entry, dict):
            raise ExecutionBudgetError("The package file inventory contains a malformed entry.")
        raw_path = entry.get("path")
        if not isinstance(raw_path, str) or not raw_path:
            raise ExecutionBudgetError("A package inventory entry has no relative path.")
        path = raw_path.replace("\\", "/")
        parts = path.split("/")
        if path.startswith("/") or any(part in ("", ".", "..") for part in parts) or ":" in parts[0]:
            raise ExecutionBudgetError("The package inventory contains an unsafe relative path.")
        size = entry.get("size_bytes")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ExecutionBudgetError("Package inventory sizes must be non-negative integer bytes.")
        key = path.casefold()
        if key in inventory:
            raise ExecutionBudgetError("The package inventory contains duplicate or case-colliding paths.")
        inventory[key] = entry

    result: dict[str, int] = {}
    for map_entry in plan["maps"]:
        if not isinstance(map_entry, dict) or not isinstance(map_entry.get("layers"), list):
            raise ExecutionBudgetError("The APRX plan contains a malformed map/layer inventory.")
        for layer in map_entry["layers"]:
            if not isinstance(layer, dict):
                raise ExecutionBudgetError("The APRX plan contains a malformed layer entry.")
            if layer.get("action") != "add_layer":
                continue
            source = layer.get("source")
            if not isinstance(source, dict) or source.get("status") != "matched":
                raise ExecutionBudgetError("Only verified FileGDB layers can receive workspace size estimates.")

            raw_workspaces = [value for value in (layer.get("workspace"), source.get("workspace")) if value is not None]
            if not raw_workspaces or any(not isinstance(value, str) or not value for value in raw_workspaces):
                raise ExecutionBudgetError("A selected layer has no matched workspace path.")
            workspaces = [value.replace("\\", "/") for value in raw_workspaces]
            if len({value.casefold() for value in workspaces}) != 1:
                raise ExecutionBudgetError("The selected layer and matched source disagree about the workspace path.")
            workspace = workspaces[0]
            parts = workspace.split("/")
            if workspace.startswith("/") or any(part in ("", ".", "..") for part in parts) or ":" in parts[0] or not workspace.casefold().endswith(".gdb"):
                raise ExecutionBudgetError("A selected layer has an unsafe or non-FileGDB workspace path.")

            node_key = layer.get("node_key")
            if not isinstance(node_key, str) or not node_key:
                raise ExecutionBudgetError("A selected layer has no stable node key.")
            if node_key in result:
                raise ExecutionBudgetError("A stable layer node key is reused by multiple selected layers.")

            prefix = workspace.casefold().rstrip("/") + "/"
            members = [entry for path, entry in inventory.items() if path.startswith(prefix)]
            if not members:
                raise ExecutionBudgetError("The package inventory has no files for a selected FileGDB workspace.")
            if any(entry.get("type") != "File geodatabase component" for entry in members):
                raise ExecutionBudgetError("A selected workspace contains an inventory member not classified as a FileGDB component.")
            result[node_key] = sum(entry["size_bytes"] for entry in members)
    return result
