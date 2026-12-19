"""Adapters for preserved ArcGIS package source and license-free APRX inspection."""
from __future__ import annotations

import importlib.util
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType


def _load_preserved_source() -> ModuleType:
    source = (
        Path(__file__).resolve().parents[1]
        / "source"
        / "package"
        / "plugin"
        / "main.py"
    )
    if not source.is_file():
        raise RuntimeError("The preserved ArcGIS package importer source is missing from this plugin.")
    spec = importlib.util.spec_from_file_location("_arcgis_package_import_source", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the preserved ArcGIS package importer source.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_aprx_reader():
    source = (
        Path(__file__).resolve().parents[1]
        / "source"
        / "package"
        / "plugin"
        / "aprx_reader.py"
    )
    if not source.is_file():
        raise RuntimeError("The license-free APRX reader source is missing from this plugin.")
    spec = importlib.util.spec_from_file_location("_arcgis_aprx_reader", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the license-free APRX reader.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_SOURCE = _load_preserved_source()
_APRX_READER = _load_aprx_reader()
inspect_package = _SOURCE.inspect_package
extract_package = _SOURCE.extract_package
inspect_aprx = _APRX_READER.inspect_aprx


def inspect_extracted_aprx(root: Path) -> dict:
    """Return an aggregate, name-free inspection summary for APRX files in a tree."""
    paths = sorted(p for p in Path(root).rglob("*") if p.is_file() and p.suffix.lower() == ".aprx")
    if not paths:
        return {
            "status": "no_aprx_found",
            "project_count": 0,
            "readable_project_count": 0,
            "unsupported_project_count": 0,
            "privacy": {"project_names_included": False, "paths_included": False},
        }

    reports = []
    unsupported = 0
    for path in paths:
        try:
            reports.append(inspect_aprx(path))
        except Exception:
            unsupported += 1

    object_counts: Counter[str] = Counter()
    for report in reports:
        object_counts.update(report["cim_object_counts"])
    readable = len(reports)
    unparsed = sum(x["unparsed_candidate_part_count"] for x in reports)
    resolved = sum(x["resolved_cimpath_reference_count"] for x in reports)
    cim_part_refs = sum(x["cimpath_cim_part_reference_count"] for x in reports)
    resource_refs = sum(x["cimpath_package_resource_reference_count"] for x in reports)
    missing_refs = sum(x["missing_cimpath_reference_count"] for x in reports)
    invalid_refs = sum(x["invalid_cimpath_reference_count"] for x in reports)
    unresolved = sum(x["unresolved_cimpath_reference_count"] for x in reports)
    partial = unsupported > 0 or unparsed > 0 or unresolved > 0
    return {
        "status": "partial" if partial else "inspected",
        "project_count": len(paths),
        "readable_project_count": readable,
        "unsupported_project_count": unsupported,
        "total_archive_member_count": sum(x["archive_member_count"] for x in reports),
        "total_cim_part_count": sum(x["cim_part_count"] for x in reports),
        "total_cim_xml_part_count": sum(x["cim_xml_part_count"] for x in reports),
        "total_cim_json_part_count": sum(x["cim_json_part_count"] for x in reports),
        "total_unparsed_candidate_part_count": unparsed,
        "total_map_count": sum(x["map_count"] for x in reports),
        "total_layout_count": sum(x["layout_count"] for x in reports),
        "total_layer_object_count": sum(x["layer_object_count"] for x in reports),
        "total_standalone_table_count": sum(x["standalone_table_count"] for x in reports),
        "total_cimpath_reference_count": sum(x["cimpath_reference_count"] for x in reports),
        "total_resolved_cimpath_reference_count": resolved,
        "total_cimpath_cim_part_reference_count": cim_part_refs,
        "total_cimpath_package_resource_reference_count": resource_refs,
        "total_missing_cimpath_reference_count": missing_refs,
        "total_invalid_cimpath_reference_count": invalid_refs,
        "total_unresolved_cimpath_reference_count": unresolved,
        "cim_object_counts": dict(sorted(object_counts.items())),
        "privacy": {
            "project_names_included": False,
            "member_names_included": False,
            "item_names_included": False,
            "paths_included": False,
            "connection_strings_included": False,
            "cim_payloads_included": False,
        },
        "limitations": [
            "Structural inspection only; the APRX project is not reconstructed.",
            "Unresolved CIMPATH references require further project-graph analysis.",
            "Unknown or unsupported CIM structures are not converted.",
        ],
    }


def inspect_package_aprx(package: Path) -> dict:
    """Safely extract a package into a temporary folder and inspect its APRX files."""
    with TemporaryDirectory(prefix="rustgis-aprx-inspection-") as temp:
        destination = Path(temp) / "package"
        extract_package(Path(package), destination)
        return inspect_extracted_aprx(destination)
