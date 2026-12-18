# RustGIS ArcGIS Import

**Status: unified plugin skeleton created; platform package validation in progress. Not yet approved for installation in RustGIS.**

ArcGIS Import is the unified RustGIS process plugin for supported ArcGIS data,
styles, layouts, projects, and project packages. Its user-facing design is one
plugin and one **ArcGIS Import** tab.

This repository is the implementation home. The interoperability-suite
repository remains the project governance and scope reference:

https://github.com/kraroed/rustgis-arcgis-interoperability-suite

## Current workflows

- **Projects & Data**
  - Inspect ArcGIS Pro .ppkx package contents and dependencies.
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
  - Preserve supported point, line, polygon and picture-marker content, with
    warnings for approximations or skipped CIM properties.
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
- Do not modify or fork RustGIS itself.

## Validation status

The existing style and layout Rust converters build and pass their tests on
Windows, macOS, and Linux. CI also exercises successful synthetic .stylx and
.pagx conversions, inspects the native output files, tests the .ppkx
inventory/path-safety code, and simulates helper/host process-tree termination.
Those tests passed across all three platforms.

The unified manifest, Python dispatcher, shared report/validation modules,
platform helper staging, and .rgplugin packaging are now in place. CI is
currently validating the integrated plugin skeleton and producing one
platform-specific .rgplugin artifact per runner.

**Do not remove the existing standalone importers or install this skeleton yet.**
The next acceptance step is a clean CI/package result followed by installation
and real-world conversion testing inside RustGIS on Windows.

See PROTOTYPE_STATUS.md for detailed evidence and remaining gates. See
SOURCE_PROVENANCE.md for pinned source revisions.

## Preserved source repositories

- Style: https://github.com/kraroed/rustgis-arcgis-style-importer
- Layout: https://github.com/kraroed/rustgis-arcgis-layout-importer
- Project packages: https://github.com/kraroed/rustgis-arcgis-project-importer

This is a process plugin for the RustGIS desktop application and command line.
RustGIS process plugins are not sandboxed and do not run in the web app.
