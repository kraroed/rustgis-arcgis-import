"""Prototype adapter for the existing Rust converter process protocol."""
from __future__ import annotations
import json
import os
import subprocess
from pathlib import Path
from typing import Any

MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 4 * 60 * 60


class HelperError(RuntimeError):
    """A converter helper could not complete a valid protocol exchange."""


def invoke_helper(plugin_root: Path, relative_executable: str,
                  request: dict[str, Any], *, expected_tool_id: str,
                  timeout: int = DEFAULT_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Run one bundled helper and return its inner RustGIS result."""
    root = plugin_root.resolve(strict=True)
    candidate = (root / relative_executable).resolve(strict=False)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise HelperError("Converter helper path escapes the installed plugin.") from exc
    try:
        candidate = candidate.resolve(strict=True)
    except OSError as exc:
        raise HelperError(f"Converter helper was not found: {relative_executable}") from exc
    if not candidate.is_file():
        raise HelperError(f"Converter helper is not a regular file: {relative_executable}")
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    if request.get("abi", 1) != 1:
        raise HelperError("Only RustGIS process-plugin ABI 1 is supported.")
    if request.get("kind") != "tool" or request.get("id") != expected_tool_id:
        raise HelperError("The request does not match the selected converter tool.")
    try:
        payload = (json.dumps(request, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise HelperError(f"Request cannot be encoded as JSON: {exc}") from exc
    if len(payload) > MAX_REQUEST_BYTES:
        raise HelperError("Converter request exceeds the 16 MiB safety limit.")

    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    try:
        completed = subprocess.run(
            [str(candidate)], input=payload, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=str(root), timeout=timeout,
            check=False, creationflags=flags, start_new_session=(os.name != "nt"),
        )
    except subprocess.TimeoutExpired as exc:
        raise HelperError(f"Converter exceeded its {timeout}-second execution limit.") from exc
    except OSError as exc:
        raise HelperError(f"Could not start converter helper: {exc}") from exc

    if len(completed.stdout) > MAX_RESPONSE_BYTES:
        raise HelperError("Converter response exceeds the 32 MiB safety limit.")
    stdout = completed.stdout.decode("utf-8", errors="replace").strip()
    stderr = completed.stderr.decode("utf-8", errors="replace").strip()
    if completed.returncode != 0:
        detail = stderr[-4000:] if stderr else stdout[-4000:]
        raise HelperError(f"Converter exited with code {completed.returncode}." +
                          (f" Details: {detail}" if detail else ""))
    if not stdout:
        raise HelperError("Converter exited successfully but returned no protocol response.")
    lines = [line for line in stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        raise HelperError("Converter returned an unexpected number of protocol lines.")
    try:
        response = json.loads(lines[0])
    except json.JSONDecodeError as exc:
        raise HelperError("Converter returned malformed JSON.") from exc
    if not isinstance(response, dict):
        raise HelperError("Converter response must be a JSON object.")
    if "error" in response:
        raise HelperError(str(response["error"]))
    if "ok" not in response:
        raise HelperError("Converter response contains neither 'ok' nor 'error'.")
    if not isinstance(response["ok"], dict):
        raise HelperError("Converter success payload must be a JSON object.")
    return response["ok"]
