"""Module A end to end: the `load` command, and the master dataset (tier-S claims, trap 47).

The master tests run only when data/master/cases.csv exists (the CSVs are not in the repository).
"""
import contextlib
import io
import os
import tempfile
import unittest

from src.loader import load, load_index, sample_ids
from src.main import main
from src.modules.inventory import plan_load, check_load
from src.validation import validate_case
from tests import fixtures as fx

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))
A_SHEETS = ("cases", "crates", "claims")


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class LoadCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_one_case(self):
        code, out, _ = run_cli(["load", "--case", "10-03", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0)
        self.assertIn("dp: value 130, weight 10/12", out)
        self.assertIn("greedy: value 130", out)
        self.assertEqual(out.count("check: OK"), 2)

    def test_load_with_day_values(self):
        # day 5: medicine (category 2, crate 2) x3 -> crate 2 is worth 120; best is still crates 2 + 3
        code, out, _ = run_cli(["load", "--case", "10-03", "--day", "5", "--data",
                                fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0)
        self.assertIn("dp: value 210", out)

    def test_claims_command(self):
        t = fx.tables()
        t["claims"][fx.find_row(t, "claims", "10-03", 120)][1] = 130  # true optimum of the fixture case
        code, out, _ = run_cli(["load", "--claims", "--data", fx.write_csv_folder(self.dir, t)])
        self.assertEqual(code, 0, out)
        self.assertIn("1/1 match", out)

    def test_claims_command_reports_a_mismatch(self):
        t = fx.tables()
        t["claims"][fx.find_row(t, "claims", "10-03", 120)][1] = 999
        code, out, _ = run_cli(["load", "--claims", "--data", fx.write_csv_folder(self.dir, t)])
        self.assertEqual(code, 3)
        self.assertIn("10-03: DP 130, claim 999", out)

    def test_unknown_case_is_an_error_not_a_crash(self):
        code, _, err = run_cli(["load", "--case", "99-99", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("99-99", err)


@unittest.skipUnless(HAVE_MASTER, "master dataset not present in data/master/")
class MasterModuleATest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = load_index(MASTER)

    def test_tier_s_claims(self):
        """The DP reproduces cargo_opt (exhaustive search by the case authors) on every tier-S case."""
        ids = self.index.ids_of_tier("S")
        ds = load(MASTER, case_ids=ids, sheets=A_SHEETS)
        wrong = []
        for cid in ids:
            c = ds.cases[cid]
            validate_case(c)
            ld = plan_load(c)
            self.assertEqual(check_load(c.crates, c.capacity, ld), [], cid)
            if ld.value != c.claims["cargo_opt"]:
                wrong.append((cid, ld.value, c.claims["cargo_opt"]))
        self.assertEqual(wrong, [], f"{len(wrong)} tier-S cases differ (case, DP, claim): {wrong[:10]}")

    def test_trap_47_best_looking_crate(self):
        """On every trap-47 case the DP is valid and never worse than greedy; greedy loses on at least one."""
        ids = [c for c in self.index.order if self.index.cases[c].case_no == 47]
        self.assertTrue(ids)
        ds = load(MASTER, case_ids=ids, sheets=A_SHEETS)
        beaten = 0
        for cid in ids:
            c = ds.cases[cid]
            validate_case(c)
            d, g = plan_load(c, "dp"), plan_load(c, "greedy")
            for ld in (d, g):
                self.assertEqual(check_load(c.crates, c.capacity, ld), [], f"{cid} {ld.algorithm}")
            self.assertGreaterEqual(d.value, g.value, cid)
            beaten += d.value > g.value
        self.assertGreater(beaten, 0, "greedy was optimal on every trap-47 case")

    def test_seed_10_samples_respect_capacity(self):
        """Capacity invariant for both algorithms on the seed-10 samples of every tier (5 per tier)."""
        ids = [cid for t in ("S", "M", "L", "X") for cid in sample_ids(self.index, t, 5)]
        ds = load(MASTER, case_ids=ids, sheets=A_SHEETS)
        for cid in ids:
            c = ds.cases[cid]
            validate_case(c)
            for algo in ("dp", "greedy"):
                ld = plan_load(c, algo)
                self.assertLessEqual(ld.weight, c.capacity, f"{cid} {algo}")
                self.assertEqual(check_load(c.crates, c.capacity, ld), [], f"{cid} {algo}")


if __name__ == "__main__":
    unittest.main()
