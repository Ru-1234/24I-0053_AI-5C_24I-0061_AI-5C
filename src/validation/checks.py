"""Validation layer: sits between the loader and the decision modules.

It checks the data contract each module relies on (value ranges, consecutive ids, references,
alphabet), records every problem as an Issue on the case, and gives modules one call,
require(case, module), that either returns or raises InvalidInputError with a clear message.

It does NOT re-check the Iteration 1 generation rules (signature, variety, trap strength):
those belong to the Iteration 1 validator. Here we only guard what the algorithms assume.
"""
from collections import Counter

from ..loader.master import Issue
from ..loader.schema import ALPHABET, MODULE_PARTS, PART_SHEETS, tier_of

PENALTIES = {0, 1, 2, 4, 6}
LOC_TYPES = {"D", "S", "H", "J"}
PATTERN_LENGTHS = [2, 4, 8, 12, 20, 40]


class InvalidInputError(ValueError):
    """Raised when a module is given data it cannot use safely."""


def _add(case, part, msg):
    case.issues.append(Issue(case.case_id, part, msg))


def _count(rows, test):
    return sum(1 for r in rows if not test(r))


def _ids_consecutive(case, part, name, ids, first):
    if ids != list(range(first, first + len(ids))):
        _add(case, part, f"{name} is not {first}, {first + 1}, ... without gaps or repeats")


# ---------------------------------------------------------------- per data part

def check_identity(case):
    if not (0 <= case.case_no <= 49):
        _add(case, "cases", f"case_no {case.case_no} outside 0..49")
        return
    if case.tier != tier_of(case.case_no):
        _add(case, "cases", f"tier {case.tier!r} should be {tier_of(case.case_no)!r} for case_no {case.case_no}")
    if case.scenario != case.case_no % 6 + 1:
        _add(case, "cases", f"scenario {case.scenario} should be {case.case_no % 6 + 1}")


def check_crates(case):
    rows = case.crates
    if not rows:
        _add(case, "crates", "no crates")
        return
    _ids_consecutive(case, "crates", "crate_id", [r.crate_id for r in rows], 1)
    for desc, test in (("cat outside 0..4", lambda r: 0 <= r.cat <= 4),
                       ("weight outside 1..20", lambda r: 1 <= r.weight <= 20),
                       ("value outside 10..100", lambda r: 10 <= r.value <= 100),
                       ("expiry outside 0..999", lambda r: 0 <= r.expiry <= 999),
                       ("serial is not 8 digits", lambda r: 10_000_000 <= r.serial <= 99_999_999)):
        n = _count(rows, test)
        if n:
            _add(case, "crates", f"{desc} ({n} rows)")
    if len({r.serial for r in rows}) != len(rows):
        _add(case, "crates", "crate serials are not distinct")
    if case.capacity < 1:
        _add(case, "crates", f"capacity {case.capacity} is below 1")


def check_network(case):
    loc, roads = case.locations, case.roads
    V, E = len(loc), len(roads)
    if V < 2:
        _add(case, "network", f"only {V} locations")
        return
    _ids_consecutive(case, "network", "loc_id", [r.loc_id for r in loc], 0)
    if loc[0].loc_id != 0 or loc[0].type != "D" or loc[0].penalty != 0:
        _add(case, "network", "location 0 is not the HQ (type D, penalty 0)")
    n = _count(loc, lambda r: r.type in LOC_TYPES)
    if n:
        _add(case, "network", f"location type not in D,S,H,J ({n} rows)")
    n = _count(loc, lambda r: r.penalty in PENALTIES)
    if n:
        _add(case, "network", f"penalty not in {{0,1,2,4,6}} ({n} rows)")

    _ids_consecutive(case, "network", "road_no", [r.road_no for r in roads], 0)
    bad_ref = _count(roads, lambda r: 0 <= r.u < V and 0 <= r.v < V and r.u != r.v)
    if bad_ref:
        _add(case, "network", f"road joins a missing location or a location to itself ({bad_ref} rows)")
    n = _count(roads, lambda r: 1 <= r.minutes <= 60)
    if n:
        _add(case, "network", f"minutes outside 1..60 ({n} rows)")  # Dijkstra needs costs >= 1
    n = _count(roads, lambda r: 1 <= r.cable <= 100)
    if n:
        _add(case, "network", f"cable outside 1..100 ({n} rows)")
    pairs = Counter((min(r.u, r.v), max(r.u, r.v)) for r in roads)
    if any(c > 1 for c in pairs.values()):
        _add(case, "network", "a pair of locations is joined by more than one road")

    tg = case.targets
    if len(set(tg)) != 3:
        _add(case, "network", f"targets {tg} are not distinct")
    for t in tg:
        if not (0 < t < V) or loc[t].type not in ("S", "H"):
            _add(case, "network", f"target {t} is not an existing shelter or hospital other than the HQ")

    nums = case.extra.get("wave_numbers", [])
    if not case.waves:
        _add(case, "network", "no closure waves")
    elif nums != list(range(nums[0], nums[0] + len(nums))) or nums[0] not in (0, 1):
        # groups number waves from 0 or from 1; the campaign uses them in ascending order either way
        _add(case, "network", f"wave numbers {nums} are not consecutive from 0 or 1")
    flat = [r for w in case.waves for r in w]
    if any(not (0 <= r < E) for r in flat):
        _add(case, "network", "a wave closes a road that does not exist")
    if len(set(flat)) != len(flat):
        _add(case, "network", "waves are not disjoint (a road is closed twice)")

    if not bad_ref and not _connected(V, roads):
        _add(case, "network", "network is not connected before closures")


def _connected(V, roads):
    adj = [[] for _ in range(V)]
    for r in roads:
        adj[r.u].append(r.v)
        adj[r.v].append(r.u)
    seen, stack = [False] * V, [0]
    seen[0] = True
    while stack:  # iterative: maps can be thousands of roads deep
        u = stack.pop()
        for v in adj[u]:
            if not seen[v]:
                seen[v] = True
                stack.append(v)
    return all(seen)


def check_radio(case):
    parts = case.extra.get("log_parts", [])
    if not case.radio_log:
        _add(case, "radio", "radio log is empty")
    elif parts != list(range(1, len(parts) + 1)):
        _add(case, "radio", "log parts are not numbered 1, 2, ...")
    bad = set(case.radio_log) - ALPHABET
    if bad:
        _add(case, "radio", f"log uses symbols outside the 38-symbol alphabet: {sorted(bad)[:5]}")
    pats = case.patterns
    if [p.pattern_no for p in pats] != list(range(6)):
        _add(case, "radio", "pattern_no is not 0..5")
    if [len(p.pattern) for p in pats] != PATTERN_LENGTHS:
        _add(case, "radio", f"pattern lengths are not {PATTERN_LENGTHS}")
    if any(not p.pattern or set(p.pattern) - ALPHABET for p in pats):
        _add(case, "radio", "a pattern is empty or uses symbols outside the alphabet")
    if any(p.count < 0 for p in pats):
        _add(case, "radio", "a pattern count is negative")
    pairs = case.extra.get("report_pairs") or [(case.report_a, case.report_b)]
    if any(not a or not b for a, b in pairs):
        _add(case, "radio", "a report is empty")
    elif any((set(a) | set(b)) - ALPHABET for a, b in pairs):
        _add(case, "radio", "a report uses symbols outside the alphabet")
    longest = max(len(a) + len(b) for a, b in pairs)  # several pairs allowed (e.g. group 46)
    if not (0 <= case.edit_bound <= longest):
        _add(case, "radio", f"edit_bound {case.edit_bound} outside 0..len(a)+len(b)")


def check_windows(case):
    rows = case.windows
    if not rows:
        _add(case, "windows", "no windows")
        return
    _ids_consecutive(case, "windows", "window_id", [r.window_id for r in rows], 1)
    n = _count(rows, lambda r: 0 <= r.start < r.finish <= 1440 and 1 <= r.value <= 100)
    if n:
        _add(case, "windows", f"window not 0 <= start < finish <= 1440 with value 1..100 ({n} rows)")


def check_incidents(case):
    rows = case.incidents
    if not rows:
        _add(case, "incidents", "no alarms")
        return
    _ids_consecutive(case, "incidents", "alarm_id", [r.alarm_id for r in rows], 1)
    n = _count(rows, lambda r: 1 <= r.priority <= 10)
    if n:
        _add(case, "incidents", f"priority outside 1..10 ({n} rows)")
    ticks = [r.tick for r in rows]
    if ticks[0] < 0 or any(b < a for a, b in zip(ticks, ticks[1:])):
        _add(case, "incidents", "ticks are negative or decrease with alarm_id")


def check_claims(case):
    if case.tier == "S" and case.claims is None:
        _add(case, "cases", "tier S case has no claims row")
    if case.tier != "S" and case.claims is not None:
        _add(case, "cases", "claims given for a case outside tier S")


CHECKS = (("cases", check_identity), ("crates", check_crates), ("network", check_network),
          ("radio", check_radio), ("windows", check_windows), ("incidents", check_incidents),
          ("cases", check_claims))


def part_loaded(case, part):
    loaded = case.extra.get("loaded")
    return loaded is None or all(s in loaded for s in PART_SHEETS[part])


# ---------------------------------------------------------------- public API

def validate_case(case):
    """Run every check; never raises. Returns the case's issue list."""
    for part, check in CHECKS:
        if part != "cases" and not part_loaded(case, part):
            continue  # sheet not read (e.g. windows by default): nothing to check
        if check is check_claims and "claims" not in case.extra.get("loaded", {"claims"}):
            continue  # claims sheet not read
        try:
            check(case)
        except Exception as e:  # malformed data is reported, never a crash
            _add(case, part, f"check failed on malformed data ({type(e).__name__}: {e})")
    return case.issues


def validate_dataset(dataset):
    for case in dataset:
        validate_case(case)
    return dataset


def require(case, module):
    """Called by a module before it runs. Raises InvalidInputError if its data is not usable."""
    parts = MODULE_PARTS.get(module)
    if parts is None:
        raise InvalidInputError(f"unknown module {module!r}")
    missing = [p for p in parts if not part_loaded(case, p)]
    if missing:
        raise InvalidInputError(f"case {case.case_id}: module {module} needs data that was not loaded: "
                                f"{missing} (pass these sheets to load())")
    if not case.usable(parts):
        bad = [str(i) for i in case.issues if i.part in parts]
        raise InvalidInputError(f"case {case.case_id} cannot be used by module {module}: " + "; ".join(bad[:3])
                                + (f" (+{len(bad) - 3} more)" if len(bad) > 3 else ""))
    return case


def usable_ids(dataset, module):
    parts = MODULE_PARTS[module]
    return [c.case_id for c in dataset if c.usable(parts) and all(part_loaded(c, p) for p in parts)]
