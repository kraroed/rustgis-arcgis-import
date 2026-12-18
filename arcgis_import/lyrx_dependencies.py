"""Bounded, credential-safe inspection of documented ArcGIS Pro .lyrx CIM JSON.

This module inventories dataConnection references only. It does not convert layers,
interpret renderers, or claim complete dependency resolution.
"""
from __future__ import annotations

import json
import posixpath
import re
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

MAX_LYRX_JSON_BYTES = 8 * 1024 * 1024
MAX_LYRX_NODES = 100_000
MAX_LYRX_DEPTH = 64

_SENSITIVE_VALUE = re.compile(
    r"(?i)(password|passwd|pwd|token|secret|api[_-]?key|credential)(\s*[=:]\s*)([^;,&\s]+)"
)
_ENTERPRISE_FACTORIES = (
    "sde", "enterprise", "sqlserver", "postgres", "oracle", "db2",
    "redshift", "snowflake",
)
_LOCAL_FACTORIES = (
    "filegdb", "filesystem", "shapefile", "raster", "sqlite",
    "geopackage", "memory",
)


def _safe_text(value: Any, limit: int = 512) -> str:
    text = str(value or "").strip()
    text = _SENSITIVE_VALUE.sub(r"\1\2[REDACTED]", text)
    return text[:limit]


def _database_value(connection_string: str) -> str:
    """Extract only a local database locator; never return the raw connection string."""
    if not connection_string:
        return ""
    values: dict[str, str] = {}
    for item in connection_string.split(";"):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        values[key.strip().upper()] = value.strip().strip('"').strip("'")
    for key in ("DATABASE", "DB_CONNECTION_PROPERTIES"):
        if values.get(key):
            return values[key]
    if "=" not in connection_string:
        return connection_string.strip().strip('"').strip("'")
    return ""


def _normalized_relative(value: str, base: str = "") -> str | None:
    raw = value.strip().replace("\\", "/")
    if not raw or raw.startswith("//"):
        return None
    if PureWindowsPath(value).is_absolute() or PurePosixPath(raw).is_absolute():
        return None
    candidate = posixpath.normpath(posixpath.join(base, raw) if base else raw)
    if candidate in ("", ".", "..") or candidate.startswith("../"):
        return None
    return PurePosixPath(candidate).as_posix()


def _connection_status(
    connection: dict[str, Any],
    layer_path: str,
    package_paths: set[str],
    geodatabase_roots: set[str],
) -> dict[str, Any]:
    factory = _safe_text(connection.get("workspaceFactory"), 128)
    dataset = _safe_text(connection.get("dataset"), 256)
    raw_connection = str(connection.get("workspaceConnectionString") or "").strip()
    database = _database_value(raw_connection)
    lowered_factory = factory.casefold()
    folded_connection = raw_connection.casefold()

    result: dict[str, Any] = {
        "workspace_factory": factory or None,
        "dataset": dataset or None,
        "status": "unresolved",
        "resolved_package_path": None,
        "note": None,
    }

    if (
        folded_connection.startswith(("http://", "https://", "ftp://"))
        or "url=" in folded_connection
        or raw_connection.startswith(("\\\\", "//"))
        or PureWindowsPath(database).is_absolute()
        or PurePosixPath(database.replace("\\", "/")).is_absolute()
        or any(marker in folded_connection for marker in ("server=", "instance=", "user=", "password="))
        or any(marker in lowered_factory for marker in _ENTERPRISE_FACTORIES)
    ):
        result["status"] = "external"
        result["note"] = "Service, network, absolute-path, or enterprise connection; not embedded-path resolved."
        return result

    if not any(marker in lowered_factory for marker in _LOCAL_FACTORIES):
        result["status"] = "unsupported"
        result["note"] = "Workspace factory is not in the bounded local-file resolver."
        return result

    if not database:
        result["note"] = "No local DATABASE locator was present in the documented data connection."
        return result

    parent = PurePosixPath(layer_path).parent.as_posix()
    bases = (parent, "")
    candidates: set[str] = set()
    for base in bases:
        db_path = _normalized_relative(database, base)
        if not db_path:
            continue
        candidates.add(db_path)
        if dataset:
            dataset_path = dataset.replace("\\", "/").lstrip("/")
            if not PureWindowsPath(dataset).is_absolute() and not PurePosixPath(dataset_path).is_absolute():
                joined = _normalized_relative(posixpath.join(db_path, dataset_path))
                if joined:
                    candidates.add(joined)
                    if not PurePosixPath(dataset_path).suffix:
                        if "shapefile" in lowered_factory:
                            candidates.add(joined + ".shp")
                        elif "raster" in lowered_factory:
                            candidates.update(joined + ext for ext in (".tif", ".tiff", ".img"))
        if PurePosixPath(db_path).suffix.casefold() == ".gdb":
            candidates.add(db_path)

    folded_files = {item.casefold(): item for item in package_paths}
    folded_gdbs = {item.casefold(): item for item in geodatabase_roots}
    matches: dict[str, str] = {}
    for candidate in candidates:
        folded = candidate.casefold()
        if folded in folded_files:
            matches[folded_files[folded]] = candidate
        if folded in folded_gdbs:
            matches[folded_gdbs[folded]] = candidate

    if len(matches) == 1:
        result["status"] = "packaged"
        result["resolved_package_path"] = next(iter(matches))
        result["note"] = "Relative data reference matched an exact package path or geodatabase root."
    elif len(matches) > 1:
        result["note"] = "Relative data reference matched multiple package resources; no guess was made."
    else:
        result["note"] = "Relative data reference did not match an exact package resource."
    return result


def inspect_lyrx_dependencies(
    payload: bytes,
    layer_path: str,
    package_paths: set[str],
    geodatabase_roots: set[str],
) -> dict[str, Any]:
    """Inspect bounded documented CIM JSON dataConnection objects in one .lyrx file."""
    if len(payload) > MAX_LYRX_JSON_BYTES:
        return {
            "layer_path": layer_path,
            "status": "not_inspected",
            "connection_count": 0,
            "connections": [],
            "warnings": [f"Layer definition exceeds the {MAX_LYRX_JSON_BYTES}-byte inspection limit."],
        }
    try:
        document = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        return {
            "layer_path": layer_path,
            "status": "not_inspected",
            "connection_count": 0,
            "connections": [],
            "warnings": ["Layer definition is not valid bounded UTF-8 JSON."],
        }
    if not isinstance(document, dict) or not isinstance(document.get("layerDefinitions"), list):
        return {
            "layer_path": layer_path,
            "status": "not_inspected",
            "connection_count": 0,
            "connections": [],
            "warnings": ["Expected the documented layerDefinitions JSON array was not found."],
        }

    stack: list[tuple[Any, int]] = [(document["layerDefinitions"], 0)]
    connections: list[dict[str, Any]] = []
    visited = 0
    warnings: list[str] = []
    while stack:
        node, depth = stack.pop()
        visited += 1
        if visited > MAX_LYRX_NODES:
            warnings.append(f"Layer definition traversal stopped at the {MAX_LYRX_NODES}-node safety limit.")
            break
        if depth > MAX_LYRX_DEPTH:
            warnings.append(f"Layer definition traversal stopped at the {MAX_LYRX_DEPTH}-level depth limit.")
            continue
        if isinstance(node, dict):
            data_connection = node.get("dataConnection")
            if isinstance(data_connection, dict):
                connections.append(data_connection)
            for value in node.values():
                if isinstance(value, (dict, list)):
                    stack.append((value, depth + 1))
            elif isinstance(node, list):
                for value in node:
                    if isinstance(value, (dict, list)):
                        stack.append((value, depth + 1))

    # Avoid duplicate discovery when a connection object is nested under another connection.
    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for connection in connections:
        key = (
            str(connection.get("workspaceFactory") or ""),
            str(connection.get("workspaceConnectionString") or ""),
            str(connection.get("dataset") or ""),
        )
        unique.setdefault(key, connection)

    inspected = [
        _connection_status(connection, layer_path, package_paths, geodatabase_roots)
        for connection in unique.values()
    ]
    counts: dict[str, int] = {}
    for item in inspected:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    if warnings:
        status = "partially_inspected"
    elif not inspected:
        status = "inspected_no_connections"
    else:
        status = "inspected"
    return {
        "layer_path": layer_path,
        "status": status,
        "connection_count": len(inspected),
        "status_counts": counts,
        "connections": inspected,
        "warnings": warnings,
    }
