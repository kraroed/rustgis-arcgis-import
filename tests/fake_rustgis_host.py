"""Test-only RustGIS v0.11.0 command-surface model for APRX transaction tests.

This is not a production host adapter and is never imported by the plugin. It models
only the published command shapes needed by the proposed staging/append lifecycle.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


class HostCommandError(RuntimeError):
    pass


class ProcessTermination(BaseException):
    """Simulates RustGIS stopping the entire process-plugin command."""
    pass


@dataclass
class FakeMap:
    name: str
    layers: list[dict[str, Any]] = field(default_factory=list)
    groups: list[dict[str, Any]] = field(default_factory=list)
    next_id: int = 1


class FakeRustGisHost:
    """Deterministic in-memory model of the published v0.11.0 host commands."""

    def __init__(self, map_names: tuple[str, ...] = ("Existing",), active_map: str | None = None):
        if not map_names:
            raise ValueError("The fake project must contain at least one map.")
        self.maps = [FakeMap(name) for name in map_names]
        self.active_map = active_map or map_names[0]
        if self.active_map not in map_names:
            raise ValueError("The active map must exist.")
        self.tables: list[dict[str, Any]] = []
        self.saved_maps: dict[str, FakeMap] = {}
        # External to the project snapshot, like temporary files and ownership markers.
        self.temp_runs: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._faults: dict[tuple[str, int, str], str] = {}
        self._process_faults: dict[tuple[str, int, str], str] = {}
        self.process_terminated = False
        self._occurrences: dict[str, int] = {}

    def inject_failure(self, command: str, occurrence: int = 1, when: str = "before", message: str = "injected host failure") -> None:
        if when not in {"before", "after"}:
            raise ValueError("when must be 'before' or 'after'.")
        self._faults[(command, occurrence, when)] = message

    def inject_process_termination(self, command: str, occurrence: int = 1, when: str = "before", message: str = "process plugin terminated") -> None:
        if when not in {"before", "after"}:
            raise ValueError("when must be 'before' or 'after'.")
        self._process_faults[(command, occurrence, when)] = message

    def snapshot_project(self) -> dict[str, Any]:
        """Snapshot only in-memory project state, not external temporary files."""
        return deepcopy({"maps": self.maps, "active_map": self.active_map, "tables": self.tables})

    def restore_project(self, snapshot: dict[str, Any]) -> None:
        """Model RustGIS guarded() rollback; files written outside the project remain."""
        self.maps = deepcopy(snapshot["maps"])
        self.active_map = snapshot["active_map"]
        self.tables = deepcopy(snapshot["tables"])

    def _active(self) -> FakeMap:
        for item in self.maps:
            if item.name == self.active_map:
                return item
        raise HostCommandError("active map is missing")

    @staticmethod
    def _next_resource_id(active: FakeMap) -> int:
        used = {
            item["id"] for item in active.layers + active.groups
            if isinstance(item.get("id"), int) and not isinstance(item.get("id"), bool)
        }
        preferred = max(active.next_id, max(used, default=0) + 1)
        if preferred != 0 and preferred not in used:
            identity = preferred
        else:
            identity = next(value for value in range(1, len(used) + 2) if value not in used)
        active.next_id = identity + 1
        return identity

    def _unique_new_name(self, base: str) -> str:
        candidate = base
        index = 1
        while any(item.name.casefold() == candidate.casefold() for item in self.maps):
            index += 1
            candidate = f"{base}{index}"
        return candidate

    def _unique_import_name(self, base: str) -> str:
        candidate = base
        index = 1
        while any(item.name.casefold() == candidate.casefold() for item in self.maps):
            index += 1
            candidate = f"{base} ({index})"
        return candidate

    def call(self, command: str, params: dict[str, Any] | None = None) -> Any:
        params = deepcopy(params or {})
        self.calls.append((command, params))
        occurrence = self._occurrences.get(command, 0) + 1
        self._occurrences[command] = occurrence
        process_before = self._process_faults.get((command, occurrence, "before"))
        if process_before:
            self.process_terminated = True
            raise ProcessTermination(process_before)
        before = self._faults.get((command, occurrence, "before"))
        if before:
            raise HostCommandError(before)

        result = self._dispatch(command, params)

        process_after = self._process_faults.get((command, occurrence, "after"))
        if process_after:
            self.process_terminated = True
            raise ProcessTermination(process_after)
        after = self._faults.get((command, occurrence, "after"))
        if after:
            raise HostCommandError(after)
        return deepcopy(result)

    def _dispatch(self, command: str, params: dict[str, Any]) -> Any:
        if command == "info.project":
            active = self._active()
            return {
                "maps": [item.name for item in self.maps],
                "activeMap": active.name,
                "layers": [{"id": item["id"], "name": item["name"]} for item in active.layers],
                "groups": deepcopy(active.groups),
                "tables": deepcopy(self.tables),
            }

        if command == "map.new":
            base = str(params.get("name") or "Map").strip() or "Map"
            name = self._unique_new_name(base)
            self.maps.append(FakeMap(name))
            self.active_map = name
            return {"name": name}

        if command == "map.activate":
            name = params.get("name")
            found = next((item for item in self.maps if item.name.casefold() == str(name).casefold()), None)
            if found is None:
                raise HostCommandError(f"no map {name!r}")
            self.active_map = found.name
            return None

        if command == "map.remove":
            name = params.get("name")
            if len(self.maps) < 2:
                raise HostCommandError("a project keeps at least one map")
            index = next((i for i, item in enumerate(self.maps) if item.name.casefold() == str(name).casefold()), None)
            if index is None:
                raise HostCommandError(f"no map {name!r}")
            removed = self.maps.pop(index)
            if self.active_map == removed.name:
                self.active_map = self.maps[0].name
            return None

        if command == "table.remove":
            identity = params.get("table")
            if isinstance(identity, bool) or not isinstance(identity, int):
                raise HostCommandError("table.remove requires an exact numeric table ID")
            index = next((i for i, item in enumerate(self.tables) if item.get("id") == identity), None)
            if index is None:
                raise HostCommandError(f"no standalone table with ID {identity}")
            self.tables.pop(index)
            return None

        if command == "layer.addData":
            active = self._active()
            name = str(params.get("name") or params.get("layer") or "Layer")
            layer_id = self._next_resource_id(active)
            # RustGIS Map::add_dataset inserts each new layer on top.
            active.layers.insert(0, {"id": layer_id, "name": name, "path": params.get("path"), "dataset": params.get("layer")})
            return {"layer": layer_id, "layers": [layer_id], "features": 0, "streamed": False}

        if command == "group.add":
            active = self._active()
            group_id = self._next_resource_id(active)
            parent = params.get("parent")
            name = params.get("name") or "New Group"
            if not isinstance(name, str) or not name.strip():
                raise HostCommandError("group.add requires a non-empty text name")
            group = {
                "id": group_id,
                "name": name.strip(),
                "visible": True,
                "transparency": 0,
                "minScale": None,
                "maxScale": None,
                "layers": list(params.get("layers") or []),
                "parent": parent,
            }
            active.groups.append(group)
            return {"group": group_id}

        if command == "group.setParent":
            active = self._active()
            group_id = params.get("group")
            group = next((item for item in active.groups if item["id"] == group_id), None)
            if group is None:
                raise HostCommandError("no such group")
            if "parent" not in params:
                raise HostCommandError('give the group to go in ("parent"), or null for the top level')
            group["parent"] = params["parent"]
            group["before"] = params.get("before")
            return {"group": group_id, "parent": params["parent"]}

        if command == "map.save":
            name = params.get("map", self.active_map)
            selected = next((item for item in self.maps if item.name == name), None)
            if selected is None:
                raise HostCommandError(f"no map {name!r}")
            path = params.get("path")
            if not isinstance(path, str) or not path:
                raise HostCommandError("path is required")
            self.saved_maps[path] = deepcopy(selected)
            return {"path": path, "bytes": 1}

        if command == "map.import":
            path = params.get("path")
            if path not in self.saved_maps:
                raise HostCommandError("saved map file does not exist")
            saved = deepcopy(self.saved_maps[path])
            name = self._unique_import_name(saved.name)
            saved.name = name
            self.maps.append(saved)
            self.active_map = name
            return {"maps": [name]}

        raise HostCommandError(f"unsupported fake host command: {command}")
