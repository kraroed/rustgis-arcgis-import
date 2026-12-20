"""Test-only RustGIS v0.11.0 command-surface model for APRX transaction tests.

This is not a production host adapter and is never imported by the plugin. It models
only the published command shapes needed by the proposed staging/append lifecycle.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from arcgis_import.aprx_import_executor import RUSTGIS_MAX_GROUP_DEPTH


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

    @staticmethod
    def _descendant_layer_ids(active: FakeMap, group_id: int) -> set[int]:
        groups_by_id = {group["id"]: group for group in active.groups}
        pending = [group_id]
        visited: set[int] = set()
        layer_ids: set[int] = set()
        while pending:
            current = pending.pop()
            if current in visited:
                raise HostCommandError("cyclic group hierarchy")
            visited.add(current)
            group = groups_by_id.get(current)
            if group is None:
                raise HostCommandError("no such group")
            layer_ids.update(group.get("layers", []))
            pending.extend(
                child["id"] for child in active.groups
                if child.get("parent") == current
            )
        return layer_ids

    def _group_depth(self, active: FakeMap, group_id: int) -> int:
        groups_by_id = {group["id"]: group for group in active.groups}
        depth = 0
        seen: set[int] = set()
        current_id: int | None = group_id
        while current_id is not None:
            if current_id in seen:
                raise HostCommandError("cyclic group hierarchy")
            seen.add(current_id)
            group = groups_by_id.get(current_id)
            if group is None:
                raise HostCommandError("no such group")
            depth += 1
            current_id = group.get("parent")
        return depth

    def _group_height(self, active: FakeMap, group_id: int) -> int:
        groups_by_id = {group["id"]: group for group in active.groups}

        def height(current_id: int, ancestors: frozenset[int] = frozenset()) -> int:
            if current_id in ancestors:
                raise HostCommandError("cyclic group hierarchy")
            if current_id not in groups_by_id:
                raise HostCommandError("no such group")
            child_heights = [
                height(group["id"], ancestors | {current_id})
                for group in active.groups
                if group.get("parent") == current_id
            ]
            return 1 + max(child_heights, default=0)

        return height(group_id)

    def _place_group(
        self, active: FakeMap, group_id: int, parent_id: int | None, before_ref: int | None
    ) -> None:
        groups_by_id = {group["id"]: group for group in active.groups}
        group = groups_by_id.get(group_id)
        if group is None:
            raise HostCommandError("no such group")
        if parent_id is not None and parent_id not in groups_by_id:
            raise HostCommandError("no such parent group")
        ancestor = parent_id
        while ancestor is not None:
            if ancestor == group_id:
                raise HostCommandError("cyclic group hierarchy")
            parent_group = groups_by_id.get(ancestor)
            if parent_group is None:
                raise HostCommandError("no such parent group")
            ancestor = parent_group.get("parent")

        parent_depth = self._group_depth(active, parent_id) if parent_id is not None else 0
        group_height = self._group_height(active, group_id)
        if parent_depth + group_height > RUSTGIS_MAX_GROUP_DEPTH:
            raise HostCommandError(
                f"group hierarchy exceeds RustGIS's {RUSTGIS_MAX_GROUP_DEPTH}-level limit"
            )

        group["parent"] = parent_id
        original_layers = list(active.layers)
        members = self._descendant_layer_ids(active, group_id)
        moving = [layer for layer in original_layers if layer["id"] in members]

        if before_ref is not None and before_ref in groups_by_id:
            anchor_members = self._descendant_layer_ids(active, before_ref)
            if not anchor_members:
                raise HostCommandError("before group has no child layer")
            before_id = next(
                (layer["id"] for layer in original_layers if layer["id"] in anchor_members),
                None,
            )
        else:
            before_id = before_ref

        if not moving:
            if before_id is None:
                active.groups.remove(group)
                active.groups.append(group)
            group["before"] = before_ref
            return
        if before_id is not None and before_id not in {layer["id"] for layer in original_layers}:
            raise HostCommandError("no such before layer")
        if before_id in members:
            raise HostCommandError("a group cannot be placed before one of its own layers")

        rest = [layer for layer in original_layers if layer["id"] not in members]
        if before_id is not None:
            if parent_id is not None and before_id not in self._descendant_layer_ids(active, parent_id):
                raise HostCommandError("before layer is outside the parent group")
            at = next(i for i, layer in enumerate(rest) if layer["id"] == before_id)
        elif parent_id is None:
            at = len(rest)
        else:
            parent_members = self._descendant_layer_ids(active, parent_id)
            positions = [i for i, layer in enumerate(rest) if layer["id"] in parent_members]
            if positions:
                at = max(positions) + 1
            else:
                original_positions = [
                    i for i, layer in enumerate(original_layers) if layer["id"] in members
                ]
                at = min(original_positions) if original_positions else len(rest)

        inside: list[int] = []
        ancestor = parent_id
        while ancestor is not None:
            inside.append(ancestor)
            ancestor = groups_by_id[ancestor].get("parent")
        changed = True
        while changed:
            changed = False
            for ancestor_id in inside:
                ancestor_members = self._descendant_layer_ids(active, ancestor_id)
                positions = [
                    i for i, layer in enumerate(rest) if layer["id"] in ancestor_members
                ]
                if positions and min(positions) < at <= max(positions):
                    at = min(positions)
                    changed = True
                    break

        active.layers = rest[:at] + moving + rest[at:]
        group["before"] = before_ref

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
            groups_by_id = {group["id"]: group for group in active.groups}
            if parent is not None:
                if isinstance(parent, bool) or not isinstance(parent, int) or parent not in groups_by_id:
                    raise HostCommandError("no such parent group")
                if self._group_depth(active, parent) >= RUSTGIS_MAX_GROUP_DEPTH:
                    # RustGIS Map::add_group drops a parent that would exceed the ceiling.
                    parent = None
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
            self._place_group(
                active, group_id, params["parent"], params.get("before")
            )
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
