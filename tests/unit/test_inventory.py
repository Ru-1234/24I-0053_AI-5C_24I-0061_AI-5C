"""Unit tests for Module A (relief inventory): knapsack DP and the greedy-by-ratio baseline."""
import os
import random
import tempfile
import unittest
from fractions import Fraction

from src.loader import load
from src.loader.master import Crate
from src.modules.inventory import (knapsack_dp, greedy_by_ratio, ratio_order, day_values, check_load,
                                   plan_load, CAMPAIGN_DAY_MULTIPLIERS)
from src.validation import InvalidInputError, validate_case
from tests import fixtures as fx
from tests.reference.brute_force import best_load_value


def crates_from(pairs, cats=None):
    """[(weight, value), ...] -> Crate list with ids 1..n."""
    cats = cats or [0] * len(pairs)
    return [Crate(i + 1, cats[i], w, v, 0, 10_000_000 + i) for i, (w, v) in enumerate(pairs)]


class KnapsackDPTest(unittest.TestCase):
    def test_hand_example(self):
        # weights 5, 4, 6; values 30, 40, 90; W = 12 -> best is crates 2 + 3 (weight 10, value 130)
        load_ = knapsack_dp(crates_from([(5, 30), (4, 40), (6, 90)]), 12)
        self.assertEqual((load_.crate_ids, load_.weight, load_.value), ((2, 3), 10, 130))

    def test_matches_brute_force_on_random_small_inputs(self):
        rng = random.Random(10)  # fixed seed (group seed)
        for _ in range(400):
            n = rng.randint(0, 12)
            pairs = [(rng.randint(1, 20), rng.randint(10, 100)) for _ in range(n)]
            W = rng.randint(0, 60)
            crates = crates_from(pairs)
            dp = knapsack_dp(crates, W)
            ref = best_load_value([w for w, _ in pairs], [v for _, v in pairs], W)
            self.assertEqual(dp.value, ref, f"pairs={pairs} W={W}")
            self.assertEqual(check_load(crates, W, dp), [])

    def test_capacity_invariant_and_exact_totals(self):
        rng = random.Random(47)
        for _ in range(100):
            pairs = [(rng.randint(1, 20), rng.randint(10, 100)) for _ in range(rng.randint(1, 30))]
            W = rng.randint(1, 120)
            crates = crates_from(pairs)
            for algo in (knapsack_dp, greedy_by_ratio):
                out = algo(crates, W)
                self.assertLessEqual(out.weight, W)
                self.assertEqual(check_load(crates, W, out), [], algo.__name__)
                self.assertEqual(list(out.crate_ids), sorted(out.crate_ids))

    def test_tie_rule_keeps_earlier_crate(self):
        # two identical crates, room for one: the DP keeps crate 1 (a later crate must be strictly better)
        out = knapsack_dp(crates_from([(5, 50), (5, 50)]), 7)
        self.assertEqual(out.crate_ids, (1,))

    def test_cells_counted(self):
        # cells = sum over crates of (W - w + 1) for crates that fit
        out = knapsack_dp(crates_from([(5, 30), (4, 40), (30, 90)]), 12)
        self.assertEqual(out.ops["cells"], (12 - 5 + 1) + (12 - 4 + 1))
        self.assertEqual(out.ops["items"], 3)


class GreedyBaselineTest(unittest.TestCase):
    def test_greedy_is_never_better_than_dp(self):
        rng = random.Random(10)
        for _ in range(300):
            pairs = [(rng.randint(1, 20), rng.randint(10, 100)) for _ in range(rng.randint(0, 25))]
            W = rng.randint(0, 100)
            crates = crates_from(pairs)
            self.assertLessEqual(greedy_by_ratio(crates, W).value, knapsack_dp(crates, W).value)

    def test_best_looking_crate_trap(self):
        # crate 3 has the best ratio (66/6 = 11 > 10) and blocks the two crates that fill the truck
        crates = crates_from([(5, 50), (5, 50), (6, 66)])
        g, d = greedy_by_ratio(crates, 10), knapsack_dp(crates, 10)
        self.assertEqual((g.crate_ids, g.value), ((3,), 66))
        self.assertEqual((d.crate_ids, d.value), ((1, 2), 100))

    def test_greedy_keeps_scanning_after_a_miss(self):
        # order by ratio: 1 (10), 2 (9), 3 (8). After 1 (w 6) crate 2 (w 6) misses, crate 3 (w 4) still fits.
        out = greedy_by_ratio(crates_from([(6, 60), (6, 54), (4, 32)]), 10)
        self.assertEqual(out.crate_ids, (1, 3))

    def test_ratio_order_exact_and_tie_by_id(self):
        # 20/2 == 30/3 == 10 (tie -> id ascending); 7/1 < 10; 21/2 = 10.5 first
        crates = crates_from([(3, 30), (1, 7), (2, 20), (2, 21)])
        order = [crates[i].crate_id for i in ratio_order(crates)]
        self.assertEqual(order, [4, 1, 3, 2])

    def test_ratio_order_does_not_use_floats(self):
        # 1e16+1 / 1e16 vs 1 / 1: as floats both are 1.0; exactly, crate 1 is larger
        big = 10 ** 16
        crates = [Crate(1, 0, big, big + 1, 0, 10_000_001), Crate(2, 0, 1, 1, 0, 10_000_002)]
        self.assertEqual([crates[i].crate_id for i in ratio_order(crates)], [1, 2])

    def test_sort_ops_counted(self):
        ops = {}
        ratio_order(crates_from([(1, 10)] * 8), ops=ops)
        self.assertEqual(ops["moves"], 8 * 3)  # n * log2(n) placements for n = 8
        self.assertGreater(ops["comparisons"], 0)


class BoundaryAndInvalidInputTest(unittest.TestCase):
    def test_empty_crate_list(self):
        for algo in (knapsack_dp, greedy_by_ratio):
            out = algo([], 10)
            self.assertEqual((out.crate_ids, out.value, out.note), ((), 0, "no crates"))

    def test_zero_capacity(self):
        out = knapsack_dp(crates_from([(1, 10)]), 0)
        self.assertEqual((out.crate_ids, out.note), ((), "capacity is 0"))

    def test_nothing_fits(self):
        for algo in (knapsack_dp, greedy_by_ratio):
            out = algo(crates_from([(15, 99), (20, 50)]), 10)
            self.assertEqual(out.crate_ids, ())
            self.assertIn("insufficient capacity", out.note)

    def test_everything_fits(self):
        crates = crates_from([(2, 10), (3, 20), (4, 30)])
        self.assertEqual(knapsack_dp(crates, 9).crate_ids, (1, 2, 3))
        self.assertEqual(greedy_by_ratio(crates, 9).crate_ids, (1, 2, 3))

    def test_exact_fit_at_capacity(self):
        out = knapsack_dp(crates_from([(7, 70), (5, 60)]), 12)
        self.assertEqual((out.weight, out.value), (12, 130))

    def test_invalid_inputs_raise(self):
        good = crates_from([(2, 10)])
        bad_cases = [
            lambda a: a(good, -1),                                    # negative capacity
            lambda a: a(good, 2.5),                                   # non-integer capacity
            lambda a: a(good, True),                                  # bool is not a capacity
            lambda a: a([Crate(1, 0, 0, 10, 0, 10_000_001)], 5),      # weight 0
            lambda a: a([Crate(1, 0, 3, -4, 0, 10_000_001)], 5),      # negative value
            lambda a: a(good, 5, values=[1, 2]),                      # values do not match crates
            lambda a: a(good + good, 5),                              # duplicate crate ids
        ]
        for algo in (knapsack_dp, greedy_by_ratio):
            for i, call in enumerate(bad_cases):
                with self.assertRaises(InvalidInputError, msg=f"{algo.__name__} case {i}"):
                    call(algo)


class DayValuesTest(unittest.TestCase):
    def test_multipliers_floor(self):
        crates = crates_from([(1, 15), (1, 15), (1, 15)], cats=[0, 2, 3])
        self.assertEqual(day_values(crates, {0: 2}), [30, 15, 15])
        self.assertEqual(day_values(crates, {2: Fraction(3, 2)}), [15, 22, 15])  # floor(22.5)
        self.assertEqual(day_values(crates, CAMPAIGN_DAY_MULTIPLIERS[5]), [15, 45, 15])

    def test_float_multiplier_rejected(self):
        with self.assertRaises(InvalidInputError):
            day_values(crates_from([(1, 10)]), {0: 1.5})

    def test_day_values_change_the_load(self):
        # base: medicine crate 2 loses to crate 1; on day 5 (medicine x3) it wins
        crates = crates_from([(5, 60), (5, 30)], cats=[0, 2])
        self.assertEqual(knapsack_dp(crates, 5).crate_ids, (1,))
        v5 = day_values(crates, CAMPAIGN_DAY_MULTIPLIERS[5])
        self.assertEqual(knapsack_dp(crates, 5, v5).crate_ids, (2,))
        self.assertEqual(check_load(crates, 5, knapsack_dp(crates, 5, v5), v5), [])


class PlanLoadOnCaseTest(unittest.TestCase):
    """Module A behind the loader and validation layer, on the hand-checked fixture."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fixture_case(self):
        c = load(fx.write_csv_folder(self.dir)).cases["10-03"]
        validate_case(c)
        self.assertEqual(plan_load(c).value, 130)          # crates 2 + 3 within W = 12
        self.assertEqual(plan_load(c, "greedy").value, 130)

    def test_unusable_case_is_refused(self):
        t = fx.tables()
        t["crates"][fx.find_row(t, "crates", "10-03", 2)][3] = 0   # weight 0 breaks the contract
        c = load(fx.write_csv_folder(self.dir, t)).cases["10-03"]
        validate_case(c)
        with self.assertRaises(InvalidInputError):
            plan_load(c)

    def test_unknown_algorithm(self):
        c = load(fx.write_csv_folder(self.dir)).cases["10-03"]
        validate_case(c)
        with self.assertRaises(InvalidInputError):
            plan_load(c, "magic")


if __name__ == "__main__":
    unittest.main()
