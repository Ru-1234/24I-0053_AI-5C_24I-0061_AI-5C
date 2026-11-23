"""Figures for the final report (report.pdf).

    python report/make_figures.py            # reads results/results.csv, writes report/figures/*.png

The full figures of `bench --report` (results/plots/, time and operations of every experiment) stay as
they are. For the page limit of the report this script puts two experiments side by side in one figure:
median time with IQR bars, one colour, line style and marker per algorithm (primary blue, baseline
orange, BFS green), log-log axes (semi-log for the exponential E2-rec). It also draws the architecture
diagram (Figure 1). Only the standard library and matplotlib are used; nothing here is timed.
"""
import csv
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from matplotlib.ticker import NullFormatter  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "figures")

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
    "font.size": 9,
    "axes.titlesize": 9.5,
    "axes.labelsize": 9,
    "legend.fontsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "axes.edgecolor": "black",
    "axes.linewidth": 0.8,
})

PRIMARY, BASELINE, THIRD = "#1f77b4", "#ff7f0e", "#2ca02c"
COLOR = {"dp": PRIMARY, "dijkstra": PRIMARY, "binary-heap": PRIMARY, "kmp": PRIMARY, "huffman": PRIMARY,
         "greedy": BASELINE, "bellman-ford": BASELINE, "list-scan": BASELINE, "naive": BASELINE,
         "recursion": BASELINE, "fixed": BASELINE, "bfs": THIRD}

# One style per algorithm: (line style, marker, filled marker?)
STYLE = {
    "dp": ("-", "o", True), "greedy": ("--", "s", False),
    "dijkstra": ("-", "o", True), "bellman-ford": ("--", "s", False), "bfs": (":", "^", True),
    "binary-heap": ("-", "o", True), "list-scan": ("--", "s", False),
    "kmp": ("-", "o", True), "naive": ("--", "s", False),
    "recursion": ("--", "s", False),
    "huffman": ("-", "o", True), "fixed": ("--", "s", False),
}
LABEL = {"dp": "DP", "greedy": "greedy", "dijkstra": "Dijkstra", "bellman-ford": "Bellman-Ford",
         "bfs": "BFS", "binary-heap": "binary heap", "list-scan": "list scan", "kmp": "KMP",
         "naive": "naive search", "recursion": "plain recursion", "huffman": "Huffman",
         "fixed": "fixed 6-bit"}
X_LABEL = {"A1-n": "n = crates", "A2-W": "W = truck capacity (weight units)",
           "B1-deep": "V = locations", "B2-shallow": "V = locations", "D1": "n = alarms",
           "E1-typical": "n = log symbols", "E1-nearmiss": "n = log symbols",
           "E2-dp": "m = symbols per report", "E2-rec": "m = symbols per report",
           "E3": "n = log symbols"}
TITLE = {"A1-n": "(a) A1-n: n and W grow together", "A2-W": "(b) A2-W: W grows, n = 1,600",
         "B1-deep": "(a) B1-deep: corridor maps", "B2-shallow": "(b) B2-shallow: random maps",
         "D1": "(a) D1: alarm queue", "E1-nearmiss": "(b) E1-nearmiss: trap-49 log",
         "E2-rec": "(a) E2-rec: edit distance, small reports", "E3": "(b) E3: compression",
         "E1-typical": "(a) E1-typical: ordinary logs", "E2-dp": "(b) E2-dp: edit-distance DP"}


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def x_of(row):
    return _num(row["size2"]) if row["experiment"] == "A2-W" else _num(row["size"])


def series(rows, exp, alg, key):
    pts = []
    for r in rows:
        if r["experiment"] == exp and r["algorithm"] == alg and r["status"] == "OK":
            x, y = x_of(r), _num(r[key])
            if x is not None and y is not None and y > 0:
                pts.append((x, y, _num(r["time_iqr_s"]) or 0.0))
    return sorted(pts)


def algorithms(rows, exp):
    seen = []
    for r in rows:
        if r["experiment"] == exp and r["algorithm"] not in seen:
            seen.append(r["algorithm"])
    return seen


def panel(ax, rows, exp, key="time_s", algs=None):
    for alg in algs or algorithms(rows, exp):
        pts = series(rows, exp, alg, key)
        if not pts:
            continue
        ls, mk, filled = STYLE.get(alg, ("-", "o", True))
        xs, ys, iqr = zip(*pts)
        col = COLOR.get(alg, "black")
        kw = dict(color=col, linestyle=ls, marker=mk, markersize=4.5, linewidth=1.3,
                  markerfacecolor=col if filled else "white", markeredgecolor=col,
                  label=LABEL.get(alg, alg))
        if key == "time_s":
            ax.errorbar(xs, ys, yerr=[[i / 2 for i in iqr]] * 2, capsize=2, elinewidth=0.7, **kw)
        else:
            ax.plot(xs, ys, **kw)
    ax.set_yscale("log")
    if exp != "E2-rec":
        ax.set_xscale("log")
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_minor_formatter(NullFormatter())
    ax.set_xlabel(X_LABEL[exp])
    ax.set_ylabel("time per run (s), median of 5" if key == "time_s" else "counted operations")
    ax.set_title(TITLE.get(exp, exp) if key == "time_s" else f"{exp}: counted operations")
    ax.grid(True, which="major", color="0.8", linewidth=0.5)
    ax.legend(frameon=True, edgecolor="black", fancybox=False)


def pair(rows, left, right, name, key="time_s"):
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.45))
    panel(axes[0], rows, left, key)
    panel(axes[1], rows, right, key)
    fig.tight_layout()
    path = os.path.join(OUT, name)
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def _box(ax, x, y, w, h, title, lines=(), bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="square,pad=0", fill=False,
                                edgecolor="black", linewidth=1.0))
    ax.text(x + w / 2, y + h - 0.22, title, ha="center", va="top", fontsize=8.5,
            fontweight="bold" if bold else "normal")
    for i, t in enumerate(lines):
        ax.text(x + w / 2, y + h - 0.55 - 0.26 * i, t, ha="center", va="top", fontsize=7.3)


def _arrow(ax, x0, y0, x1, y1, style="-|>"):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle=style, color="black", linewidth=0.9, shrinkA=0, shrinkB=0))


def architecture(name):
    fig, ax = plt.subplots(figsize=(7.0, 4.1))
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 8.2)
    ax.axis("off")
    _box(ax, 0.3, 6.3, 3.6, 1.8, "Master dataset", ["master_release_v1", "one CSV per table + SHA-256"])
    _box(ax, 5.2, 6.3, 3.6, 1.8, "Loader (src/loader)", ["typed Case objects", "load, load_index, iter_cases"])
    _box(ax, 10.1, 6.3, 3.6, 1.8, "Validation (src/validation)", ["Issues per data part", "require(case, module)"])
    _arrow(ax, 3.9, 7.2, 5.2, 7.2)
    _arrow(ax, 8.8, 7.2, 10.1, 7.2)
    ax.add_patch(FancyBboxPatch((0.3, 3.0), 13.4, 2.65, boxstyle="square,pad=0", fill=False,
                                edgecolor="black", linewidth=1.0, linestyle="--"))
    ax.text(0.45, 5.5, "Decision modules (src/modules)", ha="left", va="top", fontsize=8, style="italic")
    mods = [("Module A", "knapsack DP", "greedy"), ("Module B", "Dijkstra + BFS", "Bellman-Ford"),
            ("Module D", "binary heap", "list scan"), ("Module E", "KMP, DP, Huffman", "naive, recursion, 6-bit")]
    for i, (t, pr, bl) in enumerate(mods):
        _box(ax, 0.55 + i * 3.3, 3.2, 3.0, 1.95, t, [f"primary: {pr}", f"baseline: {bl}"])
    _arrow(ax, 11.9, 6.3, 11.9, 5.65)
    ax.text(12.0, 5.85, "validated cases", fontsize=7, ha="left", style="italic")
    _box(ax, 0.3, 0.2, 4.0, 2.2, "Campaign (src/campaign)", ["7 days on one case", "B route, A load, D alarms", "E once; primary + baseline"])
    _box(ax, 5.0, 0.2, 4.0, 2.2, "Outputs", ["results/campaign/", "results/results.csv, plots", "tables.md; CLI src/main.py"])
    _box(ax, 9.7, 0.2, 4.0, 2.2, "Benchmark (src/bench)", ["pools + synthetic maps", "warm-up, median of 5, IQR", "op counts, memory, fits"])
    _arrow(ax, 2.3, 2.4, 2.3, 3.0, style="<|-|>")
    _arrow(ax, 11.7, 2.4, 11.7, 3.0, style="<|-|>")
    _arrow(ax, 4.3, 1.3, 5.0, 1.3)
    _arrow(ax, 9.7, 1.3, 9.0, 1.3)
    fig.tight_layout()
    path = os.path.join(OUT, name)
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    src = argv[0] if argv else os.path.join(ROOT, "results", "results.csv")
    rows = read_rows(src)
    os.makedirs(OUT, exist_ok=True)
    written = [
        architecture("fig1_architecture.png"),
        pair(rows, "A1-n", "A2-W", "fig2_module_a.png"),
        pair(rows, "B1-deep", "B2-shallow", "fig3_module_b.png"),
        pair(rows, "D1", "E1-nearmiss", "fig4_module_d_e1.png"),
        pair(rows, "E2-rec", "E3", "fig5_module_e2_e3.png"),
    ]
    for p in written:
        print(os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
