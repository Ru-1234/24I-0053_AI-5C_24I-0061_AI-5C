"""Readable output of the campaign: one text report per case and a Markdown summary of several cases."""
from ..modules.routes import CAMPAIGN_DAY_TARGET
from .coordinator import compare, difference_problems, PLANS


def _n(x):
    return f"{x:,}" if isinstance(x, int) else str(x)


def _ms(d, key):
    return f"{d.ms.get(key, 0.0):.1f} ms"


def _roads(k):
    return f"{_n(k)} road{'' if k == 1 else 's'}"


def _pct(part, whole, digits=1):
    return f"{100 * part / whole:.{digits}f} %" if whole else "-"


def _plan_line(name):
    a = PLANS[name]
    return (f"route {a['route']}, load {a['load']}, alarms {a['alarms']}, "
            f"radio {a['search']} / {a['edit']} / {a['code']}")


def _route_text(r):
    k = len(r.roads)
    path = r.path if len(r.path) <= 8 else r.path[:4] + ("...",) + r.path[-3:]
    return f"cost {_n(r.cost)}, {k} road{'' if k == 1 else 's'} [{' '.join(map(str, path))}]"


def render_day(p, b, diff):
    """Text block of one day: input, decisions (primary and baseline), checks, outcome."""
    L = [f"Day {p.day} - {p.event}: {p.changes}"]
    n_alarms = len(p.dispatch.order)
    extra = f" (incl. one priority-{p.extra_alarm} alarm added at tick 0)" if p.extra_alarm else ""
    L.append(f"  Input     destination target_{_target_index(p.day)} = location {p.target} ({p.target_type}); "
             f"{_roads(p.blocked)} closed; {_n(n_alarms)} alarms{extra}")
    if p.trip:
        L.append(f"  Decision  route ({p.route.algorithm}): {_route_text(p.route)}; "
                 f"relaxations {_n(p.route.ops.get('relaxations', 0))}, {_ms(p, 'route')}")
        same = "same cost" if diff.cost == diff.baseline_cost else "DIFFERENT COST"
        L.append(f"            baseline ({b.route.algorithm}): cost {_n(b.route.cost)} ({same}); "
                 f"relaxations {_n(b.route.ops.get('relaxations', 0))}, passes {_n(b.route.ops.get('passes', 0))}, "
                 f"{_ms(b, 'route')}")
        ratio = diff.fewest_ratio
        L.append(f"            simple choice (fewest roads, BFS): {_route_text(p.fewest)}"
                 + (f" = {ratio:.2f} x the cheapest" if ratio is not None else ""))
        if p.load is not None:
            L.append(f"            load ({p.load.algorithm}): value {_n(p.load.value)}, weight {_n(p.load.weight)}/"
                     f"{_n(p.capacity)}, {len(p.load.crate_ids)} crate{'' if len(p.load.crate_ids) == 1 else 's'}; cells {_n(p.load.ops.get('cells', 0))}, "
                     f"{_ms(p, 'load')}")
            gap = diff.value_gap
            L.append(f"            baseline ({b.load.algorithm}): value {_n(b.load.value)}, weight "
                     f"{_n(b.load.weight)}; {'same value' if gap == 0 else f'{_n(gap)} less ({_pct(gap, diff.value, 2)})'}"
                     f", {_ms(b, 'load')}")
        elif p.day == 7:
            L.append("            load: none (evacuation day, no loading)")
    else:
        L.append("  Decision  trip skipped: the destination is cut off on today's map (no route, no loading)")
    L.append(f"            alarms ({p.dispatch.algorithm}): {_n(n_alarms)} released"
             + (f" at ticks {_n(p.dispatch.ticks[0])}..{_n(p.dispatch.ticks[-1])}" if n_alarms else "")
             + f"; comparisons {_n(p.dispatch.ops.get('comparisons', 0))}, {_ms(p, 'alarms')}")
    L.append(f"            baseline ({b.dispatch.algorithm}): {'same release order' if diff.same_order else 'DIFFERENT ORDER'}; "
             f"comparisons {_n(b.dispatch.ops.get('comparisons', 0))}, {_ms(b, 'alarms')}")
    probs = p.problems + [f"baseline: {x}" for x in b.problems]
    L.append("  Checks    " + "\n            ".join(p.checks))
    L.append("            result: " + ("all OK" if not probs else "PROBLEMS: " + "; ".join(probs)))
    s = p.alarm_stats
    alarm_txt = (f"{_n(n_alarms)} alarms answered, mean wait {s['mean_wait']:.1f} ticks, longest {_n(s['max_wait'])}, "
                 f"{_pct(s['waiting_at_last_arrival'], s['alarms'])} still waiting after the last arrival"
                 if s else "no alarms")
    if p.trip:
        cargo = f", cargo value {_n(p.value)} delivered" if p.load is not None else ", no cargo (evacuation)"
        L.append(f"  Outcome   trip made: cost {_n(p.cost)}{cargo}; {alarm_txt}")
    else:
        L.append(f"  Outcome   trip skipped; {alarm_txt}")
    return "\n".join(L)


def _target_index(day):
    return CAMPAIGN_DAY_TARGET[day]


def render_radio(p, b):
    if p.note:
        return f"Module E (radio, once per campaign): {p.note}"
    L = ["Module E (radio, the same every day)"]
    found = ", ".join(f"len {m}: {f}" for _, m, f, _ in p.phrases)
    ok = all(f == c for _, _, f, c in p.phrases)
    L.append(f"  phrases ({p.search}): {found}; published counts {'match' if ok else 'DO NOT MATCH'}; "
             f"comparisons {_n(p.comparisons)}, {p.ms.get('search', 0):.1f} ms")
    L.append(f"  baseline ({b.search}): comparisons {_n(b.comparisons)} "
             f"({b.comparisons / p.comparisons:.2f} x), {b.ms.get('search', 0):.1f} ms" if p.comparisons else
             f"  baseline ({b.search}): comparisons {_n(b.comparisons)}")
    L.append(f"  reports ({p.edit}): distance {p.distance} <= edit_bound {p.edit_bound}; cells "
             f"{_n(p.edit_ops.get('cells', 0))}, {p.ms.get('edit', 0):.1f} ms")
    L.append(f"  baseline ({b.edit}): " + (f"distance {b.distance}, calls {_n(b.edit_ops.get('calls', 0))}"
                                          if b.distance is not None else f"did not finish ({b.edit_note})"))
    L.append(f"  log of {_n(p.log_len)} symbols ({p.code}): {_n(p.bits)} bits vs {_n(b.bits)} bits ({b.code}); "
             f"saves {_pct(b.bits - p.bits, b.bits)}")
    probs = p.problems + [f"baseline: {x}" for x in b.problems]
    L.append("  checks: counts, edit script, prefix-free code and decode = log: "
             + ("all OK" if not probs else "PROBLEMS: " + "; ".join(probs)))
    return "\n".join(L)


def render_campaign(primary, baseline):
    """Full text report of one case: header, seven days, Module E, measures primary vs baseline."""
    diffs = compare(primary, baseline)
    c = primary
    L = [f"===== Seven-day campaign on case {c.case_id} (tier {c.tier}, scenario {c.scenario}) =====",
         f"Map: {_n(c.V)} locations, {_n(c.E)} roads, {c.waves} waves; targets {c.targets}; HQ = location 0; "
         f"truck capacity {_n(c.capacity)}; {_n(c.alarms)} alarms in the case",
         f"Primary:  {_plan_line('primary')}",
         f"Baseline: {_plan_line('baseline')}", ""]
    for p, b, d in zip(primary.days, baseline.days, diffs):
        L.append(render_day(p, b, d))
        L.append("")
    L.append(render_radio(primary.radio, baseline.radio))
    L.append("")
    mp, mb = primary.measures(), baseline.measures()
    L.append("Measures            primary        baseline")
    rows = [("trips made", "trips", None), ("route cost (sum)", "route_cost", None),
            ("cargo value (sum)", "cargo_value", None), ("alarms answered", "alarms_answered", None),
            ("route relaxations", "route_ops", None), ("load ops", "load_ops", None),
            ("alarm comparisons", "alarm_ops", None)]
    for label, key, _ in rows:
        L.append(f"  {label:18s}{_n(mp[key]):>13s}  {_n(mb[key]):>14s}")
    L.append(f"  {'time of the days':18s}{mp['ms']:>10.1f} ms  {mb['ms']:>11.1f} ms")
    L.append(f"  days skipped: {mp['skipped'] or 'none'}; mean wait over the days {mp['mean_wait']:.1f} ticks, "
             f"longest {_n(mp['max_wait'])}")
    gap = mp["cargo_value"] - mb["cargo_value"]
    L.append(f"  greedy loads lose {_n(gap)} of {_n(mp['cargo_value'])} value ({_pct(gap, mp['cargo_value'], 2)}); "
             f"Bellman-Ford makes {_ratio(mb['route_ops'], mp['route_ops'])} the relaxations of Dijkstra; "
             f"the list scan makes {_ratio(mb['alarm_ops'], mp['alarm_ops'])} the comparisons of the heap")
    probs = primary.problems + [f"baseline {x}" for x in baseline.problems] + difference_problems(diffs)
    L.append("Constraints: " + ("all checks passed on every day (primary and baseline)" if not probs
                                else f"{len(probs)} PROBLEMS: " + "; ".join(probs[:10])))
    return "\n".join(L)


def _ratio(a, b):
    return f"{a / b:.1f} x" if b else "-"


def all_problems(primary, baseline):
    return primary.problems + [f"baseline {x}" for x in baseline.problems] + \
        difference_problems(compare(primary, baseline))


def render_summary(runs, labels=None):
    """Markdown summary of several cases. runs = [(primary, baseline)], labels = {case_id: why chosen}."""
    labels = labels or {}
    L = ["# Seven-day campaign: summary", "",
         "Generated by `python -m src.main campaign --runs`. Primary: " + _plan_line("primary") +
         ". Baseline: " + _plan_line("baseline") + ". The full day-by-day output of every case is in "
         "`<case_id>.txt` in this folder.", "",
         "## Cases", "", "| Case | Tier | Scenario | Locations | Roads | Waves | Capacity | Alarms | Why |",
         "|---|---|---|---|---|---|---|---|---|"]
    for p, _ in runs:
        L.append(f"| {p.case_id} | {p.tier} | {p.scenario} | {_n(p.V)} | {_n(p.E)} | {p.waves} | {_n(p.capacity)} | "
                 f"{_n(p.alarms)} | {labels.get(p.case_id, '')} |")
    L += ["", "## Measures per case (primary vs baseline)", "",
          "| Case | Trips | Skipped days | Route cost | Cargo DP | Cargo greedy | Greedy loss | "
          "Relaxations Dijkstra / BF | Alarm comps heap / list | Time primary / baseline (ms) | Problems |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for p, b in runs:
        mp, mb = p.measures(), b.measures()
        gap = mp["cargo_value"] - mb["cargo_value"]
        L.append(f"| {p.case_id} | {mp['trips']}/7 | {', '.join(map(str, mp['skipped'])) or '-'} | {_n(mp['route_cost'])} | "
                 f"{_n(mp['cargo_value'])} | {_n(mb['cargo_value'])} | {_n(gap)} ({_pct(gap, mp['cargo_value'], 2)}) | "
                 f"{_n(mp['route_ops'])} / {_n(mb['route_ops'])} | {_n(mp['alarm_ops'])} / {_n(mb['alarm_ops'])} | "
                 f"{mp['ms']:,.0f} / {mb['ms']:,.0f} | {len(all_problems(p, b))} |")
    L += ["", "## Day by day", "",
          "| Case | Day | Event | Destination | Trip | Cost | Fewest-roads cost (x cheapest) | DP value | "
          "Greedy value | Alarms | Heap comps | List comps | Waiting after last arrival |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    hard = []
    for p, b in runs:
        for d, pd, bd in zip(compare(p, b), p.days, b.days):
            s = pd.alarm_stats
            ratio = d.fewest_ratio
            few = f"{_n(d.fewest_cost)} ({ratio:.2f})" if ratio is not None else "-"
            dp = _n(pd.value) if pd.load is not None else "-"
            gr = _n(bd.value) if bd.load is not None else "-"
            wait = _pct(s["waiting_at_last_arrival"], s["alarms"]) if s else "-"
            L.append(f"| {p.case_id} | {pd.day} | {pd.event} | {pd.target} ({pd.target_type}) | "
                     f"{'yes' if pd.trip else 'skipped'} | {_n(d.cost) if d.trip else '-'} | {few} | {dp} | {gr} | "
                     f"{_n(len(pd.dispatch.order))} | {_n(d.alarm_ops)} | {_n(d.baseline_alarm_ops)} | {wait} |")
            if not pd.trip:
                hard.append(f"- {p.case_id} day {pd.day} ({pd.event}): destination {pd.target} cut off "
                            f"({_n(pd.reachable)}/{_n(pd.V)} locations reachable); the trip is skipped, no loading.")
            if pd.load is not None and d.value_gap > 0:
                hard.append(f"- {p.case_id} day {pd.day}: greedy load {_n(d.baseline_value)} vs DP {_n(d.value)} "
                            f"({_pct(d.value_gap, d.value, 2)} lost).")
            if ratio is not None and ratio >= 1.5:
                hard.append(f"- {p.case_id} day {pd.day}: fewest-roads route ({d.fewest_roads} roads) costs "
                            f"{ratio:.2f} x the cheapest ({d.cheapest_roads} roads).")
    L += ["", "## Where a simple choice performs poorly or the day is infeasible", ""]
    L += hard if hard else ["- none in these runs"]
    L += ["", "## Module E (once per case)", "",
          "| Case | Log symbols | Counts match | KMP comps | Naive comps | Distance / bound | Recursion | "
          "Huffman bits | Fixed bits | Saved |", "|---|---|---|---|---|---|---|---|---|---|"]
    for p, b in runs:
        r, rb = p.radio, b.radio
        if r.note:
            L.append(f"| {p.case_id} | {r.note} |||||||||")
            continue
        ok = "yes" if all(f == c for _, _, f, c in r.phrases) else "NO"
        rec = f"{rb.distance}" if rb.distance is not None else "DNF"
        L.append(f"| {p.case_id} | {_n(r.log_len)} | {ok} | {_n(r.comparisons)} | {_n(rb.comparisons)} | "
                 f"{r.distance} / {r.edit_bound} | {rec} | {_n(r.bits)} | {_n(rb.bits)} | "
                 f"{_pct(rb.bits - r.bits, rb.bits)} |")
    return "\n".join(L) + "\n"
