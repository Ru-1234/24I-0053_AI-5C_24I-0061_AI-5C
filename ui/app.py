"""LIFELINE interface (project bonus): a Streamlit front end for the relief-command engine.

Run from the repository root:   streamlit run ui/app.py

The interface only calls the engine in src/ (loader, validation layer, modules A, B, D, E and the
campaign coordinator); it never re-implements an algorithm. Every result shown here comes from the
same functions as the command line, and the constraint checks of the engine are shown next to it.
"""
import contextlib
import hashlib
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from ui import helpers as H  # noqa: E402

try:
    from src.loader import load, load_index, DataError
    from src.validation import validate_case, require, InvalidInputError
    from src.modules import inventory, routes, alarms, radio
    from src.campaign import (CAMPAIGN_SHEETS, DEFAULT_CASES, EVENTS, DAYS, run_campaign, compare,
                              difference_problems, render_campaign, render_summary, all_problems,
                              find_cutoff_case)
    ENGINE_ERROR = None
except ImportError as _e:  # run from the wrong folder, or src/ missing
    ENGINE_ERROR = _e

PAGES = ["Overview", "Seven-day campaign", "Module explorer", "Compare cases", "Experiments"]
TRAP_TEXT = {
    46: "Dock-order trap: the crates arrive already sorted, which punishes sorting that is slow on sorted input.",
    47: "Best-looking-crate trap: one crate with the best value per kg blocks a better combination, so greedy loading loses about 40 %.",
    48: "Shortest-looks-cheapest trap: the route with the fewest roads costs far more than the cheapest route.",
    49: "Near-miss trap: phrases that almost match at half of all positions, so naive search is slow and KMP is not.",
}
DAY_CHOICES = [("Plain map (no calendar)", 0)] + [(f"Day {d} · {EVENTS[d][0]}" if ENGINE_ERROR is None else f"Day {d}", d)
                                                   for d in range(1, 8)]


# ---------------------------------------------------------------- page setup and style

def setup_page():
    st.set_page_config(page_title="LIFELINE · Relief-command engine", page_icon="🛟", layout="wide")
    st.markdown("""
<style>
:root {--base:#2a0610; --surf:#3b0d1c; --line:#6b1f35; --gold:#ffc933; --rose:#ff6b7a; --ink:#f8e6d4; --mute:#d9a98f;}
.stApp {background: radial-gradient(900px 420px at 6% -8%, #5a0f26 0%, transparent 62%),
                    radial-gradient(700px 360px at 100% 0%, rgba(255,201,51,.08) 0%, transparent 60%), var(--base);}
.block-container {padding-top: 1.4rem; max-width: 1280px;}
[data-testid="stSidebar"] {background: var(--surf); border-right: 1px solid var(--line);}
@keyframes rise {from {opacity: 0; transform: translateY(14px);} to {opacity: 1; transform: none;}}
@keyframes fadein {from {opacity: 0;} to {opacity: 1;}}
@keyframes beat {from {stroke-dashoffset: 100;} to {stroke-dashoffset: 0;}}
@keyframes glow {0%,100% {box-shadow: 0 0 0 0 rgba(255,201,51,.55);} 60% {box-shadow: 0 0 0 12px rgba(255,201,51,0);}}
@keyframes blink {0%,100% {opacity: 1;} 50% {opacity: .25;}}
@keyframes draw {from {transform: scaleX(0);} to {transform: scaleX(1);}}
@keyframes grow {from {width: 0;}}
@keyframes slide {from {opacity: 0; transform: translateX(-12px);} to {opacity: 1; transform: none;}}

[data-testid="stMetric"] {background: var(--surf); border: 1px solid var(--line); border-top: 4px solid var(--gold);
  border-radius: 10px; padding: .7rem .9rem; animation: rise .55s both; transition: transform .18s, box-shadow .18s;}
[data-testid="stMetric"]:hover {transform: translateY(-4px); box-shadow: 0 8px 22px rgba(255,201,51,.2);}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"], [data-testid="column"]:nth-child(2) [data-testid="stMetric"] {animation-delay: .07s;}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"], [data-testid="column"]:nth-child(3) [data-testid="stMetric"] {animation-delay: .14s;}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"], [data-testid="column"]:nth-child(4) [data-testid="stMetric"] {animation-delay: .21s;}
[data-testid="stColumn"]:nth-child(5) [data-testid="stMetric"], [data-testid="column"]:nth-child(5) [data-testid="stMetric"] {animation-delay: .28s;}
[data-testid="stMetricLabel"] p {font-size: .74rem; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: var(--mute);}
[data-testid="stMetricValue"] {font-weight: 900; color: var(--ink);}
h3, h4 {letter-spacing: -.01em; color: var(--gold);}
h3 {border-left: 6px solid var(--rose); padding-left: .6rem;}
button[kind="primary"], [data-testid="stBaseButton-primary"] {background: var(--gold); color: #3a0a14; font-weight: 800;
  border: 0; border-radius: 10px; animation: glow 2.4s infinite;}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {background: #ffd966; color: #3a0a14;}
button[kind="secondary"], [data-testid="stBaseButton-secondary"] {background: transparent; color: var(--gold);
  border: 2px solid var(--gold); border-radius: 10px; font-weight: 800;}
button[kind="secondary"]:hover, [data-testid="stBaseButton-secondary"]:hover {background: rgba(255,201,51,.12); color: #ffd966;}
[data-testid="stExpander"], [data-testid="stVerticalBlockBorderWrapper"] {animation: fadein .6s both;}

.ll-hero {position: relative; overflow: hidden; background: linear-gradient(110deg, #5a0a22 0%, #7b0f2e 55%, #4a0a1e 100%);
  border-bottom: 4px solid var(--gold); border-radius: 10px; padding: 1.25rem 1.5rem 1.15rem; margin-bottom: 1rem;
  animation: rise .6s both;}
.ll-hero h1 {margin: 0; font-size: 2rem; font-weight: 900; color: var(--gold); padding: 0; letter-spacing: -.02em; position: relative;}
.ll-hero h1 span {color: #fff3d6;}
.ll-hero p {margin: .35rem 0 0 0; color: var(--ink); font-size: .95rem; position: relative; max-width: 70%;}
.ll-ecg {position: absolute; right: 1rem; top: .5rem; width: 36%; height: 70px; opacity: .95;}
.ll-ecg path {fill: none; stroke-linecap: round; stroke-linejoin: round; stroke-width: 2.6;}
.ll-ecg .trail {stroke: #9a2a48;}
.ll-ecg .pulse {stroke: var(--gold); stroke-dasharray: 22 78; animation: beat 2.4s linear infinite; filter: drop-shadow(0 0 4px var(--gold));}
.ll-pill {display: inline-block; padding: .1rem .7rem; border-radius: 999px; font-size: .74rem; font-weight: 800;
  text-transform: uppercase; letter-spacing: .05em; background: var(--gold); color: #3a0a14; margin-right: .35rem;}
.ll-pill.ghost {background: rgba(0,0,0,.25); color: var(--ink); border: 1px solid var(--line);}
.ll-pill.alert {background: var(--rose); color: #3a0a14;}
.ll-live::before {content: ""; display: inline-block; width: .55rem; height: .55rem; border-radius: 50%;
  background: var(--rose); margin-right: .4rem; animation: blink 1.2s infinite;}

.ll-note {border-left: 6px solid var(--rose); background: var(--surf); color: var(--ink); padding: .65rem .9rem;
  border-radius: 6px; margin: .4rem 0; font-size: .93rem; animation: rise .5s both;}
.ll-note b {color: var(--rose);}

.ll-story {background: #f8e6d4; color: #4a0a1e; border-radius: 12px; padding: 1rem 1.2rem; margin: .4rem 0 1rem;
  border-left: 8px solid var(--gold); animation: rise .6s both;}
.ll-story-tag {font-size: .72rem; font-weight: 900; letter-spacing: .12em; text-transform: uppercase; color: #b3243c; margin-bottom: .25rem;}
.ll-story p {margin: 0; font-size: 1.04rem; line-height: 1.6; font-weight: 500;}
.ll-s {opacity: 0; animation: fadein .7s forwards;}

.ll-cast {display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: .7rem; margin: .4rem 0 1rem;}
.ll-duel {background: var(--surf); border: 1px solid var(--line); border-radius: 12px; padding: .8rem .9rem; text-align: center;
  animation: rise .6s both; transition: transform .18s, border-color .18s;}
.ll-duel:hover {transform: translateY(-4px); border-color: var(--gold);}
.ll-duel-tag {font-size: .68rem; font-weight: 900; letter-spacing: .12em; text-transform: uppercase; color: var(--mute);}
.ll-duel .hero {font-size: 1.15rem; font-weight: 900; color: var(--gold); margin-top: .2rem;}
.ll-duel .vs {font-size: .68rem; color: var(--mute); text-transform: uppercase; letter-spacing: .15em; margin: .1rem 0;}
.ll-duel .rival {font-size: .95rem; font-weight: 700; color: var(--rose);}
.ll-duel .job {font-size: .78rem; color: var(--ink); margin-top: .4rem; opacity: .85;}

.ll-chapter {background: var(--surf); border: 1px solid var(--line); border-left: 8px solid var(--gold); border-radius: 12px;
  padding: .9rem 1.2rem; margin: .5rem 0; position: relative; overflow: hidden; animation: rise .5s both;}
.ll-chapter.cut {border-left-color: var(--rose);}
.ll-chapter .ll-num {position: absolute; right: 1rem; top: -.2rem; font-size: 3.4rem; font-weight: 900; color: rgba(248,230,212,.07);}
.ll-chapter h4 {margin: 0 0 .4rem 0; color: var(--ink); padding: 0; font-size: 1.25rem;}
.ll-beat {line-height: 1.55; color: var(--ink); margin: .25rem 0; opacity: 0; animation: slide .6s forwards;}
.ll-tag {display: inline-block; min-width: 7.2rem; margin-right: .6rem; font-size: .68rem; font-weight: 900; letter-spacing: .1em;
  text-transform: uppercase; color: var(--gold);}
.ll-beat:last-child {font-weight: 800; border-top: 1px dashed var(--line); padding-top: .35rem; margin-top: .45rem;}
.ll-meters {display: flex; gap: 1.2rem; margin: .2rem 0 .5rem; flex-wrap: wrap;}
.ll-meter {flex: 1; min-width: 180px; font-size: .74rem; color: var(--mute); text-transform: uppercase; letter-spacing: .05em;}
.ll-meter b {color: var(--ink);}
.ll-track {height: 8px; border-radius: 999px; background: rgba(0,0,0,.35); overflow: hidden; margin-top: .2rem;}
.ll-track i {display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, #8e1f3a, var(--gold));
  animation: grow 1.1s ease-out both;}

.ll-timeline {display: flex; justify-content: space-between; position: relative; margin: .6rem 0 1rem; padding-top: .2rem;}
.ll-timeline::before {content: ""; position: absolute; left: 4%; right: 4%; top: 1.15rem; height: 3px; background: var(--line);}
.ll-timeline::after {content: ""; position: absolute; left: 4%; top: 1.15rem; height: 3px; background: var(--gold);
  width: calc(92% * var(--p, 1)); animation: grow 1.2s ease-out both;}
.ll-ch {position: relative; z-index: 1; flex: 1; text-align: center; animation: rise .5s both;}
.ll-ch .dot {display: inline-block; width: 2rem; height: 2rem; line-height: 2rem; border-radius: 50%; font-weight: 900;
  background: var(--gold); color: #3a0a14; border: 3px solid var(--base);}
.ll-ch.cut .dot {background: var(--rose);}
.ll-ch.now .dot {animation: glow 1.4s infinite; transform: scale(1.25);}
.ll-ch .lab {display: block; font-size: .72rem; color: var(--mute); margin-top: .2rem;}
.ll-ch.now .lab {color: var(--ink); font-weight: 800;}
@media (prefers-reduced-motion: reduce) {* {animation: none !important; transition: none !important;} .ll-s, .ll-beat {opacity: 1;}}
</style>""", unsafe_allow_html=True)


ECG = ('<svg class="ll-ecg" viewBox="0 0 400 70" preserveAspectRatio="none" aria-hidden="true">'
       '<path class="trail" pathLength="100" d="M0 38 H110 L124 38 L136 10 L150 62 L162 22 L172 38 H250 L262 38 L272 28 L282 46 L292 38 H400"/>'
       '<path class="pulse" pathLength="100" d="M0 38 H110 L124 38 L136 10 L150 62 L162 22 L172 38 H250 L262 38 L272 28 L282 46 L292 38 H400"/>'
       '</svg>')


def hero(case):
    pills = f'<span class="ll-pill">case {case.case_id}</span><span class="ll-pill ghost">tier {case.tier} · ' \
            f'{H.TIER_TEXT.get(case.tier, "")}</span><span class="ll-pill ghost">{H.scenario_name(case)}</span>'
    if case.tier == "X" and case.case_no in H.TRAPS:
        pills += f'<span class="ll-pill alert">{H.TRAPS[case.case_no]}</span>'
    st.markdown(f'<div class="ll-hero">{ECG}<h1>LIFE<span>LINE</span> · relief-command engine</h1>'
                f'<p><span class="ll-live"></span>Route · load · alarms · radio — one seven-day campaign. {pills}</p></div>',
                unsafe_allow_html=True)


@contextlib.contextmanager
def friendly_errors(what="this step"):
    """Turn engine errors into readable messages instead of a traceback (robustness criterion)."""
    try:
        yield
    except InvalidInputError as e:
        st.error(f"**The data cannot be used for {what}.** {e}")
    except DataError as e:
        st.error(f"**The data source could not be read.** {e}")
    except MemoryError:
        st.error(f"Ran out of memory during {what}. Pick a smaller case.")
    except Exception as e:  # noqa: BLE001 - last resort, shown with detail for the developer
        st.error(f"Unexpected problem during {what}: {type(e).__name__}: {e}")
        with st.expander("Technical detail"):
            st.exception(e)


def timed(fn, *args):
    t0 = time.perf_counter()
    out = fn(*args)
    return out, (time.perf_counter() - t0) * 1000.0


# ---------------------------------------------------------------- cached engine calls (keys are plain strings)

@st.cache_resource(show_spinner=False)
def get_index(src, sig):
    return load_index(src)


@st.cache_resource(show_spinner=False)
def get_case(src, sig, cid):
    """Load one case and validate it once (validate_case appends to case.issues, so never call it twice)."""
    ds = load(src, case_ids=[cid], sheets=CAMPAIGN_SHEETS)
    case = ds.cases[cid]
    validate_case(case)
    return case


@st.cache_resource(show_spinner=False)
def get_campaigns(src, sig, cid):
    case = get_case(src, sig, cid)
    primary, baseline = run_campaign(case, "primary"), run_campaign(case, "baseline")
    return primary, baseline, compare(primary, baseline)


@st.cache_resource(show_spinner=False)
def get_load(src, sig, cid, day, algorithm, capacity=0):
    case = get_case(src, sig, cid)
    require(case, "A")
    cap = capacity or case.capacity  # the capacity slider of the explorer overrides the case's truck
    mult = inventory.CAMPAIGN_DAY_MULTIPLIERS.get(day, {}) if day else {}
    values = inventory.day_values(case.crates, mult)
    load_, ms = timed(inventory.ALGORITHMS[algorithm], case.crates, cap, values)
    return {"load": load_, "values": values, "ms": ms,
            "problems": inventory.check_load(case.crates, cap, load_, values)}


@st.cache_resource(show_spinner=False)
def get_route(src, sig, cid, day, algorithm, target, extra=()):
    case = get_case(src, sig, cid)
    if extra:  # what-if: the day's closed roads plus the roads the user closes
        require(case, "B")
        net = routes.case_network(case, day or None, routes.day_closures(case, day or None) | frozenset(extra))
    else:
        net = routes.case_network(case, day or None)  # calls require(case, "B")
    search, ms = timed(routes.ALGORITHMS[algorithm], net, 0)
    level = routes.bfs(net, 0)
    route = routes.extract_route(net, search, target)
    fewest = routes.extract_route(net, level, target)
    problems = routes.check_route(net, route) + routes.check_route(net, fewest)
    if algorithm == "dijkstra":
        problems += routes.check_distances(net, search)
    return {"net": net, "route": route, "fewest": fewest, "reach": set(level.reachable()), "ms": ms,
            "problems": problems}


@st.cache_resource(show_spinner=False)
def get_alarms(src, sig, cid, day, algorithm):
    case = get_case(src, sig, cid)
    require(case, "D")
    stream = alarms.day_alarms(case, day or None)
    dispatch, ms = timed(alarms.ALGORITHMS[algorithm], stream)
    return {"stream": stream, "dispatch": dispatch, "ms": ms,
            "problems": alarms.check_dispatch(stream, dispatch),
            "stats": alarms.summary(stream, dispatch) if stream else {}}


@st.cache_resource(show_spinner=False)
def get_search(src, sig, cid, algorithm):
    case = get_case(src, sig, cid)
    require(case, "E")
    matches, ms = timed(radio.search_phrases, case, algorithm)
    return {"matches": matches, "ms": ms,
            "problems": [f"phrase {no}: found {f}, published {c}" for no, f, c in radio.count_mismatches(case, matches)]}


@st.cache_resource(show_spinner=False)
def get_edit(src, sig, cid, algorithm):
    case = get_case(src, sig, cid)
    require(case, "E")
    ed, ms = timed(radio.compare_reports, case, algorithm)
    problems = []
    if ed.distance is not None and ed.script:
        problems += radio.check_script(case.report_a, case.report_b, ed)
    return {"ed": ed, "ms": ms, "problems": problems}


@st.cache_resource(show_spinner=False)
def get_code(src, sig, cid, algorithm):
    case = get_case(src, sig, cid)
    require(case, "E")
    code, ms = timed(radio.compress_log, case, algorithm)
    return {"code": code, "ms": ms, "problems": radio.check_code(case.radio_log, code)}


# ---------------------------------------------------------------- small widgets

def show_problems(problems, ok_text):
    if problems:
        st.error("**Constraint violations**\n\n" + "\n".join(f"- {p}" for p in problems[:8]))
    else:
        st.success(ok_text)


def day_picker(label, key, allow_plain=True, max_day=7):
    options = [c for c in DAY_CHOICES if (allow_plain or c[1] > 0) and c[1] <= max_day]
    names = [n for n, _ in options]
    pick = st.selectbox(label, names, key=key)
    return dict(options)[pick]


PALETTE = [H.COLORS["gold"], H.COLORS["rose"], H.COLORS["ink"], H.COLORS["steel"]]  # gold, rose, then cream and steel


def bar(df, **kw):
    try:
        st.bar_chart(df, color=PALETTE[:df.shape[1]], **kw)
    except TypeError:  # very old Streamlit without the color argument
        st.bar_chart(df, **kw)


def vega(df, spec):
    try:
        st.vega_lite_chart(df, spec, use_container_width=True)
    except TypeError:  # newer Streamlit versions dropped the argument
        st.vega_lite_chart(df, spec)


def render_map(case, day, route, fewest, label_cheapest="cheapest route", progress=None, net=None, reach=None,
               animate=True):
    if net is None:
        net = routes.case_network(case, day or None)
    if reach is None:
        reach = set(routes.bfs(net, 0).reachable())
    nodes, edges, pos, note = H.map_geometry(case, net, reach, route, fewest, tuple(case.targets), progress=progress)
    theme = str(st.session_state.get("map_look", "Night")).lower()
    # while the truck is dragged along the route, the route must not redraw itself on every step
    svg = H.map_svg(nodes, edges, pos, cheapest_label=label_cheapest, fewest_label="fewest roads", theme=theme,
                    animate=animate, draw=progress is None)
    st.markdown(H.svg_img_tag(svg), unsafe_allow_html=True)
    if note:
        st.caption(note)
    if route is not None and fewest is not None and route.found and fewest.found and route.roads == fewest.roads:
        st.caption("The cheapest route and the fewest-roads route are the same today.")


# ---------------------------------------------------------------- sidebar: data source and case

def sidebar():
    """Returns (src, sig, index, case_id). Stops the script with a helpful message if nothing can be loaded."""
    with st.sidebar:
        st.markdown("## LIFE:orange[LINE]")
        st.caption("Algorithmic relief-command engine")
        st.markdown("**1 · Data**")
        st.session_state.setdefault("source_path", H.first_usable_source())
        typed = st.text_input("Master folder or .xlsx workbook", key="source_path",
                              help="Default: data/master (the master release as CSV files), else cases.xlsx.")
        up = st.file_uploader("…or upload a workbook", type=["xlsx"], key="upload")
        src = typed.strip()
        if up is not None:
            folder = os.path.join(tempfile.gettempdir(), "lifeline_ui")
            os.makedirs(folder, exist_ok=True)
            data = bytes(up.getbuffer())
            tag = hashlib.sha1(data).hexdigest()[:10]
            dest = os.path.join(folder, f"{tag}_{os.path.basename(up.name)}")
            if not os.path.isfile(dest):  # written once, so the cache key stays stable across reruns
                with open(dest, "wb") as f:
                    f.write(data)
            src = dest
            st.caption(f"Using the uploaded workbook {up.name}.")
        problem = H.source_problem(src)
        if problem:
            st.error(problem)
    if problem:
        welcome()
        st.stop()
    sig = H.source_signature(src)
    try:
        with st.sidebar, st.spinner("Reading the list of cases…"):
            index = get_index(src, sig)
    except (DataError, OSError, ImportError) as e:
        st.sidebar.error(f"Could not read the data: {e}")
        welcome()
        st.stop()
    with st.sidebar:
        st.caption(f"{H.describe_source(src)} · {len(index):,} cases")
        st.markdown("**2 · Case**")
        tiers = ["All"] + [t for t in ("S", "M", "L", "X") if index.ids_of_tier(t)]
        tier = st.radio("Tier", tiers, horizontal=True, key="tier",
                        help="S small · M medium · L large · X hostile trap cases")
        options = list(index.order) if tier == "All" else index.ids_of_tier(tier)
        quick = [c for c in DEFAULT_CASES if c in index.cases]
        if quick:
            st.selectbox("Quick pick", ["—"] + quick, key="quick", on_change=_apply_quick,
                         format_func=lambda c: c if c == "—" else f"{c} — {DEFAULT_CASES[c]}")
        if st.session_state.get("case_id") not in options:
            st.session_state["case_id"] = options[0]
        cid = st.selectbox("Case", options, key="case_id",
                           format_func=lambda c: H.case_label(index.cases[c]))
        st.markdown("**3 · Look**")
        st.radio("Map", ["Night", "Paper"], horizontal=True, key="map_look",
                 help="Night: black map. Paper: white map. The route is orange in both.")
    return src, sig, index, cid


def _apply_quick():
    pick = st.session_state.get("quick")
    if pick and pick != "—":
        st.session_state["tier"] = "All"
        st.session_state["case_id"] = pick
    st.session_state["quick"] = "—"


def welcome():
    st.markdown(f'<div class="ll-hero">{ECG}<h1>LIFE<span>LINE</span> · relief-command engine</h1>'
                '<p><span class="ll-live"></span>Load a case, play the seven-day campaign, inspect every algorithm.</p></div>',
                unsafe_allow_html=True)
    st.info("**Start by giving the interface some data** (sidebar).\n\n"
            "1. Unzip the master release into `data/master/` so that `data/master/cases.csv` exists, or\n"
            "2. type the path of a workbook such as `cases.xlsx`, or upload one.")
    if ENGINE_ERROR is not None:
        st.error(f"The engine (`src/`) could not be imported: {ENGINE_ERROR}. "
                 f"Start the app from the repository root: `streamlit run ui/app.py`.")


# ---------------------------------------------------------------- page 1: overview

def page_overview(case):
    with friendly_errors("the overview"):
        st.markdown(H.story_card_html(H.case_story(case), 0.7, "Chapter 0 · the situation"), unsafe_allow_html=True)
        st.markdown("#### The cast")
        st.caption("Four duels will be fought this week. The exact method on the left, the tempting shortcut on the right.")
        st.markdown(H.cast_html(), unsafe_allow_html=True)
        c = st.columns(5)
        c[0].metric("Truck capacity W", f"{case.capacity:,}")
        c[1].metric("Crates", f"{len(case.crates):,}")
        c[2].metric("Locations V", f"{len(case.locations):,}")
        c[3].metric("Roads E", f"{len(case.roads):,}")
        c[4].metric("Closure waves", len(case.waves))
        c = st.columns(5)
        c[0].metric("Alarms", f"{len(case.incidents):,}")
        c[1].metric("Radio log symbols", f"{len(case.radio_log):,}")
        c[2].metric("Report lengths", f"{len(case.report_a)} / {len(case.report_b)}")
        c[3].metric("Edit bound", case.edit_bound)
        c[4].metric("Rescue windows", "not played" if not case.windows else len(case.windows),
                    help="Module C is not one of our modules, so the window filter is not played.")

        if case.tier == "X" and case.case_no in TRAP_TEXT:
            st.markdown(f'<div class="ll-note"><b>Trap case.</b> {TRAP_TEXT[case.case_no]}</div>',
                        unsafe_allow_html=True)

        if case.issues:
            with st.expander(f"⚠️ {len(case.issues)} data issue(s) found by the validation layer", expanded=True):
                for i in case.issues[:20]:
                    st.write(f"- {i}")
                st.caption("A module that needs the affected data part refuses to run on this case.")
        else:
            st.success("The validation layer found no issues: every module can use this case.")

        left, right = st.columns([3, 2])
        with left:
            st.markdown("#### The seven-day calendar")
            rows = []
            for d in DAYS:
                w = routes.CAMPAIGN_DAY_WAVE[d]
                closed = "none" if w is None else ("all waves" if w == "all" else f"wave {w}")
                t = routes.CAMPAIGN_DAY_TARGET[d]
                rows.append({"Day": d, "Event": EVENTS[d][0], "What changes": EVENTS[d][1], "Roads closed": closed,
                             "Destination": f"target_{t} = loc {case.targets[t]}"})
            st.dataframe(pd.DataFrame(rows), hide_index=True)
        with right:
            st.markdown("#### Destinations")
            st.dataframe(pd.DataFrame([{"Target": f"target_{i}", "Location": t,
                                        "Type": H.LOC_TYPES.get(case.locations[t].type, case.locations[t].type),
                                        "Penalty": case.locations[t].penalty}
                                       for i, t in enumerate(case.targets)]), hide_index=True)
            st.caption("Cost of a step = minutes + the penalty of the location entered.")

        a, b, c3 = st.columns(3)
        with a:
            st.markdown("#### Crates by category")
            counts = {}
            for cr in case.crates:
                counts[H.category_name(cr.cat)] = counts.get(H.category_name(cr.cat), 0) + 1
            bar(pd.DataFrame({"crates": counts}))
        with b:
            st.markdown("#### Alarms by priority")
            pr = {f"P{p:02d}": 0 for p in range(1, 11)}
            for al in case.incidents:
                pr[f"P{al.priority:02d}"] += 1
            bar(pd.DataFrame({"alarms": pr}))
        with c3:
            st.markdown("#### Locations by type")
            lt = {}
            for loc in case.locations:
                n = H.LOC_TYPES.get(loc.type, loc.type)
                lt[n] = lt.get(n, 0) + 1
            bar(pd.DataFrame({"locations": lt}))


# ---------------------------------------------------------------- page 2: campaign

def page_campaign(case, src, sig):
    key = (src, sig, case.case_id)
    done = st.session_state.setdefault("campaign_done", set())
    st.markdown("### Seven-day campaign")
    st.caption("Each day the engine applies the day's changes, checks the destination, picks the cheapest route "
               "(Dijkstra), loads the truck (knapsack DP) and answers the alarms (binary heap). The same days are "
               "played again with the baselines (Bellman-Ford, greedy, list scan) on identical inputs.")
    if st.button("▶  Play the seven days", type="primary", key="play_campaign"):
        done.add(key)
    if key not in done:
        st.info("Press **Play the seven days** to run the campaign on this case.")
        return
    with friendly_errors("the campaign"):
        with st.spinner(f"Playing seven days on case {case.case_id} with both algorithm sets…"):
            primary, baseline, diffs = get_campaigns(src, sig, case.case_id)
        problems = all_problems(primary, baseline) + difference_problems(diffs)
        if problems:
            st.error("**Constraint violations**\n\n" + "\n".join(f"- {p}" for p in problems[:10]))
        else:
            st.success("Every constraint held on every day, in both runs: routes use open roads, loads respect the "
                       "capacity, every alarm is released once in urgency order, and primary and baseline agree "
                       "on route cost and release order.")
        mp, mb = primary.measures(), baseline.measures()
        c = st.columns(5)
        c[0].metric("Trips made", f"{mp['trips']} of 7",
                    help="A trip is skipped when the destination is cut off by the closed roads.")
        c[1].metric("Cargo value delivered", f"{mp['cargo_value']:,}",
                    delta=f"{mp['cargo_value'] - mb['cargo_value']:+,} vs greedy")
        c[2].metric("Route cost", f"{mp['route_cost']:,}", help="Same for Bellman-Ford: both are exact.")
        c[3].metric("Alarms answered", f"{mp['alarms_answered']:,}")
        c[4].metric("Mean alarm wait", f"{mp['mean_wait']:,.1f} ticks")

        st.markdown("#### The week as a story")
        story_player(case, primary, baseline, diffs)

        notes = H.failure_notes(primary, baseline, diffs)
        if notes:
            st.markdown("#### Where a simple choice fails")
            for kind, text in notes:
                st.markdown(f'<div class="ll-note">{text}</div>', unsafe_allow_html=True)

        g1, g2 = st.columns(2)
        days = [f"Day {x.day}" for x in diffs]
        with g1:
            st.markdown("#### Cargo value per day")
            bar(pd.DataFrame({"DP (primary)": [x.value for x in diffs],
                              "Greedy (baseline)": [x.baseline_value for x in diffs]}, index=days))
        with g2:
            st.markdown("#### Route cost per day")
            bar(pd.DataFrame({"Cheapest (Dijkstra)": [x.cost if x.trip else None for x in diffs],
                              "Fewest roads": [x.fewest_cost if x.trip else None for x in diffs]}, index=days))
            st.caption("An empty bar means the trip was skipped that day.")

        st.markdown("#### The week")
        st.dataframe(H.days_table(primary), hide_index=True)

        st.markdown("#### Inspect one day")
        labels = {d.day: f"Day {d.day} · {d.event}" + ("" if d.trip else "  ✖ skipped") for d in primary.days}
        day = st.radio("Day", list(labels), format_func=labels.get, horizontal=True, key="inspect_day",
                       label_visibility="collapsed")
        k = day - 1
        day_detail(case, primary.days[k], baseline.days[k], diffs[k])

        st.markdown("#### Radio logs (Module E, once per campaign)")
        radio_block(primary.radio, baseline.radio)

        st.markdown("#### Primary against baseline")
        t1, t2 = st.columns([2, 3])
        with t1:
            st.dataframe(H.algorithm_table(primary, baseline), hide_index=True)
        with t2:
            st.dataframe(H.measures_table(primary, baseline), hide_index=True)
        with st.expander("Day-by-day differences between the two runs"):
            st.dataframe(H.diff_table(diffs), hide_index=True)

        d1, d2 = st.columns(2)
        report = render_campaign(primary, baseline)
        d1.download_button("⬇ Day-by-day report (.txt)", report, file_name=f"campaign_{case.case_id}.txt",
                           mime="text/plain")
        d2.download_button("⬇ The week as a table (.csv)", H.days_table(primary).to_csv(index=False),
                           file_name=f"campaign_{case.case_id}_days.csv", mime="text/csv")


STORY_SPEED = 1.0  # tests set this to 0
STORY_PACE = {"Fast": 2.5, "Normal": 4.5, "Slow": 7.0}  # seconds per chapter


def story_player(case, primary, baseline, diffs):
    """Tell the week day by day: the timeline lights up, the sentences fade in, the map draws the route."""
    st.markdown(H.timeline_html(primary.days), unsafe_allow_html=True)
    c = st.columns([1, 2, 3])
    pace = c[0].radio("Pace", list(STORY_PACE), index=1, horizontal=True, key="story_pace")
    if not c[1].button("🎬  Tell the story, day by day", key="play_story"):
        c[2].caption("Press the button and the seven days play out one chapter at a time.")
        return
    wait = STORY_PACE.get(pace, 4.5) * STORY_SPEED
    progress = st.progress(0.0, text="Day 1")
    stage = st.empty()
    for k, (p, b, x) in enumerate(zip(primary.days, baseline.days, diffs)):
        with stage.container():
            st.markdown(H.timeline_html(primary.days, active=p.day), unsafe_allow_html=True)
            beats = H.day_beats(p, b, x, case)
            st.markdown(H.chapter_html(p, beats, step=max(0.3, min(0.9, wait / (len(beats) + 1))),
                                       dmg=H.damage(p, case)), unsafe_allow_html=True)
            render_map(case, p.day, p.route, p.fewest, "cheapest (Dijkstra)")
        progress.progress((k + 1) / len(primary.days), text=f"Day {p.day} of {len(primary.days)} · {p.event}")
        time.sleep(wait)
    progress.progress(1.0, text="The week is over.")
    st.markdown(H.story_card_html(H.epilogue_lines(primary, baseline, diffs), 0.8, "Epilogue · the moral"),
                unsafe_allow_html=True)


def day_detail(case, p, b, x):
    st.markdown(H.chapter_html(p, H.day_beats(p, b, x, case), 0.35, dmg=H.damage(p, case)), unsafe_allow_html=True)
    st.markdown(f"**Day {p.day} · {p.event}** — {p.changes}")
    c = st.columns(4)
    c[0].metric("Destination", f"loc {p.target}", help=H.LOC_TYPES.get(p.target_type, p.target_type))
    c[1].metric("Roads closed", p.blocked)
    c[2].metric("Reachable from HQ", f"{p.reachable:,} / {p.V:,}")
    c[3].metric("Trip", "made" if p.trip else "skipped")
    if not p.trip:
        st.warning("The destination is cut off today. The engine detects this with BFS and skips the trip: "
                   "no route, no loading. The alarms are still answered.")
    prog = None
    if p.trip and p.route is not None and p.route.roads:
        prog = st.slider("🚚 Drive it: move the truck along the cheapest route", 0, len(p.route.roads),
                         len(p.route.roads), key=f"drive_{case.case_id}_{p.day}")
    render_map(case, p.day, p.route, p.fewest, "cheapest (Dijkstra)", progress=prog)

    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.markdown("**Route · Module B**")
            if p.trip:
                st.write(f"Cheapest: **cost {p.route.cost}** over {len(p.route.roads)} roads "
                         f"(Dijkstra, {p.route.ops.get('relaxations', 0):,} relaxations).")
                st.write(f"Fewest roads: cost {p.fewest.cost} over {len(p.fewest.roads)} roads"
                         + (f" — **{x.fewest_ratio:.1f}× dearer**" if x.fewest_ratio and x.fewest_ratio >= 1.5 else "") + ".")
                st.write(f"Bellman-Ford: cost {b.route.cost}, {b.route.ops.get('relaxations', 0):,} relaxations, "
                         f"{b.route.ops.get('passes', 0)} passes.")
            else:
                st.write("No route.")
        with st.container(border=True):
            st.markdown("**Alarms · Module D**")
            s = p.alarm_stats or {}
            extra = f" Today one alarm of priority {p.extra_alarm} was added at tick 0." if p.extra_alarm else ""
            if s:
                st.write(f"{s['alarms']:,} alarms, mean wait {s['mean_wait']:.1f} ticks, longest wait "
                         f"{s['max_wait']:,}, {s['waiting_at_last_arrival']:,} still waiting when the last one arrives."
                         + extra)
                st.write(f"Heap: {x.alarm_ops:,} comparisons. List scan: {x.baseline_alarm_ops:,} comparisons. "
                         f"Same release order: {'yes' if x.same_order else '**NO**'}.")
            else:
                st.write("No alarms." + extra)
    with right:
        with st.container(border=True):
            st.markdown("**Loading · Module A**")
            if p.load is not None:
                st.write(f"DP: value **{p.load.value}**, weight {p.load.weight}/{p.capacity}, "
                         f"{len(p.load.crate_ids)} crates ({p.load.ops.get('cells', 0):,} table cells).")
                st.write(f"Greedy: value {b.load.value}, weight {b.load.weight}/{p.capacity}"
                         + (f" — **DP delivers {x.value_gap:+d} more**." if x.value_gap > 0 else " — same value."))
                mult = inventory.CAMPAIGN_DAY_MULTIPLIERS.get(p.day, {})
                values = inventory.day_values(case.crates, mult)
                with st.expander("Crates loaded by the DP"):
                    tbl = H.crate_table(case.crates, p.load, values)
                    st.dataframe(tbl[tbl["Loaded"]].drop(columns="Loaded"), hide_index=True)
            elif p.day == 7:
                st.write("Evacuation day: no loading, one-way trip.")
            else:
                st.write("No loading: the trip was skipped.")
        with st.container(border=True):
            st.markdown("**Constraints checked**")
            for text in p.checks:
                warn = "NOT reachable" in text or text.startswith("trip skipped")
                st.write(("⚠️ " if warn else "✅ ") + text)
            for text in p.problems:
                st.write("❌ " + text)
            st.caption("Compute time (ms): " + ", ".join(f"{k} {v:.1f}" for k, v in p.ms.items()))


def radio_block(rp, rb):
    if rp.note:
        st.info(rp.note)
        return
    c = st.columns(3)
    c[0].metric("Phrases matching the published counts",
                f"{sum(1 for _, _, f, n in rp.phrases if f == n)} of {len(rp.phrases)}")
    if rp.distance is not None:
        c[1].metric("Edit distance", rp.distance, delta=f"bound {rp.edit_bound}", delta_color="off")
    saved = H.pct(rp.fixed_bits - rp.bits, rp.fixed_bits)
    c[2].metric("Huffman bits", f"{rp.bits:,}", delta=f"{-saved:.1f}% vs fixed 6-bit", delta_color="inverse")
    t1, t2 = st.columns([3, 2])
    with t1:
        st.dataframe(H.radio_rows(rp), hide_index=True)
        st.caption(f"KMP made {rp.comparisons:,} character comparisons; naive search made {rb.comparisons:,}.")
    with t2:
        base = "DNF (too long for plain recursion)" if rb.distance is None else str(rb.distance)
        st.write(f"Edit distance by DP: **{rp.distance}**; plain recursion: {base}.")
        st.write(f"Log of {rp.log_len:,} symbols: Huffman {rp.bits:,} bits against {rp.fixed_bits:,} bits "
                 f"at a fixed 6 bits per symbol.")
    if rp.problems or rb.problems:
        st.error("\n".join(f"- {p}" for p in rp.problems + rb.problems))


# ---------------------------------------------------------------- page 3: module explorer

def page_explorer(case, src, sig):
    st.markdown("### Module explorer")
    st.caption("Run one module on its own, pick the day's rules and the algorithm, and compare with the baseline.")
    module = st.radio("Module", ["A · Relief inventory", "B · Route planning", "D · Emergency queue",
                                 "E · Radio logs"], horizontal=True, key="module", label_visibility="collapsed")
    with friendly_errors(module.split(" · ")[1].lower()):
        if module.startswith("A"):
            explore_inventory(case, src, sig)
        elif module.startswith("B"):
            explore_routes(case, src, sig)
        elif module.startswith("D"):
            explore_alarms(case, src, sig)
        else:
            explore_radio(case, src, sig)


def _set_pick(key, ids):
    st.session_state[key] = list(ids)


def explore_inventory(case, src, sig):
    c0, c1 = st.columns([2, 3])
    with c0:
        day = day_picker("Day (sets the values of the day)", "a_day", max_day=6)
    with c1:
        cap0 = case.capacity
        cap = st.slider("Truck capacity: drag it and watch DP and greedy react", 1, max(2 * cap0, cap0 + 10), cap0,
                        key=f"a_cap_{case.case_id}")
    with st.spinner("Loading the truck with both algorithms…"):
        dp = get_load(src, sig, case.case_id, day, "dp", cap)
        gr = get_load(src, sig, case.case_id, day, "greedy", cap)
    for r in (dp, gr):
        if r["problems"]:
            show_problems(r["problems"], "")
    if not (dp["problems"] or gr["problems"]):
        st.success("Both loads respect the capacity, use each crate once and have the right totals.")
    c = st.columns(4)
    c[0].metric("DP value (exact)", f"{dp['load'].value:,}")
    c[1].metric("Greedy value", f"{gr['load'].value:,}",
                delta=f"{gr['load'].value - dp['load'].value:+,} vs DP", delta_color="off")
    gap = H.pct(dp["load"].value - gr["load"].value, dp["load"].value)
    c[2].metric("Greedy loses", f"{gap:.1f}%")
    c[3].metric("Truck capacity", f"{cap:,}" + ("" if cap == cap0 else f"  (case: {cap0:,})"))
    if gap >= 10:
        st.markdown('<div class="ll-note">Greedy by value per kg is clearly worse here: one crate with a great ratio '
                    'blocks a better combination. This is the trap the DP is built for.</div>', unsafe_allow_html=True)
    for r, name in ((dp, "DP"), (gr, "Greedy")):
        if r["load"].note:
            st.info(f"{name}: {r['load'].note}")
    a, b = st.columns(2)
    for col, r, name in ((a, dp, "DP · O(n·W)"), (b, gr, "Greedy · O(n log n)")):
        with col, st.container(border=True):
            ld = r["load"]
            st.markdown(f"**{name}**")
            st.progress(min(1.0, ld.weight / cap) if cap else 0.0, text=f"weight {ld.weight:,} of {cap:,}")
            ops = ", ".join(f"{k} {v:,}" for k, v in ld.ops.items())
            st.caption(f"{len(ld.crate_ids):,} crates · {r['ms']:.1f} ms · {ops}")

    st.markdown("#### Beat the engine")
    if len(case.crates) > 300:
        st.info("The loading game is offered for cases with at most 300 crates.")
    else:
        by_id = {cr.crate_id: (cr, v) for cr, v in zip(case.crates, dp["values"])}
        key = f"a_pick_{case.case_id}"
        st.session_state[key] = [i for i in st.session_state.get(key, []) if i in by_id]  # drop stale ids
        st.caption("Pick the crates yourself. The truck can carry the capacity above; the values are the day's values.")
        b1, b2, b3 = st.columns(3)
        b1.button("Reveal the DP answer", on_click=_set_pick, args=(key, dp["load"].crate_ids), key="a_reveal_dp")
        b2.button("Fill with the greedy answer", on_click=_set_pick, args=(key, gr["load"].crate_ids), key="a_reveal_gr")
        b3.button("Clear", on_click=_set_pick, args=(key, []), key="a_clear")
        chosen = st.multiselect("Crates on your truck", list(by_id), key=key,
                                format_func=lambda i: f"#{i} · {H.category_name(by_id[i][0].cat)} · "
                                                      f"{by_id[i][0].weight} kg · value {by_id[i][1]}")
        w = sum(by_id[i][0].weight for i in chosen)
        v = sum(by_id[i][1] for i in chosen)
        st.progress(min(1.0, w / cap) if cap else 0.0, text=f"your weight {w:,} of {cap:,}")
        if w > cap:
            st.error(f"Over capacity by {w - cap:,}. Take a crate off.")
        else:
            best, gv = dp["load"].value, gr["load"].value
            k = st.columns(3)
            k[0].metric("Your value", f"{v:,}")
            k[1].metric("Greedy", f"{gv:,}")
            k[2].metric("Optimum (DP)", f"{best:,}")
            if chosen and v == best:
                st.success("You matched the optimum. The DP could not do better.")
                st.balloons()
            elif chosen and v > gv:
                st.success(f"You beat greedy by {v - gv:,}. {H.pct(v, best):.0f}% of the optimum.")
            elif chosen:
                st.info(f"You are at {H.pct(v, best):.0f}% of the optimum (greedy: {H.pct(gv, best):.0f}%).")
    which = st.radio("Show the crates loaded by", ["DP", "Greedy"], horizontal=True, key="a_which")
    r = dp if which == "DP" else gr
    tbl = H.crate_table(case.crates, r["load"], r["values"])
    st.dataframe(tbl[tbl["Loaded"]].drop(columns="Loaded"), hide_index=True)
    with st.expander("All crates"):
        st.dataframe(tbl, hide_index=True)


def explore_routes(case, src, sig):
    c = st.columns([2, 2, 2])
    with c[0]:
        day = day_picker("Day (sets minutes, penalties and closed roads)", "b_day")
    with c[1]:
        names = [f"target_{i} = loc {t}" for i, t in enumerate(case.targets)] + ["another location…"]
        pick = st.selectbox("Destination", names, key="b_target")
        if pick == "another location…":
            target = int(st.number_input("Location id", min_value=0, max_value=len(case.locations) - 1,
                                         value=len(case.locations) - 1, step=1, key="b_target_id"))
        else:
            target = case.targets[names.index(pick)]
    with c[2]:
        alg = st.radio("Algorithm", ["dijkstra", "bellman-ford"], horizontal=True, key="b_alg",
                       format_func=lambda a: "Dijkstra (primary)" if a == "dijkstra" else "Bellman-Ford (baseline)")
    with st.spinner("Searching the map…"):
        r = get_route(src, sig, case.case_id, day, alg, target)
    route, fewest = r["route"], r["fewest"]
    show_problems(r["problems"], "The route starts at the HQ, ends at the destination, uses only open roads, and "
                                 "its cost matches today's map" + (" (Dijkstra's optimality certificate also holds)."
                                                                   if alg == "dijkstra" else "."))
    k = st.columns(4)
    if route.found:
        k[0].metric("Cheapest cost", f"{route.cost:,}")
        k[1].metric("Roads on it", len(route.roads))
        ratio = fewest.cost / route.cost if route.cost else None
        k[2].metric("Fewest-roads cost", f"{fewest.cost:,}",
                    delta=None if ratio is None else f"{ratio:.2f}× the cheapest", delta_color="off")
        k[3].metric("Compute time", f"{r['ms']:.1f} ms")
    else:
        st.warning(f"**No route.** Location {target} cannot be reached from the HQ over the roads that are open "
                   f"today ({len(r['net'].blocked)} closed). Nothing can be delivered there.")
        k[0].metric("Reachable from HQ", f"{len(r['reach']):,} / {r['net'].V:,}")
        k[1].metric("Roads closed", len(r["net"].blocked))
    steps = H.route_steps(r["net"], case, route) if route.found else None
    prog = None
    if route.found and route.roads:
        n_roads = len(route.roads)
        prog = st.slider("🚚 Drive it: move the truck along the route", 0, n_roads, n_roads,
                         key=f"b_drive_{case.case_id}_{day}_{target}_{alg}")
        so_far = int(steps["Running cost"].iloc[prog - 1]) if prog else 0
        st.caption(f"Step {prog} of {n_roads} · truck at location {route.path[prog]} · cost so far {so_far:,} of {route.cost:,}")
    render_map(case, day, route, fewest, f"cheapest ({alg})", progress=prog, net=r["net"], reach=r["reach"])
    if route.found:
        st.markdown("#### The route, step by step")
        st.dataframe(steps, hide_index=True)
        what_if_closure(case, src, sig, day, alg, target, r)
    with st.expander("Operation counts"):
        st.json({"cheapest": route.ops, "fewest-roads (BFS)": fewest.ops})


def what_if_closure(case, src, sig, day, alg, target, r):
    route, net = r["route"], r["net"]
    if not route.roads:
        return
    with st.expander("What if a road on the route closes? (try it)"):
        labels = {rno: f"road {rno} ({net.ends[rno][0]}–{net.ends[rno][1]}, {net.minutes[rno]} min)"
                  for rno in route.roads}
        none = "— keep every road open —"
        pick = st.selectbox("Close this road", [none] + list(route.roads), key=f"b_cut_{case.case_id}_{day}_{target}_{alg}",
                            format_func=lambda x: x if x == none else labels[x])
        if pick == none:
            st.caption("Pick a road to see how the engine re-plans.")
            return
        r2 = get_route(src, sig, case.case_id, day, alg, target, (pick,))
        new = r2["route"]
        if not new.found:
            st.error(f"Closing road {pick} cuts location {target} off completely: no route is left. "
                     f"This is the situation the campaign handles by skipping the trip.")
        else:
            k = st.columns(3)
            k[0].metric("New cheapest cost", f"{new.cost:,}", delta=f"{new.cost - route.cost:+,} minutes", delta_color="inverse")
            k[1].metric("Roads on the detour", len(new.roads), delta=f"{len(new.roads) - len(route.roads):+d}", delta_color="off")
            k[2].metric("Reachable from HQ", f"{len(r2['reach']):,}")
            st.caption("Orange = the new route; the closed road is the red dashed line.")
        render_map(case, day, new, r2["fewest"], f"new cheapest ({alg})", net=r2["net"], reach=r2["reach"])


def explore_alarms(case, src, sig):
    c = st.columns([2, 3])
    with c[0]:
        day = day_picker("Day (days 2 and 5 add an alarm)", "d_day")
    with c[1]:
        alg = st.radio("Queue", ["binary-heap", "list-scan", "bucket"], horizontal=True, key="d_alg",
                       format_func=lambda a: {"binary-heap": "Binary heap (primary)", "list-scan": "List scan (baseline)",
                                              "bucket": "Bucket queue (extra)"}[a])
    n = len(alarms.day_alarms(case, day or None))
    if alg == "list-scan" and n > 4000:
        st.warning(f"The list scan makes about n·q comparisons; with {n:,} alarms this can take a minute.")
    with st.spinner("Releasing the alarms…"):
        r = get_alarms(src, sig, case.case_id, day, alg)
    if not r["stream"]:
        st.info("This case has no alarms.")
        return
    show_problems(r["problems"], "Every alarm is released once, never before it arrives, one per tick, most urgent first.")
    s = r["stats"]
    k = st.columns(5)
    k[0].metric("Alarms", f"{s['alarms']:,}")
    k[1].metric("Peak backlog", f"{s['peak']:,}")
    k[2].metric("Mean wait", f"{s['mean_wait']:,.1f}")
    k[3].metric("Longest wait", f"{s['max_wait']:,}", help=f"alarm {s['max_wait_alarm'].alarm_id}, priority "
                                                           f"{s['max_wait_alarm'].priority}")
    k[4].metric("Waiting at last arrival", f"{H.pct(s['waiting_at_last_arrival'], s['alarms']):.0f}%")
    if s["waiting_at_last_arrival"] > 0:
        st.markdown('<div class="ll-note">More alarms arrive than can be answered (one per tick), so a backlog builds '
                    'up. The order is right, but low-priority alarms wait the longest: a capacity problem, not a '
                    'data-structure problem.</div>', unsafe_allow_html=True)
    first, last = s["first_tick"], s["last_release"]
    st.markdown("#### Scrub time")
    if last > first:
        t = st.slider("What does the queue look like at tick…", first, last, first,
                      key=f"d_t_{case.case_id}_{day}_{alg}")
        stt = H.alarm_state(r["stream"], r["dispatch"], t)
        k = st.columns(4)
        k[0].metric("Arrived so far", f"{stt['arrived']:,}")
        k[1].metric("Answered", f"{stt['answered']:,}")
        k[2].metric("Waiting now", f"{stt['waiting']:,}")
        now = stt["now"]
        k[3].metric("Answering at this tick", f"#{now.alarm_id} · P{now.priority}" if now else "nobody")
        n1, n2 = st.columns(2)
        with n1:
            st.markdown("**Next in line** (most urgent first)")
            st.dataframe(stt["next"], hide_index=True)
        with n2:
            st.markdown("**Last answered**")
            st.dataframe(stt["last"], hide_index=True)
    else:
        st.caption("Only one release tick: nothing to scrub.")
    st.markdown("#### Backlog over time")
    try:
        st.line_chart(H.backlog_series(r["stream"], r["dispatch"]), color=H.COLORS["rose"])
    except TypeError:
        st.line_chart(H.backlog_series(r["stream"], r["dispatch"]))
    a, b = st.columns(2)
    with a:
        st.markdown("#### Mean wait by priority")
        bar(H.wait_by_priority(r["stream"], r["dispatch"]))
    with b:
        st.markdown("#### The three queues on this stream")
        named, orders = {}, {}
        for name in ("binary-heap", "bucket") + (("list-scan",) if n <= 4000 else ()):
            rr = get_alarms(src, sig, case.case_id, day, name)
            named[name] = {**rr["dispatch"].ops, "ms": round(rr["ms"], 1)}
            orders[name] = rr["dispatch"].order
        st.dataframe(H.ops_rows(named, ["comparisons", "pushes", "pops", "peak", "ms"]), hide_index=True)
        st.caption("Same release order from every queue: " + ("yes" if len(set(orders.values())) == 1 else "NO")
                   + (". List scan skipped (too many alarms)." if n > 4000 else "."))
    st.markdown("#### Release order (first 500)")
    st.dataframe(H.release_table(r["stream"], r["dispatch"]), hide_index=True)


def explore_radio(case, src, sig):
    if not case.radio_log:
        st.info("This case has no radio log.")
        return
    with st.expander("1 · Phrase search — every start position, overlaps included", expanded=True):
        alg = st.radio("Algorithm", ["kmp", "naive"], horizontal=True, key="e_search",
                       format_func=lambda a: "KMP (primary)" if a == "kmp" else "Naive search (baseline)")
        with st.spinner("Searching the log…"):
            r = get_search(src, sig, case.case_id, alg)
            other = get_search(src, sig, case.case_id, "naive" if alg == "kmp" else "kmp")
        show_problems(r["problems"], "Every phrase is found exactly as often as the published count.")
        rows = []
        for p, m, mo in zip(case.patterns, r["matches"], other["matches"]):
            rows.append({"Phrase #": p.pattern_no, "Phrase": p.pattern, "Length": len(p.pattern),
                         "Found": len(m.positions), "Published": p.count,
                         "Comparisons": m.ops.get("comparisons"), f"Comparisons ({'naive' if alg == 'kmp' else 'KMP'})":
                             mo.ops.get("comparisons")})
        st.dataframe(pd.DataFrame(rows), hide_index=True)
        pick = st.selectbox("First positions of phrase", [p.pattern_no for p in case.patterns], key="e_phrase")
        pos = r["matches"][pick].positions
        st.write(f"{len(pos):,} matches. First positions (0-based): " + (", ".join(map(str, pos[:20])) or "none"))
    with st.expander("2 · Report comparison — edit distance and edit script", expanded=True):
        alg = st.radio("Algorithm", ["dp", "recursion"], horizontal=True, key="e_edit",
                       format_func=lambda a: "Dynamic programming (primary)" if a == "dp" else "Plain recursion (baseline)")
        if alg == "recursion":
            st.warning("Plain recursion is exponential. It stops with DNF after 2,000,000 calls, which is the point of the baseline.")
        with st.spinner("Comparing the two reports…"):
            r = get_edit(src, sig, case.case_id, alg)
        ed = r["ed"]
        show_problems(r["problems"], "The edit script turns report a into report b with exactly the reported distance.")
        k = st.columns(4)
        k[0].metric("Edit distance", "DNF" if ed.distance is None else ed.distance)
        k[1].metric("Edit bound (published)", case.edit_bound)
        k[2].metric("Report lengths", f"{len(case.report_a)} / {len(case.report_b)}")
        k[3].metric("Time", f"{r['ms']:.1f} ms")
        if ed.note:
            st.info(ed.note)
        if ed.script:
            with st.expander(f"Edit script ({len(ed.script)} edits)"):
                st.code("\n".join(str(e) for e in ed.script[:300]))
    with st.expander("3 · Compact transmission — prefix-free binary code", expanded=True):
        a, b = st.columns(2)
        h = get_code(src, sig, case.case_id, "huffman")
        f = get_code(src, sig, case.case_id, "fixed")
        show_problems(h["problems"] + f["problems"], "Both codes are prefix-free and decode back to the log.")
        hb, fb = h["code"].total_bits, f["code"].total_bits
        a.metric("Huffman (primary)", f"{hb:,} bits", delta=f"{-H.pct(fb - hb, fb):.1f}% vs fixed", delta_color="inverse")
        b.metric("Fixed 6-bit (baseline)", f"{fb:,} bits")
        bar(pd.DataFrame({"bits": {"Huffman": hb, "Fixed 6-bit": fb}}))
        codes = getattr(h["code"], "codes", None)
        if isinstance(codes, dict):
            freq = {}
            for ch in case.radio_log:
                freq[ch] = freq.get(ch, 0) + 1
            st.dataframe(pd.DataFrame(sorted(({"Symbol": s, "Frequency": freq.get(s, 0), "Codeword": w,
                                               "Bits": len(w)} for s, w in codes.items()),
                                              key=lambda r: (-r["Frequency"], r["Symbol"]))), hide_index=True)


# ---------------------------------------------------------------- page 4: compare cases

def page_compare(index, src, sig):
    st.markdown("### Compare cases")
    st.caption("Play the campaign on several cases (the project asks for at least five, including a tier L case and "
               "a trap) and compare the algorithms across them.")
    wanted = H.suggest_cases(index, list(DEFAULT_CASES))
    st.session_state.setdefault("compare_ids", wanted)
    pending = st.session_state.pop("compare_pending", None)  # set by the search button below
    if pending:
        st.session_state["compare_ids"] = list(dict.fromkeys(st.session_state["compare_ids"] + [pending]))
    st.session_state["compare_ids"] = [c for c in st.session_state["compare_ids"] if c in index.cases]
    ids = st.multiselect("Cases", list(index.order), key="compare_ids",
                         format_func=lambda c: H.case_label(index.cases[c]))
    c = st.columns([1, 1, 3])
    with c[0]:
        go = st.button("▶  Play the campaigns", type="primary", disabled=not ids, key="compare_go")
    with c[1]:
        find = st.button("Find a cut-off landslide case", key="compare_find",
                         help="Scans the tier-S landslide cases for one whose day-6 or day-7 destination is cut off.")
    if find:
        with friendly_errors("the search for a cut-off case"), st.spinner("Scanning the data (about 30 s on the master)…"):
            found = find_cutoff_case(src)
            if found is None:
                st.warning("No tier-S landslide case with a cut-off destination on day 6 or 7 in this data.")
            else:
                cid, day = found
                st.session_state["compare_pending"] = cid
                st.session_state["compare_note"] = f"Case {cid}: the destination is cut off on day {day}. Added to the list."
                st.rerun()
    note = st.session_state.pop("compare_note", None)
    if note:
        st.success(note)
    if go:
        with friendly_errors("the comparison"):
            bar_ = st.progress(0.0, text="Reading the cases…")
            ds = load(src, case_ids=list(ids), sheets=CAMPAIGN_SHEETS)
            runs, skipped = [], []
            for i, cid in enumerate(ids):
                bar_.progress(i / len(ids), text=f"Playing case {cid} ({i + 1} of {len(ids)})…")
                case = ds.cases[cid]
                validate_case(case)
                try:
                    runs.append((run_campaign(case, "primary"), run_campaign(case, "baseline")))
                except InvalidInputError as e:
                    skipped.append(f"Case {cid} was skipped: {e}")
            bar_.progress(1.0, text="Done")
            for msg in skipped:
                st.warning(msg)
            st.session_state["compare_result"] = (src, sig, list(ids), runs)
    res = st.session_state.get("compare_result")
    if not res or res[0] != src or res[1] != sig:
        st.info("Choose the cases and press **Play the campaigns**.")
        return
    runs = res[3]
    if not runs:
        st.error("None of the chosen cases can be played.")
        return
    rows = []
    for p, b in runs:
        mp, mb = p.measures(), b.measures()
        rows.append({"Case": p.case_id, "Tier": p.tier, "Study": H.SCENARIOS.get(p.scenario, p.scenario),
                     "Trips made": mp["trips"], "Skipped days": ", ".join(map(str, mp["skipped"])) or "–",
                     "DP cargo": mp["cargo_value"], "Greedy cargo": mb["cargo_value"],
                     "Route cost": mp["route_cost"], "Alarms": mp["alarms_answered"],
                     "Mean wait": round(mp["mean_wait"], 1), "Violations": len(all_problems(p, b))})
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True)
    bad = int(df["Violations"].sum())
    (st.error if bad else st.success)(f"{bad} constraint violation(s) in total." if bad else
                                      f"All constraints held on all {7 * len(runs)} days of {len(runs)} cases.")
    g1, g2 = st.columns(2)
    with g1:
        st.markdown("#### Cargo value over the week")
        bar(df.set_index("Case")[["DP cargo", "Greedy cargo"]])
    with g2:
        st.markdown("#### Days with a trip made")
        bar(df.set_index("Case")[["Trips made"]])
    labels = {p.case_id: DEFAULT_CASES.get(p.case_id, "") for p, _ in runs}
    st.download_button("⬇ Summary of these runs (.md)", render_summary(runs, labels), file_name="summary.md",
                       mime="text/markdown")


# ---------------------------------------------------------------- page 5: experiments

def page_experiments():
    st.markdown("### Experiments")
    st.caption("The measurements of Section 7.3: median of 5 runs, interquartile range, operation counts and memory, "
               "read from `results/results.csv` (made by `python -m src.main bench --run all`).")
    path = os.path.join(ROOT, "results", "results.csv")
    up = st.file_uploader("…or upload another results.csv", type=["csv"], key="results_upload")
    with friendly_errors("the experiment results"):
        if up is not None:
            df = pd.read_csv(up)
            missing = [c for c in H.RESULT_COLUMNS if c not in df.columns]
            if missing:
                raise ValueError(f"the file lacks the columns {missing}")
        elif os.path.isfile(path):
            df = H.read_results(path)
        else:
            st.info("No `results/results.csv` yet. Run `python -m src.main bench --run all`, or upload a file.")
            return
        ok = df[df["status"] == "OK"]
        bad = df[df["status"] != "OK"]
        c = st.columns(4)
        c[0].metric("Runs", f"{len(df):,}")
        c[1].metric("Experiments", df["experiment"].nunique())
        c[2].metric("OK", f"{len(ok):,}")
        c[3].metric("DNF / FAIL", f"{len(bad):,}")
        exp = st.selectbox("Experiment", sorted(df["experiment"].unique()), key="exp_pick")
        metric = st.radio("Show", ["Median time", "Counted operations", "Memory beyond the input"], horizontal=True,
                          key="exp_metric")
        col, title = {"Median time": ("time_s", "median time (s)"), "Counted operations": ("ops", "counted operations"),
                      "Memory beyond the input": ("mem_bytes", "memory (bytes)")}[metric]
        sub = ok[ok["experiment"] == exp].dropna(subset=[col])
        sub = sub[sub[col] > 0]
        if sub.empty:
            st.info("No measured rows for this experiment and metric.")
        else:
            vega(sub[["algorithm", "size", col, "status"]], H.experiment_spec(col, title))
            st.caption("Both axes are logarithmic: a straight line has the slope of the growth exponent.")
        st.dataframe(df[df["experiment"] == exp].drop(columns=["module"]), hide_index=True)
        if len(bad):
            with st.expander(f"{len(bad)} run(s) that did not finish or failed"):
                st.dataframe(bad, hide_index=True)
        plots = os.path.join(ROOT, "results", "plots")
        if os.path.isdir(plots):
            figs = sorted(f for f in os.listdir(plots) if f.lower().endswith(".png") and f.startswith(str(exp)))
            if figs:
                with st.expander("Figure of the report"):
                    for f in figs:
                        st.image(os.path.join(plots, f))
        tables = os.path.join(ROOT, "results", "tables.md")
        if os.path.isfile(tables):
            with st.expander("Comparison and growth-fit tables (results/tables.md)"):
                with open(tables, encoding="utf-8") as fh:
                    st.markdown(fh.read())


# ---------------------------------------------------------------- main

def main():
    setup_page()
    if ENGINE_ERROR is not None:
        welcome()
        st.stop()
    src, sig, index, cid = sidebar()
    try:
        with st.spinner(f"Reading case {cid}… (the first read of a large master release takes a few seconds)"):
            case = get_case(src, sig, cid)
    except (DataError, InvalidInputError, KeyError) as e:
        st.error(f"Case {cid} could not be loaded: {e}")
        st.stop()
    hero(case)
    page = st.radio("View", PAGES, horizontal=True, key="page", label_visibility="collapsed")
    if page == "Overview":
        page_overview(case)
    elif page == "Seven-day campaign":
        page_campaign(case, src, sig)
    elif page == "Module explorer":
        page_explorer(case, src, sig)
    elif page == "Compare cases":
        page_compare(index, src, sig)
    else:
        page_experiments()


if __name__ == "__main__":
    main()
