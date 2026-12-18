"""Normalized conversion report helpers shared by ArcGIS Import workflows."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def conversion_report(
    *,
    tool_id: str,
    source: Path,
    destination: Path,
    details: dict[str, Any],
    started_at: str,
    duration_seconds: float,
) -> dict[str, Any]:
    """Build the shared report envelope without discarding converter-specific detail."""
    converted = int(details.get("imported_items", details.get("elements_converted", 0)) or 0)
    skipped = int(details.get("skipped_items", details.get("elements_skipped", 0)) or 0)
    approximated = int(details.get("simplified_items", details.get("approximated_items", 0)) or 0)
    discovered = int(details.get("total_items", details.get("elements_found", converted + skipped)) or 0)
    if discovered == 0:
        discovered = converted + skipped

    messages = details.get("messages") or []
    warnings = list(details.get("warnings") or [])
    if skipped:
        warnings.append(f"{skipped} source item(s) were skipped.")
    if approximated:
        warnings.append(f"{approximated} item(s) required approximation or simplification.")

    return {
        "tool_id": tool_id,
        "source_format": source.suffix.lower().lstrip("."),
        "source_path": str(source),
        "source_bytes": source.stat().st_size if source.is_file() else None,
        "destination_path": str(destination),
        "started_at": started_at,
        "completed_at": utc_now(),
        "duration_seconds": round(duration_seconds, 3),
        "status": "completed_with_warnings" if warnings else "completed",
        "counts": {
            "discovered": discovered,
            "converted": converted,
            "skipped": skipped,
            "approximated": approximated,
            "failed": 0,
        },
        "warnings": warnings,
        "messages": messages,
        "errors": [],
        "converter_details": details,
    }
