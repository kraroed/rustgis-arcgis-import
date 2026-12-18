# RustGIS ArcGIS Import

**Status: M1 foundation prototype — not yet installable.**

ArcGIS Import is the unified RustGIS plugin planned to bring supported ArcGIS
data, styles, layouts, projects, and project packages into native RustGIS
workflows through one plugin and one **ArcGIS Import** tab.

This repository is the implementation home. The interoperability-suite
repository remains the project governance and scope reference:

https://github.com/kraroed/rustgis-arcgis-interoperability-suite

## Approved workflows

- **Projects & Data:** ArcGIS Project Package (.ppkx), with inspection,
  dependency inventory, safe extraction, and later conversion of supported
  contained resources.
- **Layouts:** ArcGIS Layout (.pagx), plus supported layouts from project files.
- **Styles & Symbols:** ArcGIS Style Library (.stylx).
- **Conversion Utilities:** reports, warnings, validation, and import history.

Other approved formats (.gdb, .shp, .lyr, .lyrx, .mxd, and .aprx) remain in
the suite-wide scope and will be implemented only after the native RustGIS
capability audit establishes what is actually missing.

## Engineering approach

- Preserve the existing converter repositories as implementation history and
  regression references.
- Consolidate their working code; do not rewrite working conversion logic.
- Reuse RustGIS native readers and writers instead of duplicating them.
- Keep .ppkx as a dedicated package-aware workflow.
- Report unsupported and approximated content explicitly; never imply that
  extraction alone is a successful project conversion.
- Do not modify or fork RustGIS itself.

## Current development gate

The first prototype validates the process boundary between a Python host and
the existing Rust style/layout helpers. Cross-platform CI builds those helpers
from the preserved source repositories and exercises their real ABI 1
request/response behavior.

The plugin manifest and installable package are intentionally withheld until
the actual-binary protocol tests and process-lifecycle/cancellation checks pass.

See [PROTOTYPE_STATUS.md](PROTOTYPE_STATUS.md) for evidence and remaining
gates. See [prototype/README.md](prototype/README.md) for running the harness.

## Source repositories

- Style: https://github.com/kraroed/rustgis-arcgis-style-importer
- Layout: https://github.com/kraroed/rustgis-arcgis-layout-importer
- Project packages: https://github.com/kraroed/rustgis-arcgis-project-importer

This is a process plugin for the RustGIS desktop application and command line.
RustGIS process plugins are not sandboxed and do not run in the web app.
