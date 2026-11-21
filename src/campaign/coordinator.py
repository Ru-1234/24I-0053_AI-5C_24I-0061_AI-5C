"""The seven-day campaign (Section 7.4 of the statement): modules A, B, D and E working together.

The player starts every day at the HQ (location 0). Each day the coordinator:
  1. applies the day's changes (Day 2 storm minutes, Day 4 doubled penalties, the closed wave(s),
     the category multipliers of the crates, the extra alarm of Days 2 and 5);
  2. checks with BFS whether the day's destination can be reached on open roads; if not, the trip
     is skipped (no route, no loading);
  3. chooses the cheapest route (Module B);
  4. loads the truck with the values of the day (Module A, Days 1-6, only if the trip is made);
  5. releases the day's alarm stream, one alarm per tick (Module D).
Module E does not change with the calendar: the radio log of the case is searched, compared and
compressed once per campaign (radio_summary).

The same days are played twice on identical inputs: once with the primary algorithms and once with
the baselines (PLANS). compare() puts the two runs side by side. Every output is checked against
its contract (check_route, check_load, check_dispatch, check_script, check_code); a problem is
recorded on the day, it never stops the campaign.

Rescue windows (Module C) are not part of our module choice, so the window filter of Section 7.4
is not played.
"""
import time
from dataclasses import dataclass, field

from ..validation import InvalidInputError, require
from ..modules import inventory, routes, alarms, radio
from ..modules.inventory import CAMPAIGN_DAY_MULTIPLIERS, day_values, check_load
from ..modules.routes import (CAMPAIGN_DAY_TARGET, CAMPAIGN_DAY_WAVE, case_network, day_target,
                              extract_route, check_route, bfs)
from ..modules.alarms import CAMPAIGN_DAY_ALARM, day_alarms, check_dispatch, summary

DAYS = tuple(range(1, 8))

# Sheets the campaign needs (crates, network, incidents for the days; radio for Module E).
CAMPAIGN_SHEETS = ("cases", "crates", "locations", "roads", "waves", "incidents",
                   "radio_log", "radio_patterns", "radio_reports")

EVENTS = {
    1: ("Normal", "no change"),
    2: ("Storm", "minutes x1.5 rounded up; tool crates (cat 3) worth x2; one priority-9 alarm at tick 0"),
    3: ("Food shortage", "food crates (cat 0) worth x2"),
    4: ("Dangerous area", "every penalty of 2 or more doubled"),
    5: ("Medical emergency", "medicine crates (cat 2) worth x3; one priority-10 alarm at tick 0"),
    6: ("Flood", "all waves closed (and they stay closed)"),
    7: ("Evacuation", "all waves closed; one-way trip to target_0; no loading"),
}

# The algorithm each module uses in a run. "simple" is the fewest-roads route, shown on every day
# as the simple choice a dispatcher might make (it is not the Module B baseline).
PLANS = {
    "primary":  {"route": "dijkstra", "load": "dp", "alarms": "binary-heap", "search": "kmp",
                 "edit": "dp", "code": "huffman"},
    "baseline": {"route": "bellman-ford", "load": "greedy", "alarms": "list-scan", "search": "naive",
                 "edit": "recursion", "code": "fixed"},
}


@dataclass
class DayResult:
    """What happened on one day of one run."""
    day: int
    event: str
    changes: str
    target: int
    target_type: str
    blocked: int                 # roads closed today
    V: int
    reachable: int               # locations reachable from the HQ today
    trip: bool                   # destination reachable, trip made
    route: object = None         # routes.Route of the plan's algorithm (None when skipped)
    fewest: object = None        # routes.Route by BFS (fewest roads), the simple choice
    load: object = None          # inventory.Load (None when skipped or Day 7)
    capacity: int = 0
    dispatch: object = None      # alarms.Dispatch
    alarm_stats: dict = field(default_factory=dict)   # alarms.summary(...)
    extra_alarm: object = None   # priority of the alarm added today, or None
    checks: list = field(default_factory=list)        # constraints checked (text), all passed
    problems: list = field(default_factory=list)      # constraint violations (empty = all OK)
    ms: dict = field(default_factory=dict)            # wall time per step, milliseconds

    @property
    def cost(self):
        return self.route.cost if self.trip and self.route is not None else None

    @property
    def value(self):
        return self.load.value if self.load is not None else 0


@dataclass
class RadioSummary:
    """Module E on the case's radio data (one per run)."""
    search: str
    edit: str
    code: str
    phrases: list = field(default_factory=list)   # (pattern_no, length, found, published)
    comparisons: int = 0                           # phrase search, all six phrases
    distance: object = None                        # edit distance, or None (DNF)
    edit_bound: int = 0
    edit_note: str = ""
    edit_ops: dict = field(default_factory=dict)
    bits: int = 0
    fixed_bits: int = 0
    log_len: int = 0
    problems: list = field(default_factory=list)
    ms: dict = field(default_factory=dict)
    note: str = ""


@dataclass
class Campaign:
    """One run of the seven days on one case."""
    case_id: str
    tier: str
    scenario: int
    plan: str
    algorithms: dict
    capacity: int
    V: int
    E: int
    waves: int
    targets: tuple
    alarms: int
    days: list = field(default_factory=list)
    radio: object = None

    @property
    def problems(self):
        out = [f"day {d.day}: {p}" for d in self.days for p in d.problems]
        if self.radio is not None:
            out += [f"radio: {p}" for p in self.radio.problems]
        return out

    def measures(self):
        """The campaign measures (same definitions for every run, see the README)."""
        trips = [d for d in self.days if d.trip]
        loads = [d for d in self.days if d.load is not None]
        waits = [d.alarm_stats.get("mean_wait", 0.0) for d in self.days if d.alarm_stats]
        return {
            "trips": len(trips),
            "skipped": [d.day for d in self.days if not d.trip],
            "route_cost": sum(d.cost for d in trips),
            "roads_driven": sum(len(d.route.roads) for d in trips),
            "cargo_value": sum(d.value for d in loads),
            "cargo_weight": sum(d.load.weight for d in loads),
            "alarms_answered": sum(len(d.dispatch.order) for d in self.days if d.dispatch is not None),
            "mean_wait": sum(waits) / len(waits) if waits else 0.0,
            "max_wait": max((d.alarm_stats.get("max_wait", 0) for d in self.days if d.alarm_stats), default=0),
            "route_ops": sum(d.route.ops.get("relaxations", 0) for d in trips),
            "load_ops": sum(_load_ops(d.load) for d in loads),
            "alarm_ops": sum(d.dispatch.ops.get("comparisons", 0) for d in self.days if d.dispatch is not None),
            "ms": sum(sum(d.ms.values()) for d in self.days),
            "problems": len(self.problems),
        }


def _load_ops(load):
    """Main op count of a load: DP cells, or greedy sort comparisons + items scanned."""
    if load is None:
        return 0
    if "cells" in load.ops:
        return load.ops["cells"]
    return load.ops.get("comparisons", 0) + load.ops.get("items", 0)


def _timed(ms, key, fn, *a):
    t0 = time.perf_counter()
    out = fn(*a)
    ms[key] = ms.get(key, 0.0) + (time.perf_counter() - t0) * 1000
    return out


# ---------------------------------------------------------------- one day

def play_day(case, day, plan="primary"):
    """Play one campaign day with the algorithms of PLANS[plan]. The case must be validated."""
    if day not in DAYS:
        raise InvalidInputError(f"campaign day {day!r} is not 1..7")
    if plan not in PLANS:
        raise InvalidInputError(f"unknown plan {plan!r}; use one of {sorted(PLANS)}")
    algo = PLANS[plan]
    require(case, "CAMPAIGN")
    event, changes = EVENTS[day]
    ms = {}

    # 1. today's world: map with the day's minutes, penalties and closures
    net = _timed(ms, "map", case_network, case, day)
    target = day_target(case, day)
    # 2. reachability (BFS from the HQ)
    level = _timed(ms, "reach", bfs, net, 0)
    reach = level.reachable()
    trip = level.dist[target] != -1
    r = DayResult(day, event, changes, target, case.locations[target].type, len(net.blocked), net.V,
                  len(reach), trip, capacity=case.capacity, extra_alarm=CAMPAIGN_DAY_ALARM.get(day), ms=ms)
    r.checks.append(f"destination {target} {'reachable' if trip else 'NOT reachable'} from the HQ "
                    f"({len(reach):,}/{net.V:,} locations, {len(net.blocked)} road{'' if len(net.blocked) == 1 else 's'} closed)")

    if trip:
        # 3. route
        search = _timed(ms, "route", routes.ALGORITHMS[algo["route"]], net, 0)
        r.route = extract_route(net, search, target)
        r.fewest = extract_route(net, level, target)
        bad = check_route(net, r.route) + check_route(net, r.fewest)
        r.problems += bad
        if not r.route.found:
            r.problems.append(f"{algo['route']} found no route although BFS reaches the destination")
        r.checks.append("route starts at the HQ, ends at the destination, uses only open roads, "
                        "cost recomputed on today's map" + ("" if not bad else " -- FAILED"))
        # 4. load (Days 1-6)
        if day in CAMPAIGN_DAY_MULTIPLIERS:
            values = day_values(case.crates, CAMPAIGN_DAY_MULTIPLIERS[day])
            r.load = _timed(ms, "load", inventory.ALGORITHMS[algo["load"]], case.crates, case.capacity, values)
            bad = check_load(case.crates, case.capacity, r.load, values)
            r.problems += bad
            r.checks.append(f"load weight {r.load.weight:,} <= capacity {case.capacity:,}, each crate once, "
                            f"values of the day" + ("" if not bad else " -- FAILED"))
    else:
        r.checks.append("trip skipped: no route and no loading today")

    # 5. alarms (every day, whether or not the trip is made)
    stream = day_alarms(case, day)
    r.dispatch = _timed(ms, "alarms", alarms.ALGORITHMS[algo["alarms"]], stream)
    bad = check_dispatch(stream, r.dispatch)
    r.problems += bad
    r.alarm_stats = summary(stream, r.dispatch) if stream else {}
    r.checks.append(f"{len(stream):,} alarms: each released once, never before arrival, one per tick, "
                    "most urgent first" + ("" if not bad else " -- FAILED"))
    return r


# ---------------------------------------------------------------- Module E (once per campaign)

def radio_summary(case, plan="primary"):
    """Module E on the case: phrase counts, report comparison and log compression."""
    algo = PLANS[plan]
    s = RadioSummary(algo["search"], algo["edit"], algo["code"])
    try:
        require(case, "E")
    except InvalidInputError as e:
        s.note = f"Module E skipped: {e}"
        return s
    ms = s.ms
    matches = _timed(ms, "search", radio.search_phrases, case, algo["search"])
    s.phrases = [(p.pattern_no, len(p.pattern), len(m.positions), p.count) for p, m in zip(case.patterns, matches)]
    s.comparisons = sum(m.ops.get("comparisons", 0) for m in matches)
    s.problems += [f"phrase {no}: found {f}, published {c}" for no, f, c in radio.count_mismatches(case, matches)]
    ed = _timed(ms, "edit", radio.compare_reports, case, algo["edit"])
    s.distance, s.edit_ops, s.edit_note, s.edit_bound = ed.distance, dict(ed.ops), ed.note, case.edit_bound
    if ed.distance is not None:
        if ed.script:
            s.problems += radio.check_script(case.report_a, case.report_b, ed)
        if ed.distance > case.edit_bound:
            s.problems.append(f"edit distance {ed.distance} > edit_bound {case.edit_bound}")
    code = _timed(ms, "code", radio.compress_log, case, algo["code"])
    s.problems += radio.check_code(case.radio_log, code)
    s.bits, s.log_len = code.total_bits, len(case.radio_log)
    s.fixed_bits = radio.FIXED_BITS * s.log_len
    return s


# ---------------------------------------------------------------- whole campaign

def run_campaign(case, plan="primary", days=DAYS):
    """Play the given days (default 1..7) on a loaded, validated case."""
    require(case, "CAMPAIGN")
    c = Campaign(case.case_id, case.tier, case.scenario, plan, dict(PLANS[plan]), case.capacity,
                 len(case.locations), len(case.roads), len(case.waves), tuple(case.targets),
                 len(case.incidents))
    c.days = [play_day(case, d, plan) for d in days]
    c.radio = radio_summary(case, plan)
    return c


@dataclass
class DayDiff:
    """Primary vs baseline on one day (identical inputs)."""
    day: int
    trip: bool
    cost: object            # primary route cost
    baseline_cost: object
    route_ops: int          # relaxations
    baseline_route_ops: int
    fewest_cost: object     # the simple choice: fewest-roads route
    fewest_roads: int
    cheapest_roads: int
    value: int              # primary load value
    baseline_value: int
    load_ops: int
    baseline_load_ops: int
    alarm_ops: int
    baseline_alarm_ops: int
    same_order: bool

    @property
    def value_gap(self):
        return self.value - self.baseline_value

    @property
    def fewest_ratio(self):
        if not self.trip or not self.cost or self.fewest_cost is None:
            return None
        return self.fewest_cost / self.cost


def compare(primary, baseline):
    """Day-by-day differences between two runs of the same case."""
    if primary.case_id != baseline.case_id or [d.day for d in primary.days] != [d.day for d in baseline.days]:
        raise InvalidInputError("compare() needs two runs of the same case and days")
    out = []
    for p, b in zip(primary.days, baseline.days):
        out.append(DayDiff(
            p.day, p.trip, p.cost, b.cost,
            p.route.ops.get("relaxations", 0) if p.trip else 0,
            b.route.ops.get("relaxations", 0) if b.trip else 0,
            p.fewest.cost if p.trip else None,
            len(p.fewest.roads) if p.trip else 0,
            len(p.route.roads) if p.trip else 0,
            p.value, b.value, _load_ops(p.load), _load_ops(b.load),
            p.dispatch.ops.get("comparisons", 0), b.dispatch.ops.get("comparisons", 0),
            p.dispatch.order == b.dispatch.order and p.dispatch.ticks == b.dispatch.ticks))
    return out


def difference_problems(diffs):
    """Contract between the two runs: same trips, same route cost, same release order, and the DP
    load never worth less than the greedy load."""
    out = []
    for d in diffs:
        if d.cost != d.baseline_cost:
            out.append(f"day {d.day}: route cost {d.cost} vs baseline {d.baseline_cost}")
        if not d.same_order:
            out.append(f"day {d.day}: release order differs from the baseline")
        if d.value < d.baseline_value:
            out.append(f"day {d.day}: DP load {d.value} worth less than greedy {d.baseline_value}")
        if d.fewest_cost is not None and d.cost is not None and d.fewest_cost < d.cost:
            out.append(f"day {d.day}: fewest-roads route cheaper than the cheapest route")
    return out
