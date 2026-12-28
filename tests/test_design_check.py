"""Independent of the optional media packages, apart from the opt-in final test."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import design_runtime as runtime
import design_check as checks


class DesignCheckTest(unittest.TestCase):
    def test_no_inputs_or_external_files(self):
        for ref in ["https://example.org/a.mp4", "//host/share/x.mp4", r"\\host\share\x.mp4", __file__]:
            with self.subTest(ref=ref):
                with self.assertRaises(ValueError):
                    checks.local_file(ref, {".mp4"})

    def test_caption_indices(self):
        seq = [SimpleNamespace(start=a, end=b, plaintext=c) for a,b,c in [
            (0,1000,"A"), (900,1200,"B"), (1250,1260," "), (1225,1225,"D")]]
        self.assertEqual(checks.subtitle_stats(seq), {
            "cues":4, "invalid":[4], "check_overlaps":[2,4], "check_order":[4], "empty":[3]})

    def test_reject_unrelated_input(self):
        with patch.object(sys, "argv", ["check","--self-test","--timeline","x.otio"]):
            with patch("sys.stderr"), self.assertRaises(SystemExit):
                checks.main()

    def test_no_install_on_probe(self):
        with patch.object(sys, "argv", ["check","--self-test"]), patch.object(runtime, "install") as inst:
            with patch.object(runtime, "python_path",return_value=Path("not-found/python")), patch("sys.stderr"):
                self.assertEqual(runtime.main(),1)
            inst.assert_not_called()

    def test_install_keeps_existing_directory(self):
        with patch.object(runtime, "python_path", return_value=Path(__file__).resolve()):
            with patch.object(runtime.subprocess, "run") as run, self.assertRaises(FileExistsError):
                runtime.install()
            run.assert_not_called()

    def test_fixed_input(self):
        args = runtime.command("--self-test", local_root=Path("tmp"))
        self.assertIn("-I",args)
        self.assertEqual(args[-1],"--self-test")
        self.assertEqual(args[0],str(runtime.python_path("tmp")))

    @unittest.skipUnless(importlib.util.find_spec("opentimelineio"),"optional check environment")
    def test_roundtrip(self):
        self.assertIn("opentimelineio",checks.self_test())
        for sections in [[(1, 3)], [(0, 0)], [(0, 3), (4, 7)]]:
            with self.assertRaises(ValueError):
                checks.timeline_for(sections,24)


if __name__ == "__main__":
    unittest.main()
