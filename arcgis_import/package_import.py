"""Adapter around the preserved ArcGIS Project Package importer implementation."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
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


_SOURCE = _load_preserved_source()
inspect_package = _SOURCE.inspect_package
extract_package = _SOURCE.extract_package
