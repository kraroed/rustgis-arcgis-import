import json

from arcgis_import.lyrx_dependencies import inspect_lyrx_dependencies


def _lyrx(connection):
    return json.dumps({
        "layerDefinitions": [
            {
                "layerType": "CIMFeatureLayer",
                "featureTable": {"dataConnection": connection},
            }
        ]
    }).encode("utf-8")


def test_resolves_relative_file_geodatabase_reference():
    report = inspect_lyrx_dependencies(
        _lyrx({
            "type": "CIMStandardDataConnection",
            "workspaceFactory": "FileGDB",
            "workspaceConnectionString": "DATABASE=../Parcels.gdb",
            "dataset": "Parcels",
        }),
        "commondata/layers/parcels.lyrx",
        {"commondata/Parcels.gdb/a00000001.gdbtable"},
        {"commondata/Parcels.gdb"},
    )

    assert report["status"] == "inspected"
    assert report["connections"][0]["status"] == "packaged"
    assert report["connections"][0]["resolved_package_path"] == "commondata/Parcels.gdb"


def test_resolves_relative_shapefile_reference_by_exact_dataset_path():
    report = inspect_lyrx_dependencies(
        _lyrx({
            "workspaceFactory": "Shapefile",
            "workspaceConnectionString": "DATABASE=../data",
            "dataset": "roads",
        }),
        "commondata/layers/roads.lyrx",
        {"commondata/data/roads.shp", "other/roads.shp"},
        set(),
    )

    assert report["connections"][0]["status"] == "packaged"
    assert report["connections"][0]["resolved_package_path"] == "commondata/data/roads.shp"


def test_does_not_resolve_by_basename_only():
    report = inspect_lyrx_dependencies(
        _lyrx({
            "workspaceFactory": "Shapefile",
            "workspaceConnectionString": "DATABASE=../missing",
            "dataset": "roads",
        }),
        "commondata/layers/roads.lyrx",
        {"elsewhere/roads.shp"},
        set(),
    )

    assert report["connections"][0]["status"] == "unresolved"
    assert report["connections"][0]["resolved_package_path"] is None


def test_external_connection_is_classified_without_leaking_credentials():
    report = inspect_lyrx_dependencies(
        _lyrx({
            "workspaceFactory": "SDE",
            "workspaceConnectionString": "SERVER=gis.example;USER=editor;PASSWORD=supersecret",
            "dataset": "parcels",
        }),
        "commondata/parcels.lyrx",
        set(),
        set(),
    )

    serialized = json.dumps(report)
    assert report["connections"][0]["status"] == "external"
    assert "supersecret" not in serialized
    assert "PASSWORD=" not in serialized


def test_unknown_workspace_factory_is_unsupported():
    report = inspect_lyrx_dependencies(
        _lyrx({
            "workspaceFactory": "CloudMysteryFactory",
            "workspaceConnectionString": "DATABASE=../data",
            "dataset": "roads",
        }),
        "commondata/roads.lyrx",
        {"commondata/roads.shp"},
        set(),
    )

    assert report["connections"][0]["status"] == "unsupported"


def test_invalid_and_oversized_layer_files_are_not_inspected():
    invalid = inspect_lyrx_dependencies(b"not json", "bad.lyrx", set(), set())
    oversized = inspect_lyrx_dependencies(
        b" " * (8 * 1024 * 1024 + 1), "large.lyrx", set(), set()
    )

    assert invalid["status"] == "not_inspected"
    assert oversized["status"] == "not_inspected"
    assert invalid["connections"] == []
    assert oversized["connections"] == []


def test_layer_file_without_documented_layer_definitions_is_not_inspected():
    report = inspect_lyrx_dependencies(
        b'{"otherRoot": []}', "unknown.lyrx", set(), set()
    )

    assert report["status"] == "not_inspected"
