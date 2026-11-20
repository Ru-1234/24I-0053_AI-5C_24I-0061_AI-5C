"""Timing, operation counts and memory for one algorithm on one input (Section 7.3 of the statement).

Measurement method (the same for every experiment):
  * The input is built once by `make_input()` before any timing, so data loading, pooling and
    graph generation are never inside the measured time.
  * One discarded warm-up run, then `repeats` (default 5) timed runs with time.perf_counter().
    The garbage collector is switched off during each timed run and back on between runs.
    Everything runs in one thread of one process.
  * Reported time = median of the timed runs; spread = interquartile range Q3 - Q1, with the
    quartiles taken by statistics.quantiles(..., n=4, method="inclusive").
  * Operation counts come from the result's own `ops` dict (every module result has one). They
    are deterministic, so the warm-up's counts are used; a timed run with different counts is a
    FAIL (a counter that depends on timing would be a bug).
  * Memory = peak bytes allocated by Python during one extra run under tracemalloc, measured after
    the timed runs (tracemalloc slows code down, so it never overlaps a timed run). The input
    already exists when tracing starts, so this is memory beyond the input.
  * DNF rule: a run longer than `limit_s` (default 300 s = 5 minutes) is DNF. The warm-up is the
    first run; if it is over the limit, the timed runs are skipped and the row is DNF. A result
    whose note starts with "DNF" (the recursive baseline's own budget) is DNF as well.
"""
import gc
import statistics
import time
import tracemalloc
from dataclasses import dataclass, field

DNF_LIMIT_S = 300.0        # Section 7.3: a run that exceeds 5 minutes is DNF
REPEATS = 5                # median of 5 runs
WARMUP = 1                 # one discarded warm-up run


@dataclass
class Measurement:
    status: str                       # "OK", "DNF" or "FAIL"
    times: tuple = ()                 # the timed runs in seconds (warm-up excluded)
    median_s: float = None
    iqr_s: float = None
    ops: dict = field(default_factory=dict)
    mem_bytes: int = None
    note: str = ""
    output: object = None             # the algorithm's result from the warm-up run


def median_iqr(times):
    """Median and interquartile range (Q3 - Q1, inclusive quartiles) of a list of seconds."""
    if not times:
        raise ValueError("no times")
    med = statistics.median(times)
    if len(times) < 2:
        return med, 0.0
    q1, _, q3 = statistics.quantiles(times, n=4, method="inclusive")
    return med, q3 - q1


def ops_of(output):
    """The ops dict of a module result (or {} if it has none)."""
    ops = getattr(output, "ops", None)
    return dict(ops) if isinstance(ops, dict) else {}


def _one_run(fn, arg, clock):
    enabled = gc.isenabled()
    gc.disable()
    try:
        t0 = clock()
        out = fn(arg)
        t = clock() - t0
    finally:
        if enabled:
            gc.enable()
    return out, t


def peak_memory(fn, arg):
    """Peak bytes Python allocates while fn(arg) runs (the input already exists)."""
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base, _ = tracemalloc.get_traced_memory()
        fn(arg)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()
    return max(0, peak - base)


def measure(fn, make_input, repeats=REPEATS, warmup=WARMUP, limit_s=DNF_LIMIT_S,
            check=None, memory=True, clock=time.perf_counter):
    """Run fn(input) with the method above and return a Measurement.

    make_input: called once, outside the timing, to build the input.
    check(input, output) -> list of problems; any problem makes the row FAIL (output is wrong).
    clock: injectable for tests.
    """
    if repeats < 1 or warmup < 1:
        raise ValueError("need at least one warm-up and one timed run")
    arg = make_input()

    out, t = _one_run(fn, arg, clock)                    # warm-up (discarded), also the DNF probe
    for _ in range(warmup - 1):
        out, t = _one_run(fn, arg, clock)
    ops = ops_of(out)
    note = getattr(out, "note", "") or ""
    if isinstance(note, str) and note.startswith("DNF"):
        return Measurement("DNF", ops=ops, note=note, output=out)
    if t > limit_s:
        return Measurement("DNF", ops=ops, output=out,
                           note=f"DNF: warm-up run took {t:.1f} s > {limit_s:.0f} s")
    if check is not None:
        problems = list(check(arg, out))
        if problems:
            return Measurement("FAIL", ops=ops, output=out, note=f"FAIL: {problems[0]}")

    times = []
    for _ in range(repeats):
        o, t = _one_run(fn, arg, clock)
        if ops_of(o) != ops:
            return Measurement("FAIL", ops=ops, output=out,
                               note="FAIL: operation counts differ between runs")
        if t > limit_s:
            return Measurement("DNF", ops=ops, output=out,
                               note=f"DNF: a timed run took {t:.1f} s > {limit_s:.0f} s")
        times.append(t)
    med, iqr = median_iqr(times)
    mem = peak_memory(fn, arg) if memory else None
    return Measurement("OK", tuple(times), med, iqr, ops, mem, "", out)
