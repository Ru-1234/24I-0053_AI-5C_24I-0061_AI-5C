"""Benchmark harness: timer (fake clock), results.csv writer, growth fits against hand-computed and
independent references, the DNF guard and the experiment plan."""
import math
import os
import random
import statistics
import tempfile
import unittest
from types import SimpleNamespace

from src.bench import (measure, median_iqr, peak_memory, Measurement, COLUMNS, ResultRow, row_from,
                       append_rows, read_rows, fit_power, fit_exponential, FitError, relative_error,
                       predict_next, t95, EXPERIMENTS, BY_NAME, geometric, describe_plan, fit_table,
                       should_skip)


class FakeClock:
    """Each call to fn advances the clock by the next duration in the list."""
    def __init__(self, durations):
        self.durations = list(durations)
        self.now = 0.0
        self.calls = 0

    def clock(self):
        return self.now

    def fn(self, arg):
        self.now += self.durations[self.calls]
        self.calls += 1
        return SimpleNamespace(ops={"cells": arg}, note="")


class TestTimer(unittest.TestCase):
    def test_median_iqr_hand(self):
        med, iqr = median_iqr([5.0, 1.0, 3.0, 2.0, 4.0])
        self.assertEqual(med, 3.0)
        self.assertAlmostEqual(iqr, 2.0)          # inclusive quartiles of 1..5: Q1 2, Q3 4
        self.assertEqual(median_iqr([7.0]), (7.0, 0.0))
        with self.assertRaises(ValueError):
            median_iqr([])

    def test_warmup_discarded_and_median_of_five(self):
        fc = FakeClock([100.0, 0.5, 0.1, 0.3, 0.2, 0.4])   # warm-up 100 s is not counted
        built = []
        m = measure(fc.fn, lambda: built.append(1) or 42, clock=fc.clock, memory=False)
        self.assertEqual(fc.calls, 6)                     # 1 warm-up + 5 timed runs
        self.assertEqual(len(built), 1)                   # the input is built once, outside timing
        self.assertEqual(m.status, "OK")
        for got, want in zip(m.times, (0.5, 0.1, 0.3, 0.2, 0.4)):
            self.assertAlmostEqual(got, want)
        self.assertAlmostEqual(m.median_s, 0.3)
        self.assertAlmostEqual(m.iqr_s, 0.2)
        self.assertEqual(m.ops, {"cells": 42})
        self.assertIsNone(m.mem_bytes)

    def test_dnf_when_warmup_exceeds_limit(self):
        fc = FakeClock([301.0] + [1.0] * 5)
        m = measure(fc.fn, lambda: 1, clock=fc.clock, memory=False)
        self.assertEqual(m.status, "DNF")
        self.assertEqual(fc.calls, 1)                     # the timed runs are skipped
        self.assertIn("301.0 s > 300 s", m.note)
        self.assertIsNone(m.median_s)

    def test_dnf_when_a_timed_run_exceeds_limit(self):
        fc = FakeClock([1.0, 1.0, 400.0, 1.0, 1.0, 1.0])
        m = measure(fc.fn, lambda: 1, clock=fc.clock, memory=False)
        self.assertEqual(m.status, "DNF")

    def test_dnf_note_from_the_algorithm(self):
        m = measure(lambda a: SimpleNamespace(ops={"calls": 5}, note="DNF: more than 5 calls"),
                    lambda: None, memory=False)
        self.assertEqual(m.status, "DNF")
        self.assertTrue(m.note.startswith("DNF"))

    def test_fail_on_check_problem(self):
        m = measure(lambda a: SimpleNamespace(ops={}, note=""), lambda: None,
                    check=lambda arg, out: ["route uses a blocked road"], memory=False)
        self.assertEqual(m.status, "FAIL")
        self.assertIn("blocked road", m.note)

    def test_fail_when_ops_change_between_runs(self):
        counter = {"k": 0}

        def flaky(arg):
            counter["k"] += 1
            return SimpleNamespace(ops={"cells": counter["k"]}, note="")
        self.assertEqual(measure(flaky, lambda: None, memory=False).status, "FAIL")

    def test_real_clock_and_memory(self):
        m = measure(lambda n: SimpleNamespace(ops={"items": n}, data=[0] * n), lambda: 100_000)
        self.assertEqual(m.status, "OK")
        self.assertEqual(len(m.times), 5)
        self.assertGreater(m.median_s, 0)
        self.assertGreaterEqual(m.iqr_s, 0)
        self.assertGreater(m.mem_bytes, 100_000 * 8 * 0.9)    # a list of 100,000 pointers
        self.assertLess(peak_memory(lambda x: x, [1] * 1000), 10_000)   # input itself not counted

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            measure(lambda a: a, lambda: 1, repeats=0)


class TestResults(unittest.TestCase):
    def test_columns_are_the_statements(self):
        self.assertEqual(COLUMNS, ["module", "experiment", "algorithm", "instance", "size", "size2",
                                   "time_s", "time_iqr_s", "ops", "mem_bytes", "status", "note"])

    def test_round_trip_and_header_once(self):
        m = Measurement("OK", (0.1,) * 5, 0.1, 0.0, {"cells": 1000, "comparisons": 7}, 4096)
        r1 = row_from(m, "A", "A1-n", "dp", "pool 1-40", 100, 420, op_key="cells",
                      pre_keys=("comparisons",))
        r2 = ResultRow("E", "E2-rec", "recursion", "1-49", 13, status="DNF", note="predicted 950 s")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sub", "results.csv")
            append_rows(p, [r1])
            append_rows(p, [r2])
            with open(p, encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertEqual(lines[0], ",".join(COLUMNS))
            self.assertEqual(sum(1 for ln in lines if ln.startswith("module,")), 1)
            rows = read_rows(p)
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0].size, rows[0].size2, rows[0].ops, rows[0].mem_bytes), (100, 420, 1000, 4096))
        self.assertAlmostEqual(rows[0].time_s, 0.1)
        self.assertEqual(rows[0].note, "pre: comparisons=7")
        self.assertEqual(rows[1].status, "DNF")
        self.assertIsNone(rows[1].time_s)

    def test_refuses_other_header_and_bad_status(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.csv")
            with open(p, "w") as f:
                f.write("a,b\n1,2\n")
            with self.assertRaises(ValueError):
                append_rows(p, [ResultRow("A", "x", "dp", "i", 1)])
        with self.assertRaises(ValueError):
            ResultRow("A", "x", "dp", "i", 1, status="MAYBE")


class TestFit(unittest.TestCase):
    def test_hand_example_line(self):
        # x = 1..5, y = 2,4,5,4,5 in log coordinates: slope 0.6, intercept 2.2, R^2 0.6,
        # SE(slope) = sqrt(2.4 / 3 / 10), CI = 0.6 +- 3.182 * 0.28284 = [-0.3, 1.5]
        xs = [math.exp(k) for k in (1, 2, 3, 4, 5)]
        ys = [math.exp(k) for k in (2, 4, 5, 4, 5)]
        f = fit_power(xs, ys)
        self.assertAlmostEqual(f.b, 0.6)
        self.assertAlmostEqual(f.a, 2.2)
        self.assertAlmostEqual(f.r2, 0.6)
        self.assertAlmostEqual(f.b_ci[0], 0.6 - 3.182 * math.sqrt(0.08), places=9)
        self.assertAlmostEqual(f.b_ci[1], 0.6 + 3.182 * math.sqrt(0.08), places=9)

    def test_exact_power_law(self):
        xs = geometric(100, 2, 5)
        f = fit_power(xs, [3 * x ** 2 for x in xs])
        self.assertAlmostEqual(f.b, 2.0)
        self.assertAlmostEqual(f.r2, 1.0)
        self.assertAlmostEqual(f.b_ci[0], 2.0)
        self.assertAlmostEqual(f.b_ci[1], 2.0)
        self.assertLess(f.max_rel_error, 1e-9)
        self.assertLess(f.holdout["rel_error"], 1e-9)
        self.assertAlmostEqual(f.predict(3200), 3 * 3200 ** 2, delta=1e-3 * 3 * 3200 ** 2)
        self.assertTrue(f.enough)

    def test_exact_exponential(self):
        xs = list(range(6, 13))
        f = fit_exponential(xs, [0.5 * 5.5 ** x for x in xs])
        self.assertAlmostEqual(f.base, 5.5)
        self.assertAlmostEqual(f.base_ci[0], 5.5)
        self.assertAlmostEqual(f.predict(13), 0.5 * 5.5 ** 13, delta=1e-6 * 5.5 ** 13)

    def test_against_statistics_linear_regression(self):
        if not hasattr(statistics, "linear_regression"):
            self.skipTest("Python < 3.10")
        rng = random.Random(10)
        for _ in range(50):
            xs = sorted(rng.uniform(1, 1e5) for _ in range(rng.randint(3, 12)))
            ys = [rng.uniform(0.5, 2) * x ** 1.3 for x in xs]
            f = fit_power(xs, ys)
            ref = statistics.linear_regression([math.log(x) for x in xs], [math.log(y) for y in ys])
            self.assertAlmostEqual(f.b, ref.slope, places=9)
            self.assertAlmostEqual(f.a, ref.intercept, places=9)
            self.assertLessEqual(f.b_ci[0], f.b)
            self.assertGreaterEqual(f.b_ci[1], f.b)

    def test_ci_covers_true_slope_about_95_percent(self):
        rng = random.Random(10)
        hits, trials = 0, 400
        for _ in range(trials):
            xs = geometric(100, 2, 6)
            ys = [x ** 1.5 * math.exp(rng.gauss(0, 0.1)) for x in xs]
            lo, hi = fit_power(xs, ys).b_ci
            hits += lo <= 1.5 <= hi
        self.assertGreater(hits / trials, 0.90)
        self.assertLess(hits / trials, 0.99)

    def test_t_table(self):
        self.assertEqual(t95(1), 12.706)
        self.assertEqual(t95(3), 3.182)
        self.assertEqual(t95(35), 2.042)      # falls back to df 30 (wider, conservative)
        with self.assertRaises(ValueError):
            t95(0)

    def test_bad_input(self):
        with self.assertRaises(FitError):
            fit_power([1], [1])
        with self.assertRaises(FitError):
            fit_power([1, 2, 3], [1, 0, 2])
        with self.assertRaises(FitError):
            fit_power([0, 1, 2], [1, 2, 3])
        with self.assertRaises(FitError):
            fit_power([5, 5, 5], [1, 2, 3])
        f = fit_power([1, 2], [1, 4])
        self.assertEqual(f.b_ci, (None, None))
        self.assertFalse(f.enough)
        self.assertIn("no growth claim", f.describe())

    def test_relative_error_and_prediction(self):
        self.assertAlmostEqual(relative_error(110, 100), 0.1)
        with self.assertRaises(FitError):
            relative_error(1, 0)
        self.assertAlmostEqual(predict_next("power", [10, 20, 40], [1, 4, 16], 80), 64)


class TestPlan(unittest.TestCase):
    def test_every_experiment_has_five_sizes_and_known_model(self):
        names = {e.name for e in EXPERIMENTS}
        self.assertEqual(len(names), len(EXPERIMENTS))
        for e in EXPERIMENTS:
            self.assertGreaterEqual(len(e.sizes), 5, e.name)
            self.assertIn(e.model, ("power", "exponential"))
            self.assertEqual(set(e.ops), set(e.algorithms))
        self.assertEqual({e.module for e in EXPERIMENTS}, {"A", "B", "D", "E"})

    def test_geometric_sizes(self):
        self.assertEqual(geometric(100, 2, 5), (100, 200, 400, 800, 1600))
        for e in EXPERIMENTS:
            if e.model == "power":
                s = sorted(e.sizes)
                ratios = {round(b / a, 6) for a, b in zip(s, s[1:])}
                self.assertEqual(len(ratios), 1, e.name)      # one constant ratio
        with self.assertRaises(ValueError):
            geometric(1, 1, 5)

    def test_describe_lists_every_experiment(self):
        text = describe_plan()
        for e in EXPERIMENTS:
            self.assertIn(e.name, text)

    def test_should_skip(self):
        skip, p = should_skip("exponential", [9, 10, 11], [1.0, 5.5, 30.25], 13)
        self.assertTrue(skip)
        self.assertAlmostEqual(p, 30.25 * 5.5 ** 2, delta=1)
        self.assertEqual(should_skip("power", [10], [1.0], 20), (False, None))
        self.assertFalse(should_skip("power", [10, 20], [1.0, 2.0], 40)[0])

    def test_fit_table_uses_ok_rows_only_and_w_for_a2(self):
        rows = [ResultRow("E", "E2-dp", "dp", "pool", m, time_s=1e-6 * m * m) for m in geometric(64, 2, 5)]
        rows.append(ResultRow("E", "E2-dp", "dp", "pool", 2048, status="DNF"))
        rows += [ResultRow("A", "A2-W", "dp", "pool", d, size2=16800 // d, time_s=1e-6 * (16800 // d))
                 for d in BY_NAME["A2-W"].sizes]
        table = {(e, a): (f, msg) for e, a, f, msg in fit_table(rows)}
        f, _ = table[("E2-dp", "dp")]
        self.assertEqual(f.n, 5)
        self.assertAlmostEqual(f.b, 2.0)
        f, _ = table[("A2-W", "dp")]
        self.assertAlmostEqual(f.b, 1.0, places=2)     # x is W (size2), not the divisor


if __name__ == "__main__":
    unittest.main()
