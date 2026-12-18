import json
import unittest
from pathlib import Path


class ManifestTests(unittest.TestCase):
    def test_single_arcgis_import_tab_and_declared_entries(self):
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["id"], "arcgis-import")
        self.assertEqual(manifest["runtime"], "process")
        self.assertEqual(manifest["tab"]["label"], "ArcGIS Import")

        command_ids = {item["id"] for item in manifest.get("commands", [])}
        tool_ids = {item["id"] for item in manifest.get("tools", [])}
        for group in manifest["tab"]["groups"]:
            for entry in group["items"]:
                if entry.startswith("tool:"):
                    self.assertIn(entry[5:], tool_ids)
                else:
                    self.assertIn(entry, command_ids)

        self.assertEqual(
            {group["label"] for group in manifest["tab"]["groups"]},
            {"Projects & Data", "Layouts", "Styles & Symbols", "Conversion Utilities"},
        )


if __name__ == "__main__":
    unittest.main()
