"""The `bench` command end to end, and (with the master dataset) that every planned experiment input
can be built: the pools from 1-40 on are large enough for the largest size of each experiment.
Building inputs is not an experiment run: nothing is timed here and results.csv is not written.
"""
import contextlib
import io
import os
import tempfile
import unittest

from src.bench import (EXPERIMENTS, BY_NAME, ResultRow, append_rows, consecutive_ids, pool_crates,
                       pool_alarms, pool_log, pool_reports, geometric)
from src.bench.plan import POOL_START, NEARMISS_CASE, POOL_CASES
from src.loader import load, load_index
from src.main import main

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))
POOL_SHEETS = ("cases", "crates", "incidents", "radio_log", "radio_patterns", "radio_reports")


def run_cli(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(argv)
    return code, out.getvalue()


class BenchCliTest(unittest.TestCase):
    def test_list_prints_the_plan(self):
        code, out = run_cli(["bench", "--list"])
        self.assertEqual(code, 0)
        for e in EXPERIMENTS:
            self.assertIn(e.name, out)

    def test_env_writes_the_record(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "results", "environment.txt")
            code, out = run_cli(["bench", "--env", "--out", p])
            self.assertEqual(code, 0)
            with open(p, encoding="utf-8") as f:
                text = f.read()
        for key in ("os", "processor", "python", "timer", "method"):
            self.assertIn(key, text)
        self.assertIn("median of 5", text)

    def test_fit_of_a_results_file(self):
        rows = [ResultRow("E", "E2-dp", "dp", "pool", m, time_s=2e-7 * m * m, ops=m * m)
                for m in geometric(64, 2, 5)]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "results.csv")
            append_rows(p, rows)
            code, out = run_cli(["bench", "--fit", p])
            self.assertEqual(code, 0)
            self.assertIn("E2-dp", out)
            self.assertIn("slope 2.000", out)
            code, out = run_cli(["bench", "--fit", p, "--metric", "ops"])
            self.assertIn("R^2 1.0000", out)

    def test_errors(self):
        self.assertEqual(run_cli(["bench"])[0], 1)
        self.assertEqual(run_cli(["bench", "--fit", "no/such/file.csv"])[0], 1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bad.csv")
            with open(p, "w") as f:
                f.write("x,y\n")
            code, out = run_cli(["bench", "--fit", p])
            self.assertEqual(code, 1)
            self.assertIn("header", out)


@unittest.skipUnless(HAVE_MASTER, "master dataset not in data/master")
class PlannedInputsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = load_index(MASTER)
        start = POOL_START if POOL_START in index.cases else \
            next(cid for cid in index.order if index.cases[cid].case_no == 40)   # stand-in datasets
        cls.ids = consecutive_ids(index, start, min(POOL_CASES, len(index.order) - index.order.index(start)))
        ds = load(MASTER, case_ids=cls.ids, sheets=POOL_SHEETS)
        cls.cases = [ds.cases[i] for i in cls.ids]
        near = NEARMISS_CASE if NEARMISS_CASE in index.cases else \
            next(cid for cid in index.order if index.cases[cid].case_no == 49)
        cls.near = load(MASTER, case_ids=[near], sheets=POOL_SHEETS).cases[near]

    def test_pools_reach_the_largest_sizes(self):
        crates = pool_crates(self.cases, max(BY_NAME["A1-n"].sizes))
        self.assertEqual(len(crates), 1600)
        total = sum(c.weight for c in crates)
        self.assertGreaterEqual(total // min(BY_NAME["A2-W"].sizes), 1)
        alarms = pool_alarms(self.cases, max(BY_NAME["D1"].sizes))
        ticks = [a.tick for a in alarms]
        self.assertEqual(ticks, sorted(ticks))
        self.assertEqual(len(pool_log(self.cases, max(BY_NAME["E1-typical"].sizes))), 400_000)
        a, b = pool_reports(self.cases, max(BY_NAME["E2-dp"].sizes))
        self.assertEqual((len(a), len(b)), (1024, 1024))
        print(f"\n  pools from {self.ids[0]}: {len(pool_crates(self.cases))} crates (total weight of "
              f"the first 1,600: {total}), {len(pool_alarms(self.cases))} alarms, "
              f"{len(pool_log(self.cases)):,} log symbols")

    def test_nearmiss_case_is_long_enough(self):
        self.assertGreaterEqual(len(self.near.radio_log), max(BY_NAME["E1-nearmiss"].sizes))
        self.assertGreaterEqual(min(len(self.near.report_a), len(self.near.report_b)),
                                max(BY_NAME["E2-rec"].sizes))
        self.assertEqual([len(p.pattern) for p in self.near.patterns], [2, 4, 8, 12, 20, 40])


if __name__ == "__main__":
    unittest.main()
