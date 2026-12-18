import json
import tempfile
import unittest
from pathlib import Path

from arcgis_import.validation import (
    require_empty_destination,
    require_new_output_file,
    require_source_file,
    validate_native_layout,
    validate_native_style,
)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_source_requires_expected_extension_and_existing_file(self):
        source = self.root / "library.stylx"
        source.write_bytes(b"fixture")
        self.assertEqual(require_source_file(source, ".stylx"), source.resolve())
        with self.assertRaisesRegex(ValueError, "Choose a .pagx"):
            require_source_file(source, ".pagx")

    def test_output_refuses_overwrite(self):
        output = self.root / "style.rgisstyle"
        self.assertEqual(require_new_output_file(output, ".rgisstyle"), output.resolve())
        output.write_text("existing", encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "never overwritten"):
            require_new_output_file(output, ".rgisstyle")

    def test_package_destination_must_be_empty(self):
        destination = self.root / "extract"
        self.assertEqual(require_empty_destination(destination), destination.resolve())
        (destination / "existing.txt").write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(FileExistsError, "not empty"):
            require_empty_destination(destination)

    def test_native_style_accepts_array_and_capability_envelope(self):
        array_path = self.root / "array.rgisstyle"
        array_path.write_text(json.dumps([{"name": "Point", "geometry": "Point"}]), encoding="utf-8")
        self.assertEqual(validate_native_style(array_path), 1)

        envelope_path = self.root / "envelope.rgisstyle"
        envelope_path.write_text(json.dumps({"format": 2, "styles": [{"name": "Marker"}]}), encoding="utf-8")
        self.assertEqual(validate_native_style(envelope_path), 1)

    def test_native_layout_checks_elements(self):
        path = self.root / "layout.rgislayout"
        path.write_text(json.dumps({"name": "Layout", "elements": [{"kind": {"Text": {}}}]}), encoding="utf-8")
        self.assertEqual(validate_native_layout(path), 1)


if __name__ == "__main__":
    unittest.main()
