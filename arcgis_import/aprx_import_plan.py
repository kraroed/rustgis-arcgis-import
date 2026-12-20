"""Conservative APRX-to-RustGIS import planning.

This module turns the internal APRX graph into a deterministic, non-destructive
plan. It does not call RustGIS, load data, or claim that a dataset is readable.
Only exact dataset-name matches from a supplied native catalog are accepted.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable


RUSTGIS_MAX_GROUP_DEPTH = 8

_RESOLVED = {"resolved", "resolved_inline"}
_FILEGDB_TYPES = {"filegdb", "filegeodatabase", "file geodatabase", "esrifilegdb"}


def _key(value: Any) -> str:
    return str(value or "").replace("\\", "/").strip("/").casefold()


def _object_key(part: Any, object_path: Any) -> str | None:
    """Stable local identity for a CIM object; names are not unique identifiers."""
    if not isinstance(part, str) or not part or not isinstance(object_path, str) or not object_path:
        return None
    return f"{part}::{object_path}"


def _validate_layer_structure(layers: list[dict[str, Any]]) -> None:
    """Reject ambiguous or RustGIS-incompatible layer/group trees during planning."""
    groups: dict[str, dict[str, Any]] = {}
    seen_nodes: set[str] = set()

    for item in layers:
        if not isinstance(item, dict):
            raise ValueError("APRX map layer/group inventory contains a malformed entry.")
        path = item.get("order_path")
        if not isinstance(path, list) or not path or any(
            isinstance(index, bool) or not isinstance(index, int) or index < 0
            for index in path
        ):
            raise ValueError("APRX layer/group has a missing or malformed sibling order path.")

        node_key = item.get("node_key")
        if node_key is not None:
            if not isinstance(node_key, str) or not node_key:
                raise ValueError("APRX layer/group has a malformed stable identity.")
            if node_key in seen_nodes:
                raise ValueError("APRX map contains duplicate layer/group identities.")
            seen_nodes.add(node_key)

        if item.get("cim_type") == "CIMGroupLayer":
            if len(path) > RUSTGIS_MAX_GROUP_DEPTH:
                raise ValueError(
                    f"RustGIS supports a maximum group depth of {RUSTGIS_MAX_GROUP_DEPTH} levels."
                )
            if node_key is not None:
                groups[node_key] = item

    sibling_paths: dict[str | None, set[tuple[int, ...]]] = {}
    for item in layers:
        path = tuple(item["order_path"])
        parent_key = item.get("parent_key")
        if parent_key is None:
            if len(path) != 1:
                raise ValueError("A root layer/group must have a one-component order path.")
        else:
            if not isinstance(parent_key, str) or not parent_key:
                raise ValueError("A layer/group has a malformed parent identity.")
            parent = groups.get(parent_key)
            if parent is None:
                raise ValueError("A layer/group refers to a missing or non-group parent.")
            if path[:-1] != tuple(parent["order_path"]):
                raise ValueError("A layer/group order path does not match its parent group.")

        paths = sibling_paths.setdefault(parent_key, set())
        if path in paths:
            raise ValueError("Sibling layer/group order paths must be unique.")
        paths.add(path)

    # Validate the full structural tree, including groups whose own data or
    # references are deferred. RustGIS counts the top-level group as level 1.
    for start_key, start_group in groups.items():
        current_key: str | None = start_key
        visited: set[str] = set()
        depth = 0
        while current_key is not None:
            if current_key in visited:
                raise ValueError("APRX map contains a cyclic group-parent relationship.")
            visited.add(current_key)
            current = groups.get(current_key)
            if current is None:
                raise ValueError("A nested group refers to a missing or non-group parent.")
            depth += 1
            if depth > RUSTGIS_MAX_GROUP_DEPTH:
                raise ValueError(
                    f"RustGIS supports a maximum group depth of {RUSTGIS_MAX_GROUP_DEPTH} levels."
                )
            parent_key = current.get("parent_key")
            current_key = parent_key if isinstance(parent_key, str) else None

        declared_depth = start_group.get("depth")
        if declared_depth is not None and (
            isinstance(declared_depth, bool)
            or not isinstance(declared_depth, int)
            or declared_depth != depth - 1
        ):
            raise ValueError("A group's declared depth does not match its parent chain.")


def _catalog_names(value: Any) -> tuple[list[str], bool]:
    """Return exact catalog names and whether the catalog was complete.

    Accepted inputs are a list/tuple/set of names or a native catalog response
    with a 'layers'/'items' collection and optional truncation metadata.
    Duplicate entries are retained so exact-name collisions stay ambiguous.
    Unknown response shapes are deliberately treated as incomplete.
    """
    if isinstance(value, dict):
        items = value.get("layers", value.get("items"))
        complete = not bool(value.get("truncated") or value.get("leftOut"))
        if not isinstance(items, (list, tuple, set)):
            return [], False
    elif isinstance(value, (list, tuple, set)):
        items, complete = value, True
    else:
        return [], False

    names: list[str] = []
    for item in items:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = item.get("name") or item.get("dataset") or item.get("layer")
        else:
            name = None
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names, complete


def _match_source(source: dict[str, Any], catalogs: dict[str, Any]) -> dict[str, Any]:
    factory = _key(source.get("workspace_factory"))
    if factory not in _FILEGDB_TYPES:
        return {"status": "unsupported_workspace", "reason": "non_filegdb_source"}
    if source.get("workspace_status") != "inside_package":
        return {
            "status": "unverified",
            "reason": str(source.get("workspace_status") or "workspace_unresolved"),
        }

    workspace = str(source.get("resolved_workspace_relative") or "")
    if not workspace or workspace not in catalogs:
        return {"status": "unverified", "reason": "workspace_catalog_not_supplied"}

    names, complete = _catalog_names(catalogs[workspace])
    if not complete:
        return {"status": "unverified", "reason": "catalog_incomplete"}

    dataset = str(source.get("dataset") or "").strip()
    if not dataset:
        return {"status": "unverified", "reason": "dataset_name_missing"}

    # A catalog may return a qualified feature-dataset path. Never collapse it
    # to a basename: feature-dataset context must be verified exactly.
    feature_dataset = str(source.get("feature_dataset") or "").strip()
    if feature_dataset:
        qualified = f"{feature_dataset}/{dataset}"
        qualified_matches = [name for name in names if _key(name) == _key(qualified)]
        if len(qualified_matches) == 1:
            return {"status": "matched", "catalog_name": qualified_matches[0]}
        if len(qualified_matches) > 1:
            return {"status": "ambiguous", "reason": "duplicate_qualified_catalog_names"}
        # RustGIS's current native add-data selector accepts a bare dataset
        # name. A unique match in a complete catalog is safe to select, but
        # the feature-dataset parent relationship cannot be reconstructed.
        bare_matches = [name for name in names if _key(name) == _key(dataset)]
        if len(bare_matches) == 1:
            return {
                "status": "matched",
                "catalog_name": bare_matches[0],
                "feature_dataset_parent_unverified": True,
            }
        if len(bare_matches) > 1:
            return {"status": "ambiguous", "reason": "duplicate_catalog_names"}
        return {"status": "unverified", "reason": "feature_dataset_context_not_exposed"}

    matches = [name for name in names if _key(name) == _key(dataset)]
    if len(matches) == 1:
        return {"status": "matched", "catalog_name": matches[0]}
    if len(matches) > 1:
        return {"status": "ambiguous", "reason": "duplicate_catalog_names"}
    return {"status": "missing", "reason": "exact_dataset_name_not_found"}


def build_import_plan(
    graph: dict[str, Any],
    workspace_catalogs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an append-only map/layer/table plan from a parsed APRX graph.

    workspace_catalogs maps each exact package-relative .gdb directory to a
    native RustGIS FileGDB catalog result. Without catalogs, all data sources
    remain unverified. The returned structure is local conversion data and
    must not be uploaded to sanitized CI artifacts.
    """
    catalogs = workspace_catalogs or {}
    sources = graph.get("data_sources", [])
    source_results = [_match_source(item, catalogs) for item in sources]

    def resource(data_source_indexes: Iterable[int]) -> dict[str, Any]:
        indexes = list(data_source_indexes or [])
        if not indexes:
            return {"status": "unverified", "reason": "no_data_connection"}
        if len(indexes) != 1:
            return {"status": "unverified", "reason": "multiple_data_connections"}
        index = indexes[0]
        if not isinstance(index, int) or index < 0 or index >= len(sources):
            return {"status": "unverified", "reason": "invalid_data_source_index"}
        source = sources[index]
        result = dict(source_results[index])
        result["source_index"] = index
        result["dataset_type"] = source.get("dataset_type")
        result["dataset_name"] = source.get("dataset")
        result["workspace"] = source.get("resolved_workspace_relative")
        return result

    layer_refs = graph.get("map_layer_references", [])
    table_refs = graph.get("map_table_references", [])
    maps: dict[tuple[str, str], dict[str, Any]] = {}
    # Preserve reachable maps even when they contain no layer/table references.
    for node in graph.get("nodes", []):
        if node.get("type") != "CIMMap":
            continue
        key = (str(node.get("part_path") or ""), str(node.get("object_path") or ""))
        maps[key] = {
            "map_name": node.get("name"),
            "map_key": _object_key(key[0], key[1]),
            "map_part": key[0],
            "map_object_path": key[1],
            "reachable": key[0] in set(graph.get("reachable_parts", [])),
            "layers": [],
            "tables": [],
        }
    for ref in layer_refs:
        key = (str(ref.get("map_part") or ""), str(ref.get("map_object_path") or ""))
        entry = maps.setdefault(key, {
            "map_name": ref.get("map_name"),
            "map_key": _object_key(key[0], key[1]),
            "map_part": key[0],
            "map_object_path": key[1],
            "reachable": bool(ref.get("map_reachable")),
            "layers": [],
            "tables": [],
        })
        cim_type = str(ref.get("layer_type") or "")
        is_group = cim_type == "CIMGroupLayer"
        order_path = ref.get("layer_order_path")
        if not isinstance(order_path, list) or not order_path or any(
            isinstance(index, bool) or not isinstance(index, int) or index < 0
            for index in order_path
        ):
            raise ValueError("APRX layer/group has a missing or malformed sibling order path.")
        declared_depth = ref.get("layer_depth")
        if declared_depth is not None and (
            isinstance(declared_depth, bool)
            or not isinstance(declared_depth, int)
            or declared_depth != len(order_path) - 1
        ):
            raise ValueError("APRX layer/group depth does not match its order path.")
        layer = {
            "name": ref.get("layer_name"),
            "node_key": _object_key(ref.get("layer_part"), ref.get("layer_object_path")),
            "parent_key": _object_key(ref.get("parent_layer_part"), ref.get("parent_layer_object_path")),
            "cim_type": cim_type,
            "order_path": list(order_path),
            "depth": len(order_path) - 1,
            "parent_name": None,
            "reference_status": ref.get("reference_status"),
            "source": (
                {"status": "not_required", "reason": "structural_group"}
                if is_group else resource(ref.get("data_source_indexes", []))
            ),
            "action": "create_group" if is_group else "add_layer",
        }
        if ref.get("parent_layer_object_path"):
            parent = next((
                candidate.get("layer_name") for candidate in layer_refs
                if candidate.get("map_part") == ref.get("map_part")
                               and candidate.get("map_object_path") == ref.get("map_object_path")
                               and candidate.get("layer_part") == ref.get("parent_layer_part")
                               and candidate.get("layer_object_path") == ref.get("parent_layer_object_path")
            ), None)
            layer["parent_name"] = parent
        if ref.get("reference_status") not in _RESOLVED:
            layer["action"] = "skip_unresolved_reference"
        elif not is_group and layer["source"]["status"] != "matched":
            layer["action"] = "skip_unverified_source"
        entry["layers"].append(layer)

    for entry in maps.values():
        _validate_layer_structure(entry["layers"])

    for ref in table_refs:
        key = (str(ref.get("map_part") or ""), str(ref.get("map_object_path") or ""))
        entry = maps.setdefault(key, {
            "map_name": ref.get("map_name"),
            "map_key": _object_key(key[0], key[1]),
            "map_part": key[0],
            "map_object_path": key[1],
            "reachable": bool(ref.get("map_reachable")),
            "layers": [],
            "tables": [],
        })
        table = {
            "name": ref.get("table_name"),
            "node_key": _object_key(ref.get("table_part"), ref.get("table_object_path")),
            "order": ref.get("table_order"),
            "reference_status": ref.get("reference_status"),
            "source": resource(ref.get("data_source_indexes", [])),
            "action": "defer_table_import",
            "deferred_reason": "native_table_add_semantics_not_verified",
        }
        if ref.get("reference_status") not in _RESOLVED:
            table["action"] = "skip_unresolved_reference"
        elif table["source"]["status"] != "matched":
            table["action"] = "skip_unverified_source"
        entry["tables"].append(table)

    ordered_maps = []
    for entry in maps.values():
        # A map is the smallest independently committable import unit. This
        # identity is derived from the stable CIM key, never its display name.
        entry["transaction"] = {
            "transaction_key": f"aprx-map:{entry.get('map_key') or ''}",
            "scope": "single_map",
            "commit_state": "not_started",
            "atomic": False,
        }
        entry["layers"].sort(key=lambda item: tuple(item["order_path"]))
        entry["tables"].sort(key=lambda item: (
            item["order"] if isinstance(item["order"], int) else -1
        ))
        layer_actions = [item["action"] for item in entry["layers"]]
        table_actions = [item["action"] for item in entry["tables"]]
        if not entry["reachable"]:
            for item in entry["layers"] + entry["tables"]:
                item["action"] = "skip_unreachable_map"
            entry["action"] = "skip_unreachable_map"
        elif any(action.startswith("skip_") for action in layer_actions + table_actions):
            entry["action"] = "partial"
        else:
            entry["action"] = "ready"
        ordered_maps.append(entry)
    ordered_maps.sort(key=lambda item: (item["map_part"].casefold(), item["map_object_path"]))

    deferred_resources: list[dict[str, Any]] = []
    for entry in ordered_maps:
        map_key = entry.get("map_key")
        for item in entry["layers"]:
            action = item.get("action")
            if action not in {"create_group", "add_layer"}:
                source = item.get("source") if isinstance(item.get("source"), dict) else {}
                deferred_resources.append({
                    "resource_type": "group" if item.get("cim_type") == "CIMGroupLayer" else "map_layer",
                    "map_key": map_key, "node_key": item.get("node_key"),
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
        for item in entry["tables"]:
            action = item.get("action")
            source = item.get("source") if isinstance(item.get("source"), dict) else {}
            deferred_resources.append({
                "resource_type": "standalone_table", "map_key": map_key,
                "node_key": item.get("node_key"),
                "classification": (
                    "unreachable_map" if action == "skip_unreachable_map"
                    else "deferred" if action == "defer_table_import"
                    else "unresolved_reference" if action == "skip_unresolved_reference"
                    else source.get("status", "unsupported")
                ),
                "reason": (
                    "map_not_reachable_from_project_root" if action == "skip_unreachable_map"
                    else item.get("deferred_reason", "native_table_add_semantics_not_verified")
                    if action == "defer_table_import"
                    else item.get("reference_status") if action == "skip_unresolved_reference"
                    else source.get("reason", action)
                ),
            })
    deferred_resources.sort(key=lambda item: (
        str(item.get("map_key") or ""), str(item.get("resource_type") or ""),
        str(item.get("node_key") or ""), str(item.get("classification") or ""),
    ))

    counts = defaultdict(int)
    for entry in ordered_maps:
        counts["maps_total"] += 1
        counts[f"maps_{entry['action']}"] += 1
        for item in entry["layers"]:
            if item["action"] == "create_group":
                counts["groups_total"] += 1
                counts["groups_create_group"] += 1
            else:
                counts["layers_total"] += 1
                counts[f"layers_{item['action']}"] += 1
        for item in entry["tables"]:
            counts["tables_total"] += 1
            counts[f"tables_{item['action']}"] += 1
    for result in source_results:
        counts[f"data_sources_{result['status']}"] += 1
        if result.get("feature_dataset_parent_unverified"):
            counts["data_sources_feature_dataset_parent_unverified"] += 1

    ready = counts["maps_ready"] > 0 and not any(
        key.startswith(("layers_skip_", "tables_skip_", "groups_skip_"))
        for key in counts
    )
    return {
        "schema_version": 1,
        "strategy": "append_only",
        "requires_user_confirmation_before_execution": True,
        "modifies_existing_project_during_planning": False,
        "maps": ordered_maps,
        "deferred_resources": deferred_resources,
        "counts": dict(sorted(counts.items())),
        "status": "ready" if ready else ("partial" if ordered_maps else "no_maps"),
        "limitations": [
            "Planning only; no layers have been loaded and standalone table imports are explicitly deferred.",
            "A catalog name match does not prove that feature rows, geometry, fields, or rendering are valid.",
            "Symbology, labels, map camera/CRS, layouts, and unsupported CIM properties are not yet translated.",
            "A unique bare-name match for a feature-dataset member can be loaded, but its parent association is not preserved unless the catalog exposes the qualified path.",
            "Unverified, ambiguous, missing, and unreachable resources are never guessed or silently added.",
        ],
    }
