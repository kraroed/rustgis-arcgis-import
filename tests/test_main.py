import json
import tempfile
from io import BytesIO
import zipfile
import unittest

import py7zr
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
        self.assertEqual(report["formats"][".ppkx"]["status"], "resource_and_aprx_structure_inspection")


    def test_preview_aprx_import_plan_is_read_only_and_aggregate_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "extracted"
            root.mkdir()
            (root / "data.gdb").mkdir()
            aprx_path = root / "project.aprx"
            with zipfile.ZipFile(aprx_path, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMProject","mapDefinitions":["CIMPATH=map/main.json"]}',
                )
                aprx.writestr(
                    "map/main.json",
                    '{"type":"CIMMap","name":"PRIVATE_MAP","layers":["CIMPATH=layers/roads.json"]}',
                )
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","name":"PRIVATE_ROADS","featureTable":{'
                    '"dataConnection":{"type":"CIMStandardDataConnection",'
                    '"workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./data.gdb",'
                    '"dataset":"Roads","datasetType":"esriDTFeatureClass"}}}',
                )
            request = Request({
                "kind": "command",
                "id": "preview-aprx-import-plan",
                "params": {"folder": str(root), "workspace_offset": 0},
            })
            with (
                patch.object(main.host, "progress"),
                patch.object(main.host, "log"),
                patch.object(main.host, "run", return_value={"layers": ["Roads"], "leftOut": 0}) as run,
            ):
                result = main.handle(request)

            report = json.loads(result["report"])
            preview = report["import_plan_preview"]
            self.assertEqual(preview["status"], "ready")
            self.assertEqual(preview["strategy"], "append_only")
            self.assertFalse(preview["execution_available"])
            self.assertFalse(preview["active_project_modified"])
            self.assertEqual(preview["counts"]["maps_ready"], 1)
            self.assertEqual(preview["counts"]["layers_add_layer"], 1)
            self.assertEqual(
                preview["ordering_assumptions"]["nested_group_array"],
                "not_applicable",
            )
            self.assertNotIn("PRIVATE_MAP", result["report"])
            self.assertNotIn("PRIVATE_ROADS", result["report"])
            self.assertNotIn("data.gdb", result["report"])
            run.assert_called_once()


    def test_preview_marks_nested_group_order_as_unverified(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "extracted"
            root.mkdir()
            (root / "data.gdb").mkdir()
            aprx_path = root / "project.aprx"
            with zipfile.ZipFile(aprx_path, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMProject","mapDefinitions":["CIMPATH=map/main.json"]}',
                )
                aprx.writestr(
                    "map/main.json",
                    '{"type":"CIMMap","name":"PRIVATE_MAP",'
                    '"layers":["CIMPATH=layers/group.json"]}',
                )
                aprx.writestr(
                    "layers/group.json",
                    '{"type":"CIMGroupLayer","name":"PRIVATE_GROUP",'
                    '"groupLayerDefinition":{"layers":["CIMPATH=layers/roads.json"]}}',
                )
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","name":"PRIVATE_ROADS","featureTable":{'
                    '"dataConnection":{"type":"CIMStandardDataConnection",'
                    '"workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./data.gdb",'
                    '"dataset":"Roads","datasetType":"esriDTFeatureClass"}}}',
                )
            request = Request({
                "kind": "command",
                "id": "preview-aprx-import-plan",
                "params": {"folder": str(root), "workspace_offset": 0},
            })
            with (
                patch.object(main.host, "progress"),
                patch.object(main.host, "log"),
                patch.object(main.host, "run", return_value={"layers": ["Roads"], "leftOut": 0}),
            ):
                result = main.handle(request)

            preview = json.loads(result["report"])["import_plan_preview"]
            ordering = preview["ordering_assumptions"]
            self.assertEqual(preview["status"], "ready")
            self.assertEqual(ordering["group_layer_count"], 1)
            self.assertEqual(ordering["map_layer_array"], "serialized_order_preserved")
            self.assertEqual(ordering["map_layer_array_visual_direction"], "unverified")
            self.assertEqual(ordering["nested_group_array"], "unverified")
            self.assertEqual(
                ordering["nested_group_array_provisional_interpretation"],
                "bottom_to_top",
            )
            self.assertTrue(any(
                "CIMMap.layers serialized order is preserved" in item
                and "visual direction is not universally verified" in item
                for item in preview["limitations"]
            ))
            self.assertTrue(any(
                "Nested CIMGroupLayer child-array direction" in item
                and "fidelity is unverified" in item
                for item in preview["limitations"]
            ))
            self.assertNotIn("PRIVATE_MAP", result["report"])
            self.assertNotIn("PRIVATE_GROUP", result["report"])
            self.assertNotIn("PRIVATE_ROADS", result["report"])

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
            self.assertEqual(report["aprx_inspection"]["status"], "partial")
            self.assertEqual(report["aprx_inspection"]["unsupported_project_count"], 1)
            self.assertTrue((destination / "p20" / "project.aprx").is_file())
            saved_report = json.loads(Path(report["report_path"]).read_text(encoding="utf-8"))
            self.assertFalse(saved_report["project_reconstructed"])


    def test_inspect_7z_package_passes_through_unified_entry_point(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "roads.shp"
            source.write_bytes(b"synthetic shapefile")
            package = root / "sample-7z.ppkx"
            with py7zr.SevenZipFile(package, mode="w") as archive:
                archive.write(source, arcname="commondata/roads.shp")

            request = Request({
                "kind": "tool",
                "id": "inspect-ppkx",
                "params": {"package": str(package)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            report = json.loads(result["report"])
            self.assertEqual(report["inspection_summary"]["archive_format"], "7-Zip")
            self.assertEqual(report["aprx_inspection"]["status"], "no_aprx_found")
            self.assertEqual(report["entry_count"], 1)
            self.assertEqual(report["files"][0]["path"], "commondata/roads.shp")



    def test_inspect_ppkx_includes_license_free_aprx_structure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMProject","mapDefinitions":[{"type":"CIMMap",'
                    '"layers":["CIMPATH=Map/Layer.json"],'
                    '"thumbnailImagePath":"CIMPATH=Thumbnails/preview.dat"}]}',
                )
                aprx.writestr(
                    "Map/Layer.json",
                    '{"type":"CIMFeatureLayer","name":"PRIVATE_LAYER_NAME"}',
                )
                aprx.writestr("Thumbnails/preview.dat", b"synthetic preview")
            package = root / "sample.ppkx"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("p30/project.aprx", aprx_bytes.getvalue())

            request = Request({
                "kind": "tool",
                "id": "inspect-ppkx",
                "params": {"package": str(package)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            report = json.loads(result["report"])
            summary = report["aprx_inspection"]
            self.assertEqual(summary["status"], "inspected")
            self.assertEqual(summary["project_count"], 1)
            self.assertEqual(summary["readable_project_count"], 1)
            self.assertEqual(summary["total_archive_member_count"], 3)
            self.assertEqual(summary["total_map_count"], 1)
            self.assertEqual(summary["total_layer_object_count"], 1)
            self.assertEqual(summary["total_resolved_cimpath_reference_count"], 2)
            self.assertEqual(summary["total_cimpath_cim_part_reference_count"], 1)
            self.assertEqual(summary["total_cimpath_package_resource_reference_count"], 1)
            self.assertEqual(summary["total_missing_cimpath_reference_count"], 0)
            self.assertEqual(summary["total_invalid_cimpath_reference_count"], 0)
            self.assertEqual(summary["total_unresolved_cimpath_reference_count"], 0)
            self.assertNotIn("PRIVATE_LAYER_NAME", result["report"])


    def test_inspect_ppkx_marks_unresolved_cimpath_as_partial(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMProject","layers":["CIMPATH=Missing/Layer.json"]}',
                )
            package = root / "partial.ppkx"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("p30/project.aprx", aprx_bytes.getvalue())

            request = Request({
                "kind": "tool",
                "id": "inspect-ppkx",
                "params": {"package": str(package)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            summary = json.loads(result["report"])["aprx_inspection"]
            self.assertEqual(summary["status"], "partial")
            self.assertEqual(summary["total_unresolved_cimpath_reference_count"], 1)

    def test_inspect_zip_package_remains_supported_by_unified_entry_point(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "sample-zip.ppkx"
            import zipfile
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("commondata/roads.shp", b"synthetic shapefile")

            request = Request({
                "kind": "tool",
                "id": "inspect-ppkx",
                "params": {"package": str(package)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            report = json.loads(result["report"])
            self.assertEqual(report["inspection_summary"]["archive_format"], "ZIP")
            self.assertEqual(report["entry_count"], 1)
            self.assertEqual(report["files"][0]["path"], "commondata/roads.shp")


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


    def test_inspect_ppkx_includes_aprx_object_graph_and_filegdb_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}',
                )
                aprx.writestr(
                    "map/main.json",
                    '{"type":"CIMMap","layers":["CIMPATH=layers/roads.json"]}',
                )
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","name":"PRIVATE_ROADS","featureTable":{'
                    '"type":"CIMFeatureTable","dataConnection":{'
                    '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./commondata/data.gdb",'
                    '"dataset":"PRIVATE_ROADS","datasetType":"esriDTFeatureClass"}}}',
                )
            package = root / "graph.ppkx"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("p30/project.aprx", aprx_bytes.getvalue())
                archive.writestr("commondata/data.gdb/a00000001.gdbtable", b"synthetic")
            request = Request({
                "kind": "tool",
                "id": "inspect-ppkx",
                "params": {"package": str(package)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            report = json.loads(result["report"])
            summary = report["aprx_inspection"]
            graph = summary["aprx_graph"]
            self.assertEqual(summary["status"], "inspected")
            self.assertEqual(graph["project_count"], 1)
            self.assertTrue(graph["all_projects_analyzed"])
            self.assertEqual(graph["total_project_object_count"], 1)
            self.assertEqual(graph["total_map_object_count"], 1)
            self.assertEqual(graph["total_layer_object_count"], 1)
            self.assertEqual(graph["total_cimpath_cim_part_edge_count"], 2)
            self.assertEqual(graph["total_data_connection_count"], 1)
            self.assertEqual(graph["workspace_resolution_counts"], {"inside_package": 1})
            aprx_summary_text = json.dumps(summary)
            self.assertNotIn("PRIVATE_ROADS", aprx_summary_text)
            self.assertNotIn("data.gdb", aprx_summary_text)
            self.assertFalse(graph["privacy"]["member_paths_included"])
            self.assertFalse(graph["privacy"]["dataset_names_included"])


    def test_inspect_ppkx_reports_nested_map_layers_and_standalone_tables(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMGISProject","items":["CIMPATH=maps/main.json"]}',
                )
                aprx.writestr(
                    "maps/main.json",
                    '{"type":"CIMMap","name":"PRIVATE_MAP",'
                    '"layers":["CIMPATH=layers/group.json"],'
                    '"standaloneTables":["CIMPATH=tables/inspections.json"]}',
                )
                aprx.writestr(
                    "layers/group.json",
                    '{"type":"CIMGroupLayer","name":"PRIVATE_GROUP",'
                    '"groupLayerDefinition":{"layers":["CIMPATH=layers/roads.json"]}}',
                )
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","name":"PRIVATE_ROADS","featureTable":{'
                    '"type":"CIMFeatureTable","dataConnection":{'
                    '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./commondata/data.gdb",'
                    '"dataset":"PRIVATE_ROADS","datasetType":"esriDTFeatureClass"}}}',
                )
                aprx.writestr(
                    "tables/inspections.json",
                    '{"type":"CIMStandaloneTable","name":"PRIVATE_TABLE",'
                    '"dataConnection":{"type":"CIMStandardDataConnection",'
                    '"workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./commondata/data.gdb",'
                    '"dataset":"PRIVATE_INSPECTIONS","datasetType":"esriDTTable"}}',
                )
            package = root / "nested-graph.ppkx"
            with zipfile.ZipFile(package, "w") as archive:
                archive.writestr("p30/project.aprx", aprx_bytes.getvalue())
                archive.writestr("commondata/data.gdb/a00000001.gdbtable", b"synthetic")
            request = Request({
                "kind": "tool",
                "id": "inspect-ppkx",
                "params": {"package": str(package)},
            })
            with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                result = main.handle(request)

            summary = json.loads(result["report"])["aprx_inspection"]
            graph = summary["aprx_graph"]
            self.assertEqual(graph["total_map_layer_reference_count"], 2)
            self.assertEqual(graph["total_top_level_map_layer_reference_count"], 1)
            self.assertEqual(graph["total_map_layer_nested_reference_count"], 1)
            self.assertEqual(graph["total_map_layer_resolved_reference_count"], 2)
            self.assertEqual(graph["map_layer_reference_status_counts"], {"resolved": 2})
            self.assertEqual(graph["total_map_table_reference_count"], 1)
            self.assertEqual(graph["total_reachable_map_table_reference_count"], 1)
            self.assertEqual(graph["total_reachable_map_table_resolved_reference_count"], 1)
            self.assertEqual(graph["total_map_table_resolved_reference_count"], 1)
            self.assertEqual(graph["total_map_table_unresolved_reference_count"], 0)
            self.assertEqual(graph["map_table_reference_status_counts"], {"resolved": 1})
            self.assertEqual(graph["total_data_connection_count"], 2)
            self.assertEqual(graph["workspace_resolution_counts"], {"inside_package": 2})
            plan = summary["aprx_import_plan"]
            self.assertEqual(plan["status"], "ready")
            self.assertEqual(plan["total_map_count"], 1)
            self.assertEqual(plan["total_layer_tree_node_count"], 2)
            self.assertEqual(plan["total_group_layer_count"], 1)
            self.assertEqual(plan["total_eligible_feature_layer_count"], 1)
            self.assertEqual(plan["total_project_standalone_table_count"], 1)
            self.assertEqual(plan["total_eligible_standalone_table_count"], 1)
            self.assertEqual(plan["total_unsupported_or_unverified_layer_count"], 0)
            summary_text = json.dumps(summary)
            for private_value in ("PRIVATE_MAP", "PRIVATE_GROUP", "PRIVATE_ROADS", "PRIVATE_TABLE", "PRIVATE_INSPECTIONS", "data.gdb"):
                self.assertNotIn(private_value, summary_text)

    def test_verify_extracted_data_uses_native_filegdb_catalog_without_leaking_names(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "commondata" / "data.gdb").mkdir(parents=True)
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr("GISProject.json", '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}')
                aprx.writestr("map/main.json", '{"type":"CIMMap","layers":["CIMPATH=layers/roads.json"]}')
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","name":"PRIVATE_ROADS","featureTable":{'
                    '"type":"CIMFeatureTable","dataConnection":{'
                    '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./commondata/data.gdb",'
                    '"dataset":"PRIVATE_ROADS","datasetType":"esriDTFeatureClass"}}}',
                )
            (root / "project.aprx").write_bytes(aprx_bytes.getvalue())
            request = Request({
                "kind": "command",
                "id": "verify-extracted-data",
                "params": {"folder": str(root)},
            })
            with patch.object(main.host, "run", return_value={"count": 1, "layers": ["PRIVATE_ROADS"]}) as native_list:
                with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                    result = main.handle(request)

            report = json.loads(result["report"])
            self.assertEqual(report["status"], "verified")
            self.assertEqual(report["filegdb_workspace_count"], 1)
            self.assertEqual(report["workspace_catalog_read_count"], 1)
            self.assertEqual(report["dataset_reference_count"], 1)
            self.assertEqual(report["dataset_found_count"], 1)
            self.assertEqual(report["dataset_not_found_count"], 0)
            self.assertEqual(native_list.call_args.args[0], "info.fileLayers")
            self.assertNotIn("PRIVATE_ROADS", result["report"])
            self.assertNotIn("data.gdb", result["report"])

    def test_verify_extracted_data_reports_missing_dataset_without_guessing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data.gdb").mkdir()
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr("GISProject.json", '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}')
                aprx.writestr("map/main.json", '{"type":"CIMMap","layers":["CIMPATH=layers/roads.json"]}')
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","featureTable":{'
                    '"type":"CIMFeatureTable","dataConnection":{'
                    '"type":"CIMStandardDataConnection","workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./data.gdb",'
                    '"dataset":"MISSING_ROAD_DATA","datasetType":"esriDTFeatureClass"}}}',
                )
            (root / "project.aprx").write_bytes(aprx_bytes.getvalue())
            request = Request({
                "kind": "command",
                "id": "verify-extracted-data",
                "params": {"folder": str(root)},
            })
            with patch.object(main.host, "run", return_value={"count": 1, "layers": ["OTHER_DATASET"]}):
                with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                    result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(report["status"], "partial")
            self.assertEqual(report["dataset_not_found_count"], 1)
            self.assertEqual(report["dataset_found_count"], 0)
            self.assertNotIn("MISSING_ROAD_DATA", result["report"])

    def test_verify_extracted_data_accepts_unique_bare_name_with_feature_dataset_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data.gdb").mkdir()
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr("GISProject.json", '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}')
                aprx.writestr("map/main.json", '{"type":"CIMMap","layers":["CIMPATH=layers/pipes.json"]}')
                aprx.writestr(
                    "layers/pipes.json",
                    '{"type":"CIMFeatureLayer","featureTable":{"type":"CIMFeatureTable","dataConnection":{'
                    '"type":"CIMFeatureDatasetDataConnection","workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./data.gdb","featureDataset":"NETWORK",'
                    '"dataset":"Pipes","datasetType":"esriDTFeatureClass"}}}',
                )
            (root / "project.aprx").write_bytes(aprx_bytes.getvalue())
            request = Request({"kind": "command", "id": "verify-extracted-data", "params": {"folder": str(root)}})
            with patch.object(main.host, "run", return_value={"count": 1, "layers": ["Pipes"]}):
                with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                    result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(report["status"], "verified")
            self.assertEqual(report["dataset_found_count"], 1)
            self.assertEqual(report["dataset_unverified_count"], 0)
            self.assertEqual(report["dataset_not_found_count"], 0)
            self.assertEqual(report["dataset_feature_dataset_unique_name_match_count"], 1)

    def test_verify_extracted_data_does_not_treat_qualified_only_name_as_native_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data.gdb").mkdir()
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr("GISProject.json", '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}')
                aprx.writestr("map/main.json", '{"type":"CIMMap","layers":["CIMPATH=layers/pipes.json"]}')
                aprx.writestr(
                    "layers/pipes.json",
                    '{"type":"CIMFeatureLayer","featureTable":{"type":"CIMFeatureTable","dataConnection":{'
                    '"type":"CIMFeatureDatasetDataConnection","workspaceFactory":"FileGDB",'
                    '"workspaceConnectionString":"DATABASE=./data.gdb","featureDataset":"NETWORK",'
                    '"dataset":"Pipes","datasetType":"esriDTFeatureClass"}}}',
                )
            (root / "project.aprx").write_bytes(aprx_bytes.getvalue())
            request = Request({"kind": "command", "id": "verify-extracted-data", "params": {"folder": str(root)}})
            with patch.object(main.host, "run", return_value={"count": 1, "layers": ["NETWORK/Pipes"]}):
                with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                    result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(report["status"], "partial")
            self.assertEqual(report["dataset_found_count"], 0)
            self.assertEqual(report["dataset_not_found_count"], 1)
            self.assertEqual(report["dataset_unverified_count"], 0)
    def test_verify_extracted_data_caps_workspace_catalog_calls(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sources = []
            for index in range(65):
                workspace = f"gdb_{index}.gdb"
                (root / workspace).mkdir()
                sources.append({
                    "workspace_factory": "FileGDB",
                    "workspace_status": "inside_package",
                    "resolved_workspace_relative": workspace,
                    "dataset": f"dataset_{index}",
                })
            (root / "project.aprx").write_bytes(b"mocked APRX")
            request = Request({"kind": "command", "id": "verify-extracted-data", "params": {"folder": str(root)}})
            with patch.object(main, "analyze_aprx_graph", return_value={"data_sources": sources}):
                with patch.object(main.host, "run", return_value={"count": 0, "layers": []}) as native_list:
                    with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                        result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(native_list.call_count, 64)
            self.assertEqual(report["filegdb_workspace_count"], 65)
            self.assertEqual(report["workspace_catalog_read_count"], 64)
            self.assertEqual(report["workspace_catalog_skipped_count"], 1)
            self.assertEqual(report["workspace_catalog_offset"], 0)
            self.assertEqual(report["workspace_catalog_remaining_count"], 1)
            self.assertEqual(report["workspace_catalog_next_offset"], 64)
            self.assertEqual(report["dataset_reference_count"], 65)
            self.assertEqual(report["dataset_reference_count_in_batch"], 64)
            self.assertEqual(report["dataset_reference_count_outside_batch"], 1)
            self.assertEqual(report["dataset_not_found_count"], 64)
            self.assertEqual(report["dataset_unverified_count"], 0)
            self.assertEqual(report["status"], "partial")

    def test_verify_extracted_data_checks_next_workspace_batch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sources = []
            for index in range(65):
                workspace = f"gdb_{index:03}.gdb"
                (root / workspace).mkdir()
                sources.append({
                    "workspace_factory": "FileGDB",
                    "workspace_status": "inside_package",
                    "resolved_workspace_relative": workspace,
                    "dataset": f"dataset_{index}",
                })
            (root / "project.aprx").write_bytes(b"mocked APRX")
            request = Request({
                "kind": "command",
                "id": "verify-extracted-data",
                "params": {"folder": str(root), "workspace_offset": 64},
            })
            with patch.object(main, "analyze_aprx_graph", return_value={"data_sources": sources}):
                with patch.object(main.host, "run", return_value={"count": 1, "layers": ["dataset_64"]}) as native_list:
                    with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                        result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(native_list.call_count, 1)
            self.assertEqual(report["workspace_catalog_offset"], 64)
            self.assertEqual(report["workspace_catalog_read_count"], 1)
            self.assertEqual(report["workspace_catalog_remaining_count"], 0)
            self.assertIsNone(report["workspace_catalog_next_offset"])
            self.assertEqual(report["dataset_found_count"], 1)
            self.assertEqual(report["dataset_reference_count_in_batch"], 1)
            self.assertEqual(report["dataset_reference_count_outside_batch"], 64)
            self.assertEqual(report["dataset_unverified_count"], 0)
            self.assertEqual(report["status"], "partial")

    def test_verify_extracted_data_rejects_invalid_workspace_batch_offsets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data.gdb").mkdir()
            (root / "project.aprx").write_bytes(b"mocked APRX")
            for invalid in (-1, 1.5, True, "not-a-number"):
                request = Request({
                    "kind": "command",
                    "id": "verify-extracted-data",
                    "params": {"folder": str(root), "workspace_offset": invalid},
                })
                with self.subTest(invalid=invalid):
                    with self.assertRaisesRegex(ValueError, "non-negative whole number"):
                        main.handle(request)


    def test_verify_extracted_data_does_not_trust_a_truncated_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data.gdb").mkdir()
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}',
                )
                aprx.writestr(
                    "map/main.json",
                    '{"type":"CIMMap","layers":["CIMPATH=layers/roads.json"]}',
                )
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","featureTable":{"type":"CIMFeatureTable",'
                    '"dataConnection":{"type":"CIMStandardDataConnection",'
                    '"workspaceFactory":"FileGDB","workspaceConnectionString":"DATABASE=./data.gdb",'
                    '"dataset":"Roads","datasetType":"esriDTFeatureClass"}}}',
                )
            (root / "project.aprx").write_bytes(aprx_bytes.getvalue())
            request = Request({
                "kind": "command",
                "id": "verify-extracted-data",
                "params": {"folder": str(root)},
            })
            with patch.object(main.host, "run", return_value={
                "count": 1, "layers": ["Roads"], "leftOut": 1
            }):
                with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                    result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(report["dataset_found_count"], 0)
            self.assertEqual(report["dataset_unverified_count"], 1)
            self.assertEqual(report["dataset_not_found_count"], 0)
            self.assertEqual(report["catalog_truncated_workspace_count"], 1)
            self.assertEqual(report["status"], "partial")


    def test_verify_extracted_data_reports_duplicate_dataset_names_as_ambiguous(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data.gdb").mkdir()
            aprx_bytes = BytesIO()
            with zipfile.ZipFile(aprx_bytes, "w") as aprx:
                aprx.writestr(
                    "GISProject.json",
                    '{"type":"CIMGISProject","mapDefinitions":["CIMPATH=map/main.json"]}',
                )
                aprx.writestr(
                    "map/main.json",
                    '{"type":"CIMMap","layers":["CIMPATH=layers/roads.json"]}',
                )
                aprx.writestr(
                    "layers/roads.json",
                    '{"type":"CIMFeatureLayer","featureTable":{"type":"CIMFeatureTable",'
                    '"dataConnection":{"type":"CIMFeatureDatasetDataConnection",'
                    '"workspaceFactory":"FileGDB","workspaceConnectionString":"DATABASE=./data.gdb",'
                    '"featureDataset":"NETWORK","dataset":"Roads","datasetType":"esriDTFeatureClass"}}}',
                )
            (root / "project.aprx").write_bytes(aprx_bytes.getvalue())
            request = Request({
                "kind": "command",
                "id": "verify-extracted-data",
                "params": {"folder": str(root)},
            })
            with patch.object(main.host, "run", return_value={
                "count": 2, "layers": ["Roads", "Roads"]
            }):
                with patch.object(main.host, "progress"), patch.object(main.host, "log"):
                    result = main.handle(request)
            report = json.loads(result["report"])
            self.assertEqual(report["dataset_found_count"], 0)
            self.assertEqual(report["dataset_ambiguous_count"], 1)
            self.assertEqual(report["dataset_unverified_count"], 1)
            self.assertEqual(report["dataset_not_found_count"], 0)
            self.assertEqual(report["status"], "partial")


if __name__ == "__main__":
    unittest.main()
