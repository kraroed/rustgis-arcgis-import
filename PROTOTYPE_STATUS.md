# Prototype status

**Date:** 2026-12-17  
**Target RustGIS:** 0.11.0  
**Status:** Initial protocol harness committed; actual-binary integration pending.

## Confirmed from source

- Both Rust converters use RustGIS process-plugin ABI 1 JSON-line framing.
- Both accept one tool request per process invocation.
- Style tool id: import-arcgis-style.
- Layout tool id: import-arcgis-layout.
- Both return a final ok object or error object.
- Neither inspected converter dispatch currently performs RustGIS host calls or emits progress events.
- The package importer is a Python process plugin and uses the standard-library-only Python SDK.

## Harness implementation

- Plugin-local executable path confinement.
- Request ABI, kind, and tool-id validation.
- Request/response size bounds.
- Separate stdout/stderr capture.
- Bounded execution timeout.
- Strict one-line JSON response validation.
- Structured helper error propagation.

## Not yet demonstrated

- Tests against the actual Rust converter binaries.
- Validation of generated native style and layout files.
- Windows child-process cleanup when RustGIS cancels or terminates the host.
- Cross-platform helper packaging and .rgplugin assembly.
- Python test execution/CI result.
- RustGIS installation or in-app conversion.

No plugin skeleton or converter consolidation is claimed complete. The source repositories remain unchanged.
