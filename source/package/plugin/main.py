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
    p = PurePosixPath(name.replace("\\", "/"))
    if p.is_absolute() or not p.parts or any(part in ("", ".", "..") for part in p.parts):
        raise ValueError(f"Unsafe package path rejected: {name!r}")
    if re.match(r"^[A-Za-z]:", name) or "\x00" in name:
        raise ValueError(f"Unsafe package path rejected: {name!r}")
    return p


def inspect_package(path: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    ext_counts: dict[str, int] = {}
    total = 0
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ValueError(f"Package contains {len(infos):,} entries; safety limit is {MAX_ENTRIES:,}.")
        for info in infos:
            if info.is_dir():
                continue
            member = _safe_member_name(info.filename)
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ValueError(f"Package contains a symbolic link, which is not extracted: {info.filename}")
            if info.file_size > MAX_SINGLE_FILE:
                raise ValueError(f"Package member exceeds the 4 GiB safety limit: {info.filename}")
            total += info.file_size
            if total > MAX_UNCOMPRESSED:
                raise ValueError("Package exceeds the 20 GiB total uncompressed safety limit.")
            suffix = Path(member.name).suffix.lower()
            if suffix:
                ext_counts[suffix] = ext_counts.get(suffix, 0) + 1
            files.append({
                "path": str(member),
                "size_bytes": info.file_size,
                "compressed_bytes": info.compress_size,
                "type": KNOWN_TYPES.get(suffix, "Package resource"),
            })

    files.sort(key=lambda item: item["path"].lower())
    project_files = [f for f in files if Path(f["path"]).suffix.lower() in {".aprx", ".mapx"}]
    geodatabases = sorted({str(PurePosixPath(f["path"]).parent) for f in files if ".gdb" in f["path"].lower()})
    return {
        "package": path.name,
        "package_bytes": path.stat().st_size,
        "entry_count": len(files),
        "uncompressed_bytes": total,
        "extension_counts": dict(sorted(ext_counts.items())),
        "project_definitions": project_files,
        "geodatabase_locations": geodatabases,
        "files": files,
        "notes": [
            "Inspection identifies package resources; it does not yet reconstruct the .aprx project.",
            "ArcGIS Pro project databases, map definitions, layer definitions and styles require separate conversion stages.",
            "Original resources should be retained so unsupported ArcGIS content is not silently discarded."
        ]
    }


def extract_package(package: Path, destination: Path) -> dict[str, Any]:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    report = inspect_package(package)
    extracted = 0
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            relative = _safe_member_name(info.filename)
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
