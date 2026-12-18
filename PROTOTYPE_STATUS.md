# Prototype status

**Date:** 2026-12-18  
**Target RustGIS:** 0.11.0  
**Status:** Cross-platform actual-binary protocol CI passed; successful-output validation and host lifecycle testing remain open.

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
- Request size is checked before launch; response size is checked after subprocess output capture (not a strict memory bound).
- Separate stdout/stderr capture.
- Bounded execution timeout.
- Strict one-line JSON response validation.
- Structured helper error propagation.

## Verified in CI

- GitHub Actions run [50211210930](https://github.com/kraroed/rustgis-arcgis-import/actions/runs/50211210930) passed on Ubuntu 24.04, Windows, and macOS.
- Both Rust converters built and their Rust test suites passed on all three runners.
- Python fixture tests and tests invoking the actual converter binaries passed on all three runners.
- Actual-binary tests currently send deliberately missing input paths and verify structured error/protocol handling; they do not yet verify successful conversion output.

## Not yet demonstrated

- Successful style and layout conversions through the adapter with native output-file validation.
- Windows child-process cleanup when RustGIS cancels or terminates the host.
- Strictly bounded response capture (the current response-size check occurs after `subprocess.run` has captured stdout).
- Cross-platform helper packaging and `.rgplugin` assembly.
- RustGIS installation or in-app conversion.

No plugin skeleton or converter consolidation is claimed complete. The source repositories remain unchanged.
