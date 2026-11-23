"""Fault injection (statement 7.2): small, realistic bugs put into a copy of our code, and the
checks that must catch them.

Each fault replaces ONE exact line of a module with a wrong version. The original file is never
changed: load_mutant() compiles the changed source into a separate module object in memory, and
inject.py copies src/ and tests/ to a temporary folder before changing anything.

A detector runs a module (original or mutant) against a trusted reference and returns the list of
cases where the module is wrong. On the original it must return [], on the mutant at least one.
"""
import os
import random
import sys
import types
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@dataclass(frozen=True)
class Fault:
    name: str
    module: str          # dotted name of the module that is changed
    original: str        # the exact line (stripped) that is replaced; must occur once
    mutant: str          # the wrong version
    what: str            # what the bug means
    unit_tests: tuple    # test modules that inject.py runs against the faulty copy

    @property
    def path(self):
        return os.path.join(ROOT, *self.module.split(".")) + ".py"


FAULTS = (
    Fault("A-loop-bound", "src.modules.inventory",
          "for c in range(W, w - 1, -1):",
          "for c in range(W, w, -1):",
          "Module A: the DP capacity loop stops one cell early, so a crate is never tried at the "
          "capacity equal to its own weight (an off-by-one in the loop bound)",
          ("tests.unit.test_inventory",)),
    Fault("D-tie-rule-reversed", "src.modules.alarms",
          "return (-a.priority, a.tick, a.alarm_id)",
          "return (-a.priority, -a.tick, -a.alarm_id)",
          "Module D: among alarms of equal priority the LATEST arrival (and then the highest id) is "
          "released first, the reverse of the statement's urgency order",
          ("tests.unit.test_alarms",)),
    Fault("B-penalty-on-source", "src.modules.routes",
          "nd = d + m + pen[v]",
          "nd = d + m + pen[u]",
          "Module B: Dijkstra charges the penalty of the location LEFT instead of the location "
          "entered, so the source's penalty is paid and the target's is not",
          ("tests.unit.test_routes",)),
    Fault("E-failure-function", "src.modules.radio",
          "fail[q] = k",
          "fail[q] = 0",
          "Module E: the KMP failure function forgets every border (all entries 0), so after a "
          "mismatch or a full match the scan restarts from the beginning of the phrase and misses "
          "matches that start inside a partial match (overlaps included)",
          ("tests.unit.test_radio",)),
)

BY_NAME = {f.name: f for f in FAULTS}


def faulty_source(fault):
    """The module's source with the fault in it. Raises if the original line is not there exactly once
    (then the code changed and the fault must be updated, so it can never silently test nothing)."""
    with open(fault.path, encoding="utf-8") as f:
        text = f.read()
    n = text.count(fault.original)
    if n != 1:
        raise LookupError(f"{fault.name}: the line {fault.original!r} occurs {n} times in {fault.path}")
    return text.replace(fault.original, fault.mutant)


def load_mutant(fault):
    """Compile the faulty source as a separate module (same package, so relative imports work)."""
    package = fault.module.rsplit(".", 1)[0]
    __import__(package)
    name = f"{package}._mutant_{fault.module.rsplit('.', 1)[1]}"
    mod = types.ModuleType(name)
    mod.__package__ = package
    mod.__file__ = fault.path
    sys.modules[name] = mod            # dataclasses look the module up while the class is built
    try:
        exec(compile(faulty_source(fault), f"{fault.path} [{fault.name}]", "exec"), mod.__dict__)
    finally:
        del sys.modules[name]
    return mod


def load_original(fault):
    __import__(fault.module)
    return sys.modules[fault.module]


# ---------------------------------------------------------------- detectors

def detect_knapsack(inventory, trials=300):
    """Module A against exhaustive search on random small inputs (seed 10)."""
    from src.loader.master import Crate
    from tests.reference.brute_force import best_load_value
    rng, wrong = random.Random(10), []
    for t in range(trials):
        n = rng.randint(1, 10)
        pairs = [(rng.randint(1, 15), rng.randint(1, 60)) for _ in range(n)]
        W = rng.randint(0, 50)
        crates = [Crate(i + 1, 0, w, v, 0, 10_000_000 + i) for i, (w, v) in enumerate(pairs)]
        ref = best_load_value([w for w, _ in pairs], [v for _, v in pairs], W)
        got = inventory.knapsack_dp(crates, W).value
        if got != ref:
            wrong.append((t, pairs, W, got, ref))
    return wrong


def detect_queue(alarms_module, trials=300):
    """Module D (all three queues) against the heapq reference, plus the statement's tie example."""
    from src.loader.master import Alarm
    from tests.reference.queue_reference import release_order
    rng, wrong = random.Random(10), []
    streams = [[Alarm(1, 1, 7), Alarm(2, 1, 7), Alarm(3, 0, 7)]]          # equal priorities
    for _ in range(trials):
        n = rng.randint(1, 40)
        ticks = sorted(rng.randint(0, 20) for _ in range(n))
        streams.append([Alarm(i + 1, ticks[i], rng.randint(1, 10)) for i in range(n)])
    for t, alarms in enumerate(streams):
        ref = release_order(alarms)
        for algo in ("binary-heap", "list-scan", "bucket"):
            got = alarms_module.ALGORITHMS[algo](alarms).releases()
            if got != ref:
                wrong.append((t, algo))
    return wrong


def detect_routes(routes, trials=200):
    """Module B's Dijkstra against Floyd-Warshall on the fixture map and random maps (seed 10)."""
    from src.loader.master import Location, Road
    from tests.reference.route_reference import all_pairs_cost
    rng, wrong = random.Random(10), []
    graphs = [([0, 2, 0, 1, 4], [(0, 1, 5), (1, 2, 7), (2, 3, 3), (0, 4, 10), (3, 4, 2)])]   # fixture
    for _ in range(trials):
        V = rng.randint(2, 15)
        pairs, edges = set(), []
        for v in range(1, V):
            u = rng.randrange(v)
            pairs.add((u, v))
            edges.append((u, v, rng.randint(1, 60)))
        for _ in range(rng.randint(0, V)):
            u, v = sorted(rng.sample(range(V), 2))
            if (u, v) not in pairs:
                pairs.add((u, v))
                edges.append((u, v, rng.randint(1, 60)))
        graphs.append(([0] + [rng.choice((0, 1, 2, 4, 6)) for _ in range(V - 1)], edges))
    for t, (pens, edges) in enumerate(graphs):
        locs = [Location(i, "D" if i == 0 else "J", p) for i, p in enumerate(pens)]
        roads = [Road(i, u, v, m, 1) for i, (u, v, m) in enumerate(edges)]
        net = routes.build_network(locs, roads)
        ref = all_pairs_cost(len(pens), [(i, u, v, m) for i, (u, v, m) in enumerate(edges)], pens)[0]
        if routes.dijkstra(net, 0).dist != ref:
            wrong.append(t)
    return wrong


def detect_kmp(radio, trials=300):
    """Module E's KMP search against str.find (all overlapping matches) on hand cases and random
    texts over small alphabets (seed 10), where borders matter most."""
    from tests.reference.radio_reference import all_occurrences
    rng, wrong = random.Random(10), []
    pairs = [("AAAB", "AAB"), ("ABABABA", "ABA"), ("ABAB_ABA-9", "AB")]          # hand cases
    for _ in range(trials):
        alphabet = rng.choice(("AB", "AB_", "ABC"))
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 60)))
        pattern = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 6)))
        pairs.append((text, pattern))
    for t, (text, pattern) in enumerate(pairs):
        if list(radio.kmp_search(text, pattern).positions) != all_occurrences(text, pattern):
            wrong.append((t, text, pattern))
    return wrong


DETECTORS = {"A-loop-bound": detect_knapsack, "D-tie-rule-reversed": detect_queue,
             "B-penalty-on-source": detect_routes, "E-failure-function": detect_kmp}
