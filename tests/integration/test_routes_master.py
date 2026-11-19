"""Module B end to end: the `route` command, and the master dataset (reference distances on tier S,
campaign days on the seed-10 samples, landslide cut-offs, trap 48).

The master tests run only when data/master/cases.csv exists (the CSVs are not in the repository).
"""
import contextlib
import io
import os
import tempfile
import unittest

from src.loader import load, load_index, sample_ids
from src.main import main
from src.modules.routes import (case_network, dijkstra, bellman_ford, bfs, extract_route, check_route,
                                check_distances, day_closures, day_target, plan_route, INF)
from src.validation import validate_case
from tests import fixtures as fx
from tests.reference.route_reference import all_pairs_cost, all_pairs_roads

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))
B_SHEETS = ("cases", "locations", "roads", "waves")


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class RouteCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def test_route_one_case(self):
        code, out, _ = run_cli(["route", "--case", "10-03", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0, out)
        self.assertIn("Reachable from the HQ: 5/5 locations", out)
        self.assertIn("dijkstra: 0 -> 2: cost 14, 2 roads [0 1 2]", out)
        self.assertIn("dijkstra: 0 -> 4: cost 14, 1 road [0 4]", out)
        self.assertIn("optimality certificate: OK", out)
        self.assertIn("same distances", out)
        self.assertEqual(out.count("check: OK"), 9)      # 3 targets x (dijkstra, bellman-ford, bfs)

    def test_flood_day_cuts_off_the_destination(self):
        code, out, _ = run_cli(["route", "--case", "10-03", "--day", "6", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0, out)
        self.assertIn("Blocked today: 2 roads [1, 3]", out)
        self.assertIn("Reachable from the HQ: 2/5 locations", out)
        self.assertIn("dijkstra: 0 -> 4: no route", out)
        self.assertIn("trip skipped", out)

    def test_dearer_fewest_roads_route_is_shown(self):
        t = fx.tables()
        t["roads"][fx.find_row(t, "roads", "10-03", 3)][4] = 60    # road 0-4 now 60 minutes
        folder = fx.write_csv_folder(self.dir, t)
        code, out, _ = run_cli(["route", "--case", "10-03", "--target", "4", "--data", folder])
        self.assertEqual(code, 0, out)
        self.assertIn("dijkstra: 0 -> 4: cost 24, 4 roads [0 1 2 3 4]", out)
        self.assertIn("fewest roads bfs: 0 -> 4: cost 64, 1 road [0 4]", out)
        self.assertIn("costs 2.67 x the cheapest", out)
        code, out, _ = run_cli(["route", "--check", "--data", folder])
        self.assertEqual(code, 0, out)
        self.assertIn("dearer than cheapest:   1/2 cases", out)

    def test_check_command(self):
        code, out, _ = run_cli(["route", "--check", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0, out)
        self.assertIn("certificate holds:          2/2 cases", out)
        self.assertIn("all routes valid (open roads, right cost):      2/2 cases", out)
        self.assertIn("4/4 maps", out)

    def test_check_skips_an_unusable_network(self):
        t = fx.tables()
        t["roads"][fx.find_row(t, "roads", "10-26", 2)][4] = 0      # minutes 0: Dijkstra would be wrong
        code, out, _ = run_cli(["route", "--check", "--data", fx.write_csv_folder(self.dir, t)])
        self.assertEqual(code, 0, out)
        self.assertIn("1/1 cases", out)
        self.assertIn("1 skipped (network data unusable)", out)

    def test_unknown_case_and_target_are_errors_not_crashes(self):
        folder = fx.write_csv_folder(self.dir)
        code, _, err = run_cli(["route", "--case", "99-99", "--data", folder])
        self.assertEqual(code, 1)
        self.assertIn("99-99", err)
        code, _, err = run_cli(["route", "--case", "10-03", "--target", "9", "--data", folder])
        self.assertEqual(code, 1)
        self.assertIn("target 9", err)


def _roads_tuples(case):
    return [(r.road_no, r.u, r.v, r.minutes) for r in case.roads]


@unittest.skipUnless(HAVE_MASTER, "master dataset not present in data/master/")
class MasterModuleBTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = load_index(MASTER)
        cls.s_ids = index.ids_of_tier("S")
        cls.samples = [cid for t in ("S", "M", "L", "X") for cid in sample_ids(index, t, 5)]
        cls.trap48 = [c for c in index.order if index.cases[c].case_no == 48]
        cls.slide = [c for c in index.order if index.cases[c].case_no % 6 == 4 and index.cases[c].case_no < 46]
        ids = list(dict.fromkeys(cls.s_ids + cls.samples + cls.trap48 + cls.slide))
        cls.ds = load(MASTER, case_ids=ids, sheets=B_SHEETS)   # one read of the network files
        for cid in ids:
            validate_case(cls.ds.cases[cid])

    def test_tier_s_against_floyd_warshall(self):
        """Every tier-S case, open map and all waves closed: Dijkstra = Bellman-Ford = Floyd-Warshall,
        BFS levels = fewest roads, and every route is valid and uses open roads only."""
        wrong = []
        for cid in self.s_ids:
            c = self.ds.cases[cid]
            pens = [loc.penalty for loc in c.locations]
            for closed in (frozenset(), day_closures(c, 6)):
                net = case_network(c, blocked=closed)
                ref = all_pairs_cost(net.V, _roads_tuples(c), pens, closed)[0]
                hops = [h if h != INF else -1 for h in all_pairs_roads(net.V, _roads_tuples(c), closed)[0]]
                d, bf, b = dijkstra(net, 0), bellman_ford(net, 0), bfs(net, 0)
                if d.dist != ref or bf.dist != ref or b.dist != hops:
                    wrong.append((cid, sorted(closed), "distances"))
                for t in c.targets:
                    for s in (d, bf, b):
                        problems = check_route(net, extract_route(net, s, t))
                        if problems:
                            wrong.append((cid, sorted(closed), t, s.algorithm, problems))
        self.assertEqual(wrong, [], f"{len(wrong)} problems: {wrong[:10]}")

    def test_tier_s_campaign_days_use_open_roads(self):
        """On every tier-S case and every campaign day, the route to the day's destination is valid
        on that day's map (closures, storm minutes, doubled penalties) and avoids every blocked road."""
        wrong = []
        for cid in self.s_ids:
            c = self.ds.cases[cid]
            for day in range(1, 8):
                net = case_network(c, day)
                r = extract_route(net, dijkstra(net, 0), day_target(c, day))
                problems = check_route(net, r) + [f"uses blocked road {x}" for x in r.roads if x in net.blocked]
                if problems:
                    wrong.append((cid, day, problems))
        self.assertEqual(wrong, [], f"{len(wrong)} problems: {wrong[:10]}")

    def test_seed_10_samples(self):
        """Seed-10 samples of every tier, every campaign day: the Dijkstra certificate holds, the routes are
        valid, and on day 1 Bellman-Ford gives the same distances (identical inputs for the baseline)."""
        for cid in self.samples:
            c = self.ds.cases[cid]
            for day in range(1, 8):
                net = case_network(c, day)
                d, b = dijkstra(net, 0), bfs(net, 0)
                self.assertEqual(check_distances(net, d), [], f"{cid} day {day}")
                t = day_target(c, day)
                for s in (d, b):
                    self.assertEqual(check_route(net, extract_route(net, s, t)), [], f"{cid} day {day} {s.algorithm}")
                if day == 1:
                    self.assertEqual(bellman_ford(net, 0).dist, d.dist, cid)

    def test_landslide_cut_off(self):
        """Scenario 5 (landslide corridor): after all waves the 'no route' answers of Dijkstra and BFS agree
        with the reachable set on every case, and at least one case cuts off a target."""
        self.assertTrue(self.slide)
        cut_cases = 0
        for cid in self.slide:
            c = self.ds.cases[cid]
            net = case_network(c, day=6)           # union of all waves
            d, b = dijkstra(net, 0), bfs(net, 0)
            self.assertEqual(check_distances(net, d), [], cid)
            reach = set(b.reachable())
            cut = [t for t in c.targets if t not in reach]
            for t in c.targets:
                self.assertEqual(plan_route(c, t, day=6).found, t in reach, f"{cid} target {t}")
                self.assertEqual(plan_route(c, t, "bfs", day=6).found, t in reach, f"{cid} target {t}")
            cut_cases += bool(cut)
        self.assertGreater(cut_cases, 0, f"no landslide case cuts off a target ({len(self.slide)} cases)")

    def test_trap_48_shortest_looks_cheapest(self):
        """Trap 48: on every case the fewest-roads route has the fewest roads and never costs less than the
        cheapest; the cheapest is certified optimal. At least one case shows a fewest-roads route of at
        least 1.5 x the cheapest cost, and a BFS distance of at least 500 roads (no recursion needed)."""
        self.assertTrue(self.trap48)
        ratio_cases = deep_cases = 0
        for cid in self.trap48:
            c = self.ds.cases[cid]
            net = case_network(c)
            d, b = dijkstra(net, 0), bfs(net, 0)
            self.assertEqual(check_distances(net, d), [], cid)
            hit = False
            for t in c.targets:
                cheap, few = extract_route(net, d, t), extract_route(net, b, t)
                self.assertEqual(check_route(net, few), [], f"{cid} target {t}")
                self.assertEqual(len(few.roads), b.dist[t], f"{cid} target {t}")
                self.assertLessEqual(len(few.roads), len(cheap.roads), f"{cid} target {t}")
                self.assertGreaterEqual(few.cost, cheap.cost, f"{cid} target {t}")
                hit |= 2 * few.cost >= 3 * cheap.cost
            ratio_cases += hit
            far = max(range(net.V), key=lambda v: b.dist[v])
            deep_cases += max(bfs(net, far).dist) >= 500
        self.assertGreater(ratio_cases, 0, f"no trap-48 case has a fewest-roads route >= 1.5 x the cheapest")
        self.assertGreater(deep_cases, 0, f"no trap-48 case has a BFS distance >= 500 roads")


if __name__ == "__main__":
    unittest.main()
