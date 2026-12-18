from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from main import inspect_package, _safe_member_name


def test_inspect_ppkx_inventory(tmp_path):
    package = tmp_path / "sample.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("p20/sample.aprx", b"project")
        archive.writestr("commondata/raster.tif", b"raster")
        archive.writestr("commondata/data.gdb/a00000001.gdbtable", b"table")
    report = inspect_package(package)
    assert report["entry_count"] == 3
    assert report["project_definitions"][0]["path"] == "p20/sample.aprx"
    assert report["extension_counts"][".tif"] == 1


def test_reject_path_traversal():
    try:
        _safe_member_name("../outside.txt")
    except ValueError:
        pass
    else:
        raise AssertionError("path traversal must be rejected")


def test_reject_absolute_path():
    try:
        _safe_member_name("/outside.txt")
    except ValueError:
        pass
    else:
        raise AssertionError("absolute path must be rejected")
