# Native APRX Permission Review and Disposable-Project Test Plan

**Status:** Review-ready proposal only. No permission change is made or implied. The current manifest remains files-only. PR #5 remains draft.

## 1. Purpose and decision boundary

Native APRX reconstruction will need RustGIS host requests that add layers and change the open project. This document defines the smallest proposed permission delta and a safe desktop acceptance sequence. It does not authorize implementation, permission escalation, or live project mutation.

The current published RustGIS baseline is v0.11.0 at source commit 277d8b3f0a659a79931e0eb1a58276c92b3691a7. The v0.11.0 release remains the latest published release reviewed for this proposal.

## 2. Current versus proposed manifest

| Permission | Current manifest | Proposed only after approval | Reason |
|---|---:|---:|---|
| files | Yes | Yes | User-selected package access, temporary map file save, and file import |
| edit | No | Yes | Create staging maps, add selected datasets, create/reparent groups, remove only owned staging maps, append imported maps |
| network | No | No | The importer is local-only and must not fetch remote data |

The proposed permission list would be ["edit", "files"]. Do not add it until the user explicitly approves the permission change and its install-prompt explanation.

Published RustGIS plugin documentation states that edit permits project-changing commands and adding layers, while files permits commands that read/write user-named files. Process-plugin permissions still gate host requests, but process plugins are **not sandboxed**: the installed program itself can access the computer's filesystem and run native code. The install prompt identifies this. A manifest permission is therefore not an operating-system sandbox boundary.

References pinned to RustGIS v0.11.0:
- docs/plugins.md: Safety, process plugins, and the host-request table.
- crates/plugins/src/manifest.rs: permission definitions and user-facing descriptions.
- crates/plugins/src/process.rs: JSON-line protocol, 120-second command timeout, 3-second exit grace, and host-call limit.
- crates/engine/src/cmd/navigate.rs: map.new, map.activate, and map.remove command contracts.
- crates/engine/src/cmd/items.rs: map.save and map.import command contracts.
- crates/engine/src/cmd/layer.rs: layer.addData command contract.
- crates/engine/src/cmd/group.rs: group.add and group.setParent command contracts.

## 3. Intended host-request surface

The eventual native reconstruction path should use only these published RustGIS commands, with parameters and responses validated against the pinned source:

| Command | Purpose | Permission rationale |
|---|---|---|
| map.new | Create a uniquely named staging map | edit |
| map.activate | Inspect/operate on a specific map and restore the original active map | Project-state change; confirm exact host permission behavior |
| layer.addData | Add one selected, preverified FileGDB dataset | edit + files |
| group.add | Create the planned layer group | edit |
| group.setParent | Place groups in the planned hierarchy | edit |
| map.save | Save the staging map to a unique temporary path | files |
| map.remove | Remove only the exact transaction-owned staging map | edit |
| map.import | Append the saved map to the current project | edit + files |

No direct layer mutation, arbitrary script execution, project replacement, undo/redo control, connection management, or network operation is proposed. host.addLayer is not needed; dataset loading should use the built-in layer.addData command so RustGIS reads the source data natively.

Before coding, confirm the permission checks and undo grouping for this exact multi-request process-plugin workflow against the v0.11.0 host implementation. Published plugin documentation says a plugin command that changes the project is one undo step and is rolled back if the command fails; do not assume this automatically makes a multi-stage import transaction atomic. The importer design's per-map transaction and recovery rules remain necessary.

## 4. User-facing install explanation proposal

If and only if edit is approved, the install prompt should plainly say:

> This plugin can read the ArcGIS project package and its referenced local data files. It can add imported maps and layers to the currently open RustGIS project. It does not replace the project, remove existing maps, overwrite source data, access network resources, or change unrelated maps. It uses a temporary map file to append each completed map. If a failure leaves the result uncertain, it reports the map for review rather than guessing and deleting it.

The prompt must also be clear that this is a **not-sandboxed process plugin**. Do not describe files or edit as restricting the program's operating-system access.

## 5. Disposable-project desktop test plan

Run only after explicit approval of the permission change and a review of the exact PR head/artifact.

### Preparation

1. Use a disposable RustGIS v0.11.0 desktop project, never the user's working project.
2. Keep the original ArcGIS package and source geodatabases read-only; record source file hashes before the test.
3. Create a baseline project with at least one existing map and one existing layer. Record map names, active map, and per-map layer/group inventories.
4. Use a fresh output/temp directory. Confirm it contains no pre-existing map file with the generated temporary name.
5. Install the exact reviewed .rgplugin; confirm the install prompt shows edit and files, and clearly identifies the plugin as not sandboxed.

### Success-path acceptance

1. Run inspection and data verification first. Do not proceed if any selected dataset is missing, ambiguous, unverified, or tied to a truncated catalog.
2. Preview the exact maps, datasets, group hierarchy, unsupported items, and deferred standalone tables.
3. Run one map transaction. Confirm the returned staging map name is new and uniquely owned.
4. Confirm each selected FileGDB dataset adds exactly one expected layer; verify actual layer IDs and group IDs rather than matching by display name.
5. Save the staging map to the unique temporary path, remove only that staging map, and append with map.import.
6. Verify the actual imported map name returned by RustGIS and its active-map-scoped layer/group inventory.
7. Confirm the original map and layer inventories are unchanged, the imported map is appended, the original active map is restored, and temporary files are removed.
8. Save the disposable project, close RustGIS, reopen the project, and verify that the imported map/layers/groups persist.
9. Repeat with a duplicate map display name to confirm RustGIS collision renaming is reported accurately and no existing map is replaced.

### Failure and recovery acceptance

The fake-host suite already covers injected failures at each modeled mutation boundary. Desktop testing should validate the real happy path and any naturally occurring host rejection without intentionally corrupting the working application state.

- If staging fails before append, remove only the exact map name returned by map.new, and verify it is absent.
- If the map.new response is lost after mutation, do not guess the map to delete; report recovery required.
- If map.import may have appended a map but its response/verification fails, preserve it as imported-unverified and require review.
- If cleanup or active-map restoration fails, report the exact state and stop; never delete a pre-existing map or retry a destructive operation blindly.
- Confirm earlier committed maps remain when a later map transaction fails.

### Acceptance record

The desktop test report must record the exact RustGIS version, plugin commit and artifact hash, disposable-project baseline, per-map before/after inventories, command outcomes, source hash comparison, temporary-file cleanup result, save/reopen result, and any unsupported/deferred content. Do not include private fixture names, source paths, connection strings, credentials, or raw CIM in public artifacts.

## 6. Explicit approval gates

- [ ] User approves changing the manifest from files to edit + files.
- [ ] User approves the install-prompt explanation and acknowledges the process plugin is not sandboxed.
- [ ] Published v0.11.0 host permission and undo behavior is fully reviewed for all proposed commands.
- [ ] Disposable-project test plan is approved before any desktop mutation test.
- [ ] The exact reviewed artifact passes CI and package inspection.
- [ ] The real desktop success path, save/reopen, source immutability, and recovery behavior are recorded.

Until these gates are met, keep the current files-only manifest and execution_enabled: false. PR #5 stays draft.