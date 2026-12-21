"""Apply names re-exports every definition already in the folder, so none keeps the names of an older export."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ocm"))
import export_defs  # noqa: E402


class ExistingVersions(unittest.TestCase):
    def test_definitions_in_the_folder_are_picked_again(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("CAFD_00006DF0_026_004_002.xml", "CAFD_000043af_016_020_000.xml", "FP_G020.xml",
                      "CAFD_00006DF0.xml", "CAFD_00006DF0_026_004_002.xml.bak", "notes.txt"):
                open(os.path.join(d, n), "w").close()
            self.assertEqual(export_defs.existing_versions(d),
                             {("00006DF0", "026_004_002"), ("000043AF", "016_020_000")})

    def test_missing_folder(self):
        self.assertEqual(export_defs.existing_versions(os.path.join(tempfile.gettempdir(), "ocm-no-such-dir")), set())


if __name__ == "__main__":
    unittest.main()
