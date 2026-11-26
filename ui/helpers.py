"""Streamlit-free helpers of the LIFELINE interface.

Everything that turns engine results (src/) into tables, map geometry and text lives here, so it can be
tested without Streamlit. The engine itself is never changed: this file only reads its results.
"""
import base64
import os
import sys
from bisect import bisect_right
from collections import deque
from xml.sax.saxutils import escape

import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:  # lets `streamlit run ui/app.py` import the `src` package
    sys.path.insert(0, REPO_ROOT)

# ---------------------------------------------------------------- names from the project statement

SCENARIOS = {1: "Delta Flood", 2: "Mountain Earthquake", 3: "Coastal Cyclone",
             4: "Urban Flash Flood", 5: "Landslide Corridor", 6: "Outbreak Camp"}
TRAPS = {46: "dock-order trap", 47: "best-looking-crate trap", 48: "shortest-looks-cheapest trap",
         49: "near-miss trap"}
LOC_TYPES = {"D": "Depot (HQ)", "S": "Shelter", "H": "Hospital", "J": "Junction"}
CATEGORY_NAMES = {0: "Food", 2: "Medicine", 3: "Tools", 4: "Rare"}  # 1 is not named in the statement
TIER_TEXT = {"S": "small", "M": "medium", "L": "large", "X": "hostile trap"}

MEASURE_LABELS = [
    ("trips", "Trips made (of 7 days)"),
    ("route_cost", "Total route cost (minutes + penalties)"),
    ("roads_driven", "Roads driven"),
    ("cargo_value", "Cargo value delivered"),
    ("cargo_weight", "Cargo weight delivered"),
    ("alarms_answered", "Alarms answered"),
    ("mean_wait", "Mean alarm wait (ticks)"),
    ("max_wait", "Longest alarm wait (ticks)"),
    ("route_ops", "Route relaxations"),
    ("load_ops", "Loading operations (DP cells / greedy steps)"),
    ("alarm_ops", "Alarm-queue comparisons"),
    ("ms", "Compute time (ms)"),
    ("problems", "Constraint violations"),
]


def category_name(cat):
    return CATEGORY_NAMES.get(cat, f"Category {cat}")


def scenario_name(case):
    return SCENARIOS.get(case.scenario, f"Scenario {case.scenario}")


def case_label(case):
    """One line for pickers: '3-48 · tier X · Coastal Cyclone · shortest-looks-cheapest trap'."""
    parts = [case.case_id, f"tier {case.tier}", scenario_name(case)]
    if case.tier == "X" and case.case_no in TRAPS:
        parts.append(TRAPS[case.case_no])
    return " · ".join(parts)


# ---------------------------------------------------------------- data source discovery

def default_sources():
    """Where the interface looks for data when the user has not typed a path (master first)."""
    return [os.path.join(REPO_ROOT, "data", "master"), os.path.join(REPO_ROOT, "cases.xlsx")]


def source_problem(path):
    """None if `path` looks like a readable data source, else a short message for the user."""
    if not path or not path.strip():
        return "Enter the path of the master folder or of an .xlsx workbook."
    path = path.strip()
    if os.path.isdir(path):
        if not os.path.isfile(os.path.join(path, "cases.csv")):
            return f"The folder {path} has no cases.csv. Unzip the master release into it."
        return None
    if os.path.isfile(path):
        if not path.lower().endswith((".xlsx", ".xlsm")):
            return "Only a folder of CSV files or an .xlsx workbook can be loaded."
        return None
    return f"{path} does not exist."


def first_usable_source():
    for p in default_sources():
        if source_problem(p) is None:
            return p
    return ""


def source_signature(path):
    """Changes when the data on disk changes; part of every cache key."""
    path = path.strip()
    probe = os.path.join(path, "cases.csv") if os.path.isdir(path) else path
    try:
        st = os.stat(probe)
        return f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}"
    except OSError:
        return os.path.abspath(path)


def describe_source(path):
    return "master CSV folder" if os.path.isdir(path.strip()) else "Excel workbook"


def suggest_cases(index, wanted):
    """Case ids for the comparison page: the README campaign cases that exist in this data, else one
    case of each kind (medium, large and the four traps) taken from the data itself."""
    present = [c for c in wanted if c in index.cases]
    if len(present) >= 3:
        return present
    by_no = {}
    for cid in index.order:
        by_no.setdefault(index.cases[cid].case_no, cid)
    picks = [by_no[n] for n in (20, 40, 46, 47, 48, 49) if n in by_no]
    return present + [c for c in picks if c not in present][:max(0, 5 - len(present))]


# ---------------------------------------------------------------- tables for the campaign

def days_table(run):
    """One row per campaign day of one run."""
    rows = []
    for d in run.days:
        st = d.alarm_stats or {}
        rows.append({
            "Day": d.day,
            "Event": d.event,
            "Destination": f"loc {d.target} ({LOC_TYPES.get(d.target_type, d.target_type)})",
            "Roads closed": d.blocked,
            "Reachable": f"{d.reachable:,}/{d.V:,}",
            "Trip": "made" if d.trip else "skipped",
            "Route cost": d.cost if d.trip else None,
            "Roads": len(d.route.roads) if d.trip and d.route is not None else None,
            "Load value": d.value if d.load is not None else None,
            "Load weight": d.load.weight if d.load is not None else None,
            "Alarms": len(d.dispatch.order) if d.dispatch is not None else 0,
            "Mean wait": round(st["mean_wait"], 1) if "mean_wait" in st else None,
            "Checks": "all passed" if not d.problems else f"{len(d.problems)} failed",
        })
    return pd.DataFrame(rows)


def diff_table(diffs):
    """Primary versus baseline, one row per day (coordinator.DayDiff list)."""
    rows = []
    for x in diffs:
        ratio = x.fewest_ratio
        rows.append({
            "Day": x.day,
            "Trip": "made" if x.trip else "skipped",
            "Cheapest route": x.cost,
            "Fewest-roads route": x.fewest_cost,
            "Fewest ÷ cheapest": None if ratio is None else round(ratio, 2),
            "Roads (cheapest)": x.cheapest_roads if x.trip else None,
            "Roads (fewest)": x.fewest_roads if x.trip else None,
            "DP load value": x.value,
            "Greedy load value": x.baseline_value,
            "DP gain": x.value_gap,
            "Heap compares": x.alarm_ops,
            "List-scan compares": x.baseline_alarm_ops,
            "Same release order": "yes" if x.same_order else "NO",
        })
    return pd.DataFrame(rows)


def measures_table(primary, baseline):
    mp, mb = primary.measures(), baseline.measures()
    rows = []
    for key, label in MEASURE_LABELS:
        a, b = mp.get(key), mb.get(key)
        rows.append({"Measure": label, "Primary": _fmt_measure(key, a), "Baseline": _fmt_measure(key, b)})
    return pd.DataFrame(rows)


def _fmt_measure(key, v):
    if v is None:
        return "–"
    if key == "mean_wait":
        return f"{v:,.1f}"
    if key == "ms":
        return f"{v:,.0f}"
    if isinstance(v, (int, float)):
        return f"{v:,}"
    return str(v)


def algorithm_table(run_primary, run_baseline):
    rows = [("Route (Module B)", "route"), ("Loading (Module A)", "load"), ("Alarms (Module D)", "alarms"),
            ("Phrase search (Module E)", "search"), ("Report comparison (Module E)", "edit"),
            ("Log compression (Module E)", "code")]
    return pd.DataFrame([{"Decision": n, "Primary": run_primary.algorithms[k],
                          "Baseline": run_baseline.algorithms[k]} for n, k in rows])


def failure_notes(primary, baseline, diffs):
    """The days where a simple choice performs poorly or a trip is infeasible (Section 7.4 of the
    statement asks the campaign to show this). Returns [(kind, text)], kind in warn / info."""
    out = []
    for d in primary.days:
        if not d.trip:
            out.append(("warn", f"Day {d.day} ({d.event}): destination {d.target} is cut off by the closed roads. "
                                f"The trip is skipped, nothing is delivered, the {len(d.dispatch.order):,} alarms "
                                f"are still answered."))
    for x in diffs:
        if x.trip and x.fewest_ratio is not None and x.fewest_ratio >= 1.5:
            out.append(("warn", f"Day {x.day}: the fewest-roads route ({x.fewest_roads} roads) costs "
                                f"{x.fewest_ratio:.1f}× the cheapest ({x.cheapest_roads} roads). "
                                f"Dijkstra avoids this; a dispatcher choosing the shortest-looking route would not."))
        if x.baseline_value and x.value > x.baseline_value:
            gain = 100.0 * (x.value - x.baseline_value) / x.value
            if gain >= 10:
                out.append(("warn", f"Day {x.day}: greedy loading delivers {x.baseline_value} against the DP's "
                                    f"{x.value} ({gain:.0f}% less)."))
    return out


def radio_rows(radio):
    """Phrase table of a RadioSummary."""
    return pd.DataFrame([{"Phrase #": no, "Length": ln, "Found": f, "Published": c,
                          "Match": "yes" if f == c else "NO"} for no, ln, f, c in radio.phrases])


# ---------------------------------------------------------------- tables for the single-module pages

def crate_table(crates, load, values):
    chosen = set(load.crate_ids)
    rows = []
    for c, v in zip(crates, values):
        rows.append({"Crate": c.crate_id, "Category": category_name(c.cat), "Weight": c.weight,
                     "Base value": c.value, "Value today": v, "Value / weight": round(v / c.weight, 2),
                     "Loaded": c.crate_id in chosen})
    return pd.DataFrame(rows)


def route_steps(net, case, route):
    """The steps of a route with the cost of each (penalty of the location entered)."""
    rows, total = [], 0
    if not route.found:
        return pd.DataFrame(rows)
    for (u, v), rno in zip(zip(route.path, route.path[1:]), route.roads):
        cost = net.minutes[rno] + net.penalty[v]
        total += cost
        rows.append({"From": u, "To": v, "Road": rno, "Minutes": net.minutes[rno], "Penalty": net.penalty[v],
                     "Step cost": cost, "Running cost": total,
                     "Arrives at": LOC_TYPES.get(case.locations[v].type, case.locations[v].type)})
    return pd.DataFrame(rows)


def release_table(alarms, dispatch, limit=500):
    by_id = {a.alarm_id: a for a in alarms}
    rows = []
    for t, aid in dispatch.releases()[:limit]:
        a = by_id[aid]
        rows.append({"Release tick": t, "Alarm": aid, "Priority": a.priority, "Arrived": a.tick,
                     "Wait": t - a.tick})
    return pd.DataFrame(rows)


def wait_by_priority(alarms, dispatch):
    """Mean wait of the alarms of each priority (10 = most urgent). Shows who the queue starves."""
    by_id = {a.alarm_id: a for a in alarms}
    sums, counts = {}, {}
    for t, aid in dispatch.releases():
        p = by_id[aid].priority
        sums[p] = sums.get(p, 0) + (t - by_id[aid].tick)
        counts[p] = counts.get(p, 0) + 1
    ps = [p for p in range(1, 11) if p in counts]  # zero-padded labels keep the chart axis in order
    return pd.DataFrame({"Priority": [f"P{p:02d}" for p in ps],
                         "Mean wait (ticks)": [sums[p] / counts[p] for p in ps]}).set_index("Priority")


def ops_rows(named_ops, keys):
    """named_ops: {algorithm: ops dict}. Returns one row per algorithm with the given counters."""
    return pd.DataFrame([{"Algorithm": n, **{k: o.get(k) for k in keys}} for n, o in named_ops.items()])


def pct(part, whole):
    return 0.0 if not whole else 100.0 * part / whole


# ---------------------------------------------------------------- the map (layered SVG, no dependencies)

# The palette (taken from the analyst-dashboard theme): one base and two secondaries.
#   base = deep wine         (the midnight the story happens in)
#   GOLD = the lifeline      (routes that get through, shelters, buttons, headings)
#   ROSE = the danger        (closed roads, hospitals, alarms, the truck)
# Cream is only text and the paper map.
COLORS = {"base": "#2a0610", "surface": "#3b0d1c", "line": "#6b1f35", "gold": "#ffc933", "rose": "#ff6b7a",
          "ink": "#f8e6d4", "mute": "#d9a98f", "steel": "#a8707f"}

THEMES = {  # the map comes in two looks: wine (night) and cream-white (paper); gold is the route in both
    "night": {"bg": "#220510", "frame": "#6b1f35", "text": "#f8e6d4", "legend": "#d9a98f", "hollow": "#220510",
              "hollow_edge": "#a8707f", "ring": "#f8e6d4", "truck": "#ff6b7a",
              "nodes": {"D": "#f8e6d4", "S": "#ffd966", "H": "#ff6b7a", "J": "#a8707f"},
              "edges": {"open": ("#5a1a2e", 1.2, ""), "closed": ("#ff6b7a", 1.8, "5 4"),
                        "fewest": ("#f8e6d4", 2.6, "2 3"), "ahead": ("#8a6a1a", 3.0, "7 5"),
                        "cheapest": ("#ffc933", 4.2, "")}},
    "paper": {"bg": "#fffaf3", "frame": "#ead9c8", "text": "#4a0a1e", "legend": "#7a4a50", "hollow": "#fffaf3",
              "hollow_edge": "#b08a90", "ring": "#4a0a1e", "truck": "#d6314a",
              "nodes": {"D": "#4a0a1e", "S": "#e0a800", "H": "#d6314a", "J": "#c9a9b2"},
              "edges": {"open": ("#ead9dd", 1.2, ""), "closed": ("#d6314a", 1.8, "5 4"),
                        "fewest": ("#4a0a1e", 2.4, "2 3"), "ahead": ("#ffe39a", 3.0, "7 5"),
                        "cheapest": ("#f2b200", 4.2, "")}},
}
NODE_COLOURS = THEMES["night"]["nodes"]
EDGE_STYLE = THEMES["night"]["edges"]


def full_levels(case):
    """BFS level of every location on the full road set (closures ignored), so the layout of one case
    is the same on every day. Iterative, no recursion."""
    V = len(case.locations)
    adj = [[] for _ in range(V)]
    for r in case.roads:
        adj[r.u].append(r.v)
        adj[r.v].append(r.u)
    level = [-1] * V
    level[0] = 0
    q = deque([0])
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if level[v] < 0:
                level[v] = level[u] + 1
                q.append(v)
    deepest = max(level) + 1
    return [lv if lv >= 0 else deepest for lv in level], adj


def focus_nodes(adj, route_paths, must_have, limit=260):
    """Locations to draw: the routes, the HQ and the destinations, then their neighbours until `limit`."""
    keep = list(dict.fromkeys([n for p in route_paths for n in p] + list(must_have)))
    chosen = set(keep)
    for n in keep:
        for m in sorted(adj[n]):
            if len(chosen) >= limit:
                return chosen
            chosen.add(m)
    return chosen


def layered_layout(nodes, levels, edges):
    """x = BFS level (dense rank among the levels present), y = barycentre of the neighbours already
    placed in the previous column. Returns {node: (x, y)} with x in 0..1, y in 0..1."""
    cols = sorted({levels[n] for n in nodes})
    rank = {lv: i for i, lv in enumerate(cols)}
    by_col = {i: [] for i in range(len(cols))}
    for n in sorted(nodes):
        by_col[rank[levels[n]]].append(n)
    nbrs = {n: [] for n in nodes}
    for u, v in edges:
        if u in nbrs and v in nbrs:
            nbrs[u].append(v)
            nbrs[v].append(u)
    ypos = {}
    for i in range(len(cols)):
        members = by_col[i]
        if i == 0:
            order = members
        else:
            def key(n):
                ys = [ypos[m] for m in nbrs[n] if m in ypos]
                return (sum(ys) / len(ys) if ys else 0.5, n)
            order = sorted(members, key=key)
        k = len(order)
        for j, n in enumerate(order):
            ypos[n] = (j + 0.5) / k
    width = max(len(cols) - 1, 1)
    return {n: (rank[levels[n]] / width, ypos[n]) for n in nodes}


def map_geometry(case, net, reach, cheapest, fewest, targets, limit=260, progress=None):
    """Nodes and edges of the map of one day. Returns (nodes, edges, positions, note).

    progress: if given (0..number of roads), the cheapest route is drawn as driven up to that step and
    dimmed after it, and the truck sits at that step (the route replay)."""
    levels, adj = full_levels(case)
    paths = [r.path for r in (cheapest, fewest) if r is not None and r.found]
    nodes = focus_nodes(adj, paths, [0] + list(targets), limit)
    pairs = [(r.u, r.v, r.road_no) for r in case.roads if r.u in nodes and r.v in nodes]
    pos = layered_layout(nodes, levels, [(u, v) for u, v, _ in pairs])
    have = cheapest is not None and cheapest.found
    k = len(cheapest.roads) if have else 0
    step = None if progress is None or not have else max(0, min(int(progress), k))
    cheap_edges = set(cheapest.roads if step is None else cheapest.roads[:step]) if have else set()
    ahead_edges = set(cheapest.roads[step:]) if step is not None else set()
    truck = cheapest.path[step] if step is not None else None
    few_edges = set(fewest.roads) if fewest is not None and fewest.found else set()
    on_route = {n for p in paths for n in p}
    edges = []
    for u, v, rno in pairs:
        if rno in cheap_edges:
            state = "cheapest"
        elif rno in ahead_edges:
            state = "ahead"
        elif rno in few_edges:
            state = "fewest"
        elif rno in net.blocked:
            state = "closed"
        else:
            state = "open"
        edges.append((u, v, rno, state))
    nodes_out = []
    for n in sorted(nodes):
        x, y = pos[n]
        nodes_out.append({"id": n, "x": x, "y": y, "type": case.locations[n].type,
                          "penalty": case.locations[n].penalty, "target": n in targets,
                          "route": n in on_route, "reachable": n in reach, "truck": n == truck})
    note = ""
    if len(case.locations) > len(nodes):
        note = (f"Showing {len(nodes)} of {len(case.locations):,} locations: the routes, the HQ, the "
                f"destinations and their neighbours.")
    return nodes_out, edges, pos, note


def map_svg(nodes, edges, pos, width=1000, height=520, cheapest_label="cheapest", fewest_label="fewest roads",
            theme="night", animate=True, draw=True):
    """SVG text of the map. Left to right = roads from the HQ; red dashed = closed today; hollow ring =
    cut off from the HQ today; the truck (if any) is the ringed dot.

    animate: the cheapest route draws itself from the HQ outwards, closed roads blink, destinations
    pulse and the road still to drive flows (SMIL, so it also moves when the SVG is used as an <img>)."""
    T = THEMES.get(theme, THEMES["night"])
    pad_l, pad_r, pad_t, pad_b = 40, 40, 30, 54
    w, h = width - pad_l - pad_r, height - pad_t - pad_b
    P = {n: (pad_l + x * w, pad_t + y * h) for n, (x, y) in pos.items()}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
           f'font-family="Inter, Segoe UI, Helvetica, Arial, sans-serif">',
           f'<rect width="{width}" height="{height}" rx="10" fill="{T["bg"]}" stroke="{T["frame"]}"/>']
    for state in ("open", "closed", "fewest", "ahead", "cheapest"):  # draw important roads last
        colour, sw, dash = T["edges"][state]
        for u, v, _rno, s in edges:
            if s != state:
                continue
            (x1, y1), (x2, y2) = P[u], P[v]
            d = f' stroke-dasharray="{dash}"' if dash else ""
            anim = ""
            if animate and state == "closed":
                anim = '<animate attributeName="opacity" values="1;0.25;1" dur="1.8s" repeatCount="indefinite"/>'
            elif animate and state == "ahead":
                anim = '<animate attributeName="stroke-dashoffset" from="12" to="0" dur="0.7s" repeatCount="indefinite"/>'
            elif animate and draw and state == "cheapest":  # the route draws itself, left to right
                length = max(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5, 1.0)
                delay = (min(x1, x2) - pad_l) / max(w, 1) * 1.1
                d = f' stroke-dasharray="{length:.1f} {length:.1f}" stroke-dashoffset="{length:.1f}"'
                anim = (f'<animate attributeName="stroke-dashoffset" from="{length:.1f}" to="0" dur="0.7s" '
                        f'begin="{delay:.2f}s" fill="freeze"/>')
            out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{colour}" '
                       f'stroke-width="{sw}"{d} stroke-linecap="round">{anim}</line>')
    big = len(nodes) <= 60
    for nd in nodes:
        x, y = P[nd["id"]]
        colour = T["nodes"].get(nd["type"], "#8a94a6")
        r = 9 if nd["target"] or nd["id"] == 0 else (6.5 if nd["route"] else 4.2)
        fill = colour if nd["reachable"] else T["hollow"]
        stroke = colour if nd["reachable"] else T["hollow_edge"]
        extra = ' stroke-width="3"' if nd["target"] else ' stroke-width="1.6"'
        if animate and nd["target"]:  # destinations send out a ripple
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="none" stroke="{colour}" stroke-width="2">'
                       f'<animate attributeName="r" values="{r};{r + 16}" dur="2s" repeatCount="indefinite"/>'
                       f'<animate attributeName="opacity" values="0.8;0" dur="2s" repeatCount="indefinite"/></circle>')
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}"{extra}>'
                   f'<title>location {nd["id"]} · {escape(LOC_TYPES.get(nd["type"], nd["type"]))} · '
                   f'penalty {nd["penalty"]}{"" if nd["reachable"] else " · cut off today"}</title></circle>')
        if nd["id"] == 0 or nd["target"] or (big and nd["route"]):
            tag = "HQ" if nd["id"] == 0 else str(nd["id"])
            out.append(f'<text x="{x:.1f}" y="{y - r - 4:.1f}" font-size="11" text-anchor="middle" '
                       f'font-weight="700" fill="{T["text"]}">{escape(tag)}</text>')
    for nd in nodes:
        if nd.get("truck"):
            x, y = P[nd["id"]]
            pulse = ('<animate attributeName="r" values="14;19;14" dur="1.4s" repeatCount="indefinite"/>'
                     '<animate attributeName="opacity" values="1;0.35;1" dur="1.4s" repeatCount="indefinite"/>'
                     if animate else "")
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="14" fill="none" stroke="{T["ring"]}" '
                       f'stroke-width="3">{pulse}</circle>')
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{T["truck"]}"/>')
            out.append(f'<text x="{x:.1f}" y="{y + 31:.1f}" font-size="10" text-anchor="middle" font-weight="800" '
                       f'fill="{T["truck"]}">TRUCK</text>')
    lx = pad_l
    ly = height - 22
    items = [(T["edges"]["cheapest"][0], cheapest_label, ""), (T["edges"]["fewest"][0], fewest_label, "2 3"),
             (T["edges"]["closed"][0], "closed today", "5 4")]
    if any(e[3] == "ahead" for e in edges):
        items.append((T["edges"]["ahead"][0], "still to drive", "7 5"))
    items.append((T["edges"]["open"][0], "open road", ""))
    for colour, text, dash in items:
        d = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'<line x1="{lx}" y1="{ly}" x2="{lx + 26}" y2="{ly}" stroke="{colour}" stroke-width="3"{d}/>')
        out.append(f'<text x="{lx + 32}" y="{ly + 4}" font-size="11" fill="{T["legend"]}">{escape(text)}</text>')
        lx += 32 + 7 * len(text) + 22
    for code, label in (("D", "depot"), ("S", "shelter"), ("H", "hospital"), ("J", "junction")):
        out.append(f'<circle cx="{lx + 5}" cy="{ly}" r="5" fill="{T["nodes"][code]}" stroke="{T["frame"]}"/>')
        out.append(f'<text x="{lx + 15}" y="{ly + 4}" font-size="11" fill="{T["legend"]}">{label}</text>')
        lx += 15 + 7 * len(label) + 16
    out.append(f'<circle cx="{lx + 5}" cy="{ly}" r="5" fill="{T["hollow"]}" stroke="{T["hollow_edge"]}" stroke-width="1.6"/>')
    out.append(f'<text x="{lx + 15}" y="{ly + 4}" font-size="11" fill="{T["legend"]}">cut off</text>')
    out.append("</svg>")
    return "".join(out)


def svg_img_tag(svg):
    """An <img> with the SVG inline as base64. Reliable in st.markdown(unsafe_allow_html=True)."""
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img style="width:100%;height:auto" src="data:image/svg+xml;base64,{b64}"/>'


# ---------------------------------------------------------------- storytelling (text built from the real numbers)

def case_story(case):
    """The opening of the story: a few sentences about this case, built only from its data."""
    kinds = {}
    for loc in case.locations:
        kinds[loc.type] = kinds.get(loc.type, 0) + 1
    out = [f"{scenario_name(case)}. The roads are failing and the clock is running.",
           f"HQ sits among {len(case.locations):,} locations joined by {len(case.roads):,} roads; "
           f"{kinds.get('S', 0):,} shelters and {kinds.get('H', 0):,} hospitals are waiting for help.",
           f"One truck with room for {case.capacity:,} kg, {len(case.crates):,} crates on the dock. "
           f"Every choice costs minutes, and minutes are lives."]
    if case.waves:
        out.append(f"{len(case.waves)} wave{'s' if len(case.waves) != 1 else ''} of road closures will cut the map this week.")
    if case.incidents:
        out.append(f"{len(case.incidents):,} alarms will reach the radio before it is over.")
    out.append("Seven days. The engine has to choose well on every one of them.")
    return out


def day_beats(p, b, x, case):
    """One chapter as beats [(label, text)]: the dawn briefing, the road, the cargo, the radio, the rivals and
    the verdict. Every number comes from the engine's results."""
    where = LOC_TYPES.get(p.target_type, "location").lower()
    change = "nothing changes" if p.changes.lower().startswith("no change") else p.changes
    out = [("Dawn briefing", f"{p.event}: {change}.")]
    if p.blocked:
        out[0] = ("Dawn briefing", f"{p.event}: {change}. {p.blocked:,} road{'s' if p.blocked != 1 else ''} are now "
                                   f"closed, and only {p.reachable:,} of {p.V:,} locations can still be reached from HQ.")
    if p.trip and p.route is not None:
        road = f"The truck sets out for the {where} at location {p.target}."
        if p.route.roads:
            road += f" Cheapest way: {p.route.cost:,} over {len(p.route.roads)} roads."
        out.append(("The road", road))
        if p.load is not None:
            line = f"{len(p.load.crate_ids):,} crates worth {p.load.value:,} ride along, {p.load.weight:,} of {p.capacity:,} kg."
            out.append(("The cargo", line))
        elif p.day == 7:
            out.append(("The cargo", "Evacuation day: nothing is loaded, and everyone leaves on one trip."))
    else:
        out.append(("The road", f"The {where} at location {p.target} is cut off. A breadth-first search sees it in "
                                f"time, so the truck stays home instead of driving into a dead end."))
    s = p.alarm_stats or {}
    if s:
        line = f"{s['alarms']:,} alarms reach HQ; the longest wait is {s['max_wait']:,} ticks."
        if p.extra_alarm:
            line += f" A priority-{p.extra_alarm} alarm jumps the queue."
        out.append(("The radio", line))
    rivals = []
    ratio = getattr(x, "fewest_ratio", None)
    if p.trip and ratio and ratio >= 1.5 and p.fewest is not None:
        rivals.append(f"the route with the fewest roads would have cost {p.fewest.cost:,}, {ratio:.1f} times more")
    gap = getattr(x, "value_gap", 0)
    if p.trip and gap and gap > 0:
        rivals.append(f"a greedy packer would have left {gap:,} of value on the dock")
    out.append(("The rivals", ("Today " + " and ".join(rivals) + ".") if rivals else
                "Today the simple choices happen to agree with the exact ones."))
    if p.trip and p.route is not None:
        verdict = "Delivered" + (f" {p.load.value:,} of cargo" if p.load is not None else "") + \
                  f" at a route cost of {p.route.cost:,}."
    else:
        verdict = "No delivery today, but nobody was sent into a dead end."
    out.append(("Verdict", verdict))
    return out


def day_story(p, b, x, case):
    """The chapter as plain sentences (no labels)."""
    return [text for _, text in day_beats(p, b, x, case)]


def damage(p, case):
    """How hurt the network is today, as two shares (0..1): roads closed and locations cut off from HQ."""
    return (p.blocked / max(len(case.roads), 1), max(0.0, (p.V - p.reachable) / max(p.V, 1)))


CAST = [("The road", "Dijkstra", "Bellman-Ford", "finds the cheapest way, not the shortest-looking one"),
        ("The cargo", "Knapsack DP", "Greedy", "packs the most value the truck can legally carry"),
        ("The radio", "Binary heap", "List scan", "always answers the most urgent alarm first"),
        ("The logs", "KMP · edit DP · Huffman", "naive · recursion · fixed bits", "reads, compares and compresses the radio")]


def cast_html():
    """The heroes and their rivals, as four duel cards."""
    cards = "".join(f'<div class="ll-duel" style="animation-delay:{i * 0.12:.2f}s"><div class="ll-duel-tag">{escape(t)}</div>'
                    f'<div class="hero">{escape(h)}</div><div class="vs">versus</div><div class="rival">{escape(r)}</div>'
                    f'<div class="job">{escape(j)}</div></div>' for i, (t, h, r, j) in enumerate(CAST))
    return f'<div class="ll-cast">{cards}</div>'


def epilogue_lines(primary, baseline, diffs):
    """The moral of the week, from the primary run against the baseline."""
    mp, mb = primary.measures(), baseline.measures()
    out = [f"Seven days later: {mp['trips']} trips made, {mp['cargo_value']:,} of cargo value delivered, "
           f"{mp['alarms_answered']:,} alarms answered."]
    more = mp["cargo_value"] - mb["cargo_value"]
    if more > 0:
        out.append(f"Loading with dynamic programming put {more:,} more value on the trucks than greedy would have.")
    dear = [x for x in diffs if x.trip and x.cost and x.fewest_cost and x.fewest_cost > x.cost]
    if dear:
        worst = max(dear, key=lambda x: x.fewest_cost / x.cost)
        out.append(f"The shortest-looking route would have cost up to {worst.fewest_cost / worst.cost:.1f} times more "
                   f"(day {worst.day}).")
    skipped = len(diffs) - mp["trips"]
    if skipped > 0:
        out.append(f"{skipped} trip{'s were' if skipped != 1 else ' was'} skipped because the destination was cut "
                   f"off; the engine saw it coming.")
    out.append("Every route used open roads, every load fit the truck, every alarm was answered most-urgent-first.")
    return out


def sentences_html(sentences, step=0.6, start=0.1):
    """Sentences that fade in one after another (CSS animation-delay)."""
    return "".join(f'<span class="ll-s" style="animation-delay:{start + i * step:.2f}s">{escape(t)} </span>'
                   for i, t in enumerate(sentences))


def story_card_html(sentences, step=0.6, title="The story so far"):
    return (f'<div class="ll-story"><div class="ll-story-tag">{escape(title)}</div>'
            f'<p>{sentences_html(sentences, step)}</p></div>')


def meter_html(label, share):
    pct_ = max(0.0, min(1.0, share)) * 100
    return (f'<div class="ll-meter"><span>{escape(label)} <b>{pct_:.0f}%</b></span>'
            f'<div class="ll-track"><i style="width:{pct_:.1f}%"></i></div></div>')


def chapter_html(p, beats, step=0.6, dmg=None):
    """A chapter card. `beats` is a list of (label, text) from day_beats, or plain sentences."""
    state = "ok" if p.trip else "cut"
    rows = []
    for i, beat in enumerate(beats):
        label, text = beat if isinstance(beat, tuple) else ("", beat)
        tag = f'<span class="ll-tag">{escape(label)}</span>' if label else ""
        rows.append(f'<div class="ll-beat" style="animation-delay:{0.25 + i * step:.2f}s">{tag}{escape(text)}</div>')
    meters = ""
    if dmg is not None:
        meters = ('<div class="ll-meters">' + meter_html("Roads closed", dmg[0]) +
                  meter_html("Locations cut off", dmg[1]) + "</div>")
    return (f'<div class="ll-chapter {state}"><div class="ll-num">DAY {p.day}</div>'
            f'<h4>{escape(p.event)}{"" if p.trip else " · trip skipped"}</h4>{meters}{"".join(rows)}</div>')


def timeline_html(days, active=None):
    """Seven chapters in a row: gold = the trip was made, rose = skipped; the line fills up to the active day."""
    parts = []
    for i, d in enumerate(days):
        cls = "ok" if d.trip else "cut"
        if active == d.day:
            cls += " now"
        parts.append(f'<div class="ll-ch {cls}" style="animation-delay:{i * 0.12:.2f}s"><span class="dot">{d.day}</span>'
                     f'<span class="lab">{escape(d.event)}</span></div>')
    frac = 0.0
    if active is not None and len(days) > 1:
        frac = (next((i for i, d in enumerate(days) if d.day == active), 0)) / (len(days) - 1)
    return f'<div class="ll-timeline" style="--p:{frac:.3f}">{"".join(parts)}</div>'


# ---------------------------------------------------------------- alarms over time (the scrubber)

def alarm_state(stream, dispatch, t, top=8):
    """The queue at tick t: how many alarms have arrived, been answered and are waiting, who is being
    answered now, who is next in line (most urgent first) and the last answers."""
    rel = [(tk, aid) for tk, aid in dispatch.releases() if tk <= t]
    done = {aid for _, aid in rel}
    now = next((aid for tk, aid in rel if tk == t), None)
    waiting = sorted((a for a in stream if a.tick <= t and a.alarm_id not in done),
                     key=lambda a: (-a.priority, a.tick, a.alarm_id))
    by_id = {a.alarm_id: a for a in stream}
    nxt = pd.DataFrame([{"Alarm": a.alarm_id, "Priority": a.priority, "Arrived": a.tick, "Waiting so far": t - a.tick}
                        for a in waiting[:top]])
    last = pd.DataFrame([{"Tick": tk, "Alarm": aid, "Priority": by_id[aid].priority, "Waited": tk - by_id[aid].tick}
                         for tk, aid in rel[-5:][::-1]])
    return {"arrived": sum(1 for a in stream if a.tick <= t), "answered": len(rel), "waiting": len(waiting),
            "now": by_id.get(now), "next": nxt, "last": last}


def backlog_series(stream, dispatch, points=150):
    """Number of waiting alarms over time, sampled at `points` ticks (for the backlog chart)."""
    arrivals = sorted(a.tick for a in stream)
    releases = sorted(dispatch.ticks)
    lo, hi = arrivals[0], max(releases[-1], arrivals[-1])
    ticks = sorted({lo + (hi - lo) * i // max(points - 1, 1) for i in range(points)})
    return pd.DataFrame({"Waiting alarms": [bisect_right(arrivals, t) - bisect_right(releases, t) for t in ticks]},
                        index=pd.Index(ticks, name="tick"))


# ---------------------------------------------------------------- experiments (results/results.csv)

RESULT_COLUMNS = ["module", "experiment", "algorithm", "instance", "size", "size2", "time_s", "time_iqr_s",
                  "ops", "mem_bytes", "status", "note"]


def read_results(path):
    df = pd.read_csv(path)
    missing = [c for c in RESULT_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{os.path.basename(path)} lacks the columns {missing}")
    return df


def experiment_spec(metric, y_title, log_y=True):
    """Vega-Lite spec: one line per algorithm, log-log axes, with the median time."""
    return {
        "mark": {"type": "line", "point": True, "strokeWidth": 2},
        "encoding": {
            "x": {"field": "size", "type": "quantitative", "scale": {"type": "log"},
                  "title": "input size (elements)"},
            "y": {"field": metric, "type": "quantitative",
                  "scale": {"type": "log" if log_y else "linear"}, "title": y_title},
            "color": {"field": "algorithm", "type": "nominal", "title": "algorithm",
                      "scale": {"range": ["#ffc933", "#ff6b7a", "#f8e6d4", "#a8707f", "#d9a98f"]}},
            "tooltip": [{"field": "algorithm"}, {"field": "size"}, {"field": metric},
                        {"field": "status"}],
        },
        "height": 340,
        "config": {"background": None, "view": {"stroke": None},
                   "axis": {"gridColor": "#5a1a2e", "labelColor": "#d9a98f", "titleColor": "#f8e6d4",
                            "domainColor": "#a8707f"},
                   "legend": {"labelColor": "#f8e6d4", "titleColor": "#f8e6d4"}},
    }
