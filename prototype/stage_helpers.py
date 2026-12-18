"""Stage the platform's compiled Rust converter helpers into the plugin tree."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    platform_name = {"win32": "windows", "darwin": "macos", "linux": "linux"}.get(sys.platform)
    if platform_name is None:
        raise SystemExit(f"Unsupported build platform: {sys.platform}")
    suffix = ".exe" if sys.platform == "win32" else ""
    destination = root / "bin" / platform_name
    destination.mkdir(parents=True, exist_ok=True)

    for kind in ("style", "layout"):
        source = root / "source" / kind / "target" / "release" / f"plugin{suffix}"
        if not source.is_file():
            raise SystemExit(f"Built {kind} converter was not found: {source}")
        target = destination / f"{kind}-converter{suffix}"
        shutil.copy2(source, target)
        if sys.platform != "win32":
            target.chmod(target.stat().st_mode | 0o111)
        print(f"Staged {source.name} -> {target.relative_to(root)}")


if __name__ == "__main__":
    main()
