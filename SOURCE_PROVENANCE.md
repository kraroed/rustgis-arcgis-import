# Source provenance

The unified plugin consumes the following preserved source repositories.
These are the exact default-branch heads used when the initial cross-platform
helper-protocol CI workflow was added on 2026-12-17.

| Module | Repository | Source revision |
|---|---|---|
| ArcGIS Style Converter | https://github.com/kraroed/rustgis-arcgis-style-importer | 4532decc4a4f0e76c5500a4b4c1fb0cd70273645 |
| ArcGIS Layout Converter | https://github.com/kraroed/rustgis-arcgis-layout-importer | b4e189294d6e3e7b4fa984918f0b06224c9264e9 |
| ArcGIS Project Package Importer | https://github.com/kraroed/rustgis-arcgis-project-importer | ce4e9ccb4dafee4f9427a33eee3e4d08eb556e31 |
| License-free APRX CIM reader | https://github.com/kraroed/rustgis-arcgis-project-importer | ef864db3cc3a04a669672c001580128e867087e6 (standalone importer PR #1 exact tested head) |
| APRX object graph and data-source analyzer | https://github.com/kraroed/rustgis-arcgis-project-importer | d94127f4faaa0ee965bf5d697b5982fb6fe5b691 (standalone importer PR #3 exact tested head) |

The package importer files are vendored under `source/package/` from the
recorded package-importer revision. The APRX reader is a separate module from
the standalone importer PR #2 exact tested head, which adds safe archive-root CIMPATH target classification. CI runs the preserved package
tests and the APRX reader regression tests. The parser is independently
implemented and uses only Python's standard library; no ArcGIS Pro, ArcPy, SDK,
or Esri license is required. Update this file whenever an imported source
revision is intentionally changed.

**Pending style-source update:** the current style pin above remains unchanged.
The polygon picture-stroke and capability-header correction is in draft [Style
Importer PR #2](https://github.com/kraroed/rustgis-arcgis-style-importer/pull/2).
Do not change the unified plugin's pinned revision until that PR passes CI, the
RustGIS `style-symbol-layers` capability is available, and the real Watercolor
round trip is verified.

The original repositories are not modified by this project.


## APRX resolver integration pin (2026-12-19)

- Standalone source: `kraroed/rustgis-arcgis-project-importer`, branch `feature/sanitized-real-fixture-inventory`, exact tested head `ef864db3cc3a04a669672c001580128e867087e6` (28 tests and real-fixture sanitized inventory in run [50451389253](https://github.com/kraroed/rustgis-arcgis-project-importer/actions/runs/50451389253)).
- Unified vendored parser: `source/package/plugin/aprx_reader.py`; based on the standalone reader and adds the adapter-required `archive_member_count` field. The unified focused test asserts the contract.
- Current unified PR #5 head `993977d8174f16bf18c5e9d049d46a2f1a948795`; exact-head cross-platform CI run [50451891115](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50451891115) is pending. Do not call the integration accepted until all platform jobs pass and the `.rgplugin` artifact contains both runtime modules.


### Package inclusion requirement

The unified runtime adapter `arcgis_import/package_import.py` dynamically loads `source/package/plugin/aprx_reader.py`. This parser file is a mandatory runtime dependency, not merely a test/source file. The first passing cross-platform package build omitted it; fix commit `67a9c0bb24a410048582c984b2f206ba692d3319` adds it to `prototype/package_plugin.py`'s required package list. A later verified Windows artifact contains the reader; the graph analyzer is now also a required runtime file. The next `.rgplugin` must be inspected to verify both modules are present before installation.


### APRX graph analyzer source port — 2026-12-19

- Standalone source repository: `kraroed/rustgis-arcgis-project-importer`, draft PR #3, branch `feature/aprx-project-graph-inventory`, exact tested head `d94127f4faaa0ee965bf5d697b5982fb6fe5b691`.
- Ported files: `plugin/aprx_graph.py` → unified `source/package/plugin/aprx_graph.py`; `tests/test_aprx_graph.py` → unified `source/package/tests/test_aprx_graph.py`.
- The unified `arcgis_import/package_import.py` loads the graph module with the shared APRX reader, aggregates `summarize_aprx_graph` output, and never persists the detailed graph. The package builder requires `source/package/plugin/aprx_graph.py` as a runtime file.
- The unified branch adds a dispatcher regression test for an embedded CIMGISProject, map, feature layer, and in-package FileGDB workspace. The standalone graph analyzer passed 35 tests and real-fixture analysis in [run 50451576640](https://github.com/kraroed/rustgis-arcgis-project-importer/actions/runs/50451576640). Unified cross-platform CI and packaged-artifact verification are pending on the current unified head.


### Verified unified APRX graph and source-verification build — 2026-12-19

- Unified PR #5 exact head: `ba16550fcaf2045caa7709d58d9e277b5fb59c99`.
- Cross-platform CI: [run 50452878790](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452878790), Windows/Linux/macOS all passed.
- Runtime modules: `source/package/plugin/aprx_reader.py` and `source/package/plugin/aprx_graph.py`; package adapter: `arcgis_import/package_import.py`; read-only catalog verification command: top-level `main.py` handler `verify-extracted-data`.
- Windows artifact `17295516504`; inner `.rgplugin` SHA-256 `15611e05b58db0fc1205316e12adfdbbec70924f8a52c7245fd03647319a847f`, 1,653,245 bytes. All 12 packaged Python files compile. Manifest requires RustGIS 0.11.0 and only `files` permission.
- Graph analyzer source is pinned to standalone importer PR #3 tested code `d94127f4faaa0ee965bf5d697b5982fb6fe5b691`. The unified reader is independently adapted to preserve the package adapter's `archive_member_count` contract.
- No desktop installation or live native catalog query has been performed. The command's host calls are covered by mocked CI tests only. Keep PR #5 draft and unmerged.


### Graph-enabled unified package and native verification command artifact (2026-12-19)

The unified branch now packages both APRX runtime modules: `source/package/plugin/aprx_reader.py` and `source/package/plugin/aprx_graph.py`. `main.py` adds the `verify-extracted-data` command, declared in `plugin.json` with a folder picker and `files` permission; it calls RustGIS `info.fileLayers` through the process-plugin command host API. It caps catalog calls at 64 distinct workspaces and keeps names/paths out of its report.

Exact code head `ba16550fcaf2045caa7709d58d9e277b5fb59c99` passed cross-platform CI [50452872861](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50452872861). Windows artifact `17295053148` downloaded and inspected. Inner `.rgplugin` SHA-256 `0555064b6750d8ef3f4f6988f326ebdfdb519952c3a19437d75d6878f4cc1300`; 17 entries; both APRX modules present; command and form present. No ArcPy/Esri dependency. This artifact is a test build; no desktop install or live data validation is claimed.


### Final packaged artifact verification — 2026-12-19

CI run `50452878790` passed on code head `ba16550fcaf2045caa7709d58d9e277b5fb59c99`. Windows artifact ID `17295516504` was downloaded. Inner `.rgplugin` SHA-256: `15611e05b58db0fc1205316e12adfdbbec70924f8a52c7245fd03647319a847f`. It contains 17 entries, including `source/package/plugin/aprx_reader.py`, `source/package/plugin/aprx_graph.py`, `arcgis_import/package_import.py`, `main.py`, `plugin.json`, and both Windows converter binaries. Manifest has the `verify-extracted-data` command with a folder picker and requests only `files`. All 12 Python source files compile. No ArcPy/Esri runtime is present. This is a test artifact, not a release.


### Batched verification command artifact — 2026-12-19

Unified code head `42a6c5d999b1d5707a2e708931e77c39391ef920` passed all platform jobs in CI run `50453347326`. Windows artifact `17295712420` contains 17 entries, including both APRX runtime modules, the graph adapter, and the folder/batch-offset verification command. Outer ZIP SHA-256 `fff0fed8da89763fc96a67c255ff9f4284d9db1dc80e40142eb00c3f1ed6ddf6`; inner `.rgplugin` SHA-256 `cd8b013ef75c779078fa5047d208a87219d5652ee8626f73f37200d356c80a8e`. All 12 packaged Python files compile. The command uses only the existing `files` permission and has no ArcPy/Esri runtime dependency. This is a test artifact, not a published release; no desktop install or live catalog validation has occurred.


### Duplicate-safe batched verification artifact — 2026-12-19

Unified code head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed Windows/Linux/macOS CI run `50453948232`. Windows artifact `17295628539` contains 17 entries and includes the APRX reader, graph analyzer, graph adapter, and batch-offset verification command. Outer ZIP SHA-256 `540a4de47e0a818839a6c409d330a514d2d78f6b58a3fb7849c90b35601288cb`; inner `.rgplugin` SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. All 12 packaged Python files compile. The command now reports batch-local counts, package-wide references separately, and ambiguous duplicate dataset names without guessing. This remains a test artifact; no desktop install or live data validation is claimed.


### Ambiguity-aware batched verifier artifact — 2026-12-19

Exact unified PR #5 head `e5eb62cc114fd285bc2288405438a8728e1a273e` passed Windows/Linux/macOS CI [50453948232](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50453948232). Each platform ran 13 helper tests and 24 unified plugin tests. Windows artifact `17295628539` was downloaded and inspected: outer ZIP SHA-256 `540a4de47e0a818839a6c409d330a514d2d78f6b58a3fb7849c90b35601288cb`; inner `.rgplugin` SHA-256 `b70635c2942dc8ed1712a295a190d45ed0aec357ffd8f1746df2242d7bf12489`. It contains 17 entries, including `aprx_reader.py`, `aprx_graph.py`, `arcgis_import/package_import.py`, `main.py`, `plugin.json`, and both Windows converter binaries. The manifest exposes the batch-offset verifier with only `files` permission. All 12 packaged Python files compile. The verifier reports duplicate dataset names as ambiguous and does not infer feature-dataset parents from bare names. This is an installable test build, not a published release; no desktop install or live data validation is claimed.


### Ordered APRX map/layer/table relationship graph provenance — 2026-12-19

The unified `source/package/plugin/aprx_graph.py` relationship resolver and `source/package/tests/test_aprx_graph.py` regression coverage are ported from the independently developed standalone importer PR #3. Source graph at standalone commit `107b0348cb6551d024c2d2c5ebed7104a3486227`; unified port commits `a0756e8b11d5529c6d43a87393d91124458727ba` (graph) and `b5e134fc3bc151b83a5cd180c9b7ff7828c95df4` (tests), followed by standalone-table pointer spelling correction in unified commit `a1d9b5146104ab3b5282e80ff3ddb8faf3d77d27`. The graph records ordered map-layer references, nested group/subtype hierarchy, parent relationships, map-owned standalone tables, and associated data-source indexes. Raw CIM objects and names remain internal and are excluded from aggregate sanitized summaries. The source implementation is adapted to the unified plugin's existing `aprx_reader.py` and adapter contracts; no ArcGIS Pro, ArcPy, Esri SDK, or license is introduced. That early graph-only run was superseded by the integrated adapter validation recorded below; do not use its status as current evidence.


### Nested map/layer/table graph source port — 2026-12-19

The unified graph module includes the standalone APRX relationship resolver for ordered map layers, nested group/subtype-group children, and map-owned standalone tables. Source standalone graph commit `e62338a6cd7eb084f8f94b773737ec7babf2a8fd`; unified graph/test port commits `a0756e8b11d5529c6d43a87393d91124458727ba` and `b5e134fc3bc151b83a5cd180c9b7ff7828c95df4`, with exact standalone-table property-path correction `a1d9b5146104ab3b5282e80ff3ddb8faf3d77d27`.

Unified exact head `ef5d179f9521dcab5500ecb3f079deba8d74024e` passed all platform jobs in `50454866672`. Windows artifact `17296630917`, outer SHA-256 `567157c35a72c95806b63fc349c64a9c85d1c9af9362908ef0b9f0c0d6397508`, inner `.rgplugin` SHA-256 `a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1`. Both APRX modules and graph code are packaged; 12 Python files compile. The later integrated adapter validation below confirms the aggregate relationship report. Native map/layer/table reconstruction remains the next task.


### Exact-head APRX relationship graph correction and artifact — 2026-12-19

The standalone APRX graph reader now resolves map standalone-table references by using the exact CIM property spelling present in the map object when matching the reference edge. This correction was ported to the unified plugin's `source/package/plugin/aprx_graph.py`. Standalone PR #3 exact head `e62338a6cd7eb084f8f94b773737ec7babf2a8fd` passed 37 tests and sanitized artifact `17296625445` verified 14/14 map standalone-table references and 72/72 map-layer references in fixture 2; all privacy flags were false for sensitive detail fields.

Unified PR #5 exact head `ef5d179f9521dcab5500ecb3f079deba8d74024e` passed Windows/Linux/macOS [CI 50454866672](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50454866672), with 13 helper tests and 24 unified tests per platform. Windows artifact `17296630917`: outer ZIP SHA-256 `567157c35a72c95806b63fc349c64a9c85d1c9af9362908ef0b9f0c0d6397508`; inner `.rgplugin` SHA-256 `a4199d8112c845486d41aa4767edacc476c2d4ecfe9acd6b3d1d9461db98ebf1`. The 17-entry plugin includes both APRX modules, the adapter, Windows converter binaries, and the batched/ambiguity-aware verifier. All 12 Python files compile. This is a test artifact, not a published release; no desktop installation or live catalog validation has occurred.


### Aggregate map/layer/table report integration — 2026-12-19

The unified graph source at source/package/plugin/aprx_graph.py is synchronized with standalone importer PR #3 source head e62338a6cd7eb084f8f94b773737ec7babf2a8fd. Unified graph source commit: 163442124921c3fdf282d1d9b3d1bd36a19b70c6. The adapter aggregation in arcgis_import/package_import.py (commit 00247c4ef5b5526ff615065ad9572fd582cf9659) now exposes total map-layer reference counts, top-level/nested counts, reachability, resolved/unresolved status counts, and map-owned standalone-table counts/statuses in Inspect/Extract reports. The package adapter marks inspection partial when map-layer or table references are unresolved. Regression coverage was added to tests/test_main.py (commit 4254d297cfe9a11ad614e7e5129122da17edf733) for nested group membership, map-owned standalone tables, aggregate counts, and privacy.

Code head 4254d297cfe9a11ad614e7e5129122da17edf733 passed Windows, Linux and macOS in push CI run 50455195467. Each platform ran 13 helper-protocol tests and 25 unified plugin tests. Windows artifact 17296348265 was downloaded and inspected: outer ZIP SHA-256 471d1a813fab2c9210f5f93580a10864d60baa8b9d6e30fbfafd1b4d277ef67a; inner .rgplugin SHA-256 b47941817bb73bca3da6b3c3ef31f39e01916e6263fdedc8d04228e3254809aa. The package contains 17 entries, both APRX modules, the aggregate package adapter, batched/ambiguity-aware verifier, and Windows converter binaries; all packaged Python files compile. This is a test artifact only; no RustGIS desktop installation, live native catalog read, map reconstruction, or conversion fidelity is claimed.

## Unified adapter and archive-preflight deltas — 2026-12-19

The pinned preserved package-importer source revision remains unchanged. The unified integration adds adapter-specific selective APRX inspection in `arcgis_import/package_import.py`: it uses the pinned source's inventory/preflight/member-read helpers to materialize embedded APRX files and empty FileGDB workspace-root placeholders, rather than invoking full package extraction for Inspect. The original source repositories remain preserved and unchanged.

The vendored snapshot `source/package/plugin/main.py` has one documented local security hardening delta: `_preflight_members` rejects symlink/junction directory entries and special members before the directory-entry skip path. `source/package/tests/test_package.py` contains synthetic regression coverage for nested FileGDB member extraction and directory-link rejection. Unified adapter tests exercise selective APRX inspection and discover private fixture files without embedding their names in public source.

These changes do not introduce ArcGIS Pro, ArcPy, or an Esri runtime dependency. They do not establish full Extract acceptance or FileGDB dataset verification.


### Native APRX reconstruction design (2026-12-19)

Added `NATIVE_APRX_RECONSTRUCTION_DESIGN.md` as a design artifact based on the published RustGIS v0.11.0 command/API audit recorded in the suite's `NATIVE_CAPABILITY_AUDIT.md`. This document does not import or vendor new runtime code and does not alter the pinned APRX reader/graph source revisions. Runtime host mutations remain disabled pending pure-plan, fake-host lifecycle, fault-injection, and desktop acceptance gates.
