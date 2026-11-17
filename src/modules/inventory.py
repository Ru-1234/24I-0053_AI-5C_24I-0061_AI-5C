"""Module A: relief inventory (what to load on the truck).

Problem (0/1 knapsack): given n crates with integer weight w_i >= 1 and value v_i >= 0 and a truck
capacity W >= 0, choose a set of indivisible crates of total weight <= W with maximum total value.

Primary algorithm:  knapsack_dp       O(n * W) time, O(W) words for the value row
                                       + n * (W + 1) bits for the traceback table.
Baseline:           greedy_by_ratio   O(n log n) merge sort by exact ratio, then one O(n) scan.
                                       Fast, but not optimal (trap 47 is built to show this).

Conventions from the project statement (Section 4.4):
  * ratio = value / weight, compared exactly by cross-multiplication, never as a float;
  * every ordering is total: ties are broken by crate_id ascending;
  * values of the day are floor(base value * multiplier) (campaign, Section 7.4).

Operation counts (Selection and tabulation family; preprocessing counted separately):
  * DP:     "cells"  = table cells computed (one per (crate, capacity) pair actually evaluated),
            "items"  = crates examined.
  * Greedy: "comparisons" = key comparisons in the merge sort (preprocessing),
            "moves"       = element placements in the merge sort (preprocessing),
            "items"       = crates examined in the selection scan.
"""
from dataclasses import dataclass, field
from fractions import Fraction

from ..validation import InvalidInputError, require

# Campaign calendar (Section 7.4): category multipliers per day. 0 Food, 2 Medicine, 3 Tools.
# Day 7 has no loading at all; the coordinator does not call Module A on that day.
CAMPAIGN_DAY_MULTIPLIERS = {
    1: {},
    2: {3: 2},   # storm: tool crates worth twice as much
    3: {0: 2},   # food shortage: food crates worth twice as much
    4: {},
    5: {2: 3},   # medical emergency: medicine crates worth three times as much
    6: {},
}


@dataclass
class Load:
    """A truck load. crate_ids is sorted ascending; weight and value are totals."""
    algorithm: str
    capacity: int
    crate_ids: tuple
    weight: int
    value: int
    ops: dict = field(default_factory=dict)
    note: str = ""

    def __str__(self):
        ids = ", ".join(map(str, self.crate_ids)) if self.crate_ids else "(none)"
        return (f"{self.algorithm}: value {self.value}, weight {self.weight}/{self.capacity}, "
                f"{len(self.crate_ids)} crates [{ids}]" + (f"  ({self.note})" if self.note else ""))


# ---------------------------------------------------------------- input handling

def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def day_values(crates, multipliers=None):
    """Values of the day: floor(base value * multiplier of the crate's category).

    multipliers maps category -> int or Fraction (e.g. {0: 2}). Floats are rejected because
    floor() of a float product can be off by one; use Fraction(3, 2) for 1.5.
    """
    multipliers = multipliers or {}
    out = []
    for cat, m in multipliers.items():
        if not (_is_int(m) or isinstance(m, Fraction)) or m < 0:
            raise InvalidInputError(f"multiplier for category {cat} must be a non-negative int or "
                                    f"Fraction, got {m!r}")
    for c in crates:
        m = Fraction(multipliers.get(c.cat, 1))
        out.append((c.value * m.numerator) // m.denominator)
    return out


def _prepare(crates, capacity, values):
    """Check the inputs and return (ids, weights, values). Raises InvalidInputError, never guesses."""
    if not _is_int(capacity):
        raise InvalidInputError(f"capacity must be an integer, got {capacity!r}")
    if capacity < 0:
        raise InvalidInputError(f"capacity {capacity} is negative")
    crates = list(crates)
    if values is None:
        values = [c.value for c in crates]
    values = list(values)
    if len(values) != len(crates):
        raise InvalidInputError(f"{len(values)} values given for {len(crates)} crates")
    ids = [c.crate_id for c in crates]
    if len(set(ids)) != len(ids):
        raise InvalidInputError("crate ids are not distinct")
    for c, v in zip(crates, values):
        if not _is_int(c.weight) or c.weight < 1:
            raise InvalidInputError(f"crate {c.crate_id}: weight {c.weight!r} is not an integer >= 1")
        if not _is_int(v) or v < 0:
            raise InvalidInputError(f"crate {c.crate_id}: value {v!r} is not an integer >= 0")
    return ids, [c.weight for c in crates], values


def _finish(name, capacity, ids, weights, values, chosen, ops):
    chosen = sorted(chosen, key=lambda i: ids[i])
    load = Load(name, capacity, tuple(ids[i] for i in chosen),
                sum(weights[i] for i in chosen), sum(values[i] for i in chosen), ops)
    if not ids:
        load.note = "no crates"
    elif capacity == 0:
        load.note = "capacity is 0"
    elif not chosen and min(weights) > capacity:
        load.note = "no crate fits (insufficient capacity)"
    return load


# ---------------------------------------------------------------- primary: dynamic programming

def knapsack_dp(crates, capacity, values=None):
    """Exact 0/1 knapsack by DP over capacities.

    best[c] = best value with total weight <= c using the crates seen so far (one 1-D row,
    updated from high c to low c so each crate is used at most once).
    take[i] is a bit set (a Python int): bit c is 1 when crate i improved best[c].
    Traceback walks the crates backwards from c = W, following those bits.

    Tie rule: a crate replaces the current best only when it is strictly better, so among
    several optimal loads the one built from earlier crates (lower crate_id positions) is kept.
    """
    ids, weights, values = _prepare(crates, capacity, values)
    n, W = len(ids), capacity
    best = [0] * (W + 1)
    take = [0] * n
    cells = 0
    for i in range(n):
        w, v = weights[i], values[i]
        if w > W:
            continue
        bits = 0
        for c in range(W, w - 1, -1):
            cells += 1
            cand = best[c - w] + v
            if cand > best[c]:
                best[c] = cand
                bits |= 1 << c
        take[i] = bits

    chosen, c = [], W
    for i in range(n - 1, -1, -1):
        if (take[i] >> c) & 1:
            chosen.append(i)
            c -= weights[i]
    load = _finish("dp", capacity, ids, weights, values, chosen, {"cells": cells, "items": n})
    if load.value != best[W]:  # internal consistency: the traceback must reproduce the optimum
        raise AssertionError(f"traceback value {load.value} != table optimum {best[W]}")
    return load


# ---------------------------------------------------------------- baseline: greedy by ratio

def _ratio_before(va, wa, ida, vb, wb, idb):
    """True if crate a comes before crate b in ratio order (value/weight descending, exact)."""
    left, right = va * wb, vb * wa  # cross-multiplication: va/wa > vb/wb  <=>  va*wb > vb*wa
    if left != right:
        return left > right
    return ida < idb


def ratio_order(crates, values=None, ops=None):
    """Indices of the crates in ratio order, by bottom-up merge sort (stable, no recursion).

    ops (a dict) receives "comparisons" and "moves" if given.
    """
    ids, weights, values = _prepare(crates, 0, values)
    n = len(ids)
    a = list(range(n))
    comps = moves = 0
    width = 1
    while width < n:
        merged = []
        for lo in range(0, n, 2 * width):
            mid, hi = min(lo + width, n), min(lo + 2 * width, n)
            i, j = lo, mid
            while i < mid and j < hi:
                comps += 1
                x, y = a[i], a[j]
                if _ratio_before(values[y], weights[y], ids[y], values[x], weights[x], ids[x]):
                    merged.append(y)
                    j += 1
                else:
                    merged.append(x)
                    i += 1
                moves += 1
            while i < mid:
                merged.append(a[i])
                i += 1
                moves += 1
            while j < hi:
                merged.append(a[j])
                j += 1
                moves += 1
        a = merged
        width *= 2
    if ops is not None:
        ops["comparisons"] = ops.get("comparisons", 0) + comps
        ops["moves"] = ops.get("moves", 0) + moves
    return a


def greedy_by_ratio(crates, capacity, values=None):
    """Baseline: sort by exact ratio (ties by crate_id), then load every crate that still fits.

    It keeps scanning after a crate does not fit, so smaller crates later in the order can
    still be loaded. Not optimal: one high-ratio crate can block a better combination.
    """
    ids, weights, values = _prepare(crates, capacity, values)
    ops = {"comparisons": 0, "moves": 0}
    order = ratio_order(crates, values, ops)
    room, chosen = capacity, []
    for i in order:
        if weights[i] <= room:
            chosen.append(i)
            room -= weights[i]
    ops["items"] = len(order)
    return _finish("greedy", capacity, ids, weights, values, chosen, ops)


ALGORITHMS = {"dp": knapsack_dp, "greedy": greedy_by_ratio}


# ---------------------------------------------------------------- invariant check and case entry point

def check_load(crates, capacity, load, values=None):
    """Problems with a load (empty list = valid): ids exist and are distinct, totals are right,
    total weight <= capacity. Used by the tests and by the CLI on every output."""
    crates = list(crates)
    values = [c.value for c in crates] if values is None else list(values)
    by_id = {c.crate_id: (c, v) for c, v in zip(crates, values)}
    problems = []
    if len(set(load.crate_ids)) != len(load.crate_ids):
        problems.append("a crate is loaded twice")
    unknown = [i for i in load.crate_ids if i not in by_id]
    if unknown:
        problems.append(f"unknown crate ids {unknown[:5]}")
        return problems
    w = sum(by_id[i][0].weight for i in load.crate_ids)
    v = sum(by_id[i][1] for i in load.crate_ids)
    if w != load.weight:
        problems.append(f"reported weight {load.weight} but crates weigh {w}")
    if v != load.value:
        problems.append(f"reported value {load.value} but crates are worth {v}")
    if w > capacity:
        problems.append(f"weight {w} exceeds capacity {capacity}")
    return problems


def plan_load(case, algorithm="dp", multipliers=None):
    """Run Module A on a loaded, validated case. Raises InvalidInputError if the case is unusable."""
    require(case, "A")
    if algorithm not in ALGORITHMS:
        raise InvalidInputError(f"unknown Module A algorithm {algorithm!r}; use one of {sorted(ALGORITHMS)}")
    values = day_values(case.crates, multipliers)
    return ALGORITHMS[algorithm](case.crates, case.capacity, values)
