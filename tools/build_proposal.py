#!/usr/bin/env python3
"""Builds proposal.pdf: page 1 = algorithm-selection table, page 2 = work-division table."""
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

SUP = lambda s: f"<super>{s}</super>"

HEAD = ["Module", "Problem", "Candidates (time complexity)", "Selection", "Justification: data property, assumption, failure case"]

ROWS = [
    ["<b>A.</b> Relief inventory",
     "n crates (weight w<sub>i</sub> in 1-20, value v<sub>i</sub>), capacity W. Output: subset of weight <= W with maximum total value.",
     "(1) DP over capacity, O(nW). (2) Meet-in-the-middle, O(n 2" + SUP("n/2") + "). (3) Subset enumeration, O(n 2" + SUP("n") + "). "
     "(4) Greedy by value per kg, O(n log n), not exact.",
     "<b>Primary:</b> DP, O(nW), with item recovery. <b>Baseline:</b> subset enumeration (tier S) and density-greedy.",
     "Weights are integers <= 20 and W <= 0.7 x 20n, so nW <= 14n" + SUP("2") + " (about 12 million cells at tier L, 30 million in trap 46). "
     "Greedy wastes capacity (trap 47: at most 33% of optimum). Fails if weights are huge or real: W is then far above n" + SUP("2")
     + " and branch-and-bound or meet-in-the-middle is needed."],
    ["<b>B.</b> Route planning",
     "V locations, E roads, step cost = minutes + penalty of arrival point; closed waves removed. Output: cheapest route and cost or none, reachable set, fewest-roads route.",
     "(1) Dijkstra with binary heap, O((V+E) log V). (2) BFS, O(V+E). (3) Bellman-Ford, O(VE). (4) Dijkstra with array, O(V" + SUP("2") + ").",
     "<b>Primary:</b> heap Dijkstra for cost, BFS for reachability and fewest roads. <b>Baseline:</b> Bellman-Ford, and BFS-only routing.",
     "Every step costs >= 1 (minutes >= 1, penalty >= 0), so Dijkstra is correct; E <= 3V is sparse, so the heap beats O(V" + SUP("2")
     + ") at V = 3,000. Rerun after each of 2-5 waves. Trap 48: BFS route costs >= 1.5 x cheapest. Fails with negative costs (Bellman-Ford) or a dense graph (array version wins)."],
    ["<b>C.</b> Rescue scheduling",
     "n windows [start, finish) with value; touching windows are compatible. Output: pairwise compatible set with most windows, or most total value.",
     "(1) Greedy earliest finish, O(n log n), for count. (2) DP sorted by finish with binary search, O(n log n), for value. (3) O(n" + SUP("2")
     + ") DP. (4) Subset enumeration, O(2" + SUP("n") + ").",
     "<b>Primary:</b> greedy (count) and weighted DP (value). <b>Baseline:</b> enumeration (n <= 20) and O(n" + SUP("2") + ") DP.",
     "Greedy by finish is optimal for count (exchange argument) with the test start >= last finish; once values differ it fails, hence the DP. n <= 3,000, so n log n is trivial and n" + SUP("2")
     + " = 9 million. Heavy overlap in case study 3 makes the two answers differ. Fails for weights or resources beyond a single line of time."],
    ["<b>D.</b> Emergency queue",
     "n alarms (tick, priority 1-10). Each tick releases one arrived alarm, most urgent first. Output: release order.",
     "(1) Binary max-heap on (priority, tick, id), O(n log n). (2) Bucket queue of 10 FIFO lists, O(n). (3) Linear scan per release, O(n" + SUP("2")
     + "). (4) Sorted list with insertion, O(n" + SUP("2") + ").",
     "<b>Primary:</b> binary heap. <b>Baseline:</b> linear scan; bucket queue as a comparison.",
     "With 1.2-1.8 arrivals per tick and one answer per tick, 17-44% of alarms are still waiting at the end (up to ~2,200 at tier L), so a scan per release is O(n" + SUP("2")
     + "). Only ten priority values give constant ties, handled by the (tick, id) key. Fails if priorities change over time (needs decrease-key) or if the range is large (bucket queue)."],
    ["<b>E.</b> Radio logs",
     "Log of n <= 100,000 symbols (38 letters). (1) All starts of a phrase of length m <= 40, overlaps included. (2) Edit distance and script for two reports of <= 1,000. (3) Minimum-length prefix-free code.",
     "Search: naive O(nm); KMP O(n+m); Rabin-Karp O(n+m) expected. Edit: DP table O(nm) with traceback; Hirschberg O(nm), linear space. Code: Huffman with heap, O(n + s log s), s = 38.",
     "<b>Primary:</b> KMP, DP with traceback, Huffman. <b>Baseline:</b> naive search, memo-free recursion (tier S), fixed 6-bit code.",
     "Trap 49: the (m-1)-prefix matches at ~96% of starts, so naive search does ~nm work; KMP stays O(n+m), and Rabin-Karp suffers collisions on repetitive text. Reports <= 1,000 give a 1-million-cell table. Huffman averages ~5.2 bits on noisy logs and ~4.0 on beacon logs, against 6 fixed. Fails: Huffman ignores long repeats (LZ would win)."],
    ["<b>F.</b> Network planning",
     "Reachable locations, roads with cable cost 1-100. Output: roads linking all reachable locations with minimum total cable.",
     "(1) Kruskal with union-find, O(E log E). (2) Prim with heap, O(E log V). (3) Prim with array, O(V" + SUP("2") + "). (4) Boruvka, O(E log V).",
     "<b>Primary:</b> Kruskal. <b>Baseline:</b> heap Prim; totals compared.",
     "E <= 3V is sparse and cable costs are small integers, so sorting is cheap. Kruskal returns a spanning forest when waves disconnect locations, which the problem needs. Equal costs give different trees of equal total, so totals are compared. Fails on dense graphs, where array Prim is O(V" + SUP("2") + ") and faster."],
    ["<b>G.</b> Chains and cuts",
     "(1) Chain of n matrices with dims d<sub>0..n</sub>: bracketing with fewest scalar multiplications. (2) Drum of length L with prices: cuts of maximum total price.",
     "Chain: DP O(n" + SUP("3") + "); recursion O(Catalan(n)); Hu-Shing O(n log n). Drum: DP O(L" + SUP("2") + "); recursion O(2" + SUP("L-1") + ").",
     "<b>Primary:</b> bottom-up DP for both. <b>Baseline:</b> plain recursion (tier S) and memoised recursion.",
     "Overlapping subproblems: n <= 300 gives ~4.5 million steps, L <= 2,000 gives ~2 million. Drum prices are never proportional to length, so no best-ratio shortcut exists. Fails for n around 10" + SUP("4")
     + " (O(n" + SUP("3") + ") is too slow; Hu-Shing) or for huge L with few piece sizes."],
    ["<b>H.</b> Hard planning questions",
     "(a) 3-literal safety rules over <= 50 switches. (b) Subset of <= 100 rations summing to target. (c) Shortest closed Manhattan tour on <= 500 sites. (d) <= k nodes touching every sensor edge.",
     "(a) Enumeration O(2" + SUP("n") + " m); DPLL with unit propagation; WalkSAT (incomplete). (b) DP O(nT); meet-in-the-middle O(2" + SUP("n/2") + "). (c) O(n!); Held-Karp O(n" + SUP("2") + "2" + SUP("n")
     + "); NN + 2-opt O(n" + SUP("2") + ") per pass. (d) Subsets C(n,k); branching O(2" + SUP("k") + " m); matching 2-approx O(m).",
     "<b>Primary:</b> (a) DPLL, (b) DP, (c) Held-Karp (M) and NN + 2-opt (L), (d) branching. <b>Baseline:</b> enumeration on tier S.",
     "Each planted instance is solvable; target T <= 100,000 makes DP O(nT) cheap; sensor_k <= 20. Safety ratios span 2.5-6.0, so near 4.3 DPLL may need deep search. Held-Karp needs n <= ~16 (M has 10-16 sites); L (200-500 sites) is heuristic only, bounded by the planted tour. Fails: branching if k is large; DP if values are huge."],
    ["<b>I.</b> Nearest sites and checksums",
     "(1) n <= 500 sites: pair with minimum squared Euclidean distance. (2) Product of two decimal numbers of d <= ~24,000 digits built from serials.",
     "Closest pair: pairs O(n" + SUP("2") + "); divide and conquer O(n log n); grid hashing O(n) expected. Product: schoolbook O(d" + SUP("2") + "); Karatsuba O(d" + SUP("1.585") + "); FFT O(d log d).",
     "<b>Primary:</b> divide and conquer, Karatsuba (digit arrays). <b>Baseline:</b> all pairs, schoolbook.",
     "n = 500 gives only 125,000 pairs, so the gain shows on larger generated inputs; d = 24,000 gives 576 million (schoolbook) against ~9 million (Karatsuba). Fails: Karatsuba has overhead below ~50 digits (use a cutoff); divide and conquer needs strip handling when many sites share an x."],
]

PEOPLE = [
    ["Member", "Contribution (Iteration 1) and decision modules proposed for Iteration 2"],
    ["<b>Maham Anjum</b><br/>24I-0053<br/>Section: AI-5C",
     "<b>Data:</b> crates and capacity, locations, roads, waves, windows, alarms, and traps 46, 47 and 48 in the generator; the crate, "
     "network and incident module checks. <b>Validator:</b> V1-V4 (sheets, ranges, references, connectivity, waves), V7 (signature and "
     "variety rules) and V8 (traps). <b>Documents:</b> approach note parts 1 and 3. <b>Repository:</b> own commits for these parts. "
     "<b>Proposed for Iteration 2:</b> modules A (inventory), B (routes), C (scheduling), D (queue) and F (network plan)."],
    ["<b>Romaisa</b><br/>24I-0061<br/>Section: AI-5C",
     "<b>Data:</b> radio log, patterns and reports and trap 49, sites and planted tour, pipeline and drum, sensors and cover, safety rules, rations, "
     "and the tier-S exact claims. <b>Validator:</b> V5 (patterns, edit bound, claims) and V6 (planted objects), the broken-copy test files and the "
     "validation report. <b>Documents:</b> approach note parts 2 and 4, this proposal. <b>Repository:</b> own commits for these parts. "
     "<b>Proposed for Iteration 2:</b> modules E (radio logs), G (chains and cuts), H (hard planning) and I (nearest sites and checksums)."],
]


def build(path, size):
    pad = 2.2
    cell = ParagraphStyle("c", fontName="Helvetica", fontSize=size, leading=size * 1.17)
    hdr = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=size + 0.4, leading=size * 1.2)
    big = ParagraphStyle("b", fontName="Helvetica", fontSize=9, leading=11.5)
    bigh = ParagraphStyle("bh", fontName="Helvetica-Bold", fontSize=9.5, leading=12)
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDDDDD")),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), pad),
                       ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("TOPPADDING", (0, 0), (-1, -1), pad),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), pad)])
    data = [[Paragraph(h, hdr) for h in HEAD]] + [[Paragraph(c, cell) for c in r] for r in ROWS]
    t1 = Table(data, colWidths=[1.9 * cm, 3.7 * cm, 4.8 * cm, 2.9 * cm, 5.7 * cm], repeatRows=1)
    t1.setStyle(grid)
    d2 = [[Paragraph(PEOPLE[0][0], bigh), Paragraph(PEOPLE[0][1], bigh)]] + [[Paragraph(a, big), Paragraph(b, big)] for a, b in PEOPLE[1:]]
    t2 = Table(d2, colWidths=[3.6 * cm, 15.4 * cm])
    t2.setStyle(grid)
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=1 * cm, rightMargin=1 * cm, topMargin=1 * cm, bottomMargin=1 * cm,
                            title="LIFELINE algorithm-selection report")
    doc.build([t1, PageBreak(), t2])
    return doc.page


if __name__ == "__main__":
    out = sys.argv[1]
    for size in (7.4, 7.2, 7.0, 6.8, 6.6, 6.4, 6.2, 6.0):
        pages = build(out, size)
        print("font", size, "-> pages", pages)
        if pages == 2:
            break
