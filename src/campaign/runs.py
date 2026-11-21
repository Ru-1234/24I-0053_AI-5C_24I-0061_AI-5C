"""Campaign runs on several master cases (Section 7.4: at least five cases, one tier L, one trap)."""
import os

from ..loader import load, iter_cases
from ..validation import validate_case, InvalidInputError
from ..modules.routes import case_network, day_target, bfs
from .coordinator import CAMPAIGN_SHEETS, run_campaign
from .render import render_campaign, render_summary, all_problems

# The fixed cases of the campaign runs, with the reason each one was chosen. The fifth case is found
# in the data (LANDSLIDE): the first tier-S landslide case whose day-6 or day-7 trip is cut off.
DEFAULT_CASES = {
    "1-23": "tier M sample (seed 10)",
    "1-43": "tier L sample (seed 10)",
    "3-48": "trap 48: the fewest-roads route costs >= 1.5 x the cheapest",
    "6-47": "trap 47: greedy loading <= 60 % of the optimum",
}
LANDSLIDE = "landslide"
B_SHEETS = ("cases", "locations", "roads", "waves")


def find_cutoff_case(data, tier="S", days=(6, 7)):
    """First case of the tier (master order) with scenario 5 (landslide) whose destination is cut off
    on one of the given days. Returns (case_id, day) or None."""
    gen = iter_cases(data, sheets=B_SHEETS)
    try:
        for c in gen:
            if c.tier != tier or c.scenario != 5:
                continue
            validate_case(c)
            try:
                for day in days:
                    if bfs(case_network(c, day), 0).dist[day_target(c, day)] == -1:
                        return c.case_id, day
            except InvalidInputError:
                continue
    finally:
        gen.close()
    return None


def resolve_cases(data, ids=None):
    """The case list of a run: the given ids, or DEFAULT_CASES plus the landslide case.
    Returns (ids, labels)."""
    if ids:
        labels = {i: DEFAULT_CASES.get(i, "") for i in ids}
        if LANDSLIDE not in ids:
            return list(ids), labels
    else:
        ids, labels = list(DEFAULT_CASES) + [LANDSLIDE], dict(DEFAULT_CASES)
    out = []
    for i in ids:
        if i != LANDSLIDE:
            out.append(i)
            continue
        found = find_cutoff_case(data)
        if found is None:
            raise InvalidInputError("no tier-S landslide case with a trip cut off on day 6 or 7 in this data")
        cid, day = found
        out.append(cid)
        labels[cid] = f"landslide (scenario 5): destination cut off on day {day} (first such tier-S case)"
    labels.pop(LANDSLIDE, None)
    return out, labels


def play_cases(data, ids):
    """Load the cases once and play every one with both plans. Returns [(primary, baseline)]."""
    ds = load(data, case_ids=list(ids), sheets=CAMPAIGN_SHEETS)
    runs = []
    for cid in ids:
        c = ds.cases[cid]
        validate_case(c)
        runs.append((run_campaign(c, "primary"), run_campaign(c, "baseline")))
    return runs


def write_runs(runs, labels, out_dir):
    """Write <case_id>.txt for every case and summary.md. Returns the paths written."""
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for p, b in runs:
        path = os.path.join(out_dir, f"{p.case_id}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(render_campaign(p, b) + "\n")
        paths.append(path)
    path = os.path.join(out_dir, "summary.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(render_summary(runs, labels))
    paths.append(path)
    return paths


def count_problems(runs):
    return sum(len(all_problems(p, b)) for p, b in runs)
