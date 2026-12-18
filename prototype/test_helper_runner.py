from __future__ import annotations
import os
import tempfile
import unittest
from pathlib import Path
import helper_runner
from helper_runner import HelperError, invoke_helper


class HelperRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bin = self.root / "helper"
        self.bin.write_text(
            "#!/usr/bin/env python3\nimport json,sys\n"
            "request=json.loads(sys.stdin.readline())\n"
            "print(json.dumps({'ok': {'accepted': request['id'] == 'import-arcgis-style'}}))\n",
            encoding="utf-8")
        self.bin.chmod(0o755)

    def tearDown(self):
        self.temp.cleanup()

    def request(self):
        return {"abi": 1, "kind": "tool", "id": "import-arcgis-style", "params": {}}

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_forwards_request_and_unwraps_success(self):
        self.assertEqual(invoke_helper(self.root, self.bin.name, self.request(),
                         expected_tool_id="import-arcgis-style"), {"accepted": True})

    def test_rejects_wrong_tool_id_before_launch(self):
        request = self.request()
        request["id"] = "unexpected"
        with self.assertRaisesRegex(HelperError, "does not match"):
            invoke_helper(self.root, self.bin.name, request,
                          expected_tool_id="import-arcgis-style")

    def test_rejects_path_escape(self):
        with self.assertRaises(HelperError):
            invoke_helper(self.root, "../outside", self.request(),
                          expected_tool_id="import-arcgis-style")

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_rejects_malformed_response(self):
        self.bin.write_text("#!/usr/bin/env python3\nprint('not-json')\n", encoding="utf-8")
        self.bin.chmod(0o755)
        with self.assertRaisesRegex(HelperError, "malformed JSON"):
            invoke_helper(self.root, self.bin.name, self.request(),
                          expected_tool_id="import-arcgis-style")


    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_rejects_oversized_streaming_response(self):
        self.bin.write_text(
            "#!/usr/bin/env python3\\nimport sys\\nsys.stdin.readline()\\nprint('x' * 100)\\n",
            encoding="utf-8",
        )
        self.bin.chmod(0o755)
        previous = helper_runner.MAX_RESPONSE_BYTES
        try:
            helper_runner.MAX_RESPONSE_BYTES = 32
            with self.assertRaisesRegex(HelperError, "32 MiB safety limit"):
                invoke_helper(self.root, self.bin.name, self.request(),
                              expected_tool_id="import-arcgis-style")
        finally:
            helper_runner.MAX_RESPONSE_BYTES = previous

    @unittest.skipIf(os.name == "nt", "POSIX executable fixture")
    def test_rejects_error_response(self):
        self.bin.write_text("#!/usr/bin/env python3\nprint('{\"error\":\"bad input\"}')\n", encoding="utf-8")
        self.bin.chmod(0o755)
        with self.assertRaisesRegex(HelperError, "bad input"):
            invoke_helper(self.root, self.bin.name, self.request(),
                          expected_tool_id="import-arcgis-style")


if __name__ == "__main__":
    unittest.main()
