import tempfile
import unittest
import zipfile
from pathlib import Path

from arcgis_import.package_import import inspect_package


class PackageAdapterTests(unittest.TestCase):
    def test_loads_pinned_package_importer_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp) / "sample.ppkx"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("p20/project.aprx", b"project")
                archive.writestr("commondata/roads.shp", b"shape")
            report = inspect_package(package)
            self.assertEqual(report["entry_count"], 2)
            self.assertEqual(report["project_definitions"][0]["path"], "p20/project.aprx")


if __name__ == "__main__":
    unittest.main()
