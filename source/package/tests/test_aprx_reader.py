from pathlib import Path
import sys
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from aprx_reader import inspect_aprx


def test_inspect_aprx_reads_xml_cim_parts_and_resolves_references(tmp_path):
    path = tmp_path / "legacy.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "GISProject.xml",
            """<CIMProject xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
              <mapDefinitions><CIMMap xsi:type="typens:CIMMap">
                <layers>CIMPATH=Map/Layer.xml</layers>
              </CIMMap></mapDefinitions>
            </CIMProject>""",
        )
        archive.writestr(
            "Map/Layer.xml",
            """<CIMFeatureLayer xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
              xsi:type="typens:CIMFeatureLayer"><name>PRIVATE_LAYER_NAME</name></CIMFeatureLayer>""",
        )
        archive.writestr("DocumentInfo.xml", "<DocumentInfo/>")

    report = inspect_aprx(path)
    assert report["archive_member_count"] == 3
    assert report["cim_part_count"] == 2
    assert report["cim_xml_part_count"] == 2
    assert report["map_count"] == 1
    assert report["layer_object_count"] == 1
    assert report["cimpath_reference_count"] == 1
    assert report["resolved_cimpath_reference_count"] == 1
    assert report["unresolved_cimpath_reference_count"] == 0
    assert "PRIVATE_LAYER_NAME" not in str(report)
    assert "Layer.xml" not in str(report)


def test_inspect_aprx_reads_json_cim_parts_case_insensitively(tmp_path):
    path = tmp_path / "modern.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","mapDefinitions":[{"type":"CIMMap",'
            '"layers":["cimpath=MAP/LAYER.JSON"]}]}',
        )
        archive.writestr(
            "map/layer.json",
            '{"type":"CIMFeatureLayer","name":"PRIVATE_LAYER_NAME"}',
        )

    report = inspect_aprx(path)
    assert report["cim_json_part_count"] == 2
    assert report["map_count"] == 1
    assert report["layer_object_count"] == 1
    assert report["resolved_cimpath_reference_count"] == 1
    assert report["unresolved_cimpath_reference_count"] == 0


def test_inspect_aprx_reports_dangling_cimpath_references(tmp_path):
    path = tmp_path / "dangling.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","layers":["CIMPATH=Missing/Layer.json"]}',
        )
    report = inspect_aprx(path)
    assert report["cimpath_reference_count"] == 1
    assert report["unresolved_cimpath_reference_count"] == 1


def test_inspect_aprx_rejects_non_zip_and_non_cim_archives(tmp_path):
    plain = tmp_path / "plain.aprx"
    plain.write_bytes(b"not a project")
    with pytest.raises(ValueError, match="ZIP"):
        inspect_aprx(plain)

    unrelated = tmp_path / "unrelated.aprx"
    with zipfile.ZipFile(unrelated, "w") as archive:
        archive.writestr("DocumentInfo.xml", "<DocumentInfo/>")
        archive.writestr("settings.json", '{"setting":true}')
    with pytest.raises(ValueError, match="no recognized CIM"):
        inspect_aprx(unrelated)



def test_inspect_aprx_rejects_excessive_cim_nesting(tmp_path):
    path = tmp_path / "deep.aprx"
    nested = "[" * 140 + "0" + "]" * 140
    payload = '{"type":"CIMProject","nested":' + nested + '}'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("GISProject.json", payload)
    with pytest.raises(ValueError, match="no recognized CIM"):
        inspect_aprx(path)


def test_inspect_aprx_rejects_xml_declarations_after_long_whitespace(tmp_path):
    path = tmp_path / "doctype.aprx"
    payload = (" " * 5000) + '<!DOCTYPE x [<!ENTITY e "bad">]><CIMProject>&e;</CIMProject>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("GISProject.xml", payload)
    with pytest.raises(ValueError, match="no recognized CIM"):
        inspect_aprx(path)

def test_inspect_aprx_rejects_unsafe_member_path(tmp_path):
    path = tmp_path / "unsafe.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../escape.xml", "<CIMProject/>")
    with pytest.raises(ValueError, match="unsafe archive"):
        inspect_aprx(path)


def test_inspect_aprx_rejects_xml_entity_declarations(tmp_path):
    path = tmp_path / "entity.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "GISProject.xml",
            '<!DOCTYPE x [<!ENTITY e "bad">]><CIMProject>&e;</CIMProject>',
        )
    with pytest.raises(ValueError, match="no recognized CIM"):
        inspect_aprx(path)



def test_cimpath_resolution_is_archive_root_relative_and_classifies_resources(tmp_path):
    path = tmp_path / "nested.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "Project/GISProject.json",
            '{"type":"CIMProject","items":['
            '"CIMPATH=map/main.json",'
            '"CIMPATH=Thumbnails/preview.dat",'
            '"CIMPATH=missing/optional.json"]}',
        )
        archive.writestr("map/main.json", '{"type":"CIMMap","name":"private"}')
        archive.writestr("Thumbnails/preview.dat", b"image bytes")

    report = inspect_aprx(path)
    assert report["cimpath_reference_count"] == 3
    assert report["cimpath_cim_part_reference_count"] == 1
    assert report["cimpath_package_resource_reference_count"] == 1
    assert report["missing_cimpath_reference_count"] == 1
    assert report["invalid_cimpath_reference_count"] == 0
    assert report["resolved_cimpath_reference_count"] == 2
    assert report["unresolved_cimpath_reference_count"] == 1


@pytest.mark.parametrize("reference", [
    "CIMPATH=../outside.json",
    "CIMPATH=%2e%2e%2foutside.json",
    "CIMPATH=/map/main.json",
    "CIMPATH=C:/map/main.json",
    "CIMPATH=map//main.json",
])
def test_cimpath_rejects_traversal_and_absolute_or_malformed_paths(tmp_path, reference):
    path = tmp_path / "invalid-reference.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","items":[' + __import__("json").dumps(reference) + ']}',
        )
    report = inspect_aprx(path)
    assert report["cimpath_reference_count"] == 1
    assert report["invalid_cimpath_reference_count"] == 1
    assert report["unresolved_cimpath_reference_count"] == 1


def test_cimpath_percent_encoding_and_casefolded_archive_lookup(tmp_path):
    path = tmp_path / "encoded.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","items":["CIMPATH=MAP%2fMAIN.JSON"]}',
        )
        archive.writestr("map/main.json", '{"type":"CIMMap"}')
    report = inspect_aprx(path)
    assert report["cimpath_cim_part_reference_count"] == 1
    assert report["unresolved_cimpath_reference_count"] == 0


def test_aprx_rejects_casefold_duplicate_archive_members(tmp_path):
    path = tmp_path / "duplicate.aprx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("GISProject.json", '{"type":"CIMProject"}')
        archive.writestr("map/main.json", '{"type":"CIMMap"}')
        archive.writestr("MAP/MAIN.JSON", '{"type":"CIMMap"}')
    with pytest.raises(ValueError, match="duplicate normalized"):
        inspect_aprx(path)
