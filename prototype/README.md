# Rust helper forwarding prototype

This isolated prototype tests the protocol boundary between the planned Python
ArcGIS Import host and the existing Rust style/layout converter executables.

The current Rust helpers read one ABI 1 JSON request line, accept their existing
tool ids, and return one JSON line containing either an ok object or an error.
They do not issue RustGIS host calls or progress messages.

The harness validates tool identity, plugin-local executable paths, bounded
request/response sizes, process timeout, exit status, and strict response
parsing. It deliberately does not yet copy converter source or register a
plugin manifest.

Run on a machine with Python 3.12:

    python -m unittest discover -s prototype -p "test_*.py" -v

## Remaining gate

The tests use a small executable fixture, not the actual Rust converter
binaries. Before the unified plugin skeleton is considered ready, run the
same adapter against the actual Windows style and layout binaries, validate
their output files, and test cancellation and child-process cleanup in RustGIS.
