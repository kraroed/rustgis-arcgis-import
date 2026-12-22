# RustGIS ArcGIS Import

**Status: unified plugin skeleton with license-free APRX inspection, FileGDB catalog verification, and a read-only native APRX import-plan preview. The preview now explicitly marks nested `CIMGroupLayer.Layers` direction as unverified when groups are present, while retaining the current bottom-to-top interpretation as provisional. Exact-head PR CI passed Windows/macOS/Linux at `ba850c13e8f751a53e2534af690a0af96dd3e042` ([run 50654532148](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50654532148)); all three platform artifacts were downloaded and inspected (20 entries, 15 Python files parsed, 18 common non-binary files matched). The private real-PPKX fixture step was skipped because `ARCGIS_FIXTURES_TOKEN` is unavailable. No live host adapter, project mutation, or native APRX reconstruction is enabled; manifest remains `files`-only and PR #5 remains draft.**

ArcGIS Import is the unified RustGIS process plugin for supported ArcGIS data,
styles, layouts, projects, and project packages. Its user-facing design is one
plugin and one **ArcGIS Import** tab.

This repository is the implementation home. The interoperability-suite
repository remains the project governance and scope reference:

https://github.com/kraroed/rustgis-arcgis-interoperability-suite

## Current workflows

- **Projects & Data**
  - Inspect ArcGIS Pro .ppkx package contents and embedded APRX CIM structure (maps, layouts, layer objects, tables, and internal references) without ArcGIS Pro, ArcPy, or an Esri license.
  - Safely extract original package resources to an empty destination folder.
  - Project reconstruction and automatic conversion of all contained resources
    are not yet implemented; extraction is not represented as a completed
    project import.
- **Layouts**
  - Convert supported ArcGIS Pro .pagx layouts to native .rgislayout.
  - .aprx and .mxd project-document migration are not yet supported by this
    workflow.
- **Styles & Symbols**
  - Convert ArcGIS Pro .stylx libraries to native .rgisstyle.
  - Point picture markers render correctly in the first real-world Watercolor test.
  - Stacked line/polygon picture fills and strokes are not yet preserved by
    RustGIS 0.11.0; see the known fidelity blocker below.
- **Conversion Utilities**
  - Show the current format support matrix and known limitations.
  - Conversion reports are returned with tool results; persistent import
    history is not yet implemented.

## Approved suite scope

The wider suite also includes .gdb, .shp, .lyr, .lyrx, .mxd, and
.aprx. These are not all implemented by the current skeleton. RustGIS already
has native Shapefile and File Geodatabase readers; the plugin will not duplicate
those native readers. Layer-file and project migration will be added only after
the native capability audit and fidelity tests justify the work.

## Engineering approach

- Preserve the existing converter repositories as implementation history and
  regression references.
- Consolidate their working code; do not rewrite functioning conversion logic.
- Reuse RustGIS native readers and writers instead of duplicating them.
- Keep .ppkx as a dedicated package-aware workflow. Its APRX reader uses bounded ZIP/CIM XML/JSON parsing and requires no Esri runtime.
- Report unsupported and approximated content explicitly; never imply that
  extraction alone is a successful project conversion.
- Refuse destructive output overwrite and require an empty extraction folder.
- Do not modify RustGIS for convenience. The only approved core change is the narrow saved-style symbol-layer capability in the existing fork, tracked in https://github.com/opengeos/RustGIS/pull/4910.

## Validation status

The existing style and layout Rust converters build and pass their tests on
Windows, macOS, and Linux. CI also exercises successful synthetic .stylx and
.pagx conversions, inspects the native output files, tests the .ppkx
inventory/path-safety code, and simulates helper/host process-tree termination.
Those tests passed across all three platforms.

The unified manifest, Python dispatcher, shared report/validation modules,
platform helper staging, and platform-specific .rgplugin packages are in place.
The unified plugin has been installed in RustGIS 0.11.0; the single ArcGIS Import
tab and its four groups are visible. The first real-world Watercolor conversion
completed successfully: 87 items were written to `Watercolor.rgisstyle`.

## Known style-fidelity blocker

The Watercolor test confirms that point symbols render correctly, but line
symbols appear as solid strokes and polygon symbols lose their picture elements
and show a thick outline. RustGIS 0.11.0's saved `StyleItem` model does not retain
stacked `fill_layers`, `line_strokes`, `stroke_levels`, or
`fill_outline_level` through a style-library round trip.

- The narrowly scoped RustGIS core fix is in draft [PR #4910](https://github.com/opengeos/RustGIS/pull/4910), based on current upstream. Its fork-originated CI is awaiting maintainer approval (`action_required`); Rust test jobs have not run.
- The companion converter fix is in draft [Style Importer PR #2](https://github.com/kraroed/rustgis-arcgis-style-importer/pull/2). It adds polygon picture strokes and required `.rgisstyle` capability headers. The same changes passed Linux, macOS, and Windows in [CI run 50220081385](https://github.com/kraroed/rustgis-arcgis-style-importer/actions/runs/50220081385); the clean-base PR run [50220467183](https://github.com/kraroed/rustgis-arcgis-style-importer/actions/runs/50220467183) has also passed all platforms.

The style workflow is not accepted yet. Do not remove the standalone importers,
release the unified plugin, or publish the updated style converter until both
changes are validated and Watercolor's line and polygon symbols render correctly
in the RustGIS Windows UI.

See PROTOTYPE_STATUS.md for detailed evidence and remaining gates. See
SOURCE_PROVENANCE.md for pinned source revisions.

## Preserved source repositories

- Style: https://github.com/kraroed/rustgis-arcgis-style-importer
- Layout: https://github.com/kraroed/rustgis-arcgis-layout-importer
- Project packages: https://github.com/kraroed/rustgis-arcgis-project-importer

This is a process plugin for the RustGIS desktop application and command line.
RustGIS process plugins are not sandboxed and do not run in the web app.


### APRX relationship inspection

The embedded APRX reader parses ZIP-contained CIM XML/JSON parts without ArcGIS Pro, ArcPy, or an Esri license. CIMPATH references are resolved against exact archive-root member paths, not guessed from filenames. The report separately counts references to parsed CIM parts, other package resources, missing targets, and invalid paths. Unsafe traversal/absolute paths and duplicate normalized archive members are rejected. The report remains aggregate-only and does not expose private names or paths. This is structural inspection, not complete project-graph reconstruction or conversion.


### APRX relationship inspection and conversion status

The embedded APRX reader uses exact archive-root CIMPATH matching. References are categorized as parsed CIM parts, other package resources, missing targets, or invalid paths. The package report is aggregate-only and omits project/item names, member paths, connection strings and raw CIM payloads. This is still inspection: it does not yet reconstruct a native RustGIS project, resolve all layer data sources, or translate layouts. The next conversion milestone is to build the project relationship graph and map supported content into RustGIS's existing `.rgis` Project/Map/Layer/Dataset/Layout schema, reusing native FileGDB readers.


The APRX reader is a runtime dependency of the package adapter and must be present in the generated `.rgplugin`. Cross-platform CI passed on code head `bb2069b2a78bcc7b767bff4694876df741250d0e`, but manual artifact inspection found the reader was omitted from the package. The packager now requires it; a fresh package build and artifact inspection are pending. Do not install an earlier artifact.


### APRX object graph and data-source inventory

The current unified development branch adds a local CIM object graph with typed project/map/layout/layer/table nodes, explicit CIMPATH reference edges, and layer/table data-connection records. Relative FileGDB workspace paths are resolved only when an exact directory exists inside the extracted package; no basename matching is used. CI reports contain aggregate counts only, not names, member paths, workspace paths, connection strings, dataset names, or raw CIM. This is dependency inventory, not dataset validation: an existing FileGDB folder does not prove that a referenced feature class/table exists or is readable. Full conversion and RustGIS project reconstruction remain future milestones.


### APRX project graph and dependency inventory

The license-free graph analyzer now follows CIMPATH edges from CIMProject/CIMGISProject roots and inventories maps, layouts, layer/table objects, and their data connections. It can resolve exact relative FileGDB workspace directories inside the extracted package without ArcGIS Pro or ArcPy. The APRX graph subsummary and private CI artifacts contain only aggregate counts and workspace status categories; detailed graph names, paths, connection strings, and dataset names remain local to the conversion process. The user-facing package inventory still lists package member paths so the user can inspect the extracted contents.

Both supplied private PPKX fixtures were graph-analyzed in standalone importer CI. The first contains four FileGDB workspace connections, all resolving inside the package. The second contains 86 data connections, including 84 FileGDB workspaces resolving inside the package. This confirms workspace-directory discovery only; it does not yet verify that every referenced feature class/table exists or import those datasets into RustGIS.

The project compatibility variants are counted separately and are not deduplicated yet. Unreachable CIM parts are reported but are not assumed unused. Full native project reconstruction, data conversion, symbology/layout translation, and fidelity validation remain future work.


### Native APRX data-source verification

The unified plugin now includes a read-only **Verify Extracted Data** command. After extracting a PPKX package, select its extracted folder; the command queries RustGIS 0.11.0's native `info.fileLayers` FileGDB catalog API and compares APRX data-source names without basename guessing. It reports aggregate matches, missing names, unverified references, unreadable catalogs, non-FileGDB connections, and feature-dataset context that the catalog cannot verify. It does not modify the current project or read feature rows.

The command checks at most 64 workspaces per run. For larger packages, the report provides workspace_catalog_next_offset; enter that value in the Workspace batch offset field to check the next batch. Batch reports are independent and are not automatically combined. The batch-offset enhancement is implemented on the current draft branch but its exact-head cross-platform CI and artifact inspection are pending; the previously verified Windows artifact does not contain this enhancement.

The verified Windows package with batched catalog verification is built from unified PR #5 head `e5eb62cc114fd285bc2288405438a8728e1a273e`, CI run [50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232). Windows, Linux, and macOS jobs passed. The Windows `.rgplugin` was inspected and contains both APRX runtime modules, the verification command, and its workspace-offset form field. Its SHA-256 is `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. Full map/layout reconstruction remains the next milestone; the native handoff will append via `map.import`, `style.import`, and `layout.import`, never replace the current project.


### Verify extracted project data

After extracting a PPKX, run **Verify Extracted Project Data** from the Projects & Data group and select the extracted folder. The command uses RustGIS `info.fileLayers` to inspect FileGDB catalog names for APRX references. It does not add layers or alter the active project. It reports aggregate counts only. Feature-dataset references remain unverified when the catalog returns only a bare dataset name; the command will not guess the parent. It checks at most 64 distinct FileGDB workspaces per run to keep the desktop command responsive. A catalog match confirms a name in the catalog, not that the feature data has been fully read or converted.

The Windows `.rgplugin` test artifact was built from code head `ba16550fcaf2045caa7709d58d9e277b5fb59c99`, passed cross-platform CI run [50452872861](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452872861), and was inspected to confirm both APRX runtime modules and the verification command are packaged. No RustGIS desktop installation or real FileGDB validation has yet been performed.


Latest Windows test artifact: `17295516504` from CI run [50452878790](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452878790), built from code head `ba16550fcaf2045caa7709d58d9e277b5fb59c99`. Inner `.rgplugin` SHA-256: `15611e05b58db0fc1205316e12adfdbbec70924f8a52c7245fd03647319a847f`. All three platform jobs passed; the package was inspected and contains both APRX runtime modules, both Windows converters, the package adapter, and the `verify-extracted-data` folder-picker command. All 12 packaged Python sources compile. This remains a test build, not a release; live RustGIS desktop and real FileGDB verification remain pending.


### Batched FileGDB verification build — 2026-12-19

The verification command now supports a workspace batch offset. It checks up to 64 distinct FileGDB catalogs per invocation and returns the next offset when more remain. Each report is independent; use the returned offset for the next batch. Invalid negative, fractional, boolean, and nonnumeric offsets are rejected. Feature-dataset parent paths are not exposed by the current native catalog API, so bare-name matches for those references remain unverified.

Exact PR #5 head `42a6c5d999b1d5707a2e708931e77c39391ef920` passed all three platform jobs in [run 50453347326](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453347326). Windows artifact `17295712420` was downloaded and inspected. Outer artifact SHA-256: `fff0fed8da89763fc96a67c255ff9f4284d9db1dc80e40142eb00c3f1ed6ddf6`; inner `.rgplugin` SHA-256: `cd8b013ef75c779078fa5047d208a87219d5652ee8626f73f37200d356c80a8e`. It contains both APRX modules, the batch-enabled command and form, the package adapter, and both Windows converter binaries. All 12 packaged Python files compile. This is an installable test build, not a release; desktop installation and real FileGDB catalog validation remain pending.


### Batch verification refinement — 2026-12-19

The verification command now reports batch-local dataset counts separately from package-wide totals and references outside the selected batch. Duplicate bare dataset names are classified as ambiguous/unverified because RustGIS's current FileGDB reader selects by name and cannot disambiguate duplicates across feature datasets. Feature-dataset parent identity remains unverified when the catalog exposes only a bare name. This avoids both false positives and misleading repeated unverified counts when running subsequent batches.

Unified PR #5 head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed Windows, Linux and macOS in [run 50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232). Windows artifact `17295628539` was downloaded and inspected. Outer ZIP SHA-256 `540a4de47e0a818839a6c409d330a514d2d78f6b58a3fb7849c90b35601288cb`; inner `.rgplugin` SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. The 17-entry package includes both APRX modules, batch-offset form, ambiguity checks, and both Windows converters; all 12 Python sources compile. This is an installable draft test build, not a release. No RustGIS desktop installation or live FileGDB catalog read has occurred.


### Latest batch-verification test build — 2026-12-19

The verifier now reports duplicate dataset names as ambiguous/unverified rather than treating any matching name as proof. The report distinguishes package-wide dataset reference totals from references assessed in the current batch and includes the count outside the selected batch. Feature-dataset parent-path ambiguity remains explicit. Exact PR #5 head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed Windows, Linux, and macOS in [run 50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232); each platform ran 13 helper tests and 24 unified plugin tests. Windows artifact `17295628539` was inspected. Inner `.rgplugin` SHA-256: `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. It contains 17 entries, both APRX modules, the package adapter, and the batched ambiguity-aware verifier; all 12 Python sources compile. It is a test build, not a release. No desktop installation or live FileGDB read is claimed.


### Nested map/layer/table relationship graph

The APRX graph analyzer resolves ordered CIMMap layer references, recursively expands nested CIMGroupLayer and subtype-group layer references, and resolves map-owned standalone-table references to their table objects and data-source indexes. The unified Inspect/Extract package report now exposes aggregate top-level/nested layer counts, table counts, reachability, and resolved/unresolved status counts; names, paths, dataset names, connection strings and raw CIM remain excluded. Standalone real-fixture evidence: fixture 1 has 12/12 map-layer references resolved; fixture 2 has 72/72 map-layer references resolved (26 top-level + 46 nested) and 14/14 map-owned standalone-table references resolved.

Unified code head `4254d297cfe9a11ad614e7e5129122da17edf733` passed Windows/Linux/macOS in [run 50455195467](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50455195467). Each platform ran 13 helper-protocol tests and 25 unified plugin tests. Windows artifact `17296348265` was downloaded and inspected: outer ZIP SHA-256 `471d1a813fab2c9210f5f93580a10864d60baa8b9d6e30fbfafd1b4d277ef67a`; inner `.rgplugin` SHA-256 `b47941817bb73bca3da6b3c3ef31f39e01916e6263fdedc8d04228e3254809aa`. It contains both APRX modules, aggregate graph adapter, batch/ambiguity-aware verifier, and Windows converter binaries; all packaged Python files compile. This is a test build, not a published release. No desktop install, live FileGDB query, map reconstruction or conversion fidelity is claimed.


### Corrected APRX map/table graph test build — 2026-12-19

The CIM standalone-table reference resolver now uses the exact property spelling from the parsed map object when matching its CIMPATH edge. This fixes the case where a `standaloneTables` reference was counted but not connected to its `CIMStandaloneTable` object. The standalone analyzer's sanitized real-fixture report now shows fixture 2 has 14/14 map-table references resolved and 72/72 map-layer references resolved (46 nested); fixture 1 has 12/12 map-layer references resolved and no map-table references.

Unified PR #5 head `ef5d179f9521dcab5500ecb3f079deba8d74024e` passed Windows/Linux/macOS in [run 50454866672](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50454866672), with 13 helper tests and 24 unified tests per platform. Windows artifact `17296630917` was inspected; inner `.rgplugin` SHA-256 `a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1`. Both APRX modules, the graph adapter, batched/ambiguity-aware verifier, and command manifest are present; all 12 Python sources compile. This is an installable test build, not a release. No desktop installation or live FileGDB catalog verification is claimed.


### Ordered APRX graph and verified cross-platform test build — 2026-12-19

Current draft PR #5 head ef5d179f9521dcab5500ecb3f079deba8d74024e passed Windows, Linux, and macOS in CI run 50454866672. Each platform ran 13 helper protocol tests and 24 unified plugin tests. Windows artifact 17296630917 was downloaded and inspected: outer ZIP SHA-256 567157c35a72c95806b63fc349c64a9c85d1c9af9362908ef0b9f0c0d6397508; inner .rgplugin SHA-256 a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1. It contains 17 entries, both APRX modules, the package adapter, verifier and manifest; all 12 Python files compile.

The graph now preserves ordered map-layer references, nested group/subtype hierarchy, parent relationships, map-owned standalone tables and source indexes. Corrected private fixture results: 12/12 and 72/72 map-layer references resolved; fixture 2 also has 14/14 map-owned standalone-table references resolved. Latest upstream RustGIS main adds a 512-entry FileGDB catalog cap with a leftOut count; the verifier detects this and treats affected references as unverified rather than missing.

This is an installable test artifact, not a published release. No RustGIS desktop installation, live native catalog verification, map reconstruction, or conversion fidelity is claimed. Keep PR #5 draft; no merge or release without explicit approval.


### Current integrated APRX relationship report build — 2026-12-19

The package adapter now exposes aggregate top-level/nested map-layer counts, map-owned standalone-table counts, reachability, and resolved/unresolved statuses in Inspect/Extract reports. Names, paths, dataset names, connection strings and raw CIM remain excluded. Real-fixture evidence: fixture 1 has 12/12 map-layer references resolved; fixture 2 has 72/72 map-layer references (26 top-level + 46 nested) and 14/14 map-owned standalone-table references resolved.

Unified code head 4254d297cfe9a11ad614e7e5129122da17edf733 passed Windows/Linux/macOS in run 50455195467. Each platform ran 13 helper-protocol tests and 25 unified plugin tests. Windows artifact 17296348265 was inspected: outer ZIP SHA-256 471d1a813fab2c9210f5f93580a10864d60baa8b9d6e30fbfafd1b4d277ef67a; inner .rgplugin SHA-256 b47941817bb73bca3da6b3c3ef31f39e01916e6263fdedc8d04228e3254809aa. It contains both APRX modules, the aggregate adapter, batch/ambiguity-aware verifier and Windows converter binaries; all packaged Python files compile. This is a test build, not a published release. No desktop install, live FileGDB read, map reconstruction or conversion fidelity is claimed.

Next: native append-only map/layer/table reconstruction using RustGIS v0.11.0 APIs, followed by desktop acceptance. The PR remains draft and unmerged.


### Native APRX import-plan preview

The Projects & Data group now includes **Preview Native APRX Import Plan**.
After extracting a PPKX package, select its extracted folder and run the
preview. It uses RustGIS's native FileGDB catalog in batches of up to 64
workspaces, then produces aggregate counts for maps, ordered/nested layers,
and standalone tables that are ready, skipped, ambiguous, missing, or
unverified. The preview is read-only, does not modify the active project, and
does not yet execute any map or layer creation. Dataset rows, geometry, fields,
CRS, symbology, labels, layouts, and visual fidelity are not validated by a
catalog-name match.

The preview report omits project, map, layer, table, dataset and workspace
names/paths. It remains independent of ArcGIS Pro, ArcPy and Esri licensing.


### Latest APRX import-plan preview build — 2026-12-19

PR #5 head `2e6508137245dc412370e23828d64029fb234448` passed Linux, Windows, and macOS in [CI run 50457171899](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50457171899). The Windows artifact was inspected: its `.rgplugin` archive passes ZIP integrity validation, contains the APRX import planner and manifest command, and includes the platform converter binaries. This is a verified CI package, not proof of installation or execution in RustGIS. The import-plan preview remains read-only; native project reconstruction is not yet implemented. PR #5 remains draft.


The import planner distinguishes structural `CIMGroupLayer` nodes from data-bearing layers. Groups are planned for native group creation even though they have no FileGDB data source; nested children retain their parent/order relationships. Actual group creation is not yet executed. This planner correction awaits exact-head cross-platform CI.


### Exact-head APRX import-plan build — 2026-12-19

PR #5 head `9f0127f5fab28ad35340655a17365ca75bc58d8a` passed all Windows, macOS, and Linux jobs in [CI run 50457888488](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50457888488). All three platform packages were downloaded and inspected. Each outer ZIP and inner `.rgplugin` passed CRC validation; each inner package contains 19 entries, the root dispatcher, `arcgis_import/aprx_import_plan.py`, the manifest command **Preview Native APRX Import Plan**, and the matching platform's style/layout converter binaries. All 14 packaged Python files compile on inspection.

This validates cross-platform CI and package structure only. No RustGIS desktop installation, command execution, live FileGDB catalog read, native map/group/layer/table reconstruction, or conversion fidelity is claimed. PR #5 remains draft and unmerged. The next step is to implement and test a transaction-safe native reconstruction executor without introducing any ArcGIS Pro, ArcPy, or Esri-license prerequisite.


### Stable CIM identities for nested group planning — 2026-12-19

The native import plan now carries stable internal object keys for each map, layer/group, table, and parent-group reference, built from the CIM part path and object path rather than display names. This is necessary because duplicate group names are valid and must not cause a child layer to be attached to the wrong parent. The preview remains aggregate-only; these internal keys are not exposed in the report.

Exact PR #5 head `d78d0a18f96225ec1847ceba888d79e9a0844cea` passed Windows, macOS, and Linux in [CI run 50458668434](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50458668434). All three platform artifacts were inspected: Windows `17297507835`, macOS `17297887063`, Linux `17298440539`. Each outer ZIP and inner `.rgplugin` passed CRC validation, contains 19 entries including the planner and preview command, and has all 14 packaged Python files compile. This validates the read-only planner and package structure only; no native reconstruction or desktop runtime acceptance is claimed.

### Stable CIM identity and duplicate group-name regression — 2026-12-19

The import planner now retains stable local CIM identities (part plus object path) for maps, layer nodes, parent groups, and tables. Nested parent relationships no longer depend on display names, which may be duplicated. A regression test covers two same-named groups and confirms their children retain distinct parent identities.

Exact head `d78d0a18f96225ec1847ceba888d79e9a0844cea` passed Windows, macOS, and Linux in [CI run 50458668434](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50458668434). All three artifacts were downloaded and inspected: Windows `17297507835`, macOS `17297887063`, Linux `17298440539`. Outer ZIP and inner `.rgplugin` CRC checks passed for every platform; each inner package has 19 entries, includes the planner, dispatcher and preview command, and all 14 packaged Python files compile.

This remains a read-only import-plan milestone. No desktop installation, live FileGDB read, native resource creation, rollback, or fidelity claim is made. PR #5 remains draft.


### APRX execution schedule (validation only)

The importer now builds a symbolic native-command schedule from a fully ready append-only APRX plan. It validates stable CIM identities, package-contained FileGDB paths, and parent-group references; schedules data-layer additions before group construction; emits explicit `group.setParent` operations for nested groups; rejects cyclic group-parent relationships; and deduplicates project-global standalone-table sources. This is still a schedule, not a command runner: it does not invoke RustGIS mutation commands, and execution remains disabled. Group sibling/drawing order, empty-group behavior, returned native IDs, table inventory diffs, transaction rollback, and desktop runtime behavior remain unverified.


### Mixed layer/group outline ordering (schedule only)

The validation-only APRX schedule now emits `group.setParent` placement operations for every group, including top-level groups, with stable-key references to the next sibling. This represents mixed layer/group ordering rather than only nested parentage. Because RustGIS resolves a group anchor to its first child layer, the schedule rejects an ordering that would require anchoring before an empty next-sibling group. Regression tests cover placing a group before a following layer and rejecting the unsupported empty-group anchor case. The schedule remains non-executing; exact drawing order and empty-group placement require live RustGIS validation.

Schedule hardening follow-up (2026-12-19): APRX schedule input now validates layer/group order paths as arrays of non-negative integer sibling indexes and fails closed on malformed outline data. A regression test covers malformed order paths. This change is newer than CI run 50460060188 and awaits exact-head cross-platform CI. Execution remains disabled; no runtime transaction or rollback is claimed.

### PPKX inspection and nested FileGDB regression

The Inspect action now materializes only embedded APRX files and empty placeholders for the exact FileGDB workspace roots. It does not unpack FileGDB component data. This avoids the unnecessary full-extraction path that caused the reported nested-member failure while preserving archive preflight and workspace-membership analysis. The explicit Extract action remains a separate full-extraction workflow.

Preflight also rejects symlink/junction directory entries before skipping directory records. Exact PR-head CI [50511679413](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50511679413) passed Windows, Linux, and macOS; synthetic selective-inspection and archive-safety tests passed. The private real-fixture inspection test was skipped because `ARCGIS_FIXTURES_TOKEN` is not configured in this repository, so the real-package gate remains open. The verified Windows test artifact is not yet desktop-tested.

**User desktop test passed:** On 2026-12-19, the user ran **Inspect ArcGIS Project Package** on the previously failing `Make_a_layout.ppkx` in RustGIS and reported: `Completed — Inspected Make_a_layout.ppkx: 113 resource file(s) found.` This confirms the selective Inspect workflow works on that real package. It does not mean the 113 resources were extracted or dataset-verified. The next separate test is the explicit **Extract ArcGIS Project Package** action against the same fixture.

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


### Follow-up extraction containment regression — 2026-12-19

The user's Windows retest of the two-input **Import ArcGIS Project Package** workflow failed on the valid relative member `esriinfo/thumbnail/thumbnail.png`. Review of the current extraction code found that the pre-creation 7-Zip containment check had been migrated to the shared resolved-path helper, but a second post-directory-creation check still used the older `Path.parents` comparison. The follow-up replaces that remaining check with the same fail-closed `normcase/commonpath` helper and adds a post-creation containment recheck to ZIP extraction as well. This preserves archive preflight, traversal rejection, symlink/junction checks, collision checks, and decompression budgets.

Regression coverage now includes the exact root-level `esriinfo/thumbnail/thumbnail.png` member for both 7-Zip and ZIP, in addition to the nested FileGDB index regression. Code commit: `17b42f3ade195a97167f5932f98a9851fcbbbcd1`; regression tests: `7dbdfdc79088bc186fdb8ffe6a82094b511541a3`. Exact-head CI runs [50516608253](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50516608253) and [50516605595](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50516605595) are queued; no new Windows artifact is verified yet. Do not ask the user to retest until required CI and artifact inspection pass.


### Follow-up containment regression CI and Windows artifact — 2026-12-19

Exact regression-test commit `7dbdfdc79088bc186fdb8ffe6a82094b511541a3` passed Windows, Linux, and macOS in [CI run 50516605595](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50516605595). The preserved package importer suite passed **61 tests with one expected duplicate-member warning** on Windows; the unified plugin foundation passed **50 tests with one private-fixture test skipped**. The helper protocol suite ran 13 tests on Windows (five POSIX-only fixture tests skipped; Windows descendant-process tests passed), and converter builds/package staging completed on all platforms. macOS/Linux jobs also passed the same plugin foundation suite. The private fixture checkout was skipped because `ARCGIS_FIXTURES_TOKEN` is unset; this is not real-package CI acceptance.

Windows artifact `17320853753` was downloaded and inspected. Outer ZIP SHA-256: `ed31c6470cc48416d7ceaf2853693896b17eb891bc842a59a9eee8c48230636e`; inner `.rgplugin` SHA-256: `d1126d0029c48cbdddc09948b290823ccaebe88770949e12d61a49254474e93b`. Both archive integrity checks passed. The plugin contains 20 entries, all 15 Python modules compile, and the manifest declares ArcGIS Import `0.1.0`, minimum RustGIS `0.11.0`, process ABI 1, and `files` permission only. The verified artifact is ready for the user's Windows desktop retest; this validates package structure, not installation or real PPKX extraction.

The next acceptance gate remains the same two-input **Import ArcGIS Project Package** workflow using `Make_a_layout.ppkx` and a newly empty destination. If extraction completes, inspect the output tree and separately verify FileGDB dataset readability. Do not infer project reconstruction or fidelity from extraction success. PR #5 remains draft.


### Latest Windows desktop extraction retest — 2026-12-19

The user confirmed installing the corrected Windows `.rgplugin` artifact from the prior build. Retesting the same two-input **Import ArcGIS Project Package** workflow with `Make_a_layout.ppkx` progressed beyond the previously failing `esriinfo/thumbnail/thumbnail.png` member, but extraction still failed on `p20/make_a_layout.gdb/a00000001.TablesByName.atx` with `Package path escapes destination`. This is a real-package desktop failure. The synthetic Windows regression suite does not reproduce it; do not claim extraction acceptance, issue another artifact as a fix without further diagnosis, or weaken archive safety. Next: isolate which containment check fires for this member and investigate real 7-Zip/FileGDB extraction behavior. Keep PR #5 draft.


### Concurrent 7-Zip writer path setup — 2026-12-19

The bounded py7zr writer factory now serializes member path validation, nested-directory creation, output opening, and factory bookkeeping with a dedicated path lock. py7zr 1.1.4 documents that writer-factory calls may occur on worker threads; the previous implementation synchronized byte accounting and bookkeeping but not the filesystem setup sequence. A concurrent regression creates 32 members in a shared nested FileGDB directory. The two containment failures now identify whether rejection occurred before or after parent-directory creation, without logging absolute destination paths. This is concurrency hardening, not yet a confirmed explanation of the user's real-package failure. Exact-head Windows/Linux/macOS CI and fresh Windows artifact inspection are pending; the private fixture test remains skipped without ARCGIS_FIXTURES_TOKEN. Keep PR #5 draft and do not ask the user to retest until CI and artifact gates pass.


### Cross-platform validation and Windows artifact inspection — 2026-12-19

Exact-head workflow [50518091190](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50518091190) completed successfully on Windows, Linux, and macOS at commit `3c59723b92c1eec156c28cff59bf055990335ab8`. Each platform ran the package importer suite: **62 passed, 1 warning**. The unified plugin foundation suite completed successfully on all three platforms. The private real-PPKX inspection test was skipped on all platforms because `ARCGIS_FIXTURES_TOKEN` was unavailable; this is not private-fixture acceptance. The Windows helper protocol job had five POSIX-only helper fixture tests skipped; Windows process-tree coverage ran on Windows. CI also emitted existing Rust dead-code and GitHub Actions Node.js 20 deprecation warnings; no test failures occurred.

Windows artifact ID: `17321648351`, name `arcgis-import-windows`, from the exact accepted CI head. GitHub artifact ZIP SHA-256: `412602a474344eca8fb8775e1af5f47ddd5fa2fe81124fe0b48be96861966528` (matches the artifact digest). Inner `.rgplugin` SHA-256: `00968a77a7e8bc77f2de09fe919429cebb0100d3dfd4e51d86fcf57e7c1d8fdf`; ZIP integrity passed, 20 entries were present, and all 15 Python modules compiled. Manifest verified ArcGIS Import `0.1.0`, minimum RustGIS `0.11.0`, process ABI 1, and file-only permissions. This clears CI and artifact inspection gates only; it does not establish installation, real-package extraction, FileGDB readability, or project reconstruction.

The next user acceptance test is the same two-input **Import ArcGIS Project Package** action using `Make_a_layout.ppkx` and a newly empty destination. Confirm whether extraction completes. If it fails, record the new phase-specific containment message (before or after parent creation) and the archive member. Keep PR #5 draft until desktop extraction acceptance and subsequent data verification. Private fixture CI remains a separate open gate.


## PPKX real-package verification evidence — 2026-12-19

The user successfully extracted `Make_a_layout.ppkx` (113 resource files) and then ran the read-only **Verify Extracted Project Data** command. The command returned `status: verified`: 2/2 embedded APRX files readable; 2/2 FileGDB workspace catalogues read; 4/4 dataset references found; zero unsupported APRX files, skipped/remaining/failed/truncated workspace catalogues, unresolved FileGDB connections, missing datasets, unverified datasets, ambiguous matches, or non-FileGDB connections. The batch was offset 0 with a limit of 64 and read both workspaces. Verification used RustGIS `info.fileLayers` (native FileGDB reader with supported GDAL fallback). The result's privacy summary confirms that names, workspace paths, connection strings, and raw CIM were not included.

This passes catalog-name verification only. The command does not load or convert datasets into map layers and does not validate feature contents, geometry, fields, native project reconstruction, or visual fidelity. It also does not preserve feature-dataset parent association separately when a unique bare-name match is found; duplicate bare names remain ambiguous and truncated catalogues remain unverified. The next engineering milestone is to design and implement non-destructive native data loading and project reconstruction using the published RustGIS v0.11.0 API, with explicit handling/reporting for ambiguous and unsupported references. PR #5 remains draft.


## APRX reconstruction status

The PPKX workflow now includes license-free APRX structural/relationship analysis and read-only FileGDB catalog-name verification. A user-confirmed real-package run extracted 113 resource files; a subsequent verification reported both embedded APRX files readable and all four referenced FileGDB datasets found in complete catalogs. These results do not establish that datasets have been loaded or that a native RustGIS project has been reconstructed.

The next implementation milestone is governed by [NATIVE_APRX_RECONSTRUCTION_DESIGN.md](NATIVE_APRX_RECONSTRUCTION_DESIGN.md). It defines a non-destructive, append-only map staging/commit design using published RustGIS v0.11.0 commands. The current executor is still a schedule builder, not a runtime command executor. Standalone-table loading, ambiguous FileGDB names, unvalidated CRS/camera, ArcGIS symbology, and layout reconstruction remain separate unsupported or unverified capabilities. PR #5 remains draft.


### Standalone table import status

APRX map-owned standalone-table references are inventoried but deferred from the executable command schedule because a supported native table-add workflow has not been verified against published RustGIS v0.11.0. They do not produce `layer.addData` operations. The schedule remains planning-only and disabled; this is not a claim of table import support.


The pure scheduler also validates supplied per-map transaction metadata against the stable CIM map key and rejects conflicting scope or atomicity declarations. This is planning validation only; host execution remains disabled.

### Cross-platform validation status — 2026-12-20

The current APRX schedule/plan code head passed Windows, Linux, and macOS CI. All three platform `.rgplugin` artifacts passed archive, manifest, entry-safety, and platform-binary-format inspection; their non-binary package contents match after normalizing platform line endings. Private real-PPKX fixture tests were skipped because CI credentials were unavailable, so this remains a separate validation gap. Artifact inspection does not establish desktop installation or native project reconstruction. The executor remains planning-only, and PR #5 remains draft.
### Native APRX transaction testing

The published RustGIS v0.11.0 map/group command contract has been audited. A test-only fake-host model is being added to exercise map-name ownership, active-map-scoped inventories, layer/group IDs, append-only save/import, and injected failures. It is not a production host adapter, is not packaged, and does not enable project mutation. A complete transaction lifecycle runner and its fault-injection coverage remain future work.

## Current validation boundary

The test-only fake-host transaction lifecycle runner is validated in [CI run 50558922544](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50558922544): 24 lifecycle tests and 89 unified tests passed on Windows, Linux, and macOS (one private real-PPKX test skipped per platform because Actions could not check out the private fixtures). The exact-head platform packages passed ZIP, manifest, path-safety, binary-format, and cross-platform content checks. See `PROTOTYPE_STATUS.md`, `NATIVE_APRX_RECONSTRUCTION_DESIGN.md`, and the review-ready `NATIVE_APRX_PERMISSION_AND_DESKTOP_TEST_PLAN.md`.

The runner is test-only. It does not call RustGIS, and the plugin manifest still requests only `files`. Native map reconstruction, dataset loading, desktop runtime validation, and visual fidelity remain unaccepted. The expanded fault-injection matrix and separate `edit` permission review are still required; PR #5 remains draft.


## Expanded transaction fault matrix

The test-only fake-host lifecycle suite now contains 22 tests and passed on Windows, Linux, and macOS in [exact-head CI run 50559454781](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50559454781). It covers before/after injected failures across map, layer and group mutations; malformed/lost responses; post-import verification; rollback and cleanup failure; simulated timeout/termination; and active-map restoration failure. The unified suite passed 87 tests per platform with one private-fixture test skipped.

All three exact-head packages passed archive, manifest, path-safety, binary-format and cross-platform content checks. The runner remains test-only and does not exercise a live RustGIS process or actual desktop mutation. The next gates are separate `edit` permission review and disposable-project desktop approval. No native reconstruction or fidelity acceptance is claimed; PR #5 remains draft.


A review-ready permission and disposable-project desktop test proposal is available in `NATIVE_APRX_PERMISSION_AND_DESKTOP_TEST_PLAN.md`. It does not change the manifest or authorize project mutation; explicit user approval remains required.


The permission-review proposal and its links also passed exact-head Windows/Linux/macOS CI at PR #5 head `b4449c10278e6f2501ec2ab12659889c68fc93e9` ([run 50560050931](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50560050931)). The manifest remains `files`-only and the proposal still requires explicit approval.


## Plugin transaction boundary

The published RustGIS v0.11.0 host contract wraps a mutating plugin command in one project snapshot/undo step; nested built-in host commands share that transaction. A handled per-map failure can be compensated while earlier successful maps are retained, but all successful maps commit together. A fatal process timeout/error rolls the entire command back. Temporary map files are external writes and may remain after process termination. The fake-host suite now tests these cases (24 lifecycle tests; 89 unified tests per platform in exact-head run 50560799066).

The design records this boundary and recommends the integrated package-level undo model. Independently durable per-map commits would require a different session/multi-command interaction model and explicit approval. No real host mutation is enabled.


## Confirmed reconstruction transaction model

The selected design is one integrated plugin command and one package-level RustGIS undo step. Per-map staging is a logical compensation boundary: a handled later-map failure is reported while earlier completed maps are retained; fatal process failure rolls back the entire invocation. The user approved this architecture on 2026-12-19. Independent per-map durability and a session/multi-command workflow are out of scope.

The fake-host runner now includes a test-only stale temporary-file ownership/recovery model. This is not a production filesystem implementation; real canonical-path, symlink/reparse-point, race, and file-permission safety must be implemented and reviewed before runtime mutation. The current manifest remains files-only.


## Stale temporary recovery CI

Exact PR #5 code head c56fcc46ae46080b69382040245210494dd1a068 passed Windows/macOS/Linux CI in [run 50562152880](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50562152880). The 27 lifecycle test methods are included in the 92-test unified suite, which passed on all three platforms; one private fixture test was skipped per platform. The three platform artifacts passed ZIP, manifest, path-safety, binary-format, and cross-platform non-binary-content validation. Details and SHA-256 hashes are in PROTOTYPE_STATUS.md.

This is still test-only simulation. No filesystem recovery implementation, edit permission, live host mutation, or desktop reconstruction has been approved or enabled.


## Desktop process-plugin time limit

RustGIS v0.11.0 caps desktop process-plugin commands at 120 seconds even if a longer timeout is declared. Host calls already running on the window thread cannot be interrupted; a fatal timeout rolls back the entire package-level transaction. Tools run off-thread on models/copies and cannot replace a command that mutates the current project. The approved one-command design therefore needs conservative preflight, an internal deadline margin, and realistic/largest-dataset performance acceptance before mutation is enabled. This constraint is documented in NATIVE_APRX_RECONSTRUCTION_DESIGN.md and the desktop test plan.

### APRX execution budget — planning-only

A test-only workload estimator and monotonic deadline guard now model the published RustGIS v0.11.0 desktop command ceiling. The estimator requires measured upper-bound command costs and defensible per-layer source sizes; unknown inputs fail closed. The proposed 90-second internal target plus 15-second cleanup reserve are not measured performance claims. The helper is isolated under `tests/`, is not shipped, and is not connected to host mutation. Exact-head CI and fake-host pre-mutation refusal coverage remain pending. The manifest remains `files`-only and the executor remains disabled.

The fake-host transaction runner now exercises budget refusal before any project mutation: it uses a read-only map inventory, then rejects an over-budget plan or missing dataset-size estimate without changing project state. This remains test-only; per-call deadline enforcement and real desktop calibration are still pending.

The execution-budget prototype and fake-host pre-mutation refusal tests passed exact-head Windows/Linux/macOS CI in [run 50563622046](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50563622046): 106 unified tests per platform, with one private PPKX fixture test skipped. All three platform artifacts passed archive/manifest/path-safety checks and matched across 18 normalized non-binary files. This is test-only planning validation, not real desktop timing or project reconstruction; see `PROTOTYPE_STATUS.md` for artifact hashes.

The native FileGDB catalog API currently supplies dataset names and a catalog count, not per-dataset byte sizes or feature counts. Budget preflight must therefore use a conservative workspace-level byte upper bound from the extracted package inventory, or refuse until a defensible estimate exists; it must not guess per-layer sizes.

The test-only budget preflight can now derive conservative byte upper bounds from the extracted package inventory by summing each selected FileGDB workspace's component sizes. It intentionally uses the whole workspace as an upper bound for every selected layer and may overestimate; it is not a per-dataset measurement. Unsafe or incomplete inventory fails closed. Cross-platform CI for this addition is pending.

The test-only transaction runner now checks every fake-host request against a monotonic deadline and per-command upper bound. Normal calls preserve a shared cleanup reserve; rollback/restoration calls consume that reserve and fail closed when it is exhausted. Layer-add checks include the inventory-derived workspace byte bound. Tests also distinguish a refused pre-call from a host command that started but exceeded its bound. Cross-platform CI for this latest deadline integration is pending; synthetic test calibration is not desktop performance evidence.

Workspace-size preflight also cross-checks the layer/source workspace identity and counts only package-inspector entries classified as FileGDB components; duplicate node keys and mismatched workspace paths fail closed. Latest regression tests are awaiting exact-head cross-platform CI.

The first CI pass for the workspace provenance tests found a fixture that reached the layer/source mismatch guard before the intended traversal guard. The fixture was corrected to give both records the same unsafe path; exact-head cross-platform CI for commit `23b9389ea84d8310e8147b9c75b87bbfbd48eaf9` is pending.

The monotonic deadline guard, workspace-size upper-bound mapping, and inventory provenance regressions passed exact-head Windows/macOS/Linux CI in [run 50570988332](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50570988332): 124 unified tests per platform (one private PPKX fixture test skipped), plus 62 preserved package importer tests per platform. All three platform artifacts passed ZIP, manifest, path-safety, and cross-platform source-content checks. This is test-only validation, not measured desktop performance or real project mutation; see `PROTOTYPE_STATUS.md` for hashes and limitations.


### Partial APRX planning

The read-only planner records unresolved, unsupported, missing, ambiguous, unreachable, and standalone-table resources in a deterministic deferred-resource inventory. Verified layers can be scheduled independently in a partial map; deferred items never produce host commands. This remains a non-executing schedule, not a live import capability.

The partial-map scheduler and deterministic deferred-resource inventory passed exact-head Windows/macOS/Linux CI on implementation head `6d26a539047de62a1402212a3860e9afef3e1076`: push run [50640627080](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50640627080) and PR run [50640630081](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50640630081). The unified suite ran 168 tests per platform (one private real-PPKX test skipped); the preserved package importer ran 62 tests per platform, and all platform artifacts were inspected. Deferred resources never generate host commands, and descendants of deferred groups remain deferred.

Private real-fixture validation is still pending: `ARCGIS_FIXTURES_TOKEN` was not configured, so the real PPKX inspection test was skipped on all three platforms. This acceptance covers the synthetic planner/scheduler regressions only; it does not validate private package fidelity or nested `CIMGroupLayer.Layers` ordering. The schedule remains non-executing, with `execution_enabled=false`, `files`-only permissions, and PR #5 draft.


### Transaction process-termination testing

The fake-host transaction model now has a 20-case process-termination matrix covering before/after failures during map creation, layer and group operations, map save/import, imported-map activation, final active-map restoration, staging-map removal, and exact-ID standalone-table cleanup. Each case verifies that the outer RustGIS command restores the original maps, active map, and project-global tables. Temporary files and manifests are checked for exact ownership and stale recovery.

Exact-head Windows/macOS/Linux push CI [50641945685](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50641945685) and PR CI [50641949417](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50641949417) passed at test head `89cfa6e499721177523b12192c90d579daf5d534`: 169 unified tests per platform, with one private real-PPKX test skipped. The recovery model now accepts a manifest-predeclared file path that was never written before termination, while still refusing actual unlisted files. This remains fake-host test evidence only; no live RustGIS command execution is enabled.


### APRX group-depth and order-path preflight — 2026-12-20

The read-only planner now uses the published RustGIS v0.11.0 eight-level group ceiling and rejects malformed/empty order paths, duplicate sibling paths, and parent-inconsistent paths before an execution schedule can be built. The executor repeats structural checks as defense in depth and checks deferred groups as well as importable groups. Regressions cover the eight-level boundary, multiple layers in nested groups, and multiple empty groups at root and nested levels. Exact-head push and PR CI passed on Windows/macOS/Linux at code head `b317d87fb2f5e262010170c334e2c8c36eca2bd5`; see `PROTOTYPE_STATUS.md` for run links and artifact hashes.

This is read-only planning and fake-host test evidence only. The private real-PPKX test was skipped because `ARCGIS_FIXTURES_TOKEN` is not configured. Nested `CIMGroupLayer.Layers` direction and live RustGIS Desktop behavior remain unverified; `execution_enabled=false`, manifest permissions remain `files`-only, and PR #5 remains draft.


### APRX native-ID and outline-inventory integrity — 2026-12-20

The fake-host transaction runner now accepts only non-negative numeric IDs in the native `info.project` layer/group/table inventories. The RustGIS outline reconstruction rejects missing or malformed layer/group IDs, duplicate layer-order IDs, group children that reference absent layers, and duplicate layer membership within a group. These checks are independent of display names and fail closed rather than collapsing ambiguous records.

Exact code head `d604cf7bb0e8c54e7bce859f5725550a2750604a` passed push CI [50644993168](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50644993168) and PR CI [50644997113](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50644997113) on Windows/macOS/Linux: 183 unified tests ran per platform, 182 passed and one private real-PPKX test was skipped. All three PR artifacts were inspected; details and hashes are in `PROTOTYPE_STATUS.md`.

This remains fake-host-only. It does not establish live RustGIS Desktop behavior or nested `CIMGroupLayer.Layers` serialized direction. Keep execution disabled, manifest permissions `files`-only, and PR #5 draft.
### Latest APRX preview validation — 2026-12-20

Documentation head `85e1e85fa3200df362a1ecd2d2d98c3359108d0f` passed exact-head PR CI [50676594795](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50676594795) on Windows, Linux, and macOS. All three platform artifacts were downloaded and inspected: outer/inner ZIP integrity, 20 unique entries, 15 parseable Python files, ABI 1, RustGIS 0.11.0 minimum, process runtime, files-only permissions, and normalized shared-file parity passed. One private real-PPKX test was skipped on each platform because `ARCGIS_FIXTURES_TOKEN` was unavailable. This is CI/package evidence only; nested-group array direction and live project reconstruction remain unverified.

### Private-fixture CI enablement — 2026-12-21

The user has configured the repository Actions secret for read-only access to the private acceptance-fixture repository. The earlier exact-head runs predate that configuration and skipped private-fixture checkout; they are not real-fixture validation. The next exact-head CI run emits only fixed aggregate APRX graph/import-plan counts from the private fixtures, with privacy assertions. It does not print fixture filenames, project/item names, archive member paths, workspace paths, connection strings, dataset names, or raw CIM. Nested group-array direction remains unverified until a same-map expected Contents-pane order is independently available.

 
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


## Current APRX inspection validation

The license-free APRX reader and graph inspection are covered by exact-head Windows, Linux, and macOS CI. At head `3452d8902fb067f02905dc7cb7711f1ddae9aa45`, both push run [50839301021](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50839301021) and PR run [50839313619](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50839313619) passed on all three platforms, including the ordinary `CIMGroupLayer` child-order regression and private-fixture checkout. The three PR-run `.rgplugin` artifacts were downloaded and structurally inspected: each has the expected platform binaries and 20 package entries; all Python modules parse; manifests target RustGIS `0.11.0` and request only `files`. Targeted scans found no known private fixture identifiers or token-shaped credentials in packaged text/configuration. This does not constitute desktop installation, runtime, conversion, or visual-fidelity acceptance. PR #5 remains draft and unmerged.


## Exact-head push CI completion — 2026-12-22

The separate push workflow for importer head `07a968198745f5644c4872a2a5fbdb51762096fb`, run [50922304586](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50922304586), has now completed successfully. The initially cancelled macOS job was rerun by itself; the latest attempt reports macOS job `157203519592` successful, Windows job `157203521684` successful, and Linux job `157203602409` successful. GitHub reports the push workflow conclusion as `success`. This closes the previously pending push-CI gate at this exact head; it does not change the already-recorded successful PR run `50922309140` or the inspected PR artifacts.

PR #5 remains open, draft, and unmerged. No source-code change, desktop installation, host execution, v0.12.0 runtime test, real-world conversion, or visual-fidelity acceptance is implied. Keep host execution disabled and manifest permissions files-only.


## RustGIS API compatibility note (2026-12-22)

PR #5 continues to target RustGIS 0.11.0. A source-level comparison with published v0.12.0 found plugin ABI version 1 unchanged and confirmed the reconstruction command subset used by the design remains present. RustGIS 0.12.0 adds native ArcGIS package Add Data support, but that workflow adds contained datasets while dropping ArcGIS project-document resources; it does not reconstruct APRX maps, groups, order, or layouts. The importer therefore retains its own license-free APRX inspection and reconstruction plan. No v0.12.0 desktop/runtime compatibility test or user installation is claimed. See `PROTOTYPE_STATUS.md` and `NATIVE_APRX_RECONSTRUCTION_DESIGN.md` for the source comparison and limits.


### APRX parent/order investigation — 2026-12-22

The eight tutorial labels are currently resolved as map-root references (two occurrences per label, depth 1). A test-only recursive search found the visible parent label within two CIMMap name values, while no top-level CIMGroupLayer name matched it. This suggests the visible heading may be the map name rather than a group layer. The new exact-head oracle checks exact map-name identity, all eight direct map children, and their serialized order. No production graph/order code changed; see PROTOTYPE_STATUS.md for CI evidence and constraints.


### APRX tutorial map-root ordering investigation — 2026-12-22

The visible **Water Distribution Editor** label is the map heading in the Esri tutorial's Contents pane, not a nested group layer. The official [tutorial screenshot](https://learn.arcgis.com/en/projects/configure-a-map-for-arcgis-utility-network/GUID-08C922B4-79E4-4624-B8EA-C9C0328BDEC1-web.png) shows the label with the map icon and layer entries below it. The importer test oracle now checks the eight tutorial labels as direct map-root entries and their serialized order.

At importer test head `558948d617923a668b8d6934952ef0006254c552`, sanitized private-fixture output confirmed two matching maps, all eight expected labels exactly once per map, all resolved at map root/depth 1, and matching serialized order in both maps. Exact-head push [51164809426](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51164809426) and PR [51164821016](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/51164821016) passed Linux, Windows, and macOS. No production graph/order code changed. Temporal Resolution ordinary-group and Structure Line subtype ordering remain independent. PR #5 remains draft/open/unmerged, host execution disabled, and manifest files-only. Desktop installation and native reconstruction remain unverified.

## CIMMap serialized-order direction — 2026-12-22

Esri's `CIMMap` class remarks describe relative drawing behavior, while the `CIMMap.Layers` property page only identifies an array of layer repository paths; the property page does not explicitly map ascending serialized indices to the Contents pane's top-to-bottom order. The Utility Network Display package test observed that ascending serialized map-root indices match the published screenshot sequence in that specific fixture. Preserve this as fixture-specific evidence, not a universal direction rule. The read-only preview now reports `serialized_order_preserved` and `map_layer_array_visual_direction: unverified` for arbitrary projects. This does not define ordinary `CIMGroupLayer.Layers` or subtype-group child-array direction.
