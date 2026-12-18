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


    def test_package_extraction_report_is_explicit_about_conversion_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "sample.ppkx"
            destination = root / "extracted"
            import zipfile
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("p20/project.aprx", b"project")
                archive.writestr("commondata/roads.shp", b"shape")
            request = Request({
                "kind": "tool",
                "id": "extract-ppkx",
                "params": {"package": str(package), "output": str(destination)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(report["workflow_status"], "resources_extracted")
            self.assertEqual(report["converted_resource_count"], 0)
            self.assertFalse(report["project_reconstructed"])
            self.assertTrue((destination / "p20" / "project.aprx").is_file())
            saved_report = json.loads(Path(report["report_path"]).read_text(encoding="utf-8"))
            self.assertFalse(saved_report["project_reconstructed"])


    def test_failed_package_extraction_removes_partial_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "unsafe.ppkx"
            destination = root / "extracted"
            import zipfile
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("safe/ok.txt", b"ok")
                archive.writestr("../outside.txt", b"no")
            request = Request({
                "kind": "tool",
                "id": "extract-ppkx",
                "params": {"package": str(package), "output": str(destination)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                with self.assertRaises(ValueError):
                    main.handle(request)
            self.assertFalse(destination.exists())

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
