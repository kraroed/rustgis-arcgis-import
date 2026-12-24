# Native APRX Permission Review and Disposable-Project Test Plan

**Status:** Review-ready proposal only. No permission change is made or implied. The current manifest remains files-only. PR #5 remains draft.

## 1. Purpose and decision boundary

Native APRX reconstruction will need RustGIS host requests that add layers and change the open project. This document defines the smallest proposed permission delta and a safe desktop acceptance sequence. It does not authorize implementation, permission escalation, or live project mutation.

The latest published RustGIS release reviewed is v0.12.0 at source commit 143e916b667f8c49f614f86204360d83e338fac5. PR #5 intentionally retains v0.11.0 (source commit 277d8b3f0a659a79931e0eb1a58276c92b3691a7) as its minimum-version compatibility target. A source comparison found plugin ABI v1 and the relevant map/layer/group/project commands remain present in both versions; v0.12.0 adds package-aware native Add Data, but its package path drops ArcGIS project documents and does not replace APRX reconstruction. See the v0.12.0 compatibility entry in PROTOTYPE_STATUS.md and NATIVE_APRX_RECONSTRUCTION_DESIGN.md.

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

### Confirmed v0.11.0 transaction and permission semantics

The published source audit is complete:
- `PluginCommand::mutates()` is true when the manifest includes `edit` (`crates/plugins/src/lib.rs`).
- `Session::run_plugin` wraps the complete plugin invocation in one `guarded` project snapshot (`crates/engine/src/cmd/plugins.rs`).
- Nested built-in host commands run as shared steps in that outer transaction; they are not independent undo steps.
- `guarded_inner` restores the project snapshot when the plugin command returns an error or panics (`crates/engine/src/lib.rs`).
- A process plugin with `session: true` can issue host requests between commands, each mutating request receiving its own undo step. The current importer manifest does not set session.
- The default process command timeout is 120 seconds. Fatal process timeout/termination fails the outer command and rolls back all project edits from that invocation.

Therefore the per-map transaction is a logical staging/compensation boundary. To retain successful earlier maps after a later map fails, the plugin must handle the map-level error and return a successful summary; all successful maps then commit together as one undo step. Fatal process failure rolls back the whole command. The fake-host suite now tests both cases. Temporary map files are external to the project snapshot and may remain after process termination; stale-temp recovery is required.

The remaining architecture decision is whether this package-level undo/rollback behavior is acceptable, or whether each map must be independently durable/undoable across fatal process failures. The latter requires separate plugin command invocations or a session-plugin workflow and changes the interaction/undo model. Do not choose that alternative without explicit user approval.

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

- [x] Architecture decision: one integrated plugin command and package-level undo, with handled per-map failures and whole-command rollback on fatal process failure (user approval, 2026-12-19).

- [ ] User approves changing the manifest from files to edit + files.
- [ ] User approves the install-prompt explanation and acknowledges the process plugin is not sandboxed.
- [x] Published v0.11.0 host permission and undo behavior is reviewed for the proposed command set; package-level undo was explicitly selected by the user on 2026-12-19.
- [ ] User approves the disposable-project test plan before any desktop mutation test.
- [ ] The exact reviewed artifact passes CI and package inspection.
- [ ] The real desktop success path, save/reopen, source immutability, and recovery behavior are recorded.

Until these gates are met, keep the current files-only manifest and execution_enabled: false. PR #5 stays draft.

## Outer plugin transaction and process-failure semantics

The fake-host model now snapshots/restores project state separately from external saved-map files. Exact PR #5 head `78fa64191f7a9df30519e34ee2f3da769d6f02f6` passed [run 50560799066](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560799066): 24 lifecycle tests and 89 unified tests per platform, with one private-fixture test skipped.

A handled later-map error is compensated and returned as a successful plugin-command summary, preserving earlier successful maps; they are committed together in one undo step. A simulated process termination after a later map import restores the whole original project snapshot, while the temporary map file remains. This matches the published v0.11.0 outer plugin guard contract. It does not test a live process or desktop behavior.

The recommended architecture is one integrated mutating plugin command with per-map logical compensation and package-level undo. If independent per-map durability across process timeout/termination is required, separate plugin invocations or a session-plugin design must be explicitly approved before changing the interaction model.


## 7. Stale temporary-file recovery

The test-only lifecycle runner now models unique plugin-owned run directories and a manifest listing exact temporary map files. On a later invocation, it may remove only stale (24-hour threshold in the test model) files whose owner, run ID, namespace, strict filename inventory, and actual file inventory all match. Fresh runs, foreign owners, escaping paths, and unlisted files are preserved. Normal completion removes the exact temporary file and empty run marker; simulated process termination leaves the marker for later recovery.

This is not yet a production filesystem implementation. Before enabling host mutation, implement exclusive marker creation, canonical containment, no-follow/lstat checks for symlinks and reparse points, race-safe inventory validation, strict file deletion, and fail-closed recovery using the published RustGIS file/temp APIs. Never recursively delete a run directory or any unrecognized file.


## 8. Exact-head CI and artifact check — 2026-12-19

The stale-temp policy model and three recovery tests passed exact-head Windows/macOS/Linux CI at importer head c56fcc46ae46080b69382040245210494dd1a068, [run 50562152880](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50562152880). The 27 lifecycle tests are part of the 92-test unified suite, passed on all platforms. One private fixture test was skipped per platform because the Actions token was unavailable.

All three .rgplugin artifacts passed outer/inner ZIP integrity, manifest, safe-path, unique-entry, and cross-platform non-binary-content checks. Binaries were PE32+ x86-64, Mach-O arm64, and ELF64 x86-64. Manifests remain files-only, process ABI 1, version 0.1.0, minimum RustGIS 0.11.0. Artifact hashes are recorded in PROTOTYPE_STATUS.md.

The test-only stale recovery simulation is not real filesystem validation. The production filesystem recovery/security review, edit permission approval, not-sandboxed install-prompt approval, and disposable-project desktop approval remain outstanding. No runtime mutation is enabled.


## 9. Desktop 120-second command ceiling

The published v0.11.0 process-plugin command limit is 120 seconds. The desktop window-thread path caps longer declared timeouts at 120 seconds; host requests already in progress cannot be interrupted. A fatal timeout rolls back the entire package-level plugin transaction. Plugin tools are not a substitute because they run off the UI thread against models/copies and cannot depend on the saved project.

Before enabling reconstruction:
- [ ] Implement a conservative internal deadline and stop before starting another host operation when cleanup/response margin would be consumed. A 90-second target is proposed, not yet measured.
- [ ] Establish conservative preflight estimates for selected datasets and map operations; reject the selection before any mutation if it cannot fit.
- [ ] Measure every host operation and total duration on realistic and largest-supported datasets.
- [ ] Confirm that the complete operation, including save/import/verification/cleanup, stays within the desktop cap.
- [ ] Test and report the whole-command rollback plus stale-file recovery behavior when a timeout is forced in a disposable project.

A single host call can still exceed the cap; the plugin cannot cancel it. If that occurs, RustGIS rolls back the entire command. Do not bypass the cap by declaring a longer timeout or by silently changing to a multi-command/session architecture.

## 10. Planning-only workload budget model

A test-only estimator and monotonic deadline guard are being developed under `tests/aprx_execution_budget.py`. They require measured upper-bound timings for every host command and a defensible byte estimate for every selected layer; missing values must refuse the workload before project mutation. The initial 90-second internal deadline and 15-second cleanup reserve are proposed targets only, not measured guarantees. They remain below the published 120-second desktop process-plugin cap but cannot interrupt a host call already in progress.

The current model is not packaged or integrated into a production command. Before any mutation implementation, tests must prove over-budget work is refused before the first fake-host project mutation, and disposable-project measurements must establish conservative calibration values. This section does not approve the `edit` permission, install-prompt change, or desktop mutation test.

### Fake-host budget preflight regression

The test-only transaction runner now checks the estimate using one read-only map inventory call before any map activation or project mutation. Regressions cover over-budget refusal, missing source-size refusal, and a successful within-budget plan. This does not supply production timing calibration or enable real host calls. Per-call deadline enforcement and disposable-project measurements remain open.

### Exact-head budget prototype CI — 2026-12-19

The test-only budget estimator and fake-host pre-mutation gate passed Windows/macOS/Linux in [run 50563622046](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50563622046): 106 unified tests per platform, with one private fixture test skipped. All three exact-head artifacts passed archive, manifest, path-safety, and cross-platform non-binary-content checks. This is not desktop timing, runtime mutation, or approval to change the manifest. The per-call deadline guard and real disposable-project calibration remain outstanding.

### Deadline enforcement prototype — 2026-12-19

The fake-host runner now guards every request with a monotonic deadline and calibrated per-command upper bound, including workspace-byte throughput for layer additions. Cleanup requests draw from a shared reserve, and the estimator rejects a reserve smaller than a conservative rollback/restoration command set. This does not replace real disposable-project timing: synthetic calibration is test-only, and no live host calls or project mutation are enabled. Latest exact-head cross-platform CI is pending.

### Exact-head fake-host deadline CI — 2026-12-20

The deadline guard and workspace inventory provenance checks passed exact-head Windows/macOS/Linux CI in [run 50570988332](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50570988332). All platform artifacts passed archive/manifest/path-safety and cross-platform source checks. This remains test-only evidence; it does not grant `edit` permission, authorize real host mutation, or supply measured disposable-project timing. Keep the manifest `files`-only and PR #5 draft.


## RustGIS v0.11.0 host-command permission classification — 2026-12-22

The v0.11.0 command registrations and policy source were checked directly. RustGIS `CommandSpec::view()` sets `mutates = false`; otherwise a command starts with `mutates = true`. The policy adds `Effect::Edits` for mutating commands, and plugin policy requires the manifest's `edit` permission for that effect. A command declaring `Effect::Files` also requires `files`.

| Command | v0.11.0 classification | Required manifest permission |
|---|---|---|
| `map.new`, `map.remove` | Mutating project commands | `edit` |
| `map.activate` | `.view()`, no edit effect | None beyond the plugin's existing invocation authority |
| `layer.addData` | Mutating plus `Effect::Files` | `edit` + `files` |
| `group.add`, `group.setParent` | Mutating project commands | `edit` |
| `map.save` | `.view()` plus `Effect::Files` | `files` |
| `map.import` | Mutating plus `Effect::Files` | `edit` + `files` |
| `info.project` | Read-only `.view()` command | None beyond the plugin's existing invocation authority |

Source references: [navigate.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/navigate.rs) (map.new/activate/remove), [items.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/items.rs) (map.save/map.import/info.project), [layer.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/layer.rs) (layer.addData), [group.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/group.rs) (group.add/group.setParent), [lib.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/lib.rs) (`CommandSpec::view` and mutates default), [policy/effects.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/policy/effects.rs) (mutates adds Edits), [policy/decide.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/policy/decide.rs) (plugin manifest permissions checked against effects), and [plugins.rs](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/plugins.rs) (plugin command invocation and shared host-command steps).

This resolves the prior uncertainty for `map.activate`: it is view-only and does not itself require `edit`. The proposed permission delta remains `edit` + `files` because map creation/removal, layer addition, group construction, and map append are mutating operations. The process plugin remains unsandboxed regardless of these manifest permissions. This is source-level policy evidence, not a desktop test and not user approval. Keep the manifest files-only until the user explicitly approves the permission change and install explanation.
