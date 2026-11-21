"""Plots and tables from results.csv (Section 7.3): one figure per experiment, comparison tables,
growth-fit tables. matplotlib is used for plotting only.

  python -m src.main bench --report results/results.csv  [--plots results/plots] [--tables results/tables.md]

Figures (results/plots/<experiment>.png): left panel the median time in seconds with IQR bars,
right panel the counted operation; log-log axes (semi-log, linear size axis, for the exponential
E2-rec). One line per algorithm, with a legend. DNF sizes are hollow markers at the time predicted
from the fit of the finished sizes (from the row's note). A caption under each figure says what was
measured, on which input, and how; the same captions are in tables.md.

tables.md: for every experiment, a comparison table (time with IQR, ops, memory per algorithm at each
size, and the baseline / primary time ratio), then the growth fits of time, ops and memory (slope or
base, 95 % CI, R^2, mean / max relative error, hold-out error).
"""
import os
import re

from .plan import EXPERIMENTS, x_of, fit_table
from .results import read_rows

PRED_RE = re.compile(r"predicted ([0-9.eE+-]+) s")
MARKERS = ("o", "s", "^", "D")


def _pred(row):
    m = PRED_RE.search(row.note or "")
    return float(m.group(1)) if m else None


def _x_label(e):
    return "W = capacity (weight units)" if e.name == "A2-W" else e.size_label


def caption(e, rows=()):
    algs = " vs ".join(e.algorithms)
    inst = rows[0].instance if rows else e.instance
    scale = "semi-log axes (time and calls on a log scale)" if e.model == "exponential" else "log-log axes"
    op = "; ".join(f"{a}: {k}" for a, (k, _) in e.ops.items())
    return (f"{e.name} (Module {e.module}): {algs} on identical inputs ({inst}). Left: median of 5 timed "
            f"runs after 1 warm-up, bars = IQR, seconds. Right: counted operations ({op}). {scale}. "
            f"Hollow markers = DNF (> 5 min), drawn at the time predicted from the finished sizes. "
            f"Machine: results/environment.txt.")


def plot_experiment(e, rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax_t, ax_o) = plt.subplots(1, 2, figsize=(11, 4.6))
    for k, alg in enumerate(e.algorithms):
        rs = sorted((r for r in rows if r.algorithm == alg), key=lambda r: x_of(r, e))
        mk = MARKERS[k % len(MARKERS)]
        ok = [r for r in rs if r.status == "OK" and isinstance(r.time_s, (int, float))]
        if ok:
            xs = [x_of(r, e) for r in ok]
            line = ax_t.errorbar(xs, [r.time_s for r in ok], yerr=[[r.time_iqr_s / 2 for r in ok]] * 2,
                                 marker=mk, capsize=3, label=alg)
            color = line[0].get_color()
            ops = [(x_of(r, e), r.ops) for r in ok if isinstance(r.ops, (int, float)) and r.ops > 0]
            if ops:
                ax_o.plot([p[0] for p in ops], [p[1] for p in ops], marker=mk, color=color,
                          label=f"{alg}: {e.ops[alg][0]}")
        else:
            color = None
        dnf = [(x_of(r, e), _pred(r)) for r in rs if r.status == "DNF" and _pred(r) is not None
               and isinstance(x_of(r, e), (int, float))]
        if dnf:
            ax_t.plot([p[0] for p in dnf], [p[1] for p in dnf], linestyle="none", marker=mk,
                      markerfacecolor="none", markersize=9, color=color, label=f"{alg}: DNF (predicted)")
    for ax in (ax_t, ax_o):
        ax.set_yscale("log")
        if e.model != "exponential":
            ax.set_xscale("log")
        ax.set_xlabel(_x_label(e))
        ax.grid(True, which="both", alpha=0.3)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=8)
    if any(r.status == "DNF" or (isinstance(r.time_s, (int, float)) and r.time_s > 30) for r in rows):
        ax_t.axhline(300, color="grey", linestyle=":", linewidth=1, label="5-minute DNF limit")
        ax_t.legend(fontsize=8)
    ax_t.set_ylabel("time per run (s), median of 5")
    ax_o.set_ylabel("operations (count)")
    ax_t.set_title(f"{e.name}: time")
    ax_o.set_title(f"{e.name}: counted operations")
    import textwrap
    fig.text(0.01, 0.01, "\n".join(textwrap.wrap(caption(e, rows), 170)), fontsize=7.5, va="bottom")
    fig.tight_layout(rect=(0, 0.12, 1, 1))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def _t(v):
    if not isinstance(v, (int, float)):
        return "–"
    if v >= 1:
        return f"{v:.3f} s"
    if v >= 1e-3:
        return f"{v * 1e3:.2f} ms"
    return f"{v * 1e6:.1f} µs"


def _n(v):
    return f"{v:,}" if isinstance(v, int) else ("–" if v in ("", None) else str(v))


def _mem(v):
    if not isinstance(v, (int, float)):
        return "–"
    return f"{v / 1024:,.0f} KiB" if v < 1024 * 1024 else f"{v / 1024 / 1024:,.1f} MiB"


def comparison_table(e, rows):
    algs = [a for a in e.algorithms if any(r.algorithm == a for r in rows)]
    by = {(r.algorithm, r.size): r for r in rows}
    sizes = []
    for r in rows:
        if r.size not in sizes:
            sizes.append(r.size)
    head = ["size"] + (["W"] if e.name == "A2-W" else [])
    for a in algs:
        head += [f"{a} time (IQR)", f"{a} {e.ops[a][0]}", f"{a} memory"]
    primary, baseline = e.algorithms[0], (e.algorithms[1] if len(e.algorithms) > 1 else None)
    if e.name == "E2-rec":
        primary, baseline = "dp", "recursion"
    ratio = baseline in algs and primary in algs
    if ratio:
        head.append(f"{baseline} / {primary} time")
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in sizes:
        cells = [f"{s:,}"]
        if e.name == "A2-W":
            r0 = next((by[(a, s)] for a in algs if (a, s) in by), None)
            cells.append(_n(r0.size2) if r0 else "–")
        for a in algs:
            r = by.get((a, s))
            if r is None:
                cells += ["–"] * 3
            elif r.status != "OK":
                p = _pred(r)
                cells += [f"{r.status}" + (f" (pred. {_t(p)})" if p else ""), _n(r.ops), "–"]
            else:
                cells += [f"{_t(r.time_s)} ({_t(r.time_iqr_s)})", _n(r.ops), _mem(r.mem_bytes)]
        if ratio:
            rb, rp = by.get((baseline, s)), by.get((primary, s))
            if rb and rp and rb.status == rp.status == "OK" and rp.time_s:
                cells.append(f"{rb.time_s / rp.time_s:,.2f}×")
            else:
                cells.append("–")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def fits_table(e, rows):
    lines = ["| algorithm | metric | fit | 95 % CI | R² | rel. error mean / max | hold-out |",
             "|---|---|---|---|---|---|---|"]
    for metric in ("time_s", "ops", "mem_bytes"):
        for ename, alg, f, msg in fit_table(rows, metric=metric, experiments=(e,)):
            if f is None:
                if metric != "mem_bytes" or "0 usable" not in msg:
                    lines.append(f"| {alg} | {metric} | {msg} | | | | |")
                continue
            if f.model == "power":
                head, lo, hi = f"slope {f.b:.3f}", f.b_ci[0], f.b_ci[1]
            else:
                head, (lo, hi) = f"base {f.base:.3f}", f.base_ci
            ci = f"[{lo:.3f}, {hi:.3f}]" if lo is not None else "n/a"
            ho = f"{100 * f.holdout['rel_error']:.1f} %" if f.holdout else "–"
            note = "" if f.enough else f" (n = {f.n}: no growth claim)"
            lines.append(f"| {alg} | {metric} | {head}{note} | {ci} | {f.r2:.4f} | "
                         f"{100 * f.mean_rel_error:.1f} % / {100 * f.max_rel_error:.1f} % | {ho} |")
    return "\n".join(lines)


def tables_markdown(rows, source="results/results.csv"):
    out = ["# Experiment tables", "",
           f"Generated by `python -m src.main bench --report {source}` from {len(rows)} rows. "
           f"Times are medians of 5 timed runs (IQR in brackets) on the machine in "
           f"`results/environment.txt`. Fits: log-log least squares (slope) or semi-log (base), "
           f"95 % CI from Student's t; hold-out = the fit without the largest size predicting it.", ""]
    for e in EXPERIMENTS:
        rs = [r for r in rows if r.experiment == e.name]
        if not rs:
            continue
        out += [f"## {e.name} — Module {e.module}", "", f"*{caption(e, rs)}*", "",
                f"Figure: `results/plots/{e.name}.png`", "", comparison_table(e, rs), "",
                "Growth fits:", "", fits_table(e, rs), ""]
        notes = sorted({r.note for r in rs if r.status != "OK"})
        if notes:
            out += ["Not finished:", ""] + [f"- {n}" for n in notes] + [""]
    return "\n".join(out)


def make_report(results_path, plots_dir=os.path.join("results", "plots"),
                tables_path=os.path.join("results", "tables.md")):
    rows = read_rows(results_path)
    written = []
    for e in EXPERIMENTS:
        rs = [r for r in rows if r.experiment == e.name]
        if rs:
            written.append(plot_experiment(e, rs, os.path.join(plots_dir, f"{e.name}.png")))
    folder = os.path.dirname(tables_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(tables_path, "w", encoding="utf-8") as f:
        f.write(tables_markdown(rows, results_path.replace(os.sep, "/")))
    written.append(tables_path)
    return rows, written
