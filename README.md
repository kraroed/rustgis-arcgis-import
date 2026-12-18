# RustGIS ArcGIS Import

**Status: unified plugin prototype installed in RustGIS 0.11.0 for initial UI validation; not release-approved.**

ArcGIS Import is the unified RustGIS process plugin for supported ArcGIS data,
styles, layouts, projects, and project packages. Its user-facing design is one
plugin and one **ArcGIS Import** tab.

This repository is the implementation home. The interoperability-suite
repository remains the project governance and scope reference:

https://github.com/kraroed/rustgis-arcgis-interoperability-suite

## Current workflows

- **Projects & Data**
  - Inventory .ppkx package contents and classify known resource types.
  - Identify project-definition files and candidate geodatabase locations.
  - Safely extract original package resources to an empty destination folder.
  - Full dependency mapping, project reconstruction, and automatic conversion
    of all contained resources are not yet implemented; extraction is not
    represented as a completed project import.
  - See [PPKX_IMPORT_STRATEGY.md](PPKX_IMPORT_STRATEGY.md) for the staged plan,
    package compatibility variants, dependency classification, and acceptance fixtures.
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
- Keep .ppkx as a dedicated package-aware workflow.
- Report unsupported and approximated content explicitly; never imply that
  extraction alone is a successful project conversion.
- Refuse destructive output overwrite and require an empty extraction folder.
- Do not modify RustGIS for convenience. The only approved core change is the
  narrow saved-style symbol-layer capability in the existing fork, tracked in
  https://github.com/opengeos/RustGIS/pull/4910.

## Validation status

The existing style and layout Rust converters build and pass their tests on
Windows, macOS, and Linux. CI also exercises successful synthetic .stylx and
.pagx conversions, inspects the native output files, tests the .ppkx
inventory/path-safety code, and simulates helper/host process-tree termination.
Those tests passed across all three platforms.

The unified manifest, Python dispatcher, shared report/validation modules,
platform helper staging, and platform-specific .rgplugin packages are in
place. The unified plugin has been installed in RustGIS 0.11.0; the single ArcGIS
Import tab and its four groups are visible. The first real-world Watercolor
conversion completed successfully: 87 items were written to
Watercolor.rgisstyle.

PPKX archive-collision hardening is in draft
[ArcGIS Import PR #1](https://github.com/kraroed/rustgis-arcgis-import/pull/1).
Its Windows, macOS, and Linux CI passed in
[run 50223011538](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50223011538).
The PR remains draft pending review and representative real-world .ppkx
extraction acceptance.

## Known style-fidelity blocker

The Watercolor test confirms that point symbols render correctly, but line
symbols appear as solid strokes and polygon symbols lose their picture elements
and show a thick outline. RustGIS 0.11.0's saved StyleItem model does not retain
stacked fill_layers, line_strokes, stroke_levels, or
fill_outline_level through a style-library round trip.

- The narrowly scoped RustGIS core fix is in draft
  [PR #4910](https://github.com/opengeos/RustGIS/pull/4910), based on current
  upstream. Its fork-originated CI is awaiting maintainer approval
  (action_required); the updated-head Rust test jobs have not run.
- The companion converter fix is in draft
  [Style Importer PR #2](https://github.com/kraroed/rustgis-arcgis-style-importer/pull/2).
  It adds polygon picture strokes and required .rgisstyle capability headers.
  The clean-base PR run
  [50220467183](https://github.com/kraroed/rustgis-arcgis-style-importer/actions/runs/50220467183)
  passed all platforms.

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
