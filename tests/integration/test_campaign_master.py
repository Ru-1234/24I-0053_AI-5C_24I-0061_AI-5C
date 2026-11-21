"""Seven-day campaign end to end: the `campaign` command on the fixture, and the campaign runs on the
master dataset (five cases: tier M, tier L, trap 48, trap 47 and a landslide case with a cut-off trip).

The master tests run only when data/master/cases.csv exists (the CSVs are not in the repository).
"""
import contextlib
import io
import os
import tempfile
import unittest

from src.campaign import resolve_cases, play_cases, write_runs, all_problems, compare, DEFAULT_CASES
from src.main import main
from tests import fixtures as fx
from tests.unit.test_campaign import fixture_tables

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CampaignCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = fx.write_csv_folder(os.path.join(self.tmp.name, "master"), fixture_tables())

    def tearDown(self):
        self.tmp.cleanup()

    def test_one_case(self):
        code, out, _ = run_cli(["campaign", "--case", "10-03", "--data", self.dir])
        self.assertEqual(code, 0, out)
        for day in range(1, 8):
            self.assertIn(f"Day {day} - ", out)
        self.assertEqual(out.count("result: all OK"), 7)
        self.assertIn("Day 6 - Flood", out)
        self.assertIn("trip skipped", out)
        self.assertIn("Constraints: all checks passed on every day (primary and baseline)", out)

    def test_runs_write_one_file_per_case_and_a_summary(self):
        out_dir = os.path.join(self.tmp.name, "campaign")
        code, out, _ = run_cli(["campaign", "--runs", "--cases", "10-03", "10-26", "--data", self.dir,
                                "--out", out_dir])
        self.assertEqual(code, 0, out)
        self.assertIn("Campaign runs on 2 cases: 10-03, 10-26", out)
        self.assertIn("Total: 0 problems", out)
        self.assertEqual(sorted(os.listdir(out_dir)), ["10-03.txt", "10-26.txt", "summary.md"])
        with open(os.path.join(out_dir, "summary.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("| 10-26 | M | 3 |", md)
        self.assertIn("## Where a simple choice performs poorly", md)

    def test_wrong_count_is_reported_with_exit_3(self):
        t = fx.tables()                                   # the plain fixture publishes count 0 for AB
        code, out, _ = run_cli(["campaign", "--case", "10-03", "--data",
                                fx.write_csv_folder(os.path.join(self.tmp.name, "bad"), t)])
        self.assertEqual(code, 3)
        self.assertIn("phrase 0: found 3, published 0", out)

    def test_no_landslide_case_is_an_error(self):
        code, _, err = run_cli(["campaign", "--runs", "--cases", "landslide", "--data", self.dir,
                                "--out", os.path.join(self.tmp.name, "x")])
        self.assertEqual(code, 1)
        self.assertIn("no tier-S landslide case", err)

    def test_unknown_case_and_missing_arguments(self):
        code, _, err = run_cli(["campaign", "--case", "99-99", "--data", self.dir])
        self.assertEqual(code, 1)
        self.assertIn("99-99", err)
        code, _, err = run_cli(["campaign", "--data", self.dir])
        self.assertEqual(code, 1)
        self.assertIn("--case", err)


@unittest.skipUnless(HAVE_MASTER, "master dataset not present in data/master/")
class MasterCampaignTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ids, cls.labels = resolve_cases(MASTER)
        cls.runs = play_cases(MASTER, cls.ids)
        cls.by_id = {p.case_id: (p, b) for p, b in cls.runs}

    def test_five_cases_with_tier_l_and_traps(self):
        self.assertEqual(len(self.runs), 5)
        self.assertEqual(self.ids[:4], list(DEFAULT_CASES))
        tiers = {p.tier for p, _ in self.runs}
        self.assertIn("L", tiers)
        self.assertIn("X", tiers)

    def test_every_check_passes_on_every_day(self):
        for p, b in self.runs:
            self.assertEqual(all_problems(p, b), [], p.case_id)

    def test_baselines_agree_or_lose(self):
        for p, b in self.runs:
            for d in compare(p, b):
                self.assertEqual(d.cost, d.baseline_cost)
                self.assertTrue(d.same_order)
                self.assertGreaterEqual(d.value, d.baseline_value)

    def test_landslide_case_skips_a_trip(self):
        cid = self.ids[4]
        p, _ = self.by_id[cid]
        self.assertEqual(p.scenario, 5)
        self.assertTrue(set(p.measures()["skipped"]) & {6, 7})
        for d in p.days:
            if not d.trip:
                self.assertIsNone(d.load)
                self.assertGreater(len(d.dispatch.order), 0)

    def test_trap_47_greedy_loses_on_day_1(self):
        d = compare(*self.by_id["6-47"])[0]
        self.assertEqual((d.value, d.baseline_value), (100, 59))      # Day 2 result of Module A

    def test_trap_48_fewest_roads_is_dearer_on_day_1(self):
        d = compare(*self.by_id["3-48"])[0]
        self.assertTrue(d.trip)
        self.assertGreaterEqual(d.fewest_ratio, 1.5)

    def test_files_are_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_runs(self.runs, self.labels, tmp)
            self.assertEqual(len(paths), 6)
            self.assertTrue(all(os.path.getsize(x) > 0 for x in paths))


if __name__ == "__main__":
    unittest.main()
