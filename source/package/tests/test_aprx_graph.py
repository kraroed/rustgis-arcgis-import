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
    assert summary["map_layer_reference_count"] == 1
    assert summary["map_layer_resolved_reference_count"] == 1
    assert summary["map_layer_unresolved_reference_count"] == 0
    assert summary["map_layer_reference_status_counts"] == {"resolved": 1}
    assert graph["data_sources"][0]["dataset"] == "Roads"
    assert graph["data_sources"][0]["resolved_workspace_relative"] == "data.gdb"
    assert graph["map_layer_references"][0]["layer_name"] == "PRIVATE_LAYER"
    assert graph["map_layer_references"][0]["map_reachable"] is True
    assert graph["map_layer_references"][0]["layer_order"] == 0
    assert graph["map_layer_references"][0]["data_source_indexes"] == [0]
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
        archive.writestr(
            "maps/main.json",
            '{"type":"CIMMap","layers":["CIMPATH=layers/main.json"]}',
        )
        archive.writestr(
            "layers/main.json",
            '{"type":"CIMFeatureLayer","name":"MAIN_LAYER"}',
        )
        archive.writestr(
            "maps/orphan.json",
            '{"type":"CIMMap","layers":["CIMPATH=layers/orphan.json"]}',
        )
        archive.writestr(
            "layers/orphan.json",
            '{"type":"CIMFeatureLayer","name":"ORPHAN_LAYER"}',
        )
        archive.writestr("tables/orphan.json", '{"type":"CIMStandaloneTable"}')

    graph = analyze_aprx_graph(aprx, package_root=package)
    summary = summarize_aprx_graph(graph)
    assert summary["project_root_part_count"] == 1
    assert summary["reachable_part_count"] == 3
    assert summary["unreachable_part_count"] == 3
    assert summary["reachable_map_object_count"] == 1
    assert summary["reachable_standalone_table_object_count"] == 0
    assert summary["map_layer_reference_count"] == 2
    assert summary["reachable_map_layer_reference_count"] == 1
    assert [
        item["map_reachable"] for item in graph["map_layer_references"]
    ] == [True, False]



def test_graph_tracks_inline_map_layer_and_missing_layer_reference_status(tmp_path):
    aprx = tmp_path / "project.aprx"
    with zipfile.ZipFile(aprx, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMProject","mapDefinitions":["CIMPATH=map/main.json"]}',
        )
        archive.writestr(
            "map/main.json",
            '{"type":"CIMMap","name":"PRIVATE_MAP","layers":['
            '{"type":"CIMFeatureLayer","name":"INLINE_LAYER"},'
            '"CIMPATH=layers/missing.json"]}',
        )

    graph = analyze_aprx_graph(aprx)
    summary = summarize_aprx_graph(graph)

    assert summary["map_layer_reference_count"] == 2
    assert summary["map_layer_resolved_reference_count"] == 1
    assert summary["map_layer_unresolved_reference_count"] == 1
    assert summary["map_layer_reference_status_counts"] == {
        "missing": 1,
        "resolved_inline": 1,
    }
    assert graph["map_layer_references"][0]["layer_name"] == "INLINE_LAYER"
    assert graph["map_layer_references"][0]["layer_order"] == 0
    assert graph["map_layer_references"][1]["reference_status"] == "missing"
    assert "PRIVATE_MAP" not in str(summary)
    assert "INLINE_LAYER" not in str(summary)


def test_group_layer_summary_buckets_unknown_types_without_leaking_values():
    summary = summarize_aprx_graph({
        "map_layer_references": [{
            "map_part": "private-map-part",
            "map_object_path": "private-map-object",
            "layer_part": "private-layer-part",
            "layer_object_path": "private-layer-object",
            "layer_type": "CIMGroupLayer_PRIVATE_IDENTIFIER",
            "layer_depth": 0,
        }]
    })

    assert summary["group_layer_type_counts"] == {"OtherGroupLayerType": 1}
    assert summary["group_child_count_histogram"] == {"0": 1}
    assert "PRIVATE_IDENTIFIER" not in str(summary)
    assert "private-map-part" not in str(summary)
    assert "private-layer-part" not in str(summary)


def test_graph_resolves_nested_group_layers_and_map_standalone_tables(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "data.gdb").mkdir()
    aprx = package / "project.aprx"
    with zipfile.ZipFile(aprx, "w") as archive:
        archive.writestr(
            "GISProject.json",
            '{"type":"CIMGISProject","items":["CIMPATH=maps/main.json"]}',
        )
        archive.writestr(
            "maps/main.json",
            '{"type":"CIMMap","name":"PRIVATE_MAP",'
            '"layers":["CIMPATH=layers/group.json","CIMPATH=layers/subtypes.json"],'
            '"standaloneTables":["CIMPATH=tables/inspections.json"]}',
        )
        archive.writestr(
            "layers/group.json",
            '{"type":"CIMGroupLayer","name":"PRIVATE_GROUP",'
            '"groupLayerDefinition":{"layers":['
            '"CIMPATH=layers/roads.json","CIMPATH=layers/parcels.json"]}}',
        )
        archive.writestr(
            "layers/subtypes.json",
            '{"type":"CIMSubtypeGroupLayer","name":"PRIVATE_SUBTYPES",'
            '"subtypeGroupLayerDefinition":{"subtypeLayers":['
            '"CIMPATH=layers/addresses.json"]}}',
        )
        for layer_name, dataset in [
            ("PRIVATE_ROADS", "Roads"),
            ("PRIVATE_PARCELS", "Parcels"),
            ("PRIVATE_ADDRESSES", "Addresses"),
        ]:
            archive.writestr(
                f"layers/{dataset.lower()}.json",
                '{"type":"CIMFeatureLayer","name":"' + layer_name + '",'
                '"featureTable":{"type":"CIMFeatureTable","dataConnection":{'
                '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
                '"workspaceConnectionString":"DATABASE=./data.gdb",'
                '"dataset":"' + dataset + '","datasetType":"esriDTFeatureClass"}}}',
            )
        archive.writestr(
            "tables/inspections.json",
            '{"type":"CIMStandaloneTable","name":"PRIVATE_TABLE",'
            '"dataConnection":{"type":"CIMStandardDataConnection",'
            '"workspaceFactory":"FileGDB",'
            '"workspaceConnectionString":"DATABASE=./data.gdb",'
            '"dataset":"Inspections","datasetType":"esriDTTable"}}',
        )

    graph = analyze_aprx_graph(aprx, package_root=package)
    summary = summarize_aprx_graph(graph)

    assert summary["map_layer_reference_count"] == 5
    assert summary["map_layer_resolved_reference_count"] == 5
    assert summary["map_layer_nested_reference_count"] == 3
    assert summary["map_layer_unresolved_reference_count"] == 0
    assert summary["group_layer_instance_count"] == 2
    assert summary["group_layers_with_multiple_children_count"] == 1
    assert summary["max_group_layer_child_count"] == 2
    assert summary["group_child_count_histogram"] == {"1": 1, "2": 1}
    assert summary["group_layer_type_counts"] == {
        "CIMGroupLayer": 1,
        "CIMSubtypeGroupLayer": 1,
    }
    assert summary["map_table_reference_count"] == 1
    assert summary["map_table_resolved_reference_count"] == 1
    assert summary["map_table_unresolved_reference_count"] == 0
    assert len(graph["data_sources"]) == 4

    by_name = {
        item["layer_name"]: item for item in graph["map_layer_references"]
    }
    assert by_name["PRIVATE_GROUP"]["layer_order_path"] == [0]
    assert by_name["PRIVATE_ROADS"]["layer_order_path"] == [0, 0]
    assert by_name["PRIVATE_PARCELS"]["layer_order_path"] == [0, 1]
    assert by_name["PRIVATE_SUBTYPES"]["layer_order_path"] == [1]
    assert by_name["PRIVATE_ADDRESSES"]["layer_order_path"] == [1, 0]
    assert by_name["PRIVATE_ROADS"]["parent_layer_object_path"] is not None
    assert by_name["PRIVATE_ADDRESSES"]["parent_layer_object_path"] is not None

    table = graph["map_table_references"][0]
    assert table["table_name"] == "PRIVATE_TABLE"
    assert table["data_source_indexes"] == [3]
    assert "PRIVATE_MAP" not in str(summary)
    assert "PRIVATE_GROUP" not in str(summary)
    assert "PRIVATE_TABLE" not in str(summary)
    assert "Inspections" not in str(summary)
    assert "data.gdb" not in str(summary)
