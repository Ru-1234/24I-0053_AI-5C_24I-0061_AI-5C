#!/usr/bin/env python3
"""Builds approach.md and approach.pdf (two pages) from one content definition."""
import re
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

TITLE = "LIFELINE - Iteration 1 approach note (group 10: Maham Anjum 24I-0053, Romaisa 24I-0061)"

PARTS = [
    ("1. From story to numbers", [
        "<b>Common choices.</b> Sizes are uniform inside the tier ranges. Crate weights are uniform 1-20 kg; values depend on "
        "category (food/water 10-60, tool 20-80, medicine 40-100, rare 50-100) so that the category mix matters; capacity is "
        "20-60% of total weight. Road minutes are uniform 1-60, cable 1-100; sites are clustered around 3-6 centres in half of "
        "the cases and uniform in the rest.",
        "<b>1 Delta Flood.</b> <i>Flat delta of villages joined by raised roads:</i> each village joins one of the previous 6, and "
        "extra roads join villages at most 8 apart, giving a local, near-tree web (E between 1.1V and 1.6V, average degree "
        "2.2-3.2). <i>Roads go under water in waves:</i> 3-5 waves. <i>Flooded villages:</i> 45-70% get penalty 2, 4 or 6. "
        "<i>Food and water matter most:</i> cats 0/1 drawn with weights 35/30 (at least 55% enforced).",
        "<b>2 Mountain Earthquake.</b> <i>Few roads, almost no alternatives:</i> E between V and 1.3V (degree 2.0-2.6), links only "
        "to the last 5 locations. <i>Medicine and tools:</i> cats 2/3 weighted 30/30. <i>Urgent calls:</i> priorities drawn with "
        "weights 3,3,3,4,6,12,14,16,16,14 for priority 1..10 (expected mean 7.1, at least 6.0 enforced). Alarm ticks are sorted "
        "uniform draws (1.2-1.8 per tick), so arrivals clump by chance; we did not model an explicit aftershock burst process.",
        "<b>3 Coastal Cyclone.</b> <i>Port city and fishing villages:</i> at least ceil(V/4) shelters. <i>Surge closes roads in "
        "waves:</i> 3-5 waves. <i>Windows overlap:</i> durations 120-480 min placed in the first 15 hours and resampled until the "
        "overlap total is at least 2n+2 (so every window overlaps 2+ others on average). <i>Noisy radio:</i> near-uniform symbol "
        "weights (Zipf exponent 0.25), redrawn until 30+ of 38 symbols appear.",
        "<b>4 Urban Flash Flood.</b> <i>Dense city, many routes:</i> links to the last 8 locations plus extras within 10, E between "
        "1.75V and 3V (degree 3.5-6). <i>Calls faster than answers:</i> on M and L, 1.5-1.8 alarms per tick. "
        "<i>Rare equipment:</i> cat 4 weighted 20% (at least 10% enforced).",
        "<b>5 Landslide Corridor.</b> <i>Single highway along a gorge:</i> locations 0..h-1 (h = 60-75% of V) form a path; the "
        "rest are dead-end spurs on interior highway nodes (at most 2 each, so degree is at most 4); the only extra roads are "
        "i to i+2 shortcuts (E at most 1.2V). <i>A collapse cuts off communities:</i> the last highway location, a shelter or "
        "hospital, is always a target and its only road is forced into a wave, so the waves cut it off.",
        "<b>6 Outbreak Camp.</b> <i>Medicine and water count, supplies spoil:</i> cats 2/1 weighted 40/30 (at least 55%), 70% of "
        "crates expire in hours 0-300 (at least 50% enforced). <i>Beacons repeat messages:</i> the log is built from 3-5 "
        "beacon messages (6-25 symbols) repeated with probability 0.55 between Zipf noise, then the most common symbol is "
        "topped up to 28% (at least 25% enforced).",
    ]),
    ("2. Planted objects and claims", [
        "<b>Tour.</b> Nearest neighbour from site 0 with lowest- and highest-index tie-breaks; the shorter one is improved by "
        "2-opt, which never lengthens a tour, so the planted tour is never longer than either nearest-neighbour tour. "
        "<font face='Courier'>tour_length</font> is summed from the final order. "
        "<b>Cover.</b> The k cover nodes are chosen first; every other node gets 1-2 edges to cover nodes and all extra edges "
        "have a cover endpoint, so the cover touches every edge (edges padded to at least n-1). "
        "<b>Safety.</b> The assignment is chosen first and each rule is redrawn until one of its literals is true under it. The "
        "rules-per-switch band of each of cases 20-45 comes from a seeded plan of 8 low, 10 middle and 8 high cases. "
        "<b>Rations.</b> Random values, a random 25-75% subset, target = its sum.",
        "<b>Radio.</b> Each pattern is either cut out of the log (occurs) or a random string verified absent; counts are then "
        "recounted with overlaps. report_b is report_a after 1 to len/4 random edits; edit_bound = true distance + 0-2, capped at "
        "len(a)+len(b). <b>Tier-S claims</b> are computed by exact methods (array knapsack DP, interval DP, drum DP, all (n-1)! "
        "tours, smallest-cover subset search) and re-derived by different code in the validator. <b>Variety.</b> Tier-S crates are "
        "redrawn (up to 400 times) until density-greedy fails under both tie-breaks, and the tier-S network is redrawn until "
        "some target has a dearer fewest-roads route; each module is hashed and redrawn if it equals an earlier case.",
    ]),
    ("3. The traps", [
        "<b>46 Dock-order trap</b> (check V8/46). 1,500-3,000 crates with value, expiry and serial non-decreasing and weight "
        "non-increasing in crate_id order, so value-per-kg is also non-decreasing: all five fields are monotone. It is hostile "
        "because the input is already sorted: quicksort with a first or last pivot degrades to O(n^2) with recursion depth n, and "
        "code that assumes random order or skips the sort step is exposed.",
        "<b>47 Best-looking-crate trap</b> (V8/47). Three 1 kg baits worth 10 each (10 per kg) and nine crates of weight h (14-20) "
        "worth 40-100, at least one worth 90+; capacity is h. Density-greedy takes the three baits (30), after which no heavy "
        "crate fits; the optimum is the best heavy crate (90 or more), so greedy reaches at most 33%, under the 60% bound.",
        "<b>48 Shortest-looks-cheapest trap</b> (V8/48). A chain of 25-40 one-minute roads reaches target T cheaply, while a "
        "two-road detour 0-a-T costs 66+60 = 126. Fewest-roads (BFS) picks the detour, at least 3 times the cheapest cost. A "
        "560-620 location tail gives a longest distance of at least 520 roads (checked by double-sweep BFS, 500 required), which "
        "also breaks recursive depth-first code at V up to 3,000.",
        "<b>49 Near-miss trap</b> (V8/49). The log is one symbol A repeated for N-t symbols (t 200-2000) followed by a random tail "
        "starting with a different symbol. Patterns are A^(m-1) plus a final symbol, so the first m-1 symbols match at about "
        "96% of all start positions; naive search compares almost m symbols at every start, O(N*m), while KMP or Z is O(N+m). "
        "At least 90% of the log is one repeated 1-symbol block (checked for blocks of up to 8 symbols).",
    ]),
    ("4. What will be hard", [
        "<b>1 Delta:</b> (a) <i>Routes.</i> Penalties of 2+ at 40%+ of locations make cheapest and fewest-roads routes differ, and 3-5 "
        "waves force up to five recomputations per target. (b) <i>Cable plan.</i> With degree near 2.7, one wave can disconnect "
        "villages, so the plan must be a spanning forest of the reachable part only.",
        "<b>2 Mountain:</b> (a) <i>Queue.</i> Mean priority 7 with only ten priority values gives constant ties, and with 1.2-1.8 "
        "arrivals per tick against one answer per tick 17-44% of all alarms are still waiting at the end, so the tie rule decides "
        "the order. (b) <i>Routes.</i> At degree about 2.3 the map is nearly a tree: one closed road cuts off a whole subtree and "
        "'no route' must be reported correctly.",
        "<b>3 Coastal:</b> (a) <i>Scheduling.</i> Windows overlap heavily, so the count-optimal and value-optimal sets differ, and "
        "touching windows must count as compatible (start >= finish). (b) <i>Radio.</i> Near-uniform symbols leave a nearly flat "
        "Huffman code (about 5.2 bits against 6 fixed), so the gain is small and code-tie handling must be exact.",
        "<b>4 Urban:</b> (a) <i>Queue.</i> 1.5-1.8 arrivals per tick against one answer means a backlog of 33-44% of all alarms, "
        "up to about 2,200 at tier L; a linear scan per release costs O(n^2). (b) <i>Routes.</i> Degree 3.5-6 gives many "
        "equal-cost alternatives, and waves remove up to E/4 roads, so tie-breaking and recomputation cost both matter.",
        "<b>5 Landslide:</b> (a) <i>Reachability.</i> The waves cut off a target, so reachable sets and 'no route' answers are "
        "central. (b) <i>Depth.</i> The path-like map has BFS depth of 0.4-0.67V (1,142 at V = 1,979 in case 10-40), beyond "
        "Python's default recursion limit of 1,000, so recursive depth-first code fails and a heap gains little over BFS.",
        "<b>6 Outbreak:</b> (a) <i>Cargo.</i> Crates times capacity gives knapsack tables of up to about 12 million cells at tier "
        "L (30 million in trap case 46), so memory layout matters; 70% of crates expire by hour 300. (b) <i>Radio.</i> A dominant "
        "symbol (25%+) and repeated beacons give a skewed Huffman tree (about 4.0 bits per symbol) and many overlapping phrase "
        "matches, and edit distance on 1,000-symbol reports is a 1-million-cell table needing a traceback.",
    ]),
]


def to_md(s):
    s = re.sub(r"<font face='Courier'>(.*?)</font>", r"`\1`", s)
    s = re.sub(r"<b>(.*?)</b>", r"**\1**", s)
    s = re.sub(r"<i>(.*?)</i>", r"*\1*", s)
    return s.replace("O(n^2)", "O(n²)")


def build_md(path):
    out = [f"# {TITLE}", ""]
    for head, paras in PARTS:
        out += [f"## {head}", ""]
        for p in paras:
            out += [to_md(p), ""]
    open(path, "w").write("\n".join(out))


def build_pdf(path, size):
    h = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=size + 2, leading=size + 4, spaceBefore=3, spaceAfter=1)
    t = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=size + 3, leading=size + 5, spaceAfter=2)
    b = ParagraphStyle("b", fontName="Helvetica", fontSize=size, leading=size * 1.22, spaceAfter=2.2)
    story = [Paragraph(TITLE, t)]
    for head, paras in PARTS:
        story.append(Paragraph(head, h))
        story += [Paragraph(p, b) for p in paras]
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.3 * cm,
                            bottomMargin=1.2 * cm, title="LIFELINE approach note")
    doc.build(story)
    return doc.page


if __name__ == "__main__":
    out_dir = sys.argv[1]
    build_md(f"{out_dir}/approach.md")
    for size in (9, 8.8, 8.6, 8.4, 8.2, 8, 7.8, 7.6, 7.4):
        pages = build_pdf(f"{out_dir}/approach.pdf", size)
        print("font", size, "-> pages", pages)
        if pages <= 2:
            break
