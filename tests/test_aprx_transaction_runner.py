import unittest

from aprx_execution_budget import ExecutionBudgetError
from aprx_transaction_runner import (
    FakeHostTransactionRunner, TransactionFailure, _DeadlineHost,
    _records_by_id, _rustgis_outline_tree, recover_stale_temp_runs,
)
from fake_rustgis_host import FakeMap, FakeRustGisHost, HostCommandError, ProcessTermination


def one_map_schedule(name="Imported Map", key="map-a"):
    operations = [
        {"command": "map.new", "map_key": key, "name": name},
        {"command": "layer.addData", "map_key": key, "node_key": "layer-roads",
         "path": "/package/data.gdb", "layer": "Roads", "name": "Roads", "order_path": [0, 0]},
        {"command": "group.add", "map_key": key, "node_key": "group-transport",
         "name": "Transport", "parent_key": None, "layer_node_keys": ["layer-roads"], "order_path": [0]},
        {"command": "group.setParent", "map_key": key, "group_node_key": "group-transport",
         "parent_node_key": None, "before_node_key": None, "order_path": [0]},
    ]
    return {
        "execution_enabled": False,
        "transactions": [{
            "transaction_key": f"aprx-map:{key}", "map_key": key,
            "operation_start": 0, "operation_end": len(operations),
        }],
        "operations": operations,
    }


def nested_group_schedule():
    schedule = one_map_schedule()
    schedule["operations"][1]["order_path"] = [0, 1]
    schedule["operations"].extend([
        {"command": "group.add", "map_key": "map-a", "node_key": "group-child",
         "name": "Nested", "parent_key": "group-transport", "layer_node_keys": [], "order_path": [0, 0]},
        {"command": "group.setParent", "map_key": "map-a", "group_node_key": "group-child",
         "parent_node_key": "group-transport", "before_node_key": None, "order_path": [0, 0]},
    ])
    schedule["transactions"][0]["operation_end"] = len(schedule["operations"])
    return schedule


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



def mixed_outline_schedule(group_position="top"):
    if group_position == "top":
        layer_ops = [
            {"command": "layer.addData", "map_key": "map-a", "node_key": "layer-roads",
             "path": "/package/data.gdb", "layer": "Roads", "name": "Roads", "order_path": [0]},
            {"command": "layer.addData", "map_key": "map-a", "node_key": "layer-rail",
             "path": "/package/data.gdb", "layer": "Rail", "name": "Rail", "order_path": [1, 0]},
        ]
        group_path = [1]
        before_key = "layer-roads"
    else:
        layer_ops = [
            {"command": "layer.addData", "map_key": "map-a", "node_key": "layer-rail",
             "path": "/package/data.gdb", "layer": "Rail", "name": "Rail", "order_path": [0, 0]},
            {"command": "layer.addData", "map_key": "map-a", "node_key": "layer-roads",
             "path": "/package/data.gdb", "layer": "Roads", "name": "Roads", "order_path": [1]},
        ]
        group_path = [0]
        before_key = None
    operations = [
        {"command": "map.new", "map_key": "map-a", "name": "Imported Map"},
        *layer_ops,
        {"command": "group.add", "map_key": "map-a", "node_key": "group-transport",
         "name": "Transport", "parent_key": None, "layer_node_keys": ["layer-rail"],
         "order_path": group_path},
        {"command": "group.setParent", "map_key": "map-a", "group_node_key": "group-transport",
         "parent_node_key": None, "before_node_key": before_key, "order_path": group_path},
    ]
    return {
        "execution_enabled": False,
        "transactions": [{
            "transaction_key": "aprx-map:map-a", "map_key": "map-a",
            "operation_start": 0, "operation_end": len(operations),
        }],
        "operations": operations,
    }


def budget_calibration(**overrides):
    values = {
        "deadline_seconds": 90,
        "cleanup_reserve_seconds": 15,
        "preflight_seconds": 1,
        "non_host_overhead_seconds": 1,
        "layer_add_bytes_per_second": 10_000_000,
        "seconds_per_command": {
            "map.new": 0.2, "layer.addData": 1, "group.add": 0.2,
            "group.setParent": 0.2, "map.activate": 0.2,
            "info.project": 0.1, "map.save": 1, "map.remove": 0.5,
            "map.import": 1.5, "table.remove": 0.5, "file.cleanup": 0.2,
        },
    }
    values.update(overrides)
    return values

class FakeClock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


class JumpClock:
    def __init__(self, jump_on_call, jump_to):
        self.calls = 0
        self.jump_on_call = jump_on_call
        self.jump_to = jump_to

    def __call__(self):
        self.calls += 1
        return self.jump_to if self.calls >= self.jump_on_call else 0.0


def run_as_mutating_plugin_command(host, schedule):
    """Model RustGIS run_plugin()/guarded(): one outer snapshot for the whole command."""
    snapshot = host.snapshot_project()
    try:
        result = FakeHostTransactionRunner(host).run(schedule)
        return {"command_state": "committed", "result": result}
    except ProcessTermination as exc:
        host.restore_project(snapshot)
        return {
            "command_state": "rolled_back_process_termination",
            "failure": str(exc),
            "project_restored": True,
            "temporary_files_remaining": sorted(host.saved_maps),
        }


class AprxTransactionRunnerTests(unittest.TestCase):
    def test_mixed_outline_group_above_layer_is_verified(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(mixed_outline_schedule("top"))
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "committed")
        imported = next(item for item in host.maps if item.name == tx["imported_map"])
        self.assertEqual([layer["name"] for layer in imported.layers], ["Rail", "Roads"])

    def test_mixed_outline_group_below_layer_is_verified(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(mixed_outline_schedule("bottom"))
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "committed")
        imported = next(item for item in host.maps if item.name == tx["imported_map"])
        self.assertEqual([layer["name"] for layer in imported.layers], ["Roads", "Rail"])

    def test_multiple_layers_inside_nested_groups_are_verified(self):
        key = "map-nested-multilayer"
        operations = [
            {"command": "map.new", "map_key": key, "name": "Nested Map"},
            {"command": "layer.addData", "map_key": key, "node_key": "direct",
             "path": "/package/data.gdb", "layer": "Direct", "name": "Direct", "order_path": [0, 0]},
            {"command": "layer.addData", "map_key": key, "node_key": "inner-a",
             "path": "/package/data.gdb", "layer": "Inner A", "name": "Inner A", "order_path": [0, 1, 0]},
            {"command": "layer.addData", "map_key": key, "node_key": "inner-b",
             "path": "/package/data.gdb", "layer": "Inner B", "name": "Inner B", "order_path": [0, 1, 1]},
            {"command": "layer.addData", "map_key": key, "node_key": "outside",
             "path": "/package/data.gdb", "layer": "Outside", "name": "Outside", "order_path": [1]},
            {"command": "group.add", "map_key": key, "node_key": "root",
             "name": "Root", "parent_key": None, "layer_node_keys": ["direct"], "order_path": [0]},
            {"command": "group.add", "map_key": key, "node_key": "nested",
             "name": "Nested", "parent_key": "root", "layer_node_keys": ["inner-a", "inner-b"],
             "order_path": [0, 1]},
            {"command": "group.setParent", "map_key": key, "group_node_key": "nested",
             "parent_node_key": "root", "before_node_key": "direct", "order_path": [0, 1]},
            {"command": "group.setParent", "map_key": key, "group_node_key": "root",
             "parent_node_key": None, "before_node_key": None, "order_path": [0]},
        ]
        schedule = {
            "execution_enabled": False,
            "transactions": [{
                "transaction_key": f"aprx-map:{key}", "map_key": key,
                "operation_start": 0, "operation_end": len(operations),
            }],
            "operations": operations,
        }
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(schedule)
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "committed")
        imported = next(item for item in host.maps if item.name == tx["imported_map"])
        self.assertEqual(
            [layer["name"] for layer in imported.layers],
            ["Outside", "Inner B", "Inner A", "Direct"],
        )

    def test_staging_mixed_outline_mismatch_is_rejected(self):
        class OutlineMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "group.setParent":
                    self._active().layers.reverse()
                return result

        host = OutlineMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(mixed_outline_schedule("top"))
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("Staging mixed layer/group outline", tx["failure"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_imported_mixed_outline_mismatch_is_unverified(self):
        class OutlineMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self.maps[-1].layers.reverse()
                return result

        host = OutlineMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(mixed_outline_schedule("top"))
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertIn("Imported mixed layer/group outline", tx["failure"])

    def test_success_commits_map_and_restores_original_active_map(self):
        host = FakeRustGisHost(("Existing", "Other"), active_map="Other")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual([item["state"] for item in result["transactions"]], ["committed"])
        self.assertEqual(len(result["committed_maps"]), 1)
        self.assertTrue(result["original_maps_preserved"])
        self.assertEqual(result["active_map_restoration"], "restored")
        self.assertEqual(host.call("info.project")["activeMap"], "Other")
        self.assertEqual(result["temp_saved_maps_remaining"], [])
        self.assertFalse(result["temp_run_manifest_remaining"])
        self.assertEqual(host.temp_runs, {})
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


    def test_before_mutation_map_new_failure_is_reported_without_recovery_map(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.new", when="before")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "failed_before_mutation")
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_group_add_before_and_after_failures_clean_only_staging_map(self):
        for when in ("before", "after"):
            with self.subTest(when=when):
                host = FakeRustGisHost(("Existing",), active_map="Existing")
                host.inject_failure("group.add", when=when)
                result = FakeHostTransactionRunner(host).run(one_map_schedule())
                self.assertEqual(result["transactions"][0]["state"], "rolled_back")
                self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_group_set_parent_before_and_after_failures_clean_only_staging_map(self):
        for when in ("before", "after"):
            with self.subTest(when=when):
                host = FakeRustGisHost(("Existing",), active_map="Existing")
                host.inject_failure("group.setParent", when=when)
                result = FakeHostTransactionRunner(host).run(one_map_schedule())
                self.assertEqual(result["transactions"][0]["state"], "rolled_back")
                self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_layer_add_before_failure_cleans_staging_map(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("layer.addData", when="before")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "rolled_back")
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_map_save_after_mutation_cleans_staging_and_temporary_state(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.save", when="after")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "rolled_back")
        self.assertEqual(result["transactions"][0]["temporary_cleanup"], "removed")
        self.assertEqual(host.saved_maps, {})
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_map_import_before_mutation_does_not_report_a_commit(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("map.import", when="before")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "rolled_back")
        self.assertFalse(result["transactions"][0]["imported_unverified"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_group_add_boolean_id_is_rejected(self):
        class BooleanGroupIDHost(FakeRustGisHost):
            def call(self, command, params=None):
                response = super().call(command, params)
                if command == "group.add":
                    return {"group": True}
                return response

        host = BooleanGroupIDHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("owned numeric group ID", tx["failure"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_group_add_wrong_numeric_id_is_rejected_by_staging_inventory(self):
        class WrongGroupIDHost(FakeRustGisHost):
            def call(self, command, params=None):
                response = super().call(command, params)
                if command == "group.add":
                    return {"group": response["group"] + 1000}
                return response

        host = WrongGroupIDHost(("Existing",), active_map="Existing")
        schedule = one_map_schedule()
        schedule["operations"] = schedule["operations"][:-1]
        schedule["transactions"][0]["operation_end"] = len(schedule["operations"])
        result = FakeHostTransactionRunner(host).run(schedule)
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("Staging group ID set", tx["failure"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_malformed_layer_response_rolls_back_staging_map(self):
        class MalformedHost(FakeRustGisHost):
            def call(self, command, params=None):
                response = super().call(command, params)
                if command == "layer.addData":
                    return {"layer": response["layer"], "layers": []}
                return response
        host = MalformedHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertEqual(result["transactions"][0]["state"], "rolled_back")
        self.assertIn("exactly one owned layer ID", result["transactions"][0]["failure"])
        self.assertFalse(result["transactions"][0]["project_global_recovery_required"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_unexpected_project_table_from_layer_add_is_removed_by_exact_id(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.append({"id": 9, "name": "Private table"})
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertEqual(tx["cleanup"], "removed")
        self.assertFalse(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_recovery_status"], "cleaned_up")
        self.assertTrue(tx["project_global_inventory_verified"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [9])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [9])
        self.assertEqual(host.tables, [])
        self.assertTrue(result["original_maps_preserved"])

    def test_failed_layer_add_after_table_side_effect_is_inspected_and_cleaned(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.append({"id": 10, "name": "Private table"})
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        host.inject_failure("layer.addData", when="after", message="response lost after add")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("response lost after add", tx["failure"])
        self.assertFalse(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [10])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [10])
        self.assertEqual(host.tables, [])

    def test_table_remove_response_lost_is_verified_by_inventory(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.append({"id": 11, "name": "Private table"})
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        host.inject_failure("table.remove", when="after", message="table remove response lost")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("table.remove response was lost", tx["failure"])
        self.assertFalse(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [11])
        self.assertEqual(host.tables, [])

    def test_failed_table_remove_leaves_explicit_manual_recovery_state(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.append({"id": 14, "name": "Private table"})
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        host.inject_failure("table.remove", when="before", message="table remove refused")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "recovery_required")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_recovery_status"], "manual_review_required")
        self.assertIn("table remove refused", tx["failure"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [14])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [])
        self.assertEqual(host.tables, [{"id": 14, "name": "Private table"}])

    def test_table_remove_that_changes_staging_layer_inventory_fails_closed(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.append({"id": 15, "name": "Private table"})
                elif command == "table.remove":
                    self._active().layers[0]["name"] = "Unexpected mutation"
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "recovery_required")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertFalse(tx["project_global_inventory_verified"])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [])
        self.assertEqual(host.tables, [])
        self.assertTrue(result["original_maps_preserved"])

    def test_multiple_unexpected_project_tables_require_manual_recovery(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.extend([
                        {"id": 12, "name": "Private table A"},
                        {"id": 13, "name": "Private table B"},
                    ])
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "recovery_required")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [12, 13])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [])
        self.assertEqual(host.tables, [
            {"id": 12, "name": "Private table A"},
            {"id": 13, "name": "Private table B"},
        ])
        self.assertEqual([c for c, _ in host.calls].count("table.remove"), 0)

    def test_changed_project_table_from_layer_add_is_reported_without_guessing_repair(self):
        class TableSideEffectHost(FakeRustGisHost):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.tables = [{"id": 7, "name": "Existing table"}]

            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables[0]["name"] = "Changed table"
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "recovery_required")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [])
        self.assertEqual(tx["project_global_table_changes"]["removed_ids"], [])
        self.assertEqual(tx["project_global_table_changes"]["changed_ids"], [7])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [])
        self.assertEqual(host.tables, [{"id": 7, "name": "Changed table"}])

    def test_removed_project_table_from_layer_add_is_reported_without_guessing_repair(self):
        class TableSideEffectHost(FakeRustGisHost):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.tables = [{"id": 8, "name": "Existing table"}]

            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.clear()
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "recovery_required")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [])
        self.assertEqual(tx["project_global_table_changes"]["removed_ids"], [8])
        self.assertEqual(tx["project_global_table_changes"]["changed_ids"], [])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [])
        self.assertEqual(host.tables, [])

    def test_staging_group_name_mismatch_is_rejected(self):
        class NameMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "group.add":
                    self._active().groups[-1]["name"] = "Unexpected name"
                return result

        host = NameMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("name mismatch", tx["failure"])

    def test_imported_group_name_mismatch_is_unverified(self):
        class NameMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self._active().groups[0]["name"] = "Unexpected name"
                return result

        host = NameMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertIn("name mismatch", tx["failure"])

    def test_group_name_whitespace_is_normalized_by_host(self):
        schedule = one_map_schedule()
        schedule["operations"][2]["name"] = "  Transport  "
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(schedule)
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "committed")
        imported_name = result["committed_maps"][0]
        imported_map = next(item for item in host.maps if item.name == imported_name)
        self.assertEqual(imported_map.groups[0]["name"], "Transport")

    def test_staging_group_parent_mismatch_is_rejected(self):
        class ParentMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "group.setParent" and params.get("parent") is not None:
                    child = next(g for g in self._active().groups if g["id"] == params["group"])
                    child["parent"] = None
                return result

        host = ParentMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(nested_group_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("parent mismatch", tx["failure"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_staging_boolean_group_parent_id_is_rejected(self):
        class BooleanParentHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "group.setParent" and params.get("parent") is not None:
                    child = next(g for g in self._active().groups if g["id"] == params["group"])
                    child["parent"] = True
                return result

        host = BooleanParentHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(nested_group_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("parent mismatch", tx["failure"])

    def test_staging_group_layer_membership_mismatch_is_rejected(self):
        class MembershipMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "group.add" and params.get("name") == "Transport":
                    self._active().groups[-1]["layers"] = []
                return result

        host = MembershipMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "rolled_back")
        self.assertIn("direct layer membership mismatch", tx["failure"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_imported_group_parent_mismatch_is_unverified(self):
        class ParentMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    child = next(g for g in self._active().groups if g["name"] == "Nested")
                    child["parent"] = None
                return result

        host = ParentMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(nested_group_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertIn("parent mismatch", tx["failure"])
        self.assertEqual(tx["imported_map"], "Imported Map")

    def test_imported_group_layer_membership_mismatch_is_unverified(self):
        class MembershipMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    root = next(g for g in self._active().groups if g["name"] == "Transport")
                    root["layers"] = []
                return result

        host = MembershipMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertIn("direct layer membership mismatch", tx["failure"])
        self.assertEqual(tx["imported_map"], "Imported Map")

    def test_map_import_response_name_mismatch_uses_inventory_name(self):
        class WrongNameResponseHost(FakeRustGisHost):
            def call(self, command, params=None):
                result = super().call(command, params)
                if command == "map.import":
                    return {"maps": ["Incorrect response name"]}
                return result

        host = WrongNameResponseHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertIn("identity does not match", tx["failure"])
        self.assertEqual(tx["imported_map"], "Imported Map")
        self.assertEqual(result["temp_saved_maps_remaining"], [])
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Imported Map"])

    def test_map_import_layer_id_mismatch_is_unverified(self):
        class LayerIDMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self._active().layers[0]["id"] += 1000
                return result

        host = LayerIDMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertIn("layer ID set", tx["failure"])
        self.assertEqual(tx["imported_map"], "Imported Map")
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Imported Map"])

    def test_map_import_group_id_mismatch_is_unverified(self):
        class GroupIDMutationHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self._active().groups[0]["id"] += 1000
                return result

        host = GroupIDMutationHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertIn("group ID set", tx["failure"])
        self.assertEqual(tx["imported_map"], "Imported Map")

    def test_map_import_unexpected_table_addition_is_unverified(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self.tables.append({"id": 16, "name": "Unexpected import table"})
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [16])
        self.assertEqual(tx["project_global_table_changes"]["cleaned_up_ids"], [])
        self.assertEqual(host.tables, [{"id": 16, "name": "Unexpected import table"}])
        self.assertEqual([c for c, _ in host.calls].count("table.remove"), 0)

    def test_map_import_removed_preexisting_table_is_unverified(self):
        class TableSideEffectHost(FakeRustGisHost):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.tables = [{"id": 17, "name": "Existing table"}]

            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self.tables.clear()
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["removed_ids"], [17])
        self.assertEqual(host.tables, [])

    def test_map_import_changed_preexisting_table_is_unverified(self):
        class TableSideEffectHost(FakeRustGisHost):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.tables = [{"id": 18, "name": "Existing table"}]

            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self.tables[0]["name"] = "Changed table"
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertEqual(tx["project_global_table_changes"]["changed_ids"], [18])
        self.assertEqual(host.tables, [{"id": 18, "name": "Changed table"}])

    def test_map_import_response_lost_after_table_addition_is_detected(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                result = super()._dispatch(command, params)
                if command == "map.import":
                    self.tables.append({"id": 19, "name": "Unexpected import table"})
                return result

        host = TableSideEffectHost(("Existing",), active_map="Existing")
        host.inject_failure("map.import", when="after", message="import response lost")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["project_global_recovery_required"])
        self.assertIn("import response lost", tx["failure"])
        self.assertEqual(tx["imported_map"], "Imported Map")
        self.assertEqual(tx["project_global_table_changes"]["added_ids"], [19])
        self.assertEqual(host.tables, [{"id": 19, "name": "Unexpected import table"}])

    def test_post_import_inventory_failure_preserves_imported_map_as_unverified(self):
        class FailOnceAfterImportHost(FakeRustGisHost):
            fail_next_info = False
            def call(self, command, params=None):
                if command == "map.import":
                    response = super().call(command, params)
                    self.fail_next_info = True
                    return response
                if command == "info.project" and self.fail_next_info:
                    self.fail_next_info = False
                    raise HostCommandError("post-import verification failed")
                return super().call(command, params)
        host = FailOnceAfterImportHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "imported_unverified")
        self.assertTrue(tx["imported_unverified"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Imported Map"])

    def test_active_map_restoration_failure_is_reported(self):
        host = FakeRustGisHost(("Existing", "Keep"), active_map="Keep")
        host.inject_failure("map.activate", occurrence=5, when="before", message="restore failed")
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        self.assertTrue(result["original_maps_preserved"])
        self.assertTrue(result["active_map_restoration"].startswith("failed:"))
        self.assertEqual(result["transactions"][0]["state"], "committed")

    def test_timeout_and_host_termination_are_reported_and_staging_is_removed(self):
        for message in ("host request timed out", "host process terminated"):
            with self.subTest(message=message):
                host = FakeRustGisHost(("Existing",), active_map="Existing")
                host.inject_failure("layer.addData", when="before", message=message)
                result = FakeHostTransactionRunner(host).run(one_map_schedule())
                self.assertEqual(result["transactions"][0]["state"], "rolled_back")
                self.assertIn(message, result["transactions"][0]["failure"])
                self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_process_termination_matrix_restores_project_and_recovers_owned_temp_state(self):
        class TableSideEffectHost(FakeRustGisHost):
            def _dispatch(self, command, params):
                response = super()._dispatch(command, params)
                if command == "layer.addData":
                    self.tables.append({"id": 77, "name": "Unexpected temporary table"})
                return response

        cases = [
            ("map.new", 1, "before", False),
            ("map.new", 1, "after", False),
            ("layer.addData", 1, "before", False),
            ("layer.addData", 1, "after", False),
            ("group.add", 1, "before", False),
            ("group.add", 1, "after", False),
            ("group.setParent", 1, "before", False),
            ("group.setParent", 1, "after", False),
            ("map.save", 1, "before", False),
            ("map.save", 1, "after", True),
            ("map.import", 1, "before", True),
            ("map.import", 1, "after", True),
            # The first map.activate calls occur during the read-only
            # project snapshot; occurrence 4 activates the imported map and
            # occurrence 5 restores the original active map after commit.
            ("map.activate", 1, "before", False),
            ("map.activate", 1, "after", False),
            ("map.activate", 4, "before", True),
            ("map.activate", 4, "after", True),
            ("map.activate", 5, "before", False),
            ("map.activate", 5, "after", False),
            ("map.remove", 1, "before", False),
            ("map.remove", 1, "after", False),
            ("table.remove", 1, "before", False),
            ("table.remove", 1, "after", False),
        ]

        for command, occurrence, when, expect_saved_file in cases:
            with self.subTest(command=command, occurrence=occurrence, when=when):
                host_type = TableSideEffectHost if command == "table.remove" else FakeRustGisHost
                host = host_type(("Existing", "Keep"), active_map="Keep")
                host.tables = [{"id": 5, "name": "Pre-existing table"}]
                if command == "map.remove":
                    # Force the normal transaction failure path to enter staging cleanup.
                    host.inject_failure("layer.addData", when="before")
                host.inject_process_termination(command, occurrence=occurrence, when=when)

                baseline = host.snapshot_project()
                outcome = run_as_mutating_plugin_command(host, one_map_schedule())

                self.assertEqual(outcome["command_state"], "rolled_back_process_termination")
                self.assertTrue(outcome["project_restored"])
                self.assertEqual(host.snapshot_project(), baseline)
                self.assertEqual(host.call("info.project")["maps"], ["Existing", "Keep"])
                self.assertEqual(host.active_map, "Keep")
                self.assertEqual(host.tables, baseline["tables"])

                if command == "map.remove":
                    self.assertTrue(any(name == "map.remove" for name, _ in host.calls))
                if command == "table.remove":
                    self.assertTrue(any(name == "table.remove" for name, _ in host.calls))

                self.assertEqual(bool(host.saved_maps), expect_saved_file)
                if host.temp_runs:
                    self.assertEqual(len(host.temp_runs), 1)
                    manifest = next(iter(host.temp_runs.values()))
                    self.assertEqual(manifest["owner"], "kraroed.rustgis-arcgis-import")
                    self.assertTrue(all(path in manifest["files"] for path in host.saved_maps))
                    self.assertTrue(all(path.startswith("/fake-temp/rustgis-arcgis-import/run-0001/") for path in manifest["files"]))
                    manifest["created_at"] = 1
                    recovered = recover_stale_temp_runs(
                        host, temp_root="/fake-temp", now_epoch=100_000, stale_after_seconds=86_400
                    )
                    self.assertEqual(recovered, [{"run_id": "run-0001", "state": "recovered"}])
                else:
                    self.assertEqual(host.saved_maps, {})
                    recovered = []

                self.assertEqual(host.saved_maps, {})
                self.assertEqual(host.temp_runs, {})

    def test_temporary_file_cleanup_failure_is_explicit(self):
        class FailingPopDict(dict):
            def pop(self, key, default=None):
                raise RuntimeError("temporary cleanup denied")
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.saved_maps = FailingPopDict()
        result = FakeHostTransactionRunner(host).run(one_map_schedule())
        tx = result["transactions"][0]
        self.assertEqual(tx["state"], "committed")
        self.assertTrue(tx["temporary_cleanup"].startswith("failed:"))
        self.assertEqual(len(result["temp_saved_maps_remaining"]), 1)


    def test_handled_later_map_failure_preserves_prior_success_inside_outer_command(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_failure("layer.addData", occurrence=2, when="before")
        outcome = run_as_mutating_plugin_command(host, two_map_schedule())
        self.assertEqual(outcome["command_state"], "committed")
        result = outcome["result"]
        self.assertEqual([item["state"] for item in result["transactions"]], ["committed", "rolled_back"])
        self.assertEqual(len(result["committed_maps"]), 1)
        self.assertEqual(host.call("info.project")["maps"], ["Existing", "Duplicate"])

    def test_process_termination_rolls_back_entire_outer_command_and_leaves_temp_file(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_process_termination("map.import", occurrence=2, when="after")
        outcome = run_as_mutating_plugin_command(host, two_map_schedule())
        self.assertEqual(outcome["command_state"], "rolled_back_process_termination")
        self.assertTrue(outcome["project_restored"])
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])
        self.assertEqual(len(outcome["temporary_files_remaining"]), 1)
        self.assertTrue(outcome["temporary_files_remaining"][0].endswith("transaction-1.rgismap"))


    def test_stale_temp_recovery_removes_only_old_manifest_owned_files(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        namespace = "/fake-temp/rustgis-arcgis-import"
        old_dir = f"{namespace}/old-run"
        old_file = f"{old_dir}/transaction-0.rgismap"
        fresh_dir = f"{namespace}/fresh-run"
        fresh_file = f"{fresh_dir}/transaction-0.rgismap"
        foreign_dir = f"{namespace}/foreign-run"
        foreign_file = f"{foreign_dir}/transaction-0.rgismap"
        host.saved_maps.update({
            old_file: FakeMap("Old temporary"),
            fresh_file: FakeMap("Fresh temporary"),
            foreign_file: FakeMap("Foreign temporary"),
        })
        host.temp_runs.update({
            old_dir: {"owner": "kraroed.rustgis-arcgis-import", "schema_version": 1, "run_id": "old-run", "created_at": 1, "files": [old_file]},
            fresh_dir: {"owner": "kraroed.rustgis-arcgis-import", "schema_version": 1, "run_id": "fresh-run", "created_at": 99_500, "files": [fresh_file]},
            foreign_dir: {"owner": "another-plugin", "schema_version": 1, "run_id": "foreign-run", "created_at": 1, "files": [foreign_file]},
        })
        result = recover_stale_temp_runs(host, now_epoch=100_000, stale_after_seconds=86_400)
        self.assertEqual(result, [{"run_id": "old-run", "state": "recovered"}])
        self.assertNotIn(old_file, host.saved_maps)
        self.assertIn(fresh_file, host.saved_maps)
        self.assertIn(foreign_file, host.saved_maps)
        self.assertIn(fresh_dir, host.temp_runs)
        self.assertIn(foreign_dir, host.temp_runs)
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_stale_temp_recovery_refuses_unlisted_or_escaping_files(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        directory = "/fake-temp/rustgis-arcgis-import/unsafe-run"
        listed = f"{directory}/transaction-0.rgismap"
        escaped = "/fake-temp/other-plugin/important.rgismap"
        host.saved_maps.update({listed: FakeMap("Listed"), escaped: FakeMap("Foreign")})
        host.temp_runs[directory] = {
            "owner": "kraroed.rustgis-arcgis-import",
            "schema_version": 1,
            "run_id": "unsafe-run",
            "created_at": 1,
            "files": [listed, escaped],
        }
        result = recover_stale_temp_runs(host, now_epoch=100_000, stale_after_seconds=86_400)
        self.assertEqual(result, [{"run_id": "unsafe-run", "state": "refused_unsafe_file_inventory"}])
        self.assertIn(listed, host.saved_maps)
        self.assertIn(escaped, host.saved_maps)
        self.assertIn(directory, host.temp_runs)

    def test_next_runner_recovers_stale_temp_after_prior_process_termination(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        host.inject_process_termination("map.import", occurrence=1, when="after")
        with self.assertRaises(ProcessTermination):
            FakeHostTransactionRunner(host, run_id="crashed-run").run(one_map_schedule())
        self.assertEqual(len(host.saved_maps), 1)
        self.assertEqual(len(host.temp_runs), 1)
        manifest = next(iter(host.temp_runs.values()))
        manifest["created_at"] = 1
        host.process_terminated = False  # represents a fresh subsequent plugin process
        outcome = FakeHostTransactionRunner(host, run_id="recovery-run").run(one_map_schedule())
        self.assertEqual(outcome["stale_temp_recovery"], [{"run_id": "crashed-run", "state": "recovered"}])
        self.assertFalse(any(path.startswith("/fake-temp/rustgis-arcgis-import/crashed-run/") for path in host.saved_maps))
        self.assertEqual(outcome["transactions"][0]["state"], "committed")


    def test_over_budget_plan_is_refused_before_any_project_mutation(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        before = host.snapshot_project()
        with self.assertRaises(ExecutionBudgetError):
            FakeHostTransactionRunner(host).run(
                one_map_schedule(),
                budget_calibration=budget_calibration(layer_add_bytes_per_second=1),
                source_bytes_by_node={"layer-roads": 100_000_000},
            )
        self.assertEqual(host.snapshot_project(), before)
        self.assertEqual([command for command, _ in host.calls], ["info.project"])

    def test_missing_source_size_is_refused_before_any_project_mutation(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        before = host.snapshot_project()
        with self.assertRaisesRegex(ExecutionBudgetError, "no defensible source-size"):
            FakeHostTransactionRunner(host).run(
                one_map_schedule(),
                budget_calibration=budget_calibration(),
                source_bytes_by_node={},
            )
        self.assertEqual(host.snapshot_project(), before)
        self.assertEqual([command for command, _ in host.calls], ["info.project"])

    def test_within_budget_plan_runs_and_returns_estimate(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(
            one_map_schedule(),
            budget_calibration=budget_calibration(),
            source_bytes_by_node={"layer-roads": 100},
        )
        self.assertTrue(result["execution_budget"]["fits"])
        self.assertEqual(result["transactions"][0]["state"], "committed")

    def test_runner_restores_active_map_when_deadline_expires_between_snapshot_calls(self):
        host = FakeRustGisHost(("Existing", "Other"), active_map="Other")
        clock = JumpClock(jump_on_call=11, jump_to=89.5)
        with self.assertRaisesRegex(ExecutionBudgetError, "remaining cleanup reserve"):
            FakeHostTransactionRunner(host, clock=clock).run(
                one_map_schedule(),
                budget_calibration=budget_calibration(),
                source_bytes_by_node={"layer-roads": 100},
            )
        self.assertEqual(host.call("info.project")["activeMap"], "Other")
        self.assertNotIn("Imported Map", host.call("info.project")["maps"])

    def test_deadline_refuses_next_host_call_when_time_elapsed_between_operations(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        clock = FakeClock()
        guarded = _DeadlineHost(
            host,
            budget_calibration(cleanup_reserve_seconds=1),
            {"layer-roads": 100},
            clock=clock,
        )
        guarded.call("info.project")
        clock.advance(89.2)
        before = len(host.calls)
        with self.assertRaisesRegex(ExecutionBudgetError, "remaining cleanup reserve"):
            guarded.call("map.new", {"name": "Must Not Start"})
        self.assertEqual(len(host.calls), before)
        self.assertEqual(host.call("info.project")["maps"], ["Existing"])

    def test_cleanup_calls_are_limited_to_the_remaining_reserved_pool(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        clock = FakeClock()
        guarded = _DeadlineHost(
            host,
            budget_calibration(cleanup_reserve_seconds=1),
            {"layer-roads": 100},
            clock=clock,
        )
        clock.advance(89.2)
        for _ in range(9):
            guarded.call("info.project", cleanup=True)
        before = len(host.calls)
        with self.assertRaisesRegex(ExecutionBudgetError, "cleanup reserve remains"):
            guarded.call("map.remove", {"name": "Staging"}, cleanup=True)
        self.assertEqual(len(host.calls), before)

    def test_host_call_exceeding_its_calibrated_upper_bound_is_reported(self):
        clock = FakeClock()

        class SlowHost(FakeRustGisHost):
            def call(self, command, params=None):
                response = super().call(command, params)
                clock.advance(0.2)
                return response

        host = SlowHost(("Existing",), active_map="Existing")
        guarded = _DeadlineHost(
            host,
            budget_calibration(),
            {"layer-roads": 100},
            clock=clock,
        )
        with self.assertRaisesRegex(ExecutionBudgetError, "exceeded its calibrated upper bound"):
            guarded.call("info.project")
        self.assertEqual([command for command, _ in host.calls], ["info.project"])

    def test_package_inventory_derives_conservative_workspace_bound_for_budget(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        plan = {"maps": [{"layers": [{
            "action": "add_layer", "node_key": "layer-roads",
            "source": {"status": "matched", "workspace": "data.gdb"},
        }]}]}
        files = [
            {"path": "data.gdb/a00000001.gdbtable", "size_bytes": 100, "type": "File geodatabase component"},
            {"path": "data.gdb/a00000001.gdbtablx", "size_bytes": 50, "type": "File geodatabase component"},
        ]
        result = FakeHostTransactionRunner(host).run(
            one_map_schedule(),
            budget_calibration=budget_calibration(),
            source_plan=plan,
            package_files=files,
        )
        self.assertEqual(result["execution_budget"]["source_bytes_total"], 150)
        self.assertTrue(result["execution_budget"]["fits"])
        self.assertEqual(result["transactions"][0]["state"], "committed")

    def test_unsafe_workspace_inventory_is_rejected_before_any_host_call(self):
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        plan = {"maps": [{"layers": [{
            "action": "add_layer", "node_key": "layer-roads",
            "source": {"status": "matched", "workspace": "../outside.gdb"},
        }]}]}
        with self.assertRaisesRegex(ExecutionBudgetError, "unsafe or non-FileGDB"):
            FakeHostTransactionRunner(host).run(
                one_map_schedule(),
                budget_calibration=budget_calibration(),
                source_plan=plan,
                package_files=[{"path": "data.gdb/a.gdbtable", "size_bytes": 100}],
            )
        self.assertEqual(host.calls, [])


    def test_info_project_inventory_rejects_missing_duplicate_and_non_numeric_ids(self):
        cases = [
            ([{"id": 1}, {"id": 1}], "duplicate layer IDs"),
            ([{"name": "Missing ID"}], "without a valid numeric ID"),
            ([{"id": True}], "without a valid numeric ID"),
            ([{"id": "1"}], "without a valid numeric ID"),
            ([{"id": -1}], "without a valid numeric ID"),
        ]
        for records, message in cases:
            with self.subTest(records=records):
                with self.assertRaisesRegex(TransactionFailure, message):
                    _records_by_id(records, "layer")

    def test_rustgis_outline_rejects_duplicate_layer_order_ids(self):
        with self.assertRaisesRegex(TransactionFailure, "duplicate layer IDs"):
            _rustgis_outline_tree([1, 1], {})

    def test_rustgis_outline_rejects_non_numeric_group_ids(self):
        with self.assertRaisesRegex(TransactionFailure, "malformed group ID"):
            _rustgis_outline_tree([], {"group-1": {"parent": None, "layers": []}})

    def test_rustgis_outline_rejects_missing_group_child_layer_ids(self):
        with self.assertRaisesRegex(TransactionFailure, "missing or malformed layer ID"):
            _rustgis_outline_tree([1], {10: {"parent": None, "layers": [2]}})

    def test_rustgis_outline_rejects_duplicate_group_child_layer_ids(self):
        with self.assertRaisesRegex(TransactionFailure, "duplicate layer membership"):
            _rustgis_outline_tree([1], {10: {"parent": None, "layers": [1, 1]}})

    def test_rustgis_outline_rejects_a_ninth_group_level(self):
        groups = {}
        for group_id in range(1, 10):
            groups[group_id] = {
                "parent": group_id - 1 if group_id > 1 else None,
                "layers": [],
            }
        with self.assertRaisesRegex(TransactionFailure, "8-level group depth"):
            _rustgis_outline_tree([], groups)


if __name__ == "__main__":
    unittest.main()

    def test_temporal_resolution_group_children_keep_contents_pane_order(self):
        # The independently inspected Temporal Resolution package showed that
        # ascending CIMGroupLayer child-array indices match the top-first
        # Contents-pane order. Use sanitized names here; do not embed source data.
        child_names = [
            "Synthetic top child",
            "Synthetic second child",
            "Synthetic third child",
            "Synthetic bottom child",
        ]
        key = "map-temporal-group-order"
        group_key = "group-time-series"
        child_keys = [f"child-{index}" for index in range(len(child_names))]
        operations = [
            {"command": "map.new", "map_key": key, "name": "Temporal Group Oracle"},
        ]
        operations.extend(
            {
                "command": "layer.addData",
                "map_key": key,
                "node_key": child_key,
                "path": "/package/data.gdb",
                "layer": child_name,
                "name": child_name,
                "order_path": [0, index],
            }
            for index, (child_key, child_name) in enumerate(zip(child_keys, child_names))
        )
        operations.extend([
            {
                "command": "group.add",
                "map_key": key,
                "node_key": group_key,
                "name": "Time Series",
                "parent_key": None,
                "layer_node_keys": child_keys,
                "order_path": [0],
            },
            {
                "command": "group.setParent",
                "map_key": key,
                "group_node_key": group_key,
                "parent_node_key": None,
                "before_node_key": None,
                "order_path": [0],
            },
        ])
        schedule = {
            "execution_enabled": False,
            "transactions": [{
                "transaction_key": f"aprx-map:{key}",
                "map_key": key,
                "operation_start": 0,
                "operation_end": len(operations),
            }],
            "operations": operations,
        }
        host = FakeRustGisHost(("Existing",), active_map="Existing")
        result = FakeHostTransactionRunner(host).run(schedule)
        transaction = result["transactions"][0]
        self.assertEqual(transaction["state"], "committed")
        imported = next(item for item in host.maps if item.name == transaction["imported_map"])
        self.assertEqual(
            [layer["name"] for layer in imported.layers],
            child_names,
        )

