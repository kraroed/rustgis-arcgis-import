import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import py7zr

from arcgis_import import package_import


class PackageInspectionTests(unittest.TestCase):
    def test_inspection_materializes_aprx_and_workspace_placeholders_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "project.aprx"
            project.write_bytes(b"SQLite format 3\x00" + b"0" * 32)
            component = root / "component.freelist"
            component.write_bytes(b"FileGDB component data")
            package = root / "sample.ppkx"

            with py7zr.SevenZipFile(package, mode="w") as archive:
                archive.write(project, arcname="p20/project.aprx")
                archive.write(
                    component,
                    arcname="commondata/sample.gdb/a00000001.freelist",
                )

            package_report = package_import.inspect_package(package)
            observed = {}

            def inspect_materialized_workspace(extracted_root):
                extracted_root = Path(extracted_root)
                projects = list(extracted_root.rglob("*.aprx"))
                workspaces = [
                    path for path in extracted_root.rglob("*.gdb") if path.is_dir()
                ]
                components = list(extracted_root.rglob("*.freelist"))
                self.assertEqual(len(projects), 1)
                self.assertEqual(len(workspaces), 1)
                self.assertEqual(components, [])
                self.assertEqual(list(workspaces[0].rglob("*")), [])
                observed["project_count"] = len(projects)
                observed["workspace_count"] = len(workspaces)
                return {
                    "status": "inspected",
                    "project_count": 1,
                    "readable_project_count": 1,
                    "unsupported_project_count": 0,
                    "limitations": [],
                }

            with patch.object(
                package_import,
                "inspect_extracted_aprx",
                side_effect=inspect_materialized_workspace,
            ), patch.object(
                package_import,
                "extract_package",
                side_effect=AssertionError("Inspection must not fully extract the package."),
            ):
                result = package_import.inspect_package_aprx(package, package_report)

            self.assertEqual(observed, {"project_count": 1, "workspace_count": 1})
            self.assertEqual(result["materialized_project_count"], 1)
            self.assertEqual(result["workspace_placeholder_count"], 1)
            self.assertIn("FileGDB component data is not extracted or read", result["limitations"][-1])

    def test_inspects_private_ppkx_fixtures_without_full_extraction(self):
        fixture_dir = os.environ.get("RUSTGIS_FIXTURE_DIR")
        if not fixture_dir:
            self.skipTest(
                "Private fixture checkout unavailable; real PPKX inspection not tested."
            )

        packages = sorted(Path(fixture_dir).glob("*.ppkx"))
        self.assertGreater(
            len(packages), 0,
            "Private fixture repository contains no PPKX fixtures; details withheld.",
        )

        for index, package in enumerate(packages, start=1):
            package_report = None
            report = None
            failure_type = None
            try:
                package_report = package_import.inspect_package(package)
                with patch.object(
                    package_import,
                    "extract_package",
                    side_effect=AssertionError("Inspection must not fully extract the package."),
                ):
                    report = package_import.inspect_package_aprx(package, package_report)
            except Exception as exc:
                failure_type = type(exc).__name__
            if failure_type:
                self.fail(
                    f"Private PPKX fixture {index} inspection failed ({failure_type}); "
                    "archive member details withheld."
                )

            self.assertEqual(package_report["inspection_summary"]["archive_format"], "7-Zip")
            self.assertGreater(len(package_report["project_definitions"]), 0)
            self.assertGreater(report["readable_project_count"], 0)
            self.assertGreater(report["aprx_graph"]["project_count"], 0)
            self.assertGreater(report["materialized_project_count"], 0)
            self.assertFalse(report["privacy"]["paths_included"])
            self.assertFalse(report["privacy"]["project_names_included"])
            graph_summary = report["aprx_graph"]
            plan_summary = report["aprx_import_plan"]
            for privacy_field in (
                "project_names_included",
                "item_names_included",
                "member_paths_included",
                "workspace_paths_included",
                "connection_strings_included",
                "dataset_names_included",
                "raw_cim_included",
            ):
                self.assertFalse(graph_summary["privacy"][privacy_field])
            self.assertFalse(plan_summary["privacy"]["names_included"])
            self.assertFalse(plan_summary["privacy"]["paths_included"])
            self.assertFalse(plan_summary["privacy"]["connection_strings_included"])
            self.assertFalse(plan_summary["privacy"]["raw_cim_included"])

            # CI output is intentionally restricted to fixed aggregate fields.
            # Never print package names, member paths, project/item names, or CIM.
            aggregate = {
                "fixture_index": index,
                "project_count": graph_summary["project_count"],
                "map_count": plan_summary["total_map_count"],
                "layer_tree_node_count": plan_summary["total_layer_tree_node_count"],
                "group_layer_count": plan_summary["total_group_layer_count"],
                "nested_map_layer_reference_count": graph_summary["total_map_layer_nested_reference_count"],
                "group_child_reference_count": graph_summary["total_group_child_reference_count"],
                "group_layers_with_multiple_children_count": graph_summary["total_group_layers_with_multiple_children_count"],
                "max_group_layer_child_count": graph_summary["max_group_layer_child_count"],
                "group_child_count_histogram": graph_summary["group_child_count_histogram"],
                "group_layer_type_counts": graph_summary["group_layer_type_counts"],
                "resolved_map_layer_reference_count": graph_summary["total_map_layer_resolved_reference_count"],
                "unresolved_map_layer_reference_count": graph_summary["total_map_layer_unresolved_reference_count"],
                "aggregate_only": True,
            }
            self.assertGreater(aggregate["project_count"], 0)
            self.assertGreaterEqual(aggregate["group_layer_count"], 0)
            self.assertGreaterEqual(aggregate["nested_map_layer_reference_count"], 0)
            self.assertEqual(
                sum(graph_summary["group_layer_type_counts"].values()),
                plan_summary["total_group_layer_count"],
            )
            self.assertEqual(
                sum(int(key) * count for key, count in graph_summary["group_child_count_histogram"].items()),
                graph_summary["total_group_child_reference_count"],
            )
            print("SANITIZED_PRIVATE_FIXTURE_SUMMARY " + json.dumps(aggregate, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
