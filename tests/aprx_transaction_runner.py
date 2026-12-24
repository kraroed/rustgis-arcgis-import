"""Test-only per-map transaction lifecycle runner for the fake RustGIS host.

This module is deliberately isolated under tests/. It never imports the plugin host
adapter and cannot send commands to a real RustGIS process.
"""
from __future__ import annotations

from copy import deepcopy
import re
import time
from typing import Any, Callable

from aprx_execution_budget import ExecutionBudgetError, ExecutionDeadline, require_schedule_budget, workspace_upper_bounds_by_node
from arcgis_import.aprx_import_executor import RUSTGIS_MAX_GROUP_DEPTH


class TransactionFailure(RuntimeError):
    pass


_TEMP_OWNER = "kraroed.rustgis-arcgis-import"
_RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_TEMP_FILE_RE = re.compile(r"^transaction-[0-9]{1,4}\.rgismap$")


def recover_stale_temp_runs(
    host: Any,
    *,
    temp_root: str = "/fake-temp",
    now_epoch: float | None = None,
    stale_after_seconds: int = 24 * 60 * 60,
) -> list[dict[str, str]]:
    """Remove only old, manifest-owned files in the exact importer temp namespace.

    This is a test-only policy model. A real implementation must additionally use
    canonical filesystem paths, lstat/no-follow checks, exclusive marker creation,
    and reject symlinks/reparse points before deleting anything.
    """
    now = time.time() if now_epoch is None else now_epoch
    namespace = f"{temp_root.rstrip('/')}/rustgis-arcgis-import"
    results: list[dict[str, str]] = []
    for directory, manifest in list(getattr(host, "temp_runs", {}).items()):
        if not isinstance(directory, str) or not isinstance(manifest, dict):
            continue
        run_id = manifest.get("run_id")
        if manifest.get("owner") != _TEMP_OWNER or manifest.get("schema_version") != 1 or not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
            continue
        expected_directory = f"{namespace}/{run_id}"
        if directory != expected_directory:
            continue
        created_at = manifest.get("created_at")
        if not isinstance(created_at, (int, float)) or now - created_at < stale_after_seconds:
            continue
        files = manifest.get("files")
        if not isinstance(files, list) or not all(isinstance(path, str) for path in files):
            results.append({"run_id": run_id, "state": "refused_malformed_manifest"})
            continue
        prefix = expected_directory + "/"
        safe_files = all(
            path.startswith(prefix)
            and "/" not in path[len(prefix):]
            and _TEMP_FILE_RE.fullmatch(path[len(prefix):])
            for path in files
        )
        if not safe_files or len(files) != len(set(files)):
            results.append({"run_id": run_id, "state": "refused_unsafe_file_inventory"})
            continue
        # The writer records the exact destination before calling map.save so a
        # process kill cannot leave an untracked file. A listed path may therefore
        # legitimately be absent when termination happened before the write.
        # Refuse only when the fake filesystem contains a file not owned by the manifest.
        actual_files = {path for path in host.saved_maps if path.startswith(expected_directory + "/")}
        if not actual_files.issubset(set(files)):
            results.append({"run_id": run_id, "state": "refused_inventory_mismatch"})
            continue
        for path in files:
            host.saved_maps.pop(path, None)
        host.temp_runs.pop(directory, None)
        results.append({"run_id": run_id, "state": "recovered"})
    return results


class _DeadlineHost:
    """Guard every fake-host request and keep cleanup inside its reserved budget."""

    def __init__(
        self,
        host: Any,
        calibration: dict[str, Any],
        source_bytes_by_node: dict[str, int],
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._host = host
        self._calibration = calibration
        self._source_bytes_by_node = source_bytes_by_node
        self._clock = time.monotonic if clock is None else clock
        self._deadline = ExecutionDeadline(
            deadline_seconds=calibration.get("deadline_seconds"),
            cleanup_reserve_seconds=calibration.get("cleanup_reserve_seconds"),
            clock=self._clock,
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self._host, name)

    @property
    def deadline(self) -> ExecutionDeadline:
        return self._deadline

    def call(
        self,
        command: str,
        params: dict[str, Any] | None = None,
        *,
        cleanup: bool = False,
        node_key: str | None = None,
    ) -> Any:
        costs = self._calibration.get("seconds_per_command")
        if not isinstance(costs, dict) or command not in costs:
            raise ExecutionBudgetError(f"No measured upper-bound calibration exists for host command {command}.")
        upper_bound = costs[command]
        if isinstance(upper_bound, bool) or not isinstance(upper_bound, (int, float)) or upper_bound < 0:
            raise ExecutionBudgetError(f"Invalid upper-bound calibration for host command {command}.")
        upper_bound = float(upper_bound)
        if command == "layer.addData":
            if not isinstance(node_key, str) or node_key not in self._source_bytes_by_node:
                raise ExecutionBudgetError("A layer host call has no defensible source-size estimate.")
            size = self._source_bytes_by_node[node_key]
            throughput = self._calibration.get("layer_add_bytes_per_second")
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise ExecutionBudgetError("Layer source-size estimates must be non-negative integer bytes.")
            if isinstance(throughput, bool) or not isinstance(throughput, (int, float)) or throughput <= 0:
                raise ExecutionBudgetError("A positive measured layer-add throughput is required.")
            upper_bound += size / float(throughput)

        self._deadline.require_time_for(command, upper_bound, cleanup=cleanup)
        started = self._clock()
        response = self._host.call(command, params)
        elapsed = max(0.0, self._clock() - started)
        if elapsed > upper_bound:
            raise ExecutionBudgetError(
                f"Host command {command} exceeded its calibrated upper bound "
                f"({elapsed:.2f}s elapsed; {upper_bound:.2f}s allowed).",
                host_call_started=True,
            )
        return response


def _host_call(
    host: Any,
    command: str,
    params: dict[str, Any] | None = None,
    *,
    cleanup: bool = False,
    node_key: str | None = None,
) -> Any:
    if isinstance(host, _DeadlineHost):
        return host.call(command, params, cleanup=cleanup, node_key=node_key)
    return host.call(command, params)


def _records_by_id(records: Any, label: str) -> dict[Any, dict[str, Any]]:
    if not isinstance(records, list):
        raise TransactionFailure(f"Host returned a malformed {label} inventory.")
    result: dict[Any, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise TransactionFailure(f"Host returned a malformed {label} record.")
        identity = record.get("id")
        if isinstance(identity, bool) or not isinstance(identity, int) or identity < 0:
            raise TransactionFailure(f"Host returned a {label} record without a valid numeric ID.")
        if identity in result:
            raise TransactionFailure(f"Host returned duplicate {label} IDs.")
        result[identity] = deepcopy(record)
    return result


def _table_inventory_changes(
    original: dict[Any, dict[str, Any]], current: dict[Any, dict[str, Any]]
) -> tuple[list[Any], list[Any], list[Any]]:
    original_ids, current_ids = set(original), set(current)
    added = sorted(current_ids - original_ids, key=str)
    removed = sorted(original_ids - current_ids, key=str)
    changed = sorted(
        (identity for identity in original_ids & current_ids if original[identity] != current[identity]),
        key=str,
    )
    return added, removed, changed


def _expected_group_structure(
    operations: list[dict[str, Any]], group_ids: dict[str, int], layer_ids: dict[str, int]
) -> dict[int, dict[str, Any]]:
    """Derive direct layer membership and parent IDs from one map transaction."""
    expected: dict[int, dict[str, Any]] = {}
    for operation in operations:
        command = operation.get("command")
        if command == "group.add":
            node_key = operation.get("node_key")
            if node_key not in group_ids:
                raise TransactionFailure("Group structure schedule has no owned group ID.")
            parent_key = operation.get("parent_key")
            direct = operation.get("layer_node_keys", [])
            if not isinstance(direct, list) or any(key not in layer_ids for key in direct):
                raise TransactionFailure("Group structure schedule references an unknown layer.")
            raw_name = operation.get("name") or "Group"
            if not isinstance(raw_name, str):
                raise TransactionFailure("Group structure schedule has a non-text group name.")
            expected[group_ids[node_key]] = {
                "name": raw_name.strip(),
                "parent": group_ids.get(parent_key),
                "layers": set(layer_ids[key] for key in direct),
            }
        elif command == "group.setParent":
            group_key = operation.get("group_node_key")
            parent_key = operation.get("parent_node_key")
            if group_key not in group_ids:
                raise TransactionFailure("Group structure schedule references an unknown group.")
            if group_key not in {op.get("node_key") for op in operations if op.get("command") == "group.add"}:
                raise TransactionFailure("Group structure schedule references a group that was not added.")
            expected[group_ids[group_key]]["parent"] = group_ids.get(parent_key)
    return expected


def _group_structure_mismatches(
    actual_groups: dict[Any, dict[str, Any]], expected: dict[int, dict[str, Any]]
) -> list[str]:
    mismatches: list[str] = []
    for group_id, structure in expected.items():
        actual = actual_groups.get(group_id)
        if not isinstance(actual, dict):
            mismatches.append(f"group {group_id} is missing")
            continue
        actual_parent = actual.get("parent")
        expected_parent = structure["parent"]
        if (
            (actual_parent is not None and (isinstance(actual_parent, bool) or not isinstance(actual_parent, int)))
            or actual_parent != expected_parent
        ):
            mismatches.append(f"group {group_id} parent mismatch")
        if actual.get("name") != structure["name"]:
            mismatches.append(f"group {group_id} name mismatch")
        actual_layers = actual.get("layers")
        expected_layers = structure["layers"]
        if (
            not isinstance(actual_layers, list)
            or any(isinstance(identity, bool) or not isinstance(identity, int) for identity in actual_layers)
            or len(actual_layers) != len(expected_layers)
            or set(actual_layers) != expected_layers
        ):
            mismatches.append(f"group {group_id} direct layer membership mismatch")
    return mismatches


def _outline_path(operation: dict[str, Any]) -> tuple[int, ...]:
    raw = operation.get("order_path")
    if (
        not isinstance(raw, list)
        or not raw
        or any(isinstance(index, bool) or not isinstance(index, int) or index < 0 for index in raw)
    ):
        raise TransactionFailure("Outline schedule contains a missing or unsafe order path.")
    return tuple(raw)


def _expected_outline_from_operations(
    operations: list[dict[str, Any]], group_ids: dict[str, int], layer_ids: dict[str, int]
) -> tuple[Any, ...]:
    """Build the planned top-first outline from bottom-to-top CIM order paths."""
    nodes: dict[str, dict[str, Any]] = {}
    for operation in operations:
        command = operation.get("command")
        if command == "layer.addData":
            node_key = operation.get("node_key")
            if node_key not in layer_ids:
                raise TransactionFailure("Outline schedule references an unknown layer.")
            if node_key in nodes:
                raise TransactionFailure("Outline schedule duplicates a layer node.")
            nodes[node_key] = {
                "kind": "layer", "id": layer_ids[node_key], "parent": None,
                "order_path": _outline_path(operation),
            }
        elif command == "group.add":
            node_key = operation.get("node_key")
            if node_key not in group_ids:
                raise TransactionFailure("Outline schedule references an unknown group.")
            if node_key in nodes:
                raise TransactionFailure("Outline schedule duplicates a group node.")
            nodes[node_key] = {
                "kind": "group", "id": group_ids[node_key],
                "parent": operation.get("parent_key"),
                "order_path": _outline_path(operation),
            }
            direct_layers = operation.get("layer_node_keys", [])
            if not isinstance(direct_layers, list):
                raise TransactionFailure("Outline schedule has an invalid direct-layer list.")
            for layer_key in direct_layers:
                if layer_key not in nodes or nodes[layer_key]["kind"] != "layer":
                    raise TransactionFailure("Outline schedule references a layer before it is added.")
                if nodes[layer_key]["parent"] not in (None, node_key):
                    raise TransactionFailure("Outline schedule assigns a layer to multiple groups.")
                nodes[layer_key]["parent"] = node_key
        elif command == "group.setParent":
            group_key = operation.get("group_node_key")
            if group_key not in nodes or nodes[group_key]["kind"] != "group":
                raise TransactionFailure("Outline schedule reparents an unknown group.")
            nodes[group_key]["parent"] = operation.get("parent_node_key")

    children: dict[str | None, list[str]] = {}
    for node_key, node in nodes.items():
        parent_key = node["parent"]
        path = node["order_path"]
        if parent_key is None:
            if len(path) != 1:
                raise TransactionFailure("Top-level outline path has an unexpected depth.")
        else:
            parent = nodes.get(parent_key)
            if parent is None or parent["kind"] != "group":
                raise TransactionFailure("Outline node has an unknown or non-group parent.")
            if path[:-1] != parent["order_path"]:
                raise TransactionFailure("Outline path does not match its declared parent.")
        children.setdefault(parent_key, []).append(node_key)

    for siblings in children.values():
        paths = [nodes[key]["order_path"] for key in siblings]
        if len(paths) != len(set(paths)):
            raise TransactionFailure("Outline schedule has duplicate sibling order paths.")
        siblings.sort(key=lambda key: nodes[key]["order_path"], reverse=True)

    def build(parent_key: str | None, ancestors: frozenset[str] = frozenset()) -> tuple[Any, ...]:
        result = []
        for node_key in children.get(parent_key, []):
            node = nodes[node_key]
            if node["kind"] == "group":
                if node_key in ancestors:
                    raise TransactionFailure("Outline schedule contains a group cycle.")
                result.append((
                    "group", node["id"],
                    build(node_key, ancestors | {node_key}),
                ))
            else:
                result.append(("layer", node["id"]))
        return tuple(result)

    return build(None)


def _rustgis_outline_tree(
    layer_order: list[int], group_inventory: dict[Any, dict[str, Any]]
) -> tuple[Any, ...]:
    """Port RustGIS v0.11.0 Map::outline using info.project's layer/group fields."""
    if (
        not isinstance(layer_order, list)
        or any(isinstance(identity, bool) or not isinstance(identity, int) or identity < 0 for identity in layer_order)
    ):
        raise TransactionFailure("Project outline has a missing or malformed layer ID.")
    if len(layer_order) != len(set(layer_order)):
        raise TransactionFailure("Project outline contains duplicate layer IDs.")

    group_chains: dict[int, list[int]] = {}
    for group_id, group in group_inventory.items():
        if isinstance(group_id, bool) or not isinstance(group_id, int) or group_id < 0:
            raise TransactionFailure("Project outline has a missing or malformed group ID.")
        chain = [group_id]
        seen = {group_id}
        parent_id = group.get("parent")
        while parent_id is not None:
            if isinstance(parent_id, bool) or not isinstance(parent_id, int):
                raise TransactionFailure("Project outline has a malformed group parent ID.")
            if parent_id in seen or parent_id not in group_inventory:
                raise TransactionFailure("Project outline has a cyclic or missing group parent.")
            if len(chain) >= RUSTGIS_MAX_GROUP_DEPTH:
                raise TransactionFailure(
                    f"Project outline exceeds RustGIS's {RUSTGIS_MAX_GROUP_DEPTH}-level group depth."
                )
            chain.append(parent_id)
            seen.add(parent_id)
            parent_id = group_inventory[parent_id].get("parent")
        group_chains[group_id] = chain

    layer_order_set = set(layer_order)
    layer_chains: dict[int, list[int]] = {}
    for group_id, group in group_inventory.items():
        children = group.get("layers")
        if not isinstance(children, list):
            raise TransactionFailure("Project outline has an invalid group child list.")
        seen_children: set[int] = set()
        for layer_id in children:
            if isinstance(layer_id, bool) or not isinstance(layer_id, int) or layer_id not in layer_order_set:
                raise TransactionFailure("Project outline references a missing or malformed layer ID.")
            if layer_id in seen_children:
                raise TransactionFailure("Project outline contains duplicate layer membership.")
            seen_children.add(layer_id)
            if layer_id in layer_chains and layer_chains[layer_id] != group_chains[group_id]:
                raise TransactionFailure("Project outline assigns a layer to multiple groups.")
            layer_chains.setdefault(layer_id, group_chains[group_id])

    def outline_items(parent_id: int | None) -> list[tuple[str, int]]:
        items: list[tuple[str, int]] = []
        seen: set[tuple[str, int]] = set()
        for layer_id in layer_order:
            chain = layer_chains.get(layer_id)
            if parent_id is None:
                item = ("group", chain[-1]) if chain else ("layer", layer_id)
            else:
                if chain is None or parent_id not in chain:
                    continue
                index = chain.index(parent_id)
                item = ("layer", layer_id) if index == 0 else ("group", chain[index - 1])
            if item not in seen:
                seen.add(item)
                items.append(item)

        for group_id, group in group_inventory.items():
            chain = group_chains[group_id]
            if parent_id is None:
                here = chain[-1] == group_id
            else:
                here = group.get("parent") == parent_id and group_id != parent_id
            item = ("group", group_id)
            if here and item not in seen:
                seen.add(item)
                items.append(item)
        return items

    def build(parent_id: int | None, ancestors: frozenset[int] = frozenset()) -> tuple[Any, ...]:
        result = []
        for kind, identity in outline_items(parent_id):
            if kind == "group":
                if identity in ancestors:
                    raise TransactionFailure("Project outline contains a group cycle.")
                result.append((
                    "group", identity,
                    build(identity, ancestors | {identity}),
                ))
            else:
                result.append(("layer", identity))
        return tuple(result)

    return build(None)


def _map_inventory(host: Any, *, cleanup: bool = False) -> dict[str, Any]:
    info = _host_call(host, "info.project", cleanup=cleanup)
    names = info.get("maps")
    active = info.get("activeMap")
    if not isinstance(names, list) or not all(isinstance(x, str) for x in names):
        raise TransactionFailure("Host returned a malformed map inventory.")
    if not isinstance(active, str) or active not in names:
        raise TransactionFailure("Host returned an invalid active-map identity.")
    return {
        "maps": list(names),
        "active": active,
        "layers": _records_by_id(info.get("layers", []), "layer"),
        "groups": _records_by_id(info.get("groups", []), "group"),
        "tables": _records_by_id(info.get("tables", []), "table"),
    }


def _snapshot_all_maps(host: Any) -> dict[str, Any]:
    """Collect per-map layers/groups and project-global tables from info.project."""
    before = _map_inventory(host)
    inventories: dict[str, Any] = {}
    try:
        for name in before["maps"]:
            _host_call(host, "map.activate", {"name": name})
            info = _host_call(host, "info.project")
            if info.get("activeMap") != name:
                raise TransactionFailure("Host did not activate the requested map.")
            inventories[name] = {
                "layers": _records_by_id(info.get("layers", []), "layer"),
                "groups": _records_by_id(info.get("groups", []), "group"),
            }
    finally:
        _host_call(host, "map.activate", {"name": before["active"]}, cleanup=True)
    return {
        "maps": before["maps"],
        "active": before["active"],
        "inventories": inventories,
        "tables": before["tables"],
    }


def _casefold_set(values: list[str]) -> set[str]:
    return {value.casefold() for value in values}


class FakeHostTransactionRunner:
    """Execute a validated schedule only against the injected test fake host."""

    def __init__(self, host: Any, temp_root: str = "/fake-temp", run_id: str = "run-0001", *, clock: Callable[[], float] | None = None):
        if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
            raise ValueError("run_id must be a short lowercase alphanumeric/hyphen token.")
        self._raw_host = host
        self.host = host
        self.clock = clock
        self.temp_root = temp_root.rstrip("/") or "/fake-temp"
        self.run_id = run_id
        self.run_directory = f"{self.temp_root}/rustgis-arcgis-import/{run_id}"
        self.manifest_path = self.run_directory
        self.temp_recovery = recover_stale_temp_runs(host, temp_root=self.temp_root)

    def _cleanup_staging(self, name: str, original_names: list[str], *, cleanup_mode: bool = False) -> str:
        current = _map_inventory(self.host, cleanup=cleanup_mode)["maps"]
        if name.casefold() in _casefold_set(original_names):
            return "refused_not_transaction_owned"
        exact = [item for item in current if item == name]
        if not exact:
            return "already_absent"
        if len(current) <= 1:
            return "refused_last_map"
        try:
            _host_call(self.host, "map.remove", {"name": name}, cleanup=cleanup_mode)
        except Exception:
            # A host may report an error after applying the mutation. Verify the
            # exact owned name before deciding whether cleanup actually failed.
            after_error = _map_inventory(self.host, cleanup=cleanup_mode)["maps"]
            if name not in after_error:
                return "removed_after_error"
            raise
        after = _map_inventory(self.host, cleanup=cleanup_mode)["maps"]
        return "removed" if name not in after else "still_present"

    def _cleanup_added_project_table(
        self, identity: Any, original_tables: dict[Any, Any], current_inventory: dict[str, Any]
    ) -> str:
        """Remove one newly added table by exact ID and verify the rest of the project is unchanged."""
        added, removed, changed = _table_inventory_changes(original_tables, current_inventory["tables"])
        if added != [identity] or removed or changed:
            return "manual_review_required: table inventory is not exactly one owned addition"
        command_error = None
        try:
            _host_call(self.host, "table.remove", {"table": identity}, cleanup=True)
        except Exception as exc:
            command_error = exc
        try:
            after = _map_inventory(self.host, cleanup=True)
        except Exception as exc:
            return f"verification_failed: {exc}"
        if (
            after["maps"] == current_inventory["maps"]
            and after["active"] == current_inventory["active"]
            and after["layers"] == current_inventory["layers"]
            and after["groups"] == current_inventory["groups"]
            and after["tables"] == original_tables
        ):
            return "removed_after_error" if command_error else "removed"
        if command_error:
            return f"remove_failed: {command_error}"
        return "verification_failed: project inventory did not return to the expected state"

    def _restore_active(self, original_active: str) -> str:
        names = _map_inventory(self.host, cleanup=True)["maps"]
        if original_active not in names:
            return "original_active_map_missing"
        _host_call(self.host, "map.activate", {"name": original_active}, cleanup=True)
        return "restored" if _map_inventory(self.host, cleanup=True)["active"] == original_active else "not_restored"

    def run(
        self,
        schedule: dict[str, Any],
        *,
        budget_calibration: dict[str, Any] | None = None,
        source_bytes_by_node: dict[str, int] | None = None,
        source_plan: dict[str, Any] | None = None,
        package_files: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(schedule, dict) or schedule.get("execution_enabled") is not False:
            raise ValueError("The runner accepts only an explicitly disabled, test schedule.")
        transactions = schedule.get("transactions")
        operations = schedule.get("operations")
        if not isinstance(transactions, list) or not isinstance(operations, list):
            raise ValueError("The schedule transaction/operation inventory is malformed.")

        budget_estimate = None
        if budget_calibration is not None:
            if source_bytes_by_node is not None and (source_plan is not None or package_files is not None):
                raise ValueError("Supply explicit source sizes or a plan plus package inventory, not both.")
            if (source_plan is None) != (package_files is None):
                raise ValueError("A source plan and package file inventory must be supplied together.")
            if source_plan is not None and package_files is not None:
                source_bytes_by_node = workspace_upper_bounds_by_node(source_plan, package_files)
            self.host = _DeadlineHost(
                self._raw_host,
                budget_calibration,
                source_bytes_by_node or {},
                clock=self.clock,
            )

            # Read only the map count first. An over-budget plan must be refused
            # before map.activate, map.new, or any other project-state mutation.
            inventory = _host_call(self.host, "info.project")
            names = inventory.get("maps") if isinstance(inventory, dict) else None
            if not isinstance(names, list) or not names or not all(isinstance(name, str) for name in names):
                raise ValueError("Cannot estimate the execution budget from a malformed map inventory.")
            budget_estimate = require_schedule_budget(
                schedule,
                existing_map_count=len(names),
                source_bytes_by_node=source_bytes_by_node or {},
                calibration=budget_calibration,
            )

        original = _snapshot_all_maps(self.host)
        original_tables = original["tables"]
        self.host.temp_runs[self.manifest_path] = {
            "owner": _TEMP_OWNER,
            "schema_version": 1,
            "run_id": self.run_id,
            "created_at": time.time(),
            "files": [],
        }
        results: list[dict[str, Any]] = []
        committed_names: list[str] = []

        for index, transaction in enumerate(transactions):
            start, end = transaction.get("operation_start"), transaction.get("operation_end")
            if not isinstance(start, int) or not isinstance(end, int) or not (0 <= start < end <= len(operations)):
                raise ValueError("A transaction has an invalid operation range.")
            owned_ops = operations[start:end]
            map_key = transaction.get("map_key")
            if not owned_ops or any(op.get("map_key") != map_key for op in owned_ops):
                raise ValueError("A transaction contains operations owned by another map.")
            if owned_ops[0].get("command") != "map.new":
                raise ValueError("A map transaction must begin with map.new.")

            before_names = _map_inventory(self.host)["maps"]
            staging_name: str | None = None
            saved_path = f"{self.run_directory}/transaction-{index}.rgismap"
            layer_ids: dict[str, int] = {}
            group_ids: dict[str, int] = {}
            state = "staging"
            imported_name: str | None = None
            failure: str | None = None
            cleanup = "not_required"
            imported_unverified = False
            import_started = False
            before_import_inventory: dict[str, Any] | None = None
            cleanup_attempted = False
            temporary_cleanup = "not_required"
            unexpected_table_ids: set[Any] = set()
            removed_table_ids: set[Any] = set()
            changed_table_ids: set[Any] = set()
            cleaned_up_table_ids: set[Any] = set()
            project_global_recovery_required = False
            project_global_inventory_verified = True
            table_cleanup_attempted = False
            layer_add_started = False

            try:
                for operation in owned_ops:
                    command = operation["command"]
                    if command == "map.new":
                        response = _host_call(self.host, "map.new", {"name": operation["name"]})
                        if not isinstance(response, dict) or not isinstance(response.get("name"), str):
                            raise TransactionFailure("map.new returned no exact created map name.")
                        candidate = response["name"]
                        if candidate.casefold() in _casefold_set(before_names):
                            raise TransactionFailure("map.new returned a pre-existing map name.")
                        after_names = _map_inventory(self.host)["maps"]
                        if after_names.count(candidate) != 1 or candidate not in after_names:
                            raise TransactionFailure("The created staging map is not uniquely present.")
                        staging_name = candidate

                    elif command == "layer.addData":
                        if staging_name is None:
                            raise TransactionFailure("A layer operation has no owned staging map.")
                        before_add = _map_inventory(self.host)
                        if before_add["active"] != staging_name:
                            raise TransactionFailure("The selected layer's staging map is not active.")
                        if before_add["tables"] != original_tables:
                            added, removed, changed = _table_inventory_changes(original_tables, before_add["tables"])
                            unexpected_table_ids.update(added)
                            removed_table_ids.update(removed)
                            changed_table_ids.update(changed)
                            project_global_recovery_required = True
                            raise TransactionFailure("Project-global table inventory changed before layer.addData.")
                        before_layer_ids = set(before_add["layers"])
                        before_group_ids = set(before_add["groups"])
                        layer_add_started = True
                        response = _host_call(self.host, "layer.addData", {
                            "path": operation["path"], "layer": operation["layer"],
                            "name": operation.get("name") or operation["layer"],
                        }, node_key=operation.get("node_key"))
                        after_add = _map_inventory(self.host)
                        added_tables, removed_tables, changed_tables = _table_inventory_changes(
                            original_tables, after_add["tables"]
                        )
                        unexpected_table_ids.update(added_tables)
                        removed_table_ids.update(removed_tables)
                        changed_table_ids.update(changed_tables)
                        if added_tables or removed_tables or changed_tables:
                            if added_tables and not removed_tables and not changed_tables and len(added_tables) == 1:
                                table_cleanup_attempted = True
                                table_cleanup = self._cleanup_added_project_table(
                                    added_tables[0], original_tables, after_add
                                )
                                if table_cleanup in {"removed", "removed_after_error"}:
                                    cleaned_up_table_ids.add(added_tables[0])
                                    if table_cleanup == "removed_after_error":
                                        raise TransactionFailure(
                                            "layer.addData added an unexpected table; table.remove response was lost, "
                                            "but info.project verified exact-ID removal."
                                        )
                                    raise TransactionFailure(
                                        "layer.addData added an unexpected project-global table; it was removed by exact ID."
                                    )
                                if table_cleanup.startswith(("inventory_failed:", "verification_failed:")):
                                    project_global_inventory_verified = False
                            project_global_recovery_required = True
                            raise TransactionFailure(
                                f"layer.addData changed project-global tables; exact-ID cleanup result: {table_cleanup}."
                            )
                        new_layer_ids = set(after_add["layers"]) - before_layer_ids
                        removed_layer_ids = before_layer_ids - set(after_add["layers"])
                        changed_layers = any(
                            before_add["layers"][identity] != after_add["layers"].get(identity)
                            for identity in before_layer_ids & set(after_add["layers"])
                        )
                        if removed_layer_ids or changed_layers or before_group_ids != set(after_add["groups"]):
                            raise TransactionFailure("layer.addData removed or changed pre-existing staging resources.")
                        if after_add["maps"] != before_add["maps"] or after_add["active"] != staging_name:
                            raise TransactionFailure("layer.addData changed the map inventory or active map.")
                        ids = response.get("layers") if isinstance(response, dict) else None
                        primary = response.get("layer") if isinstance(response, dict) else None
                        response_tables = response.get("tables", []) if isinstance(response, dict) else None
                        if (
                            not isinstance(ids, list) or len(ids) != 1
                            or isinstance(ids[0], bool) or not isinstance(ids[0], int)
                            or isinstance(primary, bool) or not isinstance(primary, int) or primary != ids[0]
                        ):
                            raise TransactionFailure(
                                "layer.addData must return exactly one owned layer ID in its response."
                            )
                        if response_tables not in ([], None):
                            project_global_recovery_required = True
                            for table in response_tables if isinstance(response_tables, list) else []:
                                if isinstance(table, (int, str)) and not isinstance(table, bool):
                                    unexpected_table_ids.add(table)
                                elif isinstance(table, dict) and table.get("id") is not None:
                                    unexpected_table_ids.add(table["id"])
                            raise TransactionFailure(
                                "layer.addData reported project-global tables; exact table recovery is required."
                            )
                        if len(new_layer_ids) != 1 or ids[0] not in new_layer_ids:
                            raise TransactionFailure(
                                "layer.addData response did not match the exact before/after layer inventory diff."
                            )
                        layer_ids[operation["node_key"]] = ids[0]
                        layer_add_started = False

                    elif command == "group.add":
                        if staging_name is None:
                            raise TransactionFailure("A group operation has no owned staging map.")
                        direct = operation.get("layer_node_keys", [])
                        if any(key not in layer_ids for key in direct):
                            raise TransactionFailure("A group references a layer ID that was not created.")
                        parent_key = operation.get("parent_key")
                        if parent_key is not None and parent_key not in group_ids:
                            raise TransactionFailure("A nested group parent has not been created.")
                        response = _host_call(self.host, "group.add", {
                            "name": operation.get("name") or "Group",
                            "parent": group_ids.get(parent_key),
                            "layers": [layer_ids[key] for key in direct],
                        })
                        group_id = response.get("group") if isinstance(response, dict) else None
                        if isinstance(group_id, bool) or not isinstance(group_id, int):
                            raise TransactionFailure("group.add returned no owned numeric group ID.")
                        group_ids[operation["node_key"]] = group_id

                    elif command == "group.setParent":
                        group_key = operation.get("group_node_key")
                        parent_key = operation.get("parent_node_key")
                        before_key = operation.get("before_node_key")
                        if group_key not in group_ids:
                            raise TransactionFailure("group.setParent references an unknown group.")
                        if parent_key is not None and parent_key not in group_ids:
                            raise TransactionFailure("group.setParent references an unknown parent.")
                        anchor = group_ids.get(before_key, layer_ids.get(before_key)) if before_key else None
                        _host_call(self.host, "group.setParent", {
                            "group": group_ids[group_key],
                            "parent": group_ids.get(parent_key),
                            "before": anchor,
                        })
                    else:
                        raise TransactionFailure(f"Unsupported fake-host operation: {command}")

                if staging_name is None:
                    raise TransactionFailure("The transaction did not create a staging map.")
                staged_inventory = _map_inventory(self.host)
                if staged_inventory["active"] != staging_name:
                    raise TransactionFailure("Staging map is not active before save.")
                expected_layer_ids = set(layer_ids.values())
                expected_group_ids = set(group_ids.values())
                if set(staged_inventory["layers"]) != expected_layer_ids:
                    raise TransactionFailure("Staging layer ID set does not match transaction-owned IDs.")
                if set(staged_inventory["groups"]) != expected_group_ids:
                    raise TransactionFailure("Staging group ID set does not match transaction-owned IDs.")
                expected_group_structure = _expected_group_structure(owned_ops, group_ids, layer_ids)
                group_mismatches = _group_structure_mismatches(
                    staged_inventory["groups"], expected_group_structure
                )
                if group_mismatches:
                    raise TransactionFailure(
                        "Staging group structure failed verification: " + "; ".join(group_mismatches)
                    )
                expected_outline = _expected_outline_from_operations(owned_ops, group_ids, layer_ids)
                staged_outline = _rustgis_outline_tree(
                    list(staged_inventory["layers"]), staged_inventory["groups"]
                )
                if staged_outline != expected_outline:
                    raise TransactionFailure("Staging mixed layer/group outline failed verification.")
                if staged_inventory["tables"] != original_tables:
                    added, removed, changed = _table_inventory_changes(
                        original_tables, staged_inventory["tables"]
                    )
                    unexpected_table_ids.update(added)
                    removed_table_ids.update(removed)
                    changed_table_ids.update(changed)
                    project_global_recovery_required = True
                    raise TransactionFailure("Staging map changed the project-global standalone-table inventory.")

                # Record the exact intended file before writing so a process kill
                # cannot leave an untracked file outside the recovery manifest.
                self.host.temp_runs[self.manifest_path]["files"].append(saved_path)
                _host_call(self.host, "map.save", {"path": saved_path, "map": staging_name})
                cleanup_attempted = True
                cleanup = self._cleanup_staging(staging_name, before_names)
                if cleanup not in {"removed", "removed_after_error"}:
                    raise TransactionFailure(f"Staging map cleanup did not complete: {cleanup}")
                state = "staged_saved"

                before_import_inventory = _map_inventory(self.host)
                import_started = True
                imported = _host_call(self.host, "map.import", {"path": saved_path})
                names = imported.get("maps") if isinstance(imported, dict) else None
                after_import_inventory = _map_inventory(self.host)
                after_import = after_import_inventory["maps"]
                added_tables, removed_tables, changed_tables = _table_inventory_changes(
                    original_tables, after_import_inventory["tables"]
                )
                unexpected_table_ids.update(added_tables)
                removed_table_ids.update(removed_tables)
                changed_table_ids.update(changed_tables)
                if added_tables or removed_tables or changed_tables:
                    project_global_recovery_required = True
                    raise TransactionFailure("map.import changed the project-global standalone-table inventory.")
                new_names = [
                    name for name in after_import if name not in before_import_inventory["maps"]
                ]
                if not isinstance(names, list) or len(names) != 1 or not isinstance(names[0], str):
                    imported_unverified = bool(new_names)
                    raise TransactionFailure("map.import returned no single exact imported map name.")
                imported_name = names[0]
                if new_names != [imported_name]:
                    imported_unverified = bool(new_names)
                    raise TransactionFailure("Imported map identity does not match the inventory diff.")
                _host_call(self.host, "map.activate", {"name": imported_name})
                verified_inventory = _map_inventory(self.host)
                if verified_inventory["active"] != imported_name:
                    imported_unverified = True
                    raise TransactionFailure("Imported map could not be activated for verification.")
                if set(verified_inventory["layers"]) != expected_layer_ids:
                    imported_unverified = True
                    raise TransactionFailure("Imported map layer ID set failed exact verification.")
                if set(verified_inventory["groups"]) != expected_group_ids:
                    imported_unverified = True
                    raise TransactionFailure("Imported map group ID set failed exact verification.")
                group_mismatches = _group_structure_mismatches(
                    verified_inventory["groups"], expected_group_structure
                )
                if group_mismatches:
                    imported_unverified = True
                    raise TransactionFailure(
                        "Imported map group structure failed verification: " + "; ".join(group_mismatches)
                    )
                verified_outline = _rustgis_outline_tree(
                    list(verified_inventory["layers"]), verified_inventory["groups"]
                )
                if verified_outline != expected_outline:
                    imported_unverified = True
                    raise TransactionFailure("Imported mixed layer/group outline failed verification.")
                if verified_inventory["tables"] != original_tables:
                    added, removed, changed = _table_inventory_changes(
                        original_tables, verified_inventory["tables"]
                    )
                    unexpected_table_ids.update(added)
                    removed_table_ids.update(removed)
                    changed_table_ids.update(changed)
                    project_global_recovery_required = True
                    imported_unverified = True
                    raise TransactionFailure("Imported map changed the project-global standalone-table inventory.")
                state = "committed"
                committed_names.append(imported_name)

            except Exception as exc:
                failure = str(exc)
                if isinstance(exc, ExecutionBudgetError) and not exc.host_call_started:
                    # A pre-call refusal did not attempt the host mutation. Allow
                    # the reserved cleanup pool to retry any pending staging removal.
                    cleanup_attempted = False
                if layer_add_started and not table_cleanup_attempted:
                    # layer.addData may have changed project-global tables before its
                    # response failed or was lost. Inspect before removing the staging map.
                    try:
                        failed_add_inventory = _map_inventory(self.host, cleanup=True)
                        added, removed, changed = _table_inventory_changes(original_tables, failed_add_inventory["tables"])
                        unexpected_table_ids.update(added)
                        removed_table_ids.update(removed)
                        changed_table_ids.update(changed)
                        if added or removed or changed:
                            if added and not removed and not changed and len(added) == 1:
                                table_cleanup_attempted = True
                                table_cleanup = self._cleanup_added_project_table(
                                    added[0], original_tables, failed_add_inventory
                                )
                                if table_cleanup in {"removed", "removed_after_error"}:
                                    cleaned_up_table_ids.add(added[0])
                                    if table_cleanup == "removed_after_error":
                                        failure = f"{failure}; table.remove response was lost, but info.project verified exact-ID removal"
                                else:
                                    project_global_recovery_required = True
                                    failure = f"{failure}; exact-ID table cleanup result: {table_cleanup}"
                                    if table_cleanup.startswith(("inventory_failed:", "verification_failed:")):
                                        project_global_inventory_verified = False
                            else:
                                project_global_recovery_required = True
                    except Exception as inventory_exc:
                        project_global_inventory_verified = False
                        project_global_recovery_required = True
                        failure = f"{failure}; project-global inventory verification failed: {inventory_exc}"
                if import_started and before_import_inventory is not None:
                    try:
                        now_inventory = _map_inventory(self.host, cleanup=True)
                        now = now_inventory["maps"]
                        added, removed, changed = _table_inventory_changes(
                            original_tables, now_inventory["tables"]
                        )
                        unexpected_table_ids.update(added)
                        removed_table_ids.update(removed)
                        changed_table_ids.update(changed)
                        if added or removed or changed:
                            project_global_recovery_required = True
                        diff = [name for name in now if name not in before_import_inventory["maps"]]
                        response_reported_map = imported_name is not None
                        imported_name = diff[0] if len(diff) == 1 else None
                        if diff or response_reported_map:
                            imported_unverified = True
                            state = "imported_unverified"
                        elif staging_name is not None:
                            if staging_name not in now:
                                cleanup = "already_absent"
                                state = "rolled_back"
                            elif cleanup_attempted:
                                cleanup = "failed"
                                state = "rollback_failed"
                            else:
                                try:
                                    cleanup_attempted = True
                                    cleanup = self._cleanup_staging(staging_name, before_names, cleanup_mode=True)
                                    state = "rolled_back" if cleanup in {"removed", "already_absent", "removed_after_error"} else "rollback_failed"
                                except Exception as cleanup_exc:
                                    cleanup = "failed"
                                    state = "rollback_failed"
                                    failure = f"{failure}; cleanup failed: {cleanup_exc}"
                    except Exception as import_inventory_exc:
                        project_global_inventory_verified = False
                        project_global_recovery_required = True
                        imported_unverified = True
                        state = "imported_unverified"
                        failure = f"{failure}; post-import inventory verification failed: {import_inventory_exc}"
                elif imported_name is not None:
                    imported_unverified = True
                    state = "imported_unverified"
                elif staging_name is not None:
                    try:
                        current_names = _map_inventory(self.host, cleanup=True)["maps"]
                        if staging_name not in current_names:
                            cleanup = "already_absent"
                            state = "rolled_back"
                        elif cleanup_attempted:
                            cleanup = "failed"
                            state = "rollback_failed"
                        else:
                            cleanup_attempted = True
                            cleanup = self._cleanup_staging(staging_name, before_names, cleanup_mode=True)
                            state = "rolled_back" if cleanup in {"removed", "already_absent", "removed_after_error"} else "rollback_failed"
                    except Exception as cleanup_exc:
                        cleanup = "failed"
                        state = "rollback_failed"
                        failure = f"{failure}; cleanup failed: {cleanup_exc}"
                else:
                    # A command may have mutated before its response was lost. A map
                    # inventory diff is diagnostic only; without the returned exact
                    # identity it is not safe to guess a cleanup target.
                    now = _map_inventory(self.host, cleanup=True)["maps"]
                    diff = [name for name in now if name not in before_names]
                    if diff:
                        state = "recovery_required"
                    else:
                        state = "failed_before_mutation"

            finally:
                if getattr(self.host, "process_terminated", False):
                    # RustGIS killed the process; its finally block would not run.
                    temporary_cleanup = "not_run_process_terminated"
                else:
                    try:
                        removed = self.host.saved_maps.pop(saved_path, None)
                        manifest = self.host.temp_runs.get(self.manifest_path)
                        if manifest is not None and saved_path in manifest.get("files", []):
                            manifest["files"].remove(saved_path)
                        temporary_cleanup = "removed" if removed is not None else "already_absent"
                    except Exception as cleanup_exc:
                        temporary_cleanup = f"failed: {cleanup_exc}"

            if project_global_recovery_required and state in {"rolled_back", "failed_before_mutation"}:
                # The staging map can be removed, but project-global table side
                # effects are not owned by that map and must never be guessed away.
                state = "recovery_required"

            results.append({
                "transaction_key": transaction.get("transaction_key"),
                "map_key": map_key,
                "state": state,
                "staging_map": staging_name,
                "imported_map": imported_name,
                "imported_unverified": imported_unverified,
                "cleanup": cleanup,
                "temporary_cleanup": temporary_cleanup,
                "project_global_recovery_required": project_global_recovery_required,
                "project_global_inventory_verified": project_global_inventory_verified,
                "project_global_recovery_status": (
                    "inventory_unverified_manual_review_required" if not project_global_inventory_verified
                    else "manual_review_required" if project_global_recovery_required
                    else "cleaned_up" if cleaned_up_table_ids else "not_required"
                ),
                "project_global_table_changes": {
                    "added_ids": sorted(unexpected_table_ids, key=str),
                    "removed_ids": sorted(removed_table_ids, key=str),
                    "changed_ids": sorted(changed_table_ids, key=str),
                    "cleaned_up_ids": sorted(cleaned_up_table_ids, key=str),
                },
                "failure": failure,
            })

            # A failed map does not prevent later maps from being reported as
            # unstarted; the current runner stops to preserve deterministic scope.
            if state != "committed":
                break

        manifest = self.host.temp_runs.get(self.manifest_path)
        if manifest is not None and not manifest.get("files"):
            self.host.temp_runs.pop(self.manifest_path, None)

        try:
            active_restore = self._restore_active(original["active"])
        except Exception as exc:
            active_restore = f"failed: {exc}"

        for transaction in transactions[len(results):]:
            results.append({
                "transaction_key": transaction.get("transaction_key"),
                "map_key": transaction.get("map_key"),
                "state": "not_started",
                "staging_map": None,
                "imported_map": None,
                "imported_unverified": False,
                "cleanup": "not_required",
                "temporary_cleanup": "not_required",
                "failure": None,
            })

        return {
            "original_maps_preserved": all(name in _map_inventory(self.host, cleanup=True)["maps"] for name in original["maps"]),
            "original_active_map": original["active"],
            "active_map_restoration": active_restore,
            "committed_maps": committed_names,
            "transactions": results,
            "temp_saved_maps_remaining": sorted(self.host.saved_maps),
            "stale_temp_recovery": self.temp_recovery,
            "temp_run_manifest_remaining": self.manifest_path in self.host.temp_runs,
            "execution_budget": budget_estimate,
        }
