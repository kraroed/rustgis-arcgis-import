# Source provenance

The unified plugin consumes the following preserved source repositories.
These are the exact default-branch heads used when the initial cross-platform
helper-protocol CI workflow was added on 2026-12-17.

| Module | Repository | Source revision |
|---|---|---|
| ArcGIS Style Converter | https://github.com/kraroed/rustgis-arcgis-style-importer | 4532decc4a4f0e76c5500a4b4c1fb0cd70273645 |
| ArcGIS Layout Converter | https://github.com/kraroed/rustgis-arcgis-layout-importer | b4e189294d6e3e7b4fa984918f0b06224c9264e9 |
| ArcGIS Project Package Importer | https://github.com/kraroed/rustgis-arcgis-project-importer | ce4e9ccb4dafee4f9427a33eee3e4d08eb556e31 |
| License-free APRX CIM reader | https://github.com/kraroed/rustgis-arcgis-project-importer | a23824630cb637b79552f0dbcec44060e7119c24 (standalone importer PR #2 exact tested head) |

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
