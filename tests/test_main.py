import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from rustgis_plugin import Request


class MainDispatchTests(unittest.TestCase):
    def test_support_summary_command(self):
        request = Request({"kind": "command", "id": "support-summary", "params": {}})
        result = main.handle(request)
        report = json.loads(result["report"])
        self.assertEqual(report["plugin"], "ArcGIS Import")
        self.assertEqual(report["formats"][".stylx"]["status"], "supported_with_limitations")

    def test_style_dispatch_validates_native_output_and_returns_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sample.stylx"
            source.write_bytes(b"synthetic")
            destination = root / "sample.rgisstyle"
            request = Request({
                "kind": "tool",
                "id": "import-arcgis-style",
                "params": {"path": str(source), "out_path": str(destination)},
            })

            def fake_helper(_root, _helper, _request, *, expected_tool_id, timeout=0):
                self.assertEqual(expected_tool_id, "import-arcgis-style")
                destination.write_text(json.dumps([{"name": "Marker", "geometry": "Point"}]), encoding="utf-8")
                return {"imported_items": 1, "skipped_items": 0, "messages": []}

            with patch.object(main, "invoke_helper", side_effect=fake_helper), \
                 patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            report = json.loads(result["report"])
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["counts"]["converted"], 1)
            self.assertEqual(report["converter_details"]["native_output_items"], 1)
            self.assertTrue(destination.is_file())


if __name__ == "__main__":
    unittest.main()
