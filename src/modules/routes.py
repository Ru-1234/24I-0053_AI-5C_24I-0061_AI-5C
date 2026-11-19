"""Module B: route planning (which route to drive on today's map).

Problem: an undirected road network with V locations (loc_id 0..V-1, location 0 is the HQ) and
E roads, each with minutes >= 1; every location has a risk penalty >= 0; some roads are blocked
today. The directed step u -> v costs minutes(u, v) + penalty(v) (the penalty belongs to the
location entered, so costs are directed; the source's own penalty is never paid). Answer:
  * the set of locations reachable from the source over open roads;
  * a cheapest route from the source to a target and its cost, or "no route";
  * the fewest-roads route: the route found by exploring level by level from the source,
    visiting neighbours in ascending id (Section 4.4 of the statement).

Primary:   dijkstra        binary heap (our own, lazy deletion)    O((V + E) log V) time, O(V + E) memory
           bfs             iterative, explicit FIFO queue          O(V + E) time, O(V) memory
Baseline:  bellman_ford    E-step relaxation passes, stops early    O(V * E) time worst case, O(V) memory
                           when a pass changes nothing

Conventions (so every correct run gives the same route):
  * neighbours are visited in ascending loc_id (no two roads join the same pair);
  * Dijkstra pops by (distance, loc_id) and relaxes only on a strict improvement, so among
    equal-cost routes the first one found keeps its parent;
  * Bellman-Ford scans the directed steps in road_no order (u -> v, then v -> u), also strict;
    its route can differ from Dijkstra's on ties, its cost cannot;
  * blocked roads are removed when the network is built, so no algorithm can use them.
No recursion anywhere: BFS depth reaches 500+ roads on trap 48 and about 0.67 V on landslide maps.

Operation counts (graph-search family; building the adjacency lists is preprocessing):
  * Dijkstra:     "relaxations" = directed steps examined, "improvements" = distances lowered,
                  "pushes", "pops" = heap operations, "heap_comparisons" = key comparisons in the heap.
  * Bellman-Ford: "relaxations" = directed steps examined, "improvements", "passes" over all steps.
  * BFS:          "visits" = locations taken from the queue, "edges" = directed steps examined.
  * build:        "steps" = directed steps placed in the adjacency lists (preprocessing).
"""
from dataclasses import dataclass, field

from ..validation import InvalidInputError, require

INF = float("inf")

# Campaign calendar (Section 7.4). Destination index into case.targets per day, and the waves
# closed: an int i means wave (i mod number of waves) in ascending wave_no order, "all" = union.
CAMPAIGN_DAY_TARGET = {1: 0, 2: 1, 3: 2, 4: 0, 5: 1, 6: 2, 7: 0}
CAMPAIGN_DAY_WAVE = {1: None, 2: 0, 3: 1, 4: 2, 5: 3, 6: "all", 7: "all"}


def storm_minutes(m):
    """Day 2: minutes x 1.5 rounded up, in integers: ceil(3m / 2)."""
    return (3 * m + 1) // 2


def danger_penalty(p):
    """Day 4: every penalty of 2 or more is doubled."""
    return 2 * p if p >= 2 else p


# ---------------------------------------------------------------- results

@dataclass
class Network:
    """Today's map: adjacency lists of open roads, sorted by neighbour id."""
    V: int
    adj: list            # adj[u] = [(v, minutes, road_no), ...] ascending v, open roads only
    penalty: list        # penalty[v] (today's values)
    minutes: list        # minutes[road_no] (today's values, all roads)
    ends: list           # ends[road_no] = (u, v)
    blocked: frozenset   # road_nos closed today
    ops: dict = field(default_factory=dict)

    def step_cost(self, u, v, minutes):
        return minutes + self.penalty[v]


@dataclass
class Route:
    """A route from source to target. path = loc ids, roads = road_nos; empty with cost None = no route."""
    algorithm: str
    source: int
    target: int
    path: tuple
    roads: tuple
    cost: object         # int, or None when there is no route
    ops: dict = field(default_factory=dict)
    note: str = ""

    @property
    def found(self):
        return self.cost is not None

    def __str__(self):
        if not self.found:
            return f"{self.algorithm}: {self.source} -> {self.target}: no route ({self.note})"
        shown = " ".join(map(str, self.path if len(self.path) <= 12 else
                             self.path[:6] + ("...",) + self.path[-5:]))
        k = len(self.roads)
        return (f"{self.algorithm}: {self.source} -> {self.target}: cost {self.cost}, "
                f"{k} road{'' if k == 1 else 's'} [{shown}]" + (f"  ({self.note})" if self.note else ""))


@dataclass
class Search:
    """Result of one single-source search: dist (cost or roads), parent loc and parent road per location."""
    algorithm: str
    source: int
    dist: list           # INF where unreachable (for BFS: number of roads, -1 where unreachable)
    parent: list         # -1 for the source and unreachable locations
    via: list            # road_no used to enter each location, -1 if none
    ops: dict = field(default_factory=dict)

    def reachable(self):
        unreached = -1 if self.algorithm == "bfs" else INF
        return tuple(v for v, d in enumerate(self.dist) if d != unreached)


# ---------------------------------------------------------------- building today's map

def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def build_network(locations, roads, blocked=(), minutes=None, penalties=None):
    """Adjacency lists of today's open roads. Raises InvalidInputError on anything Dijkstra cannot trust.

    locations: Location records (index = loc_id); roads: Road records (index = road_no).
    blocked: road_nos closed today. minutes / penalties: today's values by road_no / loc_id
    (default: the case's own values).
    """
    locations, roads = list(locations), list(roads)
    V, E = len(locations), len(roads)
    if V < 1:
        raise InvalidInputError("the network has no locations")
    if [loc.loc_id for loc in locations] != list(range(V)):
        raise InvalidInputError("loc_id is not 0..V-1")
    if [r.road_no for r in roads] != list(range(E)):
        raise InvalidInputError("road_no is not 0..E-1")
    pen = [loc.penalty for loc in locations] if penalties is None else list(penalties)
    mins = [r.minutes for r in roads] if minutes is None else list(minutes)
    if len(pen) != V or len(mins) != E:
        raise InvalidInputError(f"{len(pen)} penalties / {len(mins)} minutes for {V} locations / {E} roads")
    for v, p in enumerate(pen):
        if not _is_int(p) or p < 0:
            raise InvalidInputError(f"location {v}: penalty {p!r} is not an integer >= 0")
    for r, m in zip(roads, mins):
        if not _is_int(m) or m < 1:
            raise InvalidInputError(f"road {r.road_no}: minutes {m!r} is not an integer >= 1")
        if not (0 <= r.u < V and 0 <= r.v < V) or r.u == r.v:
            raise InvalidInputError(f"road {r.road_no} joins {r.u} and {r.v}: not two existing locations")
    closed = frozenset(blocked)
    bad = sorted(b for b in closed if not (_is_int(b) and 0 <= b < E))
    if bad:
        raise InvalidInputError(f"blocked road(s) {bad[:5]} do not exist (E = {E})")

    adj = [[] for _ in range(V)]
    steps = 0
    for r, m in zip(roads, mins):
        if r.road_no in closed:
            continue
        adj[r.u].append((r.v, m, r.road_no))
        adj[r.v].append((r.u, m, r.road_no))
        steps += 2
    for lst in adj:
        lst.sort()  # ascending neighbour id; pairs are unique, so this is a total order
    seen = set()
    for u, lst in enumerate(adj):
        for v, _, _ in lst:
            if (u, v) in seen:
                raise InvalidInputError(f"locations {u} and {v} are joined by more than one open road")
            seen.add((u, v))
    return Network(V, adj, pen, mins, [(r.u, r.v) for r in roads], closed, {"steps": steps})


def _check_source(net, source):
    if not _is_int(source) or not (0 <= source < net.V):
        raise InvalidInputError(f"source {source!r} is not a location (V = {net.V})")


# ---------------------------------------------------------------- our binary heap (for Dijkstra)

class _MinHeap:
    """Array binary min-heap of (key, loc_id) pairs, compared as tuples. Counts key comparisons."""

    def __init__(self):
        self.a = []
        self.comparisons = 0

    def __len__(self):
        return len(self.a)

    def _less(self, i, j):
        self.comparisons += 1
        return self.a[i] < self.a[j]

    def push(self, item):
        a = self.a
        a.append(item)
        i = len(a) - 1
        while i > 0:
            p = (i - 1) // 2
            if not self._less(i, p):
                break
            a[i], a[p] = a[p], a[i]
            i = p

    def pop(self):
        a = self.a
        top, last = a[0], a.pop()
        if a:
            a[0] = last
            i, n = 0, len(a)
            while True:
                l, r, m = 2 * i + 1, 2 * i + 2, i
                if l < n and self._less(l, m):
                    m = l
                if r < n and self._less(r, m):
                    m = r
                if m == i:
                    break
                a[i], a[m] = a[m], a[i]
                i = m
        return top


# ---------------------------------------------------------------- primary: Dijkstra

def dijkstra(net, source=0):
    """Cheapest cost from source to every location (all step costs >= 1, so Dijkstra is exact).

    Lazy deletion: an improved location is pushed again; stale heap entries are skipped on pop.
    """
    _check_source(net, source)
    V, adj, pen = net.V, net.adj, net.penalty
    dist, parent, via = [INF] * V, [-1] * V, [-1] * V
    done = [False] * V
    dist[source] = 0
    heap = _MinHeap()
    heap.push((0, source))
    pushes, pops, relax, improve = 1, 0, 0, 0
    while heap:
        d, u = heap.pop()
        pops += 1
        if done[u]:
            continue  # stale entry
        done[u] = True
        for v, m, rno in adj[u]:
            relax += 1
            nd = d + m + pen[v]
            if nd < dist[v]:
                dist[v], parent[v], via[v] = nd, u, rno
                improve += 1
                heap.push((nd, v))
                pushes += 1
    ops = {"relaxations": relax, "improvements": improve, "pushes": pushes, "pops": pops,
           "heap_comparisons": heap.comparisons}
    return Search("dijkstra", source, dist, parent, via, ops)


# ---------------------------------------------------------------- baseline: Bellman-Ford

def bellman_ford(net, source=0):
    """Baseline: relax every directed step (road_no order, u->v then v->u) in passes, at most V-1
    passes, stopping after the first pass that lowers nothing. Costs are positive, so there is
    no negative cycle to detect."""
    _check_source(net, source)
    V, pen = net.V, net.penalty
    steps = []
    for rno, (a, b) in enumerate(net.ends):
        if rno in net.blocked:
            continue
        m = net.minutes[rno]
        steps.append((a, b, m, rno))
        steps.append((b, a, m, rno))
    dist, parent, via = [INF] * V, [-1] * V, [-1] * V
    dist[source] = 0
    relax = improve = passes = 0
    for _ in range(max(V - 1, 0)):
        passes += 1
        changed = False
        for u, v, m, rno in steps:
            relax += 1
            du = dist[u]
            if du == INF:
                continue
            nd = du + m + pen[v]
            if nd < dist[v]:
                dist[v], parent[v], via[v] = nd, u, rno
                improve += 1
                changed = True
        if not changed:
            break
    return Search("bellman-ford", source, dist, parent, via,
                  {"relaxations": relax, "improvements": improve, "passes": passes})


# ---------------------------------------------------------------- primary: breadth-first search

def bfs(net, source=0):
    """Level-by-level search, neighbours in ascending id, explicit queue (no recursion).

    dist[v] = number of roads on the fewest-roads route (-1 if unreachable); parent/via give that route.
    """
    _check_source(net, source)
    V, adj = net.V, net.adj
    level, parent, via = [-1] * V, [-1] * V, [-1] * V
    level[source] = 0
    queue, head = [source], 0
    edges = 0
    while head < len(queue):
        u = queue[head]
        head += 1
        for v, _, rno in adj[u]:
            edges += 1
            if level[v] < 0:
                level[v], parent[v], via[v] = level[u] + 1, u, rno
                queue.append(v)
    return Search("bfs", source, level, parent, via, {"visits": head, "edges": edges})


ALGORITHMS = {"dijkstra": dijkstra, "bellman-ford": bellman_ford, "bfs": bfs}


# ---------------------------------------------------------------- routes from a search

def route_cost(net, path):
    """Cost of a path of loc ids on today's map (steps must be open roads)."""
    lookup = {(u, v): m for u in range(net.V) for v, m, _ in net.adj[u]} if len(path) > 1 else {}
    total = 0
    for u, v in zip(path, path[1:]):
        if (u, v) not in lookup:
            raise InvalidInputError(f"no open road between {u} and {v}")
        total += lookup[(u, v)] + net.penalty[v]
    return total


def extract_route(net, search, target):
    """Follow parent pointers back from target. No route -> Route with cost None and a note."""
    if not _is_int(target) or not (0 <= target < net.V):
        raise InvalidInputError(f"target {target!r} is not a location (V = {net.V})")
    s = search.source
    unreached = -1 if search.algorithm == "bfs" else INF
    if search.dist[target] == unreached:
        return Route(search.algorithm, s, target, (), (), None, dict(search.ops),
                     "target not reachable on open roads")
    path, roads, v = [target], [], target
    while v != s:
        roads.append(search.via[v])
        v = search.parent[v]
        path.append(v)
    path.reverse()
    roads.reverse()
    cost = route_cost(net, path) if search.algorithm == "bfs" else search.dist[target]
    note = "target is the source" if target == s else ""
    return Route(search.algorithm, s, target, tuple(path), tuple(roads), cost, dict(search.ops), note)


def cheapest_route(net, source, target, algorithm="dijkstra"):
    if algorithm not in ("dijkstra", "bellman-ford"):
        raise InvalidInputError(f"unknown cheapest-route algorithm {algorithm!r}; use dijkstra or bellman-ford")
    return extract_route(net, ALGORITHMS[algorithm](net, source), target)


def fewest_roads_route(net, source, target):
    return extract_route(net, bfs(net, source), target)


def reachable(net, source=0):
    """Locations reachable from source over open roads (sorted), by BFS."""
    return bfs(net, source).reachable()


# ---------------------------------------------------------------- invariant checks

def check_route(net, route):
    """Problems with a route (empty list = valid): it starts at the source and ends at the target,
    every step uses an existing, OPEN road that joins those two locations, no location repeats,
    and the reported cost equals the recomputed cost of today's map."""
    if not route.found:
        return [] if not route.path and not route.roads else ["a 'no route' answer carries a path"]
    p, problems = route.path, []
    if not p or p[0] != route.source or p[-1] != route.target:
        problems.append(f"path does not run from {route.source} to {route.target}")
    if len(route.roads) != len(p) - 1:
        problems.append(f"{len(p)} locations but {len(route.roads)} roads")
        return problems
    if len(set(p)) != len(p):
        problems.append("a location is visited twice")
    E = len(net.ends)
    total = 0
    for (u, v), rno in zip(zip(p, p[1:]), route.roads):
        if not (0 <= rno < E):
            problems.append(f"road {rno} does not exist")
            continue
        if rno in net.blocked:
            problems.append(f"road {rno} is blocked today")
        if set(net.ends[rno]) != {u, v}:
            problems.append(f"road {rno} does not join {u} and {v}")
        total += net.minutes[rno] + net.penalty[v]
    if not problems and total != route.cost:
        problems.append(f"reported cost {route.cost} but the roads cost {total}")
    return problems


def check_distances(net, search):
    """Optimality certificate for a cheapest-cost search, in O(V + E):
    dist[source] = 0; no open step u->v has dist[u] + cost < dist[v] (nothing can be improved);
    every other reached v has its parent step tight (dist[v] = dist[parent] + cost);
    and the reached set equals the BFS reachable set."""
    d, s, problems = search.dist, search.source, []
    if d[s] != 0:
        problems.append(f"dist[source] = {d[s]}")
    for u in range(net.V):
        if d[u] == INF:
            continue
        for v, m, _ in net.adj[u]:
            if d[u] + m + net.penalty[v] < d[v]:
                problems.append(f"step {u}->{v} would lower dist[{v}] from {d[v]}")
                break
        if u != s:
            pu, rno = search.parent[u], search.via[u]
            if pu < 0 or rno < 0 or set(net.ends[rno]) != {pu, u} or rno in net.blocked \
                    or d[pu] + net.minutes[rno] + net.penalty[u] != d[u]:
                problems.append(f"location {u}: parent step is not tight")
        if len(problems) >= 5:
            break
    if tuple(v for v in range(net.V) if d[v] != INF) != reachable(net, s):
        problems.append("reached set differs from the BFS reachable set")
    return problems


# ---------------------------------------------------------------- case entry points

def day_closures(case, day=None):
    """Road_nos blocked on a campaign day (None or 1: none; 2-5: one wave; 6-7: union of all waves)."""
    if day is None:
        return frozenset()
    if day not in CAMPAIGN_DAY_WAVE:
        raise InvalidInputError(f"campaign day {day!r} is not 1..7")
    w = CAMPAIGN_DAY_WAVE[day]
    if w is None or not case.waves:
        return frozenset()
    if w == "all":
        return frozenset(r for wave in case.waves for r in wave)
    return frozenset(case.waves[w % len(case.waves)])


def case_network(case, day=None, blocked=None):
    """Today's map for a validated case. day applies the campaign changes (Day 2 storm minutes,
    Day 4 doubled penalties, the day's closures); blocked overrides the closures."""
    require(case, "B")
    closed = day_closures(case, day) if blocked is None else frozenset(blocked)
    minutes = [storm_minutes(r.minutes) if day == 2 else r.minutes for r in case.roads]
    pens = [danger_penalty(loc.penalty) if day == 4 else loc.penalty for loc in case.locations]
    return build_network(case.locations, case.roads, closed, minutes, pens)


def day_target(case, day):
    return case.targets[CAMPAIGN_DAY_TARGET[day]]


def plan_route(case, target, algorithm="dijkstra", day=None, blocked=None, source=0):
    """Run Module B on a case: the cheapest (dijkstra / bellman-ford) or fewest-roads (bfs) route."""
    if algorithm not in ALGORITHMS:
        raise InvalidInputError(f"unknown Module B algorithm {algorithm!r}; use one of {sorted(ALGORITHMS)}")
    net = case_network(case, day, blocked)
    return extract_route(net, ALGORITHMS[algorithm](net, source), target)
