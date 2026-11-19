"""Unit tests for Module B (route planning): Dijkstra, BFS (reachability and fewest-roads route)
and the Bellman-Ford baseline.

Hand graph = the fixture network (tests/fixtures.py), the same for cases 10-03 and 10-26:
  locations 0 D pen 0, 1 S pen 2, 2 H pen 0, 3 J pen 1, 4 S pen 4
  roads     0: 0-1 5 min, 1: 1-2 7, 2: 2-3 3, 3: 0-4 10, 4: 3-4 2;  waves [1] and [3]
A step u -> v costs minutes + penalty(v), so from 0: dist = [0, 7, 14, 17, 14].
"""
import os
import random
import tempfile
import unittest

from src.loader import load
from src.loader.master import Location, Road
from src.modules.routes import (build_network, dijkstra, bellman_ford, bfs, extract_route, cheapest_route,
                                fewest_roads_route, reachable, route_cost, check_route, check_distances,
                                storm_minutes, danger_penalty, day_closures, case_network, day_target,
                                plan_route, Route, INF)
from src.validation import InvalidInputError, validate_case
from tests import fixtures as fx
from tests.reference.route_reference import all_pairs_cost, all_pairs_roads

FIX_LOC = [Location(0, "D", 0), Location(1, "S", 2), Location(2, "H", 0), Location(3, "J", 1), Location(4, "S", 4)]
FIX_ROADS = [Road(0, 0, 1, 5, 10), Road(1, 1, 2, 7, 20), Road(2, 2, 3, 3, 5), Road(3, 0, 4, 10, 8), Road(4, 3, 4, 2, 9)]


def net_of(edges, pens, blocked=()):
    """edges [(u, v, minutes), ...] -> Network; road_no = position in the list."""
    locs = [Location(i, "D" if i == 0 else "J", p) for i, p in enumerate(pens)]
    roads = [Road(i, min(u, v), max(u, v), m, 1) for i, (u, v, m) in enumerate(edges)]
    return build_network(locs, roads, blocked)


def random_graph(rng, V):
    """Connected: random spanning tree plus extra roads; minutes 1..60, penalties from {0,1,2,4,6}."""
    pairs, edges = set(), []
    for v in range(1, V):
        u = rng.randrange(v)
        pairs.add((u, v))
        edges.append((u, v, rng.randint(1, 60)))
    for _ in range(rng.randint(0, 2 * V)):
        u, v = sorted(rng.sample(range(V), 2)) if V > 1 else (0, 0)
        if u != v and (u, v) not in pairs:
            pairs.add((u, v))
            edges.append((u, v, rng.randint(1, 60)))
    pens = [0] + [rng.choice((0, 1, 2, 4, 6)) for _ in range(V - 1)]
    return edges, pens


class FixtureGraphTest(unittest.TestCase):
    def setUp(self):
        self.net = build_network(FIX_LOC, FIX_ROADS)

    def test_dijkstra_hand_distances(self):
        self.assertEqual(dijkstra(self.net, 0).dist, [0, 7, 14, 17, 14])

    def test_routes_and_costs(self):
        s = dijkstra(self.net, 0)
        r = extract_route(self.net, s, 3)
        self.assertEqual((r.path, r.roads, r.cost), ((0, 4, 3), (3, 4), 17))   # 14 + 2 + 1, beats 0-1-2-3 (18)
        r = extract_route(self.net, s, 2)
        self.assertEqual((r.path, r.roads, r.cost), ((0, 1, 2), (0, 1), 14))
        for t in range(5):
            self.assertEqual(check_route(self.net, extract_route(self.net, s, t)), [])

    def test_costs_are_directed(self):
        # 0 -> 4 pays penalty 4 of location 4; 4 -> 0 pays penalty 0 of the HQ
        self.assertEqual(dijkstra(self.net, 0).dist[4], 14)
        self.assertEqual(dijkstra(self.net, 4).dist[0], 10)
        self.assertEqual(route_cost(self.net, (0, 4)), 14)
        self.assertEqual(route_cost(self.net, (4, 0)), 10)

    def test_source_penalty_is_not_paid(self):
        r = cheapest_route(self.net, 4, 3)
        self.assertEqual(r.cost, 3)   # 2 minutes + penalty 1 of location 3; penalty 4 of the source is not added

    def test_bellman_ford_and_bfs(self):
        self.assertEqual(bellman_ford(self.net, 0).dist, [0, 7, 14, 17, 14])
        b = bfs(self.net, 0)
        self.assertEqual(b.dist, [0, 1, 2, 2, 1])
        self.assertEqual(fewest_roads_route(self.net, 0, 3).path, (0, 4, 3))
        self.assertEqual(reachable(self.net, 0), (0, 1, 2, 3, 4))

    def test_blocked_wave_1_reroutes(self):
        net = build_network(FIX_LOC, FIX_ROADS, blocked={1})          # road 1-2 closed
        r = cheapest_route(net, 0, 2)
        self.assertEqual((r.path, r.cost), ((0, 4, 3, 2), 20))
        self.assertNotIn(1, r.roads)
        self.assertEqual(check_route(net, r), [])

    def test_blocked_wave_2_reroutes(self):
        net = build_network(FIX_LOC, FIX_ROADS, blocked={3})          # road 0-4 closed
        r = cheapest_route(net, 0, 4)
        self.assertEqual((r.path, r.cost), ((0, 1, 2, 3, 4), 24))

    def test_landslide_cut_off_gives_no_route(self):
        net = build_network(FIX_LOC, FIX_ROADS, blocked={1, 3})       # union of both waves
        self.assertEqual(reachable(net, 0), (0, 1))
        for algo in ("dijkstra", "bellman-ford"):
            r = cheapest_route(net, 0, 4, algo)
            self.assertFalse(r.found)
            self.assertIsNone(r.cost)
            self.assertEqual((r.path, r.roads), ((), ()))
            self.assertIn("not reachable", r.note)
            self.assertIn("no route", str(r))
            self.assertEqual(check_route(net, r), [])
        self.assertFalse(fewest_roads_route(net, 0, 2).found)
        self.assertEqual(cheapest_route(net, 0, 1).cost, 7)            # still reachable
        self.assertEqual(dijkstra(net, 0).dist[2:], [INF, INF, INF])

    def test_target_is_source(self):
        r = cheapest_route(self.net, 0, 0)
        self.assertEqual((r.path, r.roads, r.cost), ((0,), (), 0))
        self.assertEqual(check_route(self.net, r), [])


class TieRuleTest(unittest.TestCase):
    def test_equal_cost_routes_keep_the_lower_id(self):
        # square 0-1-3 and 0-2-3, all equal: Dijkstra pops (d, 1) before (d, 2) and keeps parent 1
        net = net_of([(0, 1, 5), (0, 2, 5), (1, 3, 5), (2, 3, 5)], [0, 0, 0, 0])
        self.assertEqual(cheapest_route(net, 0, 3).path, (0, 1, 3))
        self.assertEqual(fewest_roads_route(net, 0, 3).path, (0, 1, 3))

    def test_neighbours_in_ascending_id_regardless_of_road_order(self):
        # same square, roads listed in the opposite order: the answer must not change
        net = net_of([(2, 3, 5), (1, 3, 5), (0, 2, 5), (0, 1, 5)], [0, 0, 0, 0])
        self.assertEqual(cheapest_route(net, 0, 3).path, (0, 1, 3))
        self.assertEqual(fewest_roads_route(net, 0, 3).path, (0, 1, 3))

    def test_fewest_roads_is_not_the_cheapest(self):
        # 0-1 is slow: the cheapest route goes through 2, the fewest-roads tie still takes 1 (lower id)
        net = net_of([(0, 1, 50), (0, 2, 5), (1, 3, 5), (2, 3, 5)], [0, 0, 0, 0])
        self.assertEqual(cheapest_route(net, 0, 3).path, (0, 2, 3))
        f = fewest_roads_route(net, 0, 3)
        self.assertEqual((f.path, f.cost), ((0, 1, 3), 55))


class Trap48StyleTest(unittest.TestCase):
    """Shortest-looks-cheapest: a chain of 30 one-minute roads to T versus a 2-road detour of 60 + 60."""

    def setUp(self):
        k = 30
        edges = [(i, i + 1, 1) for i in range(k)]            # 0-1-...-30 = T
        edges += [(0, k + 1, 60), (k + 1, k, 60)]            # 0 - 31 - T
        self.net, self.T = net_of(edges, [0] * (k + 2)), k

    def test_fewest_roads_costs_four_times_the_cheapest(self):
        c, f = cheapest_route(self.net, 0, self.T), fewest_roads_route(self.net, 0, self.T)
        self.assertEqual((c.cost, len(c.roads)), (30, 30))
        self.assertEqual((f.cost, len(f.roads), f.path), (120, 2, (0, 31, 30)))
        self.assertGreaterEqual(2 * f.cost, 3 * c.cost)      # at least 1.5 x the cheapest
        self.assertEqual(bellman_ford(self.net, 0).dist[self.T], 30)

    def test_deep_map_needs_no_recursion(self):
        # a path of 3,000 locations: BFS depth 2,999, far beyond Python's recursion limit of 1,000
        V = 3000
        net = net_of([(i, i + 1, 1) for i in range(V - 1)], [0] * V)
        self.assertEqual(bfs(net, 0).dist[-1], V - 1)
        self.assertEqual(dijkstra(net, 0).dist[-1], V - 1)
        r = cheapest_route(net, 0, V - 1)
        self.assertEqual((len(r.path), check_route(net, r)), (V, []))


class RandomGraphsTest(unittest.TestCase):
    def test_against_floyd_warshall(self):
        rng = random.Random(10)   # group seed
        for trial in range(300):
            V = rng.randint(1, 25)
            edges, pens = random_graph(rng, V)
            E = len(edges)
            blocked = set(rng.sample(range(E), rng.randint(0, E // 3))) if E else set()
            net = net_of(edges, pens, blocked)
            src = rng.randrange(V)
            roads = [(i, u, v, m) for i, (u, v, m) in enumerate(edges)]
            ref = all_pairs_cost(V, roads, pens, blocked)[src]
            hops = all_pairs_roads(V, roads, blocked)[src]
            dj, bf, bs = dijkstra(net, src), bellman_ford(net, src), bfs(net, src)
            msg = f"trial {trial}: V={V} edges={edges} pens={pens} blocked={blocked} src={src}"
            self.assertEqual(dj.dist, ref, msg)
            self.assertEqual(bf.dist, ref, msg)
            self.assertEqual([h if h != INF else -1 for h in hops], bs.dist, msg)
            self.assertEqual(check_distances(net, dj), [], msg)
            self.assertEqual(check_distances(net, bf), [], msg)
            self.assertEqual(reachable(net, src), tuple(v for v in range(V) if ref[v] != INF), msg)
            for t in range(V):
                for r in (extract_route(net, dj, t), extract_route(net, bf, t), extract_route(net, bs, t)):
                    self.assertEqual(check_route(net, r), [], f"{msg} {r}")
                    self.assertTrue(all(x not in blocked for x in r.roads), msg)   # open roads only
                f = extract_route(net, bs, t)
                if f.found:
                    self.assertEqual(len(f.roads), hops[t], msg)
                    self.assertGreaterEqual(f.cost, ref[t], msg)

    def test_op_counts(self):
        rng = random.Random(10)
        edges, pens = random_graph(rng, 40)
        net = net_of(edges, pens)
        dj, bf, bs = dijkstra(net, 0), bellman_ford(net, 0), bfs(net, 0)
        E = len(edges)
        self.assertEqual(dj.ops["relaxations"], 2 * E)            # connected: every step examined once
        self.assertEqual(dj.ops["pushes"], 1 + dj.ops["improvements"])
        self.assertEqual(dj.ops["pops"], dj.ops["pushes"])
        self.assertEqual((bs.ops["visits"], bs.ops["edges"]), (40, 2 * E))
        self.assertLessEqual(bf.ops["passes"], 39)
        self.assertEqual(bf.ops["relaxations"], bf.ops["passes"] * 2 * E)
        self.assertEqual(net.ops["steps"], 2 * E)


class CheckRouteTest(unittest.TestCase):
    def setUp(self):
        self.net = build_network(FIX_LOC, FIX_ROADS, blocked={1})

    def test_blocked_road_is_reported(self):
        bad = Route("x", 0, 2, (0, 1, 2), (0, 1), 14)
        self.assertIn("road 1 is blocked today", check_route(self.net, bad))

    def test_wrong_cost_and_wrong_road_are_reported(self):
        self.assertIn("reported cost 99 but the roads cost 20",
                      check_route(self.net, Route("x", 0, 2, (0, 4, 3, 2), (3, 4, 2), 99)))
        self.assertIn("road 2 does not join 0 and 4",
                      check_route(self.net, Route("x", 0, 4, (0, 4), (2,), 14)))
        self.assertIn("path does not run from 0 to 3",
                      check_route(self.net, Route("x", 0, 3, (0, 4), (3,), 14)))

    def test_certificate_catches_a_wrong_distance(self):
        s = dijkstra(self.net, 0)
        s.dist[3] += 1
        self.assertTrue(check_distances(self.net, s))


class DayChangesTest(unittest.TestCase):
    def test_storm_and_danger(self):
        self.assertEqual([storm_minutes(m) for m in (1, 2, 3, 7, 60)], [2, 3, 5, 11, 90])
        self.assertEqual([danger_penalty(p) for p in (0, 1, 2, 4, 6)], [0, 1, 4, 8, 12])


class BoundaryAndInvalidInputTest(unittest.TestCase):
    def test_single_location(self):
        net = build_network([Location(0, "D", 0)], [])
        self.assertEqual(cheapest_route(net, 0, 0).cost, 0)
        self.assertEqual(bellman_ford(net, 0).dist, [0])
        self.assertEqual(reachable(net, 0), (0,))

    def test_invalid_inputs_raise(self):
        with self.assertRaises(InvalidInputError):
            build_network(FIX_LOC, FIX_ROADS, blocked={99})               # road does not exist
        with self.assertRaises(InvalidInputError):
            build_network(FIX_LOC, FIX_ROADS, minutes=[5, 0, 3, 10, 2])   # Dijkstra needs minutes >= 1
        with self.assertRaises(InvalidInputError):
            build_network(FIX_LOC, FIX_ROADS, penalties=[0, -1, 0, 1, 4])
        with self.assertRaises(InvalidInputError):
            build_network(FIX_LOC, FIX_ROADS[:-1] + [Road(4, 3, 3, 2, 9)])  # self-loop
        with self.assertRaises(InvalidInputError):
            build_network(FIX_LOC, FIX_ROADS + [Road(5, 0, 1, 2, 9)])       # second road 0-1
        with self.assertRaises(InvalidInputError):
            build_network([], [])
        net = build_network(FIX_LOC, FIX_ROADS)
        for bad in (5, -1, "0", True):
            with self.assertRaises(InvalidInputError):
                dijkstra(net, bad)
            with self.assertRaises(InvalidInputError):
                cheapest_route(net, 0, bad)
        with self.assertRaises(InvalidInputError):
            cheapest_route(net, 0, 1, "bfs")


class PlanRouteOnCaseTest(unittest.TestCase):
    """Module B behind the loader and validation layer, on the hand-checked fixture."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def case(self, t=None):
        c = load(fx.write_csv_folder(self.dir, t)).cases["10-03"]
        validate_case(c)
        return c

    def test_fixture_case(self):
        c = self.case()
        self.assertEqual(c.targets, (1, 2, 4))
        self.assertEqual(plan_route(c, 4).cost, 14)
        self.assertEqual(plan_route(c, 4, "bellman-ford").cost, 14)
        self.assertEqual(plan_route(c, 2, "bfs").path, (0, 1, 2))

    def test_campaign_days(self):
        c = self.case()                       # waves [[1], [3]]
        self.assertEqual([sorted(day_closures(c, d)) for d in range(1, 8)],
                         [[], [1], [3], [1], [3], [1, 3], [1, 3]])
        self.assertEqual([day_target(c, d) for d in range(1, 8)], [1, 2, 4, 1, 2, 4, 1])
        r = plan_route(c, day_target(c, 2), day=2)        # storm: 0-4 is 15 min, 4-3 3, 3-2 5
        self.assertEqual((r.path, r.cost), ((0, 4, 3, 2), 15 + 4 + 3 + 1 + 5 + 0))
        net = case_network(c, day=4)                       # penalties >= 2 doubled: [0, 4, 0, 1, 8]
        self.assertEqual(net.penalty, [0, 4, 0, 1, 8])
        self.assertEqual(plan_route(c, 1, day=4).cost, 9)  # 5 minutes + doubled penalty 4
        self.assertFalse(plan_route(c, day_target(c, 6), day=6).found)   # flood: 4 cut off
        self.assertEqual(plan_route(c, 1, day=7).cost, 7)

    def test_explicit_blocked_overrides_the_day(self):
        c = self.case()
        self.assertEqual(plan_route(c, 2, blocked={1}).cost, 20)

    def test_unusable_case_is_refused(self):
        t = fx.tables()
        t["roads"][fx.find_row(t, "roads", "10-03", 2)][4] = 0      # minutes 0 breaks the contract
        with self.assertRaises(InvalidInputError):
            plan_route(self.case(t), 2)

    def test_network_not_loaded_is_refused(self):
        c = load(fx.write_csv_folder(self.dir), sheets=("cases", "crates")).cases["10-03"]
        validate_case(c)
        with self.assertRaises(InvalidInputError):
            plan_route(c, 2)

    def test_unknown_algorithm(self):
        with self.assertRaises(InvalidInputError):
            plan_route(self.case(), 2, "magic")
        with self.assertRaises(InvalidInputError):
            day_closures(self.case(), 8)


if __name__ == "__main__":
    unittest.main()
