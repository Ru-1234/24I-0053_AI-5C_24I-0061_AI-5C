"""End-to-end: the command line on the fixture, and on real workbooks if they are present.

tests/data/ holds our Iteration 1 one-case workbooks (validator/tests/valid_10-*.xlsx): tier S,
tier M and the trap cases. Every workbook found there must load with zero issues.
"""
import contextlib
import glob
import io
import os
import tempfile
import unittest

from src.main import main
from src.loader import load
from src.validation import validate_dataset
from tests import fixtures as fx

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(argv))
    return code, out.getvalue()


class CliTest(unittest.TestCase):
    def test_check_and_record_on_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = fx.write_csv_folder(os.path.join(tmp, "m"))
            log = os.path.join(tmp, "log.txt")
            code, out = run("check", "--data", d, "--log", log)
            self.assertEqual(code, 0, out)
            self.assertIn("Usable for module A: 2/2", out)
            self.assertTrue(os.path.exists(log))
            code, out = run("record-version", "--data", d, "--version", "test", "--out",
                            os.path.join(tmp, "V.txt"))
            self.assertEqual(code, 0, out)

    def test_missing_folder_gives_error_code(self):
        code, out = run("check", "--data", "/no/such/folder", "--log", "")
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)


REAL = sorted(glob.glob(os.path.join(ROOT, "tests", "data", "*.xlsx")))


@unittest.skipUnless(REAL, "no real .xlsx in tests/data/")
class RealWorkbookTest(unittest.TestCase):
    def test_real_workbooks_load_clean(self):
        for path in REAL:
            if os.path.basename(path).startswith("broken_"):
                continue
            ds = validate_dataset(load(path))
            self.assertGreater(len(ds), 0, path)
            for c in ds:
                self.assertEqual(c.issues, [], f"{path}: {[str(i) for i in c.issues][:3]}")


if __name__ == "__main__":
    unittest.main()


MASTER = os.path.join(ROOT, "data", "master")


@unittest.skipUnless(os.path.exists(os.path.join(MASTER, "cases.csv")), "master dataset not in data/master/")
class MasterReleaseTest(unittest.TestCase):
    """master_release_v1: checksums match, every case passes validation, seed-10 samples are stable."""

    def test_full_check_is_clean(self):
        code, out = run("check", "--data", MASTER, "--log", "")
        self.assertEqual(code, 0, out)
        self.assertIn("CHECKSUM OK", out)
        self.assertIn("Issues: 0", out)

    def test_seed_10_sample_of_tier_x(self):
        from src.loader import load_index, sample_ids
        ids = sample_ids(load_index(MASTER), "X", 5)
        self.assertEqual(ids, ["1-49", "3-48", "6-47", "8-46", "9-49"])
