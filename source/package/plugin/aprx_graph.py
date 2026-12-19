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

    return {
        "schema_version": 1,
        "archive_member_count": int(graph.get("archive_member_count", 0)),
        "cim_part_count": int(graph.get("cim_part_count", 0)),
        "project_root_part_count": int(graph.get("project_root_part_count", 0)),
        "reachable_part_count": len(graph.get("reachable_parts", [])),
        "unreachable_part_count": len(graph.get("unreachable_parts", [])),
        "part_graph_edge_count": int(graph.get("part_graph_edge_count", 0)),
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
