# Native APRX Reconstruction Design

**Status:** Design and acceptance contract; no runtime reconstruction is implemented by this document.
**Target:** Published RustGIS v0.11.0 plugin contract and native commands.
**Scope:** Non-destructive reconstruction of supported APRX map/layer/group content from an already extracted PPKX. This does not authorize project replacement or expand the approved suite scope.

## 1. Evidence boundary

The current importer can parse APRX CIM structure, build a typed relationship/data-source graph, and verify FileGDB catalog names through the read-only `verify-extracted-data` command. A user also confirmed extraction of 113 resources and a separate live catalog verification with two APRX files, two FileGDB workspaces, and four of four referenced datasets found. These results establish extraction and catalog-name verification only. They do not establish dataset loading, feature-content validity, map reconstruction, table import, or visual fidelity.

The active PR #5 remains draft. Exact-head cross-platform CI for the fake-host contract suite passed in run 50558435902; the test-only transaction lifecycle runner then passed 11 tests per platform in exact-head run 50558922544. The expanded fake-host before/after fault matrix subsequently passed on all three platforms in run 50559454781; it is simulation evidence only and does not establish real host IPC or desktop behavior. No runtime importer should be enabled on the basis of the schedule builder or fake-host model.

## 2. Native capability constraints

Use only capabilities present in the published RustGIS v0.11.0 release, tag commit `277d8b3f0a659a79931e0eb1a58276c92b3691a7`.

- `info.fileLayers`: read-only FileGDB catalog listing. Catalog completeness/truncation must be retained.
- `info.project`: snapshot current project map names, active map, active map layers/groups, and project-level tables. Use the smallest response that still supports rollback/inventory checks.
- `map.new` / `map.remove` / `map.activate`: create, clean up, and select maps. Never remove a pre-existing map.
- `layer.addData`: load an exact selected dataset from the extracted `.gdb` directory using RustGIS's native reader. It selects by bare dataset name; it does not disambiguate duplicate names by feature-dataset parent.
- `layer.move`, `layer.group`, `group.add`, `group.setParent`, `group.set`, `group.scaleRange`, and `group.move`: construct and order supported layer/group hierarchy.
- `map.save` / `map.import`: save a constructed map to native `.rgismap` and append it to the active project. `map.import` is append-only; it is not project replacement.
- `style.import` and `layout.import`: native append/import commands for supported native outputs. Their ArcGIS-specific mapping and fidelity remain separate work.

Do not call `project.open` or `project.openText`: project replacement is prohibited by the process-plugin contract. Do not depend on unreleased upstream package Add Data support. Do not duplicate the native FileGDB reader.

## 3. Proposed execution architecture

The first implementation should be a command workflow, not a tool, because the process-plugin tool SDK cannot issue host requests. The command should require the existing `files` permission and provide a clear user-facing explanation that it reads extracted package data and appends supported content to the current project. Keep the original `.ppkx` and extracted resources unchanged.

### Phase A — preflight (read-only)

1. Resolve the selected extraction root and verify it is a real directory.
2. Rebuild the APRX graph from the extracted project definitions; do not trust a stale serialized plan.
3. Read native catalogs for each distinct in-package FileGDB workspace in bounded batches.
4. Build an append-only plan using stable CIM object keys, exact workspace paths, exact dataset names, and original order paths.
5. Reject unsafe/escaping paths, incomplete catalogs, duplicate native dataset names, unresolved references, unsupported workspace types, malformed group trees, and incomplete map plans. Unsupported items may be reported and skipped only under an explicit partial-import policy shown to the user.
6. Read `info.project` and record a minimal before-state inventory: existing map identities/names, active map, active map layer/group identities where exposed, and project-level table identities.
7. Present a summary and require explicit confirmation before any mutation.

### Phase B — staging map construction

For each ready APRX map:

1. Call `map.new` with a collision-safe destination name. Record the returned identity immediately as transaction-created.
2. Add only catalog-verified, unambiguous FileGDB datasets with `layer.addData`, passing the exact extracted `.gdb` directory and exact bare catalog name.
3. Capture the resulting layer IDs from the host response or a fresh `info.project` inventory. Never infer IDs from names or list positions.
4. Create groups parent-first, then assign layers and nested groups using returned IDs. Apply order only after all relevant sibling IDs exist.
5. Apply only understood visibility, transparency, and scale-range values. Preserve unsupported CIM properties as structured warning counts/reasons; do not approximate silently.
6. After each mutation, verify the host response and re-read the affected map inventory when needed. Stop on the first unexpected result.

A dataset is eligible only if its native catalog is complete and its bare name is unique across the entire catalog. Feature-dataset parent association is not represented by the current native selector; if the selector's uniqueness cannot be proven, skip it as ambiguous. Never pass a qualified `FeatureDataset/Dataset` string unless a released native API is separately proven to support it.

### Phase C — commit to the current project

The initial safe design should stage and validate a complete map before appending it:

1. Save the staging map to a unique temporary `.rgismap` file in a plugin-controlled, validated temporary location.
2. Verify the file exists, is within the controlled location, and passes native document/schema validation where available.
3. Remove only the staging map created by this transaction and verify its removal.
4. Call `map.import` on the saved native map file to append the finished map to the user's current project.
5. Verify the appended map and its layers/groups through `info.project`; record the returned destination identity.
6. Clean up the temporary file only after successful verification. On failure, retain it only if needed for recovery and disclose the location safely in the local UI; do not expose private source paths in telemetry or sanitized reports.

This sequence avoids leaving a half-built staging map in the active project when final import succeeds. It is not an atomic multi-map transaction: each appended map is a separate commit point. A later map failure must not silently roll back earlier successfully appended maps. Report exactly which maps committed and which did not.

## 4. Rollback and fault containment

RustGIS v0.11.0 does not expose a general multi-command transaction or rollback primitive for this workflow. Therefore:

- Snapshot before-state and maintain an in-memory transaction ledger of every map/layer/group identity created by this run.
- Before each destructive cleanup, prove the target identity belongs to the transaction ledger. Never delete by display name alone.
- During staging, a failure may remove only the staging map created by the current transaction. Since `map.remove` removes its children, never use it against a pre-existing map.
- After a map has been appended, do not attempt broad rollback by deleting similarly named resources. If cleanup is supported, delete only exact transaction-created identities and only after verifying ownership.
- Restore the user's original active map after failure where the host API permits it and the original map still exists.
- If rollback or active-map restoration fails, return a distinct partial/cleanup-failed status with a recovery summary.
- Never claim atomicity. Record the exact last successful operation and the remaining state.

Fault-injection tests must cover failures after map creation, each dataset add, group creation, group parenting/order, map save, staging-map removal, final map import, post-import verification, and temporary-file cleanup. Include host timeouts, malformed responses, and process termination.

## 5. Explicitly deferred capabilities

The first implementation must not claim or silently attempt:

- Standalone table import: the existing graph resolves map-owned standalone-table references, but the current capability audit has not established a supported native table-add command with verified source semantics.
- Duplicate FileGDB dataset names or feature-dataset-parent disambiguation.
- Raster loading unless a separate native API and test prove the exact workflow.
- ArcGIS symbology, labeling, definition queries, joins/relates, selections, time settings, elevation, blend modes, or advanced scale behavior.
- Map CRS/camera/extent transfer until the APRX spatial reference and extent transformation are validated against RustGIS's coordinate conventions.
- Layout reconstruction until a license-free APRX CIM layout wrapper and element-by-element mapping are tested against the existing PAGX converter and native layout model.
- Full-project atomicity across multiple maps, styles, tables, and layouts.

These items should be counted and described in the conversion report. Do not serialize raw CIM, private names, workspace paths, connection strings, or credentials into sanitized artifacts.

## 6. Implementation sequence and acceptance gates

1. **Design gate (this document):** native API limits, permission model, preflight, append-only staging, rollback ledger, partial-commit semantics, and fault cases reviewed.
2. **Pure planner gate:** deterministic plan schema with exact source identity, operation dependencies, stable keys, unsupported-reason taxonomy, and no host mutations. Unit tests cover duplicate names, truncated catalogs, unsafe paths, malformed group trees, and ordering.
3. **Host adapter gate:** isolated fake-host tests for command requests/responses, IDs, timeouts, malformed replies, and fault injection. No real mutations.
4. **Staging map gate:** implement map/layer/group construction against a disposable test project; prove cleanup never affects pre-existing maps.
5. **Append gate:** save/import/verify one complete map into a project containing existing user content; prove existing maps/layers remain unchanged and active-map behavior is correct.
6. **Real package gate:** use the already tested package only after synthetic host tests pass; compare loaded dataset identities/counts with the verified plan. Do not expose private fixture contents.
7. **Desktop fidelity gate:** inspect map/layer order, group nesting, visibility, data rendering, CRS/camera, and warnings in RustGIS v0.11.0. Record each supported/unsupported element.
8. **Multi-map gate:** prove partial-commit reporting and recovery across multiple maps before enabling multi-map imports by default.

CI success, plan generation, catalog-name verification, or a staging artifact is not equivalent to desktop conversion acceptance.

## 7. Immediate next engineering task

Before writing a runtime host-mutation path, update the pure plan/schedule contract and tests so the plan can represent a transaction boundary and a per-map commit result without relying on display names. Then implement a fake-host command adapter with deterministic fault injection. Keep actual `host.run` mutation calls disabled until the fake-host lifecycle and rollback tests pass and the permission/command workflow is verified against the published v0.11.0 plugin contract.


### Pure planner transaction contract — implementation note (2026-12-19)

The implementation now adds a stable transaction key to each planned map, derived from the CIM `map_key`, never the display name. The generated command schedule is schema version 2 and includes one transaction record per map with operation start/end offsets, planned state, `map.import` as the proposed commit operation, non-atomic semantics, and cleanup limited to a staging map created by that transaction. A later map failure preserves earlier successful map commits.

This is still a pure schedule contract. The executor makes no host calls, the schedule remains `execution_enabled: false`, and no runtime commit state is reported as successful. New synthetic tests cover duplicate map display names and distinct stable transaction identities. Exact-head CI is pending; no test pass is claimed yet.


## Schedule contract clarification — 2026-12-19

Standalone table references may remain in the structural inventory, but the current planner/scheduler must mark resolved references as deferred with reason `native_table_add_semantics_not_verified`. They must not generate `layer.addData` operations or enter a map transaction's operation range. Unresolved or unverified references remain blocked. This reflects the explicit Phase 5 deferral above; it does not imply a native table-add capability. The schedule remains non-executing.


The planner regression also asserts the explicit deferred action/reason in its plan counts and table inventory; the scheduler regression asserts that deferred entries are emitted separately and produce no host command. This is contract coverage only, not a native table-import implementation.


## Transaction metadata validation — 2026-12-19

The schedule builder validates supplied map transaction metadata against the stable CIM map key: transaction key must be `aprx-map:<map_key>`, scope must be `single_map`, and `atomic` must be false. Malformed or contradictory transaction metadata blocks schedule construction. Regression tests cover mismatched keys and atomic/wrong-scope declarations. This validation does not execute or commit any map.


### Per-map command-range invariant

Before returning a schedule, the pure builder checks that map operation ranges are contiguous, bounded, and cover all operations exactly once. Each operation in a range must carry the owning map key and be one of the planned supported commands. Project-global/deferred resources must remain outside those ranges. A violation blocks schedule construction. Tests cover contiguous ranges and deferred standalone tables remaining outside command operations. This is a schedule-integrity guard, not a runtime transaction implementation.


## Standalone-table fixture contract — 2026-12-20

Every resolved standalone-table entry in a ready-map scheduler fixture must use the explicit `defer_table_import` action and `native_table_add_semantics_not_verified` reason. A legacy `add_table` action is unsupported and must be rejected; do not relax the scheduler to accommodate stale fixtures. The exact-head run [50556859280](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50556859280) found one remaining stale declaration in the second map of the regression fixture. Commit `5455cb64657b330a5e513b04b42a00d4b6932108` corrects it. Fresh exact-head cross-platform CI is pending; this remains a pure schedule contract with execution disabled.

## Cross-platform CI and package-integrity gate — 2026-12-20

Exact PR #5 head `063a5fe044514cc9cd203f6eac7db1` passed Windows, Linux, and macOS in [run 50557275481](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50557275481). The unified foundation suite ran 54 tests per platform. Private real-PPKX fixture coverage was skipped on all platforms because the fixture token was unavailable; it remains an open gate. All three platform artifacts were downloaded and checked: valid outer/inner ZIP integrity, 20 unique safe entries, no symlinks/duplicate paths, valid manifest and expected commands, correct platform-specific PE32+ / Mach-O arm64 / ELF64 binaries. Normalizing CRLF/LF shows all non-binary package entries are identical across platforms; only expected platform binary paths differ. Artifact hashes and detailed results are recorded in `PROTOTYPE_STATUS.md`. This does not establish RustGIS installation/runtime or project reconstruction. Keep PR #5 draft and host execution disabled.

The next engineering step is a fake-host lifecycle adapter with deterministic fault injection. It must prove staged-map ownership, append-only commit behavior, rollback limited to transaction-created resources, preservation of earlier map commits, restoration of active-map state, and failure reporting before any real host mutation is considered.
## Published RustGIS v0.11.0 command-contract audit and fake-host fixture — 2026-12-20

The published API was rechecked against tag commit `277d8b3f0a659a79931e0eb1a58276c92b3691a7`, not unreleased `main`: [navigate commands](https://github.com/opengeos/RustGIS/blob/277d8b3f0a659a79931e0eb1a58276c92b3691a7/crates/engine/src/cmd/navigate.rs), [project info](https://github.com/opengeos/RustGIS/blob/277d8b3f0a659a79931e0eb1a58276c92b3691a7/crates/engine/src/cmd/project.rs), [map save/import](https://github.com/opengeos/RustGIS/blob/277d8b3f0a659a79931e0eb1a58276c92b3691a7/crates/engine/src/cmd/items.rs), [layer add](https://github.com/opengeos/RustGIS/blob/277d8b3f0a659a79931e0eb1a58276c92b3691a7/crates/engine/src/cmd/layer.rs), and [group commands](https://github.com/opengeos/RustGIS/blob/277d8b3f0a659a79931e0eb1a58276c92b3691a7/crates/engine/src/cmd/group.rs).

Verified command facts that constrain the transaction adapter:
- `map.new` returns `{name}`, creates a case-insensitively unique name (adding a numeric suffix), and makes that map active. It does not return a persistent map ID.
- `map.activate` and `map.remove` select by map name. `map.remove` refuses to remove the project's last map; removing the active map selects the first remaining map.
- `info.project` returns the full map-name list and `activeMap`, but its `layers` and `groups` inventories describe only the active map. Layer and group entries expose map-local IDs; project-level tables are separately listed.
- `layer.addData` returns `layer` and `layers` IDs. Some supported file formats can yield multiple layers, so the APRX adapter must require exactly the expected selected FileGDB dataset result rather than assuming one ID or trusting display names.
- `group.add` returns a numeric group ID; its `parent` and `layers` inputs accept IDs. `group.setParent` accepts the group ID, parent ID or explicit null, and optional before anchor; it returns the resulting group and parent IDs.
- `map.save` accepts a path and optional map name and returns path/byte metadata. `map.import` appends map content and returns the actual imported map names; it may rename a colliding map name.

Consequences: a transaction cannot rely on a persistent map ID. It must capture the exact name returned by `map.new`, prove that name was absent from the pre-snapshot, and re-check the map inventory before any cleanup by name. Since `info.project` exposes layer/group IDs only for the active map, complete preflight snapshots require activating each existing map in turn, collecting its inventory, and restoring the original active map before confirmation. After map import, verify the actual name returned by `map.import`, activate that exact name, and verify its layer/group inventory. If an import call errors after mutating, detect the new map by inventory diff but preserve it as unverified recovery state; do not guess a cleanup target or silently delete it.

Added `tests/fake_rustgis_host.py` and `tests/test_aprx_fake_rustgis_host.py` as a test-only command-surface model. It models the published response shapes, map-name collision behavior, active-map-scoped `info.project` inventory, layer/group ID ownership, append-only map save/import, and deterministic before/after mutation faults. It is not imported by the plugin, is not included in `.rgplugin` artifacts, and does not call a real RustGIS host. Initial contract tests cover creation, activation, exact-name removal, group IDs, save/import, import collision renaming, and inventory diffs after injected failures.

This fixture is only the foundation for the next test-only transaction lifecycle runner. It does not yet prove rollback orchestration, host timeout/process termination handling, malformed-response handling, temporary-file cleanup, or real RustGIS behavior. Actual host mutation remains disabled.
## Process-plugin permission gate for future reconstruction — 2026-12-20

The published RustGIS plugin contract says project-changing commands and adding layers require the plugin's `edit` permission; local file access requires `files`. The current manifest intentionally requests only `files`, because all currently shipped importer commands are inspection/extraction/verification/preview workflows. A future command that runs `map.new`, `layer.addData`, `group.add`, `map.save`, `map.remove`, or `map.import` must request both `files` and `edit` in its manifest and clearly explain that it appends content to the current project. Do not add `edit` to the current manifest yet: no mutation path is implemented, and increasing plugin permissions requires a separately reviewed user-facing permission change. This gate is independent of fake-host test completion and desktop acceptance.

## Test-only transaction lifecycle runner — 2026-12-20

Added `tests/aprx_transaction_runner.py` and `tests/test_aprx_transaction_runner.py`. The runner accepts only a schedule explicitly marked `execution_enabled: false` and an injected fake host; it is never imported by the plugin and cannot send requests to a real RustGIS process.

The first lifecycle test set covers:
- Complete per-map staging, exact returned staging-name ownership, one selected dataset to one returned layer ID, group/layer ID mapping, map save, staging-map removal, append-only map import, imported-map inventory verification, and restoration of the original active map.
- Multiple map commits with duplicate display names; earlier successful map commits remain when a later map fails.
- Rollback limited to the transaction-created staging map; pre-existing maps remain untouched.
- Lost `map.new` response after mutation becomes `recovery_required`, without guessing a cleanup target.
- Lost `map.import` response after append becomes `imported_unverified`; the possibly committed map is preserved.
- Before-mutation cleanup failure is reported; a post-mutation remove error is checked against the exact map inventory.
- Temporary saved-map state is cleared by the test runner.

Exact PR #5 head `57bc67f7014afa5b72ba0950e84e3bec4c31428e` passed [run 50558922544](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50558922544) on Windows, Linux, and macOS. The lifecycle suite ran 11 tests per platform; the unified suite ran 76 tests with one private-fixture test skipped. All three exact-head platform artifacts passed archive, manifest, path-safety, binary-format, and cross-platform non-binary-content checks; details and hashes are in `PROTOTYPE_STATUS.md`.

This is a test-only orchestration milestone, not a host adapter or runtime reconstruction. The expanded fake-host matrix now covers before/after failures for `map.new`, `layer.addData`, `group.add`, `group.setParent`, `map.save`, `map.remove`, and `map.import`; malformed layer responses; lost post-mutation responses; post-import verification failure; simulated timeout/termination; temporary cleanup failure; rollback failure; and active-map restoration failure. Exact PR #5 head `142d4171b715ce65d237e036bac9ade8597e92c8` passed [run 50559454781](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50559454781): 22 lifecycle tests and 87 unified tests per platform (one private fixture test skipped). All three exact-head artifacts passed ZIP, manifest, path-safety, binary-format, and cross-platform non-binary-content checks; hashes are in `PROTOTYPE_STATUS.md`. This remains fake-host simulation: no real RustGIS process/IPC, desktop mutation, or visual fidelity was tested. Do not request `edit` permission or enable host mutation before separate permission review and disposable-project desktop approval.


## Expanded transaction fault matrix — exact-head CI passed (2026-12-20)

The test-only lifecycle runner now has 22 tests and passed on Windows, Linux, and macOS in exact PR #5 head `142d4171b715ce65d237e036bac9ade8597e92c8`, [run 50559454781](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50559454781). The unified suite ran 87 tests per platform with one skipped private-PPKX fixture test.

Added coverage for:
- Before/after injected failures across map creation, data-layer addition, group creation/reparenting, staging save/removal, and append import.
- Malformed layer-add responses and lost responses after mutation.
- Pre-append import failure versus post-append uncertainty; only the latter is retained as `imported_unverified`.
- Post-import inventory verification failure without deleting the possibly imported map.
- Rollback failure, simulated host request timeout/termination, temporary saved-map cleanup failure, and active-map restoration failure.
- Preservation of pre-existing maps and earlier successful map commits.

All three exact-head platform artifacts were downloaded and validated; hashes and binary/package details are in `PROTOTYPE_STATUS.md`. This does not validate real IPC, process-tree termination, desktop project mutations, feature contents, or fidelity. The private real-PPKX CI fixture remains skipped.

The fake-host lifecycle gate is now complete at the simulation level. Next gates are a separately reviewed `edit` permission escalation and an approved disposable-project desktop test plan. Do not implement or enable real host mutation before those gates. PR #5 remains draft.


## Permission and desktop acceptance review

A separate review-ready proposal is maintained in `NATIVE_APRX_PERMISSION_AND_DESKTOP_TEST_PLAN.md`. It defines the proposed `edit` + `files` permission delta (no `network`), user-facing install explanation, the not-sandboxed process-plugin limitation, required host commands, and a disposable-project success/recovery test plan. It is a proposal only: the manifest remains `files`-only, no real host mutation is enabled, and user approval is required before permission escalation or desktop mutation testing.


## Permission-plan documentation CI

The review-ready `NATIVE_APRX_PERMISSION_AND_DESKTOP_TEST_PLAN.md` and its README/design links passed exact-head Windows/Linux/macOS CI at PR #5 head `b4449c10278e6f2501ec2ab12659889c68fc93e9`, [run 50560050931](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560050931). All three artifacts passed archive/manifest/path/binary/cross-platform content inspection. The manifest remains `files`-only; the plan is not approval to request `edit` or run desktop mutations.


## Published RustGIS v0.11.0 plugin transaction boundary — critical design constraint

The v0.11.0 source audit confirms the actual process-plugin transaction semantics:

- `PluginCommand::mutates()` is true when the plugin manifest declares `edit` permission (`crates/plugins/src/lib.rs`).
- `Session::run_plugin` runs the entire plugin command inside one `guarded(label, mutates, ...)` transaction (`crates/engine/src/cmd/plugins.rs`). With `edit`, RustGIS snapshots the project once for that command.
- The bridge executes nested built-in commands as shared steps inside the outer plugin transaction (`Bridge::command`, `Session::shared_step`, `Txn::Shared`). They do not receive separate undo entries.
- RustGIS restores the outer project snapshot if the plugin command returns an error or panics (`Session::guarded_inner`, `crates/engine/src/lib.rs`).
- The default process-plugin command timeout is 120 seconds; the process is stopped on timeout/error, with a short exit grace only after a successful answer (`crates/plugins/src/process.rs`). A fatal process timeout therefore fails the outer command and rolls back all project changes from that invocation.
- A process plugin with `session: true` can make host requests between commands; each mutating between-command request is its own undo step (`Between::call` in `crates/engine/src/cmd/plugins.rs`). The current importer manifest does not set `session`, so it uses the ordinary one-shot command path.

Consequences:
1. The scheduler's per-map transaction is a **logical staging/compensation boundary**, not an independently durable RustGIS undo transaction.
2. Earlier successful maps can be retained when a later map fails only if the importer handles that map-level error, cleans or reports its exact staging state, and returns a successful plugin-command result. All successful maps from that invocation are committed together as one undo step.
3. An unhandled error, panic, cancellation, or process timeout rolls back every map change made by the outer plugin command. The current fake runner now models this distinction: a handled later-map failure preserves an earlier success; fatal process termination restores the original project snapshot.
4. File writes such as the temporary `map.save` output are outside the in-memory project snapshot. A killed process may leave its temporary file behind. Use a unique per-run directory/name and implement safe stale-temp recovery on a later invocation; never assume `finally` ran after process termination.

The expanded fake-host suite passed 24 lifecycle tests within the 89-test unified suite on all three platforms in exact PR #5 head `78fa64191f7a9df30519e34ee2f3da769d6f02f6`, [run 50560799066](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560799066). It is still a simulation; no live RustGIS process or desktop project mutation was tested.

### Architecture decision — confirmed by user 2026-12-19

**Selected: one integrated mutating plugin command with package-level undo.** The user explicitly approved this recommendation.

- A normal APRX import invocation will be one RustGIS plugin command and one undo step.
- Per-map staging/compensation remains a logical recovery boundary. A handled failure in a later map is reported in the successful command summary; previously completed maps are retained.
- An unhandled fatal process failure or timeout rolls back all project mutations from the invocation. The design does not promise independent per-map durability across that boundary.
- Do not introduce a session-plugin or multi-command workflow for independent map commits.
- This decision does not approve the edit permission, a not-sandboxed process-plugin install prompt, or real desktop mutations. Those gates remain separate and closed.

## Stale temporary map-file recovery policy

The outer project snapshot does not include files written by map.save. A process kill can therefore roll the project back while leaving a temporary map file. The test-only runner now models a recoverable ownership manifest and a conservative next-invocation cleanup policy.

Required production policy before enabling host mutation:

1. Use a dedicated plugin-owned temporary namespace and a unique, opaque run ID; never use predictable shared filenames directly under a general temp root.
2. Create the run ownership marker exclusively before the first temporary write. Record plugin owner ID, marker schema version, run ID, creation time, and the exact relative filenames the run is permitted to create. Register each intended file before writing it.
3. Use a conservative stale threshold (24 hours in the test model). Do not touch fresh or currently active runs.
4. Before deleting anything, validate the marker owner/schema/run ID, canonical containment beneath the exact plugin namespace, and a strict allowlist of direct-child temporary filenames. Require the actual file inventory to equal the marker inventory.
5. Reject symlinks, reparse points, directories, path traversal, absolute paths, unexpected extensions, unknown/unlisted files, duplicate entries, malformed markers, and ownership ambiguity. A real implementation must use no-follow/lstat-style checks and must not rely on string-prefix checks alone for filesystem containment.
6. Delete only individually validated regular files and the exact marker. Do not recursively delete a run directory. If any check or deletion fails, preserve the remaining files and report recovery required.
7. Remove the marker on normal completion only after all registered files are removed. A killed process leaves the marker for a later invocation to inspect.
8. Never remove another plugin's files, arbitrary user files, source package resources, or any file outside this namespace.

The fake-host recovery helper is a policy simulation, not a real filesystem implementation. It validates exact namespace/owner/run-ID/file-list shape and tests old versus fresh and foreign/unsafe records. It cannot validate Windows reparse points, POSIX symlinks, races, canonical path handling, filesystem permissions, or actual RustGIS temp-directory APIs. Those require a separate implementation and security review before mutation is enabled.

Exact-head CI and artifact verification for the stale-temp tests passed at importer commit c56fcc46ae46080b69382040245210494dd1a068, [run 50562152880](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50562152880). The 27 lifecycle test methods are included in the 92-test unified suite, which passed on Windows, macOS, and Linux with one private fixture test skipped per platform. The test-only model does not validate real filesystem protections or desktop behavior.


## Exact-head stale temporary recovery CI and artifact verification — 2026-12-19

The final corrected importer code head is c56fcc46ae46080b69382040245210494dd1a068. Exact-head [GitHub Actions run 50562152880](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50562152880) passed on Windows, macOS, and Linux.

- The APRX transaction lifecycle test module now contains 27 test methods, all included in the unified suite.
- The unified plugin suite ran 92 tests per platform and passed. One private PPKX fixture test was skipped on each platform because the Actions fixture token was unavailable; this is not a pass for that fixture.
- The separate helper/binary protocol suite ran 13 tests on each platform. Linux and macOS skipped 2 platform-specific tests; Windows skipped 5.
- The first run on the same code before the test-import correction failed only because the new tests referenced FakeMap without importing it. The import was added in c56fcc46; the final exact-head run passed.

All three exact-head artifacts were downloaded and inspected:
- Windows artifact 17339916171: outer SHA-256 683c4de5e2066de2268068af87b342757d318899338974ce44ac6339d41ea8f1; inner .rgplugin SHA-256 4167fc50d4a224b96a3b42a2dc4c205081da5b8170e0fe067d0e7de71d62d45f.
- macOS artifact 17339199480: outer SHA-256 3ec35afab1bc8335a307885d9256d2643d7913fcb351604418b612966c1b58f9; inner .rgplugin SHA-256 42a82509bfb3932ded8542175dc46f7ab8d2f51941e26819d124cc2d77392d83.
- Linux artifact 17338884436: outer SHA-256 407e11deb3e7a960fa29898103a15b8926440fc6814d116c9fd55484dd415c9a; inner .rgplugin SHA-256 1016ebac5d9e9f3a368febc34973242f331ce936e777e12b2a71ec0dc352fea2.

Each outer ZIP and inner plugin archive passed CRC/integrity checks. Each plugin archive has 20 unique entries, no absolute/traversal paths, and no symlinks. The 18 non-binary files match across platforms after newline normalization. The two binaries per platform are PE32+ x86-64 (Windows), Mach-O arm64 (macOS), and ELF64 x86-64 (Linux). All manifests agree: plugin ID arcgis-import, version 0.1.0, process runtime, ABI 1, minRustgisVersion 0.11.0, and files-only permission. This validates package integrity and cross-platform consistency, not runtime import or desktop behavior.

The fake-host stale-temp recovery model remains test-only. It does not validate real filesystem canonicalization, symlink/reparse-point defenses, race resistance, or actual process-plugin file cleanup. No edit permission or host mutation has been enabled.


## Desktop command time limit — critical performance constraint

The published RustGIS v0.11.0 source audit establishes a hard desktop limit for process-plugin commands:

- Process-plugin command timeout defaults to 120 seconds (crates/plugins/src/process.rs, COMMAND_TIMEOUT).
- On the desktop window thread, a command declaring a longer timeout is still capped at 120 seconds (crates/engine/src/cmd/plugins.rs, window_capped/capped_error). A longer declaration only applies in command-line/Python contexts, not the desktop app.
- Host requests execute on the window thread and a host request already running cannot be cancelled by the plugin's runtime cap. A single slow layer.addData, map.save, or map.import may therefore run into the desktop cap.
- Fatal process timeout fails the outer plugin command and RustGIS rolls back the whole project snapshot. The temporary-file ownership marker remains for later stale recovery.
- Plugin tools are not a workaround for mutating project state: tools run off the UI thread against models/copies and must not depend on the saved project state (crates/plugins/src/lib.rs).

Implications for the approved one-command/package-level-undo design:
1. The complete import, including preflight, all selected map staging, data loads, map saves/imports, verification, cleanup, and result construction, must finish under 120 seconds on desktop.
2. Do not declare a longer timeout as if it bypasses the desktop cap.
3. Add an internal stop-before-next-operation deadline with cleanup/response margin (90 seconds is a proposed initial engineering target, not a measured guarantee). This cannot interrupt a host request already in progress.
4. Preflight and desktop performance tests must use realistic and largest-supported datasets. Record elapsed time per host request and total command duration.
5. If preflight predicts that the selected work cannot safely fit, refuse before the first project mutation or ask the user to select fewer maps/datasets. If a single host call unexpectedly exceeds the cap, whole-command rollback is unavoidable.
6. Do not silently split the workflow into separate commands; that would change the approved one-undo architecture and requires a new scope decision.

This is a newly documented compatibility/performance gate. No live import command exists yet, so no performance or timing acceptance is claimed.

## Test-only execution budget model — 2026-12-19

Added `tests/aprx_execution_budget.py` and `tests/test_aprx_execution_budget.py`. The model is deliberately outside the shipped plugin and accepts only schedules with `execution_enabled: false`. It requires measured upper-bound calibration for every host command, preflight/report overhead, conservative layer-add throughput, and a defensible byte estimate for every selected layer. Missing calibration or source size fails closed; the estimator does not substitute zero or guessed values.

The lifecycle estimate includes the existing-map snapshot, map activation/inventory calls, per-map staging/save/removal/import/verification, and local temporary-file cleanup. A separate monotonic deadline guard refuses to start a host call unless its calibrated upper bound plus cleanup reserve still fits. The initial 90-second internal deadline and 15-second cleanup reserve are proposed engineering targets only; they are not measured performance claims and do not override RustGIS v0.11.0's 120-second desktop cap.

The new tests cover lifecycle call accounting, missing/invalid source sizes, missing command calibration, over-budget refusal, accepted budgets, and deadline reserve behavior. These tests do not execute a RustGIS host or integrate the guard into a production mutation path. No runtime execution, edit permission, or desktop mutation is enabled. Next: prove budget rejection occurs before the first fake-host mutation, then obtain real disposable-desktop measurements before supplying production calibration values.

### Fake-host pre-mutation budget gate — 2026-12-19

Integrated the estimator into the test-only `FakeHostTransactionRunner` as an optional preflight. When calibration is supplied, the runner makes one read-only `info.project` call to obtain the existing map count, then requires the full workload estimate to fit before taking per-map snapshots or issuing `map.activate`, `map.new`, `layer.addData`, or any other project-state command. The result includes the estimate. Three lifecycle regressions cover over-budget refusal, missing source-size refusal, and successful within-budget execution. The 11 standalone estimator/deadline tests remain separate. The per-call monotonic deadline helper is not yet wired around each fake-host request. Exact-head CI is pending; no live RustGIS command or measured desktop performance is claimed.

### Budget prototype exact-head CI and package inspection — 2026-12-19

The estimator and fake-host pre-mutation gate passed exact PR #5 head `bb0d761f79e096d2b5d14ff949db2c4fc21f51fb` in [run 50563622046](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50563622046) on Windows, macOS, and Linux. The unified suite ran 106 tests per platform with one private PPKX fixture test skipped. The 11 estimator tests and 3 pre-mutation refusal/acceptance tests are included. Preserved package importer tests: 62 passed; style converter: 5; layout converter: 4; helper protocol: 13 per platform with expected OS-specific skips.

All three exact-head artifacts passed outer/inner ZIP checks, safe-entry/manifest checks, and cross-platform comparison. Each contains 20 unique entries; all 18 non-binary entries match after newline normalization; only the two expected platform helper binaries differ. No test files are packaged. Full artifact hashes are in `PROTOTYPE_STATUS.md`.

This is still a planning/test-only gate. The private PPKX CI fixture remained skipped because `ARCGIS_FIXTURES_TOKEN` was unavailable. No real host call, measured desktop timing, project mutation, or visual-fidelity acceptance is implied.

### Source-size evidence audit — 2026-12-19

The published RustGIS v0.11.0 `info.fileLayers` implementation (`crates/engine/src/cmd/layer.rs::listed_layers`) returns a catalog `count` and dataset `layers` names for FileGDB workspaces; it does not return per-dataset byte sizes or feature counts. The APRX planner therefore cannot derive feature-level workload sizes from the current native catalog response.

The PPKX inspection inventory does retain each extracted file's relative `path` and uncompressed `size_bytes`. A defensible conservative upper bound can be computed by summing all inventory bytes beneath a matched `.gdb` workspace and assigning that workspace total to each selected layer from it. This intentionally overcounts when multiple layers share a workspace and may reject work that would actually fit; it is safer than inventing per-layer sizes. The workspace-inventory mapping helper and regression tests are the next implementation step. Do not present this bound as a measured dataset size or performance result.

### Workspace-level source-size upper bound — 2026-12-19

Implemented `workspace_upper_bounds_by_node(plan, package_files)` in the test-only budget module. It maps each selected, verified `.gdb` layer to the sum of uncompressed `size_bytes` for all package-inventory files beneath that layer's exact relative workspace. This is a conservative workspace-level upper bound, not a per-dataset size: every selected layer in the same workspace receives the same total, intentionally overcounting shared workspaces. Unsafe/escaping paths, duplicate/case-colliding inventory paths, unverified sources, missing workspaces, and absent inventory members fail closed.

The fake-host runner can now derive the byte mapping directly from the plan plus the package inspection file inventory before making its single read-only map-count request. Tests cover the workspace bound, unsafe/missing inventory, and the runner's preflight use. This does not establish actual feature-level read cost or calibrated throughput. The current native `info.fileLayers` response still provides only catalog count and names. Exact-head CI is pending; the per-call deadline guard remains separate and is not yet wired around each fake-host operation.

### Per-operation deadline guard and cleanup reserve — 2026-12-19

The fake-host runner now optionally wraps every host request in a monotonic deadline guard. Before dispatch, it requires the command's calibrated upper bound plus the remaining cleanup reserve; `layer.addData` also includes the selected layer's workspace-level byte upper bound divided by calibrated throughput. Successful calls are checked for actual elapsed time and report a distinct overrun after the host call has started. Cleanup-mode calls draw from a shared reserved pool, cannot exceed the remaining wall-clock deadline, and are limited by a conservative minimum derived from six `info.project`, two `map.activate`, one `map.remove`, and one temporary-file cleanup upper bound. A refused pre-call is distinguished from a started call so pending cleanup can safely retry only when no host mutation was attempted.

The inventory-call estimate now accounts for all success-path fake-runner inventory requests. Snapshot restoration and final/rollback restoration use the cleanup pool. New tests cover a deadline reached between requests, cleanup-pool exhaustion, actual command overrun, and insufficient cleanup calibration. Exact-head cross-platform CI is pending. This remains test-only: synthetic test calibration is not a real RustGIS timing profile, and no live host request or project mutation is enabled.

### Workspace inventory identity and provenance checks — 2026-12-19

The byte-bound mapper now cross-checks the layer's workspace against the matched source workspace, rejects duplicate selected node keys, and sums only package inventory members classified as `File geodatabase component`. This avoids deriving a source-size bound from a mismatched path or unrelated package resource. It also normalizes Windows single-backslash separators. Three additional regressions were added; exact-head CI is pending.

### Workspace-path regression fixture correction — 2026-12-20

Run 50570761595 failed on macOS and Linux because the invalid-workspace test used mismatched layer/source paths and therefore correctly hit the identity guard before the traversal guard. The fixture now uses the same unsafe path in both records. No production validation logic changed; exact-head cross-platform CI for the corrected test fixture is pending.

### Deadline and workspace-provenance exact-head acceptance — 2026-12-20

Corrected exact PR #5 head `8567d5504014df2388f8fb25b1ff86cd4f7a6720` passed Windows/macOS/Linux in [run 50570988332](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50570988332). The unified suite ran 124 tests per platform (one private fixture test skipped); preserved package importer tests ran 62 per platform with one expected warning. The 23 budget tests and 36 transaction-runner tests passed within the unified suite. All three artifacts passed archive/manifest/path-safety checks and cross-platform non-binary content comparison; hashes and binary formats are in `PROTOTYPE_STATUS.md`.

This accepts the test-only deadline and workspace-bound model, not a live host adapter, measured timing, real project mutation, or native APRX reconstruction. Keep `execution_enabled: false`, permissions `files`-only, and PR #5 draft until separate host-permission review and disposable-project desktop approval.


## Project-global table side effects and recovery reporting

The published host inventory contract exposes project-level tables separately from the active map's layer/group inventory. Therefore, every future `layer.addData` operation must compare both the active-map layer/group state and the project-global table state before and after the call.

RustGIS v0.11.0 provides the exact native primitives needed for a narrow cleanup path:

- `info.project` lists standalone tables with stable numeric IDs.
- `table.remove {"table": id}` removes a standalone table by ID; its legacy positional parameter is refused. The engine test verifies that removal is one undo step, leaves map layers unchanged, and undo restores the table. Table IDs are not reused.
- `table.remove` is a mutating command: `CommandSpec::new` defaults to `mutates: true`, and policy adds the `Edits` effect. A plugin therefore needs the `edit` permission. The enclosing plugin command takes one guarded project snapshot; nested RustGIS commands share that transaction.

The fake-host transaction model now removes at most one newly added table when its ID is absent from the baseline and present in the post-add inventory. It then verifies that the entire table inventory exactly matches the baseline. A lost removal response is accepted only when the post-call inventory proves the table is gone. Multiple added tables, removed/changed pre-existing tables, or unverifiable inventories remain `recovery_required`; no guessed repair is attempted.

This is test-only evidence. It does not establish that the published RustGIS host actually produces table side effects during `layer.addData`, nor does it implement live recovery. The importer manifest remains `files`-only; no runtime mutation or permission change is authorized. The eventual live workflow requires explicit approval for `edit` permission and disposable-project desktop acceptance.


## Map-import identity and standalone-table invariant — 2026-12-20

The published RustGIS v0.11.0 `map.import` implementation imports map objects only. When it reads a project/package, it takes `project.maps` and pushes those maps into the destination project; it does not copy `project.tables`. It calls `m.renew_instance_id()` for the imported map, but does not regenerate contained layer or group IDs. The source sample builder separately renews each layer ID when it wants that behavior. Therefore, the importer can and should compare exact staged and imported layer/group ID sets.

The fake-host transaction runner now:
- Verifies exact layer/group ID sets against transaction-owned IDs before saving the staging map.
- Verifies the exact same ID sets after importing and activating the saved map.
- Requires project-global standalone-table inventory to remain identical through map import and activation.
- Re-inspects full map/table inventory after a failed or response-lost `map.import`. Any unexpected table addition, removal, or change is reported as project-global recovery required; the imported map is preserved as `imported_unverified`, and no guessed table repair is attempted.
- Rejects boolean group IDs and verifies returned numeric group IDs against the actual staged inventory.

The deadline model now reserves for nine `info.project` reads, two `map.activate` calls, one `map.remove`, one possible `table.remove`, and one temporary-file cleanup upper bound. The extra inventory read covers a failure after `map.import` has possibly mutated the project.

This remains fake-host evidence and a source-level contract audit. It does not establish live RustGIS Desktop behavior, host timing, or native APRX reconstruction. The manifest remains `files`-only; no live mutation or `edit` permission is enabled.

Source references:
- [RustGIS v0.11.0 map import implementation](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/items.rs#L640-L710)
- [RustGIS v0.11.0 sample map and layer identity renewal](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/sample.rs#L270-L278)
- [RustGIS v0.11.0 project table inventory](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/project.rs#L1520-L1538)


## Map-name recovery and temporary-file cleanup contract — 2026-12-20

RustGIS v0.11.0 resolves map-name collisions case-insensitively by appending a numbered suffix and returns the actual imported map names. The fake-host runner now compares the response against the project inventory diff. If the response is lost or disagrees and exactly one new map is visible, the runner reports that actual inventory name while preserving the transaction as `imported_unverified`; it does not trust an inconsistent response.

Temporary map-file handling is still a fake-host model, not a live filesystem implementation. The runner tests:
- `map.save` response loss after the file is written, followed by cleanup.
- `map.import` failure before or after mutation and response loss, followed by cleanup while the process remains alive.
- Simulated process termination, where the temporary file and manifest remain tracked and a later run performs stale-run recovery.
- A response mismatch after import, where the inventory-derived map name is reported and the saved file is cleaned up.

No dedicated `file.remove`/ `file.delete` host command was found in the published RustGIS v0.11.0 command surface. A process plugin would need to remove its own temporary files using ordinary operating-system filesystem APIs. This is a trust-sensitive operation: use a dedicated private temporary directory, a durable manifest listing only files created by the current plugin, strict path-containment checks, symlink-safe validation, and exact-file deletion only. Never perform broad recursive deletion or trust paths supplied by a project/package.

### Process-plugin security and permission boundary

RustGIS documents process plugins as unsandboxed programs running on the user's computer. The manifest's `files`-only declaration is not an OS-level filesystem sandbox. Treat the process plugin as trusted executable code; its direct OS file access is not confined by the manifest.

RustGIS v0.11.0 `map.save` is a `.view()` operation with the Files effect. `map.import` is a mutating command and policy adds the Edits effect; `table.remove` is also mutating. The current manifest intentionally remains `files`-only, so the production plugin cannot invoke `map.import` or `table.remove`. Do not enable `edit` until the user explicitly approves the broader process-plugin trust boundary and a disposable RustGIS Desktop acceptance test is available.

This section records source-level constraints and fake-host evidence only. It does not prove real filesystem cleanup or live host behavior.


## Group parent and direct-layer membership verification — 2026-12-20

RustGIS v0.11.0 `group.add` creates a group with direct child layer IDs and an optional parent group ID. `group.setParent` changes the parent and may also place the group before another layer/group in the mixed Layers-pane outline. `info.project` reports each group with its ID, name, direct child layer IDs, and parent group ID.

The fake-host transaction runner now derives expected group parent IDs and direct layer membership from the schedule, verifies them before saving the staging map, and verifies them again after importing and activating the saved map. It rejects boolean/non-numeric group parent and child IDs. Regressions cover stage and import parent mismatch, direct-layer membership mismatch, and boolean parent IDs.

The published `info.project` response does not expose the complete mixed layer/group outline or sibling placement. The current runner therefore does not verify the `before` placement/drawing-order behavior. Group names and any additional outline-query capability remain a separate audit step; do not claim full group-order fidelity.

Source references:
- [RustGIS v0.11.0 group.add and group.setParent declarations/handlers](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/group.rs#L10-L35)
- [RustGIS v0.11.0 group parent and membership implementation](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/group.rs#L112-L225)
- [RustGIS v0.11.0 info.project layer/group inventory fields](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/project.rs#L1435-L1532)

This is source-level and fake-host verification only. No live RustGIS Desktop transaction or drawing-order acceptance is established.


## Group names and mixed-outline verification — exact-head test-only acceptance — 2026-12-20

RustGIS v0.11.0 `group.add` trims group names and requires non-empty text. The fake host mirrors this behavior, and the runner verifies expected names before save and after import.

`info.project` does not expose a dedicated outline array, but it exposes ordered map layer IDs plus each group's ID, direct child layer IDs, and parent ID. The test runner ports `Map::outline`/parent-chain reconstruction from those fields and derives the expected tree from the schedule's parent relationships and CIM `order_path` values. It compares the staging outline before save and the imported outline after import.

The public `CIMMap` class remarks describe relative drawing behavior (each layer draws on top of its preceding layers), and the `CIMMap.Layers` property is an array of layer repository paths. However, the property documentation does not explicitly map ascending serialized array indices to the top-to-bottom Contents-pane sequence. The Utility Network Display package oracle observed ascending serialized indices matching the screenshot's top-to-bottom sequence in that specific map. Preserve that as fixture-specific evidence; do not generalize it into a universal CIMMap direction rule. The current fake-host scheduler still models the prior bottom-to-top interpretation when translating CIM paths to RustGIS v0.11.0's top-first outline, using the previous sibling as the `group.setParent` `before` anchor and treating empty groups as a leading block in ascending CIM order. Those tests verify scheduler mechanics under that provisional model, not map-root drawing-order fidelity. **Nested-group qualification:** the public `CIMGroupLayer.Layers` property describes an ordered URI collection but does not define its direction. The fake-host tests do not establish nested-group serialized direction. Do not treat map-level class remarks or one map-root fixture as proof of nested-group order.

The fake host now uses a shared map-local layer/group ID allocator, prepends new layers, resolves group anchors to the first descendant layer, and models `place_group` block movement. Regression tests cover groups above/below loose layers, stage/import outline corruption, group anchors, and empty-group constraints.

Exact-head code commit `10c9177025c3f63250f4ca66b8d17a19a9487894` passed Windows/macOS/Linux push run [50578353994](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50578353994) and PR run [50578356998](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50578356998). The unified foundation passed 158 tests per platform (one private PPKX fixture skipped); preserved package importer passed 62 tests per platform; helper protocol passed 13 tests per platform with platform-specific skips. See `PROTOTYPE_STATUS.md` for exact artifact IDs, hashes, and package-integrity results.

### Remaining evidence and safety gates

- [x] RustGIS v0.11.0 defines `MAX_GROUP_DEPTH = 8`; the read-only planner enforces it before schedule construction, and the executor, fake host, and outline reconstruction share the same constant.
- [x] The planner rejects empty/malformed, duplicate-sibling, and parent-inconsistent `order_path` values; the executor repeats structural validation before any host operation.
- [x] Regressions cover eight-level acceptance, nine-level rejection (including a deferred group), multiple layers inside nested groups, and multiple empty groups at root and nested levels.
- [ ] Esri documents `CIMGroupLayer.Layers` as an ordered collection but does not explicitly state its direction in the public property description. The current implementation applies the CIMMap bottom-to-top assumption to nested group arrays; validate this against representative PPKX data before claiming nested-group order fidelity. The private fixture test remains skipped.
- [x] Duplicate/missing native-ID edge cases are rejected: the inventory reader requires non-negative numeric IDs and rejects duplicates; outline reconstruction rejects duplicate layer order, malformed/missing IDs, missing group-child references, and duplicate group-child membership.

Source references:
- [Esri CIMMap ordered drawing semantics](https://pro.arcgis.com/en/pro-app/3.5/sdk/api-reference/topic2824.html)
- [Esri CIMGroupLayer ordered collection](https://pro.arcgis.com/en/pro-app/3.5/sdk/api-reference/topic1991.html)
- [Esri CIMGroupLayer.Layers property](https://pro.arcgis.com/en/pro-app/3.6/sdk/api-reference/topic2001.html)
- [RustGIS v0.11.0 Map::outline and group chains](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/map/src/lib.rs#L3210-L3315)
- [RustGIS v0.11.0 shared map ID allocator](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/map/src/lib.rs#L3094-L3108)
- [RustGIS v0.11.0 group before-anchor resolution](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/engine/src/cmd/group.rs#L196-L205)
- [RustGIS v0.11.0 layer insertion](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/map/src/lib.rs#L3763-L3767)
- [RustGIS v0.11.0 place_group](https://github.com/opengeos/RustGIS/blob/v0.11.0/crates/map/src/lib.rs#L3563-L3618)

This remains a test-only contract milestone. It does not authorize production host mutation, `edit` permission, live APRX execution, or live RustGIS Desktop acceptance.


## Partial import and deferred-resource policy — 2026-12-20

A partial APRX graph must not force the importer to discard independently verified content. The pure planner exposes a deterministic `deferred_resources` inventory with resource type, stable map/object keys, classification, and reason. The schedule builder may schedule a map marked `partial`, but it emits native operations only for verified layers and supported structural groups. Ambiguous, missing, unverified, unsupported, unresolved, unreachable, and standalone-table resources remain deferred and never produce host commands. A deferred parent group causes all descendant layers/groups to remain deferred; the scheduler must not reparent descendants at the map root.

Map transactions remain independent and append-only. The implementation at source head `6d26a539047de62a1402212a3860e9afef3e1076` passed exact-head Windows/macOS/Linux push CI `50640627080` and PR CI `50640630081`; all three push artifacts were inspected for ZIP integrity, required APRX modules, files-only permissions, platform binaries, and normalized cross-platform source parity. This accepts the planner/scheduler as a test-only partial-planning milestone. The private real-PPKX test was skipped because `ARCGIS_FIXTURES_TOKEN` was not configured, so real package fidelity and nested `CIMGroupLayer.Layers` direction remain unverified. This does not enable execution: `execution_enabled=false`, `files`-only manifest, and draft PR remain mandatory.

## Process-termination and temporary-state recovery milestone — 2026-12-20

The fake-host transaction model now exercises a 20-case process-termination matrix across before/after boundaries for map creation, layer/group mutation, map save/import, active-map changes, staging-map cleanup, and exact-ID standalone-table cleanup. The outer command model must restore the original map inventory, active map, and project-global tables after process termination. Any external temporary file is constrained by an exact owner/run manifest and may be removed only after stale-run validation.

The matrix found and corrected a recovery edge case: the runner records the intended temporary path before `map.save` so a process kill cannot create an untracked file, therefore a crash before the write may leave a manifest entry for a file that does not exist. Recovery now allows missing manifest-listed files but still refuses any actual unlisted file, unsafe path, or duplicate path.

Exact-head push CI `50641945685` and PR CI `50641949417` passed on Windows/macOS/Linux at `89cfa6e499721177523b12192c90d579daf5d534`; the unified suite ran 169 tests per platform with one private real-PPKX test skipped. This is a fake-host-only safety contract, not evidence of live RustGIS Desktop behavior or enabled host execution.


## Group-depth and order-path preflight — exact-head test-only acceptance — 2026-12-20

The planner now imports the shared `RUSTGIS_MAX_GROUP_DEPTH = 8` contract from the plan module. It validates each map's complete structural layer/group inventory before returning the plan: non-empty non-negative integer paths, one-component root paths, existing group parents, exact parent-path prefixes, unique sibling paths, unique stable object keys where available, consistent declared depth, acyclic group parentage, and the published eight-level maximum. These checks apply to groups even when their references/resources are deferred. The executor independently validates the complete group inventory and checks depth before generating host operations. The fake host and `Map::outline` reconstruction use the same constant through the executor import.

Exact code head `b317d87fb2f5e262010170c334e2c8c36eca2bd5` passed Windows/macOS/Linux push CI [50643747079](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50643747079) and PR CI [50643752370](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50643752370). Each platform ran 178 unified tests; 177 passed and one private real-PPKX inspection test was skipped. All three PR artifacts were downloaded and inspected; hashes and package-integrity details are recorded in `PROTOTYPE_STATUS.md`.

This remains a read-only planner and fake-host acceptance. It does not validate the serialized direction of nested `CIMGroupLayer.Layers`, live RustGIS Desktop behavior, or native project reconstruction. Keep `execution_enabled=false`, `files`-only permissions, and PR #5 draft.


## Native ID and outline-inventory integrity — exact-head test-only acceptance — 2026-12-20

The published RustGIS v0.11.0 `info.project` response exposes numeric IDs for map layers, layer groups, and project tables. The fake-host transaction runner now rejects missing, boolean, string, negative, or duplicate IDs before dictionary construction. The test-only `Map::outline` port also rejects malformed/duplicate layer-order IDs, malformed group IDs, child references to absent layers, and duplicate layer membership. This prevents duplicate or malformed IDs from being silently collapsed while reconstructing the mixed outline.

Exact code head `d604cf7bb0e8c54e7bce859f5725550a2750604a` passed Windows/macOS/Linux push CI [50644993168](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50644993168) and PR CI [50644997113](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50644997113): 183 unified tests ran per platform, 182 passed and one private real-PPKX inspection test was skipped. Artifact IDs and hashes are recorded in `PROTOTYPE_STATUS.md`.

This is fake-host verification only. The private fixture test remains skipped; nested `CIMGroupLayer.Layers` direction and live RustGIS Desktop behavior are unverified. Keep the runtime non-executing and PR #5 draft.


**Nested-group ordering limitation:** The map-level API documents relative drawing behavior, but the serialized `CIMMap.Layers` index-to-Contents-pane direction is not explicitly mapped by the public property description and is now reported as unverified for arbitrary projects. This is not evidence for the serialized direction of `CIMGroupLayer.Layers`. The current planner applies a bottom-to-top assumption to nested group arrays as a provisional implementation choice, but the ArcGIS Pro API and CIM v3 schema only describe the group property as an ordered array of layer URIs. They do not specify top-first versus bottom-first. Therefore nested-group sibling order is not accepted as fidelity-complete. Keep it explicitly unverified until the serialized order of a real PPKX group can be compared with a known original Contents-pane order.


## Read-only preview ordering disclosure

The `preview-aprx-import-plan` response must not let a `ready` data-resolution status be mistaken for verified drawing-order fidelity. It now reports `ordering_assumptions.map_layer_array = serialized_order_preserved` and `map_layer_array_visual_direction = unverified`, and, when group layers exist, `ordering_assumptions.nested_group_array = unverified` with `nested_group_array_provisional_interpretation = bottom_to_top`. It also includes a clear limitation that nested-group order fidelity is unverified. If no group layer exists, nested group order is `not_applicable`. This is a reporting-only safeguard: the serialized child-array direction remains unchanged and provisional, no host operation is enabled, and real PPKX/Contents-pane comparison remains the acceptance criterion.
## Nested-group order disclosure — documentation-head verification — 2026-12-20

The reporting-only preview change remains at implementation head `ba850c13e8f751a53e2534af690a0af96dd3e042`. Documentation head `85e1e85fa3200df362a1ecd2d2d98c3359108d0f` passed exact-head PR CI [50676594795](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50676594795) on Windows, Linux, and macOS. The 3 platform artifacts were inspected: all archives are valid; each package contains 20 entries and 15 Python files that parse; manifests retain ABI 1, RustGIS 0.11.0 minimum, process runtime, files-only permissions, and three non-mutating commands; all 18 common non-binary entries match after line-ending normalization.

This confirms the report disclosure and package integrity only. The private real-PPKX test was skipped because the Actions fixture token is absent. No serialized nested-group direction has been established, and the provisional bottom-to-top interpretation must not be treated as accepted. The next gate remains a real PPKX comparison against a known original Contents-pane order. Keep host execution disabled and PR #5 draft.


## External documentation check — nested Contents-pane semantics — 2026-12-20

A targeted review of Esri's ArcGIS Pro 3.7 user documentation adds context but does not resolve the serialized child-array direction:

- Esri's [Contents pane documentation](https://doc.esri.com/en/arcgis-pro/3.7/help/mapping/map-authoring/contents-pane.html) defines the visible drawing-order list as top-down: layers at the top draw above layers below, and the drawing order is preserved when the project is saved.
- Esri's [group-layer documentation](https://doc.esri.com/en/arcgis-pro/latest/help/mapping/layer-properties/work-with-group-layers.html) says group sublayers may be in any order and that drawing order still applies. This confirms that nested sibling order is meaningful and user-configurable; it does not state whether the serialized `CIMGroupLayer.Layers` array is top-first or bottom-first.
- The [CIMGroupLayer API property description](https://pro.arcgis.com/en/pro-app/3.6/sdk/api-reference/topic2001.html) describes `Layers` as an ordered collection but does not define its direction.

**Conclusion:** visible ordering semantics are documented; the serialized direction mapping remains unknown. Do not infer it from the word “ordered”, from the map-level `CIMMap.layers` rule, or from a synthetic fixture whose expected order was authored to match the implementation. The current bottom-to-top nested interpretation remains provisional.

The evidence gate for claiming nested-group fidelity is a real serialized nested-group sequence compared with a known expected Contents-pane sequence from an existing reference (for example, a source-project screenshot or recorded order). This is a maintainer fidelity-evidence gate, not a requirement that users install or run ArcGIS Pro, and it must not become a runtime dependency or prerequisite for the license-free workflow. If no suitable reference is available, preserve the sequence and report its interpretation as unverified rather than asserting fidelity. No code, planner, or host-execution behavior changes in this documentation update.

## Official fixture provenance and screenshot evidence review — 2026-12-21

Both private acceptance-fixture filenames were traced to official Esri tutorial material:

- `Make_a_layout.ppkx` corresponds to Esri's [Make a layout quick-start tutorial](https://doc.esri.com/en/arcgis-pro/latest/get-started/add-maps-to-a-layout.html). Its tutorial identifies the ArcGIS Online item as “Make a layout”, owned by `ArcGISProTutorials`; the item is `e17cdd54fe5b4cac9d84ecbfbd1ec159`. The public tutorial's Contents-pane screenshot (the “Contents pane with legend elements expanded” image) shows the *layout* hierarchy—Layout Landscape, Legend, Buildings/Parks, and Map Frame—not the Central Wellington map's layer tree or a nested group.
- `Stormwater_Utility_Network.ppkx` corresponds to Esri's [Get started with ArcGIS Utility Network for stormwater tutorial](https://learn.arcgis.com/en/projects/get-started-with-arcgis-utility-network-for-stormwater/). The tutorial links the package as an ArcGIS Online item `b279eb6f6f2140048b371cc3564c200a`. Its Contents-pane screenshot shows the GPS Points layer and its symbology; the tutorial text separately refers to a Dirty Areas layer under Stormwater Utility Network, but the published screenshots do not show that group's complete expanded child sequence.

These sources establish fixture provenance and provide useful package-specific context, but neither published tutorial exposes a known complete nested `CIMGroupLayer.Layers` sibling sequence alongside its original expanded Contents-pane order. They therefore do **not** resolve top-first versus bottom-first serialized direction. Do not use a layout-element screenshot, a map screenshot without its layer tree, or a partial Contents-pane crop as the expected-order oracle.

The real-fixture fidelity gate remains: inspect a real serialized nested group and compare it against a known complete original Contents-pane sequence for that same map/group. If a suitable authoritative screenshot or recorded order is unavailable, retain the raw serialized order and keep the interpretation explicitly unverified. This evidence review does not require ArcGIS Pro as a user runtime dependency and does not change code, planner behavior, execution state, or manifest permissions.

## Private-fixture inspection gate update — 2026-12-21

The user has configured the unified repository's read-only private-fixture Actions secret. The next exact-head CI run will emit fixed-schema aggregate counts only (including group-layer and nested-reference counts) and assert privacy flags before logging. Earlier runs skipped fixture checkout because they predated the secret configuration. Do not interpret those skipped tests as real-fixture evidence.

A successful sanitized report may establish that a package contains group layers and nested references. It does not prove the direction of serialized `CIMGroupLayer.Layers`; the planner must remain provisional until a complete same-map expected Contents-pane sequence is independently available. No host mutation or desktop prerequisite is introduced by this fixture test.

 
## Fixture-enabled test schema correction — 2026-12-21

The first fixture-enabled PR attempt successfully checked out the private fixtures, then exposed a stale test assertion: the package format is stored at `package_report["inspection_summary"]["archive_format"]`, not at the package-report root. The failure occurred before APRX graph assertions and is not evidence of a parser failure. The assertion has been corrected to match the existing report schema. The sanitized aggregate output and privacy assertions remain unchanged. Fresh exact-head push/PR CI must rerun all platform jobs before any fixture findings are accepted.

 
## Real private-fixture structural results — 2026-12-21

The first corrected fixture-enabled run has now exercised the private PPKX fixtures. Both Linux and Windows jobs passed in both exact-head runs:
- Push run [50823828554](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50823828554)
- PR run [50823836815](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50823836815)

For each successful job, the package inspection suite ran 13 tests and the unified plugin foundation suite ran 184 tests. The private fixture checkout, preserved package importer test, and unified plugin foundation test all succeeded. The privacy assertions passed before aggregate output was emitted. The macOS jobs remained queued at the time of this update, so neither workflow is yet a completed three-platform pass.

The sanitized fixed-schema output is identical on Linux and Windows:
- Fixture index 1: 2 projects, 2 maps, 24 layer-tree nodes, 0 group layers, 0 nested map-layer references, 24 resolved references, 0 unresolved references.
- Fixture index 2: 2 projects, 4 maps, 12 layer-tree nodes, 0 group layers, 0 nested map-layer references, 12 resolved references, 0 unresolved references.
- Fixture index 3: 2 projects, 2 maps, 72 layer-tree nodes, **12 group layers**, **46 nested map-layer references**, 72 resolved references, 0 unresolved references.

This confirms that one real private fixture exercises actual nested group structures and that all counted map-layer references in the aggregate report resolved. The report intentionally omits fixture names, project/item names, archive member paths, workspace paths, connection strings, dataset names, and raw CIM. Do not infer any private content from these aggregates.

**Evidence boundary:** this establishes structural coverage only. It does not establish whether serialized CIMGroupLayer.Layers indices correspond to top-first or bottom-first Contents-pane order. No independent complete same-map expected Contents-pane sequence has yet been obtained. Keep the planner's nested ordering provisional; do not alter reconstruction ordering based on these counts. Keep PR #5 draft, host execution disabled, and manifest permissions files-only.

**Remaining gates:** (1) allow both macOS jobs to run and confirm all three platform results; (2) if a complete same-map expected visual sequence can be sourced independently, compare it with the serialized sibling order. No ArcGIS Pro installation, license, or local desktop testing is required from the user.

 
## Sanitized group-child multiplicity follow-up — 2026-12-21

The first real-fixture aggregates confirmed nested groups but did not distinguish groups with one child from groups with multiple siblings. The graph summary now adds privacy-safe aggregate statistics only: a histogram of immediate child counts per CIMGroupLayer, the number of groups with multiple children, and the maximum child count. It groups records internally by project-local object identity but emits only counts; no names, paths, object identifiers, CIM, or serialized child lists are included. A synthetic regression test verifies the counts and confirms the summary remains free of fixture names and paths.

The private fixture CI test includes these new aggregate-only fields. The next exact-head push and PR runs will reveal whether the real fixture contains groups with multiple children, which determines whether it can exercise sibling-order fidelity once a same-map Contents-pane oracle is available. These counts still cannot establish top-first versus bottom-first order. Keep nested planner interpretation provisional, PR #5 draft, host execution disabled, and manifest permissions files-only.

 
## Aggregate group-child statistics wiring — 2026-12-21

The aggregate-only group-child statistics are now propagated from per-project graph summaries into the package-level APRX graph report. The package inspection test reads only the package-level aggregate fields. This closes the report wiring between the graph summarizer and the PPKX fixture test; no per-group identity, names, paths, or order arrays are exposed.

 
## Graph-summary privacy assertions — 2026-12-21

The fixture test now explicitly checks every APRX graph-summary privacy flag (project/item names, member/workspace paths, connection strings, dataset names, and raw CIM) before printing the aggregate group-child statistics. Existing package-level and import-plan privacy checks remain in place. This makes the sanitized group-child histogram gate fail closed if any graph-summary privacy contract changes.

 
## Group-layer type coverage correction — 2026-12-21

The first multiplicity report showed an empty child histogram even though the native import plan counted 12 group layers. The reason was a scope mismatch in the new statistic: it initially counted only exact CIMGroupLayer nodes, while the planner classifies any CIM layer type containing "GroupLayer" as a group. The aggregate calculation now covers all such group-layer types and reports a type-count histogram as well as child-count multiplicity. The synthetic test covers both CIMGroupLayer and CIMSubtypeGroupLayer, verifies a two-child and a one-child group, and asserts the aggregate contains no private names or paths. This is a statistics-scope correction, not a change to parsing or planner ordering.

 
## Group-layer type histogram aggregation — 2026-12-21

The package-level report now also aggregates the group-layer type histogram from each APRX graph summary, so the private-fixture test can distinguish CIMGroupLayer from other recognized GroupLayer types without exposing object names or paths. The per-project child histogram, multi-child count, and maximum child count continue to aggregate as counts only.

 
## Group aggregate consistency assertions — 2026-12-21

The private-fixture test now verifies that the number of recognized group-layer instances in the graph type histogram matches the import plan's group-layer count. It also verifies that the child-count histogram accounts for all nested map-layer references. These aggregate consistency checks run before the sanitized line is printed and do not expose per-group details.

 
## Allowlisted group-layer type labels — 2026-12-21

The sanitized group-layer type histogram now emits only the fixed labels CIMGroupLayer, CIMSubtypeGroupLayer, or OtherGroupLayerType. Unknown type strings are never copied into CI output, because CIM type fields are parsed from fixture content and must not be treated as inherently trusted. A regression test supplies a deliberately sensitive unknown type/object identity and confirms that only the fixed bucket is emitted.

 
## Group-child versus all nested-reference accounting — 2026-12-21

The graph parser also traverses nested layer collections that are not group layers (for example, composite-layer definitions). Therefore the group-child histogram must not be compared directly with the total nested map-layer reference count. The graph summary and package report now expose a separate aggregate group-child reference count, and the histogram consistency assertion compares against that value. Total nested references remain reported separately. This avoids treating every nested CIM layer collection as a group layer.

 
## Fixture-enabled aggregate results and evidence boundary — 2026-12-21

Importer head `5928ba5ba089726a34d0ebbf833b963b61c7f611` completed the push workflow successfully on Windows, macOS, and Linux in [run 50827680534](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50827680534). Every platform successfully checked out the private fixtures, passed the package inspection suite (13 tests), and passed the unified plugin foundation suite (184 tests). The same-head PR workflow [run 50827693106](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50827693106) passed Linux and Windows; macOS was still queued at the time of this update. The all-platform push result is the completed validation for this exact code head.

Sanitized aggregate results, identical across completed platform jobs:
- Fixture index 1: 0 group layers; 0 nested references; 24 resolved map-layer references.
- Fixture index 2: 0 group layers; 0 nested references; 12 resolved map-layer references.
- Fixture index 3: 12 group-like layers, all typed as CIMSubtypeGroupLayer; 46 group-child references; 46 nested map-layer references; 72 resolved references; 0 unresolved references.
- Group child-count histogram for fixture index 3: 1 child × 2 groups; 2 children × 4 groups; 3 children × 2 groups; 5 children × 2 groups; 10 children × 2 groups. Ten of the twelve groups have multiple children; maximum child count is ten.
- No regular CIMGroupLayer instances were found in the current fixture set.

The fixture test checks all graph-summary, package, and import-plan privacy flags before logging. It also verifies that group-type counts reconcile with the import plan and that the child-count histogram reconciles with the group-child reference count. Logs contain only fixed aggregate values and allowlisted type labels; no private project/item names, filenames, paths, connection strings, dataset names, object identifiers, or raw CIM are emitted.

**Evidence boundary:** this confirms real CIMSubtypeGroupLayer child structures and exercises multi-child nested ordering data. It does not establish serialized sibling direction relative to the original Contents pane, and it does not test ordinary CIMGroupLayer. Keep the planner's nested ordering provisional; do not change it from these counts.

**Potential next evidence fixture:** Esri's public [Configure a map for ArcGIS Utility Network tutorial](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/) provides a same-map screenshot of an expanded subtype group with two children in its initial project. The linked [Utility Network Display project package](https://arcgis.com/sharing/rest/content/items/7b4ffab427e4486582049184b062d9ce/data) is a promising additional fixture because the tutorial's screenshot documents the original group's visible child sequence before subsequent edits. It would provide a concrete subtype-group visual oracle if added to the private fixture repository. No ArcGIS Pro installation or manual user testing is required.

 
## Optional same-map subtype-group visual-oracle test — 2026-12-21

A conditional regression test is ready for the public Esri Utility Network Display project package. When the package is present in the private fixture checkout, the test intercepts the in-memory graph analyzer, selects the documented Structure Line CIMSubtypeGroupLayer, and compares its serialized direct-child sequence with the initial Contents-pane screenshot sequence (Unknown, Pipe Casing). It emits no group names, child names, paths, object identifiers, or raw CIM; failures use fixed generic messages. It skips cleanly until the optional package is added. Full package extraction remains prohibited.


## Utility Network Display visual-oracle fixture availability — 2026-12-21

The public Esri Utility Network Display project package is now present in the private fixture repository's `main` branch (fixture-repository commit `a5c746e774dc15092514e6f7ecac34ccfbec9a7f`). The importer visual-oracle test was included at code head `104a0c63ee450851139d401f898bbdf8c51eb799`, but the first push/PR runs for that head began before the fixture-repository commit and therefore checked out an earlier fixture snapshot. The Windows and Linux logs confirm that the optional visual-oracle test skipped because the package was absent from that checkout; those runs do not validate the screenshot comparison.

The same runs did successfully check out the private fixtures and pass the existing package inspection and unified foundation tests. Their sanitized aggregate findings remain unchanged: 12 CIMSubtypeGroupLayer instances, 46 group-child references, ten multi-child groups, and zero unresolved map-layer references in the previously analyzed fixture set. No ordinary CIMGroupLayer instance was found in that set. These structural results do not establish serialized sibling direction.

**Next gate:** trigger fresh exact-head push and PR CI after this fixture addition is visible on `main`; confirm the visual-oracle test runs rather than skips and compare the serialized direct-child sequence with the published initial Contents-pane sequence. Keep private fixture data out of logs/artifacts, keep planner ordering provisional, PR #5 draft, host execution disabled, and manifest permissions files-only.

## Subtype-group visual oracle: repeated map-instance resolution — 2026-12-21

At importer head `5c96e6450ce467457a7c579482d5047b3feb9ae8`, the optional Esri Utility Network Display visual-oracle test was corrected to resolve the documented group by its ordered direct-child signature rather than requiring exactly one occurrence across the complete captured graph set. Repeated map instances are acceptable only when all matching instances agree; no candidate or conflicting signatures still fail with sanitized aggregate counts. The production parser and ordering algorithm were not changed.

The exact-head push workflow [50831553102](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50831553102) and PR workflow [50831566926](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50831566926) have passed Linux and Windows. Both completed jobs ran the visual-oracle test successfully, passed the 13 package-inspection tests and 185 unified foundation tests, and checked out the private fixture repository. The Linux logs confirm the optional oracle executed and passed rather than skipped. The macOS jobs were still queued at documentation time; do not describe this as an all-platform pass until they complete.

The new fixture (index 4) reports 14 group-layer instances: 2 CIMGroupLayer and 12 CIMSubtypeGroupLayer; 108 group-child references; 14 groups with multiple children; maximum child count 23; 130 resolved map-layer references; zero unresolved references. These are sanitized aggregate counts. The visual oracle separately verifies the documented subtype-group child sequence `Unknown`, `Pipe Casing` against the published initial Contents-pane screenshot. This is evidence for that subtype-group case only; it does not establish ordinary CIMGroupLayer sibling order. Keep the general planner ordering provisional and unchanged. PR #5 remains open, draft, and unmerged; no ArcGIS Pro, ArcPy, Esri license, or desktop test was used.


### Candidate ordinary-group visual oracle identified — 2026-12-21

A promising candidate is Esri's [Explore imagery — Temporal resolution tutorial](https://learn.arcgis.com/en/projects/explore-imagery-temporal-resolution/). Its instructions link the downloadable `Temporal_resolution.ppkx` package (ArcGIS item `b092d1ac4f5b456a939e9841ce334c2f`), state that the package opens with the Prey Lang map selected, and then direct the reader to inspect the expanded Time series group. The linked initial Contents-pane screenshot shows four direct children in this visible order: PS - Today 03-02-2026.tif; PS - Suspicious road activity 02-02-2021.tif; PS - Legal deforestation starts 04-29-2020.tif; PS - Pre-deforestation 01-04-2020.tif. This appears to pair an initial-state screenshot with its downloadable project package, making it a stronger candidate than the rejected Madrid Solar example.

This candidate is NOT yet an accepted oracle. The package bytes have not yet been obtained/inspected in this environment, so the group has not been confirmed as an ordinary `CIMGroupLayer`, and no serialized child order has been compared. Do not change production ordering. Next gate: obtain the exact public package, parse the matching Prey Lang map, confirm the Time series layer type and direct-child references, then compare the ordered child names against the screenshot. If package access or exact map matching cannot be established, record the candidate as blocked and keep ordering provisional.


### CI state correction after documentation commits — 2026-12-21

The prior exact-head runs at importer commit `5b79045af3ad9eaa36fb972dfa66a79673497aad` have now completed with the macOS jobs **cancelled**, not passed. Push run `50834256605`: Linux and Windows succeeded; macOS cancelled. PR run `50834267245`: Linux and Windows succeeded; macOS cancelled. Logs from all four successful jobs confirm the subtype visual-oracle test passed, 13 package-inspection tests passed, 185 unified foundation tests passed, and the private fixtures were checked out. The sanitized fourth-fixture summary includes 2 ordinary `CIMGroupLayer` and 12 `CIMSubtypeGroupLayer` instances, 108 group-child references, 130 resolved map-layer references, and zero unresolved references.

The importer branch's current PR head is now `9a2d6a8ee8d1081d5751600a19563091708a9525`, after documentation-only updates that record the new ordinary-group candidate. No push or pull-request workflow run is currently associated with this latest documentation head. Thus, the successful Linux/Windows evidence belongs to the earlier code/documentation head, and the macOS gate remains unverified. Run fresh push/PR CI at the current head before treating the full cross-platform gate as complete. PR #5 remains open, draft, and unmerged; host execution disabled; manifest permissions files-only.


## Ordinary CIMGroupLayer order confirmed by Temporal Resolution package — 2026-12-21

The user supplied the original `Temporal_resolution.ppkx` directly in this conversation (187,148,557 bytes). It was inspected locally without uploading the package to GitHub. The 7-Zip archive contains both `p20/Temporal_resolution.aprx` and `p30/Temporal_resolution.aprx`. Both representations identify the `Prey Lang` map and an expanded ordinary `CIMGroupLayer` named `Time series`.

In the ArcGIS Pro 2.9 XML representation, the Prey Lang map references the Time series group and its `CIMGroupLayer.Layers` array resolves in this exact order: (1) PS - Today 03-02-2026.tif; (2) PS - Suspicious road activity 02-02-2021.tif; (3) PS - Legal deforestation starts 04-29-2020.tif; (4) PS - Pre-deforestation 01-04-2020.tif. In the ArcGIS Pro 3.0 JSON representation, `Prey_Lang/New_Group_Layer.json` has `type=CIMGroupLayer`, `name=Time series`, and the same four ordered `layers` references. All four references resolve to the same four child layer names in the same order.

This is a same-package, same-map comparison against the tutorial's initial Contents-pane screenshot, which shows those four Time series children in that same top-to-bottom order. It establishes that for this ordinary CIMGroupLayer case, the serialized child array's ascending index order matches the displayed Contents-pane order. It is not a universal guarantee for every CIM collection or unsupported group subtype; retain type-aware handling and do not reverse the ordinary group array. The current graph analyzer already enumerates array indices and sorts direct child references by ascending index, so no production algorithm change is required for this case.

The package's raster and other data members were not extracted or inspected. Only the two embedded APRX project files and item metadata were read; no raw project content or connection details were emitted to CI or repository artifacts. This local source evidence is not yet a CI regression fixture because the full PPKX is too large for the fixture repository. Next: add a compact, sanitized regression fixture or test representation that exercises the ordinary-group array ordering without storing the full package; rerun CI on the updated PR head. Keep PR #5 draft/open/unmerged, host execution disabled, manifest permission files-only, and retain license-free inspection constraints.


## Ordinary CIMGroupLayer ordering regression coverage — 2026-12-21

A compact, sanitized synthetic APRX regression test has been added at importer commit `3eec5e54d81c6f411df47f7f97c710435cb39066`. It constructs a minimal ZIP-based APRX with one `CIMMap`, one ordinary `CIMGroupLayer`, and four child-layer references, then exercises the production `analyze_aprx_graph` parser and asserts that resolved direct children retain the serialized array's ascending index order. The test fixture uses neutral synthetic names and contains no source-package paths, connection details, raster data, object identifiers, or raw source CIM. It is a compact regression representation of the independently inspected same-project Esri tutorial oracle, not a copy of the 187 MB package.

The test addition does not change production ordering behavior. The exact-package evidence remains limited to the inspected ordinary-group example: ascending serialized child-array order matched the initial Contents-pane order for that map. Do not generalize this to every CIM collection or group subtype.

**Validation status at this documentation update:** PR #5 remains open, draft, and unmerged. The new test commit is awaiting fresh exact-head push and pull-request CI. The prior documentation head `d587eac2ac1ce76bfd4359de34260fd53ec2c7e3` passed all three push and PR platform jobs; its CI cannot validate this newly added test. Keep host execution disabled, manifest permission files-only, and all ArcGIS Pro/ArcPy/Esri-license dependencies out of the primary workflow.


## Verification note — current installable test artifacts (2026-12-21)

The APRX inspection implementation at head `3452d8902fb067f02905dc7cb7711f1ddae9aa45` passed exact-head push and PR CI on Windows, Linux, and macOS (runs `50839301021` and `50839313619`). The PR-run platform artifacts were downloaded and inspected: each contains the expected APRX reader/graph and import-plan modules, 15 syntactically valid Python files, platform-specific converter binaries, and a manifest requiring RustGIS `0.11.0` with `files` permission only. Targeted package scans found no known private fixture identifiers or token-shaped credentials. These are CI-built test artifacts only; they do not establish native desktop execution, data conversion, or visual fidelity. PR #5 remains draft/open/unmerged, host execution disabled, and no permission escalation is authorized.


## Exact-head push CI gate closed — 2026-12-22

The push workflow for importer head `07a968198745f5644c4872a2a5fbdb51762096fb`, [run 50922304586](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50922304586), completed successfully on Windows, Linux, and macOS. The previously cancelled macOS job was rerun individually and passed (job `157203519592`); the latest run-attempt jobs show Windows `157203521684` and Linux `157203602409` successful as well. The exact-head PR workflow `50922309140` had already passed all three platforms and its artifacts were structurally inspected as documented above.

This resolves the CI scheduling/cancellation issue only. It does not establish native host execution, project reconstruction, real-world conversion, or visual fidelity. Keep PR #5 open/draft/unmerged, host execution disabled, and the manifest files-only.


## RustGIS v0.12.0 compatibility boundary — 2026-12-22

A source comparison of RustGIS v0.11.0 and v0.12.0 confirms that the plugin ABI remains version 1 and that the native commands used by this design remain present in both tags: `map.import`, `layer.addData`, `group.add`, `group.move`, `group.set`, `group.scaleRange`, `group.setParent`, `layer.group`, `layer.move`, and `info.project`. The inspected group-parent/move and layer-move command implementations retain the same behavior across the two tags. The v0.12.0 plugin permission model also retains the same three permission values; this importer must continue requesting only `files`.

RustGIS v0.12.0 adds native package handling to `layer.addData`: the preparation stage detects supported package paths and delegates unpacking and dataset reads to the native package workflow. RustGIS v0.11.0's `layer.addData` explicitly refuses Esri packages. This newer behavior is not available to the current PR #5 minimum-version contract and is not required by the license-free APRX reconstruction design.

The v0.12.0 native package workflow adds contained datasets but drops project-document resources (including APRX, MAPX, LYRX, PAGX, MXD, and LYR). It therefore cannot supply map/document reconstruction, CIM group hierarchy, serialized ordering, project metadata, or fidelity. Keep package data extraction and project reconstruction as separate stages. Do not pass an APRX as project JSON to `project.openText`; that command accepts RustGIS project JSON, not ArcGIS project documents.

Design decision: keep the current v0.11.0 target and base the first reconstruction-plan contract on the v0.11.0 commands already identified above. A future v0.12.0 minimum-version change requires explicit approval and a separate runtime compatibility test; source-level API similarity is not runtime proof.


## Nested-group ordering oracle candidate — 2026-12-22

The Utility Network Display tutorial provides a second same-package visual-oracle candidate for nested ordinary groups. Its Contents-pane screenshot shows the hierarchy `Water Utility Network` → `Dirty Areas` and five children under `Dirty Areas` in visible order: `Disabled`, `Dirty`, `Error`, `Dirty and Error`, `Subnetwork Error`. The screenshot occurs after the tutorial adds/reorders a separate Water Line layer; it does not instruct the user to reorder the Dirty Areas children before the screenshot. See [the tutorial steps and screenshot references](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/).

A sanitized fixture test was added at importer commit `b63134cae05e7b6aee41c7c9379899d91d5153d5`. It resolves the parent/child pair in the same map, emits only fixed type buckets (ordinary, subtype, other group, other), requires all five direct child references to resolve, and compares ascending serialized child-index order against the visible sequence. It tolerates repeated occurrences only when all produce the same signature and emits no fixture-specific identifiers. The initial ordinary-only filter found no candidates; group type is therefore not assumed.

Status remains pending until exact-head three-platform push and PR CI complete with the private fixture checkout. A successful test will establish the direction for the exact nested group type and package example reported by the sanitized type buckets; it will not justify generalizing to every CIM collection or subtype. No production ordering change is included.


### Nested-group visual-oracle name diagnostic — 2026-12-22

The first broadened test still found zero target/parent name matches in the parsed graph. The next refinement at importer commit `0522129b53f13fe6fe33cb52e4db5b4168962f08` normalizes labels (case-folding and stripping punctuation/spacing) and emits only aggregate counts for matching target/parent label tokens. This distinguishes name-normalization mismatch from absent map references without exposing private fixture names. The test remains pending; no group-type or order conclusion is supported yet.


### Nested parent-group ordering oracle — 2026-12-22

The Dirty Areas screenshot candidate was rejected for this package because the sanitized graph diagnostic found no corresponding map-layer reference; no inference is made about utility-network internal sublayer storage. The replacement oracle uses the tutorial's initial-state Contents-pane screenshot at step 4, before edits. It shows `Water Distribution Editor` expanded with eight direct children in order: Light Gray Reference, Water Utility Network, Water Device, Water Assembly, Water Junction, Structure Junction, Structure Line, Water Networks. Structure Line is itself visibly expanded and its child order is independently checked by the existing subtype-group oracle.

Test `test_utility_network_display_nested_parent_group_order_matches_esri_tutorial` was added at importer commit `14300636327776d16cbb52dc4e0185c9c2d778cf`. It compares the parent group's serialized child order, requires Structure Line to be a group-layer child, and emits only sanitized counts/type buckets. The candidate remains unaccepted pending exact-head three-platform push and PR CI. No production ordering change is included.


### Nested parent-group candidate matching refinement — 2026-12-22

The first parent-label matcher found no candidate parent names in CI, although the separate Structure Line subtype oracle and sanitized group summaries showed that the fixture contains group references. The test now resolves the parent through the parent-reference fields of the already-verified Structure Line child, rather than assuming the Contents-pane label is the CIM layer name. Importer commit: `ef459d6dd997f0db10ac1ad475b2e7685e5cf207`. It still requires the exact eight-child signature and compares ascending serialized order with the initial screenshot. Pending exact-head CI; no production ordering change.


## APRX layer-order evidence boundary — 2026-12-22

Ordering evidence is currently limited to two independent visual oracles: the ordinary `Time series` group in the Temporal Resolution package and the `Structure Line` subtype group in the Utility Network Display package. The nested eight-child parent group shown in the Utility Network Display tutorial remains provisional. An initial child-anchored lookup found two Structure Line instances but no parent references in the graph; this was a candidate-identification failure, not an order mismatch. The revised test searches for the full eight-child direct-child signature across group-layer instances and must pass exact-head Windows/Linux/macOS CI before that one example is accepted. Do not generalize ordering behavior across group types or change production ordering from provisional evidence. The parser's serialized `layer_order_path` is an observed source sequence, not yet a universal Contents-pane ordering rule.


### Nested APRX parent-group oracle: latest evidence boundary — 2026-12-22

The signature-based parent test has found two fully resolved eight-child candidate groups in the Utility Network Display package, but neither candidate's eight parsed child names matches the tutorial screenshot labels. Both candidates have eight unique child names; all 16 child objects are currently represented as `CIMFeatureLayer`, and the graph does not identify Structure Line as a group-layer child of either candidate. Therefore reference resolution succeeds for these candidate groups, but their identity as the screenshot's Water Distribution Editor group is unproven. This is a candidate-identification/name-mapping failure, not an ordering mismatch. Do not alter the expected screenshot sequence or infer a nested ordering rule from these candidates.

A diagnostic-only test update at importer commit `ebc8e7822d881d9e78ce6a69be3a512b74fe5af0` adds sanitized map-name, parent-label, target-map candidate, and direct CIM field-presence counters. Exact-head CI is pending. Continue to keep names and raw CIM out of CI output and preserve the separation between the Temporal Resolution ordinary-group oracle, the Structure Line subtype oracle, and this still-provisional nested-parent oracle.


### Nested APRX oracle: map identity and display-label evidence — 2026-12-22

Exact-head Linux CI for diagnostic commit `ebc8e7822d881d9e78ce6a69be3a512b74fe5af0` confirms the graph contains two map-name values, but neither equals the assumed tutorial title `Utility Network Display`; none of the 14 candidate group references is associated with that assumed map-name string. The two complete eight-child candidates are fully resolved and have eight unique names each, but their child names do not match the screenshot labels. All 16 candidate children are `CIMFeatureLayer`; no Structure Line group child was found. The current test therefore has not identified the screenshot's parent group and cannot establish nested ordering. The map title may be a tutorial/UI label rather than the CIM map `name`; verify map object fields before using it as an identity key.

Commit `5ac74d34ae4438a568f78babf61a61865220c2e6` adds aggregate-only comparisons for map/group object field presence and child `name`, `description`, and `uri` against the expected labels. Exact-head CI is pending. No production ordering changes are justified by current evidence.

### Nested parent-group oracle: all-node label search — 2026-12-22

At importer head `70c1769dfedf0a40b3af63e76b58712337417776`, exact-head push/PR Linux logs again showed the same candidate-identification failure: 14 group references, two fully resolved eight-child groups, no screenshot-label matches in the tested candidate child fields, and no support for the assumed map-name identity. Windows passed; macOS was queued at the last poll. No ordering mismatch has been observed because the correct screenshot group has not been resolved.

Test-only importer commit `fe4542be1ccaba5f3d517410a9b43401ecd00730` now searches all CIM nodes for the expected visible labels, grouping aggregate exact and substring match counts by CIM type and selected textual field. This tests whether labels live in related layer-document/definition objects instead of the currently resolved feature-layer nodes. CI output remains aggregate-only. The parser's production graph, child-reference traversal, and ordering behavior are unchanged. Do not infer a parent identity from a map title, candidate child count, or unrelated label occurrence; use the next exact-head CI result to determine whether the expected labels exist elsewhere in the parsed CIM graph. The eight-label screenshot order remains provisional.

### Mixed CIM layer types identified for the tutorial labels — 2026-12-22

Exact-head CI at importer head `30b8c639a157ae52c346fedad6edc59299d14362` established that all eight expected tutorial labels are present in the parsed CIM graph. Their matching object types are heterogeneous: `CIMVectorTileLayer`, `CIMUtilityNetworkLayer`, several `CIMSubtypeGroupLayer` instances, and `CIMGroupLayer`. Linux push/PR and macOS push jobs failed the existing candidate-identity assertion; Windows passed; PR macOS was still running at the last poll. The current group-child oracle's eight-child candidates are not the screenshot group. This is now a map-reference/parent relationship problem, not missing labels and not a demonstrated order mismatch.

Test-only commit `cad6211ea85edfa780cc2427321862afaa2deca1` adds aggregate-only counts for expected labels in `map_layer_references`, whether matching references have a parent layer, and their order-path depths. Use this evidence to determine if the labels are represented in map-level ordered references or nested group references. No production parser or ordering behavior has changed. Do not infer parentage from CIM type or name presence alone; retain the screenshot order as provisional until the exact parent relationship and its serialized sequence are established.


### Nested parent oracle — map-reference relationship findings — 2026-12-22

Exact-head Linux logs show all eight screenshot labels occur as map-layer references, twice each across captured maps, but across heterogeneous CIM types: CIMVectorTileLayer, CIMUtilityNetworkLayer, CIMSubtypeGroupLayer, and CIMGroupLayer. The graph contains 22 map-root references and 108 references with parents (order-path depths 1 and 2 respectively). The current oracle still finds no single parent with the exact eight-child signature; two unrelated eight-child groups remain fully resolved. This is parent identity/relationship discovery, not an ordering mismatch.

Importer test-only commit 215012c2b0ab9bee2f7983002fa2a2b71850da71 now reports parent object type and direct-child count for each expected-label reference, plus aggregate expected-label coverage per parent. The diagnostic is sanitized and does not alter production graph/order behavior. Inspect the exact-head results to determine whether the labels share a parent and what other direct children it owns. Do not infer a common parent from matching layer types or independent label presence. Retain the original eight-label screenshot sequence and keep nested order provisional.


### Per-label parent-presence diagnostic refinement — 2026-12-22

The aggregate parent-coverage diagnostic produced no expected-label parent matches. Since the eight labels are present in map references, twice each, this result indicates that the earlier diagnostic did not resolve their parent relationship; it does not yet prove they are map-root entries. Test-only commit d45aaeb8f47887b1ee1bee70568e6622f85e95cc adds per-label has-parent/map-root and order-depth counts to distinguish these cases. No production traversal or ordering behavior changed. Exact-head CI runs 51162209568 (push) and 51162220337 (PR) were pending; inspect the sanitized per-label counts before revising the parent model.


### Per-label root-reference result and parent-label search — 2026-12-22

The exact-head Linux push result for `b20ec796c098c17c976ceb35385d8e03b80a4a43` shows every one of the eight tutorial child labels as a map-root reference in both captured map instances: per label, `has_parent=0`, `map_root=2`, and order-path depth 1. This is stronger than the prior empty parent-coverage counters and establishes that the graph currently does not attach those references to a parent. The graph's aggregate 22 root / 108 parented references remain separate evidence; the two complete eight-child groups are still unrelated false candidates.

Do not conclude that the original ArcGIS project lacks a parent group. The screenshot visibly presents a parent, so investigate whether its label/relationship is represented outside the current `CIMMap.layers` / `layerDefinitions` recursive reference model, or whether the package fixture/tutorial association needs correction. A test-only follow-up at `50626c42a0cda7a079fcff58cbf252a18af9d803` searches all parsed CIM node values for the parent label using recursive traversal and emits only allowlisted aggregate type/field buckets. No production parser, graph, or ordering behavior changed. Next gate: exact-head Linux result for this parent-label search, then identify the actual CIM relationship representation before changing traversal. Keep the screenshot order provisional and preserve the independent Temporal Resolution ordinary-group and Structure Line subtype oracles.



### Parent-label search: map-root interpretation under investigation — 2026-12-22

Exact-head Linux diagnostics at `20ed5d8a83bd65128e4dd8174c5cbefed9b7926e` found the visible `Water Distribution Editor` label twice in `CIMMap.name` and eight times in `OtherCIMNode.name`; the sanitized map-name token counts also match the public words `water` and `distribution` twice. The eight expected child labels each remain map-root references (two occurrences per label, depth 1), while no group-layer reference name equals the visible parent label. This makes the map itself a plausible parent shown in the Contents pane, rather than a nested CIMGroupLayer. The existing oracle's Linux failure is caused by its requirement for a group-layer parent and does not establish a sibling-order mismatch.

Before changing the oracle, add/inspect a sanitized per-map root signature that reports only expected-label membership, count, and ordered signature equality for the map associated with the visible heading. Confirm the source tutorial screenshot's UI semantics (map heading versus group-layer row). Only then rename/reframe the acceptance test as map-root ordering if supported. No production graph traversal or ordering change is justified by this diagnostic. Preserve the separate ordinary CIMGroupLayer and Structure Line subtype evidence.


## Nested APRX parent identity and map-root ordering follow-up — 2026-12-22

At exact importer head `20ed5d8a83bd65128e4dd8174c5cbefed9b7926e`, the test-only recursive label search ran against the private visual-oracle fixture on Linux and Windows. It confirmed:
- Each of the eight screenshot labels has two map-root occurrences, no parented occurrences, and order-path depth 1.
- The visible parent label occurs in two `CIMMap.name` values (normalized substring evidence); it does not occur as a top-level `CIMGroupLayer.name`.
- Fourteen group references remain candidates, including two unrelated complete eight-child groups; none matches the screenshot child set.
- The parent label also appears in other CIM URI/opaque string fields, so the substring search alone is not sufficient to accept map identity.

The leading hypothesis is that the visible Contents-pane heading is the map name, with the eight expected items as direct map-layer entries, rather than an ordinary group layer. A test-only oracle now requires an exact normalized `CIMMap.name` match, all eight expected labels exactly once in each matching map, root parentage/depth, resolved references, and the documented serialized order. It separately asserts that the parent label is not a `CIMGroupLayer.name`. The ordinary Temporal Resolution group oracle and Structure Line subtype oracle remain independent.

Exact-head CI:
- Push run [51163249077](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51163249077): Linux failed the old group-candidate assertion; Windows' raw test log also showed that assertion failing, but the job reported success because the multi-command PowerShell step did not propagate the unittest exit code; macOS was cancelled.
- PR run [51163260558](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51163260558): Linux failed the same assertion; Windows and macOS were cancelled.
- The unified test step now explicitly uses Bash so a failing test exits nonzero on Windows.

No production graph traversal or ordering code changed. Keep PR #5 open/draft/unmerged, host execution disabled, and manifest permissions files-only. The exact map-name/root-child/order relationship remains pending new exact-head cross-platform CI.


### Tutorial map heading and map-root ordering — accepted test oracle — 2026-12-22

The official Esri tutorial [Configure a map for ArcGIS Utility Network](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/) identifies the Contents pane as the listing of layers in the opened map. Its published Contents-pane image [GUID-220BC37C-EA51-402B-8C19-D908B38BE67E](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/GUID-08C922B4-79E4-4624-B8EA-C9C0328BDEC1-web.png) displays **Water Distribution Editor** with the map icon at the root, followed by layer rows. The label is therefore the map heading, not a nested group-layer parent. The tutorial separately calls Structure Line a subtype group layer, supporting the decision to keep its child ordering as a distinct test.

The test-only oracle at importer head `558948d617923a668b8d6934952ef0006254c552` now verifies exact normalized map-name identity, the eight expected labels exactly once per matching map, resolved map-root/depth-1 references, and serialized sequence equality. Sanitized private-fixture output: 2 matching maps, 65 map-layer references per map, each expected label 2 occurrences across both maps, both maps have the complete expected root set, and both match the documented order. Exact-head push run [51164809426](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51164809426) and PR run [51164821016](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51164821016) passed Linux, Windows, and macOS; Linux ran 187 tests successfully.

This resolves the former nested-parent oracle as a mistaken interpretation of the Contents-pane map heading. No production parser, graph traversal, or ordering implementation changed. Do not generalize this result to other CIM collection types. Temporal Resolution ordinary-group order and Structure Line subtype order remain separate acceptance tracks. PR #5 remains draft/open/unmerged; manifest permission is files-only; host execution is disabled; target remains RustGIS v0.11.0. Desktop installation, real-world project reconstruction, and visual fidelity remain unverified.

### CIMMap serialized-order semantics review — 2026-12-22

Esri's `CIMMap` class remarks say the map draws each layer on top of its preceding layers. The `CIMMap.Layers` property documentation, however, describes the property only as an array of layer repository paths; it does not explicitly define how ascending serialized array indices map to the top-to-bottom Contents-pane sequence. The Contents-pane documentation states that the top item draws above lower items. Those statements establish the UI's drawing semantics but do not, by themselves, settle the serialized-index-to-pane-direction mapping.

The official Utility Network Display screenshot shows the eight expected map-root labels in a known top-to-bottom sequence. The exact-package test previously found that ascending serialized indices match that sequence in both matching map instances. Retain this as a fixture-specific observation only; do not generalize it into a universal CIMMap direction rule. The interim attempt to reverse the test based only on the class remarks is superseded. The test again checks the observed ascending serialized sequence for this fixture, while the read-only preview now reports `serialized_order_preserved` and `map_layer_array_visual_direction: unverified` for arbitrary projects. Parser `order_path`, planner sorting, production graph traversal, and host execution remain unchanged.

Next gate: exact-head Linux/Windows/macOS push and PR CI must pass the fixture-specific oracle and the preview contract regression. If further source evidence explicitly maps serialized indices to pane direction, document it separately; otherwise retain the conservative `unverified` status. Keep ordinary Temporal Resolution `CIMGroupLayer` and Structure Line subtype-group evidence separate.

Sources: Esri [CIMMap class remarks](https://pro.arcgis.com/en/pro-app/3.4/sdk/api-reference/topic2824.html), [CIMMap.Layers property](https://pro.arcgis.com/en/pro-app/3.4/sdk/api-reference/topic2854.html), and [Contents pane drawing-order semantics](https://doc.esri.com/en/arcgis-pro/latest/help/mapping/map-authoring/contents-pane.html).
