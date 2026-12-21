"""Internal APRX CIM object graph and data-source inventory.

Detailed node names, paths, and connection strings are local conversion inputs.
Only the aggregate summary belongs in sanitized CI artifacts.
"""
from __future__ import annotations

import re
import stat
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any
from unicodedata import normalize as unicode_normalize

from aprx_reader import (
    CIMPATH_PREFIX,
    MAX_ARCHIVE_BYTES,
    MAX_CIM_DEPTH,
    MAX_CIM_NODES,
    MAX_PARTS,
    MAX_PART_BYTES,
    MAX_TOTAL_BYTES,
    _normalize_cimpath,
    _parse_part,
    _safe_member,
)


_OWNER_TYPES = ("Layer",)
_TABLE_OWNER_TYPES = {"CIMStandaloneTable", "CIMExternalTableView"}
_FILE_GDB_FACTORIES = {"filegdb", "filegeodatabase", "esrifilegdb"}


def _pointer(base: str, part: str | int) -> str:
    token = str(part).replace("~", "~0").replace("/", "~1")
    return f"{base}/{token}"


def _walk_paths(value: Any, path: str = "$", depth: int = 0):
    if depth > MAX_CIM_DEPTH:
        raise ValueError("APRX CIM object nesting exceeds the safety limit.")
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _walk_paths(child, _pointer(path, key), depth + 1)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk_paths(child, _pointer(path, index), depth + 1)


def _reference_target(value: str) -> str | None:
    match = re.search(re.escape(CIMPATH_PREFIX), value, re.IGNORECASE)
    return value[match.end():].strip() if match else None


def _workspace_database(connection_string: Any) -> str | None:
    if not isinstance(connection_string, str):
        return None
    match = re.search(
        r'(?:^|;)\s*DATABASE\s*=\s*("([^"]*)"|\'([^\']*)\'|([^;]*))',
        connection_string,
        re.IGNORECASE,
    )
    if not match:
        return None
    return next((part for part in match.groups()[1:] if part is not None), "").strip()


def _resolve_filegdb_workspace(
    database: str | None,
    aprx_path: Path,
    package_root: Path | None,
) -> tuple[str, str | None]:
    """Resolve an exact relative workspace path; never guess by basename."""
    if not database:
        return "missing_path", None
    raw = database.strip().strip('"').strip("'").replace("\\", "/")
    if not raw:
        return "missing_path", None
    if raw.startswith("//") or re.match(r"^[A-Za-z]:/", raw):
        return "external", None
    posix = PurePosixPath(raw)
    if posix.is_absolute():
        return "external", None
    if package_root is None:
        return "relative_unresolved", None

    root = package_root.resolve()
    candidates = [aprx_path.parent / Path(*posix.parts), root / Path(*posix.parts)]
    saw_inside_missing = False
    for candidate in candidates:
        resolved = candidate.resolve(strict=False)
        try:
            relative = resolved.relative_to(root)
        except ValueError:
            continue
        if not relative.parts:
            continue
        if resolved.is_dir():
            return "inside_package", str(relative)
        saw_inside_missing = True
    if saw_inside_missing:
        return "missing", None
    return "external", None


def analyze_aprx_graph(path: Path, package_root: Path | None = None) -> dict[str, Any]:
    """Build an internal object/reference/data-source graph for one APRX.

    The returned graph intentionally contains project-local names and paths for
    conversion code. Never serialize it directly into CI artifacts or telemetry.
    """
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("APRX source must be a regular, non-symbolic-link file.")
    if path.stat().st_size > MAX_ARCHIVE_BYTES or not zipfile.is_zipfile(path):
        raise ValueError("APRX is not a supported ZIP-based project archive.")
    if package_root is not None:
        package_root = Path(package_root)
        if package_root.is_symlink() or not package_root.is_dir():
            raise ValueError("Package root must be a regular directory.")

    archive_members: dict[str, str] = {}
    parsed: dict[str, Any] = {}
    total_bytes = 0
    with zipfile.ZipFile(path, "r") as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) > MAX_PARTS:
            raise ValueError("APRX contains too many archive members.")
        for info in infos:
            member = _safe_member(info.filename)
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ValueError("APRX contains a symbolic link.")
            key = unicode_normalize("NFC", member).casefold()
            if key in archive_members:
                raise ValueError("APRX contains duplicate normalized archive member paths.")
            archive_members[key] = member
            if not member.lower().endswith((".xml", ".json")):
                continue
            if info.file_size < 0 or info.file_size > MAX_PART_BYTES:
                raise ValueError("APRX CIM part exceeds the per-file safety limit.")
            total_bytes += info.file_size
            if total_bytes > MAX_TOTAL_BYTES:
                raise ValueError("APRX CIM parts exceed the total safety limit.")
            value, _ = _parse_part(member, archive.read(info))
            if value is not None:
                parsed[member] = value

    if not parsed:
        raise ValueError("APRX contains no recognized CIM XML or JSON project parts.")

    part_by_key = {
        unicode_normalize("NFC", member).casefold(): member
        for member in parsed
    }
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    data_sources: list[dict[str, Any]] = []
    node_types: Counter[str] = Counter()
    part_types: dict[str, str] = {}
    visited = 0

    for member, root in sorted(parsed.items(), key=lambda item: item[0].casefold()):
        root_type = root.get("type") if isinstance(root, dict) else None
        part_types[member] = root_type if isinstance(root_type, str) else "unknown"
        for object_path, node in _walk_paths(root):
            visited += 1
            if visited > MAX_CIM_NODES:
                raise ValueError("APRX CIM object count exceeds the safety limit.")
            if isinstance(node, dict):
                kind = node.get("type")
                if isinstance(kind, str) and kind.startswith("CIM"):
                    node_types[kind] += 1
                    nodes.append({
                        "part_path": member,
                        "object_path": object_path,
                        "type": kind,
                        "name": node.get("name") if isinstance(node.get("name"), str) else None,
                        "id": node.get("id") if isinstance(node.get("id"), str) else None,
                        "uri": node.get("uri") if isinstance(node.get("uri"), str) else None,
                        # Internal-only raw object reference for later conversion.
                        # Never include this field in sanitized reports.
                        "_object": node,
                    })
            elif isinstance(node, str):
                target = _reference_target(node)
                if target is not None:
                    normalized = _normalize_cimpath(target)
                    if normalized is None:
                        status, target_member = "invalid", None
                    else:
                        target_member = archive_members.get(normalized)
                        if target_member is None:
                            status = "missing"
                        elif normalized in part_by_key:
                            status = "cim_part"
                        else:
                            status = "package_resource"
                    edges.append({
                        "source_part": member,
                        "source_object_path": object_path,
                        "reference": target,
                        "target_part": target_member,
                        "status": status,
                    })
                    if len(edges) > MAX_CIM_NODES:
                        raise ValueError("APRX CIM reference count exceeds the safety limit.")

        for owner_path, owner in _walk_paths(root):
            if not isinstance(owner, dict):
                continue
            owner_type = owner.get("type")
            if not isinstance(owner_type, str):
                continue
            if not (owner_type.endswith(_OWNER_TYPES) or owner_type in _TABLE_OWNER_TYPES):
                continue
            for child_path, child in _walk_paths(owner, owner_path):
                if child_path == owner_path or not isinstance(child, dict):
                    continue
                child_type = child.get("type")
                if not isinstance(child_type, str) or not child_type.endswith("DataConnection"):
                    continue
                workspace_factory = child.get("workspacefactory")
                dataset_type = child.get("datasettype")
                database = _workspace_database(child.get("workspaceconnectionstring"))
                if isinstance(workspace_factory, str) and workspace_factory.casefold() in _FILE_GDB_FACTORIES:
                    status, resolved = _resolve_filegdb_workspace(database, path, package_root)
                else:
                    status, resolved = "not_filegdb", None
                data_sources.append({
                    "owner_part": member,
                    "owner_object_path": owner_path,
                    "owner_type": owner_type,
                    "owner_name": owner.get("name") if isinstance(owner.get("name"), str) else None,
                    "connection_object_path": child_path,
                    "connection_type": child_type,
                    "workspace_factory": workspace_factory if isinstance(workspace_factory, str) else None,
                    "dataset_type": dataset_type if isinstance(dataset_type, str) else None,
                    "database": database,
                    "dataset": child.get("dataset") if isinstance(child.get("dataset"), str) else None,
                    "feature_dataset": child.get("featuredataset") if isinstance(child.get("featuredataset"), str) else None,
                    "workspace_status": status,
                    "resolved_workspace_relative": resolved,
                })

    part_graph_edges: dict[str, set[str]] = {name: set() for name in parsed}
    for edge in edges:
        if edge["status"] == "cim_part" and edge["target_part"] is not None:
            part_graph_edges[edge["source_part"]].add(edge["target_part"])
    project_roots = [
        name for name, kind in part_types.items()
        if kind in {"CIMProject", "CIMGISProject"}
    ]
    reachable_parts: set[str] = set()
    pending = list(project_roots)
    while pending:
        current = pending.pop()
        if current in reachable_parts:
            continue
        reachable_parts.add(current)
        pending.extend(part_graph_edges[current] - reachable_parts)
    reachable_node_types = Counter(
        node["type"] for node in nodes if node["part_path"] in reachable_parts
    )

    # Resolve ordered map layer trees, including group/subtype child references.
    # Raw CIM objects and names remain local to conversion code; sanitized summaries
    # below contain counts only.
    node_by_location = {
        (node["part_path"], node["object_path"]): node for node in nodes
    }
    edges_by_source = {
        (edge["source_part"], edge["source_object_path"]): edge for edge in edges
    }
    nodes_by_part: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        nodes_by_part.setdefault(node["part_path"], []).append(node)
    data_source_indexes: dict[tuple[str, str], list[int]] = {}
    for source_index, source in enumerate(data_sources):
        data_source_indexes.setdefault(
            (source["owner_part"], source["owner_object_path"]), []
        ).append(source_index)

    layer_collection_properties = {
        "layers", "layerdefinitions", "subtypelayers",
    }

    def pointer_tokens(value: str) -> list[str]:
        return [
            token.replace("~1", "/").replace("~0", "~")
            for token in value.split("/")[1:]
        ]

    def nearest_layer_ancestor(part_name: str, object_path: str) -> dict[str, Any] | None:
        candidates = [
            node for node in nodes_by_part.get(part_name, [])
            if node["type"].endswith("Layer")
            and object_path.startswith(node["object_path"].rstrip("/") + "/")
        ]
        return max(candidates, key=lambda node: len(node["object_path"]), default=None)

    def top_level_layer_candidates(part_name: str) -> list[dict[str, Any]]:
        candidates = [
            node for node in nodes_by_part.get(part_name, [])
            if node["type"].endswith("Layer")
        ]
        return [
            candidate for candidate in candidates
            if not any(
                candidate["object_path"].startswith(
                    other["object_path"].rstrip("/") + "/"
                )
                for other in candidates
                if other["object_path"] != candidate["object_path"]
            )
        ]

    def resolve_layer_item(
        part_name: str,
        item_path: str,
        item: Any = None,
        edge: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str, int]:
        if isinstance(item, dict):
            candidate = node_by_location.get((part_name, item_path))
            if candidate and candidate["type"].endswith("Layer"):
                return candidate, "resolved_inline", 1
            return None, "inline_non_layer_object", 0

        if edge is None and isinstance(item, str):
            edge = edges_by_source.get((part_name, item_path))
        if edge is None:
            return None, "unindexed_reference", 0
        if edge["status"] != "cim_part":
            return None, edge["status"], 0

        candidates = top_level_layer_candidates(edge["target_part"])
        if len(candidates) == 1:
            return candidates[0], "resolved", 1
        if len(candidates) > 1:
            return None, "ambiguous_layer_objects", len(candidates)
        return None, "target_has_no_layer_object", 0

    def child_layer_references(parent_node: dict[str, Any]):
        parent_part = parent_node["part_path"]
        parent_path = parent_node["object_path"]
        found: list[tuple[int, str, dict[str, Any] | None, str, int]] = []

        # CIMGroupLayerDefinition.layers and CIMSubtypeGroupLayerDefinition.subtypeLayers
        # are repository-path arrays. Only references whose nearest owning layer is
        # this parent are direct children; deeper descendants are visited recursively.
        for edge in edges:
            if edge["source_part"] != parent_part:
                continue
            source_path = edge["source_object_path"]
            if not source_path.startswith(parent_path.rstrip("/") + "/"):
                continue
            tokens = pointer_tokens(source_path)
            if len(tokens) < 2 or tokens[-2].casefold() not in layer_collection_properties:
                continue
            if not tokens[-1].isdigit():
                continue
            nearest = nearest_layer_ancestor(parent_part, source_path)
            if nearest is None or nearest["object_path"] != parent_path:
                continue
            child, status, candidate_count = resolve_layer_item(
                parent_part, source_path, edge=edge
            )
            found.append((
                int(tokens[-1]), source_path, child, status, candidate_count,
            ))

        # The CIM can also embed child layer objects inline rather than storing
        # repository paths. Recognize those at the same ordered collection fields.
        for child_node in nodes_by_part.get(parent_part, []):
            child_path = child_node["object_path"]
            if not child_path.startswith(parent_path.rstrip("/") + "/"):
                continue
            tokens = pointer_tokens(child_path)
            if len(tokens) < 2 or tokens[-2].casefold() not in layer_collection_properties:
                continue
            if not tokens[-1].isdigit() or not child_node["type"].endswith("Layer"):
                continue
            nearest = nearest_layer_ancestor(parent_part, child_path)
            if nearest is None or nearest["object_path"] != parent_path:
                continue
            found.append((
                int(tokens[-1]), child_path, child_node, "resolved_inline", 1,
            ))

        # One CIM list item can be represented by either an edge or an inline node,
        # never both. Stable path ordering breaks ties without exposing names.
        found.sort(key=lambda item: (item[0], item[1]))
        return found

    map_layer_references: list[dict[str, Any]] = []

    def append_layer_tree(
        map_node: dict[str, Any],
        layer_node: dict[str, Any] | None,
        reference_status: str,
        candidate_count: int,
        layer_order_path: list[int],
        parent_node: dict[str, Any] | None,
        ancestry: frozenset[tuple[str, str]],
    ) -> None:
        map_reachable = map_node["part_path"] in reachable_parts
        location = (
            (layer_node["part_path"], layer_node["object_path"])
            if layer_node is not None else None
        )
        map_layer_references.append({
            "map_part": map_node["part_path"],
            "map_object_path": map_node["object_path"],
            "map_name": map_node.get("name"),
            "map_reachable": map_reachable,
            "layer_order": layer_order_path[0],
            "layer_order_path": list(layer_order_path),
            "layer_depth": len(layer_order_path) - 1,
            "parent_layer_part": parent_node["part_path"] if parent_node else None,
            "parent_layer_object_path": parent_node["object_path"] if parent_node else None,
            "layer_part": layer_node["part_path"] if layer_node else None,
            "layer_object_path": layer_node["object_path"] if layer_node else None,
            "layer_type": layer_node["type"] if layer_node else None,
            "layer_name": layer_node.get("name") if layer_node else None,
            "reference_status": reference_status,
            "candidate_layer_object_count": candidate_count,
            "data_source_indexes": (
                list(data_source_indexes.get(location, [])) if location else []
            ),
        })

        if layer_node is None or location in ancestry:
            return
        next_ancestry = ancestry | {location}
        for child_order, _, child_node, child_status, child_count in child_layer_references(layer_node):
            append_layer_tree(
                map_node,
                child_node,
                child_status,
                child_count,
                [*layer_order_path, child_order],
                layer_node,
                next_ancestry,
            )

    map_table_references: list[dict[str, Any]] = []

    def resolve_table_item(
        part_name: str,
        item_path: str,
        item: Any,
    ) -> tuple[dict[str, Any] | None, str, int]:
        if isinstance(item, dict):
            candidate = node_by_location.get((part_name, item_path))
            if candidate and candidate["type"] == "CIMStandaloneTable":
                return candidate, "resolved_inline", 1
            return None, "inline_non_table_object", 0
        if not isinstance(item, str):
            return None, "unsupported_table_reference", 0
        edge = edges_by_source.get((part_name, item_path))
        if edge is None:
            return None, "unindexed_reference", 0
        if edge["status"] != "cim_part":
            return None, edge["status"], 0
        candidates = [
            node for node in nodes_by_part.get(edge["target_part"], [])
            if node["type"] == "CIMStandaloneTable"
        ]
        top_level = [
            candidate for candidate in candidates
            if not any(
                candidate["object_path"].startswith(
                    other["object_path"].rstrip("/") + "/"
                )
                for other in candidates
                if other["object_path"] != candidate["object_path"]
            )
        ]
        if len(top_level) == 1:
            return top_level[0], "resolved", 1
        if len(top_level) > 1:
            return None, "ambiguous_table_objects", len(top_level)
        return None, "target_has_no_table_object", 0

    for map_node in nodes:
        if map_node["type"] != "CIMMap":
            continue
        map_object = map_node.get("_object")
        if not isinstance(map_object, dict):
            continue

        layer_property = "layers"
        layer_items = map_object.get(layer_property)
        if not isinstance(layer_items, list):
            layer_property = "layerDefinitions"
            layer_items = map_object.get(layer_property)
        if isinstance(layer_items, list):
            layer_array_path = _pointer(map_node["object_path"], layer_property)
            for layer_order, item in enumerate(layer_items):
                item_path = _pointer(layer_array_path, layer_order)
                layer_node, status, candidate_count = resolve_layer_item(
                    map_node["part_path"], item_path, item=item
                )
                append_layer_tree(
                    map_node,
                    layer_node,
                    status,
                    candidate_count,
                    [layer_order],
                    None,
                    frozenset(),
                )

        table_property = "standaloneTables"
        table_items = map_object.get(table_property)
        if not isinstance(table_items, list):
            table_property = "standalonetables"
            table_items = map_object.get(table_property)
        if isinstance(table_items, list):
            table_array_path = _pointer(map_node["object_path"], table_property)
            for table_order, item in enumerate(table_items):
                item_path = _pointer(table_array_path, table_order)
                table_node, status, candidate_count = resolve_table_item(
                    map_node["part_path"], item_path, item
                )
                location = (
                    (table_node["part_path"], table_node["object_path"])
                    if table_node is not None else None
                )
                map_table_references.append({
                    "map_part": map_node["part_path"],
                    "map_object_path": map_node["object_path"],
                    "map_name": map_node.get("name"),
                    "map_reachable": map_node["part_path"] in reachable_parts,
                    "table_order": table_order,
                    "table_part": table_node["part_path"] if table_node else None,
                    "table_object_path": table_node["object_path"] if table_node else None,
                    "table_name": table_node.get("name") if table_node else None,
                    "reference_status": status,
                    "candidate_table_object_count": candidate_count,
                    "data_source_indexes": (
                        list(data_source_indexes.get(location, [])) if location else []
                    ),
                })

    return {
        "schema_version": 1,
        "archive_member_count": len(archive_members),
        "cim_part_count": len(parsed),
        "project_root_part_count": len(project_roots),
        "reachable_parts": sorted(reachable_parts),
        "unreachable_parts": sorted(set(parsed) - reachable_parts),
        "part_graph_edge_count": sum(len(targets) for targets in part_graph_edges.values()),
        "reachable_node_type_counts": dict(sorted(reachable_node_types.items())),
        "nodes": nodes,
        "edges": edges,
        "data_sources": data_sources,
        "map_layer_references": map_layer_references,
        "map_table_references": map_table_references,
        "node_type_counts": dict(sorted(node_types.items())),
    }


def summarize_aprx_graph(graph: dict[str, Any]) -> dict[str, Any]:
    """Return aggregate-only graph statistics safe for sanitized fixture artifacts."""
    node_types = Counter(graph.get("node_type_counts", {}))
    edge_counts = Counter(edge.get("status", "invalid") for edge in graph.get("edges", []))
    factory_counts: Counter[str] = Counter()
    dataset_type_counts: Counter[str] = Counter()
    workspace_counts: Counter[str] = Counter()
    connection_type_counts: Counter[str] = Counter()
    for source in graph.get("data_sources", []):
        factory_counts[str(source.get("workspace_factory") or "unknown")] += 1
        dataset_type_counts[str(source.get("dataset_type") or "unknown")] += 1
        connection_type_counts[str(source.get("connection_type") or "unknown")] += 1
        workspace_counts[str(source.get("workspace_status") or "unknown")] += 1

    layer_references = graph.get("map_layer_references", [])
    group_instances: dict[tuple[Any, ...], int] = {}
    group_layer_type_counts: Counter[str] = Counter()
    for item in layer_references:
        layer_type = str(item.get("layer_type") or "")
        if (
            "grouplayer" in layer_type.casefold()
            and item.get("layer_part")
            and item.get("layer_object_path")
        ):
            group_key = (
                item.get("map_part"),
                item.get("map_object_path"),
                item.get("layer_part"),
                item.get("layer_object_path"),
            )
            group_instances[group_key] = 0
            safe_type = (
                layer_type
                if layer_type in {"CIMGroupLayer", "CIMSubtypeGroupLayer"}
                else "OtherGroupLayerType"
            )
            group_layer_type_counts[safe_type] += 1
    for item in layer_references:
        parent_key = (
            item.get("map_part"),
            item.get("map_object_path"),
            item.get("parent_layer_part"),
            item.get("parent_layer_object_path"),
        )
        if parent_key in group_instances:
            group_instances[parent_key] += 1
    group_child_histogram = Counter(group_instances.values())

    return {
        "schema_version": 1,
        "archive_member_count": int(graph.get("archive_member_count", 0)),
        "cim_part_count": int(graph.get("cim_part_count", 0)),
        "project_root_part_count": int(graph.get("project_root_part_count", 0)),
        "reachable_part_count": len(graph.get("reachable_parts", [])),
        "unreachable_part_count": len(graph.get("unreachable_parts", [])),
        "part_graph_edge_count": int(graph.get("part_graph_edge_count", 0)),
        "map_layer_reference_count": len(graph.get("map_layer_references", [])),
        "reachable_map_layer_reference_count": sum(
            1 for item in graph.get("map_layer_references", []) if item.get("map_reachable")
        ),
        "map_layer_resolved_reference_count": sum(
            1 for item in graph.get("map_layer_references", [])
            if item.get("reference_status") in {"resolved", "resolved_inline"}
        ),
        "map_layer_unresolved_reference_count": sum(
            1 for item in graph.get("map_layer_references", [])
            if item.get("reference_status") not in {"resolved", "resolved_inline"}
        ),
        "map_layer_reference_status_counts": dict(sorted(Counter(
            item.get("reference_status", "unknown")
            for item in graph.get("map_layer_references", [])
        ).items())),
        "map_layer_nested_reference_count": sum(
            1 for item in graph.get("map_layer_references", [])
            if item.get("layer_depth", 0) > 0
        ),
        "group_layer_instance_count": len(group_instances),
        "group_child_reference_count": sum(group_instances.values()),
        "group_layers_with_multiple_children_count": sum(
            1 for child_count in group_instances.values() if child_count > 1
        ),
        "max_group_layer_child_count": max(group_instances.values(), default=0),
        "group_child_count_histogram": dict(sorted(
            (str(child_count), group_count)
            for child_count, group_count in group_child_histogram.items()
        )),
        "group_layer_type_counts": dict(sorted(group_layer_type_counts.items())),
        "map_table_reference_count": len(graph.get("map_table_references", [])),
        "reachable_map_table_reference_count": sum(
            1 for item in graph.get("map_table_references", []) if item.get("map_reachable")
        ),
        "reachable_map_table_resolved_reference_count": sum(
            1 for item in graph.get("map_table_references", [])
            if item.get("map_reachable")
            and item.get("reference_status") in {"resolved", "resolved_inline"}
        ),
        "map_table_resolved_reference_count": sum(
            1 for item in graph.get("map_table_references", [])
            if item.get("reference_status") in {"resolved", "resolved_inline"}
        ),
        "map_table_unresolved_reference_count": sum(
            1 for item in graph.get("map_table_references", [])
            if item.get("reference_status") not in {"resolved", "resolved_inline"}
        ),
        "map_table_reference_status_counts": dict(sorted(Counter(
            item.get("reference_status", "unknown")
            for item in graph.get("map_table_references", [])
        ).items())),
        "reachable_map_object_count": Counter(graph.get("reachable_node_type_counts", {})).get("CIMMap", 0),
        "reachable_layout_object_count": Counter(graph.get("reachable_node_type_counts", {})).get("CIMLayout", 0),
        "reachable_layer_object_count": sum(
            v for k, v in Counter(graph.get("reachable_node_type_counts", {})).items()
            if k.endswith("Layer")
        ),
        "reachable_standalone_table_object_count": Counter(
            graph.get("reachable_node_type_counts", {})
        ).get("CIMStandaloneTable", 0),
        "project_object_count": sum(v for k, v in node_types.items() if k in {"CIMProject", "CIMGISProject"}),
        "map_object_count": node_types.get("CIMMap", 0),
        "layout_object_count": node_types.get("CIMLayout", 0),
        "layer_object_count": sum(v for k, v in node_types.items() if k.endswith("Layer")),
        "standalone_table_object_count": node_types.get("CIMStandaloneTable", 0),
        "cimpath_reference_count": sum(edge_counts.values()),
        "cimpath_cim_part_edge_count": edge_counts.get("cim_part", 0),
        "cimpath_package_resource_edge_count": edge_counts.get("package_resource", 0),
        "cimpath_missing_edge_count": edge_counts.get("missing", 0),
        "cimpath_invalid_edge_count": edge_counts.get("invalid", 0),
        "data_connection_count": len(graph.get("data_sources", [])),
        "connection_type_counts": dict(sorted(connection_type_counts.items())),
        "workspace_factory_counts": dict(sorted(factory_counts.items())),
        "dataset_type_counts": dict(sorted(dataset_type_counts.items())),
        "workspace_resolution_counts": dict(sorted(workspace_counts.items())),
        "privacy": {
            "project_names_included": False,
            "item_names_included": False,
            "member_paths_included": False,
            "workspace_paths_included": False,
            "connection_strings_included": False,
            "dataset_names_included": False,
            "raw_cim_included": False,
        },
    }
