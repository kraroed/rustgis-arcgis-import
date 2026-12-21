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
    sys.modules["aprx_reader"] = module
    return module


def _load_aprx_graph():
    source = (
        Path(__file__).resolve().parents[1]
        / "source"
        / "package"
        / "plugin"
        / "aprx_graph.py"
    )
    if not source.is_file():
        raise RuntimeError("The APRX object-graph analyzer is missing from this plugin.")
    spec = importlib.util.spec_from_file_location("_arcgis_aprx_graph", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the APRX object-graph analyzer.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_aprx_import_plan():
    source = (
        Path(__file__).resolve().parents[1]
        / "source"
        / "package"
        / "plugin"
        / "aprx_import_plan.py"
    )
    if not source.is_file():
        raise RuntimeError("The APRX native import planner is missing from this plugin.")
    spec = importlib.util.spec_from_file_location("_arcgis_aprx_import_plan", source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the APRX native import planner.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_SOURCE = _load_preserved_source()
_APRX_READER = _load_aprx_reader()
_APRX_GRAPH = _load_aprx_graph()
_APRX_IMPORT_PLAN = _load_aprx_import_plan()
inspect_package = _SOURCE.inspect_package
extract_package = _SOURCE.extract_package
inspect_aprx = _APRX_READER.inspect_aprx
analyze_aprx_graph = _APRX_GRAPH.analyze_aprx_graph
summarize_aprx_graph = _APRX_GRAPH.summarize_aprx_graph
build_aprx_import_plan = _APRX_IMPORT_PLAN.build_aprx_import_plan
summarize_aprx_import_plan = _APRX_IMPORT_PLAN.summarize_aprx_import_plan


def inspect_extracted_aprx(root: Path) -> dict:
    """Return aggregate, name-free APRX structure and dependency summaries."""
    root = Path(root)
    paths = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".aprx")
    if not paths:
        return {
            "status": "no_aprx_found",
            "project_count": 0,
            "readable_project_count": 0,
            "unsupported_project_count": 0,
            "aprx_graph": {
                "project_count": 0,
                "all_projects_analyzed": True,
                "total_data_connection_count": 0,
                "total_map_layer_reference_count": 0,
                "total_map_layer_resolved_reference_count": 0,
                "total_map_layer_unresolved_reference_count": 0,
                "total_map_layer_nested_reference_count": 0,
                "total_top_level_map_layer_reference_count": 0,
                "map_layer_reference_status_counts": {},
                "total_map_table_reference_count": 0,
                "total_map_table_resolved_reference_count": 0,
                "total_map_table_unresolved_reference_count": 0,
                "map_table_reference_status_counts": {},
            },
            "aprx_import_plan": {
                "status": "no_aprx_found",
                "project_count": 0,
                "all_projects_planned": True,
                "total_map_count": 0,
                "total_layer_tree_node_count": 0,
                "total_group_layer_count": 0,
                "total_eligible_feature_layer_count": 0,
                "total_catalog_verification_required_layer_count": 0,
                "total_unsupported_or_unverified_layer_count": 0,
                "total_project_standalone_table_count": 0,
                "total_eligible_standalone_table_count": 0,
                "total_catalog_verification_required_standalone_table_count": 0,
                "total_unsupported_or_unverified_standalone_table_count": 0,
                "layer_load_status_counts": {},
                "table_load_status_counts": {},
                "privacy": {"names_included": False, "paths_included": False, "connection_strings_included": False, "raw_cim_included": False},
            },
            "privacy": {"project_names_included": False, "paths_included": False},
        }

    reports = []
    graph_reports = []
    plan_reports = []
    unsupported = 0
    graph_unsupported = 0
    plan_unsupported = 0
    for path in paths:
        try:
            reports.append(inspect_aprx(path))
        except Exception:
            unsupported += 1
            continue
        try:
            graph = analyze_aprx_graph(path, package_root=root)
            graph_reports.append(summarize_aprx_graph(graph))
            try:
                plan = build_aprx_import_plan(graph)
                plan_reports.append(summarize_aprx_import_plan(plan))
            except Exception:
                plan_unsupported += 1
        except Exception:
            graph_unsupported += 1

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

    factory_counts: Counter[str] = Counter()
    dataset_type_counts: Counter[str] = Counter()
    connection_type_counts: Counter[str] = Counter()
    workspace_counts: Counter[str] = Counter()
    map_layer_status_counts: Counter[str] = Counter()
    map_table_status_counts: Counter[str] = Counter()
    group_child_count_histogram: Counter[str] = Counter()
    group_layer_type_counts: Counter[str] = Counter()
    for report in graph_reports:
        factory_counts.update(report["workspace_factory_counts"])
        dataset_type_counts.update(report["dataset_type_counts"])
        connection_type_counts.update(report["connection_type_counts"])
        workspace_counts.update(report["workspace_resolution_counts"])
        map_layer_status_counts.update(report["map_layer_reference_status_counts"])
        map_table_status_counts.update(report["map_table_reference_status_counts"])
        group_child_count_histogram.update(report["group_child_count_histogram"])
        group_layer_type_counts.update(report["group_layer_type_counts"])

    map_layer_unresolved = sum(
        x["map_layer_unresolved_reference_count"] for x in graph_reports
    )
    map_table_unresolved = sum(
        x["map_table_unresolved_reference_count"] for x in graph_reports
    )
    graph_missing = sum(x["cimpath_missing_edge_count"] for x in graph_reports)
    plan_layer_status_counts: Counter[str] = Counter()
    plan_table_status_counts: Counter[str] = Counter()
    for report in plan_reports:
        plan_layer_status_counts.update(report["layer_load_status_counts"])
        plan_table_status_counts.update(report["table_load_status_counts"])
    plan_catalog_layers = sum(
        x["catalog_verification_required_layer_count"] for x in plan_reports
    )
    plan_unsupported_layers = sum(
        x["unsupported_or_unverified_layer_count"] for x in plan_reports
    )
    plan_catalog_tables = sum(
        x["catalog_verification_required_standalone_table_count"] for x in plan_reports
    )
    plan_unsupported_tables = sum(
        x["unsupported_or_unverified_standalone_table_count"] for x in plan_reports
    )
    plan_status = (
        "unavailable" if plan_unsupported > 0
        else "partial" if plan_unsupported_layers > 0 or plan_unsupported_tables > 0
        else "catalog_verification_required" if plan_catalog_layers > 0 or plan_catalog_tables > 0
        else "ready"
    )
    graph_invalid = sum(x["cimpath_invalid_edge_count"] for x in graph_reports)
    workspace_unresolved = sum(
        count for status, count in workspace_counts.items()
        if status in {"missing", "external", "relative_unresolved", "missing_path"}
    )
    partial = (
        unsupported > 0 or graph_unsupported > 0 or unparsed > 0 or unresolved > 0
        or graph_missing > 0 or graph_invalid > 0 or workspace_unresolved > 0
        or map_layer_unresolved > 0 or map_table_unresolved > 0
    )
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
        "aprx_graph": {
            "project_count": len(graph_reports),
            "all_projects_analyzed": len(graph_reports) == len(paths) and graph_unsupported == 0,
            "unsupported_graph_count": graph_unsupported,
            "total_archive_member_count": sum(x["archive_member_count"] for x in graph_reports),
            "total_cim_part_count": sum(x["cim_part_count"] for x in graph_reports),
            "total_project_object_count": sum(x["project_object_count"] for x in graph_reports),
            "total_map_object_count": sum(x["map_object_count"] for x in graph_reports),
            "total_layout_object_count": sum(x["layout_object_count"] for x in graph_reports),
            "total_layer_object_count": sum(x["layer_object_count"] for x in graph_reports),
            "total_standalone_table_object_count": sum(x["standalone_table_object_count"] for x in graph_reports),
            "total_map_layer_reference_count": sum(
                x["map_layer_reference_count"] for x in graph_reports
            ),
            "total_reachable_map_layer_reference_count": sum(
                x["reachable_map_layer_reference_count"] for x in graph_reports
            ),
            "total_map_layer_resolved_reference_count": sum(
                x["map_layer_resolved_reference_count"] for x in graph_reports
            ),
            "total_map_layer_unresolved_reference_count": map_layer_unresolved,
            "total_map_layer_nested_reference_count": sum(
                x["map_layer_nested_reference_count"] for x in graph_reports
            ),
            "total_group_layer_instance_count": sum(
                x["group_layer_instance_count"] for x in graph_reports
            ),
            "total_group_child_reference_count": sum(
                x["group_child_reference_count"] for x in graph_reports
            ),
            "total_group_layers_with_multiple_children_count": sum(
                x["group_layers_with_multiple_children_count"] for x in graph_reports
            ),
            "max_group_layer_child_count": max(
                (x["max_group_layer_child_count"] for x in graph_reports),
                default=0,
            ),
            "group_child_count_histogram": dict(sorted(
                group_child_count_histogram.items(),
                key=lambda item: int(item[0]),
            )),
            "group_layer_type_counts": dict(sorted(group_layer_type_counts.items())),
            "total_top_level_map_layer_reference_count": sum(
                x["map_layer_reference_count"] - x["map_layer_nested_reference_count"]
                for x in graph_reports
            ),
            "map_layer_reference_status_counts": dict(sorted(map_layer_status_counts.items())),
            "total_map_table_reference_count": sum(
                x["map_table_reference_count"] for x in graph_reports
            ),
            "total_reachable_map_table_reference_count": sum(
                x["reachable_map_table_reference_count"] for x in graph_reports
            ),
            "total_reachable_map_table_resolved_reference_count": sum(
                x["reachable_map_table_resolved_reference_count"] for x in graph_reports
            ),
            "total_map_table_resolved_reference_count": sum(
                x["map_table_resolved_reference_count"] for x in graph_reports
            ),
            "total_map_table_unresolved_reference_count": map_table_unresolved,
            "map_table_reference_status_counts": dict(sorted(map_table_status_counts.items())),
            "total_cimpath_reference_count": sum(x["cimpath_reference_count"] for x in graph_reports),
            "total_cimpath_cim_part_edge_count": sum(x["cimpath_cim_part_edge_count"] for x in graph_reports),
            "total_cimpath_package_resource_edge_count": sum(x["cimpath_package_resource_edge_count"] for x in graph_reports),
            "total_cimpath_missing_edge_count": graph_missing,
            "total_cimpath_invalid_edge_count": graph_invalid,
            "total_data_connection_count": sum(x["data_connection_count"] for x in graph_reports),
            "workspace_factory_counts": dict(sorted(factory_counts.items())),
            "dataset_type_counts": dict(sorted(dataset_type_counts.items())),
            "connection_type_counts": dict(sorted(connection_type_counts.items())),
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
        },
        "aprx_import_plan": {
            "status": plan_status,
            "project_count": len(plan_reports),
            "all_projects_planned": len(plan_reports) == len(paths) and graph_unsupported == 0 and plan_unsupported == 0,
            "unsupported_plan_count": plan_unsupported,
            "total_map_count": sum(x["map_count"] for x in plan_reports),
            "total_layer_tree_node_count": sum(x["layer_tree_node_count"] for x in plan_reports),
            "total_group_layer_count": sum(x["group_layer_count"] for x in plan_reports),
            "total_eligible_feature_layer_count": sum(
                x["eligible_feature_layer_count"] for x in plan_reports
            ),
            "total_catalog_verification_required_layer_count": plan_catalog_layers,
            "total_unsupported_or_unverified_layer_count": plan_unsupported_layers,
            "total_project_standalone_table_count": sum(
                x["project_standalone_table_count"] for x in plan_reports
            ),
            "total_eligible_standalone_table_count": sum(
                x["eligible_standalone_table_count"] for x in plan_reports
            ),
            "total_catalog_verification_required_standalone_table_count": plan_catalog_tables,
            "total_unsupported_or_unverified_standalone_table_count": plan_unsupported_tables,
            "layer_load_status_counts": dict(sorted(plan_layer_status_counts.items())),
            "table_load_status_counts": dict(sorted(plan_table_status_counts.items())),
            "privacy": {
                "names_included": False,
                "paths_included": False,
                "connection_strings_included": False,
                "raw_cim_included": False,
            },
        },
        "privacy": {
            "project_names_included": False,
            "member_names_included": False,
            "item_names_included": False,
            "paths_included": False,
            "connection_strings_included": False,
            "cim_payloads_included": False,
        },
        "limitations": [
            "Structural and dependency inventory only; the APRX project is not reconstructed.",
            "FileGDB workspace resolution confirms an exact package directory only; it does not verify dataset existence or read its contents.",
            "Unknown or unsupported CIM structures are not converted.",
            "The native import plan is conservative and does not call RustGIS commands or modify the current project.",
            "Feature-dataset sources require a complete native FileGDB catalog check for unique dataset names before they can be loaded safely.",
        ],
    }


def inspect_package_aprx(package: Path, package_report: dict | None = None) -> dict:
    """Inspect embedded APRX files without unpacking FileGDB component data."""
    package = Path(package)
    report = package_report if package_report is not None else inspect_package(package)
    project_definitions = report.get("project_definitions", [])
    if not isinstance(project_definitions, list):
        project_definitions = []
    workspace_locations = report.get("geodatabase_locations", [])
    if not isinstance(workspace_locations, list):
        workspace_locations = []

    with TemporaryDirectory(prefix="rustgis-aprx-inspection-") as temp:
        root = Path(temp) / "package"
        root.mkdir()
        resolved_root = root.resolve()

        # Only the embedded APRX files are materialized. FileGDB roots are
        # represented by empty directories so graph resolution can establish
        # package membership without decompressing every geodatabase member.
        member_lookup = {}
        if project_definitions:
            for info, member in _SOURCE._preflight_members(_SOURCE._archive_members(package)):
                member_lookup[member.as_posix()] = (info, member)

        materialized = 0
        skipped = 0
        for project in project_definitions:
            raw_path = project.get("path") if isinstance(project, dict) else None
            if not isinstance(raw_path, str):
                skipped += 1
                continue
            try:
                relative = _SOURCE._safe_member_name(raw_path)
            except ValueError:
                skipped += 1
                continue
            entry = member_lookup.get(relative.as_posix())
            if entry is None:
                skipped += 1
                continue
            info, member = entry
            payload = _SOURCE._read_archive_member(
                package, info, member, _APRX_READER.MAX_ARCHIVE_BYTES
            )
            if payload is None:
                skipped += 1
                continue

            target = root.joinpath(*member.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink():
                raise ValueError("Refusing to materialize a symbolic link during APRX inspection.")
            resolved_parent = target.parent.resolve()
            if not resolved_parent.is_relative_to(resolved_root):
                raise ValueError("APRX inspection member escapes its temporary workspace.")
            target.write_bytes(payload)
            materialized += 1

        workspace_count = 0
        for raw_path in sorted({item for item in workspace_locations if isinstance(item, str)}):
            try:
                relative = _SOURCE._safe_member_name(raw_path)
            except ValueError:
                raise ValueError("Invalid FileGDB workspace path in package inventory.") from None
            target = root.joinpath(*relative.parts)
            target.mkdir(parents=True, exist_ok=True)
            if target.is_symlink():
                raise ValueError("Refusing to create a FileGDB placeholder through a symbolic link.")
            if not target.resolve().is_relative_to(resolved_root) or not target.is_dir():
                raise ValueError("FileGDB workspace placeholder is outside its temporary workspace.")
            workspace_count += 1

        result = inspect_extracted_aprx(root)
        result["project_count"] = len(project_definitions)
        result["unsupported_project_count"] = (
            int(result.get("unsupported_project_count", 0)) + skipped
        )
        result["materialized_project_count"] = materialized
        result["workspace_placeholder_count"] = workspace_count
        if skipped:
            result["status"] = "partial"
        result.setdefault("limitations", []).append(
            "Package inspection materializes embedded APRX files and empty FileGDB "
            "workspace placeholders only; FileGDB component data is not extracted or read."
        )
        return result
