"""Experiment runners: build the planned inputs, measure every algorithm on them, write results.csv.

One runner covers every experiment of plan.py. For each experiment the sizes are run in the planned
order; at each size the input is built once and every algorithm of the experiment is measured on
that identical input (timer.measure: warm-up, median of 5, IQR, ops, memory, DNF, check).

Inputs (see plan.py and pool.py):
  * A1-n, A2-W, D1, E1-typical, E2-dp, E3: pools of up to POOL_CASES consecutive master cases from
    POOL_START (1-40) on. The cases are loaded and validated once per run.
  * E1-nearmiss, E2-rec: prefixes of the trap-49 case NEARMISS_CASE (1-49).
  * B1-deep, B2-shallow: synthetic maps from seed 10 (synth.py); adjacency lists built before timing.

DNF (Section 7.3): before each size, the fit of the sizes this algorithm already finished predicts the
new size's time (should_skip); if the prediction is over 5 minutes, the size is not run and its row is
DNF with the predicted time in the note. A run that really takes longer than 5 minutes is DNF as well
(timer.measure), and every larger size of that algorithm is then not run (DNF row, predicted time in
the note when a fit is possible). The largest finished size is the last OK row.

Each output is checked once against its contract before the timed runs (a problem makes the row
FAIL). The checks use only verification code: check_load, check_distances, check_dispatch,
check_script, check_code, and str.find for phrase positions (library calls are fine in verification).
"""
import os
import time
from dataclasses import dataclass, field

from ..loader import load, load_index
from ..modules.inventory import knapsack_dp, greedy_by_ratio, check_load
from ..modules.routes import build_network, dijkstra, bellman_ford, bfs, check_distances
from ..modules.alarms import binary_heap, list_scan, check_dispatch
from ..modules.radio import (kmp_search, naive_search, edit_distance_dp, edit_distance_recursive,
                             check_script, huffman_code, fixed_code, check_code)
from ..validation import validate_case, require
from .fit import FITS, FitError
from .plan import BY_NAME, EXPERIMENTS, POOL_START, NEARMISS_CASE, POOL_CASES, should_skip
from .pool import PoolError, consecutive_ids, pool_crates, pool_alarms, pool_log, pool_reports
from .results import ResultRow, row_from, append_rows, read_rows
from .synth import synthetic_network, hop_depth, GROUP_SEED
from .timer import measure, peak_memory, REPEATS, DNF_LIMIT_S

POOL_SHEETS = ("cases", "crates", "incidents", "radio_log", "radio_patterns", "radio_reports")
A1_SHARE = 0.4                     # A1-n: W = floor(0.4 * total weight of the n crates)
RECURSION_BUDGET = 10 ** 12        # E2-rec: no call budget in practice; only the DNF rule applies


class RunError(ValueError):
    pass


# ---------------------------------------------------------------- results that carry ops

@dataclass
class Batch:
    """Several results of one run (E1: one search per phrase) with their ops summed."""
    parts: tuple
    ops: dict = field(default_factory=dict)
    note: str = ""


def _batch(results):
    ops = {}
    for r in results:
        for k, v in r.ops.items():
            ops[k] = ops.get(k, 0) + v
    return Batch(tuple(results), ops)


@dataclass
class WithPre:
    """A search result plus the preprocessing count of the map it ran on (B: adjacency steps)."""
    result: object
    ops: dict = field(default_factory=dict)
    note: str = ""


# ---------------------------------------------------------------- verification helpers

def all_occurrences(text, pattern):
    """Every overlapping start position of pattern in text (str.find; verification only)."""
    out, i = [], text.find(pattern)
    while i >= 0:
        out.append(i)
        i = text.find(pattern, i + 1)
    return tuple(out)


def check_phrases(inp, out):
    text, phrases = inp
    problems = []
    for p, m in zip(phrases, out.parts):
        if m.positions != all_occurrences(text, p):
            problems.append(f"positions of phrase {p[:12]!r} differ from str.find")
    return problems


def check_bfs(net, search):
    """BFS levels: source 0, every open road joins levels that differ by at most 1, every reached
    location (except the source) has a parent one level up, reached set = whole connected map."""
    d, s = search.dist, search.source
    if d[s] != 0:
        return [f"level of the source is {d[s]}"]
    for u in range(net.V):
        if d[u] < 0:
            return [f"location {u} not reached on a connected map"]
        for v, _, _ in net.adj[u]:
            if abs(d[u] - d[v]) > 1:
                return [f"road {u}-{v} joins levels {d[u]} and {d[v]}"]
        if u != s and d[search.parent[u]] != d[u] - 1:
            return [f"location {u}: parent is not one level up"]
    return []


# ---------------------------------------------------------------- the data an experiment needs

class Context:
    """Loads the master cases once (lazily) and keeps the run settings."""

    def __init__(self, data, start=POOL_START, nearmiss=NEARMISS_CASE, pool_cases=POOL_CASES):
        self.data, self.start, self.nearmiss_id, self.pool_cases = data, start, nearmiss, pool_cases
        self._pool = None
        self._near = None

    @property
    def pool(self):
        if self._pool is None:
            index = load_index(self.data)
            if self.start not in index.cases:
                raise RunError(f"pool start case {self.start} is not in {self.data}")
            left = len(index.order) - index.order.index(self.start)
            ids = consecutive_ids(index, self.start, min(self.pool_cases, left))
            ds = load(self.data, case_ids=ids, sheets=POOL_SHEETS)
            self._pool = [ds.cases[i] for i in ids]
        return self._pool

    @property
    def near(self):
        if self._near is None:
            cid = self.nearmiss_id
            ds = load(self.data, case_ids=[cid], sheets=POOL_SHEETS)
            if cid not in ds.cases:
                raise RunError(f"near-miss case {cid} is not in {self.data}")
            case = ds.cases[cid]
            validate_case(case)
            self._near = require(case, "E")
        return self._near

    def pool_label(self):
        return f"pool of {len(self.pool)} cases from {self.start}"


@dataclass
class Prepared:
    input: object
    instance: str
    size2: object = ""
    note: str = ""


def _a1(ctx, n, e):
    crates = pool_crates(ctx.pool, n)
    W = int(A1_SHARE * sum(c.weight for c in crates))
    return Prepared((crates, W), ctx.pool_label(), W)


def _a2(ctx, d, e, n_crates):
    crates = pool_crates(ctx.pool, n_crates)
    W = sum(c.weight for c in crates) // d
    return Prepared((crates, W), f"{n_crates} crates, {ctx.pool_label()}", W)


def _b(window):
    def build(ctx, V, e):
        locations, roads = synthetic_network(V, extra=0.5, window=window, seed=GROUP_SEED)
        net = build_network(locations, roads)
        shape = "corridor" if window else "random"
        return Prepared(net, f"synthetic {shape} map, seed {GROUP_SEED}", len(roads),
                        f"depth {hop_depth(net)} roads")
    return build


def _d1(ctx, n, e):
    return Prepared(pool_alarms(ctx.pool, n), ctx.pool_label())


def _e1_typical(ctx, n, e):
    phrases = tuple(p.pattern for p in require(ctx.pool[0], "E").patterns)
    return Prepared((pool_log(ctx.pool, n), phrases), ctx.pool_label(), sum(map(len, phrases)))


def _e1_near(ctx, n, e):
    case = ctx.near
    if len(case.radio_log) < n:
        raise PoolError(f"the log of {case.case_id} has {len(case.radio_log)} symbols, {n} needed")
    phrases = tuple(p.pattern for p in case.patterns)
    return Prepared((case.radio_log[:n], phrases), f"log of {case.case_id}", sum(map(len, phrases)))


def _e2_dp(ctx, m, e):
    return Prepared(pool_reports(ctx.pool, m), ctx.pool_label())


def _e2_rec(ctx, m, e):
    case = ctx.near
    if min(len(case.report_a), len(case.report_b)) < m:
        raise PoolError(f"the reports of {case.case_id} are shorter than {m} symbols")
    return Prepared((case.report_a[:m], case.report_b[:m]), f"report pair of {case.case_id}")


def _e3(ctx, n, e):
    return Prepared(pool_log(ctx.pool, n), ctx.pool_label())


def _search_all(search):
    def run(inp):
        text, phrases = inp
        return _batch([search(text, p) for p in phrases])
    return run


def _with_steps(search):
    def run(net):
        r = search(net, 0)
        ops = dict(r.ops)
        ops["steps"] = net.ops.get("steps", 0)
        return WithPre(r, ops)
    return run


def _edit_check(inp, out):
    return check_script(inp[0], inp[1], out)


def _rec_check(inp, out):
    want = edit_distance_dp(*inp).distance
    return [] if out.distance == want else [f"recursion gives {out.distance}, the DP {want}"]


def _search_check(inp, out):
    if out.result.algorithm == "bfs":
        return check_bfs(inp, out.result)
    return check_distances(inp, out.result)


# experiment -> (input builder, {algorithm: (function, check)})
RUNNERS = {
    "A1-n": (_a1, {
        "dp": (lambda i: knapsack_dp(*i), lambda i, o: check_load(i[0], i[1], o)),
        "greedy": (lambda i: greedy_by_ratio(*i), lambda i, o: check_load(i[0], i[1], o))}),
    "A2-W": (_a2, {
        "dp": (lambda i: knapsack_dp(*i), lambda i, o: check_load(i[0], i[1], o)),
        "greedy": (lambda i: greedy_by_ratio(*i), lambda i, o: check_load(i[0], i[1], o))}),
    "B1-deep": (_b(8), {
        "dijkstra": (_with_steps(dijkstra), _search_check),
        "bellman-ford": (_with_steps(bellman_ford), _search_check),
        "bfs": (_with_steps(bfs), _search_check)}),
    "B2-shallow": (_b(None), {
        "dijkstra": (_with_steps(dijkstra), _search_check),
        "bellman-ford": (_with_steps(bellman_ford), _search_check),
        "bfs": (_with_steps(bfs), _search_check)}),
    "D1": (_d1, {
        "binary-heap": (binary_heap, check_dispatch),
        "list-scan": (list_scan, check_dispatch)}),
    "E1-typical": (_e1_typical, {
        "kmp": (_search_all(kmp_search), check_phrases),
        "naive": (_search_all(naive_search), check_phrases)}),
    "E1-nearmiss": (_e1_near, {
        "kmp": (_search_all(kmp_search), check_phrases),
        "naive": (_search_all(naive_search), check_phrases)}),
    "E2-dp": (_e2_dp, {
        "dp": (lambda i: edit_distance_dp(*i), _edit_check)}),
    "E2-rec": (_e2_rec, {
        "recursion": (lambda i: edit_distance_recursive(i[0], i[1], budget=RECURSION_BUDGET), _rec_check),
        "dp": (lambda i: edit_distance_dp(*i), _edit_check)}),
    "E3": (_e3, {
        "huffman": (huffman_code, check_code),
        "fixed": (fixed_code, check_code)}),
}
assert set(RUNNERS) == set(BY_NAME)
assert all(set(RUNNERS[e.name][1]) == set(e.algorithms) for e in EXPERIMENTS)

# Memory (tracemalloc, one extra run) slows Python code down by up to about 25 times, because every
# new int object is traced. It is therefore measured only when the median run took at most
# MEMORY_MAX_S seconds; longer rows say so in the note. The plain recursion is never traced: it keeps
# only its call stack (at most 2m frames) beyond the input.
MEMORY_MAX_S = 5.0
NO_MEMORY = {("E2-rec", "recursion")}


# ---------------------------------------------------------------- notes the report needs

def _result_note(e, alg, out):
    """Facts of the output that the predictions refer to (values, passes, savings ...)."""
    if out is None:
        return ""
    if e.module == "A":
        return f"value {out.value}, weight {out.weight}"
    if e.module == "B" and alg == "bellman-ford":
        return f"passes {out.result.ops.get('passes')}"
    if e.module == "D":
        return f"peak queue {out.ops.get('peak')}"
    if e.name == "E2-dp" or e.name == "E2-rec":
        return f"distance {out.distance}"
    if e.name == "E3":
        return f"bits {out.total_bits}"
    if e.name.startswith("E1"):
        return f"matches {sum(len(m.positions) for m in out.parts)}"
    return ""


def _fit_x(e, size, size2):
    return size2 if e.name == "A2-W" else size


def _prediction(e, xs, ts, x):
    if len(xs) < 2:
        return None
    try:
        return FITS[e.model](xs, ts).predict(x)
    except FitError:
        return None


# ---------------------------------------------------------------- results file

def existing_experiments(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return set()
    return {r.experiment for r in read_rows(path)}


def drop_experiments(path, names):
    """Rewrite results.csv without the rows of the named experiments (used by --replace)."""
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return 0
    rows = read_rows(path)
    keep = [r for r in rows if r.experiment not in names]
    tmp = path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    append_rows(tmp, keep)
    os.replace(tmp, path)
    return len(rows) - len(keep)


# ---------------------------------------------------------------- the runner

def _fmt_row(r):
    t = f"{r.time_s:.4g} s" if isinstance(r.time_s, float) else "-"
    ops = f"{r.ops:,}" if isinstance(r.ops, int) else "-"
    return (f"  {r.experiment:11s} {r.algorithm:12s} size {r.size:>9,}  {r.status:4s} "
            f"time {t:>11s}  ops {ops:>15s}  {r.note}")


def run_experiment(e, ctx, out_path=None, sizes=None, repeats=REPEATS, limit_s=DNF_LIMIT_S,
                   memory=True, log=print):
    """Run one experiment; returns its ResultRows (also appended to out_path one by one)."""
    build, algos = RUNNERS[e.name]
    sizes = tuple(sizes) if sizes is not None else e.sizes
    a1_sizes = getattr(ctx, "a1_sizes", None) or BY_NAME["A1-n"].sizes
    done = {a: ([], []) for a in e.algorithms}       # finished (x, time) per algorithm
    stopped = {a: None for a in e.algorithms}        # size at which the algorithm went DNF
    rows = []
    for size in sizes:
        prep = None
        for alg in e.algorithms:
            fn, check = algos[alg]
            op_key, pre_keys = e.ops[alg]
            xs, ts = done[alg]
            if prep is None:
                if e.name == "A2-W":
                    prep = _a2(ctx, size, e, max(a1_sizes))
                else:
                    prep = build(ctx, size, e)
            x = _fit_x(e, size, prep.size2)
            skip, pred = should_skip(e.model, xs, ts, x, limit_s)
            if stopped[alg] is not None or skip:
                pred = _prediction(e, xs, ts, x)
                why = (f"DNF: not run, size {stopped[alg]:,} was already DNF" if stopped[alg] is not None
                       else "DNF: not run")
                note = why + (f"; predicted {pred:.4g} s from the fit of {len(xs)} finished sizes"
                              if pred is not None else "")
                row = ResultRow(e.module, e.name, alg, prep.instance, size, prep.size2, status="DNF",
                                note="; ".join(p for p in (prep.note, note) if p))
                stopped[alg] = stopped[alg] or size
            else:
                t0 = time.perf_counter()
                m = measure(fn, lambda: prep.input, repeats=repeats, limit_s=limit_s, check=check,
                            memory=False)
                extra = _result_note(e, alg, m.output)
                if m.status == "OK" and memory and (e.name, alg) not in NO_MEMORY:
                    if m.median_s <= MEMORY_MAX_S:
                        m.mem_bytes = peak_memory(fn, prep.input)
                    else:
                        extra = (extra + "; " if extra else "") + \
                            f"memory not measured (median run > {MEMORY_MAX_S:.0f} s)"
                elif m.status == "OK" and (e.name, alg) in NO_MEMORY:
                    extra = (extra + "; " if extra else "") + "memory not measured (call stack only)"
                if m.status == "DNF":
                    stopped[alg] = size
                    pred = _prediction(e, xs, ts, x)
                    if pred is not None:
                        extra = (extra + "; " if extra else "") + \
                            f"predicted {pred:.4g} s from the fit of {len(xs)} finished sizes"
                size2 = prep.size2
                if e.name == "E3" and m.output is not None:
                    size2 = m.output.total_bits
                row = row_from(m, e.module, e.name, alg, prep.instance, size, size2, op_key, pre_keys,
                               "; ".join(p for p in (prep.note, extra) if p))
                if m.status == "OK":
                    xs.append(x)
                    ts.append(m.median_s)
                row.note = (row.note + "; " if row.note else "") + f"wall {time.perf_counter() - t0:.1f} s"
            rows.append(row)
            if out_path:
                append_rows(out_path, [row])
            if log:
                log(_fmt_row(row))
    return rows


def run(names, data, out_path, replace=False, start=POOL_START, nearmiss=NEARMISS_CASE,
        repeats=REPEATS, limit_s=DNF_LIMIT_S, sizes=None, log=print):
    """Run the named experiments ("all" = every one, in plan order). Refuses to add rows for an
    experiment that is already in out_path unless replace=True (then its old rows are removed)."""
    if not names:
        raise RunError("name at least one experiment (or all)")
    if "all" in names:
        chosen = list(EXPERIMENTS)
    else:
        unknown = [n for n in names if n not in BY_NAME]
        if unknown:
            raise RunError(f"unknown experiment(s) {unknown}; known: {', '.join(BY_NAME)}")
        chosen = [BY_NAME[n] for n in dict.fromkeys(names)]
    there = existing_experiments(out_path) & {e.name for e in chosen}
    if there and not replace:
        raise RunError(f"{out_path} already has rows for {sorted(there)}; use --replace to run them again")
    if there:
        n = drop_experiments(out_path, there)
        if log:
            log(f"removed {n} old rows of {sorted(there)} from {out_path}")
    ctx = Context(data, start, nearmiss)
    if sizes and "A1-n" in sizes:
        ctx.a1_sizes = tuple(sizes["A1-n"])
    all_rows = []
    for e in chosen:
        t0 = time.perf_counter()
        if log:
            log(f"{e.name}: {' vs '.join(e.algorithms)}, sizes {', '.join(f'{s:,}' for s in (sizes or {}).get(e.name, e.sizes))}")
        all_rows += run_experiment(e, ctx, out_path, (sizes or {}).get(e.name), repeats, limit_s, log=log)
        if log:
            log(f"{e.name} done in {time.perf_counter() - t0:.1f} s")
    return all_rows
