"""Experiment runners, plots and tables (Day 7) on the hand-checked fixture.

The runners are run end to end on tiny sizes of the fixture (two cases): every experiment, every
algorithm, identical inputs, the results.csv columns, the duplicate guard and --replace, and the
DNF rules (with a fake measure, so no test depends on how fast the machine is). The report writes
one figure per experiment and the comparison / fit tables.
"""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from src.bench import BY_NAME, EXPERIMENTS, read_rows, COLUMNS, Measurement
from src.bench import run as runmod
from src.bench.run import (run, run_experiment, RunError, Context, all_occurrences, check_bfs,
                           RUNNERS, drop_experiments)
from src.bench.report import make_report, tables_markdown, caption
from src.bench.synth import synthetic_network
from src.main import main
from src.modules.routes import build_network, bfs
from tests import fixtures as fx

SIZES = {"A1-n": (2, 3, 4, 5, 6), "A2-W": (8, 4, 2), "B1-deep": (10, 20, 40), "B2-shallow": (10, 20, 40),
         "D1": (2, 4, 6), "E1-typical": (5, 10, 20), "E1-nearmiss": (2, 4, 8), "E2-dp": (2, 4, 8),
         "E2-rec": (2, 3, 4, 5, 6), "E3": (5, 10, 20)}
START, NEAR = "10-03", "10-26"


def run_cli(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(argv)
    return code, out.getvalue()


class RunnerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.data = fx.write_csv_folder(os.path.join(cls.tmp, "master"))
        cls.csv = os.path.join(cls.tmp, "results", "results.csv")
        cls.rows = run(["all"], cls.data, cls.csv, start=START, nearmiss=NEAR, repeats=1,
                       sizes=SIZES, log=None)
        cls.by = {}
        for r in cls.rows:
            cls.by.setdefault(r.experiment, []).append(r)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_every_experiment_and_algorithm_has_a_row_per_size(self):
        self.assertEqual(len(self.rows), sum(len(SIZES[e.name]) * len(e.algorithms) for e in EXPERIMENTS))
        for e in EXPERIMENTS:
            rs = self.by[e.name]
            for a in e.algorithms:
                self.assertEqual([r.size for r in rs if r.algorithm == a], list(SIZES[e.name]), (e.name, a))
        bad = [(r.experiment, r.algorithm, r.size, r.note) for r in self.rows if r.status != "OK"]
        self.assertEqual(bad, [])

    def test_file_has_the_statement_columns_and_reads_back(self):
        with open(self.csv, encoding="utf-8") as f:
            self.assertEqual(f.readline().strip().split(","), COLUMNS)
        back = read_rows(self.csv)
        self.assertEqual([(r.experiment, r.algorithm, r.size, r.ops) for r in back],
                         [(r.experiment, r.algorithm, r.size, r.ops) for r in self.rows])
        for r in back:
            self.assertGreater(r.time_s, 0)
            self.assertGreaterEqual(r.time_iqr_s, 0)

    def test_main_counts_and_size2(self):
        a1 = {(r.algorithm, r.size): r for r in self.by["A1-n"]}
        # 6 pooled crates weigh 5,4,6,5,4,6: n = 6 -> W = floor(0.4 * 30) = 12
        self.assertEqual(a1[("dp", 6)].size2, 12)
        self.assertEqual(a1[("greedy", 6)].ops, 6)                     # items = n
        self.assertIn("pre: comparisons=", a1[("greedy", 6)].note)
        a2 = {(r.algorithm, r.size): r for r in self.by["A2-W"]}
        self.assertEqual([a2[("dp", d)].size2 for d in (8, 4, 2)], [30 // 8, 30 // 4, 30 // 2])
        for r in self.by["E1-typical"] + self.by["E1-nearmiss"]:
            self.assertEqual(r.size2, 2 + 4 + 8 + 12 + 20 + 40)        # total phrase length
        self.assertTrue(all("pre: table_comparisons=" in r.note
                            for r in self.by["E1-typical"] if r.algorithm == "kmp"))
        e3 = {(r.algorithm, r.size): r for r in self.by["E3"]}
        self.assertEqual(e3[("fixed", 20)].size2, 6 * 20)
        self.assertLessEqual(e3[("huffman", 20)].size2, 6 * 20)
        self.assertEqual(e3[("huffman", 20)].ops, 20)                  # symbols counted
        rec = {(r.algorithm, r.size): r for r in self.by["E2-rec"]}
        self.assertEqual(rec[("recursion", 6)].ops, 13_483)            # C(6, 6), depends on lengths only
        self.assertEqual(rec[("dp", 6)].ops, 36)
        self.assertIn(rec[("recursion", 6)].mem_bytes, ("", None))     # not measured for the recursion
        for r in self.by["B1-deep"] + self.by["B2-shallow"]:
            self.assertIn("depth", r.note)
            self.assertIn("pre: steps=", r.note)
            if r.algorithm in ("dijkstra", "bfs"):
                self.assertEqual(r.ops, 2 * r.size2)                    # every road seen from both ends

    def test_primary_and_baseline_see_the_same_input(self):
        a1 = {(r.algorithm, r.size): r for r in self.by["A1-n"]}
        for n in SIZES["A1-n"]:
            dp_v = int(a1[("dp", n)].note.split("value ")[1].split(",")[0])
            gr_v = int(a1[("greedy", n)].note.split("value ")[1].split(",")[0])
            self.assertGreaterEqual(dp_v, gr_v)
            self.assertEqual(a1[("dp", n)].size2, a1[("greedy", n)].size2)
        for name in ("E1-typical", "E1-nearmiss"):
            m = {(r.algorithm, r.size): r.note.split("matches ")[1].split(";")[0] for r in self.by[name]}
            for n in SIZES[name]:
                self.assertEqual(m[("kmp", n)], m[("naive", n)])

    def test_duplicate_rows_refused_and_replace(self):
        p = os.path.join(self.tmp, "copy.csv")
        shutil.copy(self.csv, p)
        with self.assertRaises(RunError):
            run(["E2-dp"], self.data, p, start=START, nearmiss=NEAR, repeats=1, sizes=SIZES, log=None)
        before = len(read_rows(p))
        run(["E2-dp"], self.data, p, replace=True, start=START, nearmiss=NEAR, repeats=1,
            sizes=SIZES, log=None)
        after = read_rows(p)
        self.assertEqual(len(after), before)
        self.assertEqual(after[-1].experiment, "E2-dp")                # replaced rows are appended at the end

    def test_unknown_or_missing_names(self):
        with self.assertRaises(RunError):
            run(["Z9"], self.data, self.csv, log=None)
        with self.assertRaises(RunError):
            run([], self.data, self.csv, log=None)
        with self.assertRaises(RunError):
            run(["E3"], self.data, os.path.join(self.tmp, "x.csv"), start="99-99", log=None)

    def test_report_writes_figures_and_tables(self):
        plots = os.path.join(self.tmp, "plots")
        tables = os.path.join(self.tmp, "tables.md")
        rows, written = make_report(self.csv, plots, tables)
        for e in EXPERIMENTS:
            p = os.path.join(plots, f"{e.name}.png")
            self.assertTrue(os.path.getsize(p) > 1000, p)
        with open(tables, encoding="utf-8") as f:
            text = f.read()
        for e in EXPERIMENTS:
            self.assertIn(f"## {e.name}", text)
        self.assertIn("base ", text)                                    # E2-rec semi-log fit
        self.assertIn("slope ", text)
        self.assertIn("recursion / dp time", text)
        self.assertIn("bellman-ford / dijkstra time", text)

    def test_cli_run_and_report(self):
        out_csv = os.path.join(self.tmp, "cli.csv")
        code, out = run_cli(["bench", "--run", "E2-rec", "--data", self.data, "--results", out_csv,
                             "--start", START, "--nearmiss", NEAR])
        self.assertEqual(code, 1)                                       # fixture reports are 6/7 symbols
        self.assertIn("shorter than 7", out)
        code, out = run_cli(["bench", "--report", self.csv, "--plots", os.path.join(self.tmp, "p2"),
                             "--tables", os.path.join(self.tmp, "t2.md")])
        self.assertEqual(code, 0)
        self.assertIn("E2-rec.png", out)
        self.assertEqual(run_cli(["bench", "--report", "no/such.csv"])[0], 1)
        self.assertEqual(run_cli(["bench", "--run", "nope", "--data", self.data])[0], 1)


def _fake_measure(times_by_size, status_by_size=None):
    """A stand-in for timer.measure on E2-rec: the recursion's time depends on the size only."""
    status_by_size = status_by_size or {}

    def fake(fn, make_input, repeats=5, limit_s=300.0, check=None, memory=True, **kw):
        a, b = make_input()
        m = len(a)
        t = 1e-5 * m if fn is RUNNERS["E2-rec"][1]["dp"][0] else times_by_size[m]   # the DP is always fast
        out = SimpleNamespace(distance=0, ops={"calls": m, "cells": m * m, "trace_steps": m}, note="")
        st = status_by_size.get(m, "OK" if t <= limit_s else "DNF")
        if st == "DNF":
            return Measurement("DNF", ops=out.ops, output=out, note=f"DNF: warm-up run took {t:.1f} s > 300 s")
        return Measurement("OK", (t,), t, 0.0, out.ops, 100, "", out)
    return fake


class DnfTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.data = fx.write_csv_folder(os.path.join(cls.tmp, "master"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def ctx(self):
        return Context(self.data, START, NEAR)

    def test_size_predicted_over_five_minutes_is_not_run(self):
        e = BY_NAME["E2-rec"]
        times = {2: 0.1, 3: 1.0, 4: 10.0, 5: 100.0, 6: 1000.0}       # base 10 per symbol
        calls = []
        fake = _fake_measure(times)

        def spy(fn, make_input, **kw):
            calls.append(len(make_input()[0]))
            return fake(fn, make_input, **kw)
        with mock.patch.object(runmod, "measure", spy):
            rows = run_experiment(e, self.ctx(), sizes=(2, 3, 4, 5, 6), log=None)
        rec = {r.size: r for r in rows if r.algorithm == "recursion"}
        self.assertEqual([rec[m].status for m in (2, 3, 4, 5)], ["OK"] * 4)
        self.assertEqual(rec[6].status, "DNF")
        self.assertIn("not run", rec[6].note)
        pred = float(rec[6].note.split("predicted ")[1].split(" s")[0])
        self.assertAlmostEqual(pred, 1000.0, delta=1.0)                  # exact exponential law
        self.assertEqual(calls.count(6), 1)                               # only the DP ran at m = 6

    def test_after_a_real_dnf_larger_sizes_are_not_run(self):
        e = BY_NAME["E2-rec"]
        times = {2: 0.1, 3: 0.2, 4: 400.0, 5: 0.1, 6: 0.1}
        with mock.patch.object(runmod, "measure", _fake_measure(times)):
            rows = run_experiment(e, self.ctx(), sizes=(2, 3, 4, 5, 6), log=None)
        rec = {r.size: r for r in rows if r.algorithm == "recursion"}
        self.assertEqual([rec[m].status for m in (2, 3, 4, 5, 6)], ["OK", "OK", "DNF", "DNF", "DNF"])
        self.assertIn("predicted", rec[4].note)                           # the missing point is predicted
        self.assertIn("size 4 was already DNF", rec[5].note)
        self.assertEqual(rec[4].time_s, "")

    def test_dnf_on_the_first_size_has_no_prediction(self):
        e = BY_NAME["E2-rec"]
        with mock.patch.object(runmod, "measure", _fake_measure({2: 999.0, 3: 1.0})):
            rows = run_experiment(e, self.ctx(), sizes=(2, 3), log=None)
        rec = [r for r in rows if r.algorithm == "recursion"]
        self.assertEqual([r.status for r in rec], ["DNF", "DNF"])
        self.assertNotIn("predicted", rec[1].note)

    def test_dnf_rows_in_the_report(self):
        e = BY_NAME["E2-rec"]
        times = {2: 0.1, 3: 1.0, 4: 10.0, 5: 100.0, 6: 1000.0}
        p = os.path.join(self.tmp, "dnf.csv")
        with mock.patch.object(runmod, "measure", _fake_measure(times)):
            run_experiment(e, self.ctx(), out_path=p, sizes=(2, 3, 4, 5, 6), log=None)
        rows = read_rows(p)
        text = tables_markdown(rows)
        self.assertIn("DNF (pred.", text)
        self.assertIn("Not finished", text)
        make_report(p, os.path.join(self.tmp, "dplots"), os.path.join(self.tmp, "d.md"))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "dplots", "E2-rec.png")))

    def test_drop_experiments(self):
        p = os.path.join(self.tmp, "drop.csv")
        with mock.patch.object(runmod, "measure", _fake_measure({2: 0.1, 3: 0.2})):
            run_experiment(BY_NAME["E2-rec"], self.ctx(), out_path=p, sizes=(2, 3), log=None)
        self.assertEqual(drop_experiments(p, {"E2-rec"}), 4)
        self.assertEqual(read_rows(p), [])


class CheckHelpersTest(unittest.TestCase):
    def test_all_occurrences_overlap(self):
        self.assertEqual(all_occurrences("AAAA", "AA"), (0, 1, 2))
        self.assertEqual(all_occurrences("ABC", "ABCD"), ())

    def test_check_bfs_catches_a_wrong_level(self):
        net = build_network(*synthetic_network(30, seed=10))
        s = bfs(net, 0)
        self.assertEqual(check_bfs(net, s), [])
        far = max(range(net.V), key=lambda v: s.dist[v])
        s.dist[far] += 2
        self.assertNotEqual(check_bfs(net, s), [])

    def test_runner_table_matches_the_plan(self):
        for e in EXPERIMENTS:
            self.assertEqual(set(RUNNERS[e.name][1]), set(e.algorithms))
            self.assertIn(e.name, caption(e))


if __name__ == "__main__":
    unittest.main()
