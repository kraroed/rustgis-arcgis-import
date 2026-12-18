from __future__ import annotations
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helper_runner import HelperError, invoke_helper


class RealRustHelperTests(unittest.TestCase):
    """Runs successful conversions through the actual Rust binaries built by CI."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        suffix = ".exe" if os.name == "nt" else ""
        cls.style = Path("source") / "style" / "target" / "release" / f"plugin{suffix}"
        cls.layout = Path("source") / "layout" / "target" / "release" / f"plugin{suffix}"
        cls.windows_child_helper = Path("prototype") / "windows_child_helper.exe"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="arcgis-helper-", dir=self.root)
        self.work = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def make_stylx(self, path: Path):
        db = sqlite3.connect(path)
        try:
            db.execute("CREATE TABLE CLASSES (ID INTEGER PRIMARY KEY, NAME TEXT)")
            db.executemany("INSERT INTO CLASSES (ID, NAME) VALUES (?, ?)",
                           [(3, "Point Symbol"), (5, "Polygon Symbol")])
            db.execute("""CREATE TABLE ITEMS (
                ITEM INTEGER, CLASS INTEGER, CATEGORY TEXT, NAME TEXT,
                TAGS TEXT, CONTENT TEXT
            )""")
            point = {
                "type": "CIMPointSymbol",
                "symbol": {"type": "CIMSymbolReference", "symbol": {
                    "type": "CIMPointSymbol",
                    "symbolLayers": [{"type": "CIMCharacterMarker"}],
                    "color": {"type": "CIMRGBColor", "values": [24, 112, 196, 100]},
                    "size": 9.0
                }}
            }
            polygon = {
                "type": "CIMPolygonSymbol",
                "symbolLayers": [
                    {"type": "CIMSolidFill", "color": {
                        "type": "CIMRGBColor", "values": [70, 160, 90, 100]}},
                    {"type": "CIMSolidStroke", "width": 0.8, "color": {
                        "type": "CIMRGBColor", "values": [30, 60, 30, 100]}}
                ]
            }
            db.executemany(
                "INSERT INTO ITEMS (ITEM, CLASS, CATEGORY, NAME, TAGS, CONTENT) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (1, 3, "Test", "CI Point Marker", "ci fixture", json.dumps(point)),
                    (2, 5, "Test", "CI Polygon Fill", "ci fixture", json.dumps(polygon)),
                ],
            )
            db.commit()
        finally:
            db.close()

    def make_pagx(self, path: Path):
        document = {
            "type": "CIMLayoutDocument",
            "layoutDefinition": {
                "name": "CI Layout Fixture",
                "page": {"width": 11.0, "height": 8.5, "units": {"uwkid": 109008}},
                "elements": [
                    {
                        "type": "CIMMapFrame", "name": "CI Map Frame", "visible": True,
                        "uRI": "CIMPATH=map1/map1.xml",
                        "frame": {"rings": [[[0, 0], [11, 0], [11, 8.5], [0, 8.5], [0, 0]]]},
                        "view": {"camera": {"x": -8236501.0, "y": 4864553.0, "scale": 100000.0}},
                    },
                    {
                        "type": "CIMGraphicElement", "name": "CI Rectangle", "visible": True,
                        "graphic": {
                            "type": "CIMPolygonGraphic",
                            "polygon": {"rings": [[[1, 1], [4, 1], [4, 2], [1, 2], [1, 1]]]},
                            "symbol": {"symbol": {"symbolLayers": [
                                {"type": "CIMSolidFill", "color": {"values": [178, 178, 178, 100]}},
                                {"type": "CIMSolidStroke", "width": 0.5, "color": {"values": [0, 0, 0, 100]}},
                            ]}},
                        },
                    },
                    {
                        "type": "CIMGraphicElement", "name": "CI Title", "visible": True,
                        "graphic": {
                            "type": "CIMTextGraphic", "text": "ArcGIS Import CI Test",
                            "shape": {"x": 0.5, "y": 7.8},
                            "symbol": {"symbol": {
                                "type": "CIMTextSymbol", "height": 18.0,
                                "fontFamilyName": "Arial", "fontStyleName": "Bold",
                                "horizontalAlignment": "Left",
                                "symbol": {"symbolLayers": [
                                    {"type": "CIMSolidFill", "color": {"values": [0, 0, 0, 100]}}
                                ]},
                            }},
                        },
                    },
                ],
            },
            "mapDefinitions": [{
                "name": "CI Fixture Map", "uRI": "CIMPATH=map1/map1.xml",
                "spatialReference": {"wkid": 102100, "latestWkid": 3857},
            }],
        }
        path.write_text(json.dumps(document), encoding="utf-8")

    def test_style_helper_converts_valid_stylx_and_writes_native_file(self):
        source = self.work / "fixture.stylx"
        output = self.work / "fixture.rgisstyle"
        self.make_stylx(source)
        request = {
            "abi": 1, "kind": "tool", "id": "import-arcgis-style",
            "params": {"path": str(source), "out_path": str(output)},
        }
        result = invoke_helper(self.root, self.style.as_posix(), request,
                               expected_tool_id="import-arcgis-style", timeout=60)
        self.assertTrue(output.is_file(), "style converter reported success without creating its output")
        native = json.loads(output.read_text(encoding="utf-8"))
        self.assertIsInstance(native, list)
        self.assertEqual(len(native), 2)
        self.assertEqual({item["geometry"] for item in native}, {"Point", "Polygon"})
        self.assertEqual(result["imported_items"], 2)
        self.assertEqual(result["skipped_items"], 0)

    def test_layout_helper_converts_valid_pagx_and_writes_native_file(self):
        source = self.work / "fixture.pagx"
        output = self.work / "fixture.rgislayout"
        self.make_pagx(source)
        request = {
            "abi": 1, "kind": "tool", "id": "import-arcgis-layout",
            "params": {"path": str(source), "out_path": str(output)},
        }
        result = invoke_helper(self.root, self.layout.as_posix(), request,
                               expected_tool_id="import-arcgis-layout", timeout=60)
        self.assertTrue(output.is_file(), "layout converter reported success without creating its output")
        native = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(native["name"], "CI Layout Fixture")
        self.assertEqual(len(native["elements"]), 3)
        kinds = {next(iter(item["kind"])) for item in native["elements"]}
        self.assertTrue({"MapFrame", "Rectangle", "Text"}.issubset(kinds))
        self.assertEqual(result["elements_converted"], 3)


    @unittest.skipUnless(os.name == "nt", "Windows process-tree test")
    def test_windows_helper_timeout_kills_its_descendant(self):
        marker = self.work / "timeout-child-survived.txt"
        started = self.work / "timeout-child-started.txt"
        old_marker = os.environ.get("RUSTGIS_TEST_CHILD_MARKER")
        old_started = os.environ.get("RUSTGIS_TEST_CHILD_STARTED")
        os.environ["RUSTGIS_TEST_CHILD_MARKER"] = str(marker)
        os.environ["RUSTGIS_TEST_CHILD_STARTED"] = str(started)
        request = {"abi": 1, "kind": "tool", "id": "import-arcgis-style", "params": {}}
        try:
            with self.assertRaisesRegex(HelperError, "execution limit"):
                invoke_helper(self.root, self.windows_child_helper.as_posix(), request,
                              expected_tool_id="import-arcgis-style", timeout=1)
        finally:
            if old_marker is None:
                os.environ.pop("RUSTGIS_TEST_CHILD_MARKER", None)
            else:
                os.environ["RUSTGIS_TEST_CHILD_MARKER"] = old_marker
            if old_started is None:
                os.environ.pop("RUSTGIS_TEST_CHILD_STARTED", None)
            else:
                os.environ["RUSTGIS_TEST_CHILD_STARTED"] = old_started
        self.assertTrue(started.exists(), "the child process did not start before timeout")
        time.sleep(4)
        self.assertFalse(marker.exists(), "taskkill did not terminate the helper descendant")

    @unittest.skipUnless(os.name == "nt", "Windows process-tree test")
    def test_windows_host_termination_kills_helper_descendant_tree(self):
        marker = self.work / "host-child-survived.txt"
        started = self.work / "host-child-started.txt"
        host_script = self.work / "host_driver.py"
        host_script.write_text(
            "import sys\nfrom pathlib import Path\n"
            "root = Path(sys.argv[1])\n"
            "sys.path.insert(0, str(root / 'prototype'))\n"
            "from helper_runner import invoke_helper\n"
            "request = {'abi': 1, 'kind': 'tool', 'id': 'import-arcgis-style', 'params': {}}\n"
            "invoke_helper(root, sys.argv[2], request, expected_tool_id='import-arcgis-style', timeout=60)\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["RUSTGIS_TEST_CHILD_MARKER"] = str(marker)
        env["RUSTGIS_TEST_CHILD_STARTED"] = str(started)
        host = subprocess.Popen(
            [sys.executable, str(host_script), str(self.root), self.windows_child_helper.as_posix()],
            cwd=str(self.root), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 10
            while not started.exists() and time.monotonic() < deadline and host.poll() is None:
                time.sleep(0.05)
            self.assertTrue(started.exists(), "the helper did not start its descendant")
            subprocess.run(
                ["taskkill", "/PID", str(host.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=False, timeout=10,
            )
            host.wait(timeout=10)
        finally:
            if host.poll() is None:
                subprocess.run(
                    ["taskkill", "/PID", str(host.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    check=False, timeout=10,
                )
                host.wait(timeout=10)
        time.sleep(4)
        self.assertFalse(marker.exists(), "terminating the plugin host left its helper descendant running")

    def test_style_helper_returns_structured_error_for_missing_input(self):
        request = {
            "abi": 1, "kind": "tool", "id": "import-arcgis-style",
            "params": {
                "path": str(self.work / "does-not-exist.stylx"),
                "out_path": str(self.work / "must-not-be-created.rgisstyle"),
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
                "path": str(self.work / "does-not-exist.pagx"),
                "out_path": str(self.work / "must-not-be-created.rgislayout"),
            },
        }
        with self.assertRaises(HelperError) as caught:
            invoke_helper(self.root, self.layout.as_posix(), request,
                          expected_tool_id="import-arcgis-layout", timeout=60)
        self.assertNotIn("malformed JSON", str(caught.exception))
        self.assertNotIn("unexpected number", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
