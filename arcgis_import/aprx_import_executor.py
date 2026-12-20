"""Build a validated native-command schedule from a ready APRX import plan.

This module does not execute commands. It validates local workspace paths and
turns stable CIM object identities into an explicit, testable operation order.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .aprx_import_plan import RUSTGIS_MAX_GROUP_DEPTH


def _required_key(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} is missing a stable CIM object key.")
    return value


def _workspace_path(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or not relative:
        raise ValueError("A matched dataset has no package-relative workspace path.")
    rel = Path(relative)
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        raise ValueError("A matched dataset workspace escapes the extracted package.")
    try:
        resolved = (root / rel).resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"FileGDB workspace is unavailable: {relative}") from exc
    if root != resolved and root not in resolved.parents:
        raise ValueError("A matched dataset workspace resolves outside the extracted package.")
    if not resolved.is_dir():
        raise ValueError(f"FileGDB workspace is not a directory: {relative}")
    return resolved


def _matched_source(item: dict[str, Any], root: Path) -> tuple[Path, str, bool]:
    source = item.get("source")
    if not isinstance(source, dict) or source.get("status") != "matched":
        raise ValueError("The import plan contains a data source that is not verified.")
    catalog_name = source.get("catalog_name")
    if not isinstance(catalog_name, str) or not catalog_name:
        raise ValueError("A matched data source has no native catalog name.")
    workspace = _workspace_path(root, item.get("workspace") or source.get("workspace"))
    return workspace, catalog_name, bool(source.get("feature_dataset_parent_unverified"))


def build_execution_schedule(
    plan: dict[str, Any],
    extracted_root: str | Path,
) -> dict[str, Any]:
    """Create an append-only RustGIS command schedule without executing it.

    The schedule uses stable CIM keys internally. Verified resources can be
    scheduled independently; unsupported resources are explicitly deferred and
    never produce host commands. Standalone tables remain deferred inventory.
    """
    if not isinstance(plan, dict) or plan.get("strategy") != "append_only":
        raise ValueError("Only an append-only APRX import plan can be scheduled.")
    if plan.get("status") not in {"ready", "partial"}:
        raise ValueError("The APRX import plan has no schedulable ready or partial content.")
    if plan.get("requires_user_confirmation_before_execution") is not True:
        raise ValueError("The import plan does not declare its confirmation gate.")

    root = Path(extracted_root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("The extracted package root must be a directory.")

    maps = plan.get("maps")
    if not isinstance(maps, list) or not maps:
        raise ValueError("The import plan contains no maps.")

    operations: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen_map_keys: set[str] = set()
    deferred_resources: list[dict[str, Any]] = []
    map_transactions: list[dict[str, Any]] = []

    for map_plan in maps:
        operation_start = len(operations)
        if not isinstance(map_plan, dict) or map_plan.get("action") not in {"ready", "partial", "skip_unreachable_map"}:
            raise ValueError("A map has an unsupported planning action.")
        map_key = _required_key(map_plan.get("map_key"), "Map")
        if map_key in seen_map_keys:
            raise ValueError("The import plan contains duplicate map identities.")
        seen_map_keys.add(map_key)
        transaction = map_plan.get("transaction")
        if transaction is not None:
            if not isinstance(transaction, dict):
                raise ValueError("A map transaction identity is malformed.")
            if transaction.get("transaction_key") != f"aprx-map:{map_key}":
                raise ValueError("A map transaction key does not match its stable CIM map identity.")
            if transaction.get("scope") != "single_map" or transaction.get("atomic") is not False:
                raise ValueError("A map transaction must declare single-map, non-atomic semantics.")
        map_name = map_plan.get("map_name")
        if not isinstance(map_name, str) or not map_name.strip():
            raise ValueError("A map has no usable name.")

        layers = map_plan.get("layers")
        tables = map_plan.get("tables")
        if not isinstance(layers, list) or not isinstance(tables, list):
            raise ValueError("Map layer/table inventories are malformed.")
        for item in layers:
            if not isinstance(item, dict):
                raise ValueError("A map layer entry is malformed.")
            order_path = item.get("order_path")
            if not isinstance(order_path, list) or not order_path or any(
                not isinstance(index, int) or isinstance(index, bool) or index < 0
                for index in order_path
            ):
                raise ValueError("A layer/group has a missing or malformed sibling order path.")

        layer_keys: set[str] = set()
        all_group_items = [
            item for item in layers
            if item.get("action") == "create_group" or item.get("cim_type") == "CIMGroupLayer"
        ]
        all_groups_by_key = {
            _required_key(item.get("node_key"), "Group"): item
            for item in all_group_items
        }
        if len(all_groups_by_key) != len(all_group_items):
            raise ValueError("The import plan contains duplicate group identities.")
        for item in layers:
            node_key = _required_key(item.get("node_key"), "Layer/group")
            if node_key in layer_keys:
                raise ValueError("The import plan contains duplicate layer/group identities.")
            layer_keys.add(node_key)
            parent_key = item.get("parent_key")
            if parent_key is not None and (
                not isinstance(parent_key, str) or parent_key not in all_groups_by_key
            ):
                raise ValueError("A layer refers to a missing or non-group parent.")

        group_items = [item for item in all_group_items if item.get("action") == "create_group"]
        supported_group_keys = {_required_key(item.get("node_key"), "Group") for item in group_items}
        changed = True
        while changed:
            changed = False
            for item in list(group_items):
                parent_key = item.get("parent_key")
                if parent_key is not None and parent_key not in supported_group_keys:
                    group_items.remove(item)
                    supported_group_keys.remove(_required_key(item.get("node_key"), "Group"))
                    deferred_resources.append({
                        "resource_type": "group", "map_key": map_key,
                        "node_key": item.get("node_key"),
                        "classification": "deferred_parent_group",
                        "reason": "parent_group_not_importable",
                    })
                    changed = True

        groups_by_key = {_required_key(item.get("node_key"), "Group"): item for item in group_items}
        layer_operations: list[dict[str, Any]] = []
        active_layer_items: list[dict[str, Any]] = []
        for item in layers:
            node_key = _required_key(item.get("node_key"), "Layer/group")
            action = item.get("action")
            if action == "create_group":
                if node_key in groups_by_key:
                    active_layer_items.append(item)
                continue
            if action == "add_layer":
                parent_key = item.get("parent_key")
                if parent_key is not None and parent_key not in groups_by_key:
                    deferred_resources.append({
                        "resource_type": "map_layer", "map_key": map_key,
                        "node_key": node_key,
                        "classification": "deferred_parent_group",
                        "reason": "parent_group_not_importable",
                    })
                    continue
                workspace, catalog_name, parent_unverified = _matched_source(item, root)
                if parent_unverified:
                    warnings.append(
                        "A feature-dataset member was uniquely matched by bare name; its parent association will not be preserved."
                    )
                layer_operations.append({
                    "command": "layer.addData", "map_key": map_key,
                    "node_key": node_key, "path": str(workspace),
                    "layer": catalog_name, "name": item.get("name") or catalog_name,
                    "order_path": list(item.get("order_path") or []),
                })
                active_layer_items.append(item)
            elif isinstance(action, str) and action.startswith("skip_"):
                source = item.get("source") if isinstance(item.get("source"), dict) else {}
                deferred_resources.append({
                    "resource_type": "group" if item.get("cim_type") == "CIMGroupLayer" else "map_layer",
                    "map_key": map_key, "node_key": node_key,
                    "classification": (
                        "unreachable_map" if action == "skip_unreachable_map"
                        else "unresolved_reference" if action == "skip_unresolved_reference"
                        else source.get("status", "unsupported")
                    ),
                    "reason": (
                        "map_not_reachable_from_project_root" if action == "skip_unreachable_map"
                        else item.get("reference_status") if action == "skip_unresolved_reference"
                        else source.get("reason", action)
                    ),
                })
            else:
                raise ValueError("A map contains an unknown layer/group action.")
        for item in all_group_items:
            parent_key = item.get("parent_key")
            if parent_key is not None and parent_key not in all_groups_by_key:
                raise ValueError("A nested group refers to a missing parent group.")

        # Reject cyclic/over-depth trees and derive trusted depth from parent IDs;
        # do not rely on an untrusted serialized depth field for operation order.
        group_depths: dict[str, int] = {}
        for start_key in all_groups_by_key:
            visited: set[str] = set()
            current_key: str | None = start_key
            depth = 0
            while current_key is not None:
                if current_key in visited:
                    raise ValueError("The import plan contains a cyclic group-parent relationship.")
                visited.add(current_key)
                depth += 1
                if depth > RUSTGIS_MAX_GROUP_DEPTH:
                    raise ValueError(
                        f"RustGIS supports a maximum group depth of {RUSTGIS_MAX_GROUP_DEPTH} levels."
                    )
                current = all_groups_by_key[current_key]
                parent = current.get("parent_key")
                current_key = parent if isinstance(parent, str) else None
            group_depths[start_key] = depth - 1
            declared_depth = all_groups_by_key[start_key].get("depth")
            if declared_depth is not None and (
                isinstance(declared_depth, bool)
                or not isinstance(declared_depth, int)
                or declared_depth != depth - 1
            ):
                raise ValueError("A group's declared depth does not match its parent chain.")

        # Every node must have one unambiguous path that is exactly one level
        # below its declared parent. This preflight runs before any host command.
        sibling_paths: dict[str | None, set[tuple[int, ...]]] = {}
        for item in layers:
            node_key = _required_key(item.get("node_key"), "Layer/group")
            parent_key = item.get("parent_key")
            path = tuple(item["order_path"])
            if parent_key is None:
                if len(path) != 1:
                    raise ValueError("A root layer/group must have a one-component order path.")
            else:
                parent_path = tuple(all_groups_by_key[parent_key]["order_path"])
                if path[:-1] != parent_path:
                    raise ValueError("A layer/group order path does not match its parent group.")
            seen_paths = sibling_paths.setdefault(parent_key, set())
            if path in seen_paths:
                raise ValueError("Sibling layer/group order paths must be unique.")
            seen_paths.add(path)

        if map_plan.get("action") == "skip_unreachable_map":
            for item in layers + tables:
                deferred_resources.append({
                    "resource_type": "group" if item.get("cim_type") == "CIMGroupLayer" else "map_layer" if item in layers else "standalone_table",
                    "map_key": map_key, "node_key": item.get("node_key"),
                    "classification": "unreachable_map",
                    "reason": "map_not_reachable_from_project_root",
                })
            continue

        operations.append({
            "command": "map.new",
            "map_key": map_key,
            "name": map_name,
        })
        operations.extend(sorted(
            layer_operations,
            key=lambda op: tuple(op["order_path"]),
        ))

        # Parents must exist before their nested groups. Stable keys, not names,
        # carry parentage; each group's direct layer members are supplied by ID
        # only after the corresponding add-layer commands have been validated.
        for item in sorted(
            group_items,
            key=lambda x: (
                group_depths[_required_key(x.get("node_key"), "Group")],
                tuple(-index for index in x["order_path"]),
            ),
        ):
            node_key = _required_key(item.get("node_key"), "Group")
            direct_layers = [
                _required_key(child.get("node_key"), "Layer")
                for child in active_layer_items
                if child.get("action") == "add_layer" and child.get("parent_key") == node_key
            ]
            direct_layers.sort(key=lambda key: tuple(
                next(child.get("order_path") or [] for child in active_layer_items if child.get("node_key") == key)
            ))
            operations.append({
                "command": "group.add",
                "map_key": map_key,
                "node_key": node_key,
                "name": item.get("name") or "Group",
                "parent_key": item.get("parent_key"),
                "layer_node_keys": direct_layers,
                "order_path": list(item.get("order_path") or []),
            })

        # CIM order_path is bottom-to-top. RustGIS displays the outline top-first,
        # and Map::outline appends empty groups at the end of each level. Empty
        # groups must therefore be a leading block in ascending CIM order.
        outline_items = active_layer_items

        def group_has_descendant_layer(group_key: str) -> bool:
            pending = [group_key]
            visited_descendants: set[str] = set()
            while pending:
                current_parent = pending.pop()
                if current_parent in visited_descendants:
                    continue
                visited_descendants.add(current_parent)
                if any(
                    child.get("action") == "add_layer"
                    and child.get("parent_key") == current_parent
                    for child in active_layer_items
                ):
                    return True
                pending.extend(
                    _required_key(child.get("node_key"), "Group")
                    for child in group_items
                    if child.get("parent_key") == current_parent
                )
            return False

        def sibling_has_descendant_layer(sibling: dict[str, Any]) -> bool:
            if sibling.get("action") == "add_layer":
                return True
            if sibling.get("action") == "create_group":
                sibling_key = _required_key(sibling.get("node_key"), "Group")
                return group_has_descendant_layer(sibling_key)
            return False

        for item in sorted(
            group_items,
            key=lambda x: (
                group_depths[_required_key(x.get("node_key"), "Group")],
                tuple(x["order_path"]),
            ),
        ):
            node_key = _required_key(item.get("node_key"), "Group")
            parent_key = item.get("parent_key")
            siblings = [
                sibling for sibling in outline_items
                if sibling.get("parent_key") == parent_key
                and len(sibling.get("order_path") or []) == len(item.get("order_path") or [])
                and tuple((sibling.get("order_path") or [])[:-1]) == tuple((item.get("order_path") or [])[:-1])
            ]
            siblings.sort(key=lambda sibling: tuple(sibling.get("order_path") or []))
            positions = [
                i for i, sibling in enumerate(siblings)
                if sibling.get("node_key") == node_key
            ]
            if len(positions) != 1:
                raise ValueError(
                    "A group is missing from, or duplicated in, its declared sibling outline."
                )
            position = positions[0]
            previous_siblings = siblings[:position]
            has_descendant_layer = group_has_descendant_layer(node_key)
            if not has_descendant_layer:
                if any(sibling_has_descendant_layer(sibling) for sibling in previous_siblings):
                    raise ValueError(
                        "Mixed sibling order cannot be guaranteed when an empty group follows a non-empty sibling."
                    )
                # group.add already assigned the parent. Map::outline appends empty
                # groups in group-vector order; no placement command should reorder them.
                continue

            previous_sibling = previous_siblings[-1] if previous_siblings else None
            before_key = None
            if previous_sibling is not None:
                previous_key = _required_key(previous_sibling.get("node_key"), "Previous sibling")
                if not (
                    previous_sibling.get("action") == "create_group"
                    and not group_has_descendant_layer(previous_key)
                ):
                    before_key = previous_key
            operations.append({
                "command": "group.setParent",
                "map_key": map_key,
                "group_node_key": node_key,
                "parent_node_key": parent_key,
                "before_node_key": before_key,
                "order_path": list(item.get("order_path") or []),
            })

        map_transactions.append({
            "transaction_key": (
                map_plan.get("transaction", {}).get("transaction_key")
                if isinstance(map_plan.get("transaction"), dict)
                else f"aprx-map:{map_key}"
            ),
            "map_key": map_key,
            "state": "planned",
            "atomic": False,
            "operation_start": operation_start,
            "operation_end": len(operations),
            "commit_operation": "map.import",
            "rollback_scope": "transaction_created_staging_map_only",
            "failure_semantics": "map_not_committed; prior_map_commits_preserved",
        })

        for item in tables:
            if not isinstance(item, dict):
                raise ValueError("A map table entry is malformed.")
            if item.get("action") == "defer_table_import" or str(item.get("action", "")).startswith("skip_"):
                source = item.get("source") if isinstance(item.get("source"), dict) else {}
                deferred_resources.append({
                    "resource_type": "standalone_table", "map_key": map_key,
                    "node_key": _required_key(item.get("node_key"), "Table"),
                    "classification": (
                        "deferred" if item.get("action") == "defer_table_import"
                        else "unresolved_reference" if item.get("action") == "skip_unresolved_reference"
                        else source.get("status", "unsupported")
                    ),
                    "reason": (
                        item.get("deferred_reason", "native_table_add_semantics_not_verified")
                        if item.get("action") == "defer_table_import"
                        else item.get("reference_status") if item.get("action") == "skip_unresolved_reference"
                        else source.get("reason", item.get("action"))
                    ),
                })
                continue
            raise ValueError("A map contains an unknown standalone-table action.")

    # Each map transaction owns one contiguous slice of the command list.
    # This prevents future project-global work from silently entering a map's
    # commit/rollback boundary.
    expected_start = 0
    supported_commands = {"map.new", "layer.addData", "group.add", "group.setParent"}
    for transaction in map_transactions:
        start = transaction["operation_start"]
        end = transaction["operation_end"]
        if start != expected_start or end < start or end > len(operations):
            raise ValueError("Map transaction operation ranges are not contiguous and bounded.")
        owned_operations = operations[start:end]
        if any(
            operation.get("map_key") != transaction["map_key"]
            or operation.get("command") not in supported_commands
            for operation in owned_operations
        ):
            raise ValueError("A map transaction contains a global or unsupported operation.")
        expected_start = end
    if expected_start != len(operations):
        raise ValueError("The command schedule contains operations outside a map transaction.")

    for item in plan.get("deferred_resources", []):
        if isinstance(item, dict):
            deferred_resources.append(dict(item))
    unique_deferred = {
        (
            item.get("resource_type"), item.get("map_key"), item.get("node_key"),
            item.get("classification"), item.get("reason"),
        ): item
        for item in deferred_resources
    }
    deferred_resources = sorted(unique_deferred.values(), key=lambda item: (
        str(item.get("map_key") or ""), str(item.get("resource_type") or ""),
        str(item.get("node_key") or ""), str(item.get("classification") or ""),
        str(item.get("reason") or ""),
    ))

    return {
        "schema_version": 2,
        "strategy": "append_only",
        "execution_enabled": False,
        "transactions": map_transactions,
        "operations": operations,
        "deferred_resources": deferred_resources,
        "warnings": sorted(set(warnings)),
        "limitations": [
            "This is a validated command schedule only; no RustGIS command is executed.",
            "Standalone table references are inventoried but deferred because a supported native table-add workflow is not verified.",
            "Maps may be scheduled partially; unsupported, ambiguous, unresolved, and unreachable resources are reported as deferred and produce no host command.",
            "Map order follows the planner's deterministic order; original APRX map-tab order is not yet captured.",
            "Group and mixed sibling drawing order still require live RustGIS validation.",
            "Map camera/CRS, symbology, labels, visibility ranges, and layouts are not scheduled.",
        ],
    }
