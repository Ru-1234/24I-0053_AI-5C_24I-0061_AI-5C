#!/usr/bin/env python3
"""Build validator/tests/: two valid cases cut out of cases.xlsx, each broken in many different ways.

    python validator/make_broken.py cases.xlsx

Every broken copy is a one-case workbook with exactly the 20 sheets (so it is validated with
--allow-partial).  tests/manifest.txt records the rule each break is expected to trigger.
"""
import os
import sys
from copy import deepcopy

from openpyxl import Workbook, load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from validate import SHEETS  # only for the sheet names/headers

OUT = os.path.join(HERE, "tests")
TIER_S_CASE, TIER_M_CASE = "10-03", "10-26"


def extract(src, cid):
    wb = load_workbook(src, read_only=True)
    T = {}
    for name, _, _ in SHEETS:
        rows = [list(r) for r in wb[name].iter_rows(min_row=2, values_only=True)]
        T[name] = [r for r in rows if r[0] == cid]
    return T


def write(path, T, H):
    wb = Workbook()
    wb.remove(wb.active)
    for name, _, _ in SHEETS:
        ws = wb.create_sheet(name)
        ws.append(H[name])
        for r in T[name]:
            ws.append(r)
    wb.save(path)


# ------------------------------------------------------------------ mutations: f(T, H) edits in place
def C(T):
    return T["cases"][0]


def flip_planted(T, H):
    val = {r[1]: r[2] for r in T["safety_planted"]}
    for sw in val:
        v2 = dict(val)
        v2[sw] ^= 1
        if any(not any((x > 0) == bool(v2[abs(x)]) for x in r[2:5]) for r in T["safety_rules"]):
            for r in T["safety_planted"]:
                if r[1] == sw:
                    r[2] ^= 1
            return
    raise RuntimeError("no flip breaks a rule")


def waves_overlap(T, H):
    last = max(r[1] for r in T["waves"])
    road = [r[2] for r in T["waves"] if r[1] == last][0]
    T["waves"].append([T["waves"][0][0], 1, road])
    T["waves"].sort(key=lambda r: (r[1], r[2]))


def add_location(T, H):
    T["locations"].append([C(T)[0], len(T["locations"]), "J", 0])


def drop_cover(T, H):
    T["sensor_cover"].pop()


def hdr(sheet, i, new):
    def f(T, H):
        H[sheet][i] = new
    return f


def swap(sheet):
    def f(T, H):
        T[sheet][0], T[sheet][1] = T[sheet][1], T[sheet][0]
    return f


def log_few_symbols(T, H):
    for r in T["radio_log"]:
        r[2] = "".join("ABCDEFGHIJKL"[ord(ch) % 12] for ch in r[2])


def windows_short(T, H):
    for r in T["windows"]:
        r[2] = min(r[2], 1435)
        r[3] = r[2] + 5


def no_shelters(T, H):
    for r in T["locations"]:
        if r[2] == "S":
            r[2] = "H"


def set_(sheet, row, col, val):
    def f(T, H):
        T[sheet][row][col] = val
    return f


def alarms_burst(T, H):
    for r in T["incidents"]:
        r[2] = 0


def dup_site(T, H):
    T["sites"][1][2:4] = T["sites"][0][2:4]


def drum_prop(T, H):
    for r in T["drum_prices"]:
        r[2] = 2 * r[1]


def tour_dup(T, H):
    T["tour"][2][2] = T["tour"][1][2]


def rare_gone(T, H):
    for r in T["crates"]:
        if r[2] == 4:
            r[2] = 0


def cap_huge(T, H):
    C(T)[5] = 10 * sum(r[3] for r in T["crates"])


def reports_ascii(T, H):
    T["radio_reports"][0][1] = "Å" + T["radio_reports"][0][1][1:]


def reports_formula(T, H):
    T["radio_reports"][0][1] = "=1+1"


def edit_high(T, H):
    r = T["radio_reports"][0]
    C(T)[9] = len(r[1]) + len(r[2]) + 1


def long_part(T, H):
    T["radio_log"][0][2] += "A" * 10001


def few_waves(T, H):
    T["waves"] = [r for r in T["waves"] if r[1] <= 2]


def few_rules(T, H):
    T["safety_rules"] = T["safety_rules"][:C(T)[13]]


def road_pair(T, H):
    T["roads"][1][2:4] = T["roads"][0][2:4]


def cut_pattern(T, H):
    T["radio_patterns"].pop()


def inc(sheet, row, col, d=1):
    def f(T, H):
        T[sheet][row][col] += d
    return f



# ---- trap cases (46..49)
def t46_unsort(T, H):
    """swap weight, expiry and serial of two far-apart crates: breaks monotonicity of three fields"""
    n = len(T["crates"])
    a, b = 10, n - 10
    for col in (3, 5, 6):
        T["crates"][a][col], T["crates"][b][col] = T["crates"][b][col], T["crates"][a][col]


def t46_tour_identity(T, H):
    """planted tour replaced by 0,1,2,... with its true closed length (valid but longer than nearest neighbour)"""
    xy = {r[1]: (r[2], r[3]) for r in T["sites"]}
    n = len(xy)
    for i, r in enumerate(T["tour"]):
        r[2] = i
    tot = 0
    for i in range(n):
        a, b = xy[i], xy[(i + 1) % n]
        tot += abs(a[0] - b[0]) + abs(a[1] - b[1])
    C(T)[10] = tot


def t47_equal_values(T, H):
    """all values 100: lightest-first (= density order) is then optimal"""
    for r in T["crates"]:
        r[4] = 100


def t48_flat_costs(T, H):
    for r in T["roads"]:
        r[4] = 1
    for r in T["locations"]:
        r[3] = 0


def t49_random_log(T, H):
    import random
    rnd = random.Random(7)
    alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
    for r in T["radio_log"]:
        r[2] = "".join(rnd.choice(alpha) for _ in r[2])


MUT_S = [
    ("capacity_too_big", "V2", "capacity set to 10 x total crate weight", cap_huge),
    ("serial_7_digits", "V2", "a crate serial has only 7 digits", set_("crates", 0, 6, 1234567)),
    ("duplicate_crate_id", "V3", "crate_id repeated", set_("crates", 1, 1, 1)),
    ("road_to_missing_location", "V3", "road end points to location 999", set_("roads", 0, 3, 999)),
    ("disconnected_network", "V4", "an extra location with no road", add_location),
    ("waves_not_disjoint", "V4", "one road closed in two waves", waves_overlap),
    ("pattern_count_wrong", "V5", "occurrence count of pattern 0 is one too high", inc("radio_patterns", 0, 3)),
    ("edit_bound_below_truth", "V5", "edit_bound set to 0", set_("cases", 0, 9, 0)),
    ("claim_cargo_wrong", "V5", "cargo_opt claimed one too high", inc("claims", 0, 1)),
    ("claim_window_value_wrong", "V5", "window_value_opt claimed one too low", inc("claims", 0, 3, -1)),
    ("tour_not_permutation", "V6", "a site is visited twice in the planted tour", tour_dup),
    ("tour_length_wrong", "V6", "tour_length is one too long", inc("cases", 0, 10)),
    ("cover_node_missing", "V6", "one node removed from the planted cover", drop_cover),
    ("planted_assignment_violates_rule", "V6", "one planted switch flipped", flip_planted),
    ("rations_target_wrong", "V6", "rations_target is one too high", inc("cases", 0, 14)),
    ("signature_no_rare_crates", "V7", "scenario 4 without any rare (cat 4) crate", rare_gone),
    ("header_renamed", "V1", "column 'weight' renamed to 'wt' in crates", hdr("crates", 3, "wt")),
    ("non_ascii_text", "V1", "a non-ASCII letter in a report", reports_ascii),
    ("formula_cell", "V1", "a text cell holding a formula", reports_formula),
    ("rows_unsorted", "V1", "two crate rows swapped", swap("crates")),
    ("wrong_scenario", "V1", "scenario column says 5 for case 03", set_("cases", 0, 4, 5)),
]

MUT_M = [
    ("log_uses_few_symbols", "V7", "scenario 3 log restricted to 12 symbols", log_few_symbols),
    ("windows_do_not_overlap", "V7", "all windows shortened to 5 minutes", windows_short),
    ("no_shelters", "V7", "every shelter turned into a hospital", no_shelters),
    ("too_few_waves", "V7", "only two closure waves left", few_waves),
    ("too_few_safety_rules", "V2", "rules per switch reduced to 1.0", few_rules),
    ("alarm_rate_too_high", "V2", "all alarms in tick 0", alarms_burst),
    ("pattern_row_missing", "V5", "only five radio patterns", cut_pattern),
    ("capacity_zero", "V2", "capacity is 0", set_("cases", 0, 5, 0)),
    ("duplicate_target", "V3", "target_1 equals target_0", lambda T, H: C(T).__setitem__(7, C(T)[6])),
    ("target_is_hq", "V3", "target_0 is the HQ", set_("cases", 0, 6, 0)),
    ("hq_not_depot", "V3", "location 0 is a shelter", set_("locations", 0, 2, "S")),
    ("window_start_after_finish", "V2", "a window with start = finish", lambda T, H: T["windows"][0].__setitem__(2, T["windows"][0][3])),
    ("duplicate_site", "V2", "two sites with equal coordinates", dup_site),
    ("drum_prices_proportional", "V2", "price = 2 x length for every length", drum_prop),
    ("edit_bound_above_limit", "V5", "edit_bound above len(a)+len(b)", edit_high),
    ("log_part_too_long", "V5", "a log part with more than 10,000 symbols", long_part),
    ("repeated_road_pair", "V3", "two roads join the same pair", road_pair),
    ("invalid_penalty", "V2", "penalty 3 is not in {0,1,2,4,6}", set_("locations", 3, 3, 3)),
]


MUT_TRAP = {
    "10-46": [
        ("order_not_monotone", "V8", "weight, expiry and serial swapped between two crates (only 0-2 fields monotone)", t46_unsort),
        ("tour_longer_than_nearest_neighbour", "V6", "planted tour is 0,1,2,... (valid length, but longer than the nearest-neighbour tour)", t46_tour_identity),
    ],
    "10-47": [
        ("greedy_is_good_enough", "V8", "every crate has value 100: density order is then optimal, the trap is gone", t47_equal_values),
    ],
    "10-48": [
        ("shortest_is_cheapest", "V8", "all minutes 1 and all penalties 0: fewest roads is always cheapest", t48_flat_costs),
    ],
    "10-49": [
        ("log_not_repetitive", "V8", "log replaced by random symbols (no repeated block)", t49_random_log),
    ],
}


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: make_broken.py cases.xlsx")
    src = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".xlsx") or f == "manifest.txt":
            os.remove(os.path.join(OUT, f))
    H0 = {name: list(h) for name, h, _ in SHEETS}
    manifest = []
    plan = [(TIER_S_CASE, MUT_S), (TIER_M_CASE, MUT_M)] + sorted(MUT_TRAP.items())
    for cid, muts in plan:
        base = extract(src, cid)
        fn = f"valid_{cid}.xlsx"
        write(os.path.join(OUT, fn), base, H0)
        manifest.append(f"{fn}|VALID|the unchanged case {cid} cut out of cases.xlsx")
        for name, rule, desc, f in muts:
            T, H = deepcopy(base), deepcopy(H0)
            f(T, H)
            fn = f"broken_{cid}_{name}.xlsx"
            write(os.path.join(OUT, fn), T, H)
            manifest.append(f"{fn}|{rule}|{desc}")
    with open(os.path.join(OUT, "manifest.txt"), "w") as fh:
        fh.write("\n".join(manifest) + "\n")
    print(f"wrote {len(manifest)} test workbooks to {OUT}")


if __name__ == "__main__":
    main()
