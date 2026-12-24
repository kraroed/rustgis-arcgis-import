"""Build a conservative, local-only native RustGIS import plan from an APRX CIM graph.

The plan contains project-local names and relative paths for conversion code. Never
serialize it directly into a sanitized diagnostic or public CI artifact.
"""
from __future__ import annotations

from collections import Counter
from typing import Any


_RESOLVED_REFERENCE_STATUSES = {"resolved", "resolved_inline"}


def _source_key(source: dict[str, Any]) -> tuple[str, str, str, str, str]:
    workspace = str(source.get("resolved_workspace_relative") or "").replace("\\", "/").casefold()
    dataset = str(source.get("dataset") or "").casefold()
    feature_dataset = str(source.get("feature_dataset") or "").replace("\\", "/").casefold()
    factory = str(source.get("workspace_factory") or "").casefold()
    dataset_type = str(source.get("dataset_type") or "").casefold()
    if workspace and dataset:
        # One physical table can be referenced by several maps/layers. Deduplicate
        # its project-level load by its exact in-package source, not its owner CIM node.
        return workspace, dataset, feature_dataset, factory, dataset_type
    # Missing/unresolved sources still need stable, non-colliding identities.
    return (
        workspace,
        dataset,
        feature_dataset,
        str(source.get("owner_part") or ""),
        str(source.get("owner_object_path") or ""),
    )


def _source_eligibility(source: dict[str, Any], expected_kind: str) -> str:
    if source.get("workspace_status") != "inside_package":
        return "workspace_not_inside_package"
    if not source.get("resolved_workspace_relative"):
        return "workspace_unresolved"
    if str(source.get("workspace_factory") or "").casefold() != "filegdb":
        return "unsupported_workspace_factory"
    if not isinstance(source.get("dataset"), str) or not source["dataset"].strip():
        return "missing_dataset_name"
    dataset_type = str(source.get("dataset_type") or "").casefold()
    expected_type = "esridtfeatureclass" if expected_kind == "layer" else "esridttable"
    if dataset_type != expected_type:
        return "unsupported_dataset_type"
    if source.get("feature_dataset"):
        return "catalog_verification_required"
    return "eligible"


def _indexed_sources(indexes: Any, data_sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(indexes, list):
        return []
    result = []
    for index in indexes:
        if isinstance(index, int) and 0 <= index < len(data_sources):
            result.append(data_sources[index])
    return result


def build_aprx_import_plan(graph: dict[str, Any]) -> dict[str, Any]:
    """Build a conservative import plan; this function does not call RustGIS APIs."""
    data_sources = graph.get("data_sources", [])
    if not isinstance(data_sources, list):
        data_sources = []
    data_sources = [item for item in data_sources if isinstance(item, dict)]
    nodes = graph.get("nodes", [])
    if not isinstance(nodes, list):
        nodes = []
    node_by_location = {
        (node.get("part_path"), node.get("object_path")): node
        for node in nodes if isinstance(node, dict)
    }

    # Preserve project map order when the root's CIMPATH array index is available.
    root_parts = {
        node.get("part_path") for node in nodes
        if isinstance(node, dict) and node.get("type") in {"CIMProject", "CIMGISProject"}
    }
    map_order_by_part: dict[str, int] = {}
    for edge in graph.get("edges", []):
        if not isinstance(edge, dict) or edge.get("source_part") not in root_parts:
            continue
        target = edge.get("target_part")
        path = str(edge.get("source_object_path") or "")
        if not isinstance(target, str):
            continue
        tail = path.rsplit("/", 1)[-1]
        if tail.isdigit():
            index = int(tail)
            map_order_by_part[target] = min(index, map_order_by_part.get(target, index))

    map_records: dict[tuple[str, str], dict[str, Any]] = {}
    reachable_parts = set(graph.get("reachable_parts", []))
    for node in nodes:
        if not isinstance(node, dict) or node.get("type") != "CIMMap":
            continue
        if node.get("part_path") not in reachable_parts:
            continue
        key = (str(node.get("part_path") or ""), str(node.get("object_path") or ""))
        map_records[key] = {
            "map_part": key[0],
            "map_object_path": key[1],
            "map_order": map_order_by_part.get(key[0]),
            "name": node.get("name"),
            "reachable": True,
            "layers": [],
            "tables": [],
        }

    for reference in graph.get("map_layer_references", []):
        if not isinstance(reference, dict) or not reference.get("map_reachable"):
            continue
        key = (str(reference.get("map_part") or ""), str(reference.get("map_object_path") or ""))
        if key not in map_records:
            map_records[key] = {
                "map_part": key[0],
                "map_object_path": key[1],
                "map_order": map_order_by_part.get(key[0]),
                "name": reference.get("map_name"),
                "reachable": True,
                "layers": [],
                "tables": [],
            }

        layer_type = str(reference.get("layer_type") or "")
        is_group = "grouplayer" in layer_type.casefold()
        source_records = _indexed_sources(reference.get("data_source_indexes"), data_sources)
        if reference.get("reference_status") not in _RESOLVED_REFERENCE_STATUSES:
            load_status = "unresolved_layer_reference"
        elif is_group:
            load_status = "group"
        elif len(source_records) == 0:
            load_status = "no_data_source"
        elif len(source_records) > 1:
            load_status = "multiple_data_sources"
        elif layer_type.casefold() != "cimfeaturelayer":
            load_status = "unsupported_layer_type"
        else:
            load_status = _source_eligibility(source_records[0], "layer")

        node = node_by_location.get((
            reference.get("layer_part"), reference.get("layer_object_path")
        ))
        raw = node.get("_object") if isinstance(node, dict) else None
        properties = {}
        if isinstance(raw, dict):
            for property_name in (
                "visibility", "transparency", "minscale", "maxscale",
                "definitionexpression", "showlabels",
            ):
                if property_name in raw:
                    properties[property_name] = raw[property_name]

        map_records[key]["layers"].append({
            "order_path": list(reference.get("layer_order_path") or []),
            "depth": int(reference.get("layer_depth") or 0),
            "parent_layer_part": reference.get("parent_layer_part"),
            "parent_layer_object_path": reference.get("parent_layer_object_path"),
            "name": reference.get("layer_name"),
            "type": layer_type,
            "reference_status": reference.get("reference_status"),
            "kind": "group" if is_group else "layer",
            "load_status": load_status,
            "data_source_indexes": list(reference.get("data_source_indexes") or []),
            "source": source_records[0] if len(source_records) == 1 else None,
            "properties": properties,
        })

    # Map-owned standalone tables are project-level objects in RustGIS. Preserve
    # map associations, but deduplicate the actual table load by exact source key.
    project_tables: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    for reference in graph.get("map_table_references", []):
        if not isinstance(reference, dict) or not reference.get("map_reachable"):
            continue
        key = (str(reference.get("map_part") or ""), str(reference.get("map_object_path") or ""))
        map_plan = map_records.get(key)
        if map_plan is None:
            continue
        source_records = _indexed_sources(reference.get("data_source_indexes"), data_sources)
        if reference.get("reference_status") not in _RESOLVED_REFERENCE_STATUSES:
            load_status = "unresolved_table_reference"
        elif len(source_records) == 0:
            load_status = "no_data_source"
        elif len(source_records) > 1:
            load_status = "multiple_data_sources"
        else:
            load_status = _source_eligibility(source_records[0], "table")
        source = source_records[0] if len(source_records) == 1 else None
        table_plan = {
            "order": int(reference.get("table_order") or 0),
            "name": reference.get("table_name"),
            "type": "CIMStandaloneTable",
            "reference_status": reference.get("reference_status"),
            "load_status": load_status,
            "data_source_indexes": list(reference.get("data_source_indexes") or []),
            "source": source,
        }
        map_plan["tables"].append(table_plan)
        if source is not None:
            project_tables.setdefault(_source_key(source), table_plan)

    # Include project standalone tables even when a CIMMap does not list them.
    for source_index, source in enumerate(data_sources):
        if str(source.get("owner_type") or "").casefold() != "cimstandalonetable":
            continue
        project_tables.setdefault(_source_key(source), {
            "order": None,
            "name": source.get("owner_name") or source.get("dataset"),
            "type": "CIMStandaloneTable",
            "reference_status": "project_table_object",
            "load_status": _source_eligibility(source, "table"),
            "data_source_indexes": [source_index],
            "source": source,
        })

    maps = sorted(
        map_records.values(),
        key=lambda item: (
            item.get("map_order") is None,
            item.get("map_order") if item.get("map_order") is not None else 0,
            str(item.get("name") or "").casefold(),
            item["map_part"],
            item["map_object_path"],
        ),
    )
    for map_plan in maps:
        map_plan["layers"].sort(key=lambda item: tuple(item["order_path"]))
        map_plan["tables"].sort(key=lambda item: item["order"])
    return {
        "schema_version": 1,
        "maps": maps,
        "project_tables": list(project_tables.values()),
    }


def summarize_aprx_import_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Return aggregate-only counts suitable for sanitized reports."""
    maps = plan.get("maps", []) if isinstance(plan, dict) else []
    tables = plan.get("project_tables", []) if isinstance(plan, dict) else []
    layers = [
        layer for map_plan in maps if isinstance(map_plan, dict)
        for layer in map_plan.get("layers", []) if isinstance(layer, dict)
    ]
    layer_statuses = Counter(str(item.get("load_status") or "unknown") for item in layers)
    table_statuses = Counter(
        str(item.get("load_status") or "unknown")
        for item in tables if isinstance(item, dict)
    )
    return {
        "schema_version": 1,
        "map_count": len(maps),
        "layer_tree_node_count": len(layers),
        "group_layer_count": sum(1 for item in layers if item.get("kind") == "group"),
        "eligible_feature_layer_count": layer_statuses.get("eligible", 0),
        "catalog_verification_required_layer_count": layer_statuses.get("catalog_verification_required", 0),
        "unsupported_or_unverified_layer_count": sum(
            count for status, count in layer_statuses.items()
            if status not in {"eligible", "group", "catalog_verification_required"}
        ),
        "project_standalone_table_count": len(tables),
        "eligible_standalone_table_count": table_statuses.get("eligible", 0),
        "catalog_verification_required_standalone_table_count": table_statuses.get("catalog_verification_required", 0),
        "unsupported_or_unverified_standalone_table_count": sum(
            count for status, count in table_statuses.items()
            if status not in {"eligible", "catalog_verification_required"}
        ),
        "layer_load_status_counts": dict(sorted(layer_statuses.items())),
        "table_load_status_counts": dict(sorted(table_statuses.items())),
        "privacy": {
            "names_included": False,
            "paths_included": False,
            "connection_strings_included": False,
            "raw_cim_included": False,
        },
    }
