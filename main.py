"""Unified RustGIS ArcGIS Import process-plugin entry point."""
from __future__ import annotations

import json
import platform
import shutil
import time
from pathlib import Path
from typing import Any

from rustgis_plugin import Request, host, serve

from arcgis_import.helpers import invoke_helper
from arcgis_import.package_import import (
    extract_package, inspect_package, inspect_package_aprx, inspect_extracted_aprx,
)
from arcgis_import.reports import conversion_report, utc_now
from arcgis_import.validation import (
    require_empty_destination,
    require_new_output_file,
    require_source_file,
    validate_native_layout,
    validate_native_style,
)


def _helper_path(kind: str) -> str:
    system = platform.system().lower()
    folder = {"windows": "windows", "darwin": "macos", "linux": "linux"}.get(system)
    if folder is None:
        raise RuntimeError(f"ArcGIS Import has no bundled converter for platform '{system}'.")
    suffix = ".exe" if system == "windows" else ""
    return f"bin/{folder}/{kind}-converter{suffix}"


def _run_converter(req: Request, source_ext: str, output_ext: str, helper_kind: str) -> dict[str, Any]:
    source = require_source_file(req.params.get("path"), source_ext)
    destination = require_new_output_file(req.params.get("out_path"), output_ext)
    plugin_root = Path(__file__).resolve().parent
    helper = _helper_path(helper_kind)
    request = {
        "abi": 1,
        "kind": "tool",
        "id": req.id,
        "params": {"path": str(source), "out_path": str(destination)},
    }

    started_at = utc_now()
    started = time.perf_counter()
    host.progress(f"Converting {source.name}…")
    try:
        details = invoke_helper(
            plugin_root,
            helper,
            request,
            expected_tool_id=req.id,
        )
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    try:
        if helper_kind == "style":
            native_count = validate_native_style(destination)
        else:
            native_count = validate_native_layout(destination)
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    details["native_output_items"] = native_count
    report = conversion_report(
        tool_id=req.id,
        source=source,
        destination=destination,
        details=details,
        started_at=started_at,
        duration_seconds=time.perf_counter() - started,
    )
    host.log(
        f"{source.name}: converted {report['counts']['converted'] or native_count} item(s); "
        f"saved {destination.name}."
    )
    return {"report": json.dumps(report, indent=2, ensure_ascii=False)}


def _package_path(req: Request) -> Path:
    path = require_source_file(req.params.get("package"), ".ppkx")
    # The package adapter supports both ZIP and 7-Zip containers. Do not
    # pre-reject 7z packages here; inspect_package/extract_package perform
    # the authoritative format and archive-safety validation.
    return path


def _inspect_package(req: Request) -> dict[str, Any]:
    package = _package_path(req)
    host.progress(f"Inspecting {package.name}…")
    report = inspect_package(package)
    report["aprx_inspection"] = inspect_package_aprx(package)
    report["workflow_status"] = "inspected"
    report["conversion_status"] = "not_started"
    host.log(f"Inspected {package.name}: {report['entry_count']} resource file(s) found.")
    return {"report": json.dumps(report, indent=2, ensure_ascii=False)}


def _extract_package(req: Request) -> dict[str, Any]:
    package = _package_path(req)
    destination = require_empty_destination(req.params.get("output"))
    host.progress(f"Extracting resources from {package.name}…")
    try:
        report = extract_package(package, destination)
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    report["aprx_inspection"] = inspect_extracted_aprx(destination)
    report["workflow_status"] = "resources_extracted"
    report["converted_resource_count"] = 0
    report["project_reconstructed"] = False
    report["notes"] = list(report.get("notes") or []) + [
        "This workflow safely extracts original package resources. It does not yet reconstruct the .aprx project or convert every contained resource into RustGIS-native form."
    ]
    Path(report["report_path"]).write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    host.log(f"Extracted {report['extracted_file_count']} resource file(s) to {destination}.")
    return {"report": json.dumps(report, indent=2, ensure_ascii=False)}


def _support_summary() -> dict[str, Any]:
    support = {
        ".stylx": {
            "status": "supported_with_limitations",
            "workflow": "ArcGIS Style Library to .rgisstyle",
            "notes": "Point, line, polygon and picture-marker conversion is implemented; unsupported CIM effects are reported or approximated.",
        },
        ".pagx": {
            "status": "supported_with_limitations",
            "workflow": "ArcGIS Pro Layout to .rgislayout",
            "notes": "Supported page, map-frame, text, graphic, legend and scale elements are converted; unsupported CIM elements are reported.",
        },
        ".ppkx": {
            "status": "resource_and_aprx_structure_inspection",
            "workflow": "Inspect APRX CIM structure or safely extract package resources",
            "notes": "The license-free reader reports maps, layouts, layer objects, tables, and CIM references. It does not yet reconstruct the project or convert every contained resource.",
        },
        ".aprx": {"status": "embedded_structure_inspection_only", "notes": "Standalone APRX import and full project reconstruction remain future work."},
        ".mxd": {"status": "not_yet_supported", "notes": "ArcMap document migration remains a later migration stage."},
        ".lyr/.lyrx": {"status": "not_yet_supported", "notes": "Layer-file migration is not yet integrated."},
        ".gdb": {
            "status": "native_rustgis_reader",
            "notes": "RustGIS already has a native File Geodatabase reader; ArcGIS Import will only add a workflow if a verified capability gap requires it.",
        },
        ".shp": {
            "status": "native_rustgis_reader",
            "notes": "RustGIS already reads Shapefiles; this plugin does not duplicate the native importer.",
        },
    }
    return {
        "plugin": "ArcGIS Import",
        "rustgis_baseline": "0.11.0",
        "formats": support,
        "fidelity_policy": "Unsupported or approximated content must be reported; no workflow claims complete ArcGIS fidelity.",
    }


def handle(req: Request) -> dict[str, Any]:
    if req.kind == "command" and req.id == "support-summary":
        return {"report": json.dumps(_support_summary(), indent=2, ensure_ascii=False)}

    if req.kind != "tool":
        raise ValueError(f"Unsupported request kind: {req.kind}")

    if req.id == "import-arcgis-style":
        return _run_converter(req, ".stylx", ".rgisstyle", "style")
    if req.id == "import-arcgis-layout":
        return _run_converter(req, ".pagx", ".rgislayout", "layout")
    if req.id == "inspect-ppkx":
        return _inspect_package(req)
    if req.id == "extract-ppkx":
        return _extract_package(req)
    raise ValueError(f"Unknown ArcGIS Import tool: {req.id}")


if __name__ == "__main__":
    serve(handle)
