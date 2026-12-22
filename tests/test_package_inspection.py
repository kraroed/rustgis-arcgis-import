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

    def test_utility_network_display_nested_parent_group_order_matches_esri_tutorial(self):
        fixture_dir = os.environ.get("RUSTGIS_FIXTURE_DIR")
        if not fixture_dir:
            self.skipTest("Optional nested parent-group visual-oracle fixture is not present.")
        package = Path(fixture_dir) / "Utility_Network_Display.ppkx"
        if not package.is_file():
            self.skipTest("Optional nested parent-group visual-oracle fixture is not present.")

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
                "Optional nested parent-group visual-oracle inspection failed "
                f"({type(exc).__name__}); fixture details withheld."
            )

        if report.get("readable_project_count", 0) < 1:
            self.fail("The nested parent-group visual-oracle project was not readable.")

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

        def normalized_name(value):
            return "".join(
                character for character in str(value or "").casefold()
                if character.isalnum()
            )

        matches = []
        candidate_group_count = 0
        candidate_child_set_count = 0
        group_type_counts = {"ordinary": 0, "subtype": 0, "other_group": 0}
        structure_line_group_child_count = 0
        groups_with_eight_children = 0
        groups_with_eight_resolved_children = 0
        groups_with_expected_child_name_set = 0
        eight_child_name_present_count = 0
        eight_child_unique_name_counts = []
        eight_child_layer_type_counts = {}
        expected_label_match_counts = [0] * len(expected)
        map_name_present_count = 0
        target_map_name_match_count = 0
        target_map_candidate_group_count = 0
        target_map_eight_child_group_count = 0
        group_name_present_count = 0
        target_parent_label_match_count = 0
        child_object_field_presence_counts = {
            key: 0 for key in (
                "name", "longName", "displayName", "layerName", "alias",
                "featureTable", "layerDefinition", "uri", "description",
                "customProperties", "serviceLayerID", "dataset",
                "dataConnection",
            )
        }
        map_object_field_presence_counts = {
            key: 0 for key in ("name", "title", "displayName", "uri", "description", "documentVersion")
        }
        group_object_field_presence_counts = {
            key: 0 for key in (
                "name", "longName", "displayName", "layerName", "alias",
                "uri", "description", "customProperties", "layers",
            )
        }
        child_field_expected_label_match_counts = {
            key: [0] * len(expected) for key in ("name", "description", "uri")
        }
        map_name_token_match_counts = {
            key: 0 for key in ("utility", "network", "display", "water", "distribution")
        }
        # Search every CIM node, not just the current eight-child candidates.
        # Visible Contents-pane labels may be represented by a related CIM
        # document/definition object rather than the resolved layer object's
        # top-level name. Emit only aggregate match counts, never source values.
        all_node_expected_label_match_counts = {}
        all_node_expected_label_substring_match_counts = {}
        map_reference_expected_label_counts = {}
        map_reference_parent_presence_counts = {"has_parent": 0, "map_root": 0}
        map_reference_order_depth_counts = {}
        expected_label_parent_type_counts = {
            str(index): {} for index in range(len(expected))
        }
        expected_label_parent_child_count_counts = {
            str(index): {} for index in range(len(expected))
        }
        expected_label_parent_presence_counts = {
            str(index): {"has_parent": 0, "map_root": 0} for index in range(len(expected))
        }
        expected_label_order_depth_counts = {
            str(index): {} for index in range(len(expected))
        }
        parent_expected_label_coverage_counts = {}
        parent_label_node_field_match_counts = {}

        def count_map_reference_evidence(reference):
            label = normalized_name(reference.get("layer_name"))
            expected_index = next(
                (index for index, value in enumerate(expected) if label == value),
                None,
            )
            layer_type = str(reference.get("layer_type") or "unknown")
            if expected_index is not None:
                counts = map_reference_expected_label_counts.setdefault(
                    layer_type, [0] * len(expected)
                )
                counts[expected_index] += 1
            has_parent = bool(
                reference.get("parent_layer_part")
                and reference.get("parent_layer_object_path")
            )
            map_reference_parent_presence_counts[
                "has_parent" if has_parent else "map_root"
            ] += 1
            depth = len(reference.get("layer_order_path") or [])
            map_reference_order_depth_counts[str(depth)] = (
                map_reference_order_depth_counts.get(str(depth), 0) + 1
            )
            if expected_index is not None:
                presence = "has_parent" if has_parent else "map_root"
                presence_counts = expected_label_parent_presence_counts[str(expected_index)]
                presence_counts[presence] += 1
                depth_counts = expected_label_order_depth_counts[str(expected_index)]
                depth_counts[str(depth)] = depth_counts.get(str(depth), 0) + 1

        def count_node_label_evidence(node):
            raw = node.get("_object")
            if not isinstance(raw, dict):
                return
            node_type = str(node.get("type") or "unknown")
            fields = ("name", "description", "uri", "longName", "alias", "displayName", "layerName", "title", "text", "value")
            exact = all_node_expected_label_match_counts.setdefault(
                node_type, {field: [0] * len(expected) for field in fields}
            )
            substring = all_node_expected_label_substring_match_counts.setdefault(
                node_type, {field: [0] * len(expected) for field in fields}
            )
            for field_name, counts in exact.items():
                value = normalized_name(raw.get(field_name))
                for expected_index, expected_name in enumerate(expected):
                    if value == expected_name:
                        counts[expected_index] += 1
                    if expected_name and expected_name in value:
                        substring[field_name][expected_index] += 1

        def count_parent_label_evidence(node):
            raw = node.get("_object")
            if not isinstance(raw, dict):
                return
            node_type = node.get("type")
            if node_type == "CIMGroupLayer":
                type_bucket = "CIMGroupLayer"
            elif node_type == "CIMSubtypeGroupLayer":
                type_bucket = "CIMSubtypeGroupLayer"
            elif node_type == "CIMMap":
                type_bucket = "CIMMap"
            else:
                type_bucket = "OtherCIMNode"
            allowed_fields = {
                "name", "description", "uri", "longName", "alias",
                "displayName", "layerName", "title", "text", "value",
                "parentLayerName", "parentLayerURI", "parentName", "groupName",
                "parentLayerId", "parentLayerID", "groupLayerId", "layerId",
            }
            def visit(value, field_name="other"):
                if isinstance(value, dict):
                    for key, child in value.items():
                        visit(child, key if key in allowed_fields else "other")
                elif isinstance(value, list):
                    for child in value:
                        visit(child, field_name)
                elif isinstance(value, str):
                    normalized = normalized_name(value)
                    if "waterdistributioneditor" in normalized:
                        fields = parent_label_node_field_match_counts.setdefault(
                            type_bucket, {}
                        )
                        field = field_name if field_name in allowed_fields else "other"
                        fields[field] = fields.get(field, 0) + 1
            visit(raw)

        def is_group_layer(layer_type):
            return isinstance(layer_type, str) and "GroupLayer" in layer_type

        def type_bucket(layer_type):
            if layer_type == "CIMGroupLayer":
                return "ordinary"
            if layer_type == "CIMSubtypeGroupLayer":
                return "subtype"
            return "other_group"

        for graph in captured_graphs:
            references = graph.get("map_layer_references", [])
            for reference in references:
                count_map_reference_evidence(reference)
            nodes_by_location = {
                (node.get("part_path"), node.get("object_path")): node
                for node in graph.get("nodes", [])
            }

            # Resolve the actual parent of each screenshot-label reference from
            # graph edges. Report only parent type and aggregate sibling counts;
            # never emit a parent name, object path, part path, or raw CIM value.
            parent_records = {}
            for reference in references:
                parent_part = reference.get("parent_layer_part")
                parent_path = reference.get("parent_layer_object_path")
                if not parent_part or not parent_path:
                    continue
                parent_key = (
                    reference.get("map_part"),
                    reference.get("map_object_path"),
                    parent_part,
                    parent_path,
                )
                record = parent_records.setdefault(
                    parent_key,
                    {"parent_type": "unknown", "child_count": 0, "expected_indexes": set()},
                )
                record["child_count"] += 1
                parent_node = nodes_by_location.get((parent_part, parent_path))
                if isinstance(parent_node, dict):
                    record["parent_type"] = str(parent_node.get("type") or "unknown")
                label = normalized_name(reference.get("layer_name"))
                expected_index = next(
                    (index for index, value in enumerate(expected) if label == value),
                    None,
                )
                if expected_index is not None:
                    record["expected_indexes"].add(expected_index)
                    index_key = str(expected_index)
                    parent_type = record["parent_type"]
                    expected_label_parent_type_counts[index_key][parent_type] = (
                        expected_label_parent_type_counts[index_key].get(parent_type, 0) + 1
                    )
            for record in parent_records.values():
                parent_type = record["parent_type"]
                coverage = str(len(record["expected_indexes"]))
                type_coverage = parent_expected_label_coverage_counts.setdefault(
                    parent_type, {}
                )
                type_coverage[coverage] = type_coverage.get(coverage, 0) + 1
                for expected_index in record["expected_indexes"]:
                    index_key = str(expected_index)
                    child_count_key = f"{parent_type}:{record['child_count']}"
                    buckets = expected_label_parent_child_count_counts[index_key]
                    buckets[child_count_key] = buckets.get(child_count_key, 0) + 1

            map_instances = {}
            for item in references:
                map_key = (item.get("map_part"), item.get("map_object_path"))
                map_instances[map_key] = item.get("map_name")
            map_nodes = [
                node for node in graph.get("nodes", [])
                if node.get("type") == "CIMMap"
            ]
            for node in graph.get("nodes", []):
                count_node_label_evidence(node)
                count_parent_label_evidence(node)
            for map_node in map_nodes:
                raw_map = map_node.get("_object")
                if isinstance(raw_map, dict):
                    for field_name in map_object_field_presence_counts:
                        if field_name in raw_map:
                            map_object_field_presence_counts[field_name] += 1
                    map_value = normalized_name(raw_map.get("name"))
                    for token in map_name_token_match_counts:
                        if token in map_value:
                            map_name_token_match_counts[token] += 1
            for map_name in map_instances.values():
                if isinstance(map_name, str) and map_name:
                    map_name_present_count += 1
                if normalized_name(map_name) == "utilitynetworkdisplay":
                    target_map_name_match_count += 1

            # Do not infer the parent's CIM name from the Contents-pane label and
            # do not assume the verified child has only one map occurrence. Find
            # the parent by its complete, documented direct-child signature.
            for group in references:
                if not is_group_layer(group.get("layer_type")):
                    continue
                candidate_group_count += 1
                group_type_counts[type_bucket(group.get("layer_type"))] += 1
                group_name = normalized_name(group.get("layer_name"))
                if group_name:
                    group_name_present_count += 1
                if group_name == "waterdistributioneditor":
                    target_parent_label_match_count += 1
                group_node = nodes_by_location.get((
                    group.get("layer_part"), group.get("layer_object_path")
                ))
                raw_group = group_node.get("_object") if isinstance(group_node, dict) else None
                if isinstance(raw_group, dict):
                    for field_name in group_object_field_presence_counts:
                        if field_name in raw_group:
                            group_object_field_presence_counts[field_name] += 1
                is_target_map = normalized_name(group.get("map_name")) == "utilitynetworkdisplay"
                if is_target_map:
                    target_map_candidate_group_count += 1
                children = [
                    item for item in references
                    if item.get("map_part") == group.get("map_part")
                    and item.get("map_object_path") == group.get("map_object_path")
                    and item.get("parent_layer_part") == group.get("layer_part")
                    and item.get("parent_layer_object_path") == group.get("layer_object_path")
                ]
                child_names = tuple(
                    normalized_name(item.get("layer_name")) for item in children
                )
                all_children_resolved = all(
                    item.get("reference_status") in {"resolved", "resolved_inline"}
                    for item in children
                )
                if len(children) == len(expected):
                    groups_with_eight_children += 1
                    if is_target_map:
                        target_map_eight_child_group_count += 1
                    for child in children:
                        node = nodes_by_location.get((
                            child.get("layer_part"), child.get("layer_object_path")
                        ))
                        raw = node.get("_object") if isinstance(node, dict) else None
                        if isinstance(raw, dict):
                            for field_name in child_object_field_presence_counts:
                                if field_name in raw:
                                    child_object_field_presence_counts[field_name] += 1
                            for field_name in child_field_expected_label_match_counts:
                                value = normalized_name(raw.get(field_name))
                                for expected_index, expected_name in enumerate(expected):
                                    if value == expected_name:
                                        child_field_expected_label_match_counts[field_name][expected_index] += 1
                    if all_children_resolved:
                        groups_with_eight_resolved_children += 1
                    eight_child_name_present_count += sum(bool(name) for name in child_names)
                    eight_child_unique_name_counts.append(len(set(child_names)))
                    for item in children:
                        child_type = str(item.get("layer_type") or "unknown")
                        eight_child_layer_type_counts[child_type] = (
                            eight_child_layer_type_counts.get(child_type, 0) + 1
                        )
                    for expected_index, expected_name in enumerate(expected):
                        expected_label_match_counts[expected_index] += child_names.count(expected_name)
                    if set(child_names) == set(expected):
                        groups_with_expected_child_name_set += 1
                if (
                    len(children) != len(expected)
                    or set(child_names) != set(expected)
                    or not all_children_resolved
                ):
                    continue

                candidate_child_set_count += 1
                structure_line = next(
                    item for item in children
                    if normalized_name(item.get("layer_name")) == "structureline"
                )
                if is_group_layer(structure_line.get("layer_type")):
                    structure_line_group_child_count += 1
                children.sort(
                    key=lambda item: tuple(item.get("layer_order_path", []))
                )
                matches.append(
                    tuple(normalized_name(item.get("layer_name")) for item in children)
                )

        print(
            "SANITIZED_NESTED_PARENT_GROUP_ORACLE "
            + json.dumps(
                {
                    "candidate_groups": candidate_group_count,
                    "candidate_child_sets": candidate_child_set_count,
                    "parent_group_types": group_type_counts,
                    "structure_line_group_children": structure_line_group_child_count,
                    "groups_with_eight_children": groups_with_eight_children,
                    "groups_with_eight_resolved_children": groups_with_eight_resolved_children,
                    "groups_with_expected_child_name_set": groups_with_expected_child_name_set,
                    "eight_child_name_present_count": eight_child_name_present_count,
                    "eight_child_unique_name_counts": sorted(eight_child_unique_name_counts),
                    "eight_child_layer_type_counts": dict(sorted(eight_child_layer_type_counts.items())),
                    "expected_label_match_counts": expected_label_match_counts,
                    "map_name_present_count": map_name_present_count,
                    "target_map_name_match_count": target_map_name_match_count,
                    "target_map_candidate_group_count": target_map_candidate_group_count,
                    "target_map_eight_child_group_count": target_map_eight_child_group_count,
                    "group_name_present_count": group_name_present_count,
                    "target_parent_label_match_count": target_parent_label_match_count,
                    "child_object_field_presence_counts": child_object_field_presence_counts,
                    "map_object_field_presence_counts": map_object_field_presence_counts,
                    "group_object_field_presence_counts": group_object_field_presence_counts,
                    "child_field_expected_label_match_counts": child_field_expected_label_match_counts,
                    "map_name_token_match_counts": map_name_token_match_counts,
                    "all_node_expected_label_match_counts": all_node_expected_label_match_counts,
                    "all_node_expected_label_substring_match_counts": all_node_expected_label_substring_match_counts,
                    "map_reference_expected_label_counts": map_reference_expected_label_counts,
                    "map_reference_parent_presence_counts": map_reference_parent_presence_counts,
                    "map_reference_order_depth_counts": map_reference_order_depth_counts,
                    "expected_label_parent_type_counts": expected_label_parent_type_counts,
                    "expected_label_parent_child_count_counts": expected_label_parent_child_count_counts,
                    "expected_label_parent_presence_counts": expected_label_parent_presence_counts,
                    "expected_label_order_depth_counts": expected_label_order_depth_counts,
                    "parent_expected_label_coverage_counts": parent_expected_label_coverage_counts,
                    "parent_label_node_field_match_counts": parent_label_node_field_match_counts,
                },
                sort_keys=True,
            )
        )

        ordered_signatures = set(matches)
        if not ordered_signatures:
            self.fail(
                "Could not resolve the nested parent-group visual oracle "
                f"(candidate_groups={candidate_group_count}, "
                f"candidate_child_sets={candidate_child_set_count}); fixture details withheld."
            )
        if len(ordered_signatures) != 1:
            self.fail(
                "Nested parent-group visual-oracle candidates have conflicting orders "
                f"(candidate_groups={candidate_group_count}, "
                f"candidate_child_sets={candidate_child_set_count}, "
                f"distinct_orders={len(ordered_signatures)}); fixture details withheld."
            )

        actual = next(iter(ordered_signatures))
        if actual != expected:
            self.fail(
                "Nested parent-group serialized order differs from the published "
                "initial Contents-pane sequence "
                f"(ascending_matches_expected=false, "
                f"ascending_matches_reverse={actual == tuple(reversed(expected))}, "
                f"candidate_groups={candidate_group_count}, "
                f"candidate_child_sets={candidate_child_set_count}); fixture details withheld."
            )
        if structure_line_group_child_count != candidate_child_set_count:
            self.fail(
                "The documented nested child was not resolved as a group layer "
                f"(structure_line_group_children={structure_line_group_child_count}, "
                f"candidate_child_sets={candidate_child_set_count}); fixture details withheld."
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
