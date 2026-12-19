from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from aprx_import_plan import build_aprx_import_plan, summarize_aprx_import_plan


def _source(owner_type, dataset, dataset_type, *, workspace_status="inside_package", feature_dataset=None):
    return {
        "owner_part": f"parts/{dataset}.json",
        "owner_object_path": "$",
        "owner_type": owner_type,
        "owner_name": dataset,
        "connection_type": "CIMStandardDataConnection",
        "workspace_factory": "FileGDB",
        "dataset_type": dataset_type,
        "dataset": dataset,
        "feature_dataset": feature_dataset,
        "workspace_status": workspace_status,
        "resolved_workspace_relative": "data.gdb" if workspace_status == "inside_package" else None,
    }


def _graph():
    return {
        "reachable_parts": [
            "Project.json", "Maps/Main.json", "Layers/Group.json",
            "Layers/Roads.json", "Tables/Inspections.json",
        ],
        "nodes": [
            {"type": "CIMProject", "part_path": "Project.json", "object_path": "$", "name": None},
            {"type": "CIMMap", "part_path": "Maps/Main.json", "object_path": "$", "name": "PRIVATE_MAP_NAME"},
            {"type": "CIMGroupLayer", "part_path": "Layers/Group.json", "object_path": "$", "name": "PRIVATE_GROUP_NAME", "_object": {"visibility": True, "transparency": 10}},
            {"type": "CIMFeatureLayer", "part_path": "Layers/Roads.json", "object_path": "$", "name": "PRIVATE_LAYER_NAME", "_object": {"visibility": False, "transparency": 25, "minscale": 1000, "maxscale": 50000}},
            {"type": "CIMStandaloneTable", "part_path": "Tables/Inspections.json", "object_path": "$", "name": "PRIVATE_TABLE_NAME", "_object": {}},
        ],
        "edges": [
            {"source_part": "Project.json", "source_object_path": "$/mapdefinitions/0", "target_part": "Maps/Main.json", "status": "cim_part"},
        ],
        "data_sources": [
            _source("CIMFeatureLayer", "Roads", "esriDTFeatureClass"),
            _source("CIMStandaloneTable", "Inspections", "esriDTTable"),
        ],
        "map_layer_references": [
            {
                "map_part": "Maps/Main.json", "map_object_path": "$", "map_name": "PRIVATE_MAP_NAME", "map_reachable": True,
                "layer_order": 0, "layer_order_path": [0], "layer_depth": 0,
                "parent_layer_part": None, "parent_layer_object_path": None,
                "layer_part": "Layers/Group.json", "layer_object_path": "$",
                "layer_type": "CIMGroupLayer", "layer_name": "PRIVATE_GROUP_NAME",
                "reference_status": "resolved", "candidate_layer_object_count": 1, "data_source_indexes": [],
            },
            {
                "map_part": "Maps/Main.json", "map_object_path": "$", "map_name": "PRIVATE_MAP_NAME", "map_reachable": True,
                "layer_order": 0, "layer_order_path": [0, 0], "layer_depth": 1,
                "parent_layer_part": "Layers/Group.json", "parent_layer_object_path": "$",
                "layer_part": "Layers/Roads.json", "layer_object_path": "$",
                "layer_type": "CIMFeatureLayer", "layer_name": "PRIVATE_LAYER_NAME",
                "reference_status": "resolved", "candidate_layer_object_count": 1, "data_source_indexes": [0],
            },
        ],
        "map_table_references": [
            {
                "map_part": "Maps/Main.json", "map_object_path": "$", "map_name": "PRIVATE_MAP_NAME", "map_reachable": True,
                "table_order": 0, "table_part": "Tables/Inspections.json", "table_object_path": "$",
                "table_name": "PRIVATE_TABLE_NAME", "reference_status": "resolved", "candidate_table_object_count": 1,
                "data_source_indexes": [1],
            },
        ],
    }


def test_import_plan_preserves_map_group_order_and_eligible_sources():
    plan = build_aprx_import_plan(_graph())
    summary = summarize_aprx_import_plan(plan)

    assert len(plan["maps"]) == 1
    map_plan = plan["maps"][0]
    assert map_plan["map_order"] == 0
    assert [item["order_path"] for item in map_plan["layers"]] == [[0], [0, 0]]
    assert map_plan["layers"][0]["load_status"] == "group"
    assert map_plan["layers"][1]["load_status"] == "eligible"
    assert map_plan["layers"][1]["properties"] == {
        "visibility": False, "transparency": 25, "minscale": 1000, "maxscale": 50000,
    }
    assert len(plan["project_tables"]) == 1
    assert plan["project_tables"][0]["load_status"] == "eligible"
    assert summary["map_count"] == 1
    assert summary["group_layer_count"] == 1
    assert summary["eligible_feature_layer_count"] == 1
    assert summary["eligible_standalone_table_count"] == 1


def test_import_plan_requires_catalog_check_for_feature_dataset_and_skips_external_workspace():
    graph = _graph()
    graph["data_sources"][0]["feature_dataset"] = "Hydro"
    graph["data_sources"][1]["workspace_status"] = "external"
    graph["data_sources"][1]["resolved_workspace_relative"] = None

    plan = build_aprx_import_plan(graph)
    summary = summarize_aprx_import_plan(plan)

    assert plan["maps"][0]["layers"][1]["load_status"] == "catalog_verification_required"
    assert plan["project_tables"][0]["load_status"] == "workspace_not_inside_package"
    assert summary["eligible_feature_layer_count"] == 0
    assert summary["catalog_verification_required_layer_count"] == 1
    assert summary["eligible_standalone_table_count"] == 0
    assert summary["unsupported_or_unverified_layer_count"] == 0
    assert summary["unsupported_or_unverified_standalone_table_count"] == 1


def test_import_plan_ignores_unreachable_map_and_includes_empty_reachable_map():
    graph = _graph()
    graph["nodes"].append({
        "type": "CIMMap", "part_path": "Maps/Empty.json", "object_path": "$",
        "name": "EMPTY_MAP",
    })
    graph["nodes"].append({
        "type": "CIMMap", "part_path": "Maps/Orphan.json", "object_path": "$",
        "name": "ORPHAN_MAP",
    })
    graph["reachable_parts"].append("Maps/Empty.json")

    plan = build_aprx_import_plan(graph)

    assert [item["name"] for item in plan["maps"]] == ["PRIVATE_MAP_NAME", "EMPTY_MAP"] or [
        item["name"] for item in plan["maps"]
    ] == ["EMPTY_MAP", "PRIVATE_MAP_NAME"]
    assert all(item["name"] != "ORPHAN_MAP" for item in plan["maps"])


def test_import_plan_summary_does_not_expose_names_or_paths():
    summary = summarize_aprx_import_plan(build_aprx_import_plan(_graph()))
    serialized = str(summary)
    for private_value in (
        "PRIVATE_MAP_NAME", "PRIVATE_GROUP_NAME", "PRIVATE_LAYER_NAME",
        "PRIVATE_TABLE_NAME", "data.gdb", "Roads", "Inspections",
    ):
        assert private_value not in serialized
    assert summary["privacy"] == {
        "names_included": False,
        "paths_included": False,
        "connection_strings_included": False,
        "raw_cim_included": False,
    }


def test_import_plan_deduplicates_identical_project_table_sources_across_maps():
    graph = _graph()
    graph["nodes"].append({
        "type": "CIMMap", "part_path": "Maps/Second.json", "object_path": "$",
        "name": "SECOND_MAP",
    })
    graph["reachable_parts"].append("Maps/Second.json")
    duplicate_source = dict(graph["data_sources"][1])
    duplicate_source["owner_part"] = "Tables/InspectionsCopy.json"
    duplicate_source["owner_object_path"] = "$/table"
    graph["data_sources"].append(duplicate_source)
    graph["map_table_references"].append({
        "map_part": "Maps/Second.json", "map_object_path": "$",
        "map_name": "SECOND_MAP", "map_reachable": True, "table_order": 0,
        "table_part": "Tables/InspectionsCopy.json", "table_object_path": "$/table",
        "table_name": "PRIVATE_TABLE_COPY", "reference_status": "resolved",
        "candidate_table_object_count": 1, "data_source_indexes": [2],
    })

    plan = build_aprx_import_plan(graph)

    assert len(plan["maps"]) == 2
    assert sum(len(item["tables"]) for item in plan["maps"]) == 2
    assert len(plan["project_tables"]) == 1


def test_import_plan_rejects_unsupported_dataset_type_before_feature_dataset_catalog_check():
    graph = _graph()
    graph["data_sources"][0]["dataset_type"] = "esriDTUtilityNetwork"
    graph["data_sources"][0]["feature_dataset"] = "Hydro"

    plan = build_aprx_import_plan(graph)

    assert plan["maps"][0]["layers"][1]["load_status"] == "unsupported_dataset_type"
