from __future__ import annotations
import os
import unittest
from pathlib import Path

from helper_runner import HelperError, invoke_helper


class RealRustHelperTests(unittest.TestCase):
    """Runs against the actual Rust converter binaries built by CI."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        suffix = ".exe" if os.name == "nt" else ""
        cls.style = Path("source") / "style" / "target" / "release" / f"plugin{suffix}"
        cls.layout = Path("source") / "layout" / "target" / "release" / f"plugin{suffix}"

    def test_style_helper_returns_structured_error_for_missing_input(self):
        request = {
            "abi": 1, "kind": "tool", "id": "import-arcgis-style",
            "params": {
                "path": str(self.root / "does-not-exist.stylx"),
                "out_path": str(self.root / "must-not-be-created.rgisstyle"),
            },
        }
        with self.assertRaises(HelperError) as caught:
            invoke_helper(self.root, self.style.as_posix(), request,
                          expected_tool_id="import-arcgis-style", timeout=60)
        self.assertNotIn("malformed JSON", str(caught.exception))
        self.assertNotIn("unexpected number", str(caught.exception))

    def test_layout_helper_returns_structured_error_for_missing_input(self):
        request = {
            "abi": 1, "kind": "tool", "id": "import-arcgis-layout",
            "params": {
                "path": str(self.root / "does-not-exist.pagx"),
                "out_path": str(self.root / "must-not-be-created.rgislayout"),
            },
        }
        with self.assertRaises(HelperError) as caught:
            invoke_helper(self.root, self.layout.as_posix(), request,
                          expected_tool_id="import-arcgis-layout", timeout=60)
        self.assertNotIn("malformed JSON", str(caught.exception))
        self.assertNotIn("unexpected number", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
