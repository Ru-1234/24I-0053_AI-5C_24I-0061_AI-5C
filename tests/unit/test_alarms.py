"""Unit tests for Module D (emergency queue): binary heap, list-scan baseline and bucket queue."""
import os
import random
import tempfile
import unittest

from src.loader import load
from src.loader.master import Alarm
from src.modules.alarms import (binary_heap, list_scan, bucket_queue, arrival_order, urgency_key,
                                check_dispatch, summary, day_alarms, dispatch_alarms, Dispatch,
                                ALGORITHMS, CAMPAIGN_DAY_ALARM)
from src.validation import InvalidInputError, validate_case
from tests import fixtures as fx
from tests.reference.queue_reference import release_order

FIX = [Alarm(1, 0, 5), Alarm(2, 0, 9), Alarm(3, 2, 1)]     # the fixture's incidents (both cases)


def random_alarms(rng, n, span, shuffle=True):
    ticks = sorted(rng.randint(0, span) for _ in range(n))
    out = [Alarm(i + 1, t, rng.randint(1, 10)) for i, t in enumerate(ticks)]
    if shuffle:
        rng.shuffle(out)
    return out


class HandExampleTest(unittest.TestCase):
    def test_fixture_stream(self):
        # tick 0: alarms 1 (p5) and 2 (p9) wait -> 2; tick 1: 1; tick 2: 3 arrives -> 3
        for algo in ALGORITHMS.values():
            d = algo(FIX)
            self.assertEqual(d.releases(), [(0, 2), (1, 1), (2, 3)], d.algorithm)
            self.assertEqual(check_dispatch(FIX, d), [])

    def test_priority_beats_arrival(self):
        alarms = [Alarm(1, 0, 3), Alarm(2, 0, 3), Alarm(3, 1, 10), Alarm(4, 1, 1)]
        for algo in ALGORITHMS.values():
            self.assertEqual(algo(alarms).order, (1, 3, 2, 4))

    def test_tie_on_priority_goes_to_the_earlier_tick(self):
        # all priority 7; 3 arrives first (tick 0) although its id is the largest
        alarms = [Alarm(1, 1, 7), Alarm(2, 1, 7), Alarm(3, 0, 7)]
        for algo in ALGORITHMS.values():
            self.assertEqual(algo(alarms).releases(), [(0, 3), (1, 1), (2, 2)])

    def test_tie_on_priority_and_tick_goes_to_the_lower_id(self):
        alarms = [Alarm(5, 0, 4), Alarm(2, 0, 4), Alarm(9, 0, 4), Alarm(1, 0, 3)]
        for algo in ALGORITHMS.values():
            self.assertEqual(algo(alarms).order, (2, 5, 9, 1))

    def test_urgency_key_is_the_statement_order(self):
        a, b = Alarm(1, 4, 8), Alarm(2, 0, 7)
        self.assertLess(urgency_key(a), urgency_key(b))            # priority first
        self.assertLess(urgency_key(Alarm(9, 1, 5)), urgency_key(Alarm(1, 2, 5)))   # then tick
        self.assertLess(urgency_key(Alarm(1, 2, 5)), urgency_key(Alarm(2, 2, 5)))   # then id

    def test_idle_gap_and_clock_jump(self):
        alarms = [Alarm(1, 0, 2), Alarm(2, 10, 9), Alarm(3, 10, 9)]
        for algo in ALGORITHMS.values():
            d = algo(alarms)
            self.assertEqual(d.releases(), [(0, 1), (10, 2), (11, 3)])
            self.assertEqual(d.ops["idle_ticks"], 9)

    def test_first_release_is_at_the_first_arrival(self):
        d = binary_heap([Alarm(1, 7, 1)])
        self.assertEqual(d.releases(), [(7, 1)])
        self.assertEqual(d.ops["idle_ticks"], 0)

    def test_backlog_carries_past_the_last_arrival(self):
        alarms = [Alarm(i, 0, 5) for i in range(1, 6)]       # five alarms at once, one per tick
        d = list_scan(alarms)
        self.assertEqual(d.ticks, (0, 1, 2, 3, 4))
        s = summary(alarms, d)
        self.assertEqual((s["waiting_at_last_arrival"], s["peak"], s["max_wait"]), (4, 5, 4))
        self.assertEqual(s["max_wait_alarm"].alarm_id, 5)


class AgainstReferenceTest(unittest.TestCase):
    def test_random_streams(self):
        rng = random.Random(10)  # group seed
        for trial in range(500):
            n = rng.randint(0, 60)
            alarms = random_alarms(rng, n, rng.choice((0, 5, 30, 120)))
            ref = release_order(alarms)
            for algo in ALGORITHMS.values():
                d = algo(alarms)
                self.assertEqual(d.releases(), ref, f"trial {trial} {d.algorithm}: {alarms}")
                self.assertEqual(check_dispatch(alarms, d), [], f"trial {trial} {d.algorithm}")

    def test_heavy_ties_and_backlog(self):
        rng = random.Random(46)
        alarms = [Alarm(i + 1, i // 2, rng.choice((7, 8))) for i in range(400)]   # 2 per tick, 2 priorities
        ref = release_order(alarms)
        for algo in ALGORITHMS.values():
            self.assertEqual(algo(alarms).releases(), ref)


class OpCountTest(unittest.TestCase):
    def test_list_scan_compares_q_minus_one_per_release(self):
        alarms = [Alarm(i, 0, 1 + i % 10) for i in range(1, 51)]       # all present at tick 0
        d = list_scan(alarms)
        self.assertEqual(d.ops["comparisons"], sum(q - 1 for q in range(50, 0, -1)))
        self.assertEqual(d.ops["peak"], 50)

    def test_heap_comparisons_are_logarithmic(self):
        rng = random.Random(10)
        alarms = random_alarms(rng, 2000, 0, shuffle=False)            # 2,000 waiting at once
        d = binary_heap(alarms)
        # each push <= log2(q) and each pop <= 2 log2(q) comparisons (log2(2000) < 11)
        self.assertLessEqual(d.ops["comparisons"], 2000 * 11 + 2000 * 22)
        self.assertLess(d.ops["comparisons"], list_scan(alarms).ops["comparisons"] / 20)

    def test_bucket_looks_at_most_ten_queues(self):
        rng = random.Random(10)
        alarms = random_alarms(rng, 500, 300, shuffle=False)
        d = bucket_queue(alarms)
        self.assertLessEqual(d.ops["comparisons"], 10 * 500)
        self.assertGreaterEqual(d.ops["comparisons"], 500)

    def test_counts_are_reported_and_equal_across_runs(self):
        for algo in ALGORITHMS.values():
            a, b = algo(FIX), algo(FIX)
            self.assertEqual(a.ops, b.ops)
            for k in ("comparisons", "pushes", "pops", "peak", "idle_ticks", "sort_comparisons"):
                self.assertIn(k, a.ops)
            self.assertEqual((a.ops["pushes"], a.ops["pops"]), (3, 3))


class ArrivalOrderTest(unittest.TestCase):
    def test_ordered_input_is_not_sorted_again(self):
        ops = {}
        out = arrival_order(FIX, ops)
        self.assertEqual([a.alarm_id for a in out], [1, 2, 3])
        self.assertEqual(ops["sort_comparisons"], 2)                   # n - 1 checks only

    def test_unordered_input_is_merge_sorted(self):
        rng = random.Random(10)
        alarms = random_alarms(rng, 300, 50)
        ops = {}
        out = arrival_order(alarms, ops)
        self.assertEqual(out, sorted(alarms, key=lambda a: (a.tick, a.alarm_id)))
        self.assertGreater(ops["sort_comparisons"], 299)

    def test_shuffled_input_gives_the_same_answer(self):
        rng = random.Random(10)
        alarms = random_alarms(rng, 200, 80, shuffle=False)
        mixed = alarms[:]
        rng.shuffle(mixed)
        for algo in ALGORITHMS.values():
            self.assertEqual(algo(alarms).releases(), algo(mixed).releases())


class CheckDispatchTest(unittest.TestCase):
    def setUp(self):
        self.good = binary_heap(FIX)

    def test_wrong_order_is_reported(self):
        bad = Dispatch("x", (1, 2, 3), (0, 1, 2))
        self.assertTrue(any("more urgent" in p for p in check_dispatch(FIX, bad)))

    def test_missing_duplicate_and_unknown(self):
        self.assertTrue(check_dispatch(FIX, Dispatch("x", (2, 1), (0, 1))))
        self.assertTrue(check_dispatch(FIX, Dispatch("x", (2, 2, 3), (0, 1, 2))))
        self.assertTrue(check_dispatch(FIX, Dispatch("x", (2, 1, 7), (0, 1, 2))))

    def test_two_in_one_tick_and_early_release(self):
        self.assertTrue(check_dispatch(FIX, Dispatch("x", (2, 1, 3), (0, 0, 2))))
        self.assertTrue(check_dispatch(FIX, Dispatch("x", (2, 3, 1), (0, 1, 2))))   # 3 arrives at tick 2

    def test_idle_tick_while_waiting(self):
        problems = check_dispatch(FIX, Dispatch("x", (2, 1, 3), (0, 2, 3)))
        self.assertTrue(any("unanswered" in p for p in problems), problems)

    def test_valid_answer(self):
        self.assertEqual(check_dispatch(FIX, self.good), [])


class BoundaryAndInvalidInputTest(unittest.TestCase):
    def test_no_alarms(self):
        for algo in ALGORITHMS.values():
            d = algo([])
            self.assertEqual((d.order, d.ticks, d.note), ((), (), "no alarms"))
            self.assertEqual(check_dispatch([], d), [])

    def test_single_alarm(self):
        for algo in ALGORITHMS.values():
            self.assertEqual(algo([Alarm(4, 3, 10)]).releases(), [(3, 4)])

    def test_invalid_inputs_raise(self):
        for bad in ([Alarm(1, 0, 0)], [Alarm(1, 0, 11)], [Alarm(1, -1, 5)],
                    [Alarm(1, 0, 5), Alarm(1, 2, 5)], [Alarm(1, 0.5, 5)], [Alarm(True, 0, 5)],
                    [Alarm(1, 0, "5")]):
            for algo in ALGORITHMS.values():
                with self.assertRaises(InvalidInputError, msg=f"{algo.__name__} {bad}"):
                    algo(bad)


class CaseEntryPointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        folder = fx.write_csv_folder(os.path.join(cls.tmp.name, "m"))
        cls.case = load(folder).cases["10-03"]
        validate_case(cls.case)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_fixture_case(self):
        for algo in ALGORITHMS:
            self.assertEqual(dispatch_alarms(self.case, algo).order, (2, 1, 3))

    def test_campaign_days_add_one_alarm(self):
        self.assertEqual(CAMPAIGN_DAY_ALARM, {2: 9, 5: 10})
        for day in range(1, 8):
            alarms = day_alarms(self.case, day)
            d = dispatch_alarms(self.case, "binary-heap", day)
            self.assertEqual(check_dispatch(alarms, d), [])
            if day == 2:     # priority 9 at tick 0 ties with alarm 2 (p9, tick 0): the lower id wins
                self.assertEqual(alarms[2], Alarm(4, 0, 9))
                self.assertEqual(d.order, (2, 4, 1, 3))
            elif day == 5:   # priority 10 goes first
                self.assertEqual(d.order, (4, 2, 1, 3))
            else:
                self.assertEqual(d.order, (2, 1, 3))
        ops = {}
        arrival_order(day_alarms(self.case, 5), ops)     # the extra alarm keeps (tick, id) order: no sort
        self.assertEqual(ops["sort_comparisons"], 3)

    def test_bad_day_and_unknown_algorithm(self):
        with self.assertRaises(InvalidInputError):
            day_alarms(self.case, 8)
        with self.assertRaises(InvalidInputError):
            dispatch_alarms(self.case, "quicksort")

    def test_unusable_case_is_refused(self):
        t = fx.tables()
        t["incidents"][fx.find_row(t, "incidents", "10-03", 2)][3] = 12    # priority 12
        folder = fx.write_csv_folder(os.path.join(self.tmp.name, "bad"), t)
        case = load(folder).cases["10-03"]
        validate_case(case)
        with self.assertRaises(InvalidInputError):
            dispatch_alarms(case)


if __name__ == "__main__":
    unittest.main()
