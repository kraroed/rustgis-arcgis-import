**Status:** Unified RustGIS ArcGIS importer prototype with license-free APRX inspection, partial planning, explicit deferred resources, and a fake-host-only transaction runner. Latest group-depth/order-path and native-ID integrity code head `d604cf7bb0e8c54e7bce859f5725550a2750604a` passed exact-head Windows/macOS/Linux push and PR CI and all three PR artifacts were inspected. Private real-PPKX fixture validation remains pending because `ARCGIS_FIXTURES_TOKEN` is not configured. PR #5 remains draft; manifest permissions are `files`-only and execution remains disabled.

**Date:** 2026-12-20  
**Target RustGIS:** 0.11.0  
**Status:** Unified plugin skeleton with license-free APRX inspection, FileGDB catalog verification, and read-only import-plan preview. The test-only fake-host transaction runner reconstructs RustGIS's mixed layer/group outline and compares it with the planned top-first tree before save and after import; it also verifies exact layer/group IDs, group names, parentage, direct membership, table invariants, response recovery, and cleanup. The deferred-resource planner/scheduler implementation at source head `6d26a539047de62a1402212a3860e9afef3e1076` passed exact-head Windows/macOS/Linux push and PR CI (runs `50640627080` and `50640630081`); artifacts were downloaded and inspected. Private real-PPKX fixture validation remains skipped because `ARCGIS_FIXTURES_TOKEN` is unavailable. No live host adapter, runtime mutation, or native project reconstruction is enabled; manifest remains `files`-only and PR #5 remains draft.

## Unified plugin foundation now present

- One process-plugin manifest, id arcgis-import, ABI 1, Python 3.12.
- One user-facing tab: **ArcGIS Import**.
- Four tab groups: Projects & Data, Layouts, Styles & Symbols, and Conversion Utilities.
- One Python entry point dispatches to the style, layout, and package workflows.
- Shared path validation, native output validation, and conversion report envelope.
- Existing package importer source snapshot is preserved under source/package/ and adapted through a small loader.
- Platform helper staging and .rgplugin packaging scripts are present.
- Output files are never overwritten; package extraction requires an empty destination folder.

## Implemented workflows and honest support levels

- .stylx -> .rgisstyle: invokes the preserved Rust style converter and validates the native output document.
- .pagx -> .rgislayout: invokes the preserved Rust layout converter and validates the native output document.
- .ppkx: inspect package resources and embedded APRX CIM structure without Esri software; safely extract original resources. Full project reconstruction, dependency resolution, and automatic conversion of every contained resource are not implemented yet.
- .gdb and .shp: use RustGIS native readers; no duplicate importer is included.
- .aprx: embedded structural inspection only through PPKX; standalone APRX import and project reconstruction are not implemented.
- .lyr, .lyrx, and .mxd: remain in the approved suite scope but are not implemented by the current skeleton.

## Helper harness and lifecycle

- Plugin-local helper path confinement.
- ABI, request kind, and tool-id validation.
- 16 MiB request limit.
- 32 MiB stdout response limit enforced while streaming; stderr is drained separately with a bounded diagnostic tail.
- Bounded execution timeout, strict one-line JSON response validation, and pipe cleanup.
- On Unix, the helper inherits the RustGIS host's process group; the adapter does not detach it into a separate session.
- On Windows, helper timeout uses taskkill /T /F to stop the helper process tree.

## Verified CI evidence

- [Run 50211210930](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50211210930): initial helper protocol CI passed on Ubuntu, Windows, and macOS.
- [Run 50212312091](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50212312091): actual style/layout binaries successfully converted valid synthetic .stylx and .pagx fixtures; generated native files and expected contents were checked on all three platforms.
- [Run 50212560295](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50212560295): streamed response cap and pipe cleanup passed on all three platforms without the earlier unclosed-pipe warnings.
- [Run 50213160280](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50213160280): Unix process-group inheritance passed; Windows CI verified that helper timeout and simulated Python-host termination both kill spawned descendants.
- [Run 50213630435](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50213630435): pinned style/layout builds and tests passed; the vendored package importer manifest validated and all three package inventory/path-safety tests passed on Windows, macOS, and Linux.

## Current integrated-plugin validation gate

The unified manifest, dispatcher, shared modules, platform helper staging, and .rgplugin packager have now been added. The latest workflow is testing:
- Python syntax and imports for the integrated host.
- Manifest/tab/tool cross-references.
- Shared validation and report tests.
- Loading the preserved package importer through the adapter.
- Staging platform-specific helper binaries and assembling .rgplugin archives.

The current skeleton has not yet been installed in RustGIS. CI success and archive creation must be confirmed before asking for Windows installation testing.

## Not yet demonstrated

- Successful installation of the unified .rgplugin in RustGIS 0.11.0.
- Actual in-app conversion and visual inspection using the user's real .stylx, .pagx, and .ppkx files.
- Actual cancellation from the RustGIS desktop UI; CI simulates the OS process-group/tree behavior used by RustGIS.
- Persistent import history and a dedicated report browser.
- Standalone .aprx migration, complete APRX project reconstruction, .mxd, .lyr, and .lyrx migration.

The standalone style, layout, and package importer repositories remain unchanged as source histories. Keep the existing installed plugins until the unified package passes Windows installation and real-world conversion acceptance tests.


## Unified PPKX 7-Zip dispatch correction (2026-12-18)

The first Windows desktop installation exposed a runtime integration defect: the preserved package importer supported ZIP and 7-Zip, but the unified root `main.py` rejected every non-ZIP package before dispatching to that importer. The resulting user-visible error incorrectly described the package as requiring ZIP.

- Fixed the unified `_package_path()` gate to delegate archive-format validation to the existing ZIP/7-Zip-aware package adapter.
- Added a regression test that creates a synthetic 7-Zip `.ppkx` and exercises the unified `inspect-ppkx` request path, asserting a 7-Zip inventory result.
- Fix commit: `9ad1c3b544d4749e4f874c412a1ac3766e7fb73b`.
- Regression-test commit: `8ef4d55fb18d7182291ba98f030bf358ae9cf650`.
- CI for the corrected head was initially not triggered because PR #4 targets the stacked hardening branch while the workflow only listened for pull requests targeting `main`. The workflow branch filter has now been corrected on both the base branch (commit `0801734f37402caec3ab40372e9e1149e2455759`) and this PR branch; a new PR-head commit is being pushed to trigger the required checks. The previously passed run `50239657442` predates this fix and does not validate it.
- The user's installation of the earlier test build is confirmed, and its PPKX inspection attempt failed with the ZIP-only message. The corrected build has not yet been built or installed.
- Real private fixture inspection/extraction, output review, and APRX reconstruction remain unverified.


## License-free APRX structure inspection (2026-12-19)

The PPKX inspection and extraction reports now include an embedded APRX structural summary through a bounded, read-only parser. The parser reads ZIP-contained CIM XML/JSON parts with Python's standard library; it does not require or invoke ArcGIS Pro, ArcPy, the ArcGIS Pro SDK, or an Esri license.

- Vendored parser source: `source/package/plugin/aprx_reader.py`, provenance recorded in [SOURCE_PROVENANCE.md](SOURCE_PROVENANCE.md).
- Unified adapter: `arcgis_import/package_import.py` loads the reader and produces a sanitized aggregate summary for APRX files in a package.
- The inspect workflow uses a temporary extraction directory; the extract workflow inspects the already-extracted APRX files.
- Reports include APRX archive-member and recognized CIM part/object counts, maps, layouts, layer objects, standalone tables, and resolved/unresolved CIMPATH counts. CIMPATH resolution uses exact archive-root member matching with no basename fallback. References are classified as parsed CIM parts, other package resources, missing targets, or invalid paths; unsafe/ambiguous normalized members are rejected. Project/item names, member names, paths, connection strings, and raw CIM payloads are not included in the summary.
- Unsupported APRX files and unresolved CIMPATH references are counted and reported as partial inspection; they do not cause the entire resource extraction to be represented as successful project reconstruction. The parser enforces archive/member byte limits, XML/JSON/object nesting limits, object-count limits, safe paths, symlink rejection, and XML declaration rejection.
- This is structural inspection only. Complete project graph resolution, dependency matching, layer-source conversion, map/layout reconstruction, and RustGIS fidelity acceptance remain unimplemented.

The standalone parser passed real-fixture CI on exact head `ef864db3cc3a04a669672c001580128e867087e6` in [run 50451389253](https://github.com/kraroed/rustgis-arcgis-project-importer/actions/runs/50451389253): 28 tests passed, all four APRX files were inspected, and exact-root CIMPATH references were classified as CIM parts, package resources, missing, or invalid. Unified integration is draft [PR #5](https://github.com/kraroed/rustgis-arcgis-import/pull/5), current documentation head `30aa17622ae485c24df0f3b28611b22f128788f4`, after code head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed Windows/Linux/macOS in [run 50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232). Batch-enabled Windows artifact `17295628539` was inspected; it contains both APRX modules and the workspace-offset verification command. SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. RustGIS desktop acceptance remains pending.



### Exact CIMPATH resolver integration update (2026-12-18 local)

The unified PR #5 branch now vendors the exact archive-root resolver from standalone importer PR #2, including percent-encoding, case/Unicode normalization, traversal/absolute-path rejection, and duplicate normalized-member rejection. The package adapter now exposes aggregate CIM-part, other-resource, missing, and invalid target counts. Unified regression coverage now includes both a CIM project-part reference and a non-CIM binary resource reference. The source parser and its focused tests were ported from standalone importer PR #1 exact head `ef864db3cc3a04a669672c001580128e867087e6`, which passed 28 tests and real-fixture inspection in run [50451389253](https://github.com/kraroed/rustgis-arcgis-project-importer/actions/runs/50451389253). The updated unified branch is awaiting a fresh cross-platform CI run. No installation or project reconstruction is claimed.


### CIMPATH adapter schema correction — 2026-12-19

The exact archive-root CIMPATH resolver has been ported from standalone importer PR #2. Its report distinguishes parsed CIM part targets, other package resources, missing targets, and invalid paths. The unified adapter also requires `archive_member_count`; the first integration CI run [50450405594](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50450405594) caught that the standalone report schema omitted this field. The unified reader now adds `archive_member_count` from the preflighted archive-member set, and `source/package/tests/test_aprx_reader.py` asserts it. This was a historical integration attempt; the later exact-head PR #5 run [50452878790](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452878790) passed all three platforms and its Windows `.rgplugin` was inspected.

Native RustGIS target audit at source head `507819d5c7eface0b07ef919a7d20544ba0e15d8` found native `.rgis` Project, Map/Layer/Dataset, FileGDB reader, and Layout/Element schemas. The native handoff is append-only: `map.import` accepts native `.rgismap`/`.rgis` files, while `style.import` and `layout.import` append styles and layouts. Plugin policy prohibits replacing the current project, so do not call `project.open` or `project.openText` from the plugin. Do not duplicate native data or layout engines.


### Packaged reader omission correction — 2026-12-19

Unified code commit `bb2069b2a78bcc7b767bff4694876df741250d0e` passed Windows, Linux, and macOS in [run 50450780629](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50450780629). Manual inspection of Windows artifact `17294478052` found the generated `.rgplugin` omitted `source/package/plugin/aprx_reader.py`, although `arcgis_import/package_import.py` dynamically loads it. The artifact is therefore not installable for APRX inspection. Packager fix commit `67a9c0bb24a410048582c984b2f206ba692d3319` adds the reader to the required package files. Await a new exact-head cross-platform run and re-inspect the Windows artifact before installation. No desktop install or project reconstruction is claimed.


### APRX object graph and data-source inventory integration — 2026-12-19

The standalone APRX graph analyzer from draft PR #3 has been ported into the unified ArcGIS Import development branch: `source/package/plugin/aprx_graph.py` plus graph tests. `arcgis_import/package_import.py` now loads the analyzer alongside the shared APRX reader and includes an aggregate-only `aprx_graph` section in package inspection/extraction reports. It inventories typed CIM objects, CIMPATH reference edges, layer/table data connections, and exact relative FileGDB workspace directory matches inside the extracted package. Detailed local graph objects retain names and paths only in memory; report summaries omit them. `prototype/package_plugin.py` now requires the graph module in the `.rgplugin` runtime package. A unified dispatcher regression test covers CIMGISProject → map → layer, an embedded FileGDB workspace, and report redaction. The standalone source PR #3 exact head `d94127f4faaa0ee965bf5d697b5982fb6fe5b691` passed [run 50451576640](https://github.com/kraroed/rustgis-arcgis-project-importer/actions/runs/50451576640): 35 tests passed, both private packages were extracted, all four APRX variants graph-analyzed, and sanitized artifact 17294802863 was downloaded and checked. Fixture 1: 4 FileGDB workspaces resolve inside the package; fixture 2: 84 resolve inside, with 2 other/unknown connections classified separately. Each package has 2 reachable project roots, with 22/93 reachable CIM parts and 2 unreachable parts; unreachable does not mean unused. Unified PR #5 later passed all-platform CI on exact head `ba16550fcaf2045caa7709d58d9e277b5fb59c99` in [run 50452878790](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452878790), and its Windows artifact was inspected for both APRX modules. This still does not verify individual FileGDB datasets, convert feature data, or reconstruct RustGIS maps/layouts.


### Verified APRX graph and native catalog verification build — 2026-12-19

Unified PR #5 exact head `ba16550fcaf2045caa7709d58d9e277b5fb59c99` passed Windows/Linux/macOS CI run [50452878790](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452878790). Windows artifact `17295516504` was downloaded and inspected. Inner `.rgplugin` SHA-256: `15611e05b58db0fc1205316e12adfdbbec70924f8a52c7245fd03647319a847f` (1,653,245 bytes). It contains the APRX reader, graph analyzer, package adapter, and `verify-extracted-data` command; all 12 packaged Python files compile. The manifest targets RustGIS 0.11.0 and requests only `files` permission.

The graph analyzer inventories project/map/layout/layer/table objects, CIMPATH relationships, data connections, and exact FileGDB workspace directories. `verify-extracted-data` uses RustGIS v0.11.0 `info.fileLayers` to compare dataset names with native FileGDB catalogs. It does not modify the project. Feature-dataset parent context remains unverified when the native catalog exposes only bare table names. The command has passed mocked-host CI tests but has not yet been run in the desktop app.

This is still structural inspection and catalog-name verification, not full project reconstruction. Next: use native `layer.addData`/`map.save` to stage supported datasets, then append maps/styles/layouts with `map.import`, `style.import`, and `layout.import`. Do not use project replacement. No installation or desktop acceptance is claimed.


### FileGDB catalog verification batching — 2026-12-19

The read-only verify-extracted-data command now supports a workspace_offset parameter so large packages can be checked in repeatable batches of up to 64 FileGDB workspaces. The report returns the current offset, batch limit, number read, number not checked in this run, remaining workspaces, and workspace_catalog_next_offset. The user can pass that next offset to run the following batch. Invalid, negative, fractional, and boolean offsets are rejected. Each batch report remains aggregate-only and does not persist or combine results from earlier runs; users must compare the batch reports themselves.

Added regression coverage for the first batch, the next batch, and invalid offsets. Exact code head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed cross-platform CI [50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232). Batch-enabled Windows artifact `17295628539` was downloaded and inspected; inner `.rgplugin` SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. It contains the workspace-offset form, APRX reader, and graph analyzer. All 12 packaged Python files compile. Current PR head `30aa17622ae485c24df0f3b28611b22f128788f4` adds source-provenance documentation updates.


### Native FileGDB verification command — CI passed, desktop test pending (2026-12-19)

Added `verify-extracted-data` as a command with a folder picker, surfaced in the Projects & Data group. It reads APRX graph data-source records and uses RustGIS `info.fileLayers` for each distinct in-package FileGDB workspace. It reports aggregate counts only and does not mutate the active project. It avoids false-positive feature-dataset matches: a bare dataset name is unverified when the referenced feature-dataset parent cannot be confirmed. It reports non-FileGDB connections, unresolved workspaces, missing names, catalog failures, truncation, and skipped workspaces. A 64-workspace per-run cap keeps the command within the desktop's 120-second limit.

Exact code head `ba16550fcaf2045caa7709d58d9e277b5fb59c99` passed Windows, Linux and macOS CI in PR [run 50452878790](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452878790). Windows artifact `17295516504` was downloaded and inspected. Inner `.rgplugin`: 17 entries; includes `source/package/plugin/aprx_reader.py`, `source/package/plugin/aprx_graph.py`, command implementation, manifest form and Windows converter binaries. SHA-256: `15611e05b58db0fc1205316e12adfdbbec70924f8a52c7245fd03647319a847f`. The package has no ArcPy/Esri runtime dependency. This is a test build, not a release. No RustGIS desktop installation, live host-command invocation, real FileGDB catalog read, project reconstruction, or conversion acceptance has occurred.


### Latest verified graph-enabled test artifact (2026-12-19)

Earlier non-batched artifact `17295516504` is superseded by the batch-enabled artifact `17295712420`; do not offer the older package as the current test build.


### Batched FileGDB verification build — exact-head CI passed (2026-12-19)

Unified PR #5 head `42a6c5d999b1d5707a2e708931e77c39391ef920` passed Windows, Linux, and macOS in [run 50453347326](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453347326). The command supports `workspace_offset`, a 64-workspace per-run cap, and `workspace_catalog_next_offset` for subsequent batches. It rejects invalid offsets and reports each batch independently. Feature-dataset parent context remains unverified where the native catalog returns only a bare name.

Windows artifact `17295712420` was downloaded and inspected. Outer ZIP SHA-256 `fff0fed8da89763fc96a67c255ff9f4284d9db1dc80e40142eb00c3f1ed6ddf6`; inner `.rgplugin` SHA-256 `cd8b013ef75c779078fa5047d208a87219d5652ee8626f73f37200d356c80a8e`. The 17-entry plugin contains `aprx_reader.py`, `aprx_graph.py`, `arcgis_import/package_import.py`, `main.py`, and the batch-offset command form. All 12 packaged Python files compile. The artifact is ready for manual RustGIS v0.11.0 installation testing, but no desktop install, live host-command call, real FileGDB catalog read, map reconstruction, or conversion fidelity is claimed.


### Duplicate-safe, batch-local FileGDB verification — exact-head CI passed (2026-12-19)

Unified PR #5 head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed all platform jobs in [run 50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232). The command caps each invocation at 64 FileGDB catalogs, accepts `workspace_offset`, returns `workspace_catalog_next_offset`, and reports found/not-found/unverified/ambiguous counts for the selected batch only. Package-wide reference totals and references outside the batch are separate fields. Duplicate bare dataset names are reported as ambiguous/unverified; feature-dataset parent paths are not guessed.

Windows artifact `17295628539` downloaded and inspected. Outer ZIP SHA-256 `540a4de47e0a818839a6c409d330a514d2d78f6b58a3fb7849c90b35601288cb`; inner `.rgplugin` SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. It contains 17 entries, including both APRX modules, the package adapter, verification command and batch form. All 12 packaged Python sources compile. This is an installable draft test build, not a release. No RustGIS desktop installation, live host-command invocation, real FileGDB catalog validation, map reconstruction, or conversion fidelity is claimed.


### Ambiguity-aware verification — exact-head build verified (2026-12-19)

The verifier now assesses only references belonging to the selected 64-workspace batch, reports package-wide reference totals separately from in-batch/outside-batch counts, and flags duplicate native catalog names as ambiguous/unverified. It only calls a feature-dataset reference found when the native catalog returns exactly one qualified `FeatureDataset/Dataset` entry; a bare match cannot prove its parent. Exact PR #5 head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed all three platform jobs in [run 50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232), with 13 helper tests and 24 unified plugin tests per platform. Windows artifact `17295628539` was downloaded and inspected; inner `.rgplugin` SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. Both APRX modules, the package adapter, batch-offset/ambiguity logic, and manifest command are present; all 12 Python files compile. This is ready for a manual RustGIS v0.11.0 installation test, not evidence of installation, live catalog verification, project reconstruction, or conversion fidelity.


### Nested APRX map/layer/table relationship graph — exact-head CI passed (2026-12-19)

Unified PR #5 head `ef5d179f9521dcab5500ecb3f079deba8d74024e` passed Windows/Linux/macOS in [run 50454866672](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50454866672). The graph resolver handles ordered top-level map layers, nested group/subtype-group layer references, and map-owned standalone-table references, with source indexes and explicit status. Standalone fixture results: 12/12 layer refs in fixture 1; 72/72 layer refs (26 top-level + 46 nested) and 14/14 standalone-table refs in fixture 2.

Windows artifact `17296630917` downloaded and inspected. Outer ZIP SHA-256 `567157c35a72c95806b63fc349c64a9c85d1c9af9362908ef0b9f0c0d6397508`; inner `.rgplugin` SHA-256 `a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1`. The 17-entry package includes both APRX modules, the graph adapter, batch verifier and Windows converter binaries; all 12 Python sources compile. The package inspection adapter now exposes aggregate top-level/nested map-layer counts, map-owned standalone-table counts, reachability, and resolved/unresolved status counts in its user-facing summary. This build does not reconstruct maps or add layers, and no desktop install/live catalog query is claimed.


### Corrected standalone-table graph and exact-head artifact — 2026-12-19

The map standalone-table resolver now matches the exact CIM property spelling used by the parsed map object when looking up the indexed CIMPATH reference. This fixes the previously detected false-unresolved case. The standalone source analyzer passes 37 tests and its sanitized artifact confirms fixture 2 has 14/14 map-table references resolved and 72/72 map-layer references resolved (46 nested); fixture 1 has 12/12 map-layer references and no map-table references.

Unified PR #5 exact head `ef5d179f9521dcab5500ecb3f079deba8d74024e` passed Windows, Linux, and macOS in [run 50454866672](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50454866672), with 13 helper tests and 24 unified tests per platform. Windows artifact `17296630917` was downloaded and inspected. Inner `.rgplugin` SHA-256: `a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1`. It contains both APRX modules, the package adapter, batch/ambiguity-aware verifier, and `verify-extracted-data` command; all 12 Python files compile. Ready for manual RustGIS v0.11.0 install testing; no desktop install, live catalog call, project reconstruction, or conversion fidelity is claimed.


### Ordered APRX graph and verified cross-platform test build — 2026-12-19

Current draft PR #5 head ef5d179f9521dcab5500ecb3f079deba8d74024e passed Windows, Linux, and macOS in CI run 50454866672. Each platform ran 13 helper protocol tests and 24 unified plugin tests. Windows artifact 17296630917 was downloaded and inspected: outer ZIP SHA-256 567157c35a72c95806b63fc349c64a9c85d1c9af9362908ef0b9f0c0d6397508; inner .rgplugin SHA-256 a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1. It contains 17 entries, both APRX modules, the package adapter, verifier and manifest; all 12 Python files compile.

The graph now preserves ordered map-layer references, nested group/subtype hierarchy, parent relationships, map-owned standalone tables and source indexes. Corrected private fixture results: 12/12 and 72/72 map-layer references resolved; fixture 2 also has 14/14 map-owned standalone-table references resolved. Latest upstream RustGIS main adds a 512-entry FileGDB catalog cap with a leftOut count; the verifier detects this and treats affected references as unverified rather than missing.

This is an installable test artifact, not a published release. No RustGIS desktop installation, live native catalog verification, map reconstruction, or conversion fidelity is claimed. Keep PR #5 draft; no merge or release without explicit approval.


### Aggregate APRX relationship report — 2026-12-19

The unified package adapter now publishes aggregate map-layer and standalone-table relationship counts, reachability and status counts in Inspect/Extract reports. The raw relationship graph and detailed names/paths remain internal. Code head 4254d297cfe9a11ad614e7e5129122da17edf733 passed all platform jobs in run 50455195467 (13 helper-protocol tests and 25 unified plugin tests per platform). Windows artifact 17296348265 was inspected; inner .rgplugin SHA-256 b47941817bb73bca3da6b3c3ef31f39e01916e6263fdedc8d04228e3254809aa. No desktop installation or live data verification has occurred.


### APRX-to-native import planning prototype (2026-12-19)

Added `arcgis_import/aprx_import_plan.py`, a pure planning module that consumes
the internal APRX graph and optional native FileGDB catalog results. It builds
an append-only plan preserving map layer order paths, nested parent references,
and standalone-table order. Source matching is exact and conservative:
duplicate catalog entries are ambiguous, feature-dataset context requires an
exact qualified catalog name, external/missing workspaces are not guessed, and
truncated catalogs remain unverified. Every map/layer/table action is explicitly
classified; execution requires future user confirmation. The planner itself
does not call RustGIS or modify the active project.

Focused tests cover exact matching, missing names, truncated catalogs,
duplicates, feature-dataset qualification, unresolved references, and external
workspaces. Exact PR #5 head `354fe192e8c5dd81e751f941503b8a315abbafd7`
is awaiting cross-platform CI in
[run 50455879142](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50455879142)
and [run 50455873731](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50455873731).
Do not accept a package until the exact head passes and the Windows artifact
is inspected for the new planner module.

This is not project reconstruction. It does not call `layer.addData`, create
maps/groups/tables, read feature rows, validate geometry/fields, or translate
symbology, labels, camera/CRS, or layouts. No RustGIS desktop installation or
conversion fidelity is claimed. The work remains license-free and independent
of ArcGIS Pro/ArcPy/Esri SDKs.


Planner packaging gate: `prototype/package_plugin.py` now lists
`arcgis_import/aprx_import_plan.py` as a required package entry. The archive
build will fail if the planner is absent. Current PR #5 head is
`598b00021f12314871c3a6eebdc4af7ddd77443a`; exact-head Windows/Linux/macOS CI
is pending in
[run 50455997519](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50455997519).
Earlier runs were cancelled by rapid subsequent commits and are not passing
evidence. No package is accepted until this exact head passes and the Windows
artifact is inspected.


### Read-only import-plan preview command (2026-12-19)

Added **Preview Native APRX Import Plan** to the Projects & Data group. It
reuses the extracted-data verifier's 64-workspace catalog batch, builds a
per-APRX plan using exact catalog identity and ambiguity checks, and returns
aggregate-only map/layer/table action counts. The command does not create
native resources or modify the active project; execution is not available.
The preview's report explicitly omits map/layer/table names, workspace paths,
dataset names, connection strings and raw CIM.

Added an integration test with a synthetic APRX + FileGDB folder and a mocked
RustGIS native catalog response. It asserts a ready append-only preview, no
project mutation, and no private names/paths in the output. Exact code head
`e2f970b8bb0ad3c25d56b01067a1e920b1e93c93` is awaiting cross-platform CI:
[50456203609](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50456203609)
and [50456199181](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50456199181).
Do not accept the package until the exact code head passes and the Windows
artifact is inspected for the planner module and new manifest command.

This remains a preview only. It does not execute `layer.addData`, create
maps/groups/tables, or translate rendering, labels, camera/CRS or layouts.
No desktop install or conversion fidelity is claimed.


Completeness guard: a preview is now marked partial if any embedded APRX was
unsupported, and reports total/readable/unsupported project counts separately.
Current code head `3fed1aaad03ef8743b5fbce3c0030307f27ff11c` is awaiting exact-head
Windows/Linux/macOS CI and Windows artifact inspection.


### APRX import-plan preview: cross-platform CI and package inspection — 2026-12-19

Corrected PR #5 head `2e6508137245dc412370e23828d64029fb234448` passed all three platform jobs in [CI run 50457171899](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50457171899). Linux, Windows, and macOS each completed the converter build, helper protocol tests, preserved package importer tests, unified plugin tests, and `.rgplugin` packaging successfully.

Windows artifact `17297352270` (`arcgis-import-windows`) was downloaded and inspected. The outer ZIP contains `arcgis-import-windows.rgplugin`; the inner archive passes ZIP CRC validation and contains 19 entries, including `arcgis_import/aprx_import_plan.py`, `main.py`, `plugin.json`, and both Windows converter binaries. The manifest contains the **Preview Native APRX Import Plan** command. This verifies package structure and integrity only; it does not establish RustGIS desktop installation, command execution, live FileGDB catalog behavior, or project reconstruction.

PR #5 remains draft and unmerged. Keep the primary workflow independent of ArcGIS Pro, ArcPy, and Esri licensing. Next work is transaction-safe native reconstruction design and tests; no executor or fidelity acceptance is claimed.


### Structural APRX group layers in the native import plan — 2026-12-19

The planner now recognizes `CIMGroupLayer` nodes as structural resources rather than treating their intentionally absent data connection as an unverified dataset. It schedules them as `create_group`, retains their parent name and order path, and counts groups separately from data layers. The nested-group fixture now has no data-source index for the group and verifies that the group is planned while its child feature layer remains matched. This is planner-only; actual `group.add`/`group.setParent` execution is not implemented. New code commits: `9262e597a76f98f6499737ee797cfb019652638e` and `bddd28d4dfbbe5aec3738caf451d3812b48c6166`. Exact-head CI is pending; do not treat the earlier passing run as validation of these commits.


### Structural group planner — exact-head CI and three-platform package inspection — 2026-12-19

Exact PR #5 head `9f0127f5fab28ad35340655a17365ca75bc58d8a` passed all Windows, macOS, and Linux jobs in [CI run 50457888488](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50457888488). Each platform completed converter builds, helper protocol tests, preserved package importer tests, unified plugin tests, and `.rgplugin` packaging.

Artifacts inspected: Windows `17297482009`, macOS `17297806176`, Linux `17297885615`. Each outer artifact ZIP and inner `.rgplugin` passed ZIP CRC validation. Each inner package contains 19 entries, the root `main.py`, `arcgis_import/aprx_import_plan.py`, `plugin.json` with **Preview Native APRX Import Plan**, and the appropriate platform's style/layout converter binaries. All 14 packaged Python files compiled successfully for each platform.

This is cross-platform CI and package-integrity evidence, not a RustGIS desktop installation or runtime test. No live FileGDB read, map/group/layer/table creation, rollback, or conversion fidelity is verified. The command remains read-only; PR #5 remains draft and unmerged. Keep ArcGIS Pro, ArcPy, and Esri licensing out of the primary workflow.


### Stable CIM identity keys — duplicate group-name regression verified — 2026-12-19

The active native planner now carries stable local keys for maps, layer/group nodes, table nodes, and parent group references using the exact CIM part path plus object path. Display names remain descriptive only and are not used as executor identifiers. This prevents two groups with the same visible name from sharing or misrouting their children. The duplicate-name regression fixture verifies that the children retain distinct parent keys.

Exact PR #5 head `d78d0a18f96225ec1847ceba888d79e9a0844cea` passed all Windows, macOS, and Linux jobs in [CI run 50458668434](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50458668434). Artifacts: Windows `17297507835`, macOS `17297887063`, Linux `17298440539`. Each outer and inner ZIP passed CRC validation; each package contains 19 entries, the root dispatcher, planner, preview manifest command, and platform converter binaries; all 14 Python sources compile.

This is exact-head CI and package verification only. The command is still read-only; no RustGIS desktop installation, live FileGDB read, native group creation, transaction rollback, or conversion fidelity is verified. PR #5 remains draft and unmerged.

### Stable CIM object identity and exact-head CI — 2026-12-19

Planner output now includes stable local object keys derived from each CIM part and object path for maps, layers, groups, and tables. Parent references use those keys, not potentially duplicated names. Added a regression test with two same-named groups to ensure nested children remain associated with the correct group.

Exact head `d78d0a18f96225ec1847ceba888d79e9a0844cea` passed all Windows, macOS, and Linux jobs in [CI run 50458668434](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50458668434). Artifacts inspected: Windows `17297507835`, macOS `17297887063`, Linux `17298440539`. All outer and inner ZIP CRC checks passed; each inner package contains 19 entries, the APRX planner, dispatcher, and preview command, and all 14 packaged Python files compile.

No RustGIS desktop/runtime, FileGDB, native reconstruction, or rollback test is implied. Preview remains read-only; PR #5 remains draft and unmerged.


### Nested group schedule correction — 2026-12-19

The validation-only APRX schedule now emits symbolic `group.setParent` operations after all `group.add` operations, using stable CIM node keys rather than display names. It also rejects cyclic group-parent relationships before producing a schedule. Two focused regression tests cover nested parent mapping and cycle rejection. The schedule remains non-executing (`execution_enabled: false`); no RustGIS commands are called. Mixed sibling order, empty groups, runtime ID resolution, inventory-diff behavior, table cleanup, rollback, and desktop validation remain open. Exact-head cross-platform CI must pass before this change is considered validated.


### Mixed outline order scheduling — 2026-12-19

The symbolic schedule now includes `group.setParent` placement operations for top-level and nested groups, with a stable-key `before_node_key` for the next sibling in the mixed layer/group outline. It explicitly rejects a next-sibling empty group when RustGIS cannot resolve that group as an anchor. Tests cover mixed group/layer order and this empty-group limitation. No native commands are executed; transaction ID resolution, runtime ordering, rollback, and desktop validation remain open.

### APRX schedule input hardening — 2026-12-19

The schedule builder now validates each layer/group `order_path` as a list of non-negative integer sibling indexes before deriving outline placement. This prevents malformed plan data from reaching tuple/sibling calculations. The sibling lookup also raises a deliberate validation error if a group cannot be found exactly once in its declared outline. Added a malformed-order-path regression test. The preceding schedule CI run `50460060188` passed all Windows, macOS, and Linux jobs at head `3eeb26bd05e6f38805f0135fa244b6e66d458f3a`; these hardening commits are newer and require their own exact-head CI. Execution remains disabled; no transaction runner, desktop validation, or rollback acceptance is claimed.

## Nested FileGDB extraction regression coverage (2026-12-19)
The user reported that **Inspect ArcGIS Project Package** fails on a private real-world PPKX while the inspection adapter extracts the package into a temporary directory for embedded APRX analysis. The reported failure is raised by the bounded 7-Zip writer's destination-containment guard while processing a nested File Geodatabase member. The precise root cause is not yet established; no production fix is claimed.

- Added a synthetic 7-Zip regression case for a nested FileGDB component.
- Added privacy-preserving real-fixture extraction tests for both private PPKX fixtures. Failure messages deliberately omit archive member names and paths.
- Updated cross-platform CI to check out the private fixture repository only when the repository-scoped `ARCGIS_FIXTURES_TOKEN` secret is configured. If unavailable, the real-fixture tests are explicitly skipped and do not count as acceptance.
- The tests verify extraction completion, FileGDB folder/component presence, report creation, absence of symlinks, and resolved-path containment beneath the extraction destination.

**Pending:** exact-head CI must establish whether private fixtures were actually checked out and whether extraction reproduces the failure on Windows, macOS, or Linux. Then fix the underlying path handling without relaxing archive validation, add any focused regression tests required, inspect the resulting Windows artifact, and request a RustGIS desktop retest. Inspection/extraction remains separate from project reconstruction.

### Exact-head CI and Windows artifact verification — 2026-12-19

Unified PR #5 head `e358c1c31bab8e2842f7bd77256449f1cec871c4` passed Windows, Linux, and macOS in [run 50510095346](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50510095346). The preserved package test suite reported 57 passed, 2 skipped, and 1 warning on each platform. The synthetic nested FileGDB member regression passed. **Both real-fixture tests were skipped on all platforms** because the unified repository's `ARCGIS_FIXTURES_TOKEN` Actions secret is not configured. This run therefore does not reproduce or clear the reported real-package failure.

Windows artifact `17318627195` was downloaded and inspected. Outer ZIP SHA-256: `180b0a06241fb02fd1f49f3d31b3c7fb37b7f6f4d439e44cfdffd9deb2d701b7`; inner `.rgplugin` SHA-256: `dcb07854cd9ac6183e22bb156f3442a20572c74d798c30f598e311c66fd863de`. The inner package passed ZIP integrity checks, contains 20 entries, and all 15 packaged Python files compile. Manifest: ArcGIS Import `0.1.0`, minimum RustGIS `0.11.0`, `files` permission only. This is a structurally verified test artifact, **not** a fix candidate for user installation while the real-fixture failure remains unresolved.

**Next required action:** configure a repository Actions secret named `ARCGIS_FIXTURES_TOKEN` with read-only access to the private fixture repository, then rerun PR #5 CI. Do not paste the token into chat. Until that run executes both private-fixture tests, the real-package extraction gate remains blocked.

## Selective APRX inspection implementation and verification — 2026-12-19

The user-reported failure occurred on **Inspect ArcGIS Project Package**. The adapter previously invoked full package extraction into a temporary directory, unnecessarily decompressing every FileGDB component. Inspection now uses the package inventory and full member preflight, materializes only embedded APRX files, and creates empty placeholders for the exact in-package FileGDB workspace roots. The APRX parser and graph analyzer can therefore resolve package membership without extracting or reading `.freelist`, table, index, or other FileGDB component data.

The explicit **Extract** operation remains a separate full-extraction workflow using the bounded 7-Zip writer. This change does not claim that full extraction or FileGDB dataset verification has passed. The inspection summary explicitly states that empty workspace placeholders establish membership only.

Archive preflight was also hardened: symlink, junction, socket, and other special-member rejection now occurs before the directory-entry fast path. This closes a case where a directory-marked link could bypass the preflight rejection. Regression coverage includes directory symlinks and junctions.

**Exact PR-head CI:** [run 50511679413](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50511679413) passed Windows, Linux, and macOS on code head `34698a4c1647d9ee9b7171017e8fb6f2185995fb`. The preserved package test suite reported 58 passed and 1 warning on each platform. The synthetic selective-inspection regression passed; the private real-fixture inspection test was skipped on every platform because the unified repository's `ARCGIS_FIXTURES_TOKEN` secret is not configured. The skip is not a real-fixture pass.

**Windows artifact:** PR artifact `17319865062` was downloaded and inspected. Outer ZIP SHA-256: `7267208e50eb27320923715b6391b774c7b2bca96674fe25393a6bd94fdadd12`; inner `.rgplugin` SHA-256: `fb877856b3144bedbc91c524d5e4be8e03a0bdb9338917053b4b32e727dd20c8`. ZIP integrity checks passed; the plugin contains 20 entries and all 15 Python files compile. Manifest: ArcGIS Import `0.1.0`, minimum RustGIS `0.11.0`, `files` permission only.

**Still pending:** configure `ARCGIS_FIXTURES_TOKEN` with read-only access to the private fixture repository and rerun the real-fixture inspection test; user installation and desktop retest of Inspect; and separate real-fixture validation of the explicit full Extract operation. PR #5 remains draft. No runtime acceptance is claimed.

### User desktop acceptance — Make_a_layout.ppkx Inspect — 2026-12-19

The user installed the Windows selective-inspection test build supplied from artifact `17319865062` (inner `.rgplugin` SHA-256 `fb877856b3144bedbc91c524d5e4be8e03a0bdb9338917053b4b32e727dd20c8`) and reported:

> Completed — Inspected Make_a_layout.ppkx: 113 resource file(s) found.

This is a successful user-reported RustGIS desktop test of the exact package that previously failed with `Package path escapes destination: p20/make_a_layout.gdb/a00000001.freelist`. Record the **Inspect ArcGIS Project Package** acceptance gate as passed for this fixture and this build. The 113 count is the inspector's reported resource-file count; it is not a claim that all 113 resources were extracted, opened, dataset-verified, or reconstructed.

The latest branch head is `95f8c192228a7beeea8d179d5e6aa2e5b4f37726`; PR #5 remains draft. Exact-head documentation/branch CI [50512211782](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50512211782) passed Windows, Linux, and macOS. The code-level cross-platform implementation run [50511679413](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50511679413) also passed all three platforms. Private-fixture CI remains skipped because `ARCGIS_FIXTURES_TOKEN` is not configured; the user's desktop test nevertheless provides direct real-package acceptance for Inspect.

**Next acceptance step:** test the separate **Extract ArcGIS Project Package** action against `Make_a_layout.ppkx`. Verify the extraction destination is created, the expected nested FileGDB structure is present, and no path-safety error or partial output remains. Do not treat successful extraction as proof of APRX graph correctness, dataset readability, native project reconstruction, or visual fidelity.

### User desktop extraction failure and containment correction — 2026-12-19

The user ran the two-input **Import ArcGIS Project Package** workflow with `Make_a_layout.ppkx` and an empty destination. It failed with:

```
Package path escapes destination: p20/make_a_layout.gdb/a00000001.gdbindexes
```

This is distinct from the already-passed selective Inspect action. The member is a nested FileGDB index component; its archive-relative path is expected to remain beneath the chosen destination. The failure occurred in the bounded 7-Zip writer's resolved-parent containment check. The exact platform-specific cause of the false rejection is not yet proven.

The writer and ZIP extraction path now use a shared containment predicate based on resolved paths plus `os.path.commonpath` and `os.path.normcase`, including a fail-closed response for incomparable roots such as different Windows drives. The checks still resolve symlinks/junctions before writing and reject any candidate whose common path is not the destination root. Archive preflight, member normalization, collision checks, symlink/junction/special-member rejection, and decompression budgets are unchanged.

Added a synthetic 7-Zip regression that extracts `p20/make_a_layout.gdb/a00000001.gdbindexes`. Source commit: `719d9c804c043e1d0134775060c9f7676f9517ba`; regression-test commit: `2449ff35ac8d984334800952d9380fec571e8127`. Exact-head Windows/Linux/macOS CI and Windows artifact inspection are pending. The real private fixture CI remains skipped until `ARCGIS_FIXTURES_TOKEN` is configured. Do not ask the user to retest until exact-head CI passes and the Windows artifact is inspected.

The user's UI has two required inputs on **Import ArcGIS Project Package**: the `.ppkx` package and an empty destination folder. Do not instruct the user to locate a separate Extract action. The failed run is the extraction/import workflow; Inspect acceptance remains separate and passed for this fixture only.

### Containment correction CI and Windows artifact verification — 2026-12-19

Exact current PR #5 head `fc978eb8122a2d78876aed71a17e05439e3591ed` passed Windows, Linux, and macOS in [CI run 50515653750](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50515653750). Each platform passed the preserved package importer suite (59 passed, 1 expected duplicate-member warning) and unified plugin foundation suite (50 passed, 1 skipped private-fixture inspection test). The helper protocol suite ran 13 tests per platform; Windows passed all 13, while Linux/macOS each skipped five Windows/POSIX-specific fixture tests as expected. Converter builds, helper protocol checks, plugin tests, and platform packaging completed successfully. The private fixture checkout was skipped on every platform because `ARCGIS_FIXTURES_TOKEN` is not configured; this is not real-fixture CI acceptance.

Downloaded and inspected Windows artifact `17320737246`. Outer ZIP integrity passed; inner `.rgplugin` integrity passed; inner package contains 20 entries including `plugin.json`, `requirements.txt`, all 15 Python modules, and the Windows style/layout converter binaries. All 15 Python modules compile. Inner `.rgplugin` SHA-256: `8902df451b25cded04c95fe3e6a551a23e206bab0bad6143382a15779a00af3e`. The manifest declares ArcGIS Import `0.1.0`, minimum RustGIS `0.11.0`, process runtime ABI 1, and `files` permission only.

This validates CI and package structure, not actual installation, the real private PPKX extraction, FileGDB dataset readability, or native project reconstruction. The Windows artifact is ready for the user's targeted desktop retest of the two-input **Import ArcGIS Project Package** workflow, but the private-fixture CI gate remains open. PR #5 remains draft.


## Follow-up PPKX extraction containment regression — 2026-12-19

The user retested the corrected two-input **Import ArcGIS Project Package** workflow and reported a second valid member path failure: `Package path escapes destination: esriinfo/thumbnail/thumbnail.png`.

A fresh source review found a remaining legacy containment comparison after 7-Zip parent-directory creation. The earlier fix had converted the pre-creation check but had left this post-creation `Path.parents` comparison in place. The follow-up now uses the common resolved-path helper for both checks. ZIP extraction also revalidates the resolved parent after creating directories, before opening the output file, to maintain defense in depth if a link/junction appears in the destination tree.

Added exact regression cases for `esriinfo/thumbnail/thumbnail.png` in both 7-Zip and ZIP archives. The existing nested FileGDB `.gdbindexes` regression remains. Archive path preflight and all existing symlink/junction, collision, special-member, and size protections are unchanged.

- Code commit: `17b42f3ade195a97167f5932f98a9851fcbbbcd1`.
- Test commit / PR branch head at update: `7dbdfdc79088bc186fdb8ffe6a82094b511541a3`.
- Exact-head CI runs: [50516608253](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50516608253) and [50516605595](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50516605595), queued at documentation update time.
- New Windows artifact and desktop retest: pending.
- Private real-fixture CI remains unavailable until `ARCGIS_FIXTURES_TOKEN` is configured.

Do not infer extraction success from the synthetic tests alone. The next user acceptance gate remains installation of the new verified Windows artifact, followed by the same two-input Import workflow using `Make_a_layout.ppkx` and a newly empty destination. If extraction succeeds, inspect the output tree and then verify FileGDB dataset readability separately. Full project reconstruction and fidelity remain unaccepted.


## Follow-up containment regression CI and Windows artifact — 2026-12-19

The exact regression-test commit `7dbdfdc79088bc186fdb8ffe6a82094b511541a3` passed all three platform jobs in [CI run 50516605595](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50516605595).

- Windows preserved package importer tests: **61 passed, 1 expected duplicate-member warning**.
- Windows unified plugin foundation: **50 passed, 1 skipped** (private real-PPKX inspection unavailable).
- Windows helper protocol: 13 tests ran; five POSIX-only fixture tests skipped, while Windows process-tree timeout/termination tests passed.
- Windows style/layout converter builds, helper protocol, package importer, plugin foundation, and `.rgplugin` packaging all succeeded.
- Linux and macOS jobs also passed; their platform-specific helper skips are expected.
- The private fixture checkout was skipped on every platform because `ARCGIS_FIXTURES_TOKEN` is unset. This is not real-fixture acceptance.

Downloaded and inspected Windows artifact `17320853753`. Outer ZIP SHA-256: `ed31c6470cc48416d7ceaf2853693896b17eb891bc842a59a9eee8c48230636e`; inner `.rgplugin` SHA-256: `d1126d0029c48cbdddc09948b290823ccaebe88770949e12d61a49254474e93b`. Both ZIP integrity checks passed. The inner plugin has 20 entries; all 15 Python modules compile. Manifest: ArcGIS Import `0.1.0`, minimum RustGIS `0.11.0`, process ABI 1, permission `files` only.

This is CI and package-structure acceptance, not desktop installation, real PPKX extraction, FileGDB readability, native project reconstruction, or fidelity validation. The artifact is ready for the user's targeted Windows retest. The next criterion is successful extraction of `Make_a_layout.ppkx` through the same two-input **Import ArcGIS Project Package** action into a new empty destination. If it succeeds, inspect the extracted tree and separately run **Verify Extracted Project Data**. PR #5 remains draft.


### Real-package Windows extraction retest — 2026-12-19

The user confirmed installing the corrected Windows `.rgplugin` artifact. The same two-input Import ArcGIS Project Package workflow with `Make_a_layout.ppkx` now progresses beyond the prior thumbnail member but fails at `p20/make_a_layout.gdb/a00000001.TablesByName.atx` with `Package path escapes destination`. This is a failed desktop acceptance test, not a successful extraction. The exact thumbnail member has synthetic ZIP and 7-Zip regressions, and the nested FileGDB `.gdbindexes` member also has a synthetic 7-Zip regression; these passing tests do not reproduce the real package failure. Current source still has two containment checks in the 7-Zip writer factory and two in ZIP extraction. Next work must identify the exact failing check and reproduce the real-package path/metadata behavior before changing the containment implementation. Preserve traversal, symlink/junction, collision, special-member, and decompression-limit protections. PR #5 remains draft; do not issue or describe another build as fixed until exact-head Windows CI and a meaningful reproduction pass.


## Concurrent 7-Zip writer hardening — 2026-12-19

py7zr 1.1.4 documents that a supplied WriterFactory.create may be called from worker threads and requires thread-safe implementations. The bounded writer factory previously protected byte accounting and list bookkeeping but left path containment checks, directory creation, and output opening outside a dedicated path-setup lock. These operations are now serialized with path_lock, while decompression writes retain their existing accounting lock and may continue concurrently. No archive safety checks or limits were removed.

The writer now distinguishes a containment rejection before parent creation from one after parent creation, while reporting only the archive member name (not an absolute destination path). A new regression test concurrently creates 32 nested members sharing a FileGDB parent directory and checks every output.

- Source commit: 404c85674dc714cae39a31fd06a3d32b264484c7.
- Regression test commit / current code head at this update: cdcc3536bfce9091f83af81c55f76d4e455576e6.
- Exact-head cross-platform CI: running; no passing result is claimed yet.
- Windows artifact: pending; no new artifact is ready for desktop testing.
- Private real-package CI: still skipped because ARCGIS_FIXTURES_TOKEN is not configured.
- Root cause status: py7zr worker-thread concurrency is now addressed as a concrete thread-safety gap, but it is not proven to be the cause of the user's reported false containment failure. The next real-package error, if any, must identify whether the pre-creation or post-creation check fired.

Keep PR #5 draft. Do not ask the user to retest until exact-head CI passes and a fresh Windows artifact is inspected.


## Cross-platform CI and Windows artifact gate — 2026-12-19

- Exact-head workflow: [50518091190](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50518091190), commit `3c59723b92c1eec156c28cff59bf055990335ab8` — **success** on Windows, Linux, macOS.
- Package importer suite: **62 passed, 1 warning** on each platform.
- Unified plugin foundation suite: completed successfully on each platform.
- Private real-PPKX test: skipped because `ARCGIS_FIXTURES_TOKEN` is unavailable; not accepted.
- Windows artifact ID `17321648351`, `arcgis-import-windows`; outer ZIP SHA-256 `412602a474344eca8fb8775e1af5f47ddd5fa2fe81124fe0b48be96861966528`.
- Inner `.rgplugin` SHA-256 `00968a77a7e8bc77f2de09fe919429cebb0100d3dfd4e51d86fcf57e7c1d8fdf`; archive integrity passed, 20 entries, all 15 Python modules compiled. Manifest: version `0.1.0`, minimum RustGIS `0.11.0`, process ABI 1, file-only permissions.
- CI and artifact inspection gates are complete. They do not prove real PPKX extraction or data readability.
- **Next acceptance:** user retests the same Import ArcGIS Project Package action with `Make_a_layout.ppkx` and a newly empty destination. If the failure recurs, capture the new pre-/post-parent-creation diagnostic. Keep PR #5 draft.


## Real-package PPKX extraction acceptance — 2026-12-19

The user installed the Windows artifact built from code commit `3c59723b92c1eec156c28cff59bf055990335ab8` and reran the same two-input **Import ArcGIS Project Package** workflow with `Make_a_layout.ppkx` and a newly empty destination. The user reported: `Completed — Extracted 113 resource file(s)`. This is successful desktop extraction evidence for this package and closes the previously failing extraction acceptance criterion.

The reported destination was a local Windows folder; its absolute path is intentionally not recorded in repository documentation. The extracted resource tree has not yet been independently inspected, and FileGDB readability has not yet been verified. Next acceptance: run **Verify Extracted Project Data** against the extracted resources and record the exact aggregate result, including checked/remaining workspace counts and any ambiguous, missing, or unreadable datasets. Do not infer native project reconstruction, feature-row/geometry validity, or visual fidelity from extraction.

The docs-only PR-head CI run [50520990949](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50520990949) completed successfully on Windows, Linux, and macOS at documentation head `e7725661680439deed058199c9ccb0f4ba3685e6`; its three helper-protocol jobs passed and platform artifacts were produced. The user-tested artifact remains the independently inspected artifact from code commit `3c59723b92c1eec156c28cff59bf055990335ab8`; the later commits are documentation-only. Private-fixture CI remains skipped without `ARCGIS_FIXTURES_TOKEN`. PR #5 remains draft.


## Real-package FileGDB catalog verification — 2026-12-19

After successful extraction of `Make_a_layout.ppkx` (113 resource files), the user ran **Verify Extracted Project Data** against the extracted folder. Exact reported result was `status: verified` with:

- Embedded APRX: 2 total, 2 readable, 0 unsupported.
- FileGDB workspaces: 2 total; 2 catalogues read, 0 skipped, 0 remaining, 0 failed, 0 truncated.
- Dataset references: 4 package-wide; all 4 resolved to workspaces and all 4 were found in the checked batch.
- Not found: 0; unverified: 0; ambiguous: 0; missing dataset names: 0.
- Unresolved FileGDB connections: 0; non-FileGDB connections: 0.
- Batch offset 0, limit 64, read count 2, next offset null.
- Verification used RustGIS `info.fileLayers` (native FileGDB reader with supported GDAL fallback).
- Privacy report confirms project names, workspace paths, dataset names, connection strings, and raw CIM were excluded.

This closes real-package **catalog-name verification** for this fixture. It does not load or convert datasets into map layers, validate feature rows/geometry/fields, or reconstruct the native project. The verifier's name-based selector also does not preserve feature-dataset parent association separately; duplicate bare names are treated as ambiguous and truncated catalogues as unverified. Next milestone is a separately scoped, non-destructive native data-loading/reconstruction implementation and desktop validation, using only published RustGIS v0.11.0 APIs and reporting unsupported/ambiguous references rather than guessing. PR #5 remains draft; no full project import acceptance is claimed.


## Native APRX reconstruction design gate — 2026-12-19

A design-only document was added at [NATIVE_APRX_RECONSTRUCTION_DESIGN.md](NATIVE_APRX_RECONSTRUCTION_DESIGN.md). It defines a preflight-first, append-only map reconstruction architecture against published RustGIS v0.11.0, including transaction-created identity tracking, staging maps, final map append, partial-commit semantics, rollback limits, fault-injection coverage, and explicit exclusions for standalone tables, ambiguous FileGDB names, unvalidated CRS/camera, symbology, and layouts.

**No runtime reconstruction code was enabled or changed.** The existing `arcgis_import/aprx_import_executor.py` remains a pure schedule builder; it does not execute host commands. The user's successful extraction and FileGDB catalog verification remain the latest real-package evidence and do not establish dataset loading or project reconstruction.

Current PR #5 head before this documentation-only addition was `ebf4e3754c3beed6fff8a99634da0cabb10f3bf7`; exact-head CI run [50555410372](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50555410372) was still in progress at review. The earlier run [50555205852](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50555205852) was cancelled after its platform jobs completed; private fixture checkout was skipped because the token was unavailable, so it is not private-fixture acceptance. Recheck CI for the new PR head before relying on it.


### Design documentation synchronization — 2026-12-19

The reconstruction design is linked from the repository README. The latest PR #5 head is now `55794cf0a6280c67ec64ae83d540da848e953f0f`; this commit changes documentation only. No workflow run for this exact head was visible at the time of review. Run 50555603527 is queued for the preceding documentation head `741bfc4ec70c10e89565bd41d80cbaebc54cf7a9`; it is not exact-head evidence for the README update. The preceding run 50555573758 was cancelled. Keep automated acceptance pending until a suitable exact-head run completes.
 

### Pure import-plan transaction boundary — implementation added (2026-12-19)

The APRX planner now annotates each map with a stable transaction identity derived from its CIM map key (not its display name), a single-map scope, an initial `not_started` state, and an explicit non-atomic marker. The command schedule schema is now version 2 and exposes a `transactions` collection with each map's operation range, planned state, `map.import` commit operation, transaction-owned staging-map cleanup boundary, and partial-commit semantics. These are planning metadata only: `execution_enabled` remains false and no host commands are called.

Regression tests were added for stable transaction identity and two maps with identical display names receiving distinct transaction keys and non-overlapping operation ranges. Current PR #5 head `e46946df9b142a765c47cf25ade08eacfc7e8852`; exact-head CI run [50555941557](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50555941557) was pending at the time of this note. The earlier planner-code run [50555926402](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50555926402) was superseded/cancelled. Do not claim tests passed until the latest run completes. Private fixture checkout remains subject to token availability and is not inferred from synthetic test results.


## Standalone table scheduling correction — 2026-12-19

The pure APRX planner now marks resolved standalone-table references as `defer_table_import`, with reason `native_table_add_semantics_not_verified`. The schedule builder emits these as explicit `deferred_resources`; it no longer creates `layer.addData` operations for tables or includes them in map transaction operation ranges. Unresolved or unverified table references remain blocked rather than being relabelled as deferred successes. The executable schedule remains disabled and no RustGIS host mutation is performed.

Regression coverage was updated to assert that table references produce no executable table operations and are retained in the deferred inventory. Cross-platform CI and exact-head review remain pending; no test pass is claimed until the current head's run completes. The next engineering gate remains validation of transaction identity/ranges followed by a fake-host adapter with deterministic failure injection. Keep PR #5 draft.


### Planner-level table deferral regression — 2026-12-19

The planner regression now verifies that a resolved standalone table is counted as `tables_defer_table_import`, carries `native_table_add_semantics_not_verified`, and does not appear as an add-table action. The executor test separately verifies that deferred references appear in `deferred_resources` and no table operation is emitted. Removed obsolete table-source deduplication logic from the non-executing scheduler. CI for the updated code head is pending; no test result is inferred from earlier runs.


## CI failure diagnosis and transaction validation hardening — 2026-12-19

Exact-head run [50556317616](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50556317616) failed on Linux and macOS in the unified plugin foundation test suite. The failing scheduler test fixture still declared its standalone tables with the former `add_table` action; the updated scheduler correctly rejected that stale unsupported action. Windows passed that run. The private PPKX fixture test was skipped because fixture checkout was unavailable, so no private-fixture acceptance is implied.

Updated the fixture to use the explicit `defer_table_import` action and reason, and renamed the test to describe deferred duplicate standalone tables rather than deduplication into executable work. The scheduler now also rejects a supplied transaction object if its key does not match `aprx-map:<stable map key>`, or if its scope/atomic marker contradicts single-map non-atomic semantics. Added regression tests for both invalid metadata cases. This remains a pure schedule builder; `execution_enabled` stays false and no host mutation was added. New exact-head CI is required before considering this correction validated.


### Per-map operation-range integrity — 2026-12-19

The schedule builder now verifies that per-map operation ranges are contiguous, bounded, and collectively cover the entire command list. Every operation inside a map's range must carry that map's stable key and use one of the explicitly supported planned commands (`map.new`, `layer.addData`, `group.add`, `group.setParent`). Global or unsupported operations outside a map transaction are rejected. Regression coverage asserts the two-map range boundary and confirms deferred standalone tables do not create table operations or enter a transaction range. This remains planning-only and does not call the RustGIS host. Exact-head CI is still required.


## Exact-head CI follow-up — incomplete standalone-table fixture correction (2026-12-20)

Exact-head PR #5 run [50556859280](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50556859280) exposed a second stale declaration in the scheduler regression fixture: the second map still used the former `add_table` action even though the approved planner/scheduler contract requires every resolved standalone table to be represented as `defer_table_import`. Linux and macOS therefore failed the unified plugin tests with the expected rejection of a skipped/unsupported table; the first map's fixture had already been corrected, but the second had not. The Windows job was still running at review. Private-fixture checkout was skipped on all platforms because credentials were unavailable; this is not private-fixture coverage. The Windows job did produce artifact `17337292440`, but Linux/macOS failed and the artifact has not been inspected; it is not an accepted cross-platform build and must not be offered for installation.

Corrected the remaining fixture entry in commit `5455cb64657b330a5e513b04b42a00d4b6932108`, adding the explicit `deferred_reason: native_table_add_semantics_not_verified`. Production scheduling behavior was not relaxed: standalone tables remain deferred, never emitted as `layer.addData`, and outside map transaction ranges. A new exact-head Windows/Linux/macOS run and artifact inspection are required. PR #5 remains draft; no runtime host mutation or project reconstruction is enabled.

## Exact-head cross-platform CI and artifact integrity — 2026-12-20

PR #5 head `063a5fe044514cc9cd203f6eac7db1` passed exact-head Windows, Linux, and macOS CI in [run 50557275481](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50557275481). All three jobs completed successfully. The unified plugin foundation suite reported 54 tests run on each platform; the private real-PPKX inspection test was skipped on all three because `ARCGIS_FIXTURES_TOKEN` was unavailable. The preserved converter builds/tests and platform helper protocol checks completed with platform-appropriate skips. A duplicate ZIP member warning is emitted by an intentional archive-safety test fixture; it did not fail the suite. GitHub Actions also emitted Node.js 20 deprecation warnings for checkout/setup-python/upload-artifact actions; these are workflow maintenance warnings, not test failures.

Downloaded and inspected all three artifacts from that exact run:
- Windows artifact `17337023579`, outer ZIP SHA-256 `06fc63407b9aefb2848f75ba595192373ed4045397e891d40b9ba44eaad72c52`; packaged `.rgplugin` SHA-256 `031d5f7c2495ff784ccdc9dd8c6c1e45a6c4ff0e4b00a82e9b1e375b301ef3bf`.
- macOS artifact `17337224430`, outer ZIP SHA-256 `96a3ec31b1af5c3718e5ba4ae1f83e82356397275e56eacc5c847e686f84dc01`; packaged `.rgplugin` SHA-256 `e94fc793043e4c323fdee03ebdaf1b7175ff71348cf85ce9b1662625e515be59`.
- Linux artifact `17337243736`, outer ZIP SHA-256 `02e89185cb6ddb7e6523c0edcba5e01da0aeff95caca0304f71955fed04ceb57`; packaged `.rgplugin` SHA-256 `30279e4f117d6e7679e4298e7e0de09eb3d749bbdd2b463d05508b3045724ba3`.

All outer artifact ZIPs and inner `.rgplugin` archives passed ZIP integrity checks. Each inner package contains 20 unique safe relative entries, no symlinks or duplicate paths, valid JSON manifest, plugin id `arcgis-import`, version `0.1.0`, ABI 1, minimum RustGIS `0.11.0`, the expected APRX inspection/preview command declarations, and the platform-specific style/layout helper binaries. After normalizing Windows CRLF versus Unix LF line endings, all non-binary package entries are byte-identical across platforms; the only path-set differences are the expected platform-specific helper binaries. The initially observed file-size/content differences were line-ending normalization, not divergent source versions.

Binary format inspection confirmed Windows PE32+ x86-64, macOS Mach-O arm64, and Linux ELF64 x86-64 helper executables. This is archive/manifest/binary-format validation, not a live RustGIS installation or runtime smoke test. Do not claim desktop installation or conversion acceptance from these artifacts alone.

The exact-head cross-platform CI and three artifact inspections are closed. Private fixture checkout/real PPKX CI remains open and is not counted as a pass. PR #5 remains draft. The schedule builder remains non-executing; no real host mutation, native project reconstruction, or visual-fidelity acceptance is enabled. Next engineering gate: fake-host lifecycle adapter and deterministic fault-injection tests, while keeping runtime mutation disabled.
## Fake-host contract fixture — 2026-12-20

Re-audited published RustGIS v0.11.0 tag `277d8b3f0a659a79931e0eb1a58276c92b3691a7` command implementations. Important constraints: `map.new` returns only a unique map name and activates it; `info.project` returns all map names but layer/group IDs only for the active map; `map.activate`/`map.remove` select by name; `layer.addData` returns one or more layer IDs; `group.add` returns a group ID; `map.save` writes a named map and `map.import` appends it and returns actual imported names (collision renaming is possible). The complete evidence and source links are in `NATIVE_APRX_RECONSTRUCTION_DESIGN.md`.

Added a test-only fake host model and initial command-contract tests. The model is not imported by the plugin and is excluded from `.rgplugin` packaging. Tests exercise map name allocation, active-map inventory scope, layer/group IDs, append-only save/import, collision renaming, exact-name removal, and deterministic before/after mutation failures. This is a synthetic contract fixture, not a real RustGIS adapter or host test.

Next: build a test-only transaction lifecycle runner over this fake host, with ledger ownership, stage cleanup, append verification, partial-commit semantics, active-map restoration, and deterministic fault injection. Timeout, malformed response, process termination, and temporary-file cleanup cases remain open. Runtime host mutation remains disabled.
## Permission boundary — 2026-12-20

The current process-plugin manifest requests only `files`; its shipped commands remain read-only with respect to the RustGIS project. Published RustGIS plugin documentation requires `edit` permission for project-changing commands and adding layers. Any future native reconstruction command therefore requires both `files` and `edit`, a clear append-only permission explanation, and a separately reviewed manifest change. Do not add `edit` while no mutation path is implemented.

## Fake-host transaction lifecycle runner CI and package gate — 2026-12-20

Exact PR #5 head `57bc67f7014afa5b72ba0950e84e3bec4c31428e` passed Windows, Linux, and macOS in [CI run 50558922544](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50558922544).

- The new test-only APRX transaction lifecycle runner suite ran **11 tests per platform**, all passed.
- The unified plugin test suite ran **76 tests per platform**, with **1 skipped private-PPKX inspection test** because `ARCGIS_FIXTURES_TOKEN` was unavailable.
- Preserved package importer tests: **62 passed** with one expected duplicate-archive-member warning per platform.
- Style converter tests: **5 passed**; layout converter tests: **4 passed**.
- Helper protocol suite: 13 tests per platform; platform-specific Windows/POSIX fixtures were skipped as expected.
- All three platform artifacts were downloaded and inspected:
  - Windows artifact `17338191871`: outer SHA-256 `dceb0e1f94f4c224c4d70430c580e0d79d15d235903d909f7edeb8404b1dcbaa`; inner `.rgplugin` SHA-256 `cc327c393e1951e6c889179af962726f02ab68d665dc9a8d94f74f8b34e5565c`.
  - macOS artifact `17338571556`: outer SHA-256 `3877dce93aaeed4eb1436fefcabd37a88ceb9bf1a4f75ce89e3837beb4b34c0f`; inner `.rgplugin` SHA-256 `6d4e9c5440085a80d3d07d1b399f3f3c99f4d23d6dc4f931832156f00d65af00`.
  - Linux artifact `17338212153`: outer SHA-256 `75f4161df877df0fa11766f60cc1976905f86c25cb06d0f44ab8c6df4934d05c`; inner `.rgplugin` SHA-256 `9f6318118bdfb98135e9da4a4650de9444e69b50b4b412b38e92d6f79f8b1d5f`.
- All outer and inner ZIP integrity checks passed. Each inner package has 20 unique safe entries; no duplicate, absolute, traversal, or backslash paths were found. The manifest is valid and declares ArcGIS Import 0.1.0, process ABI 1, minimum RustGIS 0.11.0, and `files` permission only.
- Binary inspection identified Windows PE32+ x86-64, macOS Mach-O arm64, and Linux ELF64 x86-64 converter binaries. All non-binary package paths and contents match across platforms after CRLF/LF normalization.

This validates CI, test-only transaction orchestration, and package integrity only. It does not enable real host mutation, prove a desktop installation, or establish native project reconstruction or visual fidelity. The private fixture checkout remains skipped, not passed. PR #5 remains open and draft.

### Remaining fake-host lifecycle coverage

The first runner milestone covers successful single-/multi-map commits, duplicate display names, preservation of earlier commits, staging cleanup, cleanup failures, post-mutation response loss, and active-map restoration on the normal path. The broader fault matrix remains open: before/after failures for every group/layer/map mutation, malformed host responses, explicit host timeout/termination cases, post-import verification faults, and active-map restoration failure. Add those tests before considering the fake-host lifecycle gate complete. Keep all production host mutations disabled.


## Expanded fake-host transaction fault matrix CI and package gate — 2026-12-20

Exact PR #5 head `142d4171b715ce65d237e036bac9ade8597e92c8` passed Windows, Linux, and macOS in [CI run 50559454781](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50559454781).

- Test-only APRX transaction lifecycle suite: **22 tests passed per platform**.
- Unified plugin test suite: **87 passed, 1 skipped per platform**. The skipped test requires private PPKX fixtures; `ARCGIS_FIXTURES_TOKEN` is unavailable to Actions.
- Preserved package importer suite: **62 passed** with one expected duplicate-archive-member warning per platform.
- Style converter tests: **5 passed**; layout converter tests: **4 passed**.
- Helper protocol suite: 13 tests per platform; Windows/POSIX-only fixture skips were platform-appropriate.
- Fault coverage now includes before/after failures for `map.new`, `layer.addData`, `group.add`, `group.setParent`, `map.save`, `map.remove`, and `map.import`; malformed layer response; lost map creation/import responses; post-import inventory failure; staging rollback failure; simulated host timeout/termination; temporary saved-map cleanup failure; and active-map restoration failure.
- All three exact-head artifacts were downloaded and inspected:
  - Windows artifact `17338413156`: outer SHA-256 `b789a81cbfb39eae36ef128d0f4c4dffe9715cea889f451070f32faa221673e0`; inner `.rgplugin` SHA-256 `d420733316604ed48f8f3b9d4f0b32d1336ce3c746627e52d4f3e717ea23eaf7`.
  - macOS artifact `17339030203`: outer SHA-256 `f8e586f495d8fb4f44e4c0f91b7f13fffb0a597b1d2e54a20b1110abe1c57a31`; inner `.rgplugin` SHA-256 `083afc2b3b113b4570037bd692455a70edb69a07d02ec46de8c309e7f706b331`.
  - Linux artifact `17337874939`: outer SHA-256 `d267f4740b5d7b3faecbaa8b2dd2bd6014ccd83e3c2b03c5967071584dcfc792`; inner `.rgplugin` SHA-256 `3f5f23f8b016c1cf14df7770a4cf84f006ccf321f0d8127d764421b188417b92`.
- All outer and inner ZIP integrity checks passed. Each package has 20 unique safe entries with no duplicate, absolute, traversal, or backslash paths. Manifest: ArcGIS Import 0.1.0, process ABI 1, minimum RustGIS 0.11.0, `files` permission only.
- Converter binaries were identified as Windows PE32+ x86-64, macOS Mach-O arm64, and Linux ELF64 x86-64. Normalized non-binary package paths and contents match across all platforms.

The expanded fault matrix is a fake-host simulation only. It does not test a live RustGIS process, real IPC timeout/termination, desktop project mutation, or visual fidelity. The private fixture test remains skipped, not passed. PR #5 remains open and draft; no runtime host mutation is enabled.


## Permission-plan documentation exact-head CI — 2026-12-20

After adding `NATIVE_APRX_PERMISSION_AND_DESKTOP_TEST_PLAN.md` and linking it from the README/design, exact PR #5 head `b4449c10278e6f2501ec2ab12659889c68fc93e9` passed Windows, Linux, and macOS in [run 50560050931](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560050931). The unified suite ran 87 tests per platform with one private-fixture test skipped.

Exact-head artifacts:
- Windows `17338846758`: outer SHA-256 `fc5a673e361083deea3090d9d71de394434baa9b0f0e5379a65fe9570c36be8c`; inner `.rgplugin` SHA-256 `1b86cc1205085b33b16c6980b220c6a974348a30a1f5a47e58b41ec01260cd07`.
- macOS `17339235559`: outer SHA-256 `077ad08b19586d088e273c251ecc911f02bf9d9fe0be427a21ccc1e0b52e37ec`; inner `.rgplugin` SHA-256 `645d7141da7859326d815c334b6a61546ed32e773346a28a6e90eedfbfc53476`.
- Linux `17338563093`: outer SHA-256 `c3832d1401ad6bf39b1f4d032f5e51d5269502a3236f7fdc89efae4479de230e`; inner `.rgplugin` SHA-256 `c0fab8392619c5ca14bee76f500c133a8203bf124311ade6874032ab0cf299df`.

All outer/inner ZIP integrity checks passed; each package has 20 unique safe entries; the manifest remains ArcGIS Import 0.1.0, process ABI 1, minimum RustGIS 0.11.0, permissions `files` only. Platform binaries are PE32+ x86-64, Mach-O arm64, and ELF64 x86-64. Normalized non-binary package contents match across platforms.

The new permission/desktop plan is a proposal only. The manifest has not changed, no `edit` permission has been added, no real host mutation is enabled, and no desktop test has been run. Private PPKX fixture checkout remains skipped, not passed. PR #5 remains open and draft.


## Published plugin-command transaction semantics and fatal-process rollback — 2026-12-20

Exact PR #5 head `78fa64191f7a9df30519e34ee2f3da769d6f02f6` passed Windows, Linux, and macOS in [CI run 50560799066](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560799066).

- Unified plugin suite: **89 tests passed, 1 private-fixture test skipped per platform**.
- The transaction runner now tests both sides of the actual RustGIS outer transaction contract:
  - A handled map-level failure is compensated and returned in a successful command result; earlier successful map imports remain in the project.
  - A simulated process termination after a later map import causes the outer plugin-command transaction to roll back the entire project to its pre-command snapshot. A temporary saved-map file remains because it is an external file write and the terminated process cannot run cleanup.
- The fake host now models project-only snapshot/restore separately from external saved-map files. This is a simulation of the published host contract, not a live RustGIS process test.
- Exact-head artifacts:
  - Windows `17339222226`: outer SHA-256 `d6bb377dd5fe70f05037135d3753b5629d900f6541730e1d38502dedb836cf68`; inner `.rgplugin` SHA-256 `66ecbc4fc2585b33b16c6980b220c6a974348a30ce57187425c484746577be7a`.
  - macOS `17339022086`: outer SHA-256 `84c902735ec0420e84f88fd697cc2f8330915a0e5b609e41e01ff692dfc0b720`; inner `.rgplugin` SHA-256 `4dc074ba368c7af0f55d136506de2c7e9904905c5dd7302320fd97a308e51166`.
  - Linux `17339321564`: outer SHA-256 `5b3a9d6908805f9bdf2d898c946792194083b588f5a106ac5eacd02c6c680cdf`; inner `.rgplugin` SHA-256 `6ce444e2effd60ab525accb8035b151b1de9548971c5abfb3d631ed9d952d97b`.
- All outer/inner ZIPs passed integrity checks; each package has 20 unique safe entries; manifest remains ArcGIS Import 0.1.0, process ABI 1, minimum RustGIS 0.11.0, `files` permission only. Binaries are PE32+ x86-64, Mach-O arm64, and ELF64 x86-64. Normalized non-binary package content matches across platforms.

This still does not establish real desktop behavior, real process termination, native map reconstruction, or visual fidelity. Private fixture checkout remains skipped, not passed. PR #5 remains draft.


## User architecture decision and stale-temp recovery model — 2026-12-19

The user approved the recommended architecture: one integrated mutating plugin command and one package-level undo step. Handled per-map failures are reported while earlier successful maps remain; fatal process failure or timeout rolls back the entire invocation. Independent per-map durability and a session/multi-command workflow are out of scope.

A test-only stale temporary-file recovery model has been added:
- Unique plugin-owned run namespace and run ID.
- Ownership marker records owner, run ID, creation time, and exact intended map files before writes.
- Next-invocation recovery only considers stale runs (24 hours in the model), exact owner/namespace, strict direct-child file names, and exact actual-vs-recorded inventory.
- Fresh runs, foreign plugin records, malformed/escaping/unlisted files, and inventory mismatches are preserved.
- Normal completion removes the exact saved map file and empty marker; simulated process termination leaves it for later recovery.

Three new tests cover old-vs-fresh/foreign cleanup, fail-closed unsafe inventory, and recovery after a simulated prior process termination. The implementation is test-only and cannot access real files. It does not prove canonical path safety, POSIX symlink/Windows reparse-point handling, race resistance, filesystem permissions, or real RustGIS temp APIs. Production filesystem recovery remains a gate before host mutation.

Exact importer code head: 430407272a96ababadf852292966591847394d57. Its exact-head CI result is pending. Previous verified baseline remains [run 50560799066](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560799066): 24 lifecycle tests / 89 unified tests per platform, one private-fixture test skipped. Do not conflate that baseline with the new 27-test lifecycle code.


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


## Newly identified gate — desktop command time ceiling

Published v0.11.0 source review confirms the desktop process-plugin command is capped at 120 seconds regardless of a longer declared timeout. Host calls already in progress cannot be cancelled; fatal timeout rolls back the entire plugin command. Tools cannot perform the same current-project mutation because they run off-thread against models/copies.

The approved package-level undo design must therefore include a conservative internal deadline, preflight size/work estimation, and performance tests against realistic and largest-supported datasets. A 90-second internal target is proposed only as an engineering margin, not a proven safe limit. No runtime timing or desktop performance has been tested.

## APRX desktop execution-budget model — 2026-12-19

Added test-only `tests/aprx_execution_budget.py` and `tests/test_aprx_execution_budget.py` (11 regression tests). The estimator accepts only explicitly disabled schedules and requires caller-supplied measured upper bounds for each host command, preflight/report overhead, layer-add throughput, and a byte estimate for every selected dataset. Missing/invalid calibration or source sizes fail closed. The lifecycle estimate includes existing-map snapshot/restore, per-map staging/save/remove/import/verification, and temporary-file cleanup.

A monotonic deadline guard refuses to start another host call unless its calibrated upper bound plus cleanup reserve fits. The proposed 90-second internal deadline and 15-second reserve are not measured values; the published RustGIS v0.11.0 desktop cap remains 120 seconds. The new code is under `tests/`, is not packaged, is not integrated with the fake-host transaction runner, and cannot call RustGIS. Local isolated validation: 11/11 new tests passed. Exact-head cross-platform CI is pending. No desktop timing, runtime mutation, edit permission, or performance acceptance is claimed.

Next gates: exact-head Windows/Linux/macOS CI; integrate the budget refusal into the fake-host runner and prove it occurs before the first project mutation; define a defensible per-dataset size source; then collect conservative timing measurements in an approved disposable RustGIS project before any production calibration or runtime guard is considered.

### Fake-host budget preflight integration — 2026-12-19

The test-only transaction runner now optionally accepts budget calibration and per-layer byte estimates. It obtains the existing map count with one read-only `info.project` call and invokes `require_schedule_budget` before map snapshots/activation or any project mutation. Three new lifecycle tests assert: over-budget work is refused with the project snapshot unchanged; missing source-size data is refused with the project snapshot unchanged; and a within-budget plan proceeds and returns its estimate. The separate budget module has 11 focused tests. The per-call monotonic deadline helper is not yet connected to every host request. Exact-head CI for the new code is pending. No live host timing, desktop mutation, or production execution is enabled.

## APRX execution-budget prototype exact-head CI and artifact acceptance — 2026-12-19

Exact PR #5 head `bb0d761f79e096d2b5d14ff949db2c4fc21f51fb` passed Windows, macOS, and Linux in [CI run 50563622046](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50563622046).

- Unified plugin suite: **106 tests passed per platform; 1 private-PPKX fixture test skipped** because `ARCGIS_FIXTURES_TOKEN` was unavailable.
- The 11 execution-budget tests and 3 fake-host pre-mutation budget tests are included in that total.
- Preserved package importer suite: **62 passed**, one expected warning.
- Style converter: **5 passed**; layout converter: **4 passed**.
- Helper/binary protocol suite: 13 tests per platform; expected platform-specific skips (Windows 5, macOS/Linux 2).
- All three artifacts were downloaded and inspected. Each outer ZIP and inner `.rgplugin` passed integrity checks; each plugin has 20 unique safe entries, no symlinks/traversal/duplicates, valid ArcGIS Import 0.1.0 manifest, ABI 1, minimum RustGIS 0.11.0, and `files`-only permission. No test files are packaged.
- After normalizing CRLF/LF, all 18 non-binary package files match byte-for-byte across platforms. The two platform-specific helpers are Windows PE32+ x86-64, macOS Mach-O arm64, and Linux ELF64 x86-64.

Artifact IDs and hashes:
- Windows artifact `17340178500`: outer SHA-256 `29652aa55aaf5e38b3eec6ada9b1f22fdb86bfd45053642d300d8dec32ac7a83`; inner plugin SHA-256 `0f6278c33bc30528455e9ce471cc1c76846e598c487bc935ffec3a87496e9ed1`.
- macOS artifact `17340700606`: outer SHA-256 `e239c2b6e7c23b3105a1341725ef2dbd4bb305b916a1caac9f4f487c05803243`; inner plugin SHA-256 `ed03e05c15c034028b1e6bd86ebcd4b3774305700da2441f02d6f492ebc6bc4b`.
- Linux artifact `17339604633`: outer SHA-256 `4b0ecf3c3160cc45279e25984edad3188c769c8bf02104a0429ef866db78c6f8`; inner plugin SHA-256 `dfa4c6a3e8355b59b22c8e7cae5534da4de51277c2e083bfae39771e5304346f`.

This closes exact-head cross-platform CI and package-integrity validation for the test-only budget prototype. It does not establish real host timing, desktop performance, native reconstruction, or private-fixture CI coverage. The per-call deadline guard is not yet wired around fake-host operations; source-size estimates still require a defensible derivation. No runtime mutation or permission change is enabled.

### Source-size evidence audit — 2026-12-19

The published RustGIS v0.11.0 `info.fileLayers` implementation (`crates/engine/src/cmd/layer.rs::listed_layers`) returns a catalog `count` and dataset `layers` names for FileGDB workspaces; it does not return per-dataset byte sizes or feature counts. The APRX planner therefore cannot derive feature-level workload sizes from the current native catalog response.

The PPKX inspection inventory does retain each extracted file's relative `path` and uncompressed `size_bytes`. A defensible conservative upper bound can be computed by summing all inventory bytes beneath a matched `.gdb` workspace and assigning that workspace total to each selected layer from it. This intentionally overcounts when multiple layers share a workspace and may reject work that would actually fit; it is safer than inventing per-layer sizes. The workspace-inventory mapping helper and regression tests are the next implementation step. Do not present this bound as a measured dataset size or performance result.

### Workspace inventory-derived budget bounds — 2026-12-19

Added a fail-closed helper that derives a conservative byte upper bound for each selected layer by summing all uncompressed package-inventory file sizes beneath its matched FileGDB workspace. The whole workspace total is deliberately reused for each layer in that workspace; this is not a per-dataset size and can overestimate multi-layer imports. The fake-host runner now accepts the original plan and package `files` inventory and derives this mapping before its read-only map inventory call. Invalid paths, missing inventory, case-colliding files, and unverified sources are rejected before any host call.

Six new workspace-bound tests and two runner integration tests were added. The isolated budget module now has 17 tests; the runner has 5 budget-preflight regressions. Exact-head cross-platform CI is pending. No real host timing or project mutation is enabled; the per-call deadline guard remains unintegrated.

### Per-host-call monotonic deadline enforcement — 2026-12-19

Integrated the existing monotonic deadline model into the test-only fake-host transaction runner. When budget calibration is supplied, the runner wraps the injected fake host before its first read-only map-inventory request. Every subsequent fake-host request is checked before dispatch against the calibrated per-command upper bound; `layer.addData` adds the selected node's package-inventory workspace byte bound divided by the calibrated throughput. After a successful response, elapsed call time is checked against that upper bound and overruns are surfaced as host-call-started errors so recovery does not assume the operation never ran.

Normal calls must fit while preserving the *remaining* cleanup reserve. Cleanup-mode calls consume that reserve as a shared pool and must also fit the remaining wall-clock deadline. The conservative reserve minimum is calculated from six `info.project` calls, two `map.activate` calls, one `map.remove` call, and one temporary-file cleanup allowance; insufficient calibration is rejected before project mutation. Snapshot active-map restoration, rollback inspection/removal, final active-map restoration, and the final preservation check use cleanup mode. A pre-call refusal is distinguished from a command that actually started, allowing only the former to retry staging cleanup from the reserved pool.

The host inventory-call estimate was corrected to `existing_map_count + 8 * transaction_count + 5`, matching the fake runner's success-path `info.project` requests. New regressions cover cleanup-pool consumption, normal-call refusal after time elapses between operations, host-call upper-bound overrun, and the minimum cleanup reserve. Exact-head Windows/macOS/Linux CI is pending. This is still test-only and uses synthetic calibration in tests; no measured desktop performance, live host execution, or project mutation is claimed.

### FileGDB inventory provenance hardening — 2026-12-19

Hardened the workspace byte-bound mapper to require each matched layer's declared workspace and matched-source workspace to agree after separator/case normalization, reject reused selected-layer node keys, and include only inventory members explicitly classified by the package inspector as `File geodatabase component`. This prevents a mismatched source path or unrelated package resource from being counted as a valid workspace-size bound. Windows single-backslash paths are normalized correctly. Three focused regressions cover workspace disagreement, duplicate node keys, and non-FileGDB inventory members. The budget test module now contains 23 tests; the transaction-runner test module contains 36 tests. Exact-head CI for this hardening is pending.

### Workspace-path test fixture correction — 2026-12-20

Exact-head run [50570761595](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50570761595) exposed the same single failure on macOS and Linux in `test_invalid_workspace_path_is_rejected`. The helper correctly detected that the test had supplied two different workspace paths (layer versus matched source) before reaching the intended traversal-path assertion. The fixture now sets both fields to the same deliberately unsafe `../outside.gdb` path, so the test exercises path traversal rejection rather than the earlier identity check. This is a test-only correction; the mapper's production validation order is unchanged. Correction commit: `23b9389ea84d8310e8147b9c75b87bbfbd48eaf9`. A fresh exact-head Windows/Linux/macOS run is pending. Run 50570761595 is not a pass; Windows was still running when the failure was diagnosed, while macOS and Linux failed the same assertion. Private PPKX fixture tests remain skipped because `ARCGIS_FIXTURES_TOKEN` is unavailable.

### Exact-head deadline/inventory CI and artifact acceptance — 2026-12-20

Corrected PR #5 head `8567d5504014df2388f8fb25b1ff86cd4f7a6720` passed Windows, macOS, and Linux in [CI run 50570988332](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50570988332).

- Unified plugin foundation: **124 tests passed per platform; 1 private PPKX fixture test skipped** because `ARCGIS_FIXTURES_TOKEN` was unavailable.
- Preserved package importer: **62 passed per platform, 1 expected warning**.
- Helper protocol: **13 tests per platform**; Windows skipped 5 platform-specific tests, macOS/Linux skipped 2 each.
- The corrected workspace traversal fixture passed. The 23-test budget module, 36-test transaction-runner module, workspace provenance checks, cleanup-reserve checks, and deadline integration all passed as part of the unified suite.

All three exact-head artifacts were downloaded and inspected. Each outer ZIP and inner `.rgplugin` passed CRC checks; each contains 20 unique safe entries, no symlinks/path traversal/case collisions/test files, and a valid version 0.1.0 / ABI 1 / minimum RustGIS 0.11.0 / `files`-only manifest. All 18 non-binary entries match byte-for-byte after CRLF/LF normalization. The two platform-specific helpers have the expected formats: Windows PE32+ x86-64, macOS Mach-O arm64, and Linux ELF64 x86-64.

Artifact IDs and SHA-256:
- Windows artifact `17343556795`: outer `f9c3326dd1c73c153f1ee0c4c42fd382d6741204c0de1a65e7c768c1ce47bee2`; inner plugin `2d92827468b718964fe88e186b07430f3deaa409e673109d34ab42e2df711990`.
- macOS artifact `17343042783`: outer `c98fb9e3a4eca58c989d564e5918ddae5c25e2e924253d01a05950e2b8c3bf82`; inner plugin `29140cf7ebedaf2e0b800326f462abeeb2922ce8a2641df10af4723c9296366d`.
- Linux artifact `17343053331`: outer `52162c09922d4da3cbe35f9c9b2e7ef32dc86124511963c200b656f827a3e7c7`; inner plugin `e80e99caae398ed2bdac6d0fc6c193309ba7476b71e9aadb05230351ddfcb79a`.

This closes exact-head CI and package-integrity validation for the fake-host deadline/workspace-bound prototype. It does not establish real host timing, live desktop mutation, native APRX reconstruction, or visual fidelity. PR #5 remains draft and the manifest remains `files`-only.


## Per-add resource inventory and project-global recovery reporting — 2026-12-20

The test-only fake-host transaction runner now explicitly reports project-global table side effects around each `layer.addData` call.

- Snapshot the full active-map inventory and project-global table inventory immediately before each add.
- Compare the full post-add `info.project` inventory against that before-state: detect newly added layer IDs, removed/changed pre-existing layers or groups, map/active-map changes, and added/removed/changed project-global table IDs.
- Treat table changes as project-global side effects that are not owned by the staging map. Removing the staging map is not described as a complete rollback when a table side effect remains.
- RustGIS v0.11.0 exposes `info.project` table IDs and the undoable `table.remove {"table": id}` command. The command is an edit (the command spec defaults to `mutates: true`) and therefore requires the plugin's `edit` permission; the outer plugin command supplies the single undo snapshot.
- The fake-host runner now removes at most one newly added table by its exact observed ID, then verifies that the complete project-table inventory exactly matches its baseline. A lost `table.remove` response is resolved by inventory verification. Multiple added tables, changed/removed pre-existing tables, or failed verification remain `recovery_required`; no guessed cleanup is attempted.
- Return a structured `project_global_recovery_required` flag, recovery status, and separate added/removed/changed/cleaned-up table ID lists.
- Validate malformed `layer.addData` response IDs separately from before/after inventory mismatch so failures identify the actual contract violation.
- Add fake-host regressions for added, removed, and changed project tables, including proof that staging-map cleanup does not erase or misreport the remaining global side effect.

Implementation commits:
- Runner: `4bde3e9900d31b46e289b6470558078dd3f15024`.
- Budget expectation correction: `b64dd0460f07ed7ea55a5295c9d14f736e7a0378`.
- Runner regressions: `0c055e2d82264693b8233701089bdd0a6e729e49`.

The preceding exact PR-head run [50571624699](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50571624699) failed on Linux/macOS because the estimator test expected 15 `info.project` calls instead of the current 17, and the malformed-response test expected a specific error that the combined validator no longer emitted. Windows passed that run. The expectation and validation diagnostics have been corrected; no passing result is claimed until the new exact-head CI finishes.

This remains a fake-host/test-only contract model. It does not prove a real RustGIS `layer.addData` call creates project-global tables or that its response/inventory timing matches the fake host. The published `table.remove` command's exact-ID and undo contract is source-audited, but no live importer host mutation is enabled. The manifest remains `files`-only; enabling the future transaction workflow requires explicit `edit` permission approval and disposable-project desktop acceptance.


## Exact-ID standalone-table cleanup and failed-add recovery — 2026-12-20

The earlier project-global inventory report has been extended using the published RustGIS v0.11.0 table-removal contract.

- The runner now detects project-table side effects even when `layer.addData` mutates and then returns an error or loses its response.
- For exactly one newly added standalone table whose ID is absent from the original inventory, it calls `table.remove` with that exact numeric ID and verifies the complete project-table inventory returns to the baseline.
- If the `table.remove` response is lost after the host applies the removal, the follow-up `info.project` inventory determines whether cleanup succeeded.
- It does not remove multiple newly added tables, restore changed/removed pre-existing tables, or guess when inventory verification fails; those cases remain `recovery_required`.
- The execution budget now includes the possible `table.remove` call and reserved inventory-verification calls. Synthetic test calibration is not desktop timing evidence.
- Added fake-host regressions for exact-ID cleanup, failed `layer.addData` after mutation, lost `table.remove` response, refused table removal, multiple table additions, and pre-existing table changes/removals.

Relevant implementation commits:
- Fake host table command: `e512ab75f4e508c5f629863e01baee2c1f87bb85`.
- Budget and cleanup reserve: `aadc9363a7d5b13c82b1a008bdb2393ca843cffd`, `58d8adee5ba3e2257542950244d7788138d0e285`.
- Runner cleanup and verification: `caf2c24e8753025106605a1e9888299a12c05020`, `4886478d0a629ecf7b4c9bf7c5825630215ccb12`.
- Regression tests: `8b8d84bcfe42aae02ef223e47a6f668f953def23`, `fb801b61e1e3b4ebe24cb0ea4048d38954b6516b`.
- Exact PR head including documentation: `cde1651ba3896b9ff1b33cf74478dfa65a595d6a`.

This earlier pending state was superseded by exact-head run [50573632648](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50573632648), which passed on Windows, macOS, and Linux and whose artifacts were inspected; see the acceptance record below.

No live importer host adapter or runtime mutation is enabled. The manifest remains `files`-only. The `table.remove` permission/undo contract is source-audited, but live use still requires explicit `edit` permission approval and disposable RustGIS Desktop acceptance.


## Exact-ID table cleanup: exact-head CI and artifact acceptance — 2026-12-20

Implementation code head `c3ef677ef006deae192ebdab179edd42b25f96e1` passed [Windows, macOS, and Linux CI run 50573632648](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50573632648).

Test results per platform:
- Unified plugin foundation: **132 passed, 1 skipped**. The skipped test is the private PPKX fixture inspection because `ARCGIS_FIXTURES_TOKEN` was unavailable.
- Preserved package importer: **62 passed, 1 warning**.
- Helper protocol: **13 tests**; Windows skipped 5 platform-specific tests, macOS and Linux skipped 2 each.
- All three workflow jobs completed successfully.

All three platform artifacts were downloaded and inspected:
- Linux artifact `17344816163`, outer ZIP SHA-256 `f3fd7dd3c3d2ca8b0601b1821d4973c7e536db60869ccffd7614f63e6e7874ed`, inner `.rgplugin` SHA-256 `e37a3f908baecf2ceecafa582d659f717ab620574f483640aaecc9b9561531a1`.
- macOS artifact `17344786045`, outer ZIP SHA-256 `8e12ae42cf0f96b3db43a68fc220774ad417b093cf72897397ca2424672b927b`, inner `.rgplugin` SHA-256 `ecef00e60d90280b2bcdbd199dbeb17f46526340e619f7aea7399233aa597279`.
- Windows artifact `17343888875`, outer ZIP SHA-256 `848c58fe8b7be499026d0b010f8edda0a7a7e28d64d6e70374c994d53609883d`, inner `.rgplugin` SHA-256 `8b497404aceab60a478a54352c1ec6f2a8de53e679680ef89a465e82d0c62d8f`.

Package inspection:
- Each `.rgplugin` contains 20 unique entries; no unsafe paths, symlinks, case-collisions, test files, bytecode, or `.git` content.
- All 18 non-binary files match across platforms after normalizing CRLF/LF line endings.
- The manifest is consistent across platforms: version 0.1.0, process runtime, ABI 1, minimum RustGIS 0.11.0, and `files`-only permissions. Its registered commands remain `support-summary`, `verify-extracted-data`, and `preview-aprx-import-plan`; there is no live APRX execution command.
- Platform helper binaries have the expected formats: Linux ELF64 x86-64, macOS Mach-O arm64, and Windows PE32+ x86-64.

This accepts the test-only transaction-safety changes and packaged build artifacts for the validated code head. It does not establish a live RustGIS Desktop import, real host timing, or native APRX reconstruction. The manifest remains `files`-only, PR #5 remains draft, and no release or merge is authorized.

The next map-import verification criterion was completed and accepted at code head `b16263fefcaa12f86e07a739f2b358481c185dd1` in run 50574716468; see the acceptance record below.


## Map-import identity and standalone-table invariants — exact-head acceptance — 2026-12-20

Implementation code head `b16263fefcaa12f86e07a739f2b358481c185dd1` passed Windows, macOS, and Linux in [CI run 50574716468](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50574716468).

The test-only runner now:
- Compares the exact staged layer/group ID sets against transaction-owned IDs before saving.
- Compares exact imported layer/group ID sets after explicit activation; count-only verification is no longer sufficient.
- Verifies standalone-table inventory remains identical after `map.import` and after activation.
- Inspects full map/table inventory after a failed or response-lost `map.import`; any added, removed, or changed table is reported as project-global recovery required, and the imported map remains unverified.
- Rejects boolean group IDs and cross-checks numeric group IDs against the actual staged inventory.
- Includes the extra post-import failure inventory read and `table.remove` command in the execution-budget model. The cleanup reserve now accounts for nine `info.project` reads, two `map.activate` calls, one `map.remove`, one `table.remove`, and one temporary-file cleanup upper bound.

Per-platform tests:
- Unified plugin foundation: **141 passed, 1 skipped**. The private PPKX fixture remains skipped because `ARCGIS_FIXTURES_TOKEN` is unavailable.
- Preserved package importer: **62 passed, 1 warning**.
- Helper protocol: **13 tests**; Windows skipped 5 platform-specific tests, macOS/Linux skipped 2 each.
- Runner test module: 52 test methods. Execution-budget test module: 25 test methods.

Artifacts for run 50574716468:
- Linux artifact `17344653639`, outer ZIP SHA-256 `70ff3a6ea60939b655c35f653f0efb8dc47974c319ea3f1a242e55c7bc752388`, inner `.rgplugin` SHA-256 `447b52bd83f2a177ad748d61c76d2572a530dd5679aa90c89c34e3256ebfcc1`.
- macOS artifact `17345530226`, outer ZIP SHA-256 `7ba337f70875a782e11df8b914cf69fc566aa54fc38da662d942078d8bbf4be7`, inner `.rgplugin` SHA-256 `a5637068456da63d7fc3175500dfacc8b1bbf8da41da874162b4d0b74dcc1482`.
- Windows artifact `17345186142`, outer ZIP SHA-256 `51a22f101a0ce7ada01e89a23e44d79d038ac240a141b8ef037626497da76edd`, inner `.rgplugin` SHA-256 `fc55d0e4db8a47577a581309799f9d1bb116ae0bd203ad1c992b0db738bbe2d1`.

All three packages contain 20 unique safe entries, no symlinks/path traversal/case collisions/development files, and 18 shared non-binary files that match after CRLF/LF normalization. Manifest metadata is consistent: process runtime, ABI 1, minimum RustGIS 0.11.0, `files`-only permissions, and only the three existing read-only commands. The binaries are Linux ELF64 x86-64, macOS Mach-O arm64, and Windows PE32+ x86-64.

This accepts the fake-host map-import identity and table-inventory verification model and its packaged artifacts. It does not establish live RustGIS Desktop behavior, real host timing, or native APRX reconstruction. Keep the manifest `files`-only and PR #5 draft.

Map-name response recovery and temporary-file cleanup checks were added and validated at code head `78d60c7f2503fe1ba30a53b8d8be4c0cf1ea7162` in run 50575241799; see the current acceptance record below.


## Map-name response recovery, temporary cleanup, and process-runtime trust — exact-head acceptance — 2026-12-20

Implementation code head `78d60c7f2503fe1ba30a53b8d8be4c0cf1ea7162` passed all Windows, macOS, and Linux jobs in [CI run 50575241799](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50575241799).

The runner now recovers the actual newly imported map name from the verified map inventory when the `map.import` response is missing or inconsistent. If the inventory shows exactly one new map, that actual name is reported; if it shows multiple or no new maps, no guessed imported-map name is returned. The mismatch case remains `imported_unverified` and the saved temporary map file is cleaned up.

Temporary-file behavior remains a fake-host model:
- A lost `map.save` response after the file is written still reaches cleanup.
- `map.import` failure before/after mutation and lost responses clean the manifest-owned temporary file when the process remains alive.
- Simulated process termination leaves the temporary file and manifest tracked; a subsequent run performs stale-run recovery.
- The model does not yet prove real filesystem deletion by a live RustGIS process plugin.

Per-platform test results:
- Unified plugin foundation: **142 passed, 1 skipped** (private PPKX fixture skipped because `ARCGIS_FIXTURES_TOKEN` was unavailable).
- Preserved package importer: **62 passed, 1 warning**.
- Helper protocol: **13 tests**; Windows skipped 5 platform-specific tests, macOS/Linux skipped 2 each.
- Runner test module: 53 test methods. Execution-budget test module: 25 test methods.

Artifacts for run 50575241799:
- Linux artifact `17345068381`, outer ZIP SHA-256 `9010fd99ad88e369500deb147c1528e93843d98eced1d2fb055233c90783402b`, inner `.rgplugin` SHA-256 `86073afbcdf0461855075797fd87b685277333427418aaaf0723cdd1b5c79841`.
- macOS artifact `17345545559`, outer ZIP SHA-256 `6c570f1ad4d3ed8d8645ff432d91d26bba52fca37469803851a57b13a9336af9`, inner `.rgplugin` SHA-256 `50bac51f304431326e8f853e1630f2a34adb0df906d13a38f938e774cce76007`.
- Windows artifact `17344634693`, outer ZIP SHA-256 `f4afef1f69887da1b487ebfc8b3a68dcc7b1af7d92010eedfa74344d6930e226`, inner `.rgplugin` SHA-256 `e5506b0b233f344bd2371239aafda6cfb2720392ea982fdd7b8ff3ce2dbdf1de`.

All three packages contain 20 unique safe entries, no symlinks/path traversal/case collisions/development files, and 18 common non-binary files that match after CRLF/LF normalization. Manifest metadata is consistent: process runtime, ABI 1, minimum RustGIS 0.11.0, `files`-only declaration, and the three existing read-only commands. Platform binaries are Linux ELF64 x86-64, macOS Mach-O arm64, and Windows PE32+ x86-64.

### Security qualification — process runtime is not sandboxed

RustGIS v0.11.0 explicitly documents that `runtime: "process"` plugins run on the user's computer and are not sandboxed. The manifest's `files`-only declaration is **not** an OS-level filesystem sandbox. The plugin process must be treated as trusted executable code and can use ordinary operating-system file APIs.

Also, `map.import` and `table.remove` require `edit` permission; `map.save` is a `.view()` file operation. Adding `edit` would broaden the plugin's host transaction capability and cause plugin commands to be treated as mutating. Keep `edit` disabled until explicit user approval and disposable RustGIS Desktop acceptance. Do not claim this process plugin is sandboxed.

This accepts the fake-host map-name/temporary-cleanup model and package artifacts. It does not establish real filesystem cleanup, live RustGIS Desktop behavior, or native APRX reconstruction. PR #5 remains draft; no release or merge is authorized.

Next acceptance criterion: complete the native process-plugin trust decision and audit the remaining host failure/rollback paths. Do not enable live import or add `edit` permission without explicit approval.


## Group parent and direct-layer membership verification — exact-head acceptance — 2026-12-20

Implementation code head `b5a192fe1109ce43c88b784af32aeacc89656e35` passed all Windows, macOS, and Linux jobs in [CI run 50575894395](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50575894395).

The runner derives expected group parent IDs and direct layer membership from `group.add` and `group.setParent` schedule operations. It verifies this structure before saving the staging map and again after importing/activating the saved map. It rejects malformed boolean/non-numeric parent or child IDs. New regressions cover staging and imported group parent mismatch, direct-layer membership mismatch, and boolean parent IDs.

Per-platform test results:
- Unified plugin foundation: **147 passed, 1 skipped** (private PPKX fixture skipped because `ARCGIS_FIXTURES_TOKEN` was unavailable).
- Preserved package importer: **62 passed, 1 warning**.
- Helper protocol: **13 tests**; Windows skipped 5 platform-specific tests, macOS/Linux skipped 2 each.
- Runner test module: 58 test methods. Execution-budget test module: 25 test methods.

Artifacts for run 50575894395:
- Linux artifact `17345203796`, outer ZIP SHA-256 `0615afcf7af74466151db8b81b00720f7724f055f94347830bb29850679c030a`, inner `.rgplugin` SHA-256 `db2843da3e065014684d5826d5a65e961ce4476715280dd835879a7ef21efb58`.
- macOS artifact `17345318859`, outer ZIP SHA-256 `3c55217fe4279d650037bd115a1072b9830780b1cd734e91a55865c1b9be2641`, inner `.rgplugin` SHA-256 `1b4c8b460f5c8dcf01c995f8da73ca8d46a435c08f6c00acbe7923ae03a6bca0`.
- Windows artifact `17344414965`, outer ZIP SHA-256 `cc443ad85702572f654977df0734dd407f0a81db3137a24540b4a8020d618c2b`, inner `.rgplugin` SHA-256 `066fed969edf5e7998eb4eaca24966925569ac14c5dbacc43cf320c523670f43`.

All packages contain 20 unique safe entries, no symlinks/path traversal/case collisions/development files, and 18 common non-binary files that match after CRLF/LF normalization. Manifest metadata is consistent: process runtime, ABI 1, minimum RustGIS 0.11.0, `files`-only declaration, and the three existing read-only commands. Platform binaries are Linux ELF64 x86-64, macOS Mach-O arm64, and Windows PE32+ x86-64.

The public `info.project` inventory exposes ordered layer IDs and group IDs, names, direct child layer IDs, and parent group IDs. It does not emit the outline directly, but those fields are sufficient to port RustGIS `Map::outline`; exact mixed-outline verification remains pending. Group names, parentage, and direct membership are now verified.

This accepts the fake-host group parent/direct membership checks and packaged artifacts only. It does not establish live RustGIS Desktop behavior, complete drawing order, or native APRX reconstruction. The process runtime remains unsandboxed; `files`-only is not an OS-level filesystem sandbox. Keep `edit` disabled until explicit user approval and disposable Desktop acceptance. PR #5 remains draft.

Next acceptance criterion: verify group names and investigate whether any published RustGIS query exposes mixed layer/group outline order; otherwise document sibling ordering as an explicit fidelity limit.


## Group-name verification — exact-head acceptance — 2026-12-20

Implementation code head `9db0a7c16e42e4522d3c7bdf18ab4877d44364e9` passed Windows, macOS, and Linux in [CI run 50576595301](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50576595301).

The runner now verifies group names against the schedule both before saving and after import. Expected names mirror RustGIS v0.11.0 `group.add` trimming behavior; the fake host rejects empty/non-text names and trims whitespace. Regressions cover stage/import name corruption and whitespace normalization. The first run 50576393099 failed because the whitespace test inspected the original active map after the runner restored it; the fixture now checks the imported map by its committed name.

Per-platform test results:
- Unified plugin foundation: **150 passed, 1 skipped** (private PPKX fixture skipped because `ARCGIS_FIXTURES_TOKEN` was unavailable).
- Preserved package importer: **62 passed, 1 warning**.
- Helper protocol: **13 tests**; Windows skipped 5 platform-specific tests, macOS/Linux skipped 2 each.
- Runner test module: 61 test methods. Execution-budget test module: 25 test methods.

Artifacts for run 50576595301:
- Linux artifact `17345238359`, outer ZIP SHA-256 `7a8cd09f37947aa0a1746be9826755ad10dc2dadab50fbce1b9e6d2088df2f68`, inner `.rgplugin` SHA-256 `3a0f5459b51056d795b4413cfe8f489074ee6a08a38499a75c1a3d9e7b8cd225`.
- macOS artifact `17345792396`, outer ZIP SHA-256 `35cefc42bd01c5e3f6c3f283ec9621f069a84579aa9d8d089024f96a9c0e56b3`, inner `.rgplugin` SHA-256 `4c98b2328e4b10455c923998fc153e8cd44d6449aa54c62b14734a9ea4ab2b9b`.
- Windows artifact `17345956908`, outer ZIP SHA-256 `77cc6ef9c892b2e8c3e796d2496bd334f2a071483f6b59be22ff6aed077b0e63`, inner `.rgplugin` SHA-256 `7250298de92fa5a691d7b4251ed9b9f61d62a477582bf2c1f65b54385fa94f32`.

All packages contain 20 unique safe entries, no symlinks/path traversal/case collisions/development files, and 18 common non-binary files that match after CRLF/LF normalization. Manifest metadata remains process runtime, ABI 1, minimum RustGIS 0.11.0, `files`-only declaration, and three existing read-only commands. Platform binaries are Linux ELF64 x86-64, macOS Mach-O arm64, and Windows PE32+ x86-64.

### Mixed-outline verification — completed test-only milestone

The transaction runner now ports RustGIS v0.11.0 `Map::outline` from `info.project` layer order plus group IDs, direct child layer IDs, and parent IDs. It derives the expected top-first tree from the schedule's `order_path` values and verifies the staging map before save and the imported map after import. This is a test-only contract model. The map-level `CIMMap.layers` bottom-to-top direction is documented; applying the same direction to nested `CIMGroupLayer.Layers` remains provisional and is not validated by these fake-host tests. The fake host uses a shared map-local layer/group ID allocator, inserts new layers at the top, and models `group.setParent`/`place_group` movement and group anchors. The read-only schedule builder currently creates groups top-first, uses the previous/lower CIM sibling as the `before` anchor, and handles empty groups as a leading block in ascending CIM order according to that provisional nested interpretation.

This remains a test-only contract model. It does not establish live RustGIS Desktop behavior or real PPKX fidelity. The private PPKX fixture test was skipped because the fixture checkout/token was unavailable.

### Completed structural preflight; remaining serialized-group-order evidence

- [x] Enforced RustGIS v0.11.0 `MAX_GROUP_DEPTH = 8` in the read-only plan builder before schedule construction; the fake host and `Map::outline` test port share the same limit.
- [x] Validated non-empty, parent-consistent, unique `order_path` values before staging commands begin.
- [x] Reassessed the map-level direction claim: Esri documents relative CIMMap drawing behavior and identifies `CIMMap.Layers` as an array of paths, but does not explicitly map ascending serialized indices to top-to-bottom Contents-pane order. Preserve serialized order and report arbitrary-project visual direction as unverified; retain the nested-group direction gate below.
- [x] Added regressions for multiple layers inside nested groups, multiple empty groups at root and nested levels, missing/duplicate IDs, and the eight-level depth boundary.

The process runtime remains unsandboxed; `files`-only is not an OS-level filesystem sandbox. Keep `edit` disabled until explicit user approval and disposable RustGIS Desktop acceptance. PR #5 remains draft.


### Exact-head mixed-outline CI and artifact inspection — 2026-12-20

- Code head: `10c9177025c3f63250f4ca66b8d17a19a9487894`.
- PR CI: [50578356998](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50578356998) — Windows, macOS, and Linux all passed.
- Push CI: [50578353994](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50578353994) — Windows, macOS, and Linux all passed.
- Unified plugin foundation: 158 tests passed per platform; one private PPKX fixture test skipped because fixture checkout was unavailable.
- Preserved package importer: 62 tests passed per platform, with one expected duplicate-member warning.
- Helper protocol: 13 tests per platform; Windows skipped five POSIX-only cases, macOS/Linux skipped two Windows-only process-tree cases.
- APRX test modules at this head: transaction runner 65 tests, executor 17 tests, execution budget 24 tests, fake host 11 tests.

PR-run artifact inspection:

| Platform | Artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Linux | `17346179349` | `341505160632aebc5275b53eb20ad124fdc264a876b6c80b06302a77e2363c68` | `f0b403d7ae800d9762841c92e5f3978a928fa33bf81f0cbf1d8d4b1bfb1e6994` |
| macOS | `17346408588` | `00919c896b35a4c1ad31655f6c92120bc55a97378c5f48260c6d2712b9c7f06b` | `c65c5471f638b8925a465897b709fab335e42bdb7c5999f5d02705f9f74d57e9` |
| Windows | `17346309103` | `a8605016a8a7bca9ef309450c1b1ac02718e1b7e1fa3e9f0dc5da429b2555159` | `361d5215c560ccc451681c886843e632d0018eee07eaad09ad58388506841bae` |

All three packages contain 20 unique safe entries with no absolute paths, traversal paths, duplicate entries, or backslash path separators. All retain `files`-only permissions, process runtime, minimum RustGIS 0.11.0, and the three existing read-only commands. The 18 common non-binary files match after CRLF/LF normalization. Platform binaries have expected ELF64, Mach-O arm64, and PE32+ signatures.


## Explicit deferred-resource planning — exact-head test-only acceptance — 2026-12-20

The planner emits a deterministic `deferred_resources` inventory for unresolved layer/group references, unverified/ambiguous/missing/unsupported data sources, unreachable maps, and standalone tables. The executor accepts a partial plan and schedules only verified resources. Deferred resources never become native host commands. If a group is deferred, its descendants are also deferred rather than being imported outside their intended hierarchy.

Exact implementation head: `6d26a539047de62a1402212a3860e9afef3e1076`.

- Push CI [50640627080](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50640627080) and PR CI [50640630081](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50640630081) passed on Windows, macOS, and Linux.
- Unified plugin foundation: 168 tests passed per platform; one private real-PPKX inspection test skipped per platform because `ARCGIS_FIXTURES_TOKEN` was not configured.
- Preserved package importer: 62 tests passed per platform with one expected warning. Style converter: 5 passed; layout converter: 4 passed; helper protocol: 13 tests per platform with expected OS-specific skips.
- All three push-run artifacts were downloaded and inspected. Each outer ZIP and inner `.rgplugin` passed integrity checks; each plugin contains 20 entries, includes both APRX planning modules plus the APRX reader/graph modules, and retains the `files`-only manifest. The 18 common non-binary entries match after CRLF/LF normalization. Platform binaries are Windows PE32+, Linux ELF64, and macOS Mach-O arm64.

| Platform | Artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Windows | `17371917729` | `05779b4f979fca6338fcac9c9321ab148da1a3c0012ee54b7dd773b2cb363bad` | `e5d18f3b4e718fc425c1a87c70754e7eeb7aef99694e32ed3c58fa3159759e5d` |
| Linux | `17372425557` | `746565be2a8d52046700a5b3517c1dca7a6417525ee0df57c4d0d2d72d7fd11a` | `2205050d4ffd0fdc02ffe934e6fa6a8a9d8942d9775a9af4406f60ca1521d376` |
| macOS | `17372226217` | `7375e748fca355ce2f31f7e821e0c6cf8f90f9b0569128fc08887d51cb0b8755` | `4abd4a1d609a94303c4a3b16c98fd8365125fc45dffdfe4ca1c1d4da268fcc87` |

The private real-PPKX test was skipped on all platforms; the workflow explicitly warns that it is skipped, not passed. Therefore this accepts the synthetic partial-planning/deferred-resource implementation and its cross-platform test artifacts only. It does not validate private PPKX inspection, nested `CIMGroupLayer.Layers` ordering, live RustGIS Desktop behavior, native project reconstruction, or real host mutation.

The schedule remains read-only with `execution_enabled=false`; manifest permissions remain `files`-only; PR #5 remains draft.

## Transaction process-termination matrix — exact-head test-only acceptance — 2026-12-20

Exact test head: `89cfa6e499721177523b12192c90d579daf5d534`.

- Push CI [50641945685](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50641945685) and PR CI [50641949417](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50641949417) passed on Windows, macOS, and Linux.
- The unified plugin foundation ran 169 tests per platform; one private real-PPKX inspection test was skipped per platform because `ARCGIS_FIXTURES_TOKEN` was not configured.
- The new 20-case matrix injects process termination before and after `map.new`, `layer.addData`, `group.add`, `group.setParent`, `map.save`, `map.import`, snapshot/import/final `map.activate` calls, staging `map.remove`, and exact-ID `table.remove`.
- Each case verifies outer-command rollback restores the original map set, active map, and pre-existing project-global tables. Any external temporary file must be listed in the exact run manifest; a later recovery removes only old manifest-owned files.
- Recovery now tolerates a path recorded before `map.save` that was never written because termination happened before the save call. It still refuses unsafe paths, duplicate entries, and actual files not listed in the manifest.

| Platform | PR artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Windows | `17372397539` | `b2a1a55a85e28148373257c927824bbe505ed0329f83b5a1d7ba26fcdda13509` | `6c3492bebc6d60eee64019a7e283e3b952ff3122dc0751bbed182cc5087dfba4` |
| Linux | `17372477222` | `b6d46e967a49b5794216fe6ba66a8439e30e921efe121111b2fc0d5159136b00` | `6f9e1cdc521c9253c8c5b219d7da9a68458ed52cb4adbbc599ae369b2587179a` |
| macOS | `17371644525` | `c79ee37379a90034d212f1a34677a5ced73592fa205cfb7405d7a53e791c6206` | `303eb64f1103ebf454f379a780d6114cac4421f2d4024e23862a5ef202f7a469` |

All three artifacts passed outer/inner ZIP integrity checks, contained 20 entries, included the APRX planner/executor/reader/graph modules, retained `files`-only permissions and RustGIS minimum version 0.11.0, and contained the expected PE32+, ELF64, and Mach-O platform binaries. The 18 common non-binary entries matched after CRLF/LF normalization.

This accepts the process-termination matrix and recovery model as fake-host test evidence only. It does not validate real PPKX fidelity, nested `CIMGroupLayer.Layers` direction, live RustGIS Desktop behavior, or production host mutation. PR #5 remains draft; `execution_enabled=false`.


## Group-depth and malformed order-path preflight — exact-head test-only acceptance — 2026-12-20

The read-only APRX planner and schedule builder now share one `RUSTGIS_MAX_GROUP_DEPTH = 8` constant, grounded in the published RustGIS v0.11.0 `MAX_GROUP_DEPTH`. The planner rejects over-depth group trees before schedule construction, including structural groups whose own references/resources would otherwise be deferred. It validates that every layer/group has a non-empty array of non-negative integer order-path components, rejects duplicate sibling paths, checks parent identities and parent-path prefixes, and verifies declared depth. The executor repeats the full structural/depth checks before emitting any host operation; its depth validation includes deferred groups. The test-only fake host and RustGIS outline reconstruction import the same shared limit through the executor.

Exact code head: `b317d87fb2f5e262010170c334e2c8c36eca2bd5`.

- Push CI [50643747079](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50643747079) and PR CI [50643752370](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50643752370) passed on Windows, macOS, and Linux.
- Unified plugin foundation: 178 tests ran per platform; 177 passed and one private real-PPKX inspection test was skipped per platform because `ARCGIS_FIXTURES_TOKEN` was not configured.
- Preserved package importer: 62 tests passed per platform with one expected warning. Helper protocol: 13 tests per platform with expected OS-specific skips; style converter: 5 tests; layout converter: 4 tests.
- New planner regressions cover empty/malformed paths, duplicate sibling paths, parent-inconsistent paths, acceptance at eight group levels, rejection at nine levels, multiple empty groups at root/nested levels, and multiple layers inside nested groups. Executor coverage also rejects an over-depth group even when that group is deferred. Existing fake-host and outline-port tests cover rejection of a ninth nested level.

| Platform | PR artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Linux | `17372877521` | `05357bed0d927245fa43ca29023f8400e29dce273aa4ce5b7b841b37cff3e4d4` | `8d981fd1352fbc7fd31fa599ffdf603268b761f73d6648a8da3c6d2b94fe7825` |
| Windows | `17372659670` | `1d1cb7e2ef66f89909728384022463483d372f61a97078be02f85cfdaa6764f7` | `b4a52ffedcaad4a36f40a1570ceabbc19771ad5fc073fbc01a7446f8a05fce4e` |
| macOS | `17372304067` | `8f3d1fdc60011694c051b1cb29ca71f67f63dac2bd1d6eb033b1f0e5c959f943` | `e25bebbd63327001e1cd3b10b7d70efd97226c0e457a78b062eaba72f3f460b9` |

All three outer and inner ZIP archives passed integrity checks. Each plugin contains 20 unique safe entries and 15 Python source files; every Python file parses successfully. All three manifests require RustGIS `0.11.0`, retain process runtime ABI 1 and `files`-only permissions, and expose only the three existing non-mutating commands. All 18 normalized non-binary entries match across platforms. Platform converter binaries have expected ELF64, Mach-O, and PE32+ x86-64 formats.

This accepts the planner/executor structural preflight and fake-host regressions only. The private real-PPKX inspection test was skipped, so the nested `CIMGroupLayer.Layers` direction remains unverified. No live RustGIS Desktop behavior, native project reconstruction, or production host mutation is established. Keep `execution_enabled=false`, manifest permissions `files`-only, and PR #5 draft.


## Native ID and outline-inventory integrity — exact-head test-only acceptance — 2026-12-20

The transaction runner's `_records_by_id` now accepts only non-negative integer IDs (booleans, strings, negative values, and missing IDs are rejected) for the published RustGIS `info.project` layer/group/table inventories. Duplicate IDs are rejected before they can be collapsed into dictionaries. The test-only RustGIS outline reconstruction independently validates that layer-order IDs and group IDs are numeric, non-negative, and unique; rejects missing group-child layer IDs; and rejects duplicate layer membership inside a group. Existing parent/group-chain checks still reject missing or cyclic group parents and the shared eight-level depth ceiling.

Exact code head: `d604cf7bb0e8c54e7bce859f5725550a2750604a`.

- Push CI [50644993168](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50644993168) and PR CI [50644997113](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50644997113) passed on Windows, macOS, and Linux.
- Unified plugin foundation: 183 tests ran per platform; 182 passed and one private real-PPKX inspection test was skipped per platform because `ARCGIS_FIXTURES_TOKEN` is not configured.
- Preserved package importer: 62 tests passed per platform with one expected warning. Helper protocol: 13 tests per platform (Windows 5 platform-specific skips; macOS/Linux 2 each); style converter: 5 tests; layout converter: 4 tests.
- APRX test-module method counts: transaction runner 73; executor 27; plan builder 18; execution budget 24; fake host 12.
- New tests cover missing, duplicate, boolean, string, and negative inventory IDs; duplicate layer-order IDs; malformed group IDs; missing group-child layer references; and duplicate group-child membership.

| Platform | PR artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Linux | `17373737216` | `ca1e3de86702bdd9fdb75df2c854beea0ff3c4205d3fec06a8b81ad0a94a4201` | `4fea044f9e1e0748796bd3e6843648b5d87e0b2ebb582937da63892db02ca454` |
| Windows | `17372809240` | `ef58d6bbdebe786a312903ee596d556ee63ece0b91c199bf9ac114224f870f60` | `2075cf6f8611d93798240e00956fdbf48a6a9106619236d42d2c08e046ceb3a9` |
| macOS | `17373387995` | `e770fcd2581614d78ae80681b6b423898a8918902c303e981076b1c60b3e75a0` | `c7402b5530963c32bd698c549719e84f118e573ab9ecc8228a559cb6860199e8` |

All three outer ZIPs passed integrity checks. Each inner plugin contains 20 unique safe entries and 15 Python source files; all Python files parse successfully. Manifests retain RustGIS `0.11.0`, process ABI 1, `files`-only permissions, and only the three existing non-mutating commands. All 18 normalized non-binary entries match across platforms. Platform binaries have the expected ELF64, Mach-O, and PE32+ x86-64 formats.

This is still a test-only inventory/outline gate. The private real-PPKX test was skipped, so nested `CIMGroupLayer.Layers` direction remains unverified. No live RustGIS Desktop behavior, native project reconstruction, or production host mutation is established. Keep `execution_enabled=false`, manifest permissions `files`-only, and PR #5 draft.


## Docs-inclusive CI and artifact verification — 2026-12-20

The importer documentation refresh is at PR/branch head `68123f79bcabb9a9dc5f5e48a713da23a31dc556`; the implementation code remains at `d604cf7bb0e8c54e7bce859f5725550a2750604a`. Docs-inclusive push CI [50645527833](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50645527833) and PR CI [50645532979](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50645532979) passed on Windows, Linux, and macOS. Each platform ran 183 unified tests; 182 passed and the private real-PPKX inspection test was skipped because `ARCGIS_FIXTURES_TOKEN` is not configured. Style converter tests: 5 passed; layout converter tests: 4 passed; helper protocol: 13 tests per platform with expected OS-specific skips.

The three PR artifacts were downloaded and inspected directly:

| Platform | Artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Windows | `17374007177` | `70ac362acddbabd98f1a09f8423edd779919157cf89e6efc2253ca06271b30fc` | `ae26b4ef05fd04141c052a253d39716b919b2f7e487a63e86e663a6a9de4c97e` |
| Linux | `17373882615` | `04cdf81f5074ca8e78f8d012b3dd5f9845f6a036b726d284003048c8668956f4` | `bd77ef149ed7cd4319d49a6eef5f547d60ab7b4c22323d3bb2d95a06ec601e1a` |
| macOS | `17374302149` | `00aecf79f21e3e0ed158eda9948ffd913c94d921a4b9f328160e63a722de06ff` | `a4a52d720d5c54341fae8f138f29b05f23ffb96e4fc683115434ae5f456ecb2d` |

All outer and inner ZIPs passed integrity checks. Each plugin has 20 unique safe entries and 15 Python files that compile successfully; the APRX reader, graph, planner, and executor modules are packaged. All three manifests require RustGIS 0.11.0, use the process runtime, retain `files`-only permissions, and expose only the three non-mutating commands (`support-summary`, `verify-extracted-data`, and `preview-aprx-import`). All 18 common non-binary files match across platforms after CRLF/LF normalization.

The private fixture checkout remains unavailable in CI, so its test is explicitly skipped rather than passed. Separately, the user reported a RustGIS desktop run of **Verify Extracted Project Data** against an extracted PPKX returning `status=verified`, two APRX projects (both readable), and two FileGDB workspaces catalog-read in the first 64-workspace batch. This is a real read-only package/catalog smoke test; it does not test nested group-array direction, project reconstruction, or map conversion.

PR #5 remains draft and unmerged. Runtime execution remains disabled and the manifest remains files-only. Nested `CIMGroupLayer.Layers` direction and full live project-import fidelity remain unverified.


## Nested CIM group-order documentation audit — 2026-12-20

A fresh review of Esri's current ArcGIS Pro 3.7 API reference and the Esri CIM specification v3 does not resolve the nested group-array direction:

- `CIMGroupLayer` is described as a "simple ordered collection" of layers: https://doc.esri.com/en/arcgis-pro/latest/sdk/api-reference/topic1991.html
- The `CIMGroupLayer.Layers` property is described as getting/setting the layer URIs in the group; its type is `string[]`, without a top-first/bottom-first statement: https://doc.esri.com/en/arcgis-pro/latest/sdk/api-reference/topic2001.html
- Esri's CIM v3 schema describes `CIMGroupLayerDefinition.layers` as the layer URIs in the group, again without an ordering direction: https://github.com/Esri/cim-spec/blob/main/docs/v3/CIMLayer.md#L529-L594
- By contrast, the `CIMMap` API explicitly states that its ordered list draws each layer on top of its preceding layers: https://pro.arcgis.com/en/pro-app/3.5/sdk/api-reference/topic2824.html

The map-level rule cannot be promoted to a nested-group-array rule without representative serialized PPKX evidence. Keep the current nested-group direction assumption explicitly unverified; do not change the planner based on inference from the word "ordered". The private fixture test remains skipped until `ARCGIS_FIXTURES_TOKEN` is configured.


## Latest docs-head CI and artifact verification — 2026-12-20

Documentation head `f01fba19c53c35d3e07608faaf9738dad2b0839b` passed exact-head push CI [50653740511](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50653740511) and PR CI [50653745863](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50653745863) on Windows, Linux, and macOS. All six platform jobs completed successfully. Each platform ran 183 unified foundation tests; the private real-PPKX inspection test was skipped because `ARCGIS_FIXTURES_TOKEN` is not configured. Style converter tests: 5 passed; layout converter tests: 4 passed; helper protocol: 13 tests per platform with expected platform-specific skips.

The PR artifacts were downloaded and inspected:

| Platform | Artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Linux | `17376474111` | `e80628a75aba174d2604bcbb49bf1a85937551ec5fd903b930c0c86be477cfcc` | `c6234bff8c74d8a65d21c909ada2153fde24bd98e6ba086bd3ae40d9499ebae4` |
| Windows | `17377023455` | `fe69f8f532f296323d9ed7b3d45555327d03438beb85f7107e98e75175256931` | `a32260da7ffd7ea4df2ee19daf0c2d2640e1f959430afefd4c45a8bfcdf709f8` |
| macOS | `17377446589` | `11b51a9df7bd08be540425c02714d04aac8f362921a72c0aeb7dc8e207764f4a` | `7efe3d1fcc150f87adfbaa3e76539a055ed0fbb924b1d99c2a18500b30526c69` |

All outer and inner ZIPs passed integrity checks. Each plugin has 20 unique entries and 15 Python files that compile successfully; all 18 common non-binary entries match after CRLF/LF normalization. Manifests are identical across platforms: RustGIS minimum `0.11.0`, process runtime, `files`-only permissions, three non-mutating commands, and the four existing style/layout/PPKX tools. Platform converter binaries have expected ELF, PE, and Mach-O signatures.

The private fixture repository is confirmed private and currently contains `Make_a_layout.ppkx` and `Stormwater_Utility_Network.ppkx` at its root. The private-fixture test did not run in this CI; no content or nested-group structure is inferred from those filenames. PR #5 remains open/draft, execution remains disabled, and live project reconstruction remains unaccepted.


## Read-only preview reports nested-group order uncertainty — 2026-12-20

The `preview-aprx-import-plan` report now exposes an `ordering_assumptions` object. It identifies map-level `CIMMap.layers` as documented bottom-to-top order, reports nested group arrays as `unverified` whenever group layers are present, and labels the current bottom-to-top nested interpretation as provisional. When groups are present, the limitations list explicitly warns that nested-group order fidelity is unverified until a real PPKX serialized sequence is compared with a known original Contents-pane order. With no group layers, nested group order is `not_applicable`. The report remains aggregate-only and read-only; it does not change the current planner ordering or enable execution.

Regression coverage: `MainDispatchTests.test_preview_marks_nested_group_order_as_unverified` checks a nested group preview and verifies the warning and privacy redaction; the existing flat-map preview test checks `not_applicable`. Exact-head cross-platform CI and artifact inspection are pending for the resulting code/docs head.


## Nested-group order preview — exact-head CI and artifact verification — 2026-12-20

Implementation head: `ba850c13e8f751a53e2534af690a0af96dd3e042` (commit: “Specify explicit ordering uncertainty in read-only preview”). Exact PR CI [50654532148](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50654532148) completed successfully on Windows, macOS, and Linux. The private fixture checkout step was skipped on all three platforms because `ARCGIS_FIXTURES_TOKEN` is unavailable; this is not real-fixture validation.

The three workflow artifacts were downloaded and inspected directly. All outer ZIPs and inner `.rgplugin` archives passed integrity checks. Each plugin contains 20 entries and 15 Python files; all 15 Python files parse successfully. Each manifest retains RustGIS minimum `0.11.0`, process runtime ABI 1, `files`-only permissions, and the same three non-mutating commands. The 18 common non-binary files match across platforms after CRLF/LF normalization. Platform binaries are packaged under their respective platform directories.

| Platform | Artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| macOS | `17378085144` | `62233cf4aa759c1e226f7e5ce13b58758dc634fd5bd9ce47ad5497c028639c0d` | `d16a9b7e37bf50f9c839f2fc9d7637ea363d7a1f4124f44f7a18149e878043e1` |
| Windows | `17377403653` | `63e1c5256d30fe2ff61023381586d36c76607da07af141941e717b59d3e2d29d` | `a72a1a1d2f1d3c14e406331072b7062ef64257a33f8667c0b516f8fd5889ae44` |
| Linux | `17376858929` | `942a5d617a3cb93e430974b1c23cd91fa6daada4a7f68e856bc14a86ea488637` | `c878b93650729f0488ae079d3fc336fd72e8a86740c2d7f3953f5e960d972420` |

The read-only preview explicitly distinguishes documented map-level `CIMMap.layers` order from nested `CIMGroupLayer.Layers` order. When groups exist, nested direction is reported as `unverified`, with the current bottom-to-top interpretation labelled provisional and a fidelity limitation displayed; when no groups exist it is `not_applicable`. Regression tests cover both cases and report privacy. This is a reporting-only disclosure; it does not establish nested ordering, alter the provisional planner interpretation, or enable host execution.

PR #5 remains draft and unmerged. Runtime execution remains disabled and the manifest remains files-only. The user's earlier read-only RustGIS Desktop smoke test verified two APRX projects and two FileGDB workspace catalogs, but did not establish nested-group ordering or project reconstruction. Next evidence gate: compare an actual serialized nested `CIMGroupLayer.Layers` sequence from a real PPKX against a known original RustGIS/ArcGIS Contents-pane order. Do not infer direction from the word “ordered”.
## Documentation-inclusive PR CI and artifact verification — 2026-12-20

Documentation head: `85e1e85fa3200df362a1ecd2d2d98c3359108d0f`. The implementation head remains `ba850c13e8f751a53e2534af690a0af96dd3e042`; comparison confirms the two intervening commits changed only `PROTOTYPE_STATUS.md` and `README.md`.

Exact-head PR CI [50676594795](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50676594795) completed successfully. Windows, Linux, and macOS jobs all passed, including converter builds, helper protocol tests, preserved package-importer tests, unified foundation tests, and platform packaging. Each platform ran 184 unified foundation tests: 183 passed and one private real-PPKX inspection test was skipped because `ARCGIS_FIXTURES_TOKEN` was not configured. Style converter tests: 5 passed; layout converter tests: 4 passed; helper protocol: 13 tests per platform (Windows 5 expected platform skips; Linux/macOS 2 each).

All three resulting PR artifacts were downloaded and inspected:

| Platform | Artifact ID | Outer ZIP SHA-256 | Inner `.rgplugin` SHA-256 |
|---|---:|---|---|
| Linux | `17386566309` | `b282d54fa20a6b1757be78bcbe7abf6a03fe3cc6c918bd6e2b332aad4e0078b8` | `0ba4edc1157c3ea4fde704511ded6bbb63668dd7fc87375b6a741c43f239d10a` |
| Windows | `17386057828` | `e9dc1dea25b3b4d28508c29d5d785c0e65468f998de762ad9b5947c856fcaa17` | `4c43ac7b175cba63618b62feafca7672c3e06966feecf84b9d37bea441b57ffb` |
| macOS | `17385929271` | `b4085eae0d9f31d0586839e1333456edc2d996ac385f9af178488e734f989da9` | `b5cdaaadb42c9ea1d9855feb263263c9669824207ac1c9ae046b9d7ca84f3eb2` |

All outer and inner archives passed ZIP integrity checks. Each plugin contains 20 unique entries and 15 Python files; all 15 Python files parsed successfully. All three manifests are semantically identical: ABI 1, minimum RustGIS 0.11.0, process runtime, `files`-only permissions, and the same three non-mutating commands. The 18 common non-binary entries match across platforms after CRLF/LF normalization. Platform binaries have the expected Mach-O, PE32+, and ELF64 signatures.

This closes the documentation-inclusive exact-head CI and artifact-inspection gates. It does **not** execute the private real-PPKX test, establish nested `CIMGroupLayer.Layers` direction, or demonstrate live RustGIS Desktop behavior, native project reconstruction, real-world conversion, or visual fidelity. Keep PR #5 draft, runtime execution disabled, and permissions files-only. The next acceptance gate remains a representative real PPKX serialized nested-group sequence compared with a known original Contents-pane order.


## Nested-group order evidence review — Esri documentation — 2026-12-20

A focused review of Esri ArcGIS Pro 3.7 documentation confirms that the visible Contents-pane drawing-order list is top-down and preserved on save, and that group sublayers can be arranged in any order. The CIMGroupLayer `Layers` API description calls the property an ordered collection but does not define whether its serialized sequence is top-first or bottom-first. Sources and the evidence boundary are recorded in `NATIVE_APRX_RECONSTRUCTION_DESIGN.md`.

This does not resolve the serialized direction. Synthetic tests prove that the parser preserves array indices; they do not prove that those indices match the original visual order. Keep the provisional bottom-to-top interpretation explicitly unverified. The next fidelity-evidence gate remains comparison of a real nested-group serialized sequence with a known expected Contents-pane sequence. This is not a requirement for users to install ArcGIS Pro and does not alter the license-free primary workflow. No implementation code or tests changed.

## Official acceptance-fixture provenance review — 2026-12-21

The two private fixture names correspond to official Esri tutorial packages:

- `Make_a_layout.ppkx`: [Make a layout quick-start tutorial](https://doc.esri.com/en/arcgis-pro/latest/get-started/add-maps-to-a-layout.html), ArcGIS Online item `e17cdd54fe5b4cac9d84ecbfbd1ec159`, owner `ArcGISProTutorials`. Its published Contents-pane screenshot depicts the layout hierarchy and legend entries, not a map's nested group layer sequence.
- `Stormwater_Utility_Network.ppkx`: [Get started with ArcGIS Utility Network for stormwater](https://learn.arcgis.com/en/projects/get-started-with-arcgis-utility-network-for-stormwater/), ArcGIS Online item `b279eb6f6f2140048b371cc3564c200a`. Its published Contents-pane screenshot shows GPS Points and its symbology. The tutorial text references Dirty Areas under Stormwater Utility Network but does not publish the complete expanded group-child order.

The official materials validate fixture provenance but do not supply the same-map, complete nested-group visual sequence needed to compare with serialized `CIMGroupLayer.Layers`. Nested-group serialized direction remains unverified. Do not change the provisional planner interpretation. No code or tests changed; PR #5 remains draft, host execution disabled, and manifest permissions files-only.

## Private-fixture CI enablement and sanitized aggregate inspection — 2026-12-21

The user confirmed that `ARCGIS_FIXTURES_TOKEN` is configured in the unified importer repository. The workflow already checks out the private fixture repository only when this secret is present and passes its path to the unified package-inspection test. Earlier runs at documentation head `08e58a90583c6a255178928a14863b51d76bb615` were created before the secret was configured; all three platforms skipped the checkout. Those runs are not real-fixture acceptance.

The private-fixture test now emits one fixed-schema, aggregate-only line per package with project, map, layer-tree, group-layer, nested-reference, and resolved/unresolved reference counts. It asserts the import-plan privacy flags before printing. It never prints fixture filenames, project/item names, archive member paths, workspace paths, connection strings, dataset names, or raw CIM. The change is intended to make it possible to determine whether the newly added tutorial package actually contains a group layer without exposing private fixture details.

**Next gate:** run exact-head push and PR CI after this test/documentation update; verify private checkout succeeds on Windows, macOS, and Linux; inspect only sanitized aggregate log lines and confirm no private details are present. The result can establish whether group/nested structures are present, but it cannot establish serialized nested-child order direction. Keep planner ordering provisional, PR #5 draft, execution disabled, and manifest permissions `files`-only.

 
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


## Exact-head CI and platform artifact inspection — 2026-12-21

At importer head `3452d8902fb067f02905dc7cb7711f1ddae9aa45`, both exact-head workflows are now complete: push run [50839301021](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50839301021) and PR run [50839313619](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50839313619) each passed on Windows, Linux, and macOS. All six jobs checked out the private fixture repository; the ordinary-group serialized-child-order regression passed on all six platforms.

All three PR-run artifacts were downloaded and inspected: Linux artifact `17455171260` (outer ZIP SHA-256 `31341373dc78588e4b256132d5d70389dd0097d2f9efb63f9bb71d7a6b1ee825`), macOS artifact `17454293916` (outer ZIP SHA-256 `6550d4a81aa861d6deb6087d5ac9584b48144dc34f7e850f9095b7a2796cc674`), and Windows artifact `17454194601` (outer ZIP SHA-256 `d10e27a147f632adb3fbb3be1c6c5664f7dbda1905f4d42df606101fb0a6e740`). Each outer archive contains exactly one platform-named `.rgplugin`; each plugin archive contains 20 entries, including the APRX reader, graph analyzer, package adapter, import-plan modules, and only its matching platform converter binaries. All 15 Python files in each package parse successfully. All three manifests declare `minRustgisVersion` `0.11.0` and exactly `permissions: ["files"]`; no `edit` or `network` permission is present.

A targeted scan of packaged text/configuration files found no fixture-repository name, known private fixture filenames, or GitHub-token-shaped credential. The Windows package's text files use CRLF line endings while Linux/macOS use LF; this explains the byte-hash differences in text files and is consistent with platform checkout behavior. The three artifacts have matching file sets and expected platform binary formats (ELF, Mach-O, PE). This is a structural/package/privacy inspection, not a complete malware/security audit or proof of runtime behavior.

The PR remains open, draft, and unmerged. No RustGIS desktop installation, live native FileGDB catalog read, real-world project conversion, or visual/fidelity acceptance was performed. Host execution remains disabled and manifest permissions remain files-only.


## Exact-head push workflow rerun completed — 2026-12-22

At importer head `07a968198745f5644c4872a2a5fbdb51762096fb`, push workflow [50922304586](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50922304586) is now `completed / success`. The rerun of the previously cancelled macOS job completed successfully (job `157203519592`); Windows job `157203521684` and Linux job `157203602409` are also successful in the latest attempt. This is the push-workflow counterpart to the already-green exact-head PR workflow `50922309140`.

No production code changed as part of this CI recovery. The PR-run artifacts previously inspected remain the artifact evidence; this entry does not claim new push artifacts were downloaded or inspected. PR #5 remains open/draft/unmerged. Host execution disabled; manifest permissions files-only; no desktop/runtime, conversion, or visual-fidelity acceptance claimed.
 

## RustGIS v0.12.0 plugin and reconstruction API compatibility review — 2026-12-22

The source-level compatibility review requested by the suite audit is complete. Compared the published RustGIS tags v0.11.0 (tag target `277d8b3f0a659a79931e0eb1a58276c92b3691a7`) and v0.12.0 (tag target `143e916b667f8c49f614f86204360d83e338fac5`) in the plugin contract, command surface, group commands, layer commands, and project commands.

Findings:
- The plugin ABI remains version 1 in both releases. The manifest permission model remains `edit`, `files`, and `network`; the current importer manifest's minimum RustGIS version and files-only permission declaration need not be changed on the basis of this review.
- The reconstruction commands relevant to the existing v0.11.0 design remain present in v0.12.0: `map.import`, `layer.addData`, `group.add`, `group.move`, `group.set`, `group.scaleRange`, `group.setParent`, `layer.group`, `layer.move`, and `info.project`. The inspected group move/parent and layer move implementations retain the same semantics in the two tags.
- v0.12.0 expands native `layer.addData` package handling. Its preparation path detects package files and delegates unpack/read preparation to the native package workflow; the command surface also adds package-related options. v0.11.0 explicitly refuses Esri packages through this native path. This is a version-specific capability and must not be assumed on the current v0.11.0 target.
- The v0.12.0 package workflow adds contained datasets, while the release/implementation explicitly drops project-document resources such as APRX, MAPX, LYRX, PAGX, MXD, and LYR. It therefore cannot replace APRX CIM parsing, map/group reconstruction, order restoration, or project-document fidelity work.
- `project.openText` remains a project-JSON command, not an APRX importer. Do not route untrusted raw APRX content through it or treat it as a substitute for the native reconstruction plan.

Decision: retain `minRustgisVersion: 0.11.0` for PR #5 and continue designing against the v0.11.0 documented native APIs. Do not add a v0.12.0-only dependency or change the compatibility target without a separately approved version decision. The v0.12.0 source review establishes a plausible unchanged plugin ABI and command contract for the subset inspected, not an installed-desktop/runtime compatibility test.

Exact-head validation update: importer head `7f79fde826438594d7be380ee50b6bea36b64ebe` passed push run [51077145160](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51077145160) and PR run [51077161432](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51077161432). Both runs completed successfully on Windows, Linux, and macOS. The PR run's latest attempt 5 jobs were macOS `157822480392`, Windows `157822483740`, and Linux `157822579718`, all successful. PR #5 remains open, draft, and unmerged. No source code changed in this review; no desktop install, host execution, v0.12 runtime test, conversion, or visual-fidelity acceptance is claimed.

The planning-only schema version 1, schedule builder, and fake-host transaction runner already exist and have unit tests covering empty reachable maps, one-map staging/save/import, stable IDs, nested groups, mixed outline ordering, failure injection, rollback, and budget guards. These remain test-only; the executor is not a production host adapter and no runtime execution is enabled. Do not duplicate the existing schema. The next user gate is explicit approval of the proposed edit+files permission, install explanation, and disposable-project test plan. Until approval, retain the files-only manifest, execution disabled, and draft PR.


## RustGIS v0.11.0 reconstruction-command permission audit — 2026-12-22

Direct source review confirms `map.activate` and `info.project` are view-only; `map.save` is view-only plus `files`; `map.new`/`map.remove`, `layer.addData`, `group.add`/`group.setParent`, and `map.import` are mutating; `layer.addData`, `map.save`, and `map.import` require file access. RustGIS derives `Effect::Edits` from command `mutates`, then checks the plugin manifest for `edit`; `Effect::Files` separately checks `files`. This confirms the proposed `edit` + `files` delta is needed for the append-only reconstruction transaction, while map activation itself does not need edit.

This is source-level policy evidence only. The process-plugin program remains unsandboxed. The user has not approved the permission change, install-prompt explanation, or disposable-project test plan. Keep the packaged manifest files-only, execution disabled, and PR #5 draft/open/unmerged.


## Nested group visual-oracle test refined — 2026-12-22

Added `test_utility_network_display_nested_ordinary_group_order_matches_esri_tutorial` in `tests/test_package_inspection.py` at commit `32a558940c483dbf9377d67a386a95a24520d5ba`. It uses the existing optional private fixture checkout of the publicly documented Utility Network Display project package. The test resolves a nested pair only when both `Water Utility Network` and `Dirty Areas` are ordinary `CIMGroupLayer` objects in the same map instance, then requires the five direct children to resolve and compares their ascending serialized `layer_order_path` sequence with the Esri tutorial's visible Contents-pane order: Disabled, Dirty, Error, Dirty and Error, Subnetwork Error.

The tutorial screenshot is reached after the tutorial adds/reorders a separate Water Line layer; the five Dirty Areas children themselves are not reordered before the screenshot. The test handles multiple project/map occurrences only when all candidates produce the same ordered signature. It emits only sanitized candidate counts and direction booleans on failure; no private package names, paths, object identities, connection data, or raw CIM are emitted. It prohibits full package extraction and uses the existing in-memory APRX inspection path.

This remains a candidate, not an accepted result. Exact-head push/PR CI must pass on all three platforms with the private fixture checkout before accepting it. The revised sanitized type buckets should distinguish an ordinary nested group from a subtype nested group without exposing fixture identifiers. If the group pair or five-child signature cannot be resolved, keep nested ordering provisional. Do not change production ordering based on this test until it passes. The Temporal Resolution direct-child oracle and the Structure Line subtype oracle remain separate evidence classes.


### Nested group oracle name-normalization diagnostic — 2026-12-22

The first broadened diagnostic still found no references matching the literal visible labels: sanitized output reported `candidate_groups=0`, `candidate_parent_pairs=0`, and zero type-bucket counts. This does not prove the package lacks the group hierarchy; the parser's serialized names may differ from the Contents-pane labels, or the tutorial screenshot may not map to the assumed CIM objects. Refined the test at commit `0522129b53f13fe6fe33cb52e4db5b4168962f08` to normalize names by case-folding and removing non-alphanumeric characters, and to report only counts of names containing the relevant public label tokens. It still emits no actual fixture names or paths. The next CI run will show whether name normalization resolves the pair; do not infer group type or ordering before that result.


### Nested parent-group oracle replaced with a stronger initial-state screenshot — 2026-12-22

The Dirty Areas candidate was dropped: the normalized CI diagnostic found zero references with a matching Dirty Areas label, while the parent-label token matched twice. That screenshot therefore does not currently map to the parser's map-layer reference graph; no claim is made about whether it represents utility-network internal sublayers.

A stronger candidate is the initial Contents-pane screenshot at step 4 of the same Esri tutorial. It shows the expanded `Water Distribution Editor` group with eight direct children in visible order: Light Gray Reference, Water Utility Network, Water Device, Water Assembly, Water Junction, Structure Junction, Structure Line, Water Networks. Structure Line is visibly expanded as a child group, and the existing subtype oracle independently verifies its two children. This screenshot precedes tutorial edits, avoiding post-edit ordering ambiguity.

Replaced the prior test with `test_utility_network_display_nested_parent_group_order_matches_esri_tutorial` at commit `14300636327776d16cbb52dc4e0185c9c2d778cf`. It compares the parent group's eight direct children, requires Structure Line to resolve as a group-layer child, tolerates repeated APRX/map occurrences only when their ordered signatures agree, and emits only sanitized candidate counts/type buckets. It prohibits full package extraction and emits no fixture-specific names or paths. This is a new candidate; accept only after exact-head push and PR CI pass with the private fixture checkout. No production ordering change is included.


### Nested parent-group oracle anchored through its verified child — 2026-12-22

The initial parent-label matcher failed on macOS and Linux with zero candidate parent names. Sanitized package summaries nevertheless showed map-layer group references in the tutorial fixture, and the independent `Structure Line` subtype oracle resolved successfully. This indicates the assumed visible parent label is not represented as the same CIM layer name; it does not show an order mismatch.

Revised the nested-parent test at importer commit `ef459d6dd997f0db10ac1ad475b2e7685e5cf207`. Instead of matching the assumed `Water Distribution Editor` label, it anchors the parent by following the parent reference of the already-verified `Structure Line` subtype group in the same map. It then requires the expected eight direct children and compares their serialized order with the initial tutorial screenshot. The test reports only aggregate nested-child, parent, child-set, and parent-type counts. This revised candidate remains pending exact-head three-platform CI; no production ordering change is made.


## Nested parent-group oracle diagnostic and signature-based refinement — 2026-12-22

The exact-head push run [51148137554](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51148137554) and PR run [51148150916](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51148150916), at prior head `d906f4442e4390c4316d1693551c06f747217379`, exposed a candidate-identification failure in `test_utility_network_display_nested_parent_group_order_matches_esri_tutorial`. Linux reported two matching subtype-group child candidates but zero resolved parents and zero eight-child parent sets. The same diagnostic was observed on the completed push Windows job. This is not an ordering mismatch. The ordinary-group synthetic regression and independent Structure Line subtype oracle passed on those completed jobs.

Inspection of `source/package/plugin/aprx_graph.py` confirms the graph emits `parent_layer_part` and `parent_layer_object_path` from the actual recursive parent node, and the test used those exact fields. The two Structure Line candidates therefore do not establish the parent shown in the tutorial screenshot. The test was refined at commit `d60ddce49a91aa3d625f076f787ee3ec2adcd068` to search all group-layer instances for the complete documented eight-child direct-child signature, rather than infer the parent from the Structure Line occurrence or the visible parent label. It still requires all eight children to be resolved, the same ordered signature across repeated map occurrences, and Structure Line itself to resolve as a group layer. Diagnostics remain aggregate-only and contain no fixture names, paths, object identifiers, connection data, or raw CIM.

The signature-based revision is provisional pending exact-head push and PR CI on Windows, Linux, and macOS with the private fixture checkout. Do not infer an order if the child-set signature is absent or conflicting. No production ordering change is made. The Temporal Resolution ordinary-group oracle and Structure Line subtype oracle remain separate evidence classes. Host execution remains disabled; manifest permissions remain files-only; PR #5 remains open/draft/unmerged.


### Nested parent-group name diagnostics and next refinement — 2026-12-22

At importer head `cab5181e10351a0d40dc7a042a2d808242f7b4a8`, exact-head push run [51151353469](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51151353469) and PR run [51151371750](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51151371750) checked out the private fixture. Linux failed only at the nested-parent visual-oracle assertion; Windows passed. At the last poll, both macOS jobs were queued. Linux's aggregate-only diagnostic showed 14 group candidates, two fully resolved eight-child groups, 16/16 child names present, unique-name counts of eight for each candidate, all 16 child objects typed `CIMFeatureLayer`, zero expected screenshot-label matches in either candidate, and zero candidate matches with Structure Line recognized as a group child. This is not a missing-reference or missing-name failure and is not evidence of an ordering mismatch. The two complete candidate sets have not been proven to represent the screenshot's Water Distribution Editor group.

A further diagnostic-only test refinement was committed at `ebc8e7822d881d9e78ce6a69be3a512b74fe5af0`. It adds aggregate-only map-name match, parent-label match, candidate-by-target-map, and direct CIM property-presence counters. It does not print fixture values, names, paths, object identifiers, connection details, or raw CIM, and does not change production graph or ordering code. Exact-head push/PR CI for this refinement is pending. Next: inspect those sanitized counts, then determine whether the target map/group is absent from the candidate sets or the Contents-pane labels are represented through another CIM field. Keep the eight-label screenshot sequence unchanged and nested ordering provisional.


### Nested parent-group map-name and CIM-field diagnostics — 2026-12-22

At importer diagnostic commit `ebc8e7822d881d9e78ce6a69be3a512b74fe5af0`, exact-head Linux push run [51153384769](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51153384769) and PR run [51153397423](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51153397423) both failed the nested-parent visual oracle. Both checked out the private fixture. Sanitized counters: 14 candidate group references; two groups with eight direct children, both fully resolved; 16/16 child names present and eight unique names in each candidate; all 16 child objects are `CIMFeatureLayer`; no expected screenshot label matched; 14 group names present; two map names present; zero map-name matches for the assumed `Utility Network Display` title; zero target-map candidate groups; zero exact `Water Distribution Editor` parent-name matches; and zero Structure Line group children. On child objects, only `name`, `description`, and `uri` among the tested candidate fields were present. These results show the assumed map-name filter is not grounded in the CIM `name` values and that the current candidates are not proven to be the tutorial's target group. They do not establish an ordering mismatch.

A further test-only refinement was committed at `5ac74d34ae4438a568f78babf61a61865220c2e6` to count field presence on CIMMap and candidate group objects and compare expected visible labels against child `name`, `description`, and `uri` values without printing any values. Exact-head CI is pending. No production graph/order behavior changed. Continue only from sanitized aggregates; keep screenshot expectations unchanged.

### Nested parent-group search extended across all CIM nodes — 2026-12-22

At documented importer head `70c1769dfedf0a40b3af63e76b58712337417776`, exact-head push run [51154242991](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51154242991) and PR run [51154253953](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51154253953) checked out the private fixture. Windows passed; Linux failed only because the nested-parent visual oracle still could not identify a matching eight-child candidate; macOS remained queued at the last poll. The Linux push and PR diagnostics were identical: 14 group candidates, two fully resolved eight-child candidates, no expected screenshot labels in their `name`, `description`, or `uri`, and no candidate recognized as the assumed target map/group. This remains candidate identity/display-label discovery failure, not an ordering mismatch.

Importer test commit `fe4542be1ccaba5f3d517410a9b43401ecd00730` extends test-only sanitized diagnostics across every parsed CIM node, rather than only the current candidate group and child objects. It compares the eight expected screenshot labels against selected top-level textual fields (`name`, `description`, `uri`, `longName`, `alias`, `displayName`, `layerName`, `title`, `text`, and `value`) and reports exact/substring match counts grouped by CIM type and field. No source values, private names/paths, object identifiers, connection data, or raw CIM are printed. Production graph and ordering code are unchanged. Exact-head push/PR CI for this new test commit is pending; inspect the sanitized output before choosing another identity strategy. Keep the eight-label screenshot expectation unchanged and nested ordering provisional.

### All-node labels resolved; trace map-reference relationships — 2026-12-22

The exact-head CI for `30b8c639a157ae52c346fedad6edc59299d14362` produced a useful result. Linux push job `157993581160` and Linux PR job `157993659475` both failed the nested-parent candidate assertion with identical aggregate evidence; Windows passed. The push macOS job `157993580477` also failed the same assertion. The PR macOS job was still running at the last poll. The logs confirm that all eight expected screenshot labels exist in the parsed CIM graph, but are represented by heterogeneous types: the first expected label matches `CIMVectorTileLayer`, the second `CIMUtilityNetworkLayer`, several middle labels `CIMSubtypeGroupLayer`, and the final label `CIMGroupLayer`. This establishes that the earlier feature-layer-only candidate interpretation was too narrow. It does not establish their parent relationship or ordering.

Test-only commit `cad6211ea85edfa780cc2427321862afaa2deca1` adds sanitized aggregation over `map_layer_references`: expected-label counts grouped by layer type, parent-presence counts, and layer-order-path depth counts. This determines whether the visible labels already appear as map references, and whether they are map-root entries or nested under a parent layer. No source labels, private fixture identifiers/paths, connection details, or raw CIM are logged. Production graph code and ordering behavior remain unchanged. Exact-head CI and PR #5 state must be reconciled after documentation commits; inspect these map-reference aggregates before deciding whether to extend group-child resolution.


### Nested APRX parent oracle — map-reference relationship findings — 2026-12-22

Exact-head Linux push job 157999197859 and Linux PR job 157999177013 at importer documentation head 59cda1571bfc66709eb0062c51272a7e47a13568 ran the private-fixture test and failed the existing parent-candidate assertion; the PR Windows job passed, while the push macOS job was queued at the last poll and the PR macOS job failed the same assertion. The sanitized diagnostic reports 14 group references (2 ordinary and 12 subtype), two resolved eight-child groups, and zero matches for the expected eight-child signature.

The additional map-reference aggregates establish that the eight expected screenshot labels are all present as map-layer references, twice each across the captured maps. Their types are heterogeneous: the first is CIMVectorTileLayer, the second CIMUtilityNetworkLayer, the next five are CIMSubtypeGroupLayer, and the final one is CIMGroupLayer. Across all map references, 22 are map-root references and 108 have a parent; order-path depths are 22 at depth 1 and 108 at depth 2. These aggregate counts do not show whether the eight labels share one parent, and they do not establish an ordering mismatch.

Test-only commit 215012c2b0ab9bee2f7983002fa2a2b71850da71 extends the sanitized diagnostics to resolve each expected label's parent object type, count the parent's direct children, and report how many expected labels share each parent. It emits no parent names, identifiers, object paths, private fixture details, or raw CIM. No production graph traversal or ordering behavior changed. Exact-head push/PR CI for this diagnostic refinement is pending. Keep the eight-label visual oracle provisional, PR #5 open/draft/unmerged, host execution disabled, and manifest permissions files-only.


### Per-label parent-presence diagnostic refinement — 2026-12-22

The exact-head CI for commit 7f297bb361bb04a9683edf1b2c45ca6929a139ee confirmed the previous parent-coverage diagnostic returned zero expected labels with a resolved parent type and zero parents containing expected labels, even though map-reference aggregates showed all eight expected labels twice each and 108 total references with parents. This is not sufficient to conclude the eight labels are map-root references: the aggregate counters did not partition parent presence by expected label. Test-only commit d45aaeb8f47887b1ee1bee70568e6622f85e95cc adds per-expected-label parent-presence (has_parent/map_root) and order-depth counters. No production graph/order code changed. Exact-head push run 51162209568 and PR run 51162220337 were still running at the time of this note; inspect their Linux sanitized output before interpreting the relationship.


### Nested APRX parent-label evidence — 2026-12-22

Exact-head Linux push run [51162446356](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51162446356), at importer head `b20ec796c098c17c976ceb35385d8e03b80a4a43`, executed the private-fixture nested-parent oracle and failed its unresolved-parent assertion. The sanitized per-label counters establish that each of the eight tutorial labels occurs twice as a map-root reference (no parent) with order-path depth 1. The overall graph still contains 22 map-root references and 108 references with parents (depths 1 and 2). Two unrelated, fully resolved eight-child groups remain false candidates; their children do not match the tutorial labels. The ordinary group and Structure Line subtype regressions remain separate.

This rules out the earlier interpretation that the empty parent-coverage result was only a failed parent-node join: the expected references themselves have no parent in the current graph. It does **not** yet prove the source project has no parent relationship; the relationship may be encoded in another CIM structure or not represented by the current map-layer traversal. No production graph or ordering code changed. Test-only commit `50626c42a0cda7a079fcff58cbf252a18af9d803` adds a sanitized recursive search for the visible parent label across parsed CIM node values, reporting only allowlisted node-type/field buckets and aggregate counts. Inspect exact-head CI before deciding the next schema investigation. Keep PR #5 open/draft/unmerged and preserve the files-only manifest.



### Nested APRX parent-label search result — 2026-12-22

At exact importer head `20ed5d8a83bd65128e4dd8174c5cbefed9b7926e`, Linux jobs in push run [51163249077](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51163249077) and PR run [51163260558](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51163260558) executed the new recursive, sanitized parent-label search. Both Linux jobs failed the existing nested-parent oracle because it still requires a group-layer parent; this is not an order assertion failure. The search reports two occurrences under `CIMMap.name`, eight under `OtherCIMNode.name`, and additional matches in URI/other fields; it emits no raw values. The map-name token counters independently report the public `water` and `distribution` tokens twice each. The eight tutorial child labels remain two map-root references each, with no parent and order-path depth 1; group-layer reference names have zero exact matches for the visible parent label.

This is strong evidence that `Water Distribution Editor` may be the map name/head in the Contents pane rather than a CIM group layer. It is not yet conclusive that the tutorial hierarchy is correctly represented: the current test must compare the eight direct map-root references in serialized order and confirm that the map-name association corresponds to the tutorial screenshot. Do not add a synthetic group or alter production traversal to satisfy the current group-parent assumption. The recursive search is diagnostic only. The Linux jobs failed, macOS remained queued, and Windows was still running at the checkpoint; no cross-platform pass is claimed. No production graph/order code, manifest permission, or host-execution setting changed. PR #5 remains open, draft, and unmerged.

Next gate: inspect the exact map-root reference sequence for the map whose sanitized name evidence matches the visible heading, then decide whether the test oracle should be a map-root ordering assertion instead of a nested-group assertion. Keep the Temporal Resolution ordinary-group and Structure Line subtype tests independent.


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


### APRX map-root heading and ordered tutorial entries — verified 2026-12-22

The official Esri tutorial [Configure a map for ArcGIS Utility Network](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/) provides the matching project package and Contents-pane context. Its published Contents-pane image [GUID-220BC37C-EA51-402B-8C19-D908B38BE67E](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/GUID-08C922B4-79E4-4624-B8EA-C9C0328BDEC1-web.png) visibly renders **Water Distribution Editor** with a map icon at the top of the Contents pane and layer rows beneath it. This confirms that the visible heading is the map heading, not a group-layer row. The tutorial also explicitly describes the Contents pane as listing layers in the map and describes Structure Line as a subtype group layer (tutorial lines 60–68).

At importer test head `558948d617923a668b8d6934952ef0006254c552`, the new test-only oracle checks the exact normalized `CIMMap.name`, all eight expected labels exactly once in each matching map, resolved depth-1 map-root references, and the expected serialized sequence. Sanitized Linux output for the private visual-oracle fixture reported: 2 exact map-name matches; 65 references per matching map; each expected label occurred twice total; both matching maps contained the complete expected set at map root; and both matched the expected serialized order. The old nested-`CIMGroupLayer` oracle was removed/replaced; it was an incorrect interpretation of the map heading, not evidence of a production order defect.

Exact-head CI passed on all three platforms:
- Push run [51164809426](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51164809426): Linux, Windows, macOS successful.
- PR run [51164821016](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51164821016): Linux, Windows, macOS successful.
- Linux unified test step: 187 tests, all passed; sanitized map-root oracle emitted the aggregates above.

No production graph traversal or ordering code changed. The test validates the tutorial map-root sequence and the map-heading interpretation; it does not establish universal ordering rules for other CIM collections or layer subtypes. Temporal Resolution ordinary `CIMGroupLayer` ordering and Structure Line subtype-child ordering remain independent evidence tracks. PR #5 remains open, draft, and unmerged; host execution remains disabled; manifest permissions remain files-only; RustGIS minimum target remains v0.11.0. No desktop installation, live native catalog read, real-world project reconstruction, or fidelity acceptance is claimed.

### CIMMap serialized-order semantics review — 2026-12-22

Esri's `CIMMap` class remarks say the map draws each layer on top of its preceding layers. The `CIMMap.Layers` property documentation, however, describes the property only as an array of layer repository paths; it does not explicitly define how ascending serialized array indices map to the top-to-bottom Contents-pane sequence. The Contents-pane documentation states that the top item draws above lower items. Those statements establish the UI's drawing semantics but do not, by themselves, settle the serialized-index-to-pane-direction mapping.

The official Utility Network Display screenshot shows the eight expected map-root labels in a known top-to-bottom sequence. The exact-package test previously found that ascending serialized indices match that sequence in both matching map instances. Retain this as a fixture-specific observation only; do not generalize it into a universal CIMMap direction rule. The interim attempt to reverse the test based only on the class remarks is superseded. The test again checks the observed ascending serialized sequence for this fixture, while the read-only preview now reports `serialized_order_preserved` and `map_layer_array_visual_direction: unverified` for arbitrary projects. Parser `order_path`, planner sorting, production graph traversal, and host execution remain unchanged.

Next gate: exact-head Linux/Windows/macOS push and PR CI must pass the fixture-specific oracle and the preview contract regression. If further source evidence explicitly maps serialized indices to pane direction, document it separately; otherwise retain the conservative `unverified` status. Keep ordinary Temporal Resolution `CIMGroupLayer` and Structure Line subtype-group evidence separate.

Sources: Esri [CIMMap class remarks](https://pro.arcgis.com/en/pro-app/3.4/sdk/api-reference/topic2824.html), [CIMMap.Layers property](https://pro.arcgis.com/en/pro-app/3.4/sdk/api-reference/topic2854.html), and [Contents pane drawing-order semantics](https://doc.esri.com/en/arcgis-pro/latest/help/mapping/map-authoring/contents-pane.html).
