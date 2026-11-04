#!/usr/bin/env python3
# python generator/generate.py --seed 10 --out cases.xlsx
import argparse
import hashlib
import heapq
import math
import random
import sys

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict, deque
from fractions import Fraction
from itertools import combinations, permutations
from openpyxl import Workbook

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
INF = float("inf")

# Worksheet names and column names used when exporting the generated data.
HEADERS = [
    ("cases", ["case_id", "group_seed", "case_no", "tier", "scenario", "capacity", "target_0", "target_1", "target_2", "edit_bound", "tour_length", "sensor_nodes", "sensor_k", "safety_vars", "rations_target"]),
    ("crates", ["case_id", "crate_id", "cat", "weight", "value", "expiry", "serial"]),
    ("locations", ["case_id", "loc_id", "type", "penalty"]),
    ("roads", ["case_id", "road_no", "u", "v", "minutes", "cable"]),
    ("waves", ["case_id", "wave_no", "road_no"]),
    ("radio_log", ["case_id", "part", "text"]),
    ("radio_patterns", ["case_id", "pattern_no", "pattern", "count"]),
    ("radio_reports", ["case_id", "report_a", "report_b"]),
    ("windows", ["case_id", "window_id", "start", "finish", "value"]),
    ("incidents", ["case_id", "alarm_id", "tick", "priority"]),
    ("sites", ["case_id", "site_no", "x", "y"]),
    ("tour", ["case_id", "step", "site_no"]),
    ("pipeline_dims", ["case_id", "idx", "dim"]),
    ("drum_prices", ["case_id", "length", "price"]),
    ("sensor_edges", ["case_id", "u", "v"]),
    ("sensor_cover", ["case_id", "node"]),
    ("safety_rules", ["case_id", "rule_no", "lit_1", "lit_2", "lit_3"]),
    ("safety_planted", ["case_id", "switch", "value"]),
    ("rations", ["case_id", "item", "value", "planted"]),
    ("claims", ["case_id", "cargo_opt", "window_count_opt", "window_value_opt", "drum_opt", "tour_opt", "cover_min"]),
]

# Per-tier size limits: S (small), M (medium), L (large), and X (special large).
RANGES = {
    "S": dict(crates=(8, 20), V=(6, 12), log=(200, 500), rep=(10, 30), windows=(8, 20), alarms=(10, 40), sites=(5, 9), stages=(4, 8), drum=(5, 14), sensors=(6, 14), safety=(6, 15), rations=(8, 20)),
    "M": dict(crates=(40, 200), V=(30, 150), log=(2000, 10000), rep=(30, 150), windows=(50, 300), alarms=(200, 1000), sites=(10, 16), stages=(15, 60), drum=(40, 200), sensors=(20, 40), safety=(20, 50), rations=(24, 40)),
    "L": dict(crates=(500, 1500), V=(500, 2000), log=(20000, 100000), rep=(200, 1000), windows=(1000, 3000), alarms=(2000, 5000), sites=(200, 500), stages=(100, 300), drum=(500, 2000), sensors=(100, 400), safety=(20, 50), rations=(50, 100)),
}
RANGES["X"] = dict(RANGES["L"])

def tier_of(k):
    # returns the tier of the case number k: S, M, L, or X (string) ; Case number k - checked agaist fixed boundaries
    return "S" if k < 20 else "M" if k < 40 else "L" if k < 46 else "X"

def ranges_for(k):
    # generation-size limits for one case.
    # Returns: a dictionary of parameter names and their (minimum, maximum) values.
    rg = dict(RANGES[tier_of(k)])
    if k == 46:
        rg["crates"] = (1500, 3000)
    if k == 47:
        rg["crates"] = (12, 60)
    if k == 48:
        rg["V"] = (1500, 3000)
    if k == 49:
        rg["log"] = (50000, 100000)
    return rg

# crates - category distributions, crate generation and knapsack traps.
VAL_RANGE = {0: (10, 60), 1: (10, 60), 2: (40, 100), 3: (20, 80), 4: (50, 100)}
CAT_WEIGHTS = {1: [35, 30, 15, 10, 10], 2: [12, 13, 30, 30, 15], 4: [25, 25, 15, 15, 20], 6: [10, 30, 40, 10, 10]}

def crate_sig_ok(sig, cats, exps):
    # sig: scenario -- cats: The list of crate categories -- exps: The list of expiry times.
    # Check whether generated crate categories and expiry times meet a scenario rule. 
    n, c = len(cats), Counter(cats)
    if sig == 1:
        return 100 * (c[0] + c[1]) >= 55 * n
    if sig == 2:
        return 100 * (c[2] + c[3]) >= 45 * n
    if sig == 4:
        return 10 * c[4] >= n
    if sig == 6:
        return 100 * (c[2] + c[1]) >= 55 * n and 2 * sum(1 for e in exps if e <= 300) >= n
    return True

def gen_crates(rng, sig, n):
    # Returns: a list of tuples (category, weight, value, expiry, serial).
    # generate n crates satisfying the scenario signature sig by choosing categories using scenario-specific weights, generating expiry times, and 
    # repeating until crate_sig_ok accepts the sample. Then assign unique serials and random weights/values within the range allowed for each category.
    w = CAT_WEIGHTS.get(sig, [25, 25, 20, 15, 15])
    while True:
        cats = rng.choices(range(5), w, k=n)
        if sig == 6:                            # most crates expire by hour 300
            exps = [rng.randint(0, 300) if rng.random() < 0.7 else rng.randint(301, 999) for _ in range(n)]
        else:
            exps = [rng.randint(0, 999) for _ in range(n)]
        if crate_sig_ok(sig, cats, exps):
            break

    serials = rng.sample(range(10_000_000, 100_000_000), n)
    rows = []
    for i in range(n):
        lo, hi = VAL_RANGE[cats[i]]
        rows.append((cats[i], rng.randint(1, 20), rng.randint(lo, hi), exps[i], serials[i]))
    return rows

def trap46(rng, n):
    # returns crate tuple (category, weight, value, expiry,serial)
    # creates special case - 46 crate ordering trap
    values = sorted(rng.randint(10, 100) for _ in range(n))
    weights = sorted((rng.randint(1, 20) for _ in range(n)), reverse=True)  # non-increasing or decreasing
    expiry = sorted(rng.randint(0, 999) for _ in range(n)) 
    serial = sorted(rng.sample(range(10_000_000, 100_000_000), n))
    return [(rng.randint(0, 4), weights[i], values[i], expiry[i], serial[i]) for i in range(n)]

def trap47(rng):
    # create crate-selection trap for case 47
    # threee light crates with nine heavy crates
    # Returns: (crate_rows, h),  h is also the capacity to use for this case.
    h = rng.randint(14, 20)
    heavy_vals = [rng.randint(40, 100) for _ in range(9)]
    heavy_vals[rng.randrange(9)] = rng.randint(90, 100)
    items = [(1, 10)] * 3 + [(h, v) for v in heavy_vals]
    rng.shuffle(items)
    serials = rng.sample(range(10_000_000, 100_000_000), len(items))
    rows = [(rng.randint(0, 4), w, v, rng.randint(0, 999), serials[i]) for i, (w, v) in enumerate(items)]
    return rows, h  # capacity = h

def pick_capacity(rng, total):
    # returns a knapsack capacity for a crate set of total weight "total" that is neither too small nor too large
    lo = max(1, (total + 9) // 10, int(0.2 * total))
    hi = min((7 * total) // 10, max(lo, int(0.6 * total)))
    return rng.randint(lo, max(lo, hi))

def knap_opt(items, cap):
    # maximum value for knapsaxk with given items and capacity.  items is a list of (weight, value) tuples.
    best = [0] * (cap + 1)
    for w, v in items:
        for c in range(cap, w - 1, -1):
            if best[c - w] + v > best[c]:
                best[c] = best[c - w] + v
    return best[cap]

def greedy_val(items, cap, tie):
    # Sort items by descending exact value/weight ratio; break ties by tie * weight.  Then take items in that order until capacity is exhausted.
    order = sorted(items, key=lambda t: (-Fraction(t[2], t[1]), tie * t[0]))
    rem, tot = cap, 0
    for _, w, v in order:
        if w <= rem:
            rem -= w
            tot += v
    return tot

#NETWORK MODULE: graph structure, location attributes, route costs, and waves.
DEG_TENTHS = {6: (20, 40), 1: (22, 32), 2: (20, 26), 3: (20, 40), 4: (35, 60), 5: (0, 24), 0: (20, 40)}
GRAPH_PARAMS = {6: (None, None), 1: (6, 8), 2: (5, 6), 3: (6, 8), 4: (8, 10), 0: (None, None)}

def pick_E(rng, V, sig):
    # choose a target number of edges for a grapph with v vertices.
    lo_t, hi_t = DEG_TENTHS[sig]                            #scenario specific degree bounds
    lo = max(V - 1, (lo_t * V + 19) // 20)                  # converting them to edge-count bounds
    hi = min(3 * V, V * (V - 1) // 2, (hi_t * V) // 20)
    return rng.randint(lo, hi)

def build_graph(rng, V, E, tw, span):
    # returns a set of normalized edge pairs
    # tw: treewidth, span: maximum distance b/w connected vertices
    edges, deg = set(), [0] * V
    for i in range(1, V):
        lo = max(0, i - tw) if tw else 0
        p = rng.randint(lo, i - 1)
        edges.add((p, i))
        deg[p] += 1
        deg[i] += 1
    tries = 0
    
    while len(edges) < E and tries < E * 60 + 2000:
        tries += 1
        u = rng.randrange(V)
        v = u + rng.randint(-span, span) if span else rng.randrange(V)
        if v < 0 or v >= V or v == u:
            continue
        a, b = min(u, v), max(u, v)
        if (a, b) in edges:
            continue
        edges.add((a, b))
    return edges

def build_highway(rng, V, E):
    #Single mountain highway 0..h-1 with leaf spurs; max degree 4.
    # returns: (edges, h) where edges is a set of normalized edge pairs and h is the highway length.
    h = min(V, max(4, int(V * rng.uniform(0.6, 0.75))))
    edges, deg = set(), [0] * V

    def add(a, b):
        #  adds one undirected edge and update both endpoint degrees
        edges.add((min(a, b), max(a, b)))
        deg[a] += 1
        deg[b] += 1

    for i in range(1, h):
        add(i - 1, i)

    for i in range(h, V):
        cands = [x for x in range(1, h - 1) if deg[x] < 4]
        add(rng.choice(cands), i)

    tries = 0
    while len(edges) < E and tries < 500:
        tries += 1
        i = rng.randrange(0, max(1, h - 3))
        a, b = i, i + 2
        if b > h - 2 or (a, b) in edges or deg[a] >= 4 or deg[b] >= 4:
            continue
        add(a, b)
    return edges, h

def assign_types(rng, V, sig, must=()):
    # location type to each graph vertex: S (sensor), H (hub), D (drum), J (junction)
    nS = max(1, int(V * rng.uniform(0.2, 0.35)))
    if sig == 3:
        nS = max(nS, (V + 3) // 4)

    nH = max(1, int(V * rng.uniform(0.1, 0.2)))
    while nS + nH < 3:
        nH += 1
    while nS + nH > V - 1:
        if nH > 1:
            nH -= 1
        else:
            nS -= 1

    nD = min(V - 1 - nS - nH, int(V * rng.uniform(0, 0.06)))
    sh = ["S"] * nS + ["H"] * nH
    rng.shuffle(sh)
    other = ["D"] * nD + ["J"] * (V - 1 - nS - nH - nD)
    types = ["D"] * V
    must = list(must)

    for m in must:
        types[m] = sh.pop()
    free = [i for i in range(1, V) if i not in must]
    rng.shuffle(free)
    pool = sh + other
    rng.shuffle(pool)
    for i, t in zip(free, pool):
        types[i] = t
    return types

def assign_penalties(rng, V, sig):
    # penalty value for each location, vertex 0 --> no penalty ; returns a lsit of V interger penalies
    pen = [0] * V
    if sig == 1:                                            # flooded villages: at least 40% have penalty >= 2
        need = max(-(-2 * V // 5), int(V * rng.uniform(0.45, 0.7)))
        need = min(need, V - 1)
        for i in range(1, V):
            pen[i] = rng.choice([0, 1])
        for i in rng.sample(range(1, V), need):
            pen[i] = rng.choice([2, 4, 6])
    else:
        for i in range(1, V):
            pen[i] = rng.choices([0, 1, 2, 4, 6], [30, 25, 20, 15, 10])[0]
    return pen

def bfs_levels(adj, src):
    lvl = [-1] * len(adj)
    lvl[src] = 0
    q = deque([src])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if lvl[v] < 0:
                lvl[v] = lvl[u] + 1
                q.append(v)
    return lvl

def gen_trap48(rng, V): 
    # large network trap for case 48
    m = rng.randint(25, 40)
    P = rng.randint(560, 620)
    T, a = m + 1, m + 2
    edges = {}

    def add(u, v, mi, ca):
        edges[(min(u, v), max(u, v))] = (mi, ca)

    chain = [0] + list(range(1, m + 1)) + [T]
    for x, y in zip(chain, chain[1:]):
        add(x, y, 1, rng.randint(1, 100))       # long but cheap

    add(0, a, 60, rng.randint(1, 100))           # short (2 roads) but expensive
    add(a, T, 60, rng.randint(1, 100))

    tail = [T] + list(range(m + 3, m + 3 + P))   # long tail -> diameter >= 500
    for x, y in zip(tail, tail[1:]):
        add(x, y, rng.randint(1, 60), rng.randint(1, 100))
    for v in range(m + 3 + P, V):
        add(rng.randrange(v), v, rng.randint(1, 60), rng.randint(1, 100))

    for _ in range(rng.randint(10, 40)):
        i = rng.randrange(len(tail) - 2)
        k2 = (min(tail[i], tail[i + 2]), max(tail[i], tail[i + 2]))
        if k2 not in edges:
            add(tail[i], tail[i + 2], rng.randint(1, 60), rng.randint(1, 100))

    types = assign_types(rng, V, 0, must=[T])
    pen = assign_penalties(rng, V, 0)
    for x in range(0, m + 2):
        pen[x] = 0
    pen[a] = 6
    el = [(u, v, mi, ca) for (u, v), (mi, ca) in sorted(edges.items())]
    return dict(types=types, pen=pen, edges=el, forced=[T], forced_edge=None)

def gen_network(rng, k, sig, V):
    if k == 48:
        return gen_trap48(rng, V)
    
    forced, forced_edge = [], None

    if sig == 5:
        for _ in range(100):
            edges, h = build_highway(rng, V, pick_E(rng, V, 5))
            adj = [[] for _ in range(V)]

            for u, v in edges:
                adj[u].append(v)
                adj[v].append(u)

            if max(bfs_levels(adj, 0)) >= V // 4 and max(len(a_) for a_ in adj) <= 4 and len(adj[h - 1]) == 1:
                break
        forced = [h - 1]
        forced_edge = (h - 2, h - 1)

    else:
        tw, span = GRAPH_PARAMS[sig]
        edges = build_graph(rng, V, pick_E(rng, V, sig), tw, span)

    types = assign_types(rng, V, sig, must=forced)
    pen = assign_penalties(rng, V, sig)
    el = [(u, v, rng.randint(1, 60), rng.randint(1, 100)) for u, v in sorted(edges)]
    return dict(types=types, pen=pen, edges=el, forced=forced, forced_edge=forced_edge)

def dijkstra(adj, pen, src):
    dist = [INF] * len(adj)
    dist[src] = 0
    pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, m in adj[u]:
            nd = d + m + pen[v]
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist

def hop_cost(adj, pen, src):
    # Cheapest cost among the fewest-road routes.
    n = len(adj)
    lvl, c = [-1] * n, [INF] * n
    lvl[src], c[src] = 0, 0
    q = deque([src])
    while q:
        u = q.popleft()
        for v, m in adj[u]:
            if lvl[v] < 0:
                lvl[v] = lvl[u] + 1
                q.append(v)
            if lvl[v] == lvl[u] + 1:
                c[v] = min(c[v], c[u] + m + pen[v])
    return lvl, c

def gen_waves(rng, E, sig, forced_road=None):
    cap = max(1, E // 4)
    W = rng.randint(3, 5) if sig in (1, 3, 5) else rng.randint(2, 5)
    maxs = max(1, min(cap, E // (3 * W)))
    sizes = [rng.randint(1, maxs) for _ in range(W)]
    while sum(sizes) > E:
        sizes[sizes.index(max(sizes))] -= 1
    pool = rng.sample(range(E), sum(sizes))
    if forced_road is not None and forced_road not in pool:
        pool[0] = forced_road
    waves, p = [], 0
    for s_ in sizes:
        waves.append(sorted(pool[p:p + s_]))
        p += s_
    return waves

# radio
def count_occ(text, pat):
    c, i = 0, text.find(pat)
    while i != -1:
        c += 1
        i = text.find(pat, i + 1)
    return c

def sym_weights(rng, a):
    syms = list(ALPHABET)
    rng.shuffle(syms)
    return syms, [1 / ((i + 1) ** a) for i in range(38)]

def gen_log(rng, sig, k, N):
    if k == 49:
        A = rng.choice(ALPHABET)
        t = rng.randint(200, min(2000, N // 20))
        others = [c for c in ALPHABET if c != A]
        x0 = rng.choice(others)
        tail = x0 + "".join(rng.choice(ALPHABET) for _ in range(t - 1))
        return A * (N - t) + tail, (A, x0)
    
    if sig == 3:                                    # noisy radio: near-uniform use of the alphabet
        syms, w = sym_weights(rng, 0.25)
        while True:
            log = "".join(rng.choices(syms, w, k=N))
            if len(set(log)) >= 30:
                return log, None
            
    if sig == 6:                                    # beacons repeat the same messages, one dominant symbol
        syms, w = sym_weights(rng, 1.0)
        dom = syms[0]
        msgs = ["".join(rng.choices(syms, w, k=rng.randint(6, 25))) for _ in range(rng.randint(3, 5))]
        parts, total = [], 0

        while total < N:
            s_ = rng.choice(msgs) if rng.random() < 0.55 else "".join(rng.choices(syms, w, k=rng.randint(1, 8)))
            parts.append(s_)
            total += len(s_)

        chars = list("".join(parts)[:N])
        need = -(-N * 28 // 100)
        cnt = chars.count(dom)

        if cnt < need:
            idx = [i for i, c in enumerate(chars) if c != dom]
            rng.shuffle(idx)
            for i in idx[:need - cnt]:
                chars[i] = dom
        return "".join(chars), None
    
    syms, w = sym_weights(rng, rng.uniform(0.5, 1.2))
    return "".join(rng.choices(syms, w, k=N)), None

PAT_LENS = [2, 4, 8, 12, 20, 40]

def gen_patterns(rng, log, trap49):
    if trap49:
        A, x0 = trap49
        pats = []

        for j, m in enumerate(PAT_LENS):
            x = x0 if j < 2 else rng.choice([c for c in ALPHABET if c not in (A, x0)])
            pats.append(A * (m - 1) + x)
        return [(p, count_occ(log, p)) for p in pats]
    
    for _ in range(100):
        occ = [rng.random() < 0.6 for _ in range(5)] + [rng.random() < 0.25]
        while sum(occ) < 2:
            occ[rng.randrange(5)] = True
        if all(occ):
            occ[rng.randrange(6)] = False
        pats = []
        
        for m, o in zip(PAT_LENS, occ):
            if o and m <= len(log):
                st = rng.randrange(len(log) - m + 1)
                pats.append(log[st:st + m])
            else:
                for _ in range(300):
                    p = "".join(rng.choice(ALPHABET) for _ in range(m))
                    if count_occ(log, p) == 0:
                        break
                pats.append(p)
        res = [(p, count_occ(log, p)) for p in pats]
        if sum(1 for _, c in res if c > 0) >= 2 and any(c == 0 for _, c in res):
            return res
    raise RuntimeError("could not build patterns")

def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def gen_reports(rng, rg):
    lo, hi = rg["rep"]
    while True:
        la = rng.randint(lo, hi)
        a = "".join(rng.choice(ALPHABET) for _ in range(la))
        b = list(a)
        for _ in range(rng.randint(1, max(2, la // 4))):
            op = rng.choice("ird")
            p = rng.randrange(len(b))
            if op == "i" and len(b) < hi:
                b.insert(p, rng.choice(ALPHABET))
            elif op == "d" and len(b) > lo:
                del b[p]
            else:
                b[p] = rng.choice(ALPHABET)
        b = "".join(b)
        if b != a and lo <= len(b) <= hi:
            d = edit_distance(a, b)
            return a, b, min(d + rng.randint(0, 2), len(a) + len(b))

# windows / alarms
def overlap_sum(ws):
    starts = sorted(w[0] for w in ws)
    fins = sorted(w[1] for w in ws)
    return sum(bisect_left(starts, f) - bisect_right(fins, s) - 1 for s, f, _ in ws)

def gen_windows(rng, sig, rg):
    n = rng.randint(*rg["windows"])
    for _ in range(500):
        ws = []
        for _ in range(n):
            if sig == 3:   # short overlapping rescue windows
                dur = rng.randint(120, 480)
                st = rng.randint(0, min(1440 - dur, 900))
            else:
                dur = int(rng.triangular(5, 480, 90))
                st = rng.randint(0, 1440 - dur)
            ws.append([st, st + dur, rng.randint(1, 100)])
        
        idx = rng.sample(range(n), 4)
        for i, j in ((idx[0], idx[1]), (idx[2], idx[3])):  # two touching pairs
            d1 = rng.randint(5, 300)
            s1 = rng.randint(0, 1440 - d1 - 5)
            d2 = rng.randint(5, min(480, 1440 - s1 - d1))
            ws[i][0], ws[i][1] = s1, s1 + d1
            ws[j][0], ws[j][1] = s1 + d1, s1 + d1 + d2
        if sig != 3 or overlap_sum(ws) >= 2 * n + 2:
            return ws
    raise RuntimeError("windows")


def gen_incidents(rng, sig, k, rg):
    tier = tier_of(k)
    n = rng.randint(*rg["alarms"])
    lo, hi = (15, 18) if (sig == 4 and tier in "ML") else (12, 18)
    tl, th = -(-n * 10 // hi), (n * 10) // lo
    if tl > th:
        tl = th = max(2, round(n / 1.5))
    T = rng.randint(tl, th)
    ticks = [0] + sorted(rng.randrange(T) for _ in range(n - 2)) + [T - 1]
    w = [3, 3, 3, 4, 6, 12, 14, 16, 16, 14] if sig == 2 else [10] * 10
    while True:
        pr = rng.choices(range(1, 11), w, k=n)
        if 1 not in pr:
            pr[rng.randrange(n)] = 1
        if len(set(pr)) >= 6 and (sig != 2 or sum(pr) >= 6 * n + n // 20):
            break
    return [(i + 1, ticks[i], pr[i]) for i in range(n)]

#  sites / tour
def man(p, q):
    return abs(p[0] - q[0]) + abs(p[1] - q[1])

def tour_len(pts, tour):
    return sum(man(pts[tour[i]], pts[tour[(i + 1) % len(tour)]]) for i in range(len(tour)))

def nn_tour(pts, tie):
    unv, cur, tour = set(range(1, len(pts))), 0, [0]
    while unv:
        j = min(unv, key=lambda j: (man(pts[cur], pts[j]), j * tie))
        unv.remove(j)
        tour.append(j)
        cur = j
    return tour

def two_opt(pts, tour):
    n = len(tour)
    X = [p[0] for p in pts]
    Y = [p[1] for p in pts]
    improved = True
    while improved:
        improved = False
        for i in range(1, n - 1):
            a, b = tour[i - 1], tour[i]
            for j in range(i + 1, n):
                c, d = tour[j], tour[(j + 1) % n]
                delta = (abs(X[a] - X[c]) + abs(Y[a] - Y[c]) + abs(X[b] - X[d]) + abs(Y[b] - Y[d])
                         - abs(X[a] - X[b]) - abs(Y[a] - Y[b]) - abs(X[c] - X[d]) - abs(Y[c] - Y[d]))
                if delta < 0:
                    tour[i:j + 1] = reversed(tour[i:j + 1])
                    b = tour[i]
                    improved = True
    return tour

def gen_sites(rng, n):
    pts, seen = [], set()
    clustered = rng.random() < 0.5
    centers = [(rng.randint(100, 900), rng.randint(100, 900)) for _ in range(rng.randint(3, 6))]
    while len(pts) < n:
        if clustered:
            cx, cy = rng.choice(centers)
            p = (min(999, max(0, int(rng.gauss(cx, 90)))), min(999, max(0, int(rng.gauss(cy, 90)))))
        else:
            p = (rng.randint(0, 999), rng.randint(0, 999))
        if p not in seen:
            seen.add(p)
            pts.append(p)
    # planted tour: better of the two nearest-neighbour tours, then 2-opt  (never longer than either)
    t1, t2 = nn_tour(pts, 1), nn_tour(pts, -1)
    start = t1 if tour_len(pts, t1) <= tour_len(pts, t2) else t2
    tour = two_opt(pts, list(start))
    return pts, tour

# misc modules
def gen_drum(rng, L):
    while True:
        a = rng.uniform(0.7, 0.95)
        scale = 400 / (L ** a)
        step = rng.randint(2, 7)
        prices = []
        for j in range(1, L + 1):
            p = scale * j ** a + rng.randint(-10, 20) + (rng.randint(10, 40) if j % step == 0 else 0)
            prices.append(max(1, min(500, int(round(p)))))
        if any(prices[j - 1] * 1 != prices[0] * j for j in range(1, L + 1)):
            return prices

def gen_sensors(rng, tier, n):
    kmax = n // 2
    if tier == "S":
        k = rng.randint(2, kmax)
    elif tier == "M":
        k = rng.randint(3, min(kmax, 12))
    else:
        k = rng.randint(4, min(kmax, 20))
    cover = sorted(rng.sample(range(n), k))
    cset = set(cover)
    edges = set()
    for x in range(n):
        if x not in cset:
            for c in rng.sample(cover, rng.randint(1, min(2, k))):
                edges.add((min(x, c), max(x, c)))
    avail = k * (n - k) + k * (k - 1) // 2
    target = rng.randint(max(n - 1, len(edges)), min(3 * n, avail))
    while len(edges) < target:
        c, v = rng.choice(cover), rng.randrange(n)
        if c != v:
            edges.add((min(c, v), max(c, v)))
    return sorted(edges), cover, k

def gen_safety(rng, n, bucket):
    planted = [rng.randint(0, 1) for _ in range(n)]
    if bucket == "low":      # ratio < 3.5
        m = rng.randint((5 * n + 1) // 2, (7 * n + 1) // 2 - 1)
    elif bucket == "mid":    # 3.5 .. 4.8
        m = rng.randint((7 * n + 1) // 2, (24 * n) // 5)
    elif bucket == "high":   # > 4.8
        m = rng.randint((24 * n) // 5 + 1, 6 * n)
    else:
        m = rng.randint(2 * n, 6 * n)
    rules = []
    for _ in range(m):
        while True:
            vs = rng.sample(range(1, n + 1), 3)
            lits = [v if rng.random() < 0.5 else -v for v in vs]
            if any((l > 0) == bool(planted[abs(l) - 1]) for l in lits):
                break
        rules.append(lits)
    return planted, rules

def gen_rations(rng, n):
    vals = [rng.randint(1, 1000) for _ in range(n)]
    size = rng.randint(max(2, n // 4), max(3, (3 * n) // 4))
    chosen = set(rng.sample(range(n), size))
    return vals, chosen, sum(vals[i] for i in chosen)

# exact solvers (tier S claims)
def best_windows(ws):
    ws = sorted(ws, key=lambda w: (w[1], w[0]))
    cnt = 0
    last = -1
    for s_, f, _ in ws:
        if s_ >= last:
            cnt += 1
            last = f
    fins = [w[1] for w in ws]
    dp = [0] * (len(ws) + 1)
    for i, (s_, f, v) in enumerate(ws, 1):
        p = bisect_right(fins, s_, 0, i - 1)
        dp[i] = max(dp[i - 1], dp[p] + v)
    return cnt, dp[-1]

def drum_opt(prices):
    L = len(prices)
    best = [0] * (L + 1)
    for l in range(1, L + 1):
        best[l] = max(prices[j - 1] + best[l - j] for j in range(1, l + 1))
    return best[L]

def tour_opt(pts):
    n = len(pts)
    return min(tour_len(pts, [0] + list(p)) for p in permutations(range(1, n)))

def cover_min(n, edges):
    for r in range(n + 1):
        for comb in combinations(range(n), r):
            cs = set(comb)
            if all(u in cs or v in cs for u, v in edges):
                return r

#  one case
def key_of(obj):
    return hashlib.md5(repr(obj).encode()).hexdigest()

def gen_case(s, k, glob, attempt):
    rng = random.Random(f"LIFELINE|{s}|{k}|{attempt}")
    tier = tier_of(k)
    scen = k % 6 + 1
    sig = scen if k < 46 else 0
    rg = ranges_for(k)
    cid = f"{s}-{k:02d}"
    R, meta = {}, {}

    # crates 
    n = rng.randint(*rg["crates"])
    for _ in range(400 if tier == "S" else 1):
        capo = None
        if k == 46:
            crates = trap46(rng, n)
        elif k == 47:
            crates, capo = trap47(rng)
        else:
            crates = gen_crates(rng, sig, n)

        total = sum(c[1] for c in crates)
        cap = capo if capo is not None else pick_capacity(rng, total)
        bad = False

        if tier == "S":
            items = [(i + 1, c[1], c[2]) for i, c in enumerate(crates)]
            opt = knap_opt([(w, v) for _, w, v in items], cap)
            bad = greedy_val(items, cap, 1) < opt and greedy_val(items, cap, -1) < opt
            if bad:
                break
    meta["greedy_bad"] = bad
    R["crates"] = [(i + 1,) + c for i, c in enumerate(crates)]

    # locations, roads, targets 
    V = rng.randint(*rg["V"])
    good = []
    for _ in range(150 if tier == "S" else 1):
        net = gen_network(rng, k, sig, V)
        adj = [[] for _ in range(V)]
        
        for u, v, mi, ca in net["edges"]:
            adj[u].append((v, mi))
            adj[v].append((u, mi))

        types, pen = net["types"], net["pen"]
        good = []

        if tier == "S":
            dist = dijkstra(adj, pen, 0)
            _, hc = hop_cost(adj, pen, 0)
            good = [v for v in range(1, V) if types[v] in "SH" and hc[v] > dist[v]]
            if good:
                break

    cand = [v for v in range(1, V) if types[v] in "SH"]
    targets = list(net["forced"])
    
    if tier == "S" and good and not any(t in good for t in targets):
        targets.append(rng.choice([x for x in good if x not in targets]))
    
    rest = [x for x in cand if x not in targets]
    rng.shuffle(rest)
    
    while len(targets) < 3:
        targets.append(rest.pop())
    
    targets = targets[:3]
    meta["hop_bad"] = any(t in good for t in targets)
    R["locations"] = [(i, types[i], pen[i]) for i in range(V)]
    R["roads"] = [(i,) + e for i, e in enumerate(net["edges"])]
    E = len(net["edges"])
    forced_road = None
    
    if net["forced_edge"] is not None:
        forced_road = [i for i, e in enumerate(net["edges"]) if (e[0], e[1]) == net["forced_edge"]][0]
    
    waves = gen_waves(rng, E, sig, forced_road)
    R["waves"] = [(wi + 1, r) for wi, w in enumerate(waves) for r in w]

    # radio 
    N = rng.randint(*rg["log"])
    log, t49 = gen_log(rng, sig, k, N)
    parts, p = [], 0
    
    while p < len(log):
        step = rng.randint(3000, 10000)
        parts.append(log[p:p + step])
        p += step
    
    R["radio_log"] = [(i + 1, t) for i, t in enumerate(parts)]
    pats = gen_patterns(rng, log, t49)
    R["radio_patterns"] = [(i, pt, c) for i, (pt, c) in enumerate(pats)]
    ra, rb, edit_bound = gen_reports(rng, rg)
    R["radio_reports"] = [(ra, rb)]

    # windows / alarms 
    ws = gen_windows(rng, sig, rg)
    R["windows"] = [(i + 1,) + tuple(w) for i, w in enumerate(ws)]
    R["incidents"] = gen_incidents(rng, sig, k, rg)

    # sites / tour 
    ns = rng.randint(*rg["sites"])
    pts, tour = gen_sites(rng, ns)
    R["sites"] = [(i, x, y) for i, (x, y) in enumerate(pts)]
    R["tour"] = [(i, t) for i, t in enumerate(tour)]
    tl = tour_len(pts, tour)

    # pipeline / drum 
    stages = rng.randint(*rg["stages"])
    R["pipeline_dims"] = [(i, rng.randint(2, 100)) for i in range(stages + 1)]
    L = rng.randint(*rg["drum"])
    prices = gen_drum(rng, L)
    R["drum_prices"] = [(j + 1, pr) for j, pr in enumerate(prices)]

    # sensors 
    sn = rng.randint(*rg["sensors"])
    sedges, cover, sk = gen_sensors(rng, tier, sn)
    R["sensor_edges"] = sedges
    R["sensor_cover"] = [(c,) for c in cover]

    # safety
    sv = rng.randint(*rg["safety"])
    planted, rules = gen_safety(rng, sv, glob["bucket"].get(k))
    R["safety_rules"] = [(i + 1,) + tuple(r) for i, r in enumerate(rules)]
    R["safety_planted"] = [(i + 1, planted[i]) for i in range(sv)]

    # rations 
    rn = rng.randint(*rg["rations"])
    vals, chosen, rtarget = gen_rations(rng, rn)
    R["rations"] = [(i, vals[i], 1 if i in chosen else 0) for i in range(rn)]

    # claims (tier S) 
    if tier == "S":
        cnt, val = best_windows(ws)
        R["claims"] = [(opt, cnt, val, drum_opt(prices), tour_opt(pts), cover_min(sn, sedges))]
    else:
        R["claims"] = []

    R["cases"] = [(s, k, tier, scen, cap, targets[0], targets[1], targets[2], edit_bound, tl, sn, sk, sv, rtarget)]

    keys = {
        "crates": R["crates"], "locations": R["locations"], "roads": R["roads"], "waves": R["waves"],
        "radio_log": log, "radio_reports": (ra, rb), "windows": R["windows"], "incidents": R["incidents"],
        "sites": R["sites"], "tour": R["tour"], "pipeline_dims": R["pipeline_dims"],
        "drum_prices": R["drum_prices"], "sensor_edges": R["sensor_edges"], "sensor_cover": R["sensor_cover"],
        "safety_rules": R["safety_rules"], "safety_planted": R["safety_planted"], "rations": R["rations"],
    }
    sizes = {m: (len(v) if m not in ("radio_reports",) else len(ra) + len(rb)) for m, v in keys.items()}
    meta["keys"] = {m: (key_of(v), sizes[m]) for m, v in keys.items()}
    return cid, R, meta

def make_global(s):
    rng = random.Random(f"LIFELINE|{s}|global")
    b = ["low"] * 8 + ["mid"] * 10 + ["high"] * 8   # variety rule 3 over the 26 cases of tiers M and L
    rng.shuffle(b)
    return {"bucket": {20 + i: x for i, x in enumerate(b)}}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True, help="group number")
    ap.add_argument("--out", default="cases.xlsx")

    args = ap.parse_args()
    s = args.seed

    glob = make_global(s)
    seen = defaultdict(set)
    rows = defaultdict(list)
    n_greedy = n_hop = 0

    for k in range(50):
        for attempt in range(60):
            cid, R, meta = gen_case(s, k, glob, attempt)
            if all(sz < 8 or key not in seen[m] for m, (key, sz) in meta["keys"].items()):
                break
        else:
            raise RuntimeError(f"case {k}: could not make modules unique")
        
        for m, (key, sz) in meta["keys"].items():
            seen[m].add(key)
        if k < 20:
            n_greedy += meta["greedy_bad"]
            n_hop += meta["hop_bad"]
        for name, _ in HEADERS:
            for r in R[name]:
                rows[name].append((cid,) + tuple(r))
        print(f"case {cid} done", file=sys.stderr)
    if n_greedy < 5 or n_hop < 5:
        raise RuntimeError(f"variety rules 1/2 not met ({n_greedy}, {n_hop})")
    wb = Workbook(write_only=True)
    for name, hdr in HEADERS:
        ws = wb.create_sheet(name)
        ws.append(hdr)
        for r in rows[name]:
            ws.append(list(r))
    wb.save(args.out)
    print(f"wrote {args.out}: variety-1 cases={n_greedy}, variety-2 cases={n_hop}")

if __name__ == "__main__":
    main()
