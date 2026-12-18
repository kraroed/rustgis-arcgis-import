# Source provenance

The unified plugin consumes the following preserved source repositories.
These are the exact default-branch heads used when the initial cross-platform
helper-protocol CI workflow was added on 2026-12-17.

| Module | Repository | Source revision |
|---|---|---|
| ArcGIS Style Converter | https://github.com/kraroed/rustgis-arcgis-style-importer | 4532decc4a4f0e76c5500a4b4c1fb0cd70273645 |
| ArcGIS Layout Converter | https://github.com/kraroed/rustgis-arcgis-layout-importer | b4e189294d6e3e7b4fa984918f0b06224c9264e9 |
| ArcGIS Project Package Importer | https://github.com/kraroed/rustgis-arcgis-project-importer | ce4e9ccb4dafee4f9427a33eee3e4d08eb556e31 |

These are immutable revisions. The cross-platform CI workflow checks out these
exact commits, builds and tests the style/layout helpers, and runs the package
importer's Python tests and manifest validation. These revisions are not claims
that the code has been copied or consolidated. Update this file whenever an
imported source revision is intentionally changed.

The original repositories are not modified by this project.
