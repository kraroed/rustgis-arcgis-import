import unittest

from aprx_transaction_runner import FakeHostTransactionRunner
from fake_rustgis_host import FakeRustGisHost


def one_map_schedule(name="Imported Map", key="map-a"):
    operations = [
        {"command": "map.new", "map_key": key, "name": name},
        {"command": "layer.addData", "map_key": key, "node_key": "layer-roads",
         "path": "/package/data.gdb", "layer": "Roads", "name": "Roads"},
        {"command": "group.add", "map_key": key, "node_key": "group-transport",
         "name": "Transport", "parent_key": None, "layer_node_keys": ["layer-roads"]},
        {"command": "group.setParent", "map_key": key, "group_node_key": "group-transport",
         "parent_node_key": None, "before_node_key": None},
    ]
    return {
        "execution_enabled": False,
        "transactions": [{
            "transaction_key": f"aprx-map:{key}", "map_key": key,
            "operation_start": 0, "operation_end": len(operations),
        }],
        "operations": operations,
    }


def two_map_schedule():
    first = one_map_schedule("Duplicate", "map-a")
    second = one_map_schedule("Duplicate", "map-b")
    offset = len(first["operations"])
    return {
        "execution_enabled": False,
        "transactions": first["transactions"] + [{
            **second["transactions"][0],
            "operation_start": offset,
            "operation_end": offset + len(second["operations"]),
        }],
        "operations": first["operations"] + second["operations"],
    }


class AprxTransactionRunnerTests(unittest.TestCase):
    def test_success_commits_map_and_restores_original_active_map(self):
        host = FakeRustGisHost(("Existing", "Other"), active_map="Other")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual([item["state"] for item in result["transactions"]], ["committed"])
        self.assertEqual(len(result["committed_maps"]), 1)
        self.assertTrue(result["original_maps_preserved"])
        self.assertEqual(result["active_map_restoration"], "restored")
        self.assertEqual(host.call("info.project")["activeMap"], "Other")
        self.assertEqual(result["temp_saved_maps_remaining"], [])
        self.assertEqual(len(host.maps), 3)
        imported = next(item for item in host.maps if item.name == result["committed_maps"][0])
        self.assertEqual(len(imported.layers), 1)
        self.assertEqual(len(imported.groups), 1)

    def test_two_map_commits_preserve_prior_commit_and_duplicate_display_names(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(two_map_schedule())
        self.assertEqual([item["state"] for item in result["transactions"]], ["committed", "committed"])
        self.assertEqual(len(result["committed_maps"]), 2)
        self.assertNotEqual(result["committed_maps"][0], result["committed_maps"][1])
        self.assertEqual(host.call("info.project")["maps"][0], "Existing")
        self.assertEqual(result["active_map_restoration"], "restored")

    def test_failure_after_layer_add_rolls_back_only_owned_staging_map(self):
        host = FakeRustGisHost(("Existing", "Keep"), active_map="Keep")
        host.inject_failure("layer.addData", when="after")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "rolled_back")
        self.assertEqual(result["transactions"][0]["cleanup"], "removed")
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Keep"])
        self.assertEqual(result["active_map_restoration"], "restored")

    def test_lost_map_new_response_requires_recovery_and_never_guesses_cleanup(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.new", when="after")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "recovery_required")
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Imported Map"])
        self.assertEqual(result["active_map_restoration"], "restored")

    def test_map_save_failure_rolls_back_staging_map_and_temp_state(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.save", when="before")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "rolled_back")
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])
        self.assertEqual(result["temp_saved_maps_remaining"], [])

    def test_map_import_failure_after_mutation_is_preserved_as_unverified(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.import", when="after")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Imported Map"])
        self.assertEqual(result["temp_saved_maps_remaining"], [])

    def test_staging_cleanup_failure_is_reported_without_deleting_existing_maps(self):
        host = FakeRustGisHost(("Existing", "Keep"), active_map="Existing")
        host.inject_failure("map.remove", when="before")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rollback_failed")
        self.assertEqual(tx["cleanup"], "failed")
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Keep", "Imported Map"])
        self.assertEqual(result["active_map_restoration"], "restored")

    def test_map_remove_error_after_mutation_is_detected_as_removed(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.remove", when="after")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "committed")
        self.assertEqual(tx["cleanup"], "removed_after_error")
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Imported Map"])

    def test_imported_map_verification_failure_is_not_rolled_back(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        # map.import's after-fault models a response lost after append; the map
        # remains for recovery and is never deleted by the transaction runner.
        host.inject_failure("map.import", when="after")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "imported_unverified")
        self.assertIn("Imported Map", host.call("info.project")["maps"])

    def test_later_transactions_remain_not_started_after_first_map_failure(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("layer.addData", when="before")
        result = FakeHostTransactionRunner(host).run(two_map_schedule())
        self.assertEqual([item["state"] for item in result["transactions"]], ["rolled_back", "not_started"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_temp_saved_map_is_removed_after_successful_commit(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["temp_saved_maps_remaining"], [])
        self.assertEqual(host.saved_maps, {})


if __name__ == "__main__":
    unittest.main()
