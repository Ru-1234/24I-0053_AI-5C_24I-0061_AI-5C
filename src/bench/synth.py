"""Synthetic connected road networks for Module B experiments (Section 4.3 of the statement).

Networks are never pooled, so maps larger than the master's are built from the group seed:
a random spanning tree plus extra roads, minutes uniform from 1 to 60, penalties from
{0, 1, 2, 4, 6}. Location 0 is the HQ (type "D", penalty 0); the other types are drawn from
S (shelter), H (hospital) and J (junction). Cable costs are drawn from 1..100 (unused by Module B).

Two shapes, because Bellman-Ford's pass count depends on how deep the cheapest-route tree is:
  * "corridor" (window = w): location i is attached to a random location among the w before it,
    and every extra road joins i to a location at most 2w before it. The map is a long band, so
    routes from the HQ are deep (like the landslide and trap-48 maps).
  * "random" (window = None): location i is attached to a uniformly random earlier location (a
    random recursive tree, depth about e * ln V) and extra roads join random pairs. Routes are
    shallow.
The roads are shuffled before road numbers are given, so Bellman-Ford's road_no order is not
aligned with the tree (an aligned order would let it finish in very few passes).

Everything is drawn from random.Random(seed); the same (V, extra, window, seed) gives the same map.
"""
import random

from ..loader.master import Location, Road

GROUP_SEED = 10
PENALTIES = (0, 1, 2, 4, 6)
TYPES = ("S", "H", "J")


def synthetic_network(V, extra=0.5, window=8, seed=GROUP_SEED):
    """Return (locations, roads) of a connected map with V locations and V - 1 + round(extra*(V-1))
    roads (fewer only if a small map has no free pair left). See the module docstring."""
    if not isinstance(V, int) or V < 2:
        raise ValueError(f"V must be an integer >= 2, not {V!r}")
    if extra < 0:
        raise ValueError("extra must be >= 0")
    if window is not None and (not isinstance(window, int) or window < 1):
        raise ValueError("window must be a positive integer or None")
    rng = random.Random(seed)

    locations = [Location(0, "D", 0)]
    for i in range(1, V):
        locations.append(Location(i, rng.choice(TYPES), rng.choice(PENALTIES)))

    pairs = set()
    for i in range(1, V):                                    # spanning tree
        lo = 0 if window is None else max(0, i - window)
        pairs.add((rng.randint(lo, i - 1), i))

    want = round(extra * (V - 1))
    reach = None if window is None else 2 * window
    max_pairs = V * (V - 1) // 2
    tries, max_tries = 0, 50 * (want + 10)
    while want > 0 and len(pairs) < max_pairs and tries < max_tries:
        tries += 1
        i = rng.randint(1, V - 1)
        lo = 0 if reach is None else max(0, i - reach)
        j = rng.randint(lo, i - 1)
        if (j, i) not in pairs:
            pairs.add((j, i))
            want -= 1

    pairs = sorted(pairs)
    rng.shuffle(pairs)
    roads = [Road(k, u, v, rng.randint(1, 60), rng.randint(1, 100)) for k, (u, v) in enumerate(pairs)]
    return locations, roads


def hop_depth(net, source=0):
    """Largest BFS level from the source (the map's depth in roads), by an explicit queue."""
    level = [-1] * net.V
    level[source] = 0
    queue, head = [source], 0
    while head < len(queue):
        u = queue[head]
        head += 1
        for v, _, _ in net.adj[u]:
            if level[v] < 0:
                level[v] = level[u] + 1
                queue.append(v)
    return max(level)
