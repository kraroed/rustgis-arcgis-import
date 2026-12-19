from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from aprx_graph import analyze_aprx_graph, summarize_aprx_graph


def test_graph_links_project_maps_layers_layouts_and_filegdb_sources(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "data.gdb").mkdir()
    aprx = package / "project.aprx"
    with zipfile.ZipFile(aprx, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","mapDefinitions":["CIMPATH=map/main.json"],'
            '"layoutDefinitions":["CIMPATH=layout/main.json"]}',
        )
        archive.writestr(
            "map/main.json",
            '{"type":"CIMMap","name":"PRIVATE_MAP","layers":["CIMPATH=layers/roads.json"]}',
        )
        archive.writestr(
            "layout/main.json",
            '{"type":"CIMLayout","name":"PRIVATE_LAYOUT","elements":['
            '{"type":"CIMMapFrame","mapURI":"CIMPATH=map/main.json"}]}',
        )
        archive.writestr(
            "layers/roads.json",
            '{"type":"CIMFeatureLayer","name":"PRIVATE_LAYER","featureTable":{'
            '"type":"CIMFeatureTable","dataConnection":{'
            '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
            '"workspaceConnectionString":"DATABASE=./data.gdb",'
            '"dataset":"Roads","datasetType":"esriDTFeatureClass"}}}',
        )

    graph = analyze_aprx_graph(aprx, package_root=package)
    summary = summarize_aprx_graph(graph)

    assert summary["project_object_count"] == 1
    assert summary["project_root_part_count"] == 1
    assert summary["reachable_part_count"] == 4
    assert summary["unreachable_part_count"] == 0
    assert summary["part_graph_edge_count"] == 4
    assert summary["reachable_map_object_count"] == 1
    assert summary["reachable_layout_object_count"] == 1
    assert summary["reachable_layer_object_count"] == 1
    assert summary["map_object_count"] == 1
    assert summary["layout_object_count"] == 1
    assert summary["layer_object_count"] == 1
    assert summary["cimpath_cim_part_edge_count"] == 4
    assert summary["cimpath_missing_edge_count"] == 0
    assert summary["data_connection_count"] == 1
    assert summary["workspace_resolution_counts"] == {"inside_package": 1}
    assert graph["data_sources"][0]["dataset"] == "Roads"
    assert graph["data_sources"][0]["resolved_workspace_relative"] == "data.gdb"
    assert "PRIVATE_MAP" not in str(summary)
    assert "PRIVATE_LAYOUT" not in str(summary)
    assert "PRIVATE_LAYER" not in str(summary)
    assert "data.gdb" not in str(summary)


def test_graph_classifies_missing_and_external_filegdb_workspaces(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    aprx = package / "project.aprx"
    with zipfile.ZipFile(aprx, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","mapDefinitions":["CIMPATH=map/main.json"]}',
        )
        archive.writestr(
            "map/main.json",
            '{"type":"CIMMap","layers":["CIMPATH=layers/missing.json",'
            '"CIMPATH=layers/external.json"]}',
        )
        archive.writestr(
            "layers/missing.json",
            '{"type":"CIMFeatureLayer","name":"Missing","featureTable":{'
            '"dataConnection":{"type":"CIMStandardDataConnection",'
            '"workspaceFactory":"FileGDB","workspaceConnectionString":"DATABASE=./missing.gdb",'
            '"dataset":"Missing","datasetType":"esriDTFeatureClass"}}}',
        )
        archive.writestr(
            "layers/external.json",
            '{"type":"CIMFeatureLayer","name":"External","featureTable":{'
            '"dataConnection":{"type":"CIMStandardDataConnection",'
            '"workspaceFactory":"FileGDB","workspaceConnectionString":"DATABASE=C:/outside/data.gdb",'
            '"dataset":"External","datasetType":"esriDTFeatureClass"}}}',
        )

    graph = analyze_aprx_graph(aprx, package_root=package)
    summary = summarize_aprx_graph(graph)

    assert summary["workspace_resolution_counts"] == {"external": 1, "missing": 1}
    assert summary["cimpath_cim_part_edge_count"] == 3
    assert summary["reachable_part_count"] == 4
    assert summary["reachable_layer_object_count"] == 2
    assert summary["cimpath_missing_edge_count"] == 0
    assert "C:/outside" not in str(summary)
    assert "missing.gdb" not in str(summary)


def test_graph_without_package_root_does_not_guess_relative_workspace(tmp_path):
    aprx = tmp_path / "project.aprx"
    with zipfile.ZipFile(aprx, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","mapDefinitions":["CIMPATH=map/main.json"]}',
        )
        archive.writestr(
            "map/main.json",
            '{"type":"CIMMap","layers":["CIMPATH=layers/roads.json"]}',
        )
        archive.writestr(
            "layers/roads.json",
            '{"type":"CIMFeatureLayer","featureTable":{"dataConnection":{'
            '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
            '"workspaceConnectionString":"DATABASE=./data.gdb","dataset":"Roads"}}}',
        )

    graph = analyze_aprx_graph(aprx)
    summary = summarize_aprx_graph(graph)
    assert summary["workspace_resolution_counts"] == {"relative_unresolved": 1}
    assert summary["reachable_part_count"] == 3


def test_graph_distinguishes_orphan_cim_parts_from_project_reachable_parts(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    aprx = package / "project.aprx"
    with zipfile.ZipFile(aprx, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMGISProject","items":["CIMPATH=maps/main.json"]}',
        )
        archive.writestr("maps/main.json", '{"type":"CIMMap"}')
        archive.writestr("tables/orphan.json", '{"type":"CIMStandaloneTable"}')

    summary = summarize_aprx_graph(analyze_aprx_graph(aprx, package_root=package))
    assert summary["project_root_part_count"] == 1
    assert summary["reachable_part_count"] == 2
    assert summary["unreachable_part_count"] == 1
    assert summary["reachable_map_object_count"] == 1
    assert summary["reachable_standalone_table_object_count"] == 0
