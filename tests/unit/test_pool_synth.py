"""Pooling of master data (Section 4.3) and synthetic road networks, on the hand-checked fixture."""
import os
import tempfile
import unittest

from src.bench import (consecutive_ids, pool_crates, pool_alarms, pool_log, pool_reports, PoolError,
                       synthetic_network, hop_depth)
from src.loader import load, load_index
from src.modules.routes import build_network, bfs, dijkstra, check_distances
from src.validation import InvalidInputError
from tests import fixtures as fx


def fixture_cases(edit=None):
    t = fx.tables()
    if edit:
        edit(t)
    d = tempfile.mkdtemp()
    fx.write_csv_folder(d, t)
    ds = load(d)
    return d, [ds.cases[cid] for cid in load_index(d).order]


class TestPool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder, cls.cases = fixture_cases()   # 10-03 then 10-26, 3 crates / 3 alarms each

    def test_consecutive_ids(self):
        idx = load_index(self.folder)
        self.assertEqual(consecutive_ids(idx, "10-03", 2), ["10-03", "10-26"])
        with self.assertRaises(PoolError):
            consecutive_ids(idx, "10-26", 2)
        with self.assertRaises(PoolError):
            consecutive_ids(idx, "99-99", 1)

    def test_crates_appended_and_renumbered(self):
        p = pool_crates(self.cases)
        self.assertEqual([c.crate_id for c in p], [1, 2, 3, 4, 5, 6])
        self.assertEqual([c.weight for c in p], [5, 4, 6, 5, 4, 6])
        self.assertEqual([c.serial for c in p[:3]], [10000001, 10000002, 10000003])
        self.assertEqual(len(pool_crates(self.cases, 4)), 4)
        with self.assertRaises(PoolError):
            pool_crates(self.cases, 7)
        with self.assertRaises(PoolError):
            pool_crates(self.cases, 0)

    def test_alarm_ticks_shifted_past_previous_case(self):
        # each case: alarms at ticks 0, 0, 2 -> second case starts at tick 3
        p = pool_alarms(self.cases)
        self.assertEqual([a.alarm_id for a in p], [1, 2, 3, 4, 5, 6])
        self.assertEqual([a.tick for a in p], [0, 0, 2, 3, 3, 5])
        self.assertEqual([a.priority for a in p], [5, 9, 1, 5, 9, 1])
        ticks = [a.tick for a in p]
        self.assertEqual(ticks, sorted(ticks))

    def test_logs_and_reports_joined_by_underscore(self):
        self.assertEqual(pool_log(self.cases), "ABAB_ABA-9_ABAB_ABA-9")
        self.assertEqual(pool_log(self.cases, 12), "ABAB_ABA-9_A")
        self.assertEqual(pool_reports(self.cases), ("KITTEN_KITTEN", "SITTING_SITTING"))
        self.assertEqual(pool_reports(self.cases, 3), ("KIT", "SIT"))
        with self.assertRaises(PoolError):
            pool_log(self.cases, 100)

    def test_unusable_case_is_refused(self):
        def bad(t):
            t["crates"][fx.find_row(t, "crates", "10-26", 1)][3] = 0      # weight 0 breaks the crates contract
        _, cases = fixture_cases(bad)
        with self.assertRaises(InvalidInputError):
            pool_crates(cases)
        self.assertEqual(len(pool_log(cases)), 21)           # other data parts still pool


class TestSynth(unittest.TestCase):
    def check_map(self, V, extra, window):
        locs, roads = synthetic_network(V, extra=extra, window=window, seed=10)
        self.assertEqual([l.loc_id for l in locs], list(range(V)))
        self.assertEqual((locs[0].type, locs[0].penalty), ("D", 0))
        self.assertTrue(all(l.penalty in (0, 1, 2, 4, 6) for l in locs))
        self.assertEqual([r.road_no for r in roads], list(range(len(roads))))
        self.assertTrue(all(r.u < r.v and 1 <= r.minutes <= 60 for r in roads))
        self.assertEqual(len({(r.u, r.v) for r in roads}), len(roads))
        self.assertEqual(len(roads), V - 1 + round(extra * (V - 1)))
        if window is not None:
            self.assertTrue(all(r.v - r.u <= 2 * window for r in roads))
        net = build_network(locs, roads)                     # accepted by Module B as is
        self.assertEqual(bfs(net).ops["visits"], V)           # connected
        self.assertEqual(check_distances(net, dijkstra(net)), [])
        return net, roads

    def test_corridor_and_random_maps(self):
        deep, roads = self.check_map(2000, 0.5, 8)
        shallow, _ = self.check_map(2000, 0.5, None)
        self.assertGreater(hop_depth(deep), 2000 // 20)      # a long band
        self.assertLess(hop_depth(shallow), 40)              # about e ln V
        # roads are shuffled: road_no order is not the tree order
        self.assertNotEqual([r.v for r in roads[:50]], sorted(r.v for r in roads[:50]))

    def test_deterministic_and_seed_dependent(self):
        self.assertEqual(synthetic_network(300, seed=10), synthetic_network(300, seed=10))
        self.assertNotEqual(synthetic_network(300, seed=10), synthetic_network(300, seed=11))

    def test_small_and_invalid(self):
        locs, roads = synthetic_network(2, extra=5, window=None)
        self.assertEqual(len(roads), 1)                      # only one pair exists
        self.check_map(3, 0.0, 1)
        for bad in (dict(V=1), dict(V=10, extra=-1), dict(V=10, window=0)):
            with self.assertRaises(ValueError):
                synthetic_network(**bad)


if __name__ == "__main__":
    unittest.main()
