"""Input, destination, and native-output validation shared by import tools."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def require_source_file(value: Any, extension: str) -> Path:
    if not value:
        raise ValueError("Choose a source file.")
    path = Path(str(value)).expanduser()
    if not path.is_file():
        raise ValueError(f"Source file was not found: {path}")
    if path.suffix.lower() != extension.lower():
        raise ValueError(f"Choose a {extension} file.")
    return path.resolve()


def require_new_output_file(value: Any, extension: str) -> Path:
    if not value:
        raise ValueError("Choose an output file.")
    path = Path(str(value)).expanduser()
    if path.suffix.lower() != extension.lower():
        raise ValueError(f"Output filename must end in {extension}.")
    if path.exists():
        raise FileExistsError(
            f"Output already exists: {path}. Choose a different destination; existing files are never overwritten."
        )
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def require_empty_destination(value: Any) -> Path:
    if not value:
        raise ValueError("Choose a destination folder.")
    path = Path(str(value)).expanduser()
    if path.exists():
        if not path.is_dir():
            raise NotADirectoryError(f"Destination is not a folder: {path}")
        if any(path.iterdir()):
            raise FileExistsError(
                f"Destination folder is not empty: {path}. Choose an empty folder to avoid overwriting existing files."
            )
    else:
        path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def validate_native_style(path: Path) -> int:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Style converter did not create a valid RustGIS style document: {exc}") from exc
    styles = document if isinstance(document, list) else document.get("styles") if isinstance(document, dict) else None
    if not isinstance(styles, list) or not styles:
        raise ValueError("Style converter output contains no native RustGIS styles.")
    if any(not isinstance(style, dict) for style in styles):
        raise ValueError("Style converter output contains an invalid style entry.")
    return len(styles)


def validate_native_layout(path: Path) -> int:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Layout converter did not create a valid RustGIS layout document: {exc}") from exc
    if not isinstance(document, dict) or not isinstance(document.get("name"), str):
        raise ValueError("Layout converter output is missing its native layout name.")
    elements = document.get("elements")
    if not isinstance(elements, list):
        raise ValueError("Layout converter output is missing its native elements list.")
    return len(elements)
