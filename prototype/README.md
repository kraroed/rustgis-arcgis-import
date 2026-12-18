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

CI now runs the adapter against both actual Rust converter binaries on
Windows, macOS, and Linux. The current real-binary cases deliberately use
missing input paths, so they verify request/response framing and structured
errors—not successful output generation. Before the unified plugin skeleton
is considered ready, add successful conversions with native output-file
validation, then test Windows cancellation and child-process cleanup in
RustGIS. Note that the current response-size check happens after stdout has
been captured; it is not a strict memory bound.
