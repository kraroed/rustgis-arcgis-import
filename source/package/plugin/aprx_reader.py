"""License-free, read-only structural reader for ArcGIS Pro APRX archives.

This module deliberately reports aggregate structure only. It does not claim to
reconstruct a project or to understand every CIM class. It accepts CIM XML and
JSON parts and never invokes ArcGIS Pro, ArcPy, or an Esri runtime.
"""
from __future__ import annotations

import json
import re
import stat
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path, PurePosixPath
from unicodedata import normalize as unicode_normalize
from urllib.parse import unquote
from typing import Any

MAX_PARTS = 20_000
MAX_PART_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_CIM_DEPTH = 128
MAX_CIM_NODES = 1_000_000
CIMPATH_PREFIX = "CIMPATH="


def _safe_member(name: str) -> str:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or not path.parts or any(p in ("", ".", "..") for p in path.parts):
        raise ValueError("APRX contains an unsafe archive member path.")
    if re.match(r"^[A-Za-z]:", normalized) or "\\x00" in normalized:
        raise ValueError("APRX contains an unsafe archive member path.")
    return normalized


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml_to_value(element: ET.Element, depth: int = 0) -> Any:
    if depth > MAX_CIM_DEPTH:
        raise ValueError("APRX CIM XML nesting exceeds the safety limit.")
    xsi_type = next((v for k, v in element.attrib.items()
                     if _local_name(k).lower() == "type"), "")
    cim_type = xsi_type.rsplit(":", 1)[-1]
    if cim_type.startswith("ArrayOf"):
        return [_xml_to_value(child, depth + 1) for child in element]
    if not list(element):
        return element.text or ""
    result: dict[str, Any] = {}
    for child in element:
        key = _local_name(child.tag).lower()
        value = _xml_to_value(child, depth + 1)
        if key in result:
            if not isinstance(result[key], list):
                result[key] = [result[key]]
            result[key].append(value)
        else:
            result[key] = value
    if cim_type:
        result["type"] = cim_type
    elif _local_name(element.tag).startswith("CIM"):
        result["type"] = _local_name(element.tag)
    return result


def _lower_keys(value: Any, depth: int = 0) -> Any:
    if depth > MAX_CIM_DEPTH:
        raise ValueError("APRX CIM JSON nesting exceeds the safety limit.")
    if isinstance(value, dict):
        return {str(k).lower(): _lower_keys(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_lower_keys(v, depth + 1) for v in value]
    return value


def _parse_part(name: str, raw: bytes) -> tuple[Any | None, str | None]:
    data = raw.lstrip(b"\\xef\\xbb\\xbf").lstrip()
    if not data:
        return None, None
    if data.startswith((b"{", b"[")):
        try:
            value = _lower_keys(json.loads(data.decode("utf-8-sig")))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
            return None, "json"
        if isinstance(value, dict) and str(value.get("type", "")).startswith("CIM"):
            return value, "json"
        return None, None
    if data.startswith(b"<"):
        # ElementTree does not fetch external resources; reject declarations
        # explicitly to keep the parser's accepted subset conservative.
        upper = data.upper()
        if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
            return None, "xml"
        try:
            root = ET.fromstring(data)
        except (ET.ParseError, RecursionError, ValueError):
            return None, "xml"
        root_type = next((v.rsplit(":", 1)[-1] for k, v in root.attrib.items()
                          if _local_name(k).lower() == "type"), _local_name(root.tag))
        if not root_type.startswith("CIM"):
            return None, None
        return _xml_to_value(root), "xml"
    return None, None


def _walk(value: Any, depth: int = 0):
    if depth > MAX_CIM_DEPTH:
        raise ValueError("APRX CIM object nesting exceeds the safety limit.")
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child, depth + 1)


def _references(value: Any, depth: int = 0):
    if depth > MAX_CIM_DEPTH:
        raise ValueError("APRX CIM reference nesting exceeds the safety limit.")
    if isinstance(value, dict):
        for child in value.values():
            yield from _references(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from _references(child, depth + 1)
    elif isinstance(value, str) and CIMPATH_PREFIX.lower() in value.lower():
        match = re.search(re.escape(CIMPATH_PREFIX), value, re.IGNORECASE)
        if match:
            yield value[match.end():].strip()


def _normalize_cimpath(value: str) -> str | None:
    """Return a safe archive-root key for an internal CIMPATH URI.

    Esri's documented CIMPATH values identify project items from the project
    archive root (for example map/<id>.xml or layout/<id>.json). They are not
    filesystem paths and are not resolved relative to the containing CIM part.
    """
    decoded = unicode_normalize("NFC", unquote(value)).replace("\\\\", "/").replace("\\", "/")
    if not decoded or decoded.startswith("/") or re.match(r"^[A-Za-z]:", decoded):
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in decoded):
        return None
    segments = decoded.split("/")
    if any(segment in ("", ".", "..") for segment in segments):
        return None
    return decoded.casefold()


def inspect_aprx(path: Path) -> dict[str, Any]:
    """Inspect ZIP-based APRX CIM parts without exposing names or source data."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("APRX source must be a regular, non-symbolic-link file.")
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError("APRX archive exceeds the 512 MiB safety limit.")
    if not zipfile.is_zipfile(path):
        raise ValueError("APRX is not a ZIP-based project archive.")

    raw_parts: dict[str, bytes] = {}
    archive_member_keys: set[str] = set()
    total_bytes = 0
    with zipfile.ZipFile(path, "r") as archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        if len(infos) > MAX_PARTS:
            raise ValueError("APRX contains too many archive members.")
        for info in infos:
            member = _safe_member(info.filename)
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ValueError("APRX contains a symbolic link.")
            key = unicode_normalize("NFC", member).casefold()
            if key in archive_member_keys:
                raise ValueError("APRX contains duplicate normalized archive member paths.")
            archive_member_keys.add(key)
            if not member.lower().endswith((".xml", ".json")):
                continue
            if info.file_size < 0 or info.file_size > MAX_PART_BYTES:
                raise ValueError("APRX CIM part exceeds the per-file safety limit.")
            total_bytes += info.file_size
            if total_bytes > MAX_TOTAL_BYTES:
                raise ValueError("APRX CIM parts exceed the total safety limit.")
            raw_parts[member] = archive.read(info)

    parsed: dict[str, Any] = {}
    formats: Counter[str] = Counter()
    unparsed_candidate_count = 0
    for name, raw in sorted(raw_parts.items(), key=lambda item: item[0].casefold()):
        value, fmt = _parse_part(name, raw)
        if fmt:
            if value is None:
                unparsed_candidate_count += 1
            else:
                parsed[name] = value
                formats[fmt] += 1

    if not parsed:
        raise ValueError("APRX contains no recognized CIM XML or JSON project parts.")

    objects: Counter[str] = Counter()
    references: list[str] = []
    visited_nodes = 0
    for root in parsed.values():
        for node in _walk(root):
            visited_nodes += 1
            if visited_nodes > MAX_CIM_NODES:
                raise ValueError("APRX CIM object count exceeds the safety limit.")
            if isinstance(node, dict):
                kind = node.get("type")
                if isinstance(kind, str) and kind.startswith("CIM"):
                    objects[kind] += 1
        for reference in _references(root):
            references.append(reference)
            if len(references) > MAX_CIM_NODES:
                raise ValueError("APRX CIM reference count exceeds the safety limit.")

    archive_keys = {unicode_normalize("NFC", name).casefold() for name in archive_member_keys}
    cim_part_keys = {unicode_normalize("NFC", name).casefold() for name in parsed}
    cim_part_refs = 0
    resource_refs = 0
    unresolved_refs = 0
    invalid_refs = 0
    for reference in references:
        normalized = _normalize_cimpath(reference)
        if normalized is None:
            invalid_refs += 1
        elif normalized not in archive_keys:
            unresolved_refs += 1
        elif normalized in cim_part_keys:
            cim_part_refs += 1
        else:
            resource_refs += 1
    resolved = cim_part_refs + resource_refs
    dangling = unresolved_refs + invalid_refs

    return {
        "schema_version": 1,
        "format": "aprx-cim-archive",
        "archive_member_count": len(archive_member_keys),
        "cim_part_count": len(parsed),
        "cim_xml_part_count": formats["xml"],
        "cim_json_part_count": formats["json"],
        "unparsed_candidate_part_count": unparsed_candidate_count,
        "cim_object_counts": dict(sorted(objects.items())),
        "map_count": sum(v for k, v in objects.items() if k == "CIMMap"),
        "layout_count": sum(v for k, v in objects.items() if k == "CIMLayout"),
        "layer_object_count": sum(v for k, v in objects.items()
                                  if k.startswith("CIM") and k.endswith("Layer")),
        "standalone_table_count": sum(v for k, v in objects.items()
                                      if k == "CIMStandaloneTable"),
        "cimpath_reference_count": len(references),
        "resolved_cimpath_reference_count": resolved,
        "cimpath_cim_part_reference_count": cim_part_refs,
        "cimpath_package_resource_reference_count": resource_refs,
        "unresolved_cimpath_reference_count": dangling,
        "missing_cimpath_reference_count": unresolved_refs,
        "invalid_cimpath_reference_count": invalid_refs,
        "privacy": {
            "member_names_included": False,
            "item_names_included": False,
            "paths_included": False,
            "connection_strings_included": False,
            "xml_json_payloads_included": False,
            "source_data_included": False,
        },
        "limitations": [
            "Structural inspection only; no project reconstruction is claimed.",
            "Only ZIP-contained CIM XML and JSON parts are interpreted.",
            "Unknown CIM classes and unsupported project constructs are retained as counts, not converted.",
        ],
    }
