# ArcGIS Import implementation status

**Date:** 2026-12-18  
**Target RustGIS:** 0.11.0  
**Status:** Unified plugin skeleton created. Cross-platform helper and source-module tests pass. PR #4's Windows/Linux/macOS CI and platform packaging passed; a Windows `.rgplugin` test artifact was verified. Ready for user installation testing, but not a published release.


## RustGIS native package compatibility note (2026-12-18)

The published target remains RustGIS v0.11.0. Upstream main now has native desktop ArcGIS package Add Data support (safe 7-Zip unpacking plus contained dataset addition), but this feature is not present in v0.11.0. The current plugin's own PPKX inspection/extraction path remains necessary for the target baseline. Future compatibility work must reuse native package unpack/data-add when it appears in a published supported release, while continuing to handle APRX project interpretation, styles, layouts, toolboxes, external references, and reconstruction separately. Source audit only; no newer RustGIS build has been installed or tested.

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
- .ppkx: inspect and safely extract original resources. Project reconstruction and automatic conversion of every contained resource are not implemented yet.
- .gdb and .shp: use RustGIS native readers; no duplicate importer is included.
- .lyr, .lyrx, .mxd, and .aprx: remain in the approved suite scope but are not implemented by the current skeleton.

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
- .aprx, .mxd, .lyr, and .lyrx migration.

The standalone style, layout, and package importer repositories remain unchanged as source histories. Keep the existing installed plugins until the unified package passes Windows installation and real-world conversion acceptance tests.


## Windows CI test artifact (2026-12-18)

- Source PR: [#4](https://github.com/kraroed/rustgis-arcgis-import/pull/4), head `fef882baa0adb62f48a5a0f754da63fbb0b348b6`.
- CI: [run 50239657442](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50239657442); Windows, Linux, and macOS jobs passed, including helper protocol, preserved package importer, unified plugin tests, and platform packaging.
- Windows artifact: `arcgis-import-windows`, artifact ID `17201098438`; inner package `arcgis-import-windows.rgplugin` (1,635,063 bytes).
- SHA-256: `bbdc535d7bda3b13fb5ca6ffe207977a585b851b009a8bce596c2394ce102ad3`.
- Package verification: ZIP integrity passed; manifest parses and declares plugin `arcgis-import` 0.1.0, RustGIS minimum 0.11.0, Python 3.12, and the Windows style/layout helper binaries.
- **Not yet verified:** installation in RustGIS, inspection/extraction of either private real-world PPKX fixture, project reconstruction, or visual/output fidelity. This is a CI test build, not a published release.
