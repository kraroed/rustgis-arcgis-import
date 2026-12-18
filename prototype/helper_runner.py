"""Prototype adapter for the existing Rust converter process protocol."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
from pathlib import Path
from typing import Any

MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 4 * 60 * 60
_STDERR_TAIL_BYTES = 4000
_READ_CHUNK_BYTES = 64 * 1024


class HelperError(RuntimeError):
    """A converter helper could not complete a valid protocol exchange."""


def _terminate_process_tree(process: subprocess.Popen[bytes]) -> None:
    """Best-effort termination of the helper and its descendants."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
    else:
        # The helper inherits the RustGIS host's process group. Kill only this
        # helper on an adapter timeout; RustGIS owns group-wide cancellation.
        try:
            process.kill()
        except OSError:
            pass


def invoke_helper(plugin_root: Path, relative_executable: str,
                  request: dict[str, Any], *, expected_tool_id: str,
                  timeout: int = DEFAULT_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Run one bundled helper with bounded streaming output and return its result."""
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
        process = subprocess.Popen(
            [str(candidate)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(root),
            creationflags=flags,
        )
    except OSError as exc:
        raise HelperError(f"Could not start converter helper: {exc}") from exc

    stdout = bytearray()
    stderr_tail = bytearray()
    response_too_large = threading.Event()
    stream_error: list[BaseException] = []

    def drain_stdout() -> None:
        assert process.stdout is not None
        try:
            while True:
                chunk = process.stdout.read(_READ_CHUNK_BYTES)
                if not chunk:
                    break
                remaining = MAX_RESPONSE_BYTES - len(stdout)
                if len(chunk) > remaining:
                    if remaining > 0:
                        stdout.extend(chunk[:remaining])
                    response_too_large.set()
                    _terminate_process_tree(process)
                    break
                stdout.extend(chunk)
        except BaseException as exc:  # surfaced to the caller after joining
            stream_error.append(exc)

    def drain_stderr() -> None:
        assert process.stderr is not None
        try:
            while True:
                chunk = process.stderr.read(_READ_CHUNK_BYTES)
                if not chunk:
                    break
                stderr_tail.extend(chunk)
                if len(stderr_tail) > _STDERR_TAIL_BYTES:
                    del stderr_tail[:-_STDERR_TAIL_BYTES]
        except BaseException as exc:
            stream_error.append(exc)

    def send_request() -> None:
        assert process.stdin is not None
        try:
            process.stdin.write(payload)
            process.stdin.flush()
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                process.stdin.close()
            except OSError:
                pass

    readers = [
        threading.Thread(target=drain_stdout, name="arcgis-helper-stdout", daemon=True),
        threading.Thread(target=drain_stderr, name="arcgis-helper-stderr", daemon=True),
    ]
    writer = threading.Thread(target=send_request, name="arcgis-helper-stdin", daemon=True)
    for thread in readers:
        thread.start()
    writer.start()

    timed_out = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process_tree(process)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    writer.join(timeout=2)
    for thread in readers:
        thread.join(timeout=5)
    if any(thread.is_alive() for thread in readers):
        _terminate_process_tree(process)
        if process.poll() is None:
            process.kill()
            process.wait()
        for thread in readers:
            thread.join(timeout=2)

    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass

    if timed_out:
        raise HelperError(f"Converter exceeded its {timeout}-second execution limit.")
    if response_too_large.is_set():
        raise HelperError("Converter response exceeds the 32 MiB safety limit.")
    if stream_error:
        raise HelperError(f"Could not read converter output: {stream_error[0]}")
    if any(thread.is_alive() for thread in readers):
        raise HelperError("Converter output streams did not close after the helper exited.")

    stderr = bytes(stderr_tail).decode("utf-8", errors="replace").strip()
    output = bytes(stdout).decode("utf-8", errors="replace").strip()
    if process.returncode != 0:
        detail = stderr[-_STDERR_TAIL_BYTES:] if stderr else output[-_STDERR_TAIL_BYTES:]
        raise HelperError(f"Converter exited with code {process.returncode}." +
                          (f" Details: {detail}" if detail else ""))
    if not output:
        raise HelperError("Converter exited successfully but returned no protocol response.")
    lines = [line for line in output.splitlines() if line.strip()]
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
