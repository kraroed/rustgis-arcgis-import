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
from arcgis_import.aprx_import_plan import build_import_plan
from arcgis_import.package_import import (
    extract_package, inspect_package, inspect_package_aprx, inspect_extracted_aprx,
    analyze_aprx_graph,
)
from arcgis_import.reports import conversion_report, utc_now
from arcgis_import.validation import (
    require_empty_destination,
    require_new_output_file,
    require_source_file,
    validate_native_layout,
    validate_native_style,
)


MAX_FILEGDB_CATALOGS_PER_COMMAND = 64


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
    report["aprx_inspection"] = inspect_package_aprx(package, report)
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



def _verify_extracted_data(req: Request, *, include_import_plan: bool = False) -> dict[str, Any]:
    """Verify APRX FileGDB references and optionally preview native import planning."""
    raw_root = req.params.get("folder")
    if not raw_root:
        raise ValueError("Choose the folder where the PPKX package was extracted.")
    root = Path(str(raw_root)).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("The extracted package folder must be an existing, regular directory.")
    root = root.resolve(strict=True)

    raw_offset = req.params.get("workspace_offset", 0)
    if isinstance(raw_offset, bool):
        raise ValueError("Workspace batch offset must be a non-negative whole number.")
    try:
        workspace_offset = int(raw_offset)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Workspace batch offset must be a non-negative whole number.") from exc
    if workspace_offset < 0 or (
        isinstance(raw_offset, float) and not raw_offset.is_integer()
    ):
        raise ValueError("Workspace batch offset must be a non-negative whole number.")

    aprx_paths = sorted(
        path for path in root.rglob("*")
        if path.suffix.lower() == ".aprx" and path.is_file()
    )
    if not aprx_paths:
        raise ValueError("No APRX project files were found in the selected folder.")

    sources: list[dict[str, Any]] = []
    graphs: list[dict[str, Any]] = []
    unsupported_aprx = 0
    for aprx in aprx_paths:
        try:
            graph = analyze_aprx_graph(aprx, package_root=root)
        except Exception:
            unsupported_aprx += 1
            continue
        graphs.append(graph)
        sources.extend(graph.get("data_sources", []))

    workspaces: dict[str, Path] = {}
    references: set[tuple[str, str, str]] = set()
    unresolved_workspaces = 0
    non_filegdb_connections = 0
    missing_dataset_names = 0

    for source in sources:
        factory = str(source.get("workspace_factory") or "").casefold()
        if factory not in {"filegdb", "filegeodatabase", "file geodatabase", "esrifilegdb"}:
            non_filegdb_connections += 1
            continue
        if source.get("workspace_status") != "inside_package":
            unresolved_workspaces += 1
            continue
        relative = source.get("resolved_workspace_relative")
        if not isinstance(relative, str) or not relative:
            unresolved_workspaces += 1
            continue
        workspace_candidate = root
        unsafe_workspace = False
        for part in relative.replace("\\", "/").split("/"):
            if not part or part in {".", ".."}:
                unsafe_workspace = True
                break
            workspace_candidate = workspace_candidate / part
            if workspace_candidate.is_symlink():
                unsafe_workspace = True
                break
        workspace = workspace_candidate.resolve(strict=False)
        if unsafe_workspace or not workspace.is_relative_to(root) or not workspace.is_dir():
            unresolved_workspaces += 1
            continue
        workspace_key = relative.replace("\\", "/").casefold()
        workspaces[workspace_key] = workspace
        dataset = source.get("dataset")
        feature_dataset = source.get("feature_dataset")
        if not isinstance(dataset, str) or not dataset.strip():
            missing_dataset_names += 1
            continue
        references.add((
            workspace_key,
            feature_dataset.strip().casefold() if isinstance(feature_dataset, str) else "",
            dataset.strip().casefold(),
        ))

    ordered_workspaces = sorted(workspaces.items())
    if workspace_offset > len(ordered_workspaces):
        raise ValueError(
            f"Workspace batch offset {workspace_offset} exceeds the {len(ordered_workspaces)} available FileGDB workspaces."
        )
    selected_workspaces = dict(
        ordered_workspaces[
            workspace_offset:workspace_offset + MAX_FILEGDB_CATALOGS_PER_COMMAND
        ]
    )
    skipped_workspace_count = len(workspaces) - len(selected_workspaces)
    remaining_workspace_count = max(
        0, len(ordered_workspaces) - workspace_offset - len(selected_workspaces)
    )
    next_workspace_offset = (
        workspace_offset + len(selected_workspaces)
        if remaining_workspace_count
        else None
    )
    catalog_results: dict[str, dict[str, Any] | None] = {
        key: None for key in workspaces
    }
    for index, (key, workspace) in enumerate(selected_workspaces.items(), start=1):
        host.progress(
            f"Checking FileGDB catalog {index} of {len(selected_workspaces)}…"
        )
        try:
            result = host.run("info.fileLayers", {"path": str(workspace)})
            if not isinstance(result, dict) or not isinstance(result.get("layers"), list):
                catalog_results[key] = None
            else:
                catalog_results[key] = result
        except Exception:
            catalog_results[key] = None

    selected_reference_list = sorted(
        reference for reference in references if reference[0] in selected_workspaces
    )
    total_references = len(references)
    outside_batch_reference_count = total_references - len(selected_reference_list)
    found = 0
    not_found = 0
    unverified = 0
    ambiguous = 0
    feature_dataset_unique_name_match_count = 0
    catalog_failed = sum(
        1 for key in selected_workspaces if catalog_results.get(key) is None
    )
    catalog_truncated_workspaces: set[str] = set()
    for workspace_key, feature_dataset, dataset in selected_reference_list:
        catalog = catalog_results.get(workspace_key)
        if catalog is None:
            unverified += 1
            continue
        layer_name_counts: dict[str, int] = {}
        for raw_name in catalog.get("layers", []):
            if isinstance(raw_name, str):
                name_key = raw_name.replace("\\", "/").strip("/").casefold()
                layer_name_counts[name_key] = layer_name_counts.get(name_key, 0) + 1
        dataset_key = dataset.replace("\\", "/").strip("/").casefold()
        try:
            left_out = int(catalog.get("leftOut") or 0)
        except (TypeError, ValueError, OverflowError):
            left_out = 0
        if left_out > 0:
            catalog_truncated_workspaces.add(workspace_key)

        bare_count = layer_name_counts.get(dataset_key, 0)
        if bare_count > 1:
            # Native FileGDB selection matches every dataset with this bare name.
            ambiguous += 1
            unverified += 1
        elif left_out > 0:
            # A truncated catalog cannot prove that a second matching name is absent.
            unverified += 1
        elif bare_count == 1:
            # The native selector also uses the bare name. A unique match is safe,
            # even when CIM records the containing feature dataset separately.
            found += 1
            if feature_dataset:
                feature_dataset_unique_name_match_count += 1
        else:
            not_found += 1

    if (
        unsupported_aprx or unresolved_workspaces or non_filegdb_connections
        or missing_dataset_names or catalog_failed or catalog_truncated_workspaces
        or skipped_workspace_count or not_found or unverified
    ):
        status = "partial"
    elif total_references == 0:
        status = "no_filegdb_references"
    else:
        status = "verified"
    report = {
        "status": status,
        "aprx_project_count": len(aprx_paths),
        "readable_aprx_count": len(aprx_paths) - unsupported_aprx,
        "unsupported_aprx_count": unsupported_aprx,
        "filegdb_workspace_count": len(workspaces),
        "workspace_catalog_offset": workspace_offset,
        "workspace_catalog_batch_limit": MAX_FILEGDB_CATALOGS_PER_COMMAND,
        "workspace_catalog_read_count": len(selected_workspaces) - catalog_failed,
        "workspace_catalog_skipped_count": skipped_workspace_count,
        "workspace_catalog_remaining_count": remaining_workspace_count,
        "workspace_catalog_next_offset": next_workspace_offset,
        "workspace_catalog_failed_count": catalog_failed,
        "unresolved_filegdb_connection_count": unresolved_workspaces,
        "dataset_reference_count": total_references + unresolved_workspaces + missing_dataset_names,
        "resolved_workspace_dataset_reference_count": total_references,
        "dataset_reference_count_in_batch": len(selected_reference_list),
        "dataset_reference_count_outside_batch": outside_batch_reference_count,
        "dataset_found_count": found,
        "dataset_not_found_count": not_found,
        "dataset_unverified_count": unverified,
        "dataset_ambiguous_count": ambiguous,
        "dataset_feature_dataset_unique_name_match_count": feature_dataset_unique_name_match_count,
        "dataset_name_missing_count": missing_dataset_names,
        "catalog_truncated_workspace_count": len(catalog_truncated_workspaces),
        "non_filegdb_connection_count": non_filegdb_connections,
        "verification_method": "RustGIS info.fileLayers (native FileGDB reader with supported GDAL fallback)",
        "privacy": {
            "project_names_included": False,
            "workspace_paths_included": False,
            "dataset_names_included": False,
            "connection_strings_included": False,
            "raw_cim_included": False,
        },
        "limitations": [
            "This verifies catalog names only; it does not load or convert datasets into map layers.",
            "Non-FileGDB connections are counted but not validated by this command.",
            "A catalog truncated by the native reader is reported as unverified, not missing.",
            "At most 64 FileGDB workspace catalogs are checked per command; use workspace_catalog_next_offset as workspace_offset to check the next batch.",
            "Found, not-found, unverified, and ambiguous counts apply only to this batch. dataset_reference_count is the package-wide total; dataset_reference_count_outside_batch is not assessed in this run. Combine batch result counts, not the repeated total.",
            "The native FileGDB selector matches bare dataset names across the catalog. A unique bare-name match in a complete catalog is safe even when CIM records a feature-dataset parent; the parent association itself is not preserved separately.",
            "Duplicate bare names are ambiguous because the native selector would match every occurrence. Truncated catalogs are unverified because a hidden duplicate may exist.",
        ],
    }
    if include_import_plan:
        from collections import Counter

        plan_counts: Counter[str] = Counter()
        plan_statuses: Counter[str] = Counter()
        group_layer_count = sum(
            1
            for graph in graphs
            for reference in graph.get("map_layer_references", [])
            if isinstance(reference, dict)
            and str(reference.get("layer_type") or "").casefold() == "cimgrouplayer"
        )
        for graph in graphs:
            plan_catalogs: dict[str, dict[str, Any] | None] = {}
            for source in graph.get("data_sources", []):
                relative = source.get("resolved_workspace_relative")
                if not isinstance(relative, str) or not relative:
                    continue
                key = relative.replace("\\", "/").casefold()
                if key in catalog_results:
                    plan_catalogs[relative] = catalog_results[key]
            plan = build_import_plan(graph, plan_catalogs)
            plan_statuses[plan["status"]] += 1
            plan_counts.update(plan.get("counts", {}))

        preview_status = (
            "ready"
            if not unsupported_aprx and plan_statuses
            and all(status == "ready" for status in plan_statuses)
            else ("partial" if plan_statuses or unsupported_aprx else "no_maps")
        )
        preview_limitations = [
            "This is a read-only preview; it does not create maps, groups, layers, or tables.",
            "A unique feature-dataset member name may be selected, but its parent association is not preserved unless the native catalog exposes the qualified path.",
            "A catalog name match does not validate feature rows, geometry, fields, CRS, rendering, or dataset readability.",
            "The preview does not translate symbology, labels, map camera/CRS, layouts, or unsupported CIM properties.",
            "Only catalogs in the selected workspace batch are assessed; use workspace_catalog_next_offset for later batches.",
        ]
        preview_limitations.append(
            "CIMMap.layers serialized order is preserved, but the public API property description "
            "does not explicitly map ascending serialized indices to top-to-bottom Contents-pane "
            "order; visual direction is not universally verified."
        )
        if group_layer_count:
            preview_limitations.append(
                "Nested CIMGroupLayer child-array direction is not specified by the public Esri API; "
                "the current bottom-to-top interpretation is provisional and has not been verified "
                "against a real PPKX Contents-pane order. Nested-group order fidelity is unverified."
            )

        report["import_plan_preview"] = {
            "status": preview_status,
            "project_count": len(aprx_paths),
            "readable_project_count": len(graphs),
            "unsupported_project_count": unsupported_aprx,
            "plan_status_counts": dict(sorted(plan_statuses.items())),
            "counts": dict(sorted(plan_counts.items())),
            "strategy": "append_only",
            "ordering_assumptions": {
                "map_layer_array": "serialized_order_preserved",
                "map_layer_array_visual_direction": "unverified",
                "nested_group_array": "unverified" if group_layer_count else "not_applicable",
                "nested_group_array_provisional_interpretation": (
                    "bottom_to_top" if group_layer_count else None
                ),
                "group_layer_count": group_layer_count,
            },
            "execution_available": False,
            "requires_user_confirmation_before_execution": True,
            "active_project_modified": False,
            "privacy": {
                "map_names_included": False,
                "layer_names_included": False,
                "table_names_included": False,
                "workspace_paths_included": False,
                "dataset_names_included": False,
                "connection_strings_included": False,
                "raw_cim_included": False,
            },
            "limitations": preview_limitations,
        }

    host.log(
        f"FileGDB verification: {found} dataset reference(s) found, "
        f"{not_found} not found, {unverified} unverified "
        f"({ambiguous} ambiguous)."
    )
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
    if req.kind == "command" and req.id == "verify-extracted-data":
        return _verify_extracted_data(req)
    if req.kind == "command" and req.id == "preview-aprx-import-plan":
        return _verify_extracted_data(req, include_import_plan=True)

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
