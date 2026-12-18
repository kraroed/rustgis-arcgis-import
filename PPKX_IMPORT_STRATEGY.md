# PPKX Import Strategy

## Purpose

Define how the unified ArcGIS Import plugin should move from safe .ppkx inspection/extraction toward a faithful RustGIS project import. This is an implementation plan within the approved project scope, not a claim that project reconstruction or complete dependency mapping is already implemented.

## Verified package behavior

Esri documents a project package as containing the project file, referenced data, item connections, toolboxes, geoprocessing history, and attachments. A package can contain two .aprx project files: one compatible with ArcGIS Pro 3.x and one with 2.x. ArcGIS Pro selects the compatible project file when the package is opened.

A package's portability depends on how it was created. Local data is consolidated into the package. For internal sharing, enterprise geodatabase data, feature services, and UNC-path data may remain references instead of being copied. A package can therefore contain external dependencies that are not present in the archive.

Sources:

- Esri: Project package terminology — https://doc.esri.com/en/arcgis-pro/latest/help/projects/terminology-for-working-with-projects.html
- Esri: Package Project — https://doc.esri.com/en/arcgis-pro/latest/tool-reference/data-management/package-project.html
- Esri: Share a project package — https://doc.esri.com/en/arcgis-pro/latest/help/sharing/overview/project-package.html
- Esri: A guide to ArcGIS Pro project packages — https://www.esri.com/arcgis-blog/products/arcgis-pro/sharing-collaboration/project-packages-ppkx-files

## Import stages

### Stage 1 — Safe inventory and extraction

- Validate every archive path and member before extraction.
- Inventory project definitions, maps, layer files, styles, raster/vector data, geodatabases, toolboxes, tabular resources, and other attachments.
- Report actual .gdb root folders, not their internal subfolders.
- Preserve every original package resource; never silently discard an unsupported item.
- Extract only to a new or empty destination and retain a machine-readable report.

The current implementation covers archive preflight and extraction. The resource-group inventory improvement is in draft PR #1 and requires its own cross-platform CI and real-package acceptance.

### Stage 2 — Project variant and dependency inventory

- Recognize multiple .aprx files as compatibility variants when the package contains them; do not treat them as separate user projects.
- Record each candidate project's archive path and version-folder context.
- Inspect project definitions using a validated parser or supported API. Do not assume undocumented internal structures or silently fall back to incomplete parsing.
- Extract references to datasets, databases, folders, services, styles, toolboxes, and other project resources where the parser can establish them.
- Match references against resources packaged in the archive.
- Classify each dependency as packaged, external, unresolved, or unsupported.
- Distinguish a missing resource from an intentionally external connection.
- Never export credentials or sensitive connection secrets into reports.

This stage is not implemented yet. Its acceptance fixtures must include packages with multiple .aprx compatibility copies and both internal and externally referenced data.

### Stage 3 — Resource conversion

Route supported resources through the existing suite modules rather than creating duplicate converters:

- .stylx through the ArcGIS Style Converter.
- .pagx through the ArcGIS Layout Converter.
- .gdb and .shp through RustGIS native readers where appropriate.
- Other supported data through audited native RustGIS readers or dedicated converters.

Every conversion must report preserved, approximated, skipped, and failed content. Keep original extracted resources available for unsupported content and recovery.

### Stage 4 — RustGIS project reconstruction

Only assemble a native RustGIS project after the project model, layer/source mapping, layout support, style fidelity, map state, coordinate systems, and project-level metadata have been audited and tested.

The final report must distinguish resource extraction, successful individual resource conversions, dependency resolution, project reconstruction, and fidelity limitations requiring user review.

A successful extraction is not a successful project import.

## Required acceptance fixtures

At minimum, test:

1. A package with both 2.x- and 3.x-compatible .aprx variants.
2. A package with local file geodatabases and raster/vector resources.
3. An internal package retaining enterprise/UNC/service references.
4. An externally shared package with consolidated data.
5. Attachments and uncommon/unsupported resource types.
6. Duplicate/colliding archive paths and extraction failures.

For each real-world fixture, record source package, RustGIS version, plugin commit, operating system, inventory, extraction result, converted resources, dependency status, and user-visible warnings.

## Current boundary

The current unified plugin can inspect package entries and safely extract original resources. It does not yet inspect all project-level dependency references or reconstruct .aprx projects. Keep the workflow labels and reports explicit about that boundary until the later stages pass their own acceptance gates.
