"""RustGIS ArcGIS Project Importer.

Milestone 0.1: safely inspect and extract ArcGIS Pro project packages (.ppkx).
This deliberately does not claim to reconstruct .aprx projects yet.
"""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import zipfile

import py7zr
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
    if not zipfile.is_zipfile(path) and not _is_7z_file(path):
        raise ValueError("The selected .ppkx is not a supported ZIP- or 7-Zip-based package.")
    return path.resolve()



SEVEN_ZIP_SIGNATURE = bytes((0x37, 0x7A, 0xBC, 0xAF, 0x27, 0x1C))
PROJECT_INSPECTION_LIMIT = 64 * 1024 * 1024


def _is_7z_file(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            return stream.read(len(SEVEN_ZIP_SIGNATURE)) == SEVEN_ZIP_SIGNATURE
    except OSError:
        return False


def _member_is_dir(info: Any) -> bool:
    return info.is_dir() if hasattr(info, "is_dir") else bool(info.is_directory)


def _member_is_symlink(info: Any) -> bool:
    # py7zr exposes symlinks and Windows junctions separately.
    if hasattr(info, "is_symlink") or hasattr(info, "is_junction"):
        return bool(getattr(info, "is_symlink", False)) or bool(getattr(info, "is_junction", False))
    mode = (info.external_attr >> 16) & 0xFFFF
    return stat.S_ISLNK(mode)


def _member_file_size(info: Any) -> int:
    return int(info.file_size if hasattr(info, "file_size") else info.uncompressed)


def _member_compressed_size(info: Any) -> int | None:
    value = info.compress_size if hasattr(info, "compress_size") else info.compressed
    return None if value is None else int(value)


def _archive_members(path: Path) -> list[Any]:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            return archive.infolist()
    if _is_7z_file(path):
        with py7zr.SevenZipFile(path, mode="r", max_extract_size=MAX_UNCOMPRESSED) as archive:
            return archive.list()
    raise ValueError("Unsupported ArcGIS package archive format.")


def _read_archive_member(path: Path, info: Any, member: PurePosixPath, limit: int) -> bytes | None:
    if _member_file_size(info) > limit:
        return None
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            with archive.open(info, "r") as stream:
                return stream.read(limit + 1)
    # Extract only the preflighted member into a disposable directory.
    with tempfile.TemporaryDirectory(prefix="rustgis-ppkx-inspect-") as temp_dir:
        with py7zr.SevenZipFile(
            path, mode="r", max_extract_size=MAX_SINGLE_FILE
        ) as archive:
            archive.extract(
                path=temp_dir,
                targets=[member.as_posix()],
                recursive=False,
            )
        extracted = Path(temp_dir).joinpath(*member.parts)
        if not extracted.is_file() or extracted.is_symlink():
            raise ValueError(f"Could not safely inspect package member: {member.as_posix()}")
        with extracted.open("rb") as stream:
            return stream.read(limit + 1)


def _copy_member_bounded(
    source: Any,
    output: Any,
    *,
    max_file_bytes: int,
    remaining_total_bytes: int,
) -> int:
    """Copy a decompressed member while enforcing actual, not just declared, sizes."""
    written = 0
    while True:
        chunk = source.read(1024 * 1024)
        if not chunk:
            break
        next_size = written + len(chunk)
        if next_size > max_file_bytes:
            raise ValueError("Decompressed package member exceeds the 4 GiB safety limit.")
        if next_size > remaining_total_bytes:
            raise ValueError("Decompressed package exceeds the 20 GiB total safety limit.")
        output.write(chunk)
        written = next_size
    return written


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


def _preflight_members(infos: list[Any]) -> list[tuple[Any, PurePosixPath]]:
    """Validate archive names and metadata before any resource is extracted."""
    if len(infos) > MAX_ENTRIES:
        raise ValueError(f"Package contains {len(infos):,} entries; safety limit is {MAX_ENTRIES:,}.")

    seen: dict[str, tuple[str, bool]] = {}
    file_paths: set[str] = set()
    directory_spellings: dict[str, str] = {}
    members: list[tuple[Any, PurePosixPath]] = []
    total = 0

    for info in infos:
        raw_name = str(info.filename).replace("\\", "/")
        is_directory = _member_is_dir(info)
        if is_directory and raw_name.endswith("/"):
            raw_name = raw_name[:-1]
        member = _safe_member_name(raw_name)
        display_path = member.as_posix()
        key = display_path.casefold()

        previous = seen.get(key)
        if previous is not None:
            previous_name, previous_is_directory = previous
            if (previous_name != display_path or previous_is_directory != is_directory
                    or not is_directory):
                raise ValueError(
                    f"Package contains duplicate or case-colliding paths: "
                    f"{previous_name!r} and {display_path!r}."
                )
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

        # Reject links and special members before the directory fast path.
        # A symlink/junction may also be marked as a directory by 7-Zip metadata.
        if hasattr(info, "is_socket") and info.is_socket:
            raise ValueError(f"Package contains an unsupported socket member: {info.filename}")
        if _member_is_symlink(info):
            raise ValueError(f"Package contains a symbolic link, which is not extracted: {info.filename}")
        if hasattr(info, "is_file") and not (info.is_file or is_directory):
            raise ValueError(f"Package contains an unsupported special member: {info.filename}")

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
        file_size = _member_file_size(info)
        if file_size > MAX_SINGLE_FILE:
            raise ValueError(f"Package member exceeds the 4 GiB safety limit: {info.filename}")
        total += file_size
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
    all_members = _preflight_members(_archive_members(path))
    lyrx_members: list[tuple[Any, PurePosixPath]] = []
    total = 0

    for info, member in all_members:
        if member.suffix.lower() == ".lyrx":
            lyrx_members.append((info, member))
        if member.suffix.lower() == ".aprx":
            payload = _read_archive_member(path, info, member, PROJECT_INSPECTION_LIMIT)
            signature = payload[:16] if payload is not None else b""
            if payload is None:
                container_format = "not inspected (project member exceeds inspection limit)"
            elif signature == b"SQLite format 3\x00":
                container_format = "SQLite database"
            else:
                container_format = "opaque or unrecognized project container"
            project_variants.append({
                "path": member.as_posix(),
                "compatibility": _project_variant(member),
                "container_format": container_format,
                "size_bytes": _member_file_size(info),
            })
        file_size = _member_file_size(info)
        total += file_size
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
            "size_bytes": file_size,
            "compressed_bytes": _member_compressed_size(info),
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
    for info, member in lyrx_members:
        payload = _read_archive_member(path, info, member, MAX_LYRX_JSON_BYTES)
        if payload is None:
            payload = b"x" * (MAX_LYRX_JSON_BYTES + 1)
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
    inspection_summary = {
        "archive_format": "ZIP" if zipfile.is_zipfile(path) else "7-Zip",
        "resource_counts": {
            "aprx_projects": len(project_files),
            "mapx_definitions": len(resource_groups["map_definitions"]),
            "lyrx_definitions": len(resource_groups["layer_definitions"]),
            "stylx_styles": len(resource_groups["styles"]),
            "geodatabase_roots": len(geodatabases),
            "geodatabase_components": resource_group_counts["geodatabase_components"],
            "other_resources": resource_group_counts["other_resources"],
        },
        "coverage": {
            "aprx_projects": "signature_and_metadata_only",
            "mapx_definitions": "inventoried_not_parsed",
            "lyrx_definitions": layer_dependency_inventory["status"],
            "stylx_styles": "inventoried_not_parsed",
            "geodatabase_contents": "components_inventoried_not_opened",
            "external_dependencies": "not_resolved",
            "project_reconstruction": "not_performed",
        },
        "warnings": [
            "An APRX SQLite signature check is not project-content parsing.",
            "MAPX and STYLX resources are inventoried but their internal definitions are not parsed.",
            "Only documented, bounded LYRX dataConnection JSON is inspected; this is not complete dependency resolution.",
            "Geodatabase component files are inventoried but are not opened or validated as a geodatabase.",
            "External dependencies and project reconstruction are not assessed by this report.",
        ],
    }
    return {
        "inspection_summary": inspection_summary,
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



class _BoundedSevenZipWriter(py7zr.Py7zIO):
    """Stream one 7-Zip member to disk while enforcing actual-byte budgets."""

    def __init__(self, path: Path, factory: "_BoundedSevenZipWriterFactory") -> None:
        self.path = path
        self.factory = factory
        self.stream = path.open("xb+")
        self.bytes_written = 0

    def write(self, data: bytes | bytearray) -> int:
        size = len(data)
        if self.bytes_written + size > self.factory.max_file_bytes:
            raise ValueError("Decompressed package member exceeds the 4 GiB safety limit.")
        with self.factory.lock:
            if self.factory.total_bytes + size > self.factory.max_total_bytes:
                raise ValueError("Decompressed package exceeds the 20 GiB total safety limit.")
            self.factory.total_bytes += size
        try:
            written = self.stream.write(data)
        except Exception:
            with self.factory.lock:
                self.factory.total_bytes -= size
            raise
        if written != size:
            raise OSError("Could not write the complete decompressed package member.")
        self.bytes_written += written
        return written

    def read(self, size: int | None = None) -> bytes:
        return self.stream.read(size)

    def seek(self, offset: int, whence: int = 0) -> int:
        return self.stream.seek(offset, whence)

    def flush(self) -> None:
        self.stream.flush()

    def size(self) -> int:
        position = self.stream.tell()
        self.stream.seek(0, 2)
        result = self.stream.tell()
        self.stream.seek(position)
        return result

    def close(self) -> None:
        if not self.stream.closed:
            self.stream.close()


def _is_within_directory(root: Path, candidate: Path) -> bool:
    """Compare resolved paths using platform-native case and separator rules."""
    root_text = os.path.normcase(str(Path(root).resolve()))
    candidate_text = os.path.normcase(str(Path(candidate).resolve()))
    try:
        return os.path.commonpath((root_text, candidate_text)) == root_text
    except ValueError:
        # Different Windows drives (or otherwise incomparable roots) are outside.
        return False


class _BoundedSevenZipWriterFactory(py7zr.WriterFactory):
    """Create safe member writers with per-file and aggregate runtime limits."""

    def __init__(
        self,
        root: Path,
        *,
        max_file_bytes: int = MAX_SINGLE_FILE,
        max_total_bytes: int = MAX_UNCOMPRESSED,
    ) -> None:
        import threading

        self.root = root.resolve()
        self.max_file_bytes = max_file_bytes
        self.max_total_bytes = max_total_bytes
        self.total_bytes = 0
        self.lock = threading.Lock()
        # py7zr may call WriterFactory.create from worker threads. Serialize
        # path validation, directory creation, and file opening as one operation
        # so concurrent members sharing a nested parent cannot race filesystem
        # containment checks against one another.
        self.path_lock = threading.Lock()
        self.paths: list[Path] = []
        self.directories: set[Path] = set()
        self.writers: list[_BoundedSevenZipWriter] = []

    def create(self, filename: str) -> py7zr.Py7zIO:
        relative = _safe_member_name(filename)
        target = self.root.joinpath(*relative.parts)
        with self.path_lock:
            parent = target.parent.resolve()
            if not _is_within_directory(self.root, parent):
                raise ValueError(
                    f"Package path escapes destination before parent creation: {filename}"
                )
            missing_parents = []
            current = target.parent
            while current != self.root and not current.exists():
                missing_parents.append(current)
                current = current.parent
            target.parent.mkdir(parents=True, exist_ok=True)
            parent = target.parent.resolve()
            if not _is_within_directory(self.root, parent):
                raise ValueError(
                    f"Package path escapes destination after parent creation: {filename}"
                )
            if target.is_symlink():
                raise ValueError(f"Refusing to write through a symbolic link: {target}")
            writer = _BoundedSevenZipWriter(target, self)
            with self.lock:
                self.paths.append(target)
                self.directories.update(missing_parents)
                self.writers.append(writer)
            return writer

    def remove_partial_outputs(self) -> None:
        for writer in self.writers:
            try:
                writer.close()
            except OSError:
                pass
        for path in self.paths:
            path.unlink(missing_ok=True)
        for directory in sorted(self.directories, key=lambda item: len(item.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                pass

def extract_package(package: Path, destination: Path) -> dict[str, Any]:
    # Never merge into or overwrite an existing destination. This check applies
    # equally to ZIP and 7-Zip extraction before either archive writes any files.
    if destination.is_symlink():
        raise ValueError("Choose a real destination folder, not a symbolic link.")
    if destination.exists():
        if not destination.is_dir():
            raise ValueError("The extraction destination exists but is not a folder.")
        if any(destination.iterdir()):
            raise ValueError("Choose an empty destination folder; existing files will not be overwritten.")
    else:
        destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    report = inspect_package(package)
    members = _preflight_members(_archive_members(package))
    if zipfile.is_zipfile(package):
        extracted = 0
        actual_uncompressed_bytes = 0
        with zipfile.ZipFile(package) as archive:
            for info, relative in members:
                target = root.joinpath(*relative.parts)
                resolved_parent = target.parent.resolve()
                if not _is_within_directory(root, resolved_parent):
                    raise ValueError(f"Package path escapes destination: {info.filename}")
                target.parent.mkdir(parents=True, exist_ok=True)
                # Re-resolve after directory creation to catch a link/junction
                # introduced in the destination tree before opening the file.
                if not _is_within_directory(root, target.parent):
                    raise ValueError(f"Package path escapes destination: {info.filename}")
                if target.is_symlink():
                    raise ValueError(f"Refusing to overwrite a symbolic link: {target}")
                try:
                    with archive.open(info, "r") as source, target.open("wb") as output:
                        actual_uncompressed_bytes += _copy_member_bounded(
                            source,
                            output,
                            max_file_bytes=MAX_SINGLE_FILE,
                            remaining_total_bytes=MAX_UNCOMPRESSED - actual_uncompressed_bytes,
                        )
                except Exception:
                    target.unlink(missing_ok=True)
                    raise
                extracted += 1
    else:
        # Route decompressed bytes through a public py7zr WriterFactory so actual
        # output bytes are checked before each write, independently of archive metadata.
        writer_factory = _BoundedSevenZipWriterFactory(root)
        try:
            with py7zr.SevenZipFile(
                package, mode="r", max_extract_size=MAX_UNCOMPRESSED
            ) as archive:
                archive.extractall(factory=writer_factory)
        except Exception:
            writer_factory.remove_partial_outputs()
            raise
        extracted = len(writer_factory.paths)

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
