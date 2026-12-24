from pathlib import Path
import io
import sys
import zipfile

import py7zr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin"))
from main import inspect_package, _safe_member_name, _copy_member_bounded, _BoundedSevenZipWriterFactory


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


def _package_with_entries(tmp_path, entries):
    package = tmp_path / "unsafe.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        for name, payload in entries:
            archive.writestr(name, payload)
    return package


def test_reject_duplicate_member_paths_before_extraction(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("commondata/roads.shp", b"first"),
        ("commondata/roads.shp", b"second"),
    ])
    try:
        inspect_package(package)
    except ValueError as exc:
        assert "duplicate or case-colliding" in str(exc)
    else:
        raise AssertionError("duplicate member paths must be rejected")


def test_reject_windows_case_insensitive_file_collisions(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("commondata/Roads.shp", b"first"),
        ("commondata/roads.shp", b"second"),
    ])
    try:
        inspect_package(package)
    except ValueError as exc:
        assert "case-colliding" in str(exc)
    else:
        raise AssertionError("case-insensitive file collisions must be rejected")


def test_reject_windows_case_insensitive_folder_collisions(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("CommonData/roads.shp", b"first"),
        ("commondata/rivers.shp", b"second"),
    ])
    try:
        inspect_package(package)
    except ValueError as exc:
        assert "folder paths" in str(exc)
    else:
        raise AssertionError("case-insensitive folder collisions must be rejected")


def test_reject_reserved_report_filename(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("p20/project.aprx", b"project"),
        ("rustgis_arcgis_package_report.json", b"original resource"),
    ])
    try:
        inspect_package(package)
    except ValueError as exc:
        assert "reserved report filename" in str(exc)
    else:
        raise AssertionError("the report filename collision must be rejected")


def test_reject_file_directory_prefix_conflict(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("commondata", b"file"),
        ("commondata/roads.shp", b"nested file"),
    ])
    try:
        inspect_package(package)
    except ValueError as exc:
        assert "nested beneath another file" in str(exc) or "conflicts with an existing folder" in str(exc)
    else:
        raise AssertionError("file/directory prefix conflicts must be rejected")


def test_reject_noncanonical_empty_path_components():
    for name in ("commondata//roads.shp", "commondata/./roads.shp", "commondata/../roads.shp"):
        try:
            _safe_member_name(name)
        except ValueError:
            continue
        raise AssertionError(f"noncanonical path must be rejected: {name}")


def test_reject_windows_reserved_and_nonportable_names():
    for name in (
        "commondata/CON",
        "commondata/report.txt:stream",
        "commondata/trailing-dot.",
        "commondata/trailing-space ",
    ):
        try:
            _safe_member_name(name)
        except ValueError:
            continue
        raise AssertionError(f"Windows-nonportable path must be rejected: {name}")



def test_project_variant_inventory_distinguishes_p20_and_p30(tmp_path):
    package = tmp_path / "project-variants.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("p20/compat.aprx", b"SQLite format 3\x00" + b"0" * 32)
        archive.writestr("p30/compat.aprx", b"SQLite format 3\x00" + b"1" * 32)
        archive.writestr("commondata/roads.lyrx", b'{"layerDefinitions": []}')

    report = inspect_package(package)

    assert report["project_variant_count"] == 2
    assert [item["compatibility"] for item in report["project_variants"]] == [
        "ArcGIS Pro 2.x compatibility package",
        "ArcGIS Pro 3.x compatibility package",
    ]
    assert all(item["container_format"] == "SQLite database" for item in report["project_variants"])
    assert report["dependency_inventory"]["status"] == "not_resolved"
    assert report["dependency_inventory"]["external_references"] == []
    assert report["project_definitions"] == [
        {"path": "p20/compat.aprx", "size_bytes": 48, "compressed_bytes": 48,
         "type": "ArcGIS Pro project database (project reconstruction target)"},
        {"path": "p30/compat.aprx", "size_bytes": 48, "compressed_bytes": 48,
         "type": "ArcGIS Pro project database (project reconstruction target)"},
    ]


def test_inventory_reports_geodatabase_root_not_internal_folders(tmp_path):
    package = tmp_path / "geodatabase.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("commondata/Parcels.gdb/a00000001.gdbtable", b"table")
        archive.writestr("commondata/Parcels.gdb/a00000001.gdbtablx", b"index")
        archive.writestr("commondata/Parcels.gdb/Indexes/attribute.atx", b"index")
        archive.writestr("commondata/Roads.gdb/a00000001.gdbtable", b"table")

    report = inspect_package(package)

    assert report["geodatabase_locations"] == [
        "commondata/Parcels.gdb",
        "commondata/Roads.gdb",
    ]
    assert report["resource_group_counts"]["geodatabase_components"] == 4
    assert all(
        item["type"] == "File geodatabase component"
        for item in report["files"]
    )


def test_inventory_groups_arcgis_resource_types(tmp_path):
    package = tmp_path / "resources.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("p20/project.aprx", b"project")
        archive.writestr("commondata/transport.mapx", b"map")
        archive.writestr("commondata/roads.lyrx", b"layer")
        archive.writestr("commondata/cartography.stylx", b"style")
        archive.writestr("commondata/elevation.tif", b"raster")
        archive.writestr("commondata/attributes.csv", b"table")
        archive.writestr("toolboxes/analysis.atbx", b"toolbox")
        archive.writestr("misc/readme.txt", b"other")

    report = inspect_package(package)
    counts = report["resource_group_counts"]

    assert counts["project_definitions"] == 1
    assert counts["map_definitions"] == 1
    assert counts["layer_definitions"] == 1
    assert counts["styles"] == 1
    assert counts["rasters"] == 1
    assert counts["tabular_data"] == 1
    assert counts["toolboxes"] == 1
    assert counts["other_resources"] == 1




def test_inspection_summary_states_coverage_limits_and_resource_counts(tmp_path):
    package = tmp_path / "coverage.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("p30/project.aprx", b"SQLite format 3\\x00" + b"0" * 32)
        archive.writestr("commondata/map.mapx", b"map")
        archive.writestr("commondata/layer.lyrx", b'{"layerDefinitions": []}')
        archive.writestr("commondata/style.stylx", b"style")
        archive.writestr("commondata/Parcels.gdb/a00000001.gdbtable", b"table")
        archive.writestr("misc/readme.txt", b"other")

    report = inspect_package(package)
    summary = report["inspection_summary"]

    assert summary["archive_format"] == "ZIP"
    assert summary["resource_counts"] == {
        "aprx_projects": 1,
        "mapx_definitions": 1,
        "lyrx_definitions": 1,
        "stylx_styles": 1,
        "geodatabase_roots": 1,
        "geodatabase_components": 1,
        "other_resources": 1,
    }
    assert summary["coverage"]["aprx_projects"] == "signature_and_metadata_only"
    assert summary["coverage"]["mapx_definitions"] == "inventoried_not_parsed"
    assert summary["coverage"]["stylx_styles"] == "inventoried_not_parsed"
    assert summary["coverage"]["geodatabase_contents"] == "components_inventoried_not_opened"
    assert summary["coverage"]["external_dependencies"] == "not_resolved"
    assert summary["coverage"]["project_reconstruction"] == "not_performed"
    assert len(summary["warnings"]) >= 4


def test_inspection_summary_does_not_require_both_project_variants(tmp_path):
    package = tmp_path / "single-variant.ppkx"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("p30/project.aprx", b"SQLite format 3\\x00" + b"0" * 32)

    report = inspect_package(package)

    assert report["project_variant_count"] == 1
    assert report["inspection_summary"]["resource_counts"]["aprx_projects"] == 1
    assert report["project_variants"][0]["compatibility"] == "ArcGIS Pro 3.x compatibility package"


def test_inspection_reports_packaged_lyrx_data_connection(tmp_path):
    import json

    package = tmp_path / "lyrx-dependencies.ppkx"
    layer_definition = {
        "layerDefinitions": [{
            "layerType": "CIMFeatureLayer",
            "featureTable": {
                "dataConnection": {
                    "type": "CIMStandardDataConnection",
                    "workspaceFactory": "Shapefile",
                    "workspaceConnectionString": "DATABASE=../data",
                    "dataset": "roads",
                }
            },
        }]
    }
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("commondata/layers/roads.lyrx", json.dumps(layer_definition))
        archive.writestr("commondata/data/roads.shp", b"shapefile")
        archive.writestr("commondata/data/roads.dbf", b"attributes")

    report = inspect_package(package)
    inventory = report["layer_dependency_inventory"]

    assert inventory["status"] == "inspected"
    assert inventory["layer_file_count"] == 1
    connection = inventory["connections"][0]["connections"][0]
    assert connection["status"] == "packaged"
    assert connection["resolved_package_path"] == "commondata/data/roads.shp"



def test_refuse_nonempty_destination_without_overwriting_existing_files(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("commondata/roads.shp", b"package data"),
    ])
    destination = tmp_path / "existing"
    destination.mkdir()
    sentinel = destination / "roads.txt"
    sentinel.write_bytes(b"keep this file")

    try:
        __import__("main").extract_package(package, destination)
    except ValueError as exc:
        assert "empty destination folder" in str(exc)
    else:
        raise AssertionError("non-empty destinations must be rejected")

    assert sentinel.read_bytes() == b"keep this file"
    assert not (destination / "commondata" / "roads.shp").exists()


def test_refuse_nonempty_destination_for_7z_before_extraction(tmp_path):
    source = tmp_path / "roads.shp"
    source.write_bytes(b"package data")
    package = tmp_path / "sample-7z.ppkx"
    with py7zr.SevenZipFile(package, mode="w") as archive:
        archive.write(source, arcname="commondata/roads.shp")

    destination = tmp_path / "existing-7z"
    destination.mkdir()
    sentinel = destination / "roads.shp"
    sentinel.write_bytes(b"keep this file")

    try:
        __import__("main").extract_package(package, destination)
    except ValueError as exc:
        assert "empty destination folder" in str(exc)
    else:
        raise AssertionError("7-Zip extraction must reject non-empty destinations")

    assert sentinel.read_bytes() == b"keep this file"


def test_inspect_and_extract_7z_ppkx(tmp_path):
    source_root = tmp_path / "source"
    source_root.mkdir()
    project = source_root / "project.aprx"
    project.write_bytes(b"SQLite format 3\x00" + b"0" * 32)
    roads = source_root / "roads.shp"
    roads.write_bytes(b"synthetic shapefile")
    package = tmp_path / "sample-7z.ppkx"

    with py7zr.SevenZipFile(package, mode="w") as archive:
        archive.write(project, arcname="p30/project.aprx")
        archive.write(roads, arcname="commondata/roads.shp")

    report = inspect_package(package)
    assert report["entry_count"] == 2
    assert report["extension_counts"][".aprx"] == 1
    assert report["project_variants"][0]["compatibility"] == "ArcGIS Pro 3.x compatibility package"
    assert report["project_variants"][0]["container_format"] == "SQLite database"

    destination = tmp_path / "extracted"
    extracted_report = __import__("main").extract_package(package, destination)
    assert extracted_report["extracted_file_count"] == 2
    assert (destination / "p30" / "project.aprx").read_bytes() == project.read_bytes()
    assert (destination / "commondata" / "roads.shp").read_bytes() == roads.read_bytes()



def test_bounded_member_copy_enforces_actual_decompressed_size():
    output = io.BytesIO()

    try:
        _copy_member_bounded(
            io.BytesIO(b"12345"),
            output,
            max_file_bytes=4,
            remaining_total_bytes=10,
        )
    except ValueError as exc:
        assert "4 GiB safety limit" in str(exc)
    else:
        raise AssertionError("actual decompressed bytes must be limited")

    assert output.getvalue() == b""


def test_bounded_member_copy_enforces_remaining_package_budget():
    output = io.BytesIO()

    try:
        _copy_member_bounded(
            io.BytesIO(b"12345"),
            output,
            max_file_bytes=10,
            remaining_total_bytes=4,
        )
    except ValueError as exc:
        assert "20 GiB total safety limit" in str(exc)
    else:
        raise AssertionError("actual package bytes must be limited")

    assert output.getvalue() == b""



def test_7z_writer_enforces_actual_per_member_bytes(tmp_path):
    factory = _BoundedSevenZipWriterFactory(
        tmp_path, max_file_bytes=4, max_total_bytes=10
    )
    writer = factory.create("data/member.bin")
    try:
        try:
            writer.write(b"12345")
        except ValueError as exc:
            assert "4 GiB safety limit" in str(exc)
        else:
            raise AssertionError("7-Zip writer must enforce actual per-member bytes")
    finally:
        writer.close()

    assert (tmp_path / "data" / "member.bin").read_bytes() == b""


def test_7z_writer_enforces_actual_aggregate_bytes(tmp_path):
    factory = _BoundedSevenZipWriterFactory(
        tmp_path, max_file_bytes=10, max_total_bytes=4
    )
    first = factory.create("first.bin")
    second = factory.create("second.bin")
    try:
        assert first.write(b"123") == 3
        try:
            second.write(b"456")
        except ValueError as exc:
            assert "20 GiB total safety limit" in str(exc)
        else:
            raise AssertionError("7-Zip writer must enforce actual aggregate bytes")
    finally:
        first.close()
        second.close()

    assert (tmp_path / "first.bin").read_bytes() == b"123"
    assert (tmp_path / "second.bin").read_bytes() == b""


def test_7z_writer_factory_removes_partial_outputs(tmp_path):
    factory = _BoundedSevenZipWriterFactory(
        tmp_path, max_file_bytes=10, max_total_bytes=10
    )
    writer = factory.create("nested/partial.bin")
    writer.write(b"partial")
    writer.close()

    factory.remove_partial_outputs()

    assert not (tmp_path / "nested" / "partial.bin").exists()



def test_7z_junction_members_are_rejected_during_preflight():
    from types import SimpleNamespace
    from main import _preflight_members

    member = SimpleNamespace(
        filename="commondata/junction",
        is_directory=False,
        is_file=True,
        is_symlink=False,
        is_junction=True,
        is_socket=False,
        uncompressed=0,
        compressed=0,
    )
    try:
        _preflight_members([member])
    except ValueError as exc:
        assert "symbolic link" in str(exc)
    else:
        raise AssertionError("7-Zip junctions must be rejected before extraction")


def test_7z_socket_members_are_rejected_during_preflight():
    from types import SimpleNamespace
    from main import _preflight_members

    member = SimpleNamespace(
        filename="commondata/socket",
        is_directory=False,
        is_file=False,
        is_symlink=False,
        is_junction=False,
        is_socket=True,
        uncompressed=0,
        compressed=0,
    )
    try:
        _preflight_members([member])
    except ValueError as exc:
        assert "socket member" in str(exc)
    else:
        raise AssertionError("7-Zip socket members must be rejected before extraction")



def test_7z_writer_size_preserves_stream_position(tmp_path):
    factory = _BoundedSevenZipWriterFactory(tmp_path, max_file_bytes=10, max_total_bytes=10)
    writer = factory.create("size.bin")
    try:
        writer.write(b"abc")
        writer.seek(1)
        assert writer.size() == 3
        assert writer.stream.tell() == 1
    finally:
        writer.close()


def test_7z_writer_cleanup_removes_created_nested_directories(tmp_path):
    factory = _BoundedSevenZipWriterFactory(tmp_path, max_file_bytes=10, max_total_bytes=10)
    writer = factory.create("nested/deeper/partial.bin")
    writer.write(b"partial")
    writer.close()

    factory.remove_partial_outputs()

    assert not (tmp_path / "nested").exists()


def test_7z_writer_factory_serializes_concurrent_nested_parent_creation(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    factory = _BoundedSevenZipWriterFactory(
        tmp_path, max_file_bytes=10, max_total_bytes=100
    )

    def create_member(index):
        writer = factory.create(f"p20/sample.gdb/shared/a{index}.bin")
        try:
            writer.write(b"x")
        finally:
            writer.close()

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(create_member, range(32)))

    assert len(factory.paths) == 32
    assert all(path.read_bytes() == b"x" for path in factory.paths)
    assert (tmp_path / "p20" / "sample.gdb" / "shared").is_dir()



def test_extract_7z_nested_file_geodatabase_member(tmp_path):
    source = tmp_path / "source.freelist"
    source.write_bytes(b"nested FileGDB component")
    package = tmp_path / "nested-filegdb.ppkx"
    with py7zr.SevenZipFile(package, mode="w") as archive:
        archive.write(source, arcname="p20/sample.gdb/a00000001.freelist")

    destination = tmp_path / "extracted"
    result = __import__("main").extract_package(package, destination)

    assert result["extracted_file_count"] == 1
    assert (destination / "p20" / "sample.gdb" / "a00000001.freelist").read_bytes() == b"nested FileGDB component"

def test_extract_7z_nested_filegdb_index_member(tmp_path):
    source = tmp_path / "index.bin"
    source.write_bytes(b"nested FileGDB index component")
    package = tmp_path / "nested-filegdb-index.ppkx"
    with py7zr.SevenZipFile(package, mode="w") as archive:
        archive.write(source, arcname="p20/make_a_layout.gdb/a00000001.gdbindexes")

    destination = tmp_path / "extracted-index"
    result = __import__("main").extract_package(package, destination)

    assert result["extracted_file_count"] == 1
    assert (destination / "p20" / "make_a_layout.gdb" / "a00000001.gdbindexes").read_bytes() == b"nested FileGDB index component"


def test_7z_directory_links_are_rejected_before_directory_skip():
    from types import SimpleNamespace
    from main import _preflight_members

    for is_symlink, is_junction in ((True, False), (False, True)):
        member = SimpleNamespace(
            filename="commondata/linked.gdb",
            is_directory=True,
            is_file=False,
            is_symlink=is_symlink,
            is_junction=is_junction,
            is_socket=False,
            uncompressed=0,
            compressed=0,
        )
        try:
            _preflight_members([member])
        except ValueError as exc:
            assert "symbolic link" in str(exc)
        else:
            raise AssertionError("directory symlinks and junctions must be rejected")



def test_extract_7z_root_level_esriinfo_thumbnail_member(tmp_path):
    source = tmp_path / "thumbnail.png"
    source.write_bytes(b"package thumbnail")
    package = tmp_path / "esriinfo-thumbnail.ppkx"
    with py7zr.SevenZipFile(package, mode="w") as archive:
        archive.write(source, arcname="esriinfo/thumbnail/thumbnail.png")

    destination = tmp_path / "extracted-thumbnail"
    result = __import__("main").extract_package(package, destination)

    assert result["extracted_file_count"] == 1
    assert (destination / "esriinfo" / "thumbnail" / "thumbnail.png").read_bytes() == b"package thumbnail"


def test_extract_zip_root_level_esriinfo_thumbnail_member(tmp_path):
    package = _package_with_entries(tmp_path, [
        ("esriinfo/thumbnail/thumbnail.png", b"package thumbnail"),
    ])
    destination = tmp_path / "extracted-thumbnail-zip"

    result = __import__("main").extract_package(package, destination)

    assert result["extracted_file_count"] == 1
    assert (destination / "esriinfo" / "thumbnail" / "thumbnail.png").read_bytes() == b"package thumbnail"
