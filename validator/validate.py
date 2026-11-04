#!/usr/bin/env python3
"""
    python validator/validate.py cases.xlsx                  # full check, 50 cases
    python validator/validate.py file.xlsx --allow-partial   # fewer cases (test files)
"""
import argparse
import re
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict, deque
from fractions import Fraction
from functools import lru_cache
from itertools import permutations
import heapq

from openpyxl import load_workbook

INF = float("inf")
ALPHA = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")

SHEETS = [
    ("cases", ["case_id", "group_seed", "case_no", "tier", "scenario", "capacity", "target_0", "target_1", "target_2", "edit_bound", "tour_length", "sensor_nodes", "sensor_k", "safety_vars", "rations_target"], "siisiiiiiiiiiii"),
    ("crates", ["case_id", "crate_id", "cat", "weight", "value", "expiry", "serial"], "siiiiii"),
    ("locations", ["case_id", "loc_id", "type", "penalty"], "sisi"),
    ("roads", ["case_id", "road_no", "u", "v", "minutes", "cable"], "siiiii"),
    ("waves", ["case_id", "wave_no", "road_no"], "sii"),
    ("radio_log", ["case_id", "part", "text"], "sis"),
    ("radio_patterns", ["case_id", "pattern_no", "pattern", "count"], "sisi"),
    ("radio_reports", ["case_id", "report_a", "report_b"], "sss"),
    ("windows", ["case_id", "window_id", "start", "finish", "value"], "siiii"),
    ("incidents", ["case_id", "alarm_id", "tick", "priority"], "siii"),
    ("sites", ["case_id", "site_no", "x", "y"], "siii"),
    ("tour", ["case_id", "step", "site_no"], "sii"),
    ("pipeline_dims", ["case_id", "idx", "dim"], "sii"),
    ("drum_prices", ["case_id", "length", "price"], "sii"),
    ("sensor_edges", ["case_id", "u", "v"], "sii"),
    ("sensor_cover", ["case_id", "node"], "si"),
    ("safety_rules", ["case_id", "rule_no", "lit_1", "lit_2", "lit_3"], "siiii"),
    ("safety_planted", ["case_id", "switch", "value"], "sii"),
    ("rations", ["case_id", "item", "value", "planted"], "siii"),
    ("claims", ["case_id", "cargo_opt", "window_count_opt", "window_value_opt", "drum_opt", "tour_opt", "cover_min"], "siiiiii"),
]
NAMES = [s[0] for s in SHEETS]

RANGES = {
    "S": dict(crates=(8, 20), V=(6, 12), log=(200, 500), rep=(10, 30), windows=(8, 20), alarms=(10, 40), sites=(5, 9), stages=(4, 8), drum=(5, 14), sensors=(6, 14), safety=(6, 15), rations=(8, 20)),
    "M": dict(crates=(40, 200), V=(30, 150), log=(2000, 10000), rep=(30, 150), windows=(50, 300), alarms=(200, 1000), sites=(10, 16), stages=(15, 60), drum=(40, 200), sensors=(20, 40), safety=(20, 50), rations=(24, 40)),
    "L": dict(crates=(500, 1500), V=(500, 2000), log=(20000, 100000), rep=(200, 1000), windows=(1000, 3000), alarms=(2000, 5000), sites=(200, 500), stages=(100, 300), drum=(500, 2000), sensors=(100, 400), safety=(20, 50), rations=(50, 100)),
}
RANGES["X"] = dict(RANGES["L"])
MODULE_SHEETS = ["crates", "locations", "roads", "waves", "radio_log", "radio_reports", "windows", "incidents", "sites", "tour", "pipeline_dims", "drum_prices", "sensor_edges", "sensor_cover", "safety_rules", "safety_planted", "rations"]

def tier_of(k):
    return "S" if k < 20 else "M" if k < 40 else "L" if k < 46 else "X"

def ranges_for(k):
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

# loading
def load(path, glob_err):
    # Return {sheet: [row tuples]} and record structural (V1) problems in glob_err.
    wb = load_workbook(path)
    if wb.sheetnames != NAMES:
        glob_err.append(("V1", f"sheets are {wb.sheetnames}, expected exactly {NAMES}"))
    data = {}

    for name, hdr, types in SHEETS:
        if name not in wb.sheetnames:
            data[name] = []
            continue
        ws = wb[name]

        if ws.merged_cells.ranges:
            glob_err.append(("V1", f"{name}: merged cells present"))

        first = [c.value for c in ws[1]]
        if first != hdr or ws.max_column != len(hdr):
            glob_err.append(("V1", f"{name}: header row {first} is not {hdr}"))

        rows, nform, nempty, nrowempty, ntype, nascii = [], 0, 0, 0, 0, 0
        for cells in ws.iter_rows(min_row=2):
            vals = [c.value for c in cells]

            if all(v is None for v in vals):
                nrowempty += 1
                continue

            row = []
            for c, t in zip(cells, types):
                v = c.value
                if c.data_type == "f" or (isinstance(v, str) and v.startswith("=")):
                    nform += 1
                elif v is None:
                    nempty += 1
                elif t == "i":
                    if type(v) is not int:
                        ntype += 1
                elif type(v) is not str:
                    ntype += 1
                elif not v.isascii():
                    nascii += 1
                row.append(v)
            rows.append(tuple(row))

        for cnt, msg in ((nform, "formula cells"), (nempty, "empty cells"), (nrowempty, "empty rows"), (ntype, "cells of the wrong type (numbers must be integers, text must be text)"), (nascii, "non-ASCII text cells")):
            if cnt:
                glob_err.append(("V1", f"{name}: {cnt} {msg}"))
        
        # sorted by case_id, then by the second column (when that is a number)
        for a, b in zip(rows, rows[1:]):
            if not (isinstance(a[0], str) and isinstance(b[0], str)):
                continue
            if a[0] > b[0] or (a[0] == b[0] and types[1] == "i" and type(a[1]) is int and type(b[1]) is int
                               and a[1] > b[1]):
                glob_err.append(("V1", f"{name}: rows are not sorted by case_id and second column"))
                break
        data[name] = rows
    return data

# algorithms
def dijkstra(adj, pen, src):
    dist = [INF] * len(adj)
    dist[src] = 0
    pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, m, _ in adj[u]:
            nd = d + m + pen[v]
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist

def bfs(adj, src, closed=frozenset()):
    lvl = [-1] * len(adj)
    lvl[src] = 0
    q = deque([src])
    while q:
        u = q.popleft()
        for v, _, rno in adj[u]:
            if rno in closed or lvl[v] >= 0:
                continue
            lvl[v] = lvl[u] + 1
            q.append(v)
    return lvl

def fewest_roads_cheapest(adj, pen, src):
    lvl = [-1] * len(adj)
    cost = [INF] * len(adj)
    lvl[src], cost[src] = 0, 0
    q = deque([src])
    while q:
        u = q.popleft()
        for v, m, _ in adj[u]:
            if lvl[v] < 0:
                lvl[v] = lvl[u] + 1
                q.append(v)
            if lvl[v] == lvl[u] + 1:
                cost[v] = min(cost[v], cost[u] + m + pen[v])
    return lvl, cost

def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def occurrences(text, pat):
    out, i = [], text.find(pat)
    while i != -1:
        out.append(i)
        i = text.find(pat, i + 1)
    return out

def knap_best(items, cap):
    best = {0: 0}
    for w, v in items:
        new = dict(best)
        for ww, vv in best.items():
            nw = ww + w
            if nw <= cap and new.get(nw, -1) < vv + v:
                new[nw] = vv + v
        best = new
    return max(best.values())

def greedy_density(items, cap, tie):
    order = sorted(items, key=lambda t: (-Fraction(t[2], t[1]), tie * t[0]))
    rem, tot = cap, 0
    for _, w, v in order:
        if w <= rem:
            rem -= w
            tot += v
    return tot

def man(p, q):
    return abs(p[0] - q[0]) + abs(p[1] - q[1])

def closed_len(pts, order):
    return sum(man(pts[order[i]], pts[order[(i + 1) % len(order)]]) for i in range(len(order)))

def nn_len(pts, tie):
    unv, cur, tour = set(range(1, len(pts))), 0, [0]
    while unv:
        j = min(unv, key=lambda j: (man(pts[cur], pts[j]), tie * j))
        unv.remove(j)
        tour.append(j)
        cur = j
    return closed_len(pts, tour)

def windows_opt(ws):
    by_start = defaultdict(list)
    for s_, f, v in ws:
        by_start[s_].append((f, v))
    bv, bc = [0] * 1442, [0] * 1442
    for t in range(1440, -1, -1):
        v_, c_ = bv[t + 1], bc[t + 1]
        for f, v in by_start.get(t, ()):
            v_ = max(v_, v + bv[f])
            c_ = max(c_, 1 + bc[f])
        bv[t], bc[t] = v_, c_
    return bc[0], bv[0]

def min_cover(n, edges):
    masks = [(1 << u) | (1 << v) for u, v in edges]
    best = n
    for m in range(1 << n):
        pc = bin(m).count("1")
        if pc < best and all(m & e for e in masks):
            best = pc
    return best

# per-case checks
def check_case(cid, T, seed):
    errs, stats, ctx = [], {}, {}

    def bad(rule, msg):
        errs.append((rule, msg))

    def rowcheck(rule, rows, tests):
        for desc, f in tests:
            n = sum(1 for r in rows if not f(r))
            if n:
                bad(rule, f"{desc} ({n} row{'s' if n > 1 else ''})")

    def run(name, rule, fn):
        try:
            fn()
        except Exception as e:  # malformed data must be reported, never crash the validator
            bad(rule, f"{name}: malformed data ({type(e).__name__}: {e})")

    crow = T["cases"]
    if len(crow) != 1:
        bad("V1", f"cases sheet has {len(crow)} rows for this case_id, expected 1")
        return errs, stats
    
    (_, gseed, k, tier, scen, cap, t0, t1, t2, edit_bound, tour_length, sn, sk, sv, rtarget) = crow[0]

    if not (isinstance(k, int) and 0 <= k <= 49):
        bad("V1", f"case_no {k} outside 0..49")
        return errs, stats
    rg = ranges_for(k)
    exp_tier, exp_scen = tier_of(k), k % 6 + 1

    #  V1 identity
    if cid != f"{seed}-{k:02d}":
        bad("V1", f"case_id {cid} does not equal group_seed-case_no ({seed}-{k:02d})")
    if gseed != seed:
        bad("V1", f"group_seed {gseed} is not the group seed {seed}")
    if tier != exp_tier:
        bad("V1", f"tier {tier} should be {exp_tier}")
    if scen != exp_scen:
        bad("V1", f"scenario {scen} should be {exp_scen}")
    sig = exp_scen if k < 46 else 0

    #  crates
    def s_crates():
        rows = T["crates"]
        n = len(rows)
        
        if not rg["crates"][0] <= n <= rg["crates"][1]:
            bad("V2", f"crate count {n} outside {rg['crates']}")
        
        if [r[1] for r in rows] != list(range(1, n + 1)):
            bad("V3", "crate_id is not 1, 2, 3, ...")
        
        if len({r[6] for r in rows}) != n:
            bad("V3", "crate serials are not distinct")
        
        rowcheck("V2", rows, [
            ("cat outside 0..4", lambda r: r[2] in range(5)),
            ("weight outside 1..20", lambda r: 1 <= r[3] <= 20),
            ("value outside 10..100", lambda r: 10 <= r[4] <= 100),
            ("expiry outside 0..999", lambda r: 0 <= r[5] <= 999),
            ("serial is not an 8-digit integer", lambda r: 10_000_000 <= r[6] <= 99_999_999)])
        total = sum(r[3] for r in rows)
        
        if cap < 1 or 10 * cap < total or 10 * cap > 7 * total:
            bad("V2", f"capacity {cap} is not 10%..70% of total crate weight {total} (and >= 1)")
        ctx["crates"] = rows
        ctx["total_w"] = total
    
    run("crates", "V2", s_crates)

    # locations / roads / targets / waves
    def s_network():
        loc, roads = T["locations"], T["roads"]
        V, E = len(loc), len(roads)
        
        if not rg["V"][0] <= V <= rg["V"][1]:
            bad("V2", f"location count {V} outside {rg['V']}")
        
        if [r[1] for r in loc] != list(range(V)):
            bad("V3", "loc_id is not 0..V-1")
        
        if loc[0][2] != "D" or loc[0][3] != 0:
            bad("V3", "location 0 is not the HQ (type D, penalty 0)")
        
        rowcheck("V2", loc, [("type not in D,S,H,J", lambda r: r[2] in ("D", "S", "H", "J")), ("penalty not in {0,1,2,4,6}", lambda r: r[3] in (0, 1, 2, 4, 6))])
        
        types = [r[2] for r in loc]
        if "S" not in types or "H" not in types:
            bad("V3", "there must be at least one shelter (S) and one hospital (H)")
        
        if not V - 1 <= E <= 3 * V:
            bad("V2", f"road count {E} outside V-1..3V = {V - 1}..{3 * V}")
        
        if [r[1] for r in roads] != list(range(E)):
            bad("V3", "road_no is not 0, 1, 2, ...")
        
        ok_ref = all(0 <= r[2] < V and 0 <= r[3] < V for r in roads)
        if not ok_ref:
            bad("V3", "a road end refers to a location that does not exist")
        
        rowcheck("V2", roads, [("road with u >= v", lambda r: r[2] < r[3]),
                               ("minutes outside 1..60", lambda r: 1 <= r[4] <= 60),
                               ("cable outside 1..100", lambda r: 1 <= r[5] <= 100)])
        
        if len({(r[2], r[3]) for r in roads}) != E:
            bad("V3", "a pair of locations is joined by more than one road")
        
        # targets
        tg = [t0, t1, t2]
        if len(set(tg)) != 3:
            bad("V3", "the three targets are not distinct")
        for t in tg:
            if not (isinstance(t, int) and 0 < t < V and types[t] in ("S", "H")):
                bad("V3", f"target {t} is not an existing shelter or hospital other than the HQ")
        if not ok_ref:
            return
        adj = [[] for _ in range(V)]
        
        for r in roads:
            adj[r[2]].append((r[3], r[4], r[1]))
            adj[r[3]].append((r[2], r[4], r[1]))
        lvl = bfs(adj, 0)
        
        if min(lvl) < 0:
            bad("V4", "the network is not connected before closures")
        
        ctx.update(V=V, E=E, adj=adj, types=types, pen=[r[3] for r in loc], lvl=lvl, targets=tg)
        
        # waves
        wv = T["waves"]
        wnos = sorted({r[1] for r in wv})
        
        if wnos != list(range(1, len(wnos) + 1)) or not 2 <= len(wnos) <= 5:
            bad("V2", f"closure waves {wnos} are not 2..5 numbered from 1")
        rn = [r[2] for r in wv]
        
        if any(not 0 <= x < E for x in rn):
            bad("V3", "a wave refers to a road that does not exist")
        
        if len(set(rn)) != len(rn):
            bad("V4", "waves are not disjoint (a road is closed twice)")
        
        size = Counter(r[1] for r in wv)
        lim = max(1, E // 4)
        if any(s_ > lim for s_ in size.values()):
            bad("V4", f"a wave has more than max(1, floor(E/4)) = {lim} roads")
        ctx["waves"] = wv
    run("network", "V3", s_network)

    #  radio
    def s_radio():
        parts = T["radio_log"]
        
        if [r[1] for r in parts] != list(range(1, len(parts) + 1)):
            bad("V5", "log parts are not numbered 1, 2, ... in order")
        
        if any(len(r[2]) == 0 or len(r[2]) > 10_000 for r in parts):
            bad("V5", "a log part is empty or longer than 10,000 symbols")
        log = "".join(r[2] for r in sorted(parts, key=lambda r: r[1]))
        
        if not set(log) <= ALPHA:
            bad("V5", "the log contains symbols outside the 38-symbol alphabet")
        
        if not rg["log"][0] <= len(log) <= rg["log"][1]:
            bad("V2", f"log length {len(log)} outside {rg['log']}")
        
        pats = T["radio_patterns"]
        if [r[1] for r in pats] != list(range(6)):
            bad("V3", "pattern_no is not 0..5 (exactly six patterns)")
        
        if [len(r[2]) for r in pats] != [2, 4, 8, 12, 20, 40]:
            bad("V5", "pattern lengths are not 2, 4, 8, 12, 20, 40 in order")
        
        if any(not set(r[2]) <= ALPHA for r in pats):
            bad("V5", "a pattern uses symbols outside the alphabet")
        
        wrong = [r[1] for r in pats if len(occurrences(log, r[2])) != r[3]]
        if wrong:
            bad("V5", f"occurrence count is wrong for pattern_no {wrong}")
        
        counts = [len(occurrences(log, r[2])) for r in pats]
        if sum(1 for c in counts if c > 0) < 2 or all(c > 0 for c in counts):
            bad("V5", "need at least two patterns that occur and at least one that does not")
        ctx.update(log=log, patterns=[r[2] for r in pats])
        
        rep = T["radio_reports"]
        if len(rep) != 1:
            bad("V5", "radio_reports must hold exactly one row per case")
        
        a, b = rep[0][1], rep[0][2]
        if not (set(a) <= ALPHA and set(b) <= ALPHA):
            bad("V5", "a report uses symbols outside the alphabet")
        
        if not (rg["rep"][0] <= len(a) <= rg["rep"][1] and rg["rep"][0] <= len(b) <= rg["rep"][1]):
            bad("V2", f"report length ({len(a)}, {len(b)}) outside {rg['rep']}")
        d = edit_distance(a, b)
        
        if not d <= edit_bound <= len(a) + len(b):
            bad("V5", f"edit_bound {edit_bound} is not within [true edit distance {d}, {len(a) + len(b)}]")
    run("radio", "V5", s_radio)

    #  windows / incidents
    def s_windows():
        rows = T["windows"]
        n = len(rows)
        
        if not rg["windows"][0] <= n <= rg["windows"][1]:
            bad("V2", f"window count {n} outside {rg['windows']}")
        
        if [r[1] for r in rows] != list(range(1, n + 1)):
            bad("V3", "window_id is not 1, 2, ...")
        
        rowcheck("V2", rows, [("window not 0 <= start < finish <= 1440", lambda r: 0 <= r[2] < r[3] <= 1440),
                              ("window duration outside 5..480", lambda r: 5 <= r[3] - r[2] <= 480),
                              ("window value outside 1..100", lambda r: 1 <= r[4] <= 100)])
        
        starts = Counter(r[2] for r in rows)
        touching = sum(starts[r[3]] for r in rows)
        
        if n >= 8 and touching < 2:
            bad("V2", f"only {touching} touching pairs of windows, need at least 2")
        ss, ff = sorted(r[2] for r in rows), sorted(r[3] for r in rows)
        overlaps = sum(bisect_left(ss, r[3]) - bisect_right(ff, r[2]) - 1 for r in rows)
        ctx.update(ws=[(r[2], r[3], r[4]) for r in rows], avg_overlap=overlaps / n)
    run("windows", "V2", s_windows)

    def s_incidents():
        rows = T["incidents"]
        n = len(rows)
        
        if not rg["alarms"][0] <= n <= rg["alarms"][1]:
            bad("V2", f"alarm count {n} outside {rg['alarms']}")
        
        if [r[1] for r in rows] != list(range(1, n + 1)):
            bad("V3", "alarm_id is not 1, 2, ...")
        ticks = [r[2] for r in rows]
        
        if ticks[0] != 0 or any(b < a for a, b in zip(ticks, ticks[1:])):
            bad("V2", "ticks must start at 0 and never decrease")
        rowcheck("V2", rows, [("priority outside 1..10", lambda r: 1 <= r[3] <= 10)])
        rate = Fraction(n, ticks[-1] + 1)
        pr = {r[3] for r in rows}
        
        if tier in ("M", "L"):
            if not Fraction(6, 5) <= rate <= Fraction(9, 5):
                bad("V2", f"alarms per tick {float(rate):.3f} outside 1.2..1.8")
            if len(pr) < 6 or 1 not in pr:
                bad("V2", "need at least 6 distinct priorities including 1")
        ctx.update(rate=rate, mean_pr=Fraction(sum(r[3] for r in rows), n))
    run("incidents", "V2", s_incidents)

    # sites / tour
    def s_sites():
        sites = T["sites"]
        n = len(sites)
        if not rg["sites"][0] <= n <= rg["sites"][1]:
            bad("V2", f"site count {n} outside {rg['sites']}")
        
        if [r[1] for r in sites] != list(range(n)):
            bad("V3", "site_no is not 0..n-1")
        rowcheck("V2", sites, [("x or y outside 0..999", lambda r: 0 <= r[2] <= 999 and 0 <= r[3] <= 999)])
        
        pts = [(r[2], r[3]) for r in sites]
        if len(set(pts)) != n:
            bad("V2", "two sites are equal")
        
        tour = T["tour"]
        order = [r[2] for r in tour]
        if [r[1] for r in tour] != list(range(len(tour))):
            bad("V3", "tour step is not 0, 1, 2, ...")
        
        if sorted(order) != list(range(n)) or order[0] != 0:
            bad("V6", "the planted tour is not a permutation of all sites starting at site 0")
            return
        
        length = closed_len(pts, order)
        if length != tour_length:
            bad("V6", f"tour_length {tour_length} but the closed Manhattan length is {length}")
        
        if tier in ("L", "X"):
            nn = min(nn_len(pts, 1), nn_len(pts, -1))
            if length > nn:
                bad("V6", f"planted tour ({length}) is longer than the nearest-neighbour tour ({nn})")
        ctx["pts"] = pts
    run("sites", "V6", s_sites)

    #  pipeline / drum
    def s_pipe():
        dims = T["pipeline_dims"]
        n = len(dims) - 1
        
        if not rg["stages"][0] <= n <= rg["stages"][1]:
            bad("V2", f"pipeline stage count {n} outside {rg['stages']}")
        
        if [r[1] for r in dims] != list(range(n + 1)):
            bad("V3", "pipeline idx is not 0..n")
        
        rowcheck("V2", dims, [("dim outside 2..100", lambda r: 2 <= r[2] <= 100)])
        dr = T["drum_prices"]
        L = len(dr)
        
        if not rg["drum"][0] <= L <= rg["drum"][1]:
            bad("V2", f"drum length {L} outside {rg['drum']}")
        
        if [r[1] for r in dr] != list(range(1, L + 1)):
            bad("V3", "drum length column is not 1..L")
        rowcheck("V2", dr, [("price outside 1..500", lambda r: 1 <= r[2] <= 500)])
        
        if all(r[2] * 1 == dr[0][2] * r[1] for r in dr):
            bad("V2", "drum prices are all proportional to length")
        ctx["prices"] = [r[2] for r in dr]
    run("pipeline/drum", "V2", s_pipe)

    #  sensors
    def s_sensors():
        n = sn
        
        if not rg["sensors"][0] <= n <= rg["sensors"][1]:
            bad("V2", f"sensor_nodes {n} outside {rg['sensors']}")
        ed = [(r[1], r[2]) for r in T["sensor_edges"]]
        
        if any(not (0 <= u < v < n) for u, v in ed):
            bad("V3", "a sensor edge has u >= v or a node outside 0..sensor_nodes-1")
        
        if len(set(ed)) != len(ed):
            bad("V3", "a sensor edge is repeated")
        
        if len(ed) < n - 1:
            bad("V2", f"only {len(ed)} sensor edges, need at least n-1 = {n - 1}")
        cover = [r[1] for r in T["sensor_cover"]]
        
        if any(not 0 <= x < n for x in cover):
            bad("V3", "a cover node does not exist")
        
        if len(set(cover)) != len(cover) or len(cover) != sk:
            bad("V6", f"cover has {len(cover)} (distinct {len(set(cover))}) nodes but sensor_k = {sk}")
        
        if not 2 <= sk <= n // 2:
            bad("V6", f"sensor_k {sk} outside 2..n/2")
        cs = set(cover)
        miss = [e for e in ed if e[0] not in cs and e[1] not in cs]
        
        if miss:
            bad("V6", f"the planted cover misses {len(miss)} sensor edge(s)")
        ctx["sedges"] = ed
    run("sensors", "V6", s_sensors)

    # safety
    def s_safety():
        n = sv
        
        if not rg["safety"][0] <= n <= rg["safety"][1]:
            bad("V2", f"safety_vars {n} outside {rg['safety']}")
        rules = T["safety_rules"]
        
        if [r[1] for r in rules] != list(range(1, len(rules) + 1)):
            bad("V3", "rule_no is not 1, 2, ...")
        
        for r in rules:
            lits = r[2:5]
            if any(not isinstance(x, int) or x == 0 or abs(x) > n for x in lits):
                bad("V3", "a safety literal is zero or names a switch that does not exist")
                break
            if len({abs(x) for x in lits}) != 3:
                bad("V3", "a safety rule does not use three different switches")
                break
        ratio = Fraction(len(rules), n)
        
        if not 2 <= ratio <= 6:
            bad("V2", f"rules per switch {float(ratio):.2f} outside 2.0..6.0")
        
        pl = T["safety_planted"]
        if [r[1] for r in pl] != list(range(1, n + 1)) or any(r[2] not in (0, 1) for r in pl):
            bad("V6", "safety_planted must give 0 or 1 for each switch 1..safety_vars")
            return
        
        val = {r[1]: r[2] for r in pl}
        unsat = sum(1 for r in rules if not any((x > 0) == bool(val[abs(x)]) for x in r[2:5]))
        if unsat:
            bad("V6", f"the planted assignment violates {unsat} safety rule(s)")
        ctx["ratio"] = ratio
    run("safety", "V6", s_safety)

    #  rations
    def s_rations():
        rows = T["rations"]
        n = len(rows)
        
        if not rg["rations"][0] <= n <= rg["rations"][1]:
            bad("V2", f"ration count {n} outside {rg['rations']}")
        
        if [r[1] for r in rows] != list(range(n)):
            bad("V3", "ration item is not 0, 1, ...")
        rowcheck("V2", rows, [("ration value outside 1..1000", lambda r: 1 <= r[2] <= 1000)])
        
        if any(r[3] not in (0, 1) for r in rows):
            bad("V6", "planted flag must be 0 or 1")
        
        tot = sum(r[2] for r in rows if r[3] == 1)
        if rtarget <= 0 or tot != rtarget:
            bad("V6", f"planted rations add up to {tot}, rations_target is {rtarget}")
    run("rations", "V6", s_rations)

    #  claims
    def s_claims():
        rows = T["claims"]
        if tier != "S":
            if rows:
                bad("V5", "claims must be given on tier S only")
            return
        
        if len(rows) != 1:
            bad("V5", "tier S needs exactly one claims row")
            return
        
        _, cg, wc, wvv, dr, tr, cv = rows[0]
        if any(key not in ctx for key in ("crates", "ws", "prices", "pts", "sedges")):
            return  # an input module is already reported as broken; claims cannot be recomputed
        
        items = [(r[3], r[4]) for r in ctx["crates"]]
        exp = {"cargo_opt": knap_best(items, cap)}
        exp["window_count_opt"], exp["window_value_opt"] = windows_opt(ctx["ws"])
        prices = ctx["prices"]

        @lru_cache(None)
        def cut(l):
            return 0 if l == 0 else max(prices[j - 1] + cut(l - j) for j in range(1, l + 1))
        exp["drum_opt"] = cut(len(prices))
        pts = ctx["pts"]
        exp["tour_opt"] = min(closed_len(pts, (0,) + p) for p in permutations(range(1, len(pts))))
        exp["cover_min"] = min_cover(sn, ctx["sedges"])
        given = dict(cargo_opt=cg, window_count_opt=wc, window_value_opt=wvv, drum_opt=dr, tour_opt=tr,
                     cover_min=cv)
        for key in exp:
            if given[key] != exp[key]:
                bad("V5", f"claim {key} = {given[key]} but exhaustive search gives {exp[key]}")
    run("claims", "V5", s_claims)

    #  derived statistics used by V7, V8 and the variety rules
    try:
        crates = ctx["crates"]
        nC = len(crates)
        catc = Counter(r[2] for r in crates)
        items = [(r[1], r[3], r[4]) for r in crates]
        if tier == "S" or k == 47:
            opt = knap_best([(w, v) for _, w, v in items], cap)
            g1, g2 = greedy_density(items, cap, 1), greedy_density(items, cap, -1)
            stats["greedy_bad"] = g1 < opt and g2 < opt
            ctx["greedy_ratio_max"] = Fraction(max(g1, g2), opt)
        if "adj" in ctx:
            dist = dijkstra(ctx["adj"], ctx["pen"], 0)
            hl, hc = fewest_roads_cheapest(ctx["adj"], ctx["pen"], 0)
            ctx["dist"], ctx["hc"] = dist, hc
            stats["hop_bad"] = any(hc[t] > dist[t] for t in ctx["targets"] if 0 <= t < ctx["V"])
        if "ratio" in ctx:
            stats["ratio"] = ctx["ratio"]
    except Exception as e:
        bad("V7", f"statistics could not be computed ({type(e).__name__}: {e})")
        return errs, stats

    #  V7 signature rules (cases 0..45)
    def s_signature():
        if "adj" not in ctx:  # the network itself is already reported as broken (V3/V4)
            return
        V, E = ctx["V"], ctx["E"]
        deg2 = Fraction(2 * E, V)
        pen = ctx["pen"]
        nW = len({r[1] for r in ctx["waves"]})
        if sig == 1:
            if not Fraction(11, 5) <= deg2 <= Fraction(16, 5):
                bad("V7", f"S1: average degree {float(deg2):.2f} outside 2.2..3.2")
            if 5 * sum(1 for p in pen if p >= 2) < 2 * V:
                bad("V7", "S1: fewer than 40% of locations have penalty 2 or more")
            if nW < 3:
                bad("V7", f"S1: only {nW} waves, need at least 3")
            if 100 * (catc[0] + catc[1]) < 55 * nC:
                bad("V7", "S1: food+water crates (cat 0,1) are under 55%")
        elif sig == 2:
            if not Fraction(2) <= deg2 <= Fraction(13, 5):
                bad("V7", f"S2: average degree {float(deg2):.2f} outside 2.0..2.6")
            if 100 * (catc[2] + catc[3]) < 45 * nC:
                bad("V7", "S2: medicine+tool crates (cat 2,3) are under 45%")
            if ctx["mean_pr"] < 6:
                bad("V7", f"S2: mean alarm priority {float(ctx['mean_pr']):.2f} is below 6.0")
        elif sig == 3:
            if 4 * sum(1 for t in ctx["types"] if t == "S") < V:
                bad("V7", "S3: fewer than 25% of locations are shelters")
            if nW < 3:
                bad("V7", f"S3: only {nW} waves, need at least 3")
            if ctx["avg_overlap"] < 2:
                bad("V7", f"S3: windows overlap only {ctx['avg_overlap']:.2f} others on average, need 2")
            if len(set(ctx["log"])) < 30:
                bad("V7", f"S3: the log uses only {len(set(ctx['log']))} of 38 symbols, need 30")
        elif sig == 4:
            if deg2 < Fraction(7, 2):
                bad("V7", f"S4: average degree {float(deg2):.2f} is below 3.5")
            if tier in ("M", "L") and ctx["rate"] < Fraction(3, 2):
                bad("V7", f"S4: {float(ctx['rate']):.2f} alarms per tick, need at least 1.5")
            if 10 * catc[4] < nC:
                bad("V7", "S4: rare crates (cat 4) are under 10%")
        elif sig == 5:
            if deg2 > Fraction(12, 5):
                bad("V7", f"S5: average degree {float(deg2):.2f} is above 2.4")
            if max(len(a) for a in ctx["adj"]) > 4:
                bad("V7", "S5: a location has more than 4 roads")
            if max(ctx["lvl"]) < V // 4:
                bad("V7", f"S5: farthest location is {max(ctx['lvl'])} roads from the HQ, need >= {V // 4}")
            if nW < 3:
                bad("V7", f"S5: only {nW} waves, need at least 3")
            closed = {r[2] for r in ctx["waves"]}
            lv = bfs(ctx["adj"], 0, closed)
            if all(lv[t] >= 0 for t in ctx["targets"]):
                bad("V7", "S5: after all waves every target is still reachable from the HQ")
        elif sig == 6:
            if 100 * (catc[2] + catc[1]) < 55 * nC:
                bad("V7", "S6: medicine+water crates (cat 2,1) are under 55%")
            if 2 * sum(1 for r in crates if r[5] <= 300) < nC:
                bad("V7", "S6: fewer than half of the crates expire by hour 300")
            top = Counter(ctx["log"]).most_common(1)[0][1]
            if 4 * top < len(ctx["log"]):
                bad("V7", "S6: no symbol makes up 25% of the log")
    if k < 46:
        run("signature", "V7", s_signature)

    #  V8 traps
    def s_trap():
        if k == 46:
            def mono(seq):
                return all(a <= b for a, b in zip(seq, seq[1:])) or all(a >= b for a, b in zip(seq, seq[1:]))
            fields = {"value": [r[4] for r in crates], "weight": [r[3] for r in crates],
                      "expiry": [r[5] for r in crates], "serial": [r[6] for r in crates],
                      "value-per-kg": [Fraction(r[4], r[3]) for r in crates]}
            good = [f for f, s_ in fields.items() if mono(s_)]
            if len(good) < 3:
                bad("V8", f"trap 46: only {len(good)} of 5 fields are monotone in crate_id order ({good})")
        elif k == 47:
            if ctx["greedy_ratio_max"] > Fraction(3, 5):
                bad("V8", f"trap 47: density-greedy reaches {float(ctx['greedy_ratio_max']) * 100:.0f}% "
                          "of the best value, need at most 60%")
        elif k == 48:
            adj, V = ctx["adj"], ctx["V"]
            far = max(range(V), key=lambda i: ctx["lvl"][i])
            lv2 = bfs(adj, far)
            if max(lv2) < 500:
                bad("V8", f"trap 48: longest distance found is {max(lv2)} roads, need at least 500")
            dist, hc = ctx["dist"], ctx["hc"]
            if not any(2 * hc[t] >= 3 * dist[t] for t in ctx["targets"]):
                bad("V8", "trap 48: no target has fewest-roads cost >= 1.5 x cheapest cost")
        elif k == 49:
            log, N = ctx["log"], len(ctx["log"])
            best = max(sum(1 for i, ch in enumerate(log) if ch == log[:L][i % L]) / N for L in range(1, 9))
            if best < 0.9:
                bad("V8", f"trap 49: only {best * 100:.0f}% of the log repeats one block of <= 8 symbols")
            hits = 0
            for p in ctx["patterns"]:
                m = len(p)
                pos = [i for i in occurrences(log, p[:-1]) if i <= N - m]
                if 2 * len(pos) >= N - m + 1:
                    hits += 1
            if hits < 4:
                bad("V8", f"trap 49: only {hits} patterns have a (length-1) prefix matching at half of all starts")
    if k >= 46:
        run("trap", "V8", s_trap)

    # module fingerprints for the "no two cases equal" rule
    try:
        mods = {}
        for sh in MODULE_SHEETS:
            if sh == "radio_log":
                body = ctx["log"]
                size = len(body)
            elif sh == "radio_reports":
                body = tuple(T[sh][0][1:])
                size = len(body[0]) + len(body[1])
            else:
                body = tuple(r[1:] for r in T[sh])
                size = len(body)
            mods[sh] = (hash(body), size)
        stats["modules"] = mods
    except Exception:
        pass
    return errs, stats

#  driver
def validate(path, seed=None, partial=False):
    glob_err = []
    data = load(path, glob_err)
    ids = [r[0] for r in data["cases"]]
    if seed is None:
        pre = Counter(i.split("-")[0] for i in ids if isinstance(i, str) and "-" in i)
        seed = int(pre.most_common(1)[0][0]) if pre else 0
    by_case = {sh: defaultdict(list) for sh in NAMES}
    for sh in NAMES:
        for r in data[sh]:
            by_case[sh][r[0]].append(r)
    pat = re.compile(rf"^{seed}-\d\d$")
    bad_fmt = [i for i in ids if not (isinstance(i, str) and pat.match(i))]
    if bad_fmt:
        glob_err.append(("V1", f"case_id not in the format {seed}-NN: {bad_fmt[:5]}"))
    if len(set(ids)) != len(ids):
        glob_err.append(("V1", "duplicate case_id in the cases sheet"))
    if not partial and len(set(ids)) != 50:
        glob_err.append(("V1", f"{len(set(ids))} distinct case_ids, expected exactly 50"))
    for sh in NAMES[1:]:
        for cid in by_case[sh]:
            if cid not in set(ids):
                glob_err.append(("V3", f"{sh}: case_id {cid} does not exist in the cases sheet"))
                break
    results, stats_all = {}, {}
    for cid in sorted(set(i for i in ids if isinstance(i, str))):
        T = {sh: by_case[sh].get(cid, []) for sh in NAMES}
        empty = [sh for sh in NAMES if not T[sh] and sh != "claims"]
        errs, st = [], {}
        if empty:
            errs.append(("V1", f"no rows for this case in: {empty}"))
        else:
            errs, st = check_case(cid, T, seed)
        results[cid], stats_all[cid] = errs, st
    #  variety rules
    if not partial:
        ks = {cid: int(cid.split("-")[1]) for cid in results if re.match(r"^\d+-\d\d$", cid)}
        S = [c for c, kk in ks.items() if kk < 20]
        n1 = sum(1 for c in S if stats_all[c].get("greedy_bad"))
        n2 = sum(1 for c in S if stats_all[c].get("hop_bad"))
        if n1 < 5:
            glob_err.append(("V7", f"variety 1: density-greedy is suboptimal in only {n1} tier-S cases, need 5"))
        if n2 < 5:
            glob_err.append(("V7", f"variety 2: fewest-roads is dearer than cheapest in only {n2} tier-S cases, need 5"))
        ml = [stats_all[c].get("ratio") for c, kk in ks.items() if 20 <= kk <= 45]
        if len(ml) != 26 or any(x is None for x in ml):
            glob_err.append(("V7", "variety 3: safety ratio unavailable for the 26 tier M/L cases"))
        else:
            if any(not Fraction(5, 2) <= x <= 6 for x in ml):
                glob_err.append(("V7", "variety 3: a tier M/L case has rules per switch outside 2.5..6.0"))
            lo = sum(1 for x in ml if x < Fraction(7, 2))
            mid = sum(1 for x in ml if Fraction(7, 2) <= x <= Fraction(24, 5))
            hi = sum(1 for x in ml if x > Fraction(24, 5))
            if lo < 5 or mid < 8 or hi < 5:
                glob_err.append(("V7", f"variety 3: bands (<3.5, 3.5-4.8, >4.8) hold {lo}, {mid}, {hi}; need 5, 8, 5"))
        seen = defaultdict(dict)
        for cid, st in sorted(stats_all.items()):
            for sh, (h, size) in st.get("modules", {}).items():
                if size >= 8:
                    if h in seen[sh]:
                        glob_err.append(("V7", f"variety 4: {cid} and {seen[sh][h]} are equal in module {sh}"))
                    else:
                        seen[sh][h] = cid
    return results, glob_err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--seed", type=int, default=None, help="group seed (default: taken from the case_ids)")
    ap.add_argument("--allow-partial", action="store_true",
                    help="accept fewer than 50 cases and skip the cross-case variety rules (for test files)")
    a = ap.parse_args()
    results, glob_err = validate(a.xlsx, a.seed, a.allow_partial)
    ok = True
    if glob_err:
        ok = False
        print("GLOBAL FAIL")
        for rule, msg in dict.fromkeys(glob_err):
            print(f"    [{rule}] {msg}")
    else:
        print("GLOBAL PASS")
    for cid, errs in results.items():
        if errs:
            ok = False
            print(f"{cid} FAIL")
            for rule, msg in dict.fromkeys(errs):
                print(f"    [{rule}] {msg}")
        else:
            print(f"{cid} PASS")
    npass = sum(1 for e in results.values() if not e)
    print(f"SUMMARY: {npass}/{len(results)} cases PASS, global rules {'PASS' if not glob_err else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
