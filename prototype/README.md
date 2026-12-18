# Rust helper forwarding prototype

This isolated prototype tests the protocol boundary between the planned Python
ArcGIS Import host and the existing Rust style/layout converter executables.

The current Rust helpers read one ABI 1 JSON request line, accept their existing
tool ids, and return one JSON line containing either an ok object or an error.
They do not issue RustGIS host calls or progress messages.

The harness validates tool identity, plugin-local executable paths, a 16 MiB
request cap, a 32 MiB streamed response cap, separate bounded stderr capture,
process timeout, exit status, and strict response parsing. It deliberately
does not yet copy converter source or register a plugin manifest.

Run on a machine with Python 3.12:

    python -m unittest discover -s prototype -p "test_*.py" -v

## Remaining gate

CI runs the adapter against both actual Rust converter binaries on Windows,
macOS, and Linux. It creates valid synthetic `.stylx` and `.pagx` fixtures,
checks successful native output files and their contents, and verifies
structured errors for missing inputs. The cross-platform run passed. The
remaining lifecycle gate is to prove Windows child-process cleanup when
RustGIS cancels or terminates the Python host; the current `taskkill /T`
fallback is best-effort and is not yet an in-app cancellation test.
