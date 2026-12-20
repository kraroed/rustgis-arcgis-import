import unittest

from fake_rustgis_host import FakeMap, FakeRustGisHost, HostCommandError


class FakeRustGisHostContractTests(unittest.TestCase):
    def test_map_new_returns_collision_safe_name_and_activates_it(self):
        host = FakeRustGisHost(("Map", "Map2"))
        result = host.call("map.new", {"name": "Map"})
        self.assertEqual(result, {"name": "Map3"})
        info = host.call("info.project")
        self.assertEqual(info["activeMap"], "Map3")
        self.assertEqual(info["maps"], ["Map", "Map2", "Map3"])

    def test_info_project_exposes_all_map_names_but_active_map_layers_and_groups(self):
        host = FakeRustGisHost(("First", "Second"), active_map="First")
        host.call("layer.addData", {"path": "/package/data.gdb", "layer": "Roads"})
        first = host.call("info.project")
        self.assertEqual(first["maps"], ["First", "Second"])
        self.assertEqual(first["activeMap"], "First")
        self.assertEqual(first["layers"][0]["name"], "Roads")
        self.assertEqual(first["groups"], [])
        host.call("map.activate", {"name": "Second"})
        second = host.call("info.project")
        self.assertEqual(second["maps"], ["First", "Second"])
        self.assertEqual(second["activeMap"], "Second")
        self.assertEqual(second["layers"], [])

    def test_layer_and_group_commands_return_ids_for_transaction_ownership(self):
        host = FakeRustGisHost()
        layer = host.call("layer.addData", {"path": "/package/data.gdb", "layer": "Roads"})
        self.assertEqual(layer["layers"], [layer["layer"]])
        group = host.call("group.add", {"name": "Transport", "layers": layer["layers"]})
        parented = host.call("group.setParent", {"group": group["group"], "parent": None, "before": None})
        self.assertEqual(parented, {"group": group["group"], "parent": None})
        info = host.call("info.project")
        self.assertEqual(info["groups"][0]["id"], group["group"])
        self.assertEqual(info["groups"][0]["layers"], layer["layers"])

    def test_map_save_then_import_appends_the_staged_map(self):
        host = FakeRustGisHost(("Existing", "Imported"))
        created = host.call("map.new", {"name": "Imported"})
        host.call("layer.addData", {"path": "/package/data.gdb", "layer": "Roads"})
        path = "/private-temp/map.rgismap"
        saved = host.call("map.save", {"path": path, "map": created["name"]})
        self.assertEqual(saved["path"], path)
        host.call("map.remove", {"name": created["name"]})
        imported = host.call("map.import", {"path": path})
        self.assertEqual(imported, {"maps": ["Imported2"]})
        info = host.call("info.project")
        self.assertEqual(info["maps"], ["Existing", "Imported", "Imported2"])
        self.assertEqual(info["activeMap"], "Imported2")
        host.call("map.activate", {"name": "Existing"})
        self.assertEqual(host.call("info.project")["activeMap"], "Existing")


    def test_map_import_reports_collision_renaming_after_external_name_claim(self):
        host = FakeRustGisHost(("Existing",))
        host.call("map.new", {"name": "Staging"})
        host.call("layer.addData", {"path": "/package/data.gdb", "layer": "Roads"})
        host.call("map.save", {"path": "/private-temp/map.rgismap", "map": "Staging"})
        host.call("map.remove", {"name": "Staging"})
        host.maps.append(FakeMap("Staging"))
        imported = host.call("map.import", {"path": "/private-temp/map.rgismap"})
        self.assertEqual(imported, {"maps": ["Staging (2)"]})
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Staging", "Staging (2)"])


    def test_failure_before_mutation_leaves_state_unchanged(self):
        host = FakeRustGisHost(("Existing",))
        before = host.call("info.project")
        host.inject_failure("map.new", when="before")
        with self.assertRaises(HostCommandError):
            host.call("map.new", {"name": "Staging"})
        self.assertEqual(host.call("info.project"), before)

    def test_failure_after_map_creation_is_detectable_by_inventory_diff(self):
        host = FakeRustGisHost(("Existing",))
        before = set(host.call("info.project")["maps"])
        host.inject_failure("map.new", when="after")
        with self.assertRaises(HostCommandError):
            host.call("map.new", {"name": "Staging"})
        after = set(host.call("info.project")["maps"])
        self.assertEqual(after - before, {"Staging"})
        self.assertEqual(host.call("info.project")["activeMap"], "Staging")

    def test_failure_after_layer_add_preserves_the_partial_mutation_for_cleanup_testing(self):
        host = FakeRustGisHost()
        host.call("map.new", {"name": "Staging"})
        host.inject_failure("layer.addData", when="after")
        with self.assertRaises(HostCommandError):
            host.call("layer.addData", {"path": "/package/data.gdb", "layer": "Roads"})
        info = host.call("info.project")
        self.assertEqual([item["name"] for item in info["layers"]], ["Roads"])

    def test_map_remove_never_removes_a_different_map(self):
        host = FakeRustGisHost(("Keep A", "Owned Staging", "Keep B"), active_map="Owned Staging")
        host.call("map.remove", {"name": "Owned Staging"})
        info = host.call("info.project")
        self.assertEqual(info["maps"], ["Keep A", "Keep B"])
        self.assertEqual(info["activeMap"], "Keep A")

    def test_failure_after_map_import_is_detectable_and_not_silently_rolled_back(self):
        host = FakeRustGisHost(("Existing",))
        host.call("map.new", {"name": "Staging"})
        host.call("map.save", {"path": "/private-temp/map.rgismap", "map": "Staging"})
        host.call("map.remove", {"name": "Staging"})
        before = set(host.call("info.project")["maps"])
        host.inject_failure("map.import", when="after")
        with self.assertRaises(HostCommandError):
            host.call("map.import", {"path": "/private-temp/map.rgismap"})
        after = set(host.call("info.project")["maps"])
        self.assertEqual(after - before, {"Staging"})
        self.assertIn("Staging", after)

    def test_duplicate_map_names_are_case_insensitive_for_creation_and_removal(self):
        host = FakeRustGisHost(("Map",))
        self.assertEqual(host.call("map.new", {"name": "map"}), {"name": "map2"})
        host.call("map.remove", {"name": "MAP2"})
        self.assertEqual(host.call("info.project")["maps"], ["Map"])


    def test_group_reparent_rejects_a_ninth_nested_level(self):
        host = FakeRustGisHost()
        host.call("map.new", {"name": "Staging"})
        parent = None
        for index in range(8):
            result = host.call("group.add", {
                "name": f"Level {index + 1}", "layers": [], "parent": parent,
            })
            parent = result["group"]
        extra = host.call("group.add", {"name": "Extra", "layers": []})["group"]
        with self.assertRaisesRegex(HostCommandError, "8-level limit"):
            host.call("group.setParent", {
                "group": extra, "parent": parent, "before": None,
            })


if __name__ == "__main__":
    unittest.main()
