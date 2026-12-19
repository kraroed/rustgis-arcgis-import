"""Build a platform-specific RustGIS .rgplugin archive from the unified plugin tree."""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    platform_name = {"win32": "windows", "darwin": "macos", "linux": "linux"}.get(sys.platform)
    if platform_name is None:
        raise SystemExit(f"Unsupported package platform: {sys.platform}")

    manifest_path = root / "plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("id") != "arcgis-import" or manifest.get("runtime") != "process":
        raise SystemExit("Unexpected ArcGIS Import plugin manifest.")

    required = [
        "plugin.json",
        "main.py",
        "rustgis_plugin.py",
        "requirements.txt",
        "LICENSE",
        "arcgis_import/__init__.py",
        "arcgis_import/helpers.py",
        "arcgis_import/reports.py",
        "arcgis_import/validation.py",
        "arcgis_import/package_import.py",
        "arcgis_import/aprx_import_plan.py",
        "arcgis_import/aprx_import_executor.py",
        "source/package/plugin/main.py",
        "source/package/plugin/aprx_reader.py",
        "source/package/plugin/aprx_graph.py",
    ]
    suffix = ".exe" if sys.platform == "win32" else ""
    required.extend([
        f"bin/{platform_name}/style-converter{suffix}",
        f"bin/{platform_name}/layout-converter{suffix}",
    ])

    missing = [name for name in required if not (root / name).is_file()]
    if missing:
        raise SystemExit("Plugin package is missing required files: " + ", ".join(missing))

    output_dir = root / "dist"
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"arcgis-import-{platform_name}.rgplugin"

    include = list(required)
    include.extend(
        path.relative_to(root).as_posix()
        for source_dir in (root / "arcgis_import", root / "source" / "package" / "plugin")
        for path in sorted(source_dir.rglob("*.py"))
        if path.relative_to(root).as_posix() not in include
    )

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in include:
            archive.write(root / name, arcname=name)

    with zipfile.ZipFile(output, "r") as archive:
        names = set(archive.namelist())
        if not set(required).issubset(names):
            raise SystemExit("Packaged .rgplugin is missing one or more required entries.")
    print(f"Created {output.relative_to(root)} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
