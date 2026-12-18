"""RustGIS ArcGIS Project Importer.

Milestone 0.1: safely inspect and extract ArcGIS Pro project packages (.ppkx).
This deliberately does not claim to reconstruct .aprx projects yet.
"""
from __future__ import annotations

import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from rustgis_plugin import Request, host, serve
from arcgis_import.lyrx_dependencies import MAX_LYRX_JSON_BYTES, inspect_lyrx_dependencies

MAX_ENTRIES = 20_000
MAX_UNCOMPRESSED = 20 * 1024 * 1024 * 1024  # 20 GiB safety ceiling
MAX_SINGLE_FILE = 4 * 1024 * 1024 * 1024     # 4 GiB safety ceiling
REPORT_NAME = "rustgis_arcgis_package_report.json"

KNOWN_TYPES = {
    ".aprx": "ArcGIS Pro project database (project reconstruction target)",
    ".mapx": "ArcGIS map definition",
    ".lyrx": "ArcGIS layer definition",
    ".stylx": "ArcGIS Pro style database",
    ".gdb": "File geodatabase directory",
    ".tif": "Raster dataset",
    ".tiff": "Raster dataset",
    ".img": "Raster dataset",
    ".shp": "Shapefile",
    ".gpkg": "GeoPackage",
    ".csv": "Tabular data",
    ".xlsx": "Spreadsheet data",
    ".tbx": "ArcGIS toolbox",
    ".atbx": "ArcGIS toolbox",
}


def _package_path(req: Request) -> Path:
    raw = req.params.get("package")
    if not raw:
        raise ValueError("Choose an ArcGIS Pro project package (.ppkx).")
    path = Path(str(raw)).expanduser()
    if not path.is_file():
        raise ValueError(f"Package file was not found: {path}")
    if path.suffix.lower() != ".ppkx":
        raise ValueError("This first release supports ArcGIS Pro .ppkx packages only.")
    if not zipfile.is_zipfile(path):
        raise ValueError("The selected .ppkx is not a valid ZIP-based package.")
    return path.resolve()


def _safe_member_name(name: str) -> PurePosixPath:
    # ZIP paths are POSIX paths regardless of the host operating system.
    normalized = name.replace("\\", "/")
    parts = normalized.split("/")
    windows_reserved = {"CON", "PRN", "AUX", "NUL"} | {
        f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
    }
    invalid_windows_name = any(
        any(ord(char) < 32 or char in '<>:"|?*' for char in part)
        or part.endswith((".", " "))
        or part.split(".", 1)[0].upper() in windows_reserved
        for part in parts
    )
    if (not normalized or normalized.startswith("/")
            or any(part in ("", ".", "..") for part in parts)
            or invalid_windows_name
            or "\x00" in normalized):
        raise ValueError(f"Unsafe or non-portable package path rejected: {name!r}")
    return PurePosixPath(*parts)


def _preflight_members(infos: list[zipfile.ZipInfo]) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    """Validate archive names and file metadata before any resource is extracted."""
    if len(infos) > MAX_ENTRIES:
        raise ValueError(f"Package contains {len(infos):,} entries; safety limit is {MAX_ENTRIES:,}.")

    seen: dict[str, tuple[str, bool]] = {}
    file_paths: set[str] = set()
    directory_spellings: dict[str, str] = {}
    members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
    total = 0

    for info in infos:
        raw_name = info.filename.replace("\\", "/")
        if info.is_dir():
            if not raw_name.endswith("/"):
                raise ValueError(f"Invalid package directory entry: {info.filename!r}")
            raw_name = raw_name[:-1]
        member = _safe_member_name(raw_name)
        display_path = member.as_posix()
        key = display_path.casefold()
        is_directory = info.is_dir()

        previous = seen.get(key)
        if previous is not None:
            previous_name, previous_is_directory = previous
            if (previous_name != display_path or previous_is_directory != is_directory
                    or not is_directory):
                raise ValueError(
                    f"Package contains duplicate or case-colliding paths: "
                    f"{previous_name!r} and {display_path!r}."
                )
            # Repeated identical directory entries are harmless.
            continue
        seen[key] = (display_path, is_directory)

        parts = member.parts
        for index in range(1, len(parts) + 1):
            spelling = "/".join(parts[:index])
            folded = spelling.casefold()
            existing_spelling = directory_spellings.get(folded)
            if existing_spelling is not None and existing_spelling != spelling:
                raise ValueError(
                    f"Package contains Windows case-colliding folder paths: "
                    f"{existing_spelling!r} and {spelling!r}."
                )
            directory_spellings[folded] = spelling

        if is_directory:
            if key in file_paths:
                raise ValueError(f"Package path is both a file and a folder: {display_path!r}.")
            continue

        if key == REPORT_NAME.casefold():
            raise ValueError(
                f"Package contains the reserved report filename {REPORT_NAME!r}; "
                "rename that resource before extraction."
            )
        if any("/".join(parts[:index]).casefold() in file_paths
               for index in range(1, len(parts))):
            raise ValueError(f"Package path is nested beneath another file: {display_path!r}.")
        if any(existing.startswith(key + "/") for existing in file_paths):
            raise ValueError(f"Package file conflicts with an existing folder path: {display_path!r}.")

        mode = (info.external_attr >> 16) & 0xFFFF
        if stat.S_ISLNK(mode):
            raise ValueError(f"Package contains a symbolic link, which is not extracted: {info.filename}")
        if info.file_size > MAX_SINGLE_FILE:
            raise ValueError(f"Package member exceeds the 4 GiB safety limit: {info.filename}")
        total += info.file_size
        if total > MAX_UNCOMPRESSED:
            raise ValueError("Package exceeds the 20 GiB total uncompressed safety limit.")
        file_paths.add(key)
        members.append((info, member))

    return members


def _project_variant(path: PurePosixPath) -> str:
    """Infer the packaged ArcGIS Pro compatibility family from its package folder."""
    for part in path.parts[:-1]:
        if part.lower() == "p20":
            return "ArcGIS Pro 2.x compatibility package"
        if part.lower() == "p30":
            return "ArcGIS Pro 3.x compatibility package"
    return "Compatibility variant not identified"


def inspect_package(path: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    ext_counts: dict[str, int] = {}
    project_variants: list[dict[str, Any]] = []
    lyrx_members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
    total = 0
    with zipfile.ZipFile(path) as archive:
        members = _preflight_members(archive.infolist())
        for info, member in members:
            if member.suffix.lower() == ".lyrx":
                lyrx_members.append((info, member))
            if member.suffix.lower() == ".aprx":
                # Read only the fixed signature; do not inspect undocumented project DB tables.
                with archive.open(info, "r") as project_stream:
                    signature = project_stream.read(16)
                container_format = (
                    "SQLite database" if signature == b"SQLite format 3\x00"
                    else "opaque or unrecognized project container"
                )
                project_variants.append({
                    "path": member.as_posix(),
                    "compatibility": _project_variant(member),
                    "container_format": container_format,
                    "size_bytes": info.file_size,
                })
            total += info.file_size
            suffix = Path(member.name).suffix.lower()
            if suffix:
                ext_counts[suffix] = ext_counts.get(suffix, 0) + 1
            parts = member.parts
            gdb_index = next(
                (index for index, part in enumerate(parts) if part.lower().endswith(".gdb")),
                None,
            )
            resource_type = (
                "File geodatabase component"
                if gdb_index is not None
                else KNOWN_TYPES.get(suffix, "Package resource")
            )
            files.append({
                "path": str(member),
                "size_bytes": info.file_size,
                "compressed_bytes": info.compress_size,
                "type": resource_type,
            })

    files.sort(key=lambda item: item["path"].lower())
    project_files = [f for f in files if Path(f["path"]).suffix.lower() == ".aprx"]
    geodatabases = sorted({
        "/".join(parts[:index + 1])
        for item in files
        for parts in [PurePosixPath(item["path"]).parts]
        for index, part in enumerate(parts)
        if part.lower().endswith(".gdb")
    })
    package_paths = {item["path"] for item in files}
    layer_dependency_reports: list[dict[str, Any]] = []
    with zipfile.ZipFile(path) as archive:
        for info, member in lyrx_members:
            with archive.open(info, "r") as layer_stream:
                payload = layer_stream.read(MAX_LYRX_JSON_BYTES + 1)
            layer_dependency_reports.append(inspect_lyrx_dependencies(
                payload, member.as_posix(), package_paths, set(geodatabases)
            ))
    layer_status_counts: dict[str, int] = {}
    for layer_report in layer_dependency_reports:
        layer_status_counts[layer_report["status"]] = layer_status_counts.get(layer_report["status"], 0) + 1
    layer_dependency_inventory = {
        "status": (
            "not_present" if not layer_dependency_reports
            else "partially_inspected" if any(
                item["status"] in ("not_inspected", "partially_inspected")
                for item in layer_dependency_reports
            )
            else "inspected"
        ),
        "layer_file_count": len(layer_dependency_reports),
        "layer_status_counts": layer_status_counts,
        "connections": [
            {"layer_path": item["layer_path"], "status": item["status"],
             "connection_count": item["connection_count"],
             "connections": item["connections"], "warnings": item["warnings"]}
            for item in layer_dependency_reports
        ],
        "note": (
            "Bounded inspection of documented .lyrx layerDefinitions/dataConnection JSON only. "
            "This does not establish complete project dependency coverage or convert layer definitions."
        ),
    }
    group_suffixes = {
        "project_definitions": {".aprx"},
        "map_definitions": {".mapx"},
        "layer_definitions": {".lyrx"},
        "styles": {".stylx"},
        "rasters": {".tif", ".tiff", ".img"},
        "vector_datasets": {".shp", ".gpkg"},
        "tabular_data": {".csv", ".xlsx"},
        "toolboxes": {".tbx", ".atbx"},
    }
    resource_groups = {
        name: [
            item["path"] for item in files
            if Path(item["path"]).suffix.lower() in suffixes
        ]
        for name, suffixes in group_suffixes.items()
    }
    resource_groups["geodatabase_components"] = [
        item["path"] for item in files if item["type"] == "File geodatabase component"
    ]
    classified_paths = {
        resource_path
        for paths in resource_groups.values()
        for resource_path in paths
    }
    resource_groups["other_resources"] = [
        item["path"] for item in files if item["path"] not in classified_paths
    ]
    resource_group_counts = {name: len(paths) for name, paths in resource_groups.items()}
    return {
        "package": path.name,
        "package_bytes": path.stat().st_size,
        "entry_count": len(files),
        "uncompressed_bytes": total,
        "extension_counts": dict(sorted(ext_counts.items())),
        "resource_group_counts": resource_group_counts,
        "resource_groups": resource_groups,
        "project_definitions": project_files,
        "project_variants": project_variants,
        "project_variant_count": len(project_variants),
        "layer_dependency_inventory": layer_dependency_inventory,
        "dependency_inventory": {
            "status": "not_resolved",
            "packaged_resource_candidates": {
                name: paths for name, paths in resource_groups.items()
                if name != "other_resources"
            },
            "external_references": [],
            "unresolved_references": [],
            "note": (
                "Project dependencies have not yet been parsed from ArcGIS project databases. "
                "These are package resource candidates only; no external or unresolved "
                "dependency claims are made."
            ),
        },
        "geodatabase_locations": geodatabases,
        "files": files,
        "notes": [
            "Inspection identifies package resources; it does not yet reconstruct the .aprx project.",
            "ArcGIS Pro project databases, map definitions, and styles require separate conversion stages.",
            "Layer dependency inventory inspects documented .lyrx dataConnection references only; it is not a layer converter or complete dependency resolver.",
            "Original resources should be retained so unsupported ArcGIS content is not silently discarded."
        ]
    }


def extract_package(package: Path, destination: Path) -> dict[str, Any]:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    report = inspect_package(package)
    extracted = 0
    with zipfile.ZipFile(package) as archive:
        members = _preflight_members(archive.infolist())
        for info, relative in members:
            target = root.joinpath(*relative.parts)
            resolved_parent = target.parent.resolve()
            if root != resolved_parent and root not in resolved_parent.parents:
                raise ValueError(f"Package path escapes destination: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink():
                raise ValueError(f"Refusing to overwrite a symbolic link: {target}")
            # Stream each member instead of reading the entire archive entry into memory.
            with archive.open(info, "r") as source, target.open("wb") as output:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
            extracted += 1

    report["extracted_file_count"] = extracted
    report["extraction_folder"] = str(root)
    report_path = root / REPORT_NAME
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["report_path"] = str(report_path)
    return report


def handle(req: Request) -> dict[str, Any]:
    if req.id == "inspect-ppkx":
        package = _package_path(req)
        report = inspect_package(package)
        host.log(f"Inspected {package.name}: {report['entry_count']} files, {report['uncompressed_bytes']:,} uncompressed bytes.")
        return {"report": json.dumps(report, indent=2, ensure_ascii=False)}
    if req.id == "extract-ppkx":
        package = _package_path(req)
        output = req.params.get("output")
        if not output:
            raise ValueError("Choose a destination folder.")
        destination = Path(str(output)).expanduser()
        report = extract_package(package, destination)
        host.log(f"Extracted {report['extracted_file_count']} files to {report['extraction_folder']}.")
        return {"report": json.dumps(report, indent=2, ensure_ascii=False)}
    raise ValueError(f"Unknown command or tool: {req.id}")


if __name__ == "__main__":
    serve(handle)
