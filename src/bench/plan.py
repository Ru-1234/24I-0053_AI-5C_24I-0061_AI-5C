"""The experiment plan: every experiment, its instances, sizes, algorithms, counted operation and
growth model. prediction_log.md refers to these names. The plan is fixed before any run.

Sizes are geometric (ratio 2) except for the exponential recursion baseline (E2-rec), which uses
consecutive sizes: doubling from 6 gives 6, 12, 24, ..., and every size after 12 runs for hours.
This clash between "geometric sizes" and an exponential algorithm is recorded in the README.

Instances (all built outside the timing; seeds fixed):
  * A, D, E pools start at case 1-40, the first tier-L case of group 1, and use consecutive master
    cases (Section 4.3 pooling; see pool.py).
  * B maps are synthetic (networks are never pooled), seed 10 (see synth.py).
  * E1-nearmiss and E2-rec use the trap-49 case 1-49 alone: prefixes of its log / report pair.
"""
from dataclasses import dataclass

from .fit import FITS, FitError, MIN_SIZES
from .timer import DNF_LIMIT_S


POOL_START = "1-40"         # first tier-L case of group 1 (master order); pools of A, D, E start here
NEARMISS_CASE = "1-49"      # the trap-49 case used by E1-nearmiss and E2-rec
POOL_CASES = 20             # pools take at most this many consecutive cases from POOL_START


@dataclass(frozen=True)
class Experiment:
    name: str
    module: str
    algorithms: tuple            # (primary, baseline[, extra primary])
    sizes: tuple
    size_label: str              # what "size" means
    size2_label: str             # what "size2" means ("" if unused)
    instance: str                # how the input is built
    ops: dict                    # algorithm -> (main op key, preprocessing keys)
    model: str = "power"         # growth model for the fit: "power" (log-log) or "exponential"


def geometric(start, ratio, count):
    """start, start*ratio, ... (count sizes, integers)."""
    if count < 1 or start < 1 or ratio <= 1:
        raise ValueError("need count >= 1, start >= 1, ratio > 1")
    return tuple(int(round(start * ratio ** k)) for k in range(count))


EXPERIMENTS = (
    Experiment("A1-n", "A", ("dp", "greedy"), geometric(100, 2, 5),
               "n = crates", "W = capacity",
               "first n pooled crates from 1-40 on; W = floor(0.4 * total weight of those n crates)",
               {"dp": ("cells", ()), "greedy": ("items", ("comparisons", "moves"))}),
    Experiment("A2-W", "A", ("dp", "greedy"), (32, 16, 8, 4, 2),
               "divisor d: W = floor(total weight / d)", "W = capacity",
               "the same 1,600 pooled crates from 1-40 on; W = total weight // d for d = 32, 16, 8, 4, 2 "
               "(size2 = W; the fit uses W as x)",
               {"dp": ("cells", ()), "greedy": ("items", ("comparisons", "moves"))}),
    Experiment("B1-deep", "B", ("dijkstra", "bellman-ford", "bfs"), geometric(1000, 2, 5),
               "V = locations", "E = roads",
               "synthetic corridor map: synthetic_network(V, extra=0.5, window=8, seed=10); source 0; "
               "all roads open; note records the hop depth",
               {"dijkstra": ("relaxations", ("steps",)), "bellman-ford": ("relaxations", ("steps",)),
                "bfs": ("edges", ("steps",))}),
    Experiment("B2-shallow", "B", ("dijkstra", "bellman-ford", "bfs"), geometric(1000, 2, 5),
               "V = locations", "E = roads",
               "synthetic random map: synthetic_network(V, extra=0.5, window=None, seed=10); source 0; "
               "all roads open; note records the hop depth",
               {"dijkstra": ("relaxations", ("steps",)), "bellman-ford": ("relaxations", ("steps",)),
                "bfs": ("edges", ("steps",))}),
    Experiment("D1", "D", ("binary-heap", "list-scan"), geometric(1000, 2, 5),
               "n = alarms", "",
               "first n pooled alarms from 1-40 on (ticks shifted past the previous case)",
               {"binary-heap": ("comparisons", ()), "list-scan": ("comparisons", ())}),
    Experiment("E1-typical", "E", ("kmp", "naive"), geometric(25_000, 2, 5),
               "n = log symbols", "total phrase length",
               "first n symbols of the logs pooled from 1-40 on ('_' joins); the 6 phrases of 1-40; "
               "one run searches all 6 phrases",
               {"kmp": ("comparisons", ("table_comparisons",)), "naive": ("comparisons", ())}),
    Experiment("E1-nearmiss", "E", ("kmp", "naive"), geometric(4_000, 2, 5),
               "n = log symbols", "total phrase length",
               "first n symbols of the trap-49 log of 1-49 (68,127 symbols); its 6 phrases; "
               "one run searches all 6 phrases",
               {"kmp": ("comparisons", ("table_comparisons",)), "naive": ("comparisons", ())}),
    Experiment("E2-dp", "E", ("dp",), geometric(64, 2, 5),
               "m = symbols of each report", "",
               "first m symbols of report_a and of report_b, each pooled from 1-40 on ('_' joins)",
               {"dp": ("cells", ("trace_steps",))}),
    Experiment("E2-rec", "E", ("recursion", "dp"), (6, 7, 8, 9, 10, 11, 12),
               "m = symbols of each report", "",
               "first m symbols of the report pair of 1-49; recursion with no call budget (only the "
               "5-minute DNF rule applies); the DP on the same prefixes",
               {"recursion": ("calls", ()), "dp": ("cells", ("trace_steps",))}, model="exponential"),
    Experiment("E3", "E", ("huffman", "fixed"), geometric(25_000, 2, 5),
               "n = log symbols", "total bits",
               "the same pooled logs as E1-typical; size2 = total encoded bits",
               {"huffman": ("symbols", ("comparisons", "merges", "sort_comparisons")), "fixed": ("symbols", ())}),
)

BY_NAME = {e.name: e for e in EXPERIMENTS}
assert all(len(e.sizes) >= MIN_SIZES for e in EXPERIMENTS)
assert all(set(e.ops) == set(e.algorithms) for e in EXPERIMENTS)


def describe_plan(experiments=EXPERIMENTS):
    lines = []
    for e in experiments:
        lines.append(f"{e.name}  (Module {e.module}, {e.model} fit)")
        lines.append(f"  algorithms : {' vs '.join(e.algorithms)}")
        lines.append(f"  sizes      : {', '.join(f'{s:,}' for s in e.sizes)}   ({e.size_label})")
        if e.size2_label:
            lines.append(f"  size2      : {e.size2_label}")
        lines.append(f"  instance   : {e.instance}")
        ops = "; ".join(f"{a}: {k}" + (f" (pre: {', '.join(p)})" if p else "") for a, (k, p) in e.ops.items())
        lines.append(f"  ops        : {ops}")
    return "\n".join(lines)


def x_of(row, experiment):
    """The x of a row for the fit: size, except A2-W where the capacity W (size2) is the variable."""
    return row.size2 if experiment.name == "A2-W" else row.size


def should_skip(model, xs, ts, x, limit_s=DNF_LIMIT_S):
    """Before running size x: predict its single-run time from the sizes already measured.
    Returns (skip, predicted_s). With fewer than 2 measured sizes nothing is skipped."""
    if len(xs) < 2:
        return False, None
    try:
        p = FITS[model](xs, ts).predict(x)
    except FitError:
        return False, None
    return p > limit_s, p


def fit_table(rows, metric="time_s", experiments=EXPERIMENTS):
    """Fit every (experiment, algorithm) of the results rows; returns a list of
    (experiment, algorithm, Fit or None, message). Only OK rows with a positive value are used."""
    out = []
    by = {}
    for r in rows:
        by.setdefault((r.experiment, r.algorithm), []).append(r)
    known = {e.name: e for e in experiments}
    for (ename, alg), rs in sorted(by.items()):
        e = known.get(ename)
        if e is None:
            out.append((ename, alg, None, "not in the plan"))
            continue
        pts = []
        for r in rs:
            v = getattr(r, metric)
            x = x_of(r, e)
            if r.status == "OK" and isinstance(v, (int, float)) and v > 0 and isinstance(x, (int, float)):
                pts.append((x, v))
        pts.sort()
        if len(pts) < 2:
            out.append((ename, alg, None, f"{len(pts)} usable size(s): no fit"))
            continue
        try:
            f = FITS[e.model]([p[0] for p in pts], [p[1] for p in pts])
        except FitError as err:
            out.append((ename, alg, None, str(err)))
            continue
        out.append((ename, alg, f, f.describe()))
    return out
