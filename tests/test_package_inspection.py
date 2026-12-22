import json
import os
import tempfile
import unittest
import zipfile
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

    def test_ordinary_group_layer_children_follow_serialized_array_order(self):
        # This compact, sanitized APRX representation preserves the structure
        # verified in a same-project Esri tutorial visual oracle: one ordinary
        # CIMGroupLayer with four ordered child references. It intentionally
        # excludes the source package's names, paths, data, and connection details.
        child_names = [
            "Synthetic top child",
            "Synthetic second child",
            "Synthetic third child",
            "Synthetic bottom child",
        ]
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "ordinary_group.aprx"
            group_path = "Layers/Group.json"
            child_paths = [f"Layers/Child_{index}.json" for index in range(4)]
            map_part = {
                "type": "CIMMap",
                "name": "Synthetic map",
                "layers": ["CIMPATH=Layers/Group.json"],
            }
            group_part = {
                "type": "CIMGroupLayer",
                "name": "Synthetic group",
                "layers": [f"CIMPATH={path}" for path in child_paths],
            }
            with zipfile.ZipFile(project, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("Map/Map.json", json.dumps(map_part))
                archive.writestr(group_path, json.dumps(group_part))
                for index, (path, name) in enumerate(zip(child_paths, child_names)):
                    archive.writestr(
                        path,
                        json.dumps({
                            "type": "CIMRasterLayer",
                            "name": name,
                        }),
                    )

            graph = package_import.analyze_aprx_graph(project)

        map_references = graph["map_layer_references"]
        group = next(
            item for item in map_references
            if item["layer_type"] == "CIMGroupLayer"
            and item["layer_name"] == "Synthetic group"
        )
        children = [
            item for item in map_references
            if item["map_part"] == group["map_part"]
            and item["map_object_path"] == group["map_object_path"]
            and item["parent_layer_part"] == group["layer_part"]
            and item["parent_layer_object_path"] == group["layer_object_path"]
        ]
        children.sort(key=lambda item: tuple(item["layer_order_path"]))
        self.assertEqual(
            [item["layer_name"] for item in children],
            child_names,
        )
        self.assertTrue(
            all(item["reference_status"] == "resolved" for item in children)
        )

    def test_utility_network_display_subtype_order_matches_esri_tutorial(self):
        fixture_dir = os.environ.get("RUSTGIS_FIXTURE_DIR")
        if not fixture_dir:
            self.skipTest("Optional subtype-group visual-oracle fixture is not present.")
        package = Path(fixture_dir) / "Utility_Network_Display.ppkx"
        if not package.is_file():
            self.skipTest("Optional subtype-group visual-oracle fixture is not present.")

        try:
            package_report = package_import.inspect_package(package)
            captured_graphs = []
            original_analyzer = package_import.analyze_aprx_graph

            def capture_graph(path, package_root=None):
                graph = original_analyzer(path, package_root=package_root)
                captured_graphs.append(graph)
                return graph

            with patch.object(
                package_import,
                "analyze_aprx_graph",
                side_effect=capture_graph,
            ), patch.object(
                package_import,
                "extract_package",
                side_effect=AssertionError("Full package extraction is prohibited."),
            ):
                report = package_import.inspect_package_aprx(package, package_report)
        except Exception as exc:
            self.fail(
                f"Optional subtype-group visual-oracle inspection failed "
                f"({type(exc).__name__}); fixture details withheld."
            )

        if report.get("readable_project_count", 0) < 1:
            self.fail("The visual-oracle project was not readable; fixture details withheld.")

        matches = []
        candidate_group_count = 0
        candidate_pair_count = 0
        for graph in captured_graphs:
            references = graph.get("map_layer_references", [])
            for group in references:
                if (
                    group.get("layer_type") != "CIMSubtypeGroupLayer"
                    or group.get("layer_name") != "Structure Line"
                ):
                    continue
                candidate_group_count += 1
                children = [
                    item for item in references
                    if item.get("map_part") == group.get("map_part")
                    and item.get("map_object_path") == group.get("map_object_path")
                    and item.get("parent_layer_part") == group.get("layer_part")
                    and item.get("parent_layer_object_path") == group.get("layer_object_path")
                ]
                if (
                    len(children) == 2
                    and {item.get("layer_name") for item in children}
                    == {"Unknown", "Pipe Casing"}
                ):
                    candidate_pair_count += 1
                    children.sort(key=lambda item: tuple(item.get("layer_order_path", [])))
                    matches.append(tuple(item.get("layer_name") for item in children))

        # A project package can contain multiple map instances of the same
        # documented group. Resolve the oracle by its ordered child signature,
        # not by requiring exactly one occurrence across all maps.
        ordered_signatures = set(matches)
        if not ordered_signatures:
            self.fail(
                "Could not resolve the documented subtype-group visual oracle "
                f"(candidate_groups={candidate_group_count}, "
                f"candidate_pairs={candidate_pair_count}); fixture details withheld."
            )
        if len(ordered_signatures) != 1:
            self.fail(
                "Documented subtype-group visual oracle has conflicting child orders "
                f"(candidate_groups={candidate_group_count}, "
                f"candidate_pairs={candidate_pair_count}, "
                f"distinct_orders={len(ordered_signatures)}); fixture details withheld."
            )
        if next(iter(ordered_signatures)) != ("Unknown", "Pipe Casing"):
            self.fail(
                "Serialized subtype-group child order differs from the published initial "
                "Contents-pane sequence; fixture details withheld."
            )

    def test_utility_network_display_map_root_order_matches_esri_tutorial(self):
        fixture_dir = os.environ.get("RUSTGIS_FIXTURE_DIR")
        if not fixture_dir:
            self.skipTest("Optional map-order visual-oracle fixture is not present.")
        package = Path(fixture_dir) / "Utility_Network_Display.ppkx"
        if not package.is_file():
            self.skipTest("Optional map-order visual-oracle fixture is not present.")

        try:
            package_report = package_import.inspect_package(package)
            captured_graphs = []
            original_analyzer = package_import.analyze_aprx_graph

            def capture_graph(path, package_root=None):
                graph = original_analyzer(path, package_root=package_root)
                captured_graphs.append(graph)
                return graph

            with patch.object(
                package_import,
                "analyze_aprx_graph",
                side_effect=capture_graph,
            ), patch.object(
                package_import,
                "extract_package",
                side_effect=AssertionError("Full package extraction is prohibited."),
            ):
                report = package_import.inspect_package_aprx(package, package_report)
        except Exception as exc:
            self.fail(
                "Optional map-order visual-oracle inspection failed "
                f"({type(exc).__name__}); fixture details withheld."
            )

        if report.get("readable_project_count", 0) < 1:
            self.fail("The map-order visual-oracle project was not readable.")

        expected = (
            "lightgrayreference",
            "waterutilitynetwork",
            "waterdevice",
            "waterassembly",
            "waterjunction",
            "structurejunction",
            "structureline",
            "waternetworks",
        )
        parent_label = "waterdistributioneditor"
        expected_set = set(expected)

        def normalized_name(value):
            return "".join(
                character for character in str(value or "").casefold()
                if character.isalnum()
            )

        map_name_exact_match_count = 0
        group_name_exact_match_count = 0
        matching_map_layer_reference_count_counts = {}
        expected_label_map_occurrence_counts = [0] * len(expected)
        matching_maps_with_complete_expected_set = 0
        matching_maps_with_all_expected_children_at_map_root = 0
        matching_maps_with_documented_drawing_order = 0

        for graph in captured_graphs:
            references = graph.get("map_layer_references", [])
            nodes = graph.get("nodes", [])

            for node in nodes:
                raw = node.get("_object")
                if (
                    isinstance(raw, dict)
                    and node.get("type") == "CIMGroupLayer"
                    and normalized_name(raw.get("name")) == parent_label
                ):
                    group_name_exact_match_count += 1

            for map_node in nodes:
                if map_node.get("type") != "CIMMap":
                    continue
                raw_map = map_node.get("_object")
                if (
                    not isinstance(raw_map, dict)
                    or normalized_name(raw_map.get("name")) != parent_label
                ):
                    continue

                map_name_exact_match_count += 1
                map_references = [
                    item for item in references
                    if item.get("map_part") == map_node.get("part_path")
                    and item.get("map_object_path") == map_node.get("object_path")
                ]
                count_key = str(len(map_references))
                matching_map_layer_reference_count_counts[count_key] = (
                    matching_map_layer_reference_count_counts.get(count_key, 0) + 1
                )

                expected_references = {
                    label: [
                        item for item in map_references
                        if normalized_name(item.get("layer_name")) == label
                    ]
                    for label in expected
                }
                for index, label in enumerate(expected):
                    expected_label_map_occurrence_counts[index] += len(
                        expected_references[label]
                    )

                if not all(
                    len(expected_references[label]) == 1 for label in expected
                ):
                    continue
                matching_maps_with_complete_expected_set += 1

                expected_items = [
                    expected_references[label][0] for label in expected
                ]
                all_at_map_root = all(
                    not item.get("parent_layer_part")
                    and not item.get("parent_layer_object_path")
                    and len(item.get("layer_order_path") or []) == 1
                    for item in expected_items
                )
                all_resolved = all(
                    item.get("reference_status") in {"resolved", "resolved_inline"}
                    for item in expected_items
                )
                if all_at_map_root and all_resolved:
                    matching_maps_with_all_expected_children_at_map_root += 1

                # CIMMap.layers is bottom-to-top: each later layer draws on top
                # of its predecessors. The Contents pane is top-to-bottom, so
                # compare its sequence with the reverse of ascending CIM indices.
                ordered_expected = [
                    normalized_name(item.get("layer_name"))
                    for item in sorted(
                        map_references,
                        key=lambda item: tuple(item.get("layer_order_path") or []),
                    )
                    if normalized_name(item.get("layer_name")) in expected_set
                ]
                if (
                    all_at_map_root
                    and all_resolved
                    and ordered_expected == list(reversed(expected))
                ):
                    matching_maps_with_documented_drawing_order += 1

        print(
            "SANITIZED_MAP_ROOT_ORDER_ORACLE "
            + json.dumps(
                {
                    "map_name_exact_match_count": map_name_exact_match_count,
                    "group_name_exact_match_count": group_name_exact_match_count,
                    "matching_map_layer_reference_count_counts": (
                        matching_map_layer_reference_count_counts
                    ),
                    "expected_label_map_occurrence_counts": (
                        expected_label_map_occurrence_counts
                    ),
                    "matching_maps_with_complete_expected_set": (
                        matching_maps_with_complete_expected_set
                    ),
                    "matching_maps_with_all_expected_children_at_map_root": (
                        matching_maps_with_all_expected_children_at_map_root
                    ),
                    "matching_maps_with_documented_drawing_order": (
                        matching_maps_with_documented_drawing_order
                    ),
                },
                sort_keys=True,
            )
        )

        self.assertGreater(
            map_name_exact_match_count,
            0,
            "The visible parent label did not match a CIMMap name.",
        )
        self.assertEqual(
            group_name_exact_match_count,
            0,
            "The visible parent label unexpectedly matched a CIMGroupLayer name.",
        )
        self.assertEqual(
            expected_label_map_occurrence_counts,
            [map_name_exact_match_count] * len(expected),
            "The expected labels were not present exactly once in each matching map.",
        )
        self.assertEqual(
            matching_maps_with_complete_expected_set,
            map_name_exact_match_count,
        )
        self.assertEqual(
            matching_maps_with_all_expected_children_at_map_root,
            map_name_exact_match_count,
        )
        self.assertEqual(
            matching_maps_with_documented_drawing_order,
            map_name_exact_match_count,
            "Ascending CIMMap.layers order does not reverse to the documented top-to-bottom Contents-pane sequence.",
        )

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
