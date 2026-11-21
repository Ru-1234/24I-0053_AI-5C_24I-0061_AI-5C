"""LIFELINE command line.

  python -m src.main check  [--data data/master] [--checksums data/master/CHECKSUMS.txt] [--log results/validation_log.txt]
  python -m src.main sample --tier M --n 5 [--data data/master] [--seed 10]
  python -m src.main record-version --version master_release_v1 [--data data/master] [--out data/DATASET_VERSION.txt]
  python -m src.main load --case 1-03 [--day 1..6] [--data data/master]      Module A on one case
  python -m src.main load --claims [--data data/master]                      Module A vs tier-S cargo_opt claims
  python -m src.main radio --case 1-49 [--show 10] [--data data/master]    Module E on one case
  python -m src.main radio --check [--tier S] [--data data/master]           Module E vs published counts, edit_bound
  python -m src.main route --case 3-48 [--day 1..7] [--target T] [--data data/master]  Module B on one case
  python -m src.main route --check [--tier S] [--data data/master]           Module B certificates, BF agreement
  python -m src.main alarms --case 1-43 [--day 1..7] [--show 10] [--data data/master]  Module D on one case
  python -m src.main alarms --check [--tier S] [--data data/master]          Module D: heap = list scan = buckets, valid order
  python -m src.main campaign --case 3-48 [--data data/master]              seven-day campaign on one case, primary vs baseline
  python -m src.main campaign --runs [--cases ID ...] [--out results/campaign]  campaign on five cases, files + summary.md
  python -m src.main bench --list                                            the experiment plan (nothing is run)
  python -m src.main bench --env [--out results/environment.txt]            record hardware and software
  python -m src.main bench --fit results/results.csv [--metric time_s]       growth fits of a results file
  python -m src.main bench --run all|A1-n ... [--replace] [--data data/master] [--results results/results.csv]
                                                                             run experiments, append to results.csv
  python -m src.main bench --report results/results.csv [--plots results/plots] [--tables results/tables.md]
                                                                             plots, comparison and fit tables

--data is the master folder (one CSV per sheet) or an .xlsx workbook with the same sheets.
"""
import argparse
import os
import sys
import time
from collections import Counter

from .loader import load, load_index, iter_cases, DataError, sample_ids, SampleError, GROUP_SEED
from .loader import checksum
from .loader.schema import TIERS
from .validation import validate_case, InvalidInputError
from .validation.checks import part_loaded
from .loader.schema import MODULE_PARTS
from .modules.inventory import plan_load, check_load, day_values, CAMPAIGN_DAY_MULTIPLIERS
from .modules.radio import (search_phrases, count_mismatches, compare_reports, compress_log,
                            check_script, check_code)
from .modules.routes import (case_network, dijkstra, bellman_ford, bfs, extract_route, check_route,
                             check_distances, day_closures, day_target, CAMPAIGN_DAY_TARGET)
from .modules.alarms import (dispatch_alarms, day_alarms, check_dispatch, summary, ALGORITHMS as D_ALGORITHMS,
                             CAMPAIGN_DAY_ALARM)
from .campaign import (CAMPAIGN_SHEETS, run_campaign, render_campaign, all_problems, resolve_cases,
                       play_cases, write_runs, count_problems, LANDSLIDE)
from .bench import describe_plan, environment_text, read_rows, fit_table
from .bench.plan import POOL_START, NEARMISS_CASE

DEFAULT_DATA = os.path.join("data", "master")
OUR_MODULES = ("A", "B", "D", "E")


def _default_checksums(data):
    path = os.path.join(data, "CHECKSUMS.txt") if os.path.isdir(data) else ""
    return path if path and os.path.exists(path) else None


def cmd_check(args):
    sums = args.checksums or _default_checksums(args.data)
    if sums:
        print(f"Checking SHA-256 against {sums} ...")
        problems = checksum.verify(args.data, sums)
        if problems:
            print("CHECKSUM FAIL")
            for p in problems:
                print("  " + p)
            return 2
        print("CHECKSUM OK")

    t0 = time.perf_counter()
    tiers, usable, lines, ds_issues, n = Counter(), Counter(), [], [], 0
    for case in iter_cases(args.data, dataset_issues=ds_issues):  # one case in memory at a time
        validate_case(case)
        n += 1
        tiers[case.tier] += 1
        for m in OUR_MODULES:
            if case.usable(MODULE_PARTS[m]) and all(part_loaded(case, p) for p in MODULE_PARTS[m]):
                usable[m] += 1
        lines += [str(i) for i in case.issues]
        if n % 500 == 0:
            print(f"  ... {n} cases checked")
    lines = [str(i) for i in ds_issues] + lines

    print(f"Checked {n} cases from {os.path.abspath(args.data)} in {time.perf_counter() - t0:.0f} s")
    print("Cases per tier: " + ", ".join(f"{t}={tiers.get(t, 0)}" for t in TIERS))
    for m in OUR_MODULES:
        print(f"Usable for module {m}: {usable[m]}/{n}")
    print(f"Issues: {len(lines)} ({len(ds_issues)} dataset-level)")
    for line in lines[:20]:
        print("  " + line)
    if len(lines) > 20:
        print(f"  ... {len(lines) - 20} more")
    if args.log:
        os.makedirs(os.path.dirname(os.path.abspath(args.log)), exist_ok=True)
        with open(args.log, "w", encoding="utf-8") as f:
            f.write(f"source: {os.path.abspath(args.data)}\ncases: {n}\nissues: {len(lines)}\n\n")
            f.write("\n".join(lines) + ("\n" if lines else ""))
        print(f"Full issue list written to {args.log}")
    return 0


def cmd_sample(args):
    index = load_index(args.data)
    ids = sample_ids(index, args.tier, args.n, args.seed, allow_short=args.allow_short)
    print(f"Sample of tier {args.tier}, seed {args.seed} (positions {args.seed % 7}, {args.seed % 7 + 7}, ...) "
          f"of {len(index.ids_of_tier(args.tier))} tier-{args.tier} cases:")
    if not ids:
        print(f"  (none: tier {args.tier} has fewer than {args.seed % 7 + 1} cases)")
        return 0
    ds = load(args.data, case_ids=ids)
    for cid in ids:
        c = ds.cases[cid]
        validate_case(c)
        flag = "" if not c.issues else "   <- has issues: " + ", ".join(sorted(c.bad_parts()))
        print(f"  {cid:>6}  case_no={c.case_no:02d}  crates={len(c.crates)}  W={c.capacity}  "
              f"V={len(c.locations)}  E={len(c.roads)}  alarms={len(c.incidents)}  log={len(c.radio_log)}{flag}")
    return 0


def cmd_record(args):
    out = checksum.write_version_record(args.data, args.version, args.out)
    print(f"Recorded dataset version {args.version} in {out}")
    return 0


A_SHEETS = ("cases", "crates", "claims")  # all Module A needs; skips the large network/radio files


def cmd_load(args):
    if args.claims:
        return _load_claims(args)
    if not args.case:
        raise InvalidInputError("give --case CASE_ID or --claims")
    c = load(args.data, case_ids=[args.case], sheets=A_SHEETS).cases[args.case]
    validate_case(c)
    mult = CAMPAIGN_DAY_MULTIPLIERS[args.day] if args.day else {}
    values = day_values(c.crates, mult)
    print(f"Case {c.case_id} (tier {c.tier}): {len(c.crates)} crates, capacity W = {c.capacity}"
          + (f", day {args.day} multipliers {mult or 'none'}" if args.day else ""))
    loads = {}
    for algo in ("dp", "greedy"):
        t0 = time.perf_counter()
        ld = plan_load(c, algo, mult)
        ms = (time.perf_counter() - t0) * 1000
        problems = check_load(c.crates, c.capacity, ld, values)
        loads[algo] = ld
        print(f"  {ld}")
        print(f"      ops {ld.ops}, {ms:.2f} ms, check: {'OK' if not problems else '; '.join(problems)}")
    gap = loads["dp"].value - loads["greedy"].value
    print(f"  greedy loses {gap} value ({100 * gap / loads['dp'].value:.1f}% of the optimum)"
          if loads["dp"].value else "  nothing can be loaded")
    if c.claims is not None and not args.day:
        ok = loads["dp"].value == c.claims["cargo_opt"]
        print(f"  tier-S claim cargo_opt = {c.claims['cargo_opt']}: {'MATCH' if ok else 'MISMATCH'}")
    return 0


def _load_claims(args):
    index = load_index(args.data)
    ids = index.ids_of_tier("S")
    t0 = time.perf_counter()
    ds = load(args.data, case_ids=ids, sheets=A_SHEETS)
    match, bad, skipped = 0, [], []
    for cid in ids:
        c = ds.cases[cid]
        validate_case(c)
        if c.claims is None or not c.usable(MODULE_PARTS["A"]):
            skipped.append(cid)
            continue
        ld = plan_load(c)
        if ld.value == c.claims["cargo_opt"] and not check_load(c.crates, c.capacity, ld):
            match += 1
        else:
            bad.append((cid, ld.value, c.claims["cargo_opt"]))
    print(f"Module A (DP) vs cargo_opt on tier S: {match}/{len(ids)} match, {len(bad)} differ, "
          f"{len(skipped)} skipped ({time.perf_counter() - t0:.0f} s)")
    for cid, got, claim in bad[:20]:
        print(f"  {cid}: DP {got}, claim {claim}")
    return 0 if not bad else 3


E_SHEETS = ("cases", "radio_log", "radio_patterns", "radio_reports")  # all Module E needs


def cmd_radio(args):
    if args.check:
        return _radio_check(args)
    if not args.case:
        raise InvalidInputError("give --case CASE_ID or --check")
    c = load(args.data, case_ids=[args.case], sheets=E_SHEETS).cases[args.case]
    validate_case(c)
    print(f"Case {c.case_id} (tier {c.tier}): log {len(c.radio_log)} symbols, {len(c.patterns)} phrases, "
          f"reports {len(c.report_a)} and {len(c.report_b)} symbols, edit_bound {c.edit_bound}")

    print(" Phrase search (every start position, overlaps included):")
    t0 = time.perf_counter()
    kmp = search_phrases(c, "kmp")
    t_kmp = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    naive = search_phrases(c, "naive")
    t_naive = (time.perf_counter() - t0) * 1000
    for p, k, nv in zip(c.patterns, kmp, naive):
        same = "" if k.positions == nv.positions else "  KMP AND NAIVE DIFFER"
        claim = "MATCH" if len(k.positions) == p.count else "MISMATCH"
        shown = ", ".join(map(str, k.positions[:args.show])) + (", ..." if len(k.positions) > args.show else "")
        print(f"  #{p.pattern_no} len {len(p.pattern):>2}: {len(k.positions)} matches"
              f"{' [' + shown + ']' if k.positions else ''}; published count {p.count}: {claim}{same}")
        print(f"      kmp {k.ops['comparisons']} comparisons (+{k.ops['table_comparisons']} table), "
              f"naive {nv.ops['comparisons']} comparisons")
    tk = sum(m.ops["comparisons"] for m in kmp)
    tn = sum(m.ops["comparisons"] for m in naive)
    print(f"  total: kmp {tk} comparisons in {t_kmp:.1f} ms, naive {tn} in {t_naive:.1f} ms"
          + (f" (naive / kmp = {tn / tk:.2f})" if tk else ""))

    print(" Report comparison (first report pair):")
    t0 = time.perf_counter()
    dp = compare_reports(c, "dp")
    ms = (time.perf_counter() - t0) * 1000
    problems = check_script(c.report_a, c.report_b, dp)
    print(f"  {dp}; {dp.ops['cells']} cells, {ms:.1f} ms; script check: "
          f"{'OK' if not problems else '; '.join(problems)}")
    if dp.script:
        shown = "; ".join(map(str, dp.script[:args.show])) + ("; ..." if len(dp.script) > args.show else "")
        print(f"  script: {shown}")
    print(f"  edit_bound {c.edit_bound}: {'OK (distance <= bound)' if dp.distance <= c.edit_bound else 'EXCEEDED'}")
    t0 = time.perf_counter()
    rec = compare_reports(c, "recursion")
    ms = (time.perf_counter() - t0) * 1000
    agree = "" if rec.distance is None or rec.distance == dp.distance else "  RECURSION AND DP DIFFER"
    print(f"  {rec}; {rec.ops['calls']} calls, {ms:.1f} ms{agree}")

    print(" Compact transmission:")
    huff, fixed = compress_log(c, "huffman"), compress_log(c, "fixed")
    for code in (huff, fixed):
        problems = check_code(c.radio_log, code)
        print(f"  {code}; check: {'OK' if not problems else '; '.join(problems)}")
    saved = fixed.total_bits - huff.total_bits
    print(f"  huffman saves {saved} bits ({100 * saved / fixed.total_bits:.1f}% of the fixed code)")
    return 0


def _radio_check(args):
    index = load_index(args.data)
    ids = index.ids_of_tier(args.tier) if args.tier else list(index.order)
    t0 = time.perf_counter()
    ds = load(args.data, case_ids=ids, sheets=E_SHEETS)
    print(f"Loaded {len(ids)} cases in {time.perf_counter() - t0:.0f} s; checking ...")
    counts_ok = bound_ok = code_ok = 0
    bad, skipped = [], []
    for n, cid in enumerate(ids, 1):
        c = ds.cases[cid]
        validate_case(c)
        if not c.usable(MODULE_PARTS["E"]):
            skipped.append(cid)
            continue
        wrong = count_mismatches(c, search_phrases(c, "kmp"))
        counts_ok += not wrong
        bad += [f"{cid}: phrase #{pno} found {found} times, published count {claim}"
                for pno, found, claim in wrong]
        dp = compare_reports(c, "dp")
        problems = check_script(c.report_a, c.report_b, dp)
        if dp.distance <= c.edit_bound and not problems:
            bound_ok += 1
        else:
            bad.append(f"{cid}: edit distance {dp.distance}, edit_bound {c.edit_bound}"
                       + (f" ({'; '.join(problems)})" if problems else ""))
        problems = check_code(c.radio_log, compress_log(c, "huffman"))
        code_ok += not problems
        bad += [f"{cid}: huffman: {p}" for p in problems]
        if n % 250 == 0:
            print(f" ... {n} cases checked ({time.perf_counter() - t0:.0f} s)")
    m = len(ids) - len(skipped)
    print(f"Module E on {'tier ' + args.tier if args.tier else 'all tiers'} "
          f"({time.perf_counter() - t0:.0f} s):")
    print(f" phrase counts equal to the published counts: {counts_ok}/{m} cases")
    print(f" edit distance <= edit_bound, valid script:    {bound_ok}/{m} cases")
    print(f" huffman code valid:                           {code_ok}/{m} cases")
    print(f" {len(skipped)} skipped (radio data unusable)")
    for line in bad[:20]:
        print("  " + line)
    if len(bad) > 20:
        print(f"  ... {len(bad) - 20} more")
    return 0 if not bad else 3


B_SHEETS = ("cases", "locations", "roads", "waves")  # all Module B needs
BF_MAX_V = 200       # route --check runs the Bellman-Ford baseline only up to this many locations (tiers S, M)
DAY_EVENTS = {1: "normal", 2: "storm: minutes x1.5 rounded up", 3: "food shortage", 4: "dangerous area: "
              "penalties >= 2 doubled", 5: "medical emergency", 6: "flood: all waves closed",
              7: "evacuation: all waves closed"}


def _timed(fn, *a):
    t0 = time.perf_counter()
    out = fn(*a)
    return out, (time.perf_counter() - t0) * 1000


def cmd_route(args):
    if args.check:
        return _route_check(args)
    if not args.case:
        raise InvalidInputError("give --case CASE_ID or --check")
    c = load(args.data, case_ids=[args.case], sheets=B_SHEETS).cases[args.case]
    validate_case(c)
    net = case_network(c, args.day)
    print(f"Case {c.case_id} (tier {c.tier}, scenario {c.scenario}): V = {net.V} locations, "
          f"E = {len(c.roads)} roads, {len(c.waves)} waves, targets {c.targets}")
    if args.day:
        print(f" Day {args.day} ({DAY_EVENTS[args.day]}), destination target_{CAMPAIGN_DAY_TARGET[args.day]}")
    shown = sorted(net.blocked)
    print(f" Blocked today: {len(shown)} roads"
          + (f" [{', '.join(map(str, shown[:args.show]))}{', ...' if len(shown) > args.show else ''}]" if shown else ""))
    (b, ms_b), (d, ms_d) = _timed(bfs, net, 0), _timed(dijkstra, net, 0)
    reach = b.reachable()
    print(f" Reachable from the HQ: {len(reach)}/{net.V} locations; deepest {max(b.dist)} roads "
          f"(bfs {b.ops['visits']} visits, {b.ops['edges']} edges, {ms_b:.1f} ms)")
    cert = check_distances(net, d)
    print(f" dijkstra: {d.ops}, {ms_d:.1f} ms; optimality certificate: {'OK' if not cert else '; '.join(cert)}")
    bf, ms_f = _timed(bellman_ford, net, 0)
    same = "same distances" if bf.dist == d.dist else "BELLMAN-FORD AND DIJKSTRA DIFFER"
    print(f" bellman-ford: {bf.ops}, {ms_f:.1f} ms; {same}")
    if args.target is not None:
        targets = [args.target]
    elif args.day:
        targets = [day_target(c, args.day)]
    else:
        targets = list(c.targets)
    for t in targets:
        if not (0 <= t < net.V):
            raise InvalidInputError(f"target {t} is not a location of case {c.case_id} (V = {net.V})")
    problems = cert + ([] if bf.dist == d.dist else ["bellman-ford differs"])
    for t in targets:
        print(f" Target {t} ({c.locations[t].type}):")
        for search in (d, bf, b):
            r = extract_route(net, search, t)
            bad = check_route(net, r)
            problems += bad
            label = "  fewest roads " if search is b else "  "
            print(f"{label}{r}; check: {'OK' if not bad else '; '.join(bad)}")
        cheap, few = extract_route(net, d, t), extract_route(net, b, t)
        if cheap.found and cheap.cost:
            print(f"  fewest-roads route costs {few.cost / cheap.cost:.2f} x the cheapest "
                  f"({len(few.roads)} vs {len(cheap.roads)} roads)")
        elif not cheap.found:
            print("  trip skipped: the destination is cut off today")
    return 0 if not problems else 3


def _double_sweep(net):
    """Longest BFS distance found from the location farthest from the HQ (as the Iteration 1 validator)."""
    lv = bfs(net, 0).dist
    far = max(range(net.V), key=lambda v: lv[v])
    return max(bfs(net, far).dist)


def _route_check(args):
    t0 = time.perf_counter()
    n = cert_ok = route_ok = bf_ok = bf_runs = 0
    bad, skipped = [], []
    slide = [0, 0]                   # scenario-5 cases (k < 46): with a target cut off after all waves / total
    trap = [0, 0, 0]                 # trap 48: fewest-roads >= 1.5 x cheapest / longest BFS distance >= 500 / total
    dearer = 0                       # cases where some fewest-roads route costs more than the cheapest
    for c in iter_cases(args.data, sheets=B_SHEETS):
        if args.tier and c.tier != args.tier:
            continue
        validate_case(c)
        if not c.usable(MODULE_PARTS["B"]):
            skipped.append(c.case_id)
            continue
        n += 1
        case_bad, cert_bad = [], False
        ratio_hit = dear = cut = False
        for state, closed in (("open map", frozenset()), ("all waves closed", day_closures(c, 6))):
            net = case_network(c, blocked=closed)
            d, b = dijkstra(net, 0), bfs(net, 0)
            cert = check_distances(net, d)
            cert_bad |= bool(cert)
            case_bad += [f"{state}: {p}" for p in cert]
            for t in c.targets:
                cheap, few = extract_route(net, d, t), extract_route(net, b, t)
                case_bad += [f"{state}, target {t}: {p}" for p in check_route(net, cheap) + check_route(net, few)]
                if cheap.found != few.found or (few.found and (few.cost < cheap.cost or len(few.roads) != b.dist[t])):
                    case_bad.append(f"{state}, target {t}: fewest-roads route inconsistent with the cheapest")
                if not cheap.found:
                    cut = True
                elif state == "open map":
                    dear |= few.cost > cheap.cost
                    ratio_hit |= 2 * few.cost >= 3 * cheap.cost
            if net.V <= BF_MAX_V:
                bf_runs += 1
                if bellman_ford(net, 0).dist == d.dist:
                    bf_ok += 1
                else:
                    case_bad.append(f"{state}: bellman-ford and dijkstra distances differ")
            if state == "open map" and c.case_no == 48:
                trap[1] += _double_sweep(net) >= 500
        cert_ok += not cert_bad
        route_ok += not case_bad
        bad += [f"{c.case_id}: {p}" for p in case_bad]
        dearer += dear
        if c.scenario == 5 and c.case_no < 46:
            slide[0] += cut
            slide[1] += 1
        if c.case_no == 48:
            trap[0] += ratio_hit
            trap[2] += 1
        if n % 250 == 0:
            print(f" ... {n} cases checked ({time.perf_counter() - t0:.0f} s)")
    print(f"Module B on {'tier ' + args.tier if args.tier else 'all tiers'} ({time.perf_counter() - t0:.0f} s), "
          f"open map and all waves closed:")
    print(f" dijkstra optimality certificate holds:          {cert_ok}/{n} cases")
    print(f" all routes valid (open roads, right cost):      {route_ok}/{n} cases")
    print(f" bellman-ford = dijkstra (maps with V <= {BF_MAX_V}): {bf_ok}/{bf_runs} maps")
    print(f" some fewest-roads route dearer than cheapest:   {dearer}/{n} cases")
    if slide[1]:
        print(f" landslide (scenario 5): a target cut off after all waves in {slide[0]}/{slide[1]} cases")
    if trap[2]:
        print(f" trap 48: fewest-roads >= 1.5 x cheapest in {trap[0]}/{trap[2]} cases, "
              f"longest BFS distance >= 500 roads in {trap[1]}/{trap[2]}")
    print(f" {len(skipped)} skipped (network data unusable)")
    for line in bad[:20]:
        print("  " + line)
    if len(bad) > 20:
        print(f"  ... {len(bad) - 20} more")
    return 0 if not bad else 3

D_SHEETS = ("cases", "incidents")   # all Module D needs
LIST_MAX_N = 1000    # alarms --check runs the list-scan baseline only up to this many alarms (tiers S, M)


def cmd_alarms(args):
    if args.check:
        return _alarms_check(args)
    if not args.case:
        raise InvalidInputError("give --case CASE_ID or --check")
    c = load(args.data, case_ids=[args.case], sheets=D_SHEETS).cases[args.case]
    validate_case(c)
    alarms = day_alarms(c, args.day)
    pr = [a.priority for a in alarms]
    print(f"Case {c.case_id} (tier {c.tier}, scenario {c.scenario}): {len(alarms)} alarms, "
          f"ticks {min(a.tick for a in alarms)}..{max(a.tick for a in alarms)}, priorities {min(pr)}..{max(pr)}")
    if args.day:
        extra = CAMPAIGN_DAY_ALARM.get(args.day)
        print(f" Day {args.day} ({DAY_EVENTS[args.day]})"
              + (f": alarm #{max(a.alarm_id for a in alarms)} of priority {extra} added at tick 0" if extra
                 else ": no extra alarm"))
    runs, problems = {}, []
    for algo in D_ALGORITHMS:
        d, ms = _timed(dispatch_alarms, c, algo, args.day)
        bad = check_dispatch(alarms, d)
        problems += bad
        runs[algo] = d
        print(f"  {algo:12s} comparisons {d.ops['comparisons']:>10,}  (sort {d.ops['sort_comparisons']:,}), "
              f"{ms:8.2f} ms; check: {'OK' if not bad else '; '.join(bad)}")
    ref = runs["binary-heap"]
    for algo, d in runs.items():
        if d.order != ref.order or d.ticks != ref.ticks:
            problems.append(f"{algo} order differs from binary-heap")
    print(f" Same release order from all three: {'yes' if not problems else 'NO'}")
    s = summary(alarms, ref)
    w = s["max_wait_alarm"]
    print(f" Releases at ticks {s['first_tick']}..{s['last_release']}; peak queue {s['peak']} alarms; "
          f"{s['idle_ticks']} idle ticks")
    print(f" Still waiting after the last arrival tick ({s['last_arrival']}): {s['waiting_at_last_arrival']} of "
          f"{s['alarms']} ({100 * s['waiting_at_last_arrival'] / s['alarms']:.1f}%)")
    print(f" Wait: mean {s['mean_wait']:.2f} ticks, longest {s['max_wait']} (alarm #{w.alarm_id}, "
          f"priority {w.priority}, arrived at tick {w.tick})")
    by_id = {a.alarm_id: a for a in alarms}
    k = max(args.show, 0)
    shown = ", ".join(f"{t}: #{a} p{by_id[a].priority} t{by_id[a].tick}" for t, a in ref.releases()[:k])
    if k:
        print(f" First {min(k, len(ref.order))} releases (tick: alarm priority arrival): {shown}")
    return 0 if not problems else 3


def _alarms_check(args):
    t0 = time.perf_counter()
    n = valid = same_bucket = same_list = list_runs = alarms_total = 0
    backlog, peak, bad, skipped = [], (0, ""), [], []
    for c in iter_cases(args.data, sheets=D_SHEETS):
        if args.tier and c.tier != args.tier:
            continue
        validate_case(c)
        if not c.usable(MODULE_PARTS["D"]):
            skipped.append(c.case_id)
            continue
        n += 1
        alarms = c.incidents
        alarms_total += len(alarms)
        h, b = dispatch_alarms(c, "binary-heap"), dispatch_alarms(c, "bucket")
        problems = check_dispatch(alarms, h)
        valid += not problems
        bad += [f"{c.case_id}: {p}" for p in problems]
        if (b.order, b.ticks) == (h.order, h.ticks):
            same_bucket += 1
        else:
            bad.append(f"{c.case_id}: bucket order differs from binary-heap")
        if len(alarms) <= LIST_MAX_N:
            list_runs += 1
            ls = dispatch_alarms(c, "list-scan")
            if (ls.order, ls.ticks) == (h.order, h.ticks):
                same_list += 1
            else:
                bad.append(f"{c.case_id}: list-scan order differs from binary-heap")
        s = summary(alarms, h)
        backlog.append(s["waiting_at_last_arrival"] / s["alarms"])
        if s["peak"] > peak[0]:
            peak = (s["peak"], c.case_id)
        if n % 500 == 0:
            print(f" ... {n} cases checked ({time.perf_counter() - t0:.0f} s)")
    print(f"Module D on {'tier ' + args.tier if args.tier else 'all tiers'} ({time.perf_counter() - t0:.0f} s), "
          f"{alarms_total:,} alarms:")
    print(f" binary-heap order valid (urgency, one per tick): {valid}/{n} cases")
    print(f" bucket = binary-heap:                          {same_bucket}/{n} cases")
    print(f" list-scan = binary-heap (n <= {LIST_MAX_N} alarms):     {same_list}/{list_runs} cases")
    if backlog:
        backlog.sort()
        print(f" share still waiting after the last arrival tick: median {100 * backlog[len(backlog) // 2]:.1f}%, "
              f"max {100 * backlog[-1]:.1f}%; largest queue {peak[0]} alarms (case {peak[1]})")
    print(f" {len(skipped)} skipped (incident data unusable)")
    for line in bad[:20]:
        print("  " + line)
    if len(bad) > 20:
        print(f"  ... {len(bad) - 20} more")
    return 0 if not bad else 3


def cmd_campaign(args):
    if args.runs:
        return _campaign_runs(args)
    if not args.case:
        raise InvalidInputError("give --case CASE_ID or --runs")
    c = load(args.data, case_ids=[args.case], sheets=CAMPAIGN_SHEETS).cases[args.case]
    validate_case(c)
    primary, baseline = run_campaign(c, "primary"), run_campaign(c, "baseline")
    print(render_campaign(primary, baseline))
    return 0 if not all_problems(primary, baseline) else 3


def _campaign_runs(args):
    t0 = time.perf_counter()
    ids, labels = resolve_cases(args.data, args.cases)
    print(f"Campaign runs on {len(ids)} cases: {', '.join(ids)}")
    runs = play_cases(args.data, ids)
    for p, b in runs:
        m, mb = p.measures(), b.measures()
        bad = len(all_problems(p, b))
        print(f"  {p.case_id} (tier {p.tier}, scenario {p.scenario}): {m['trips']}/7 trips"
              f"{' (skipped days ' + ', '.join(map(str, m['skipped'])) + ')' if m['skipped'] else ''}, "
              f"route cost {m['route_cost']:,}, cargo DP {m['cargo_value']:,} vs greedy {mb['cargo_value']:,}, "
              f"{m['alarms_answered']:,} alarms; checks: {'OK' if not bad else f'{bad} PROBLEMS'}")
    paths = write_runs(runs, labels, args.out)
    print(f"Wrote {len(paths)} files to {args.out} ({', '.join(os.path.basename(x) for x in paths)})")
    print(f"Total: {count_problems(runs)} problems; {time.perf_counter() - t0:.1f} s")
    return 0 if not count_problems(runs) else 3


def cmd_bench(args):
    if args.list:
        print(describe_plan())
        return 0
    if args.env:
        text = environment_text()
        folder = os.path.dirname(args.out)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(text, end="")
        print(f"written to {args.out}")
        return 0
    if args.fit:
        if not os.path.exists(args.fit):
            raise InvalidInputError(f"results file {args.fit} does not exist")
        try:
            rows = read_rows(args.fit)
        except ValueError as e:
            raise InvalidInputError(str(e))
        table = fit_table(rows, metric=args.metric)
        if not table:
            print(f"{args.fit}: no rows")
            return 0
        print(f"growth fits of {args.metric} ({len(rows)} rows in {args.fit})")
        for ename, alg, _, msg in table:
            print(f"  {ename:12s} {alg:13s} {msg}")
        return 0
    if args.run:
        from .bench.run import run, RunError
        from .bench.pool import PoolError
        print(f"results file: {args.results}  (data: {args.data})")
        t0 = time.perf_counter()
        try:
            rows = run(args.run, args.data, args.results, replace=args.replace, start=args.start,
                       nearmiss=args.nearmiss)
        except (RunError, PoolError) as e:
            raise InvalidInputError(str(e))
        counts = Counter(r.status for r in rows)
        print(f"{len(rows)} rows written to {args.results} in {time.perf_counter() - t0:.0f} s: "
              + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        return 0 if not counts.get("FAIL") else 3
    if args.report:
        if not os.path.exists(args.report):
            raise InvalidInputError(f"results file {args.report} does not exist")
        from .bench.report import make_report
        try:
            rows, written = make_report(args.report, args.plots, args.tables)
        except ValueError as e:
            raise InvalidInputError(str(e))
        print(f"{len(rows)} rows of {args.report}")
        for w in written:
            print(f"  wrote {w}")
        return 0
    raise InvalidInputError("give --list, --env, --fit RESULTS_CSV, --run NAMES or --report RESULTS_CSV")


def build_parser():
    p = argparse.ArgumentParser(prog="python -m src.main", description="LIFELINE relief-command engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="verify checksums, load + validate every case, report issues")
    c.add_argument("--data", default=DEFAULT_DATA)
    c.add_argument("--checksums", help="published SHA-256 file (default: <data>/CHECKSUMS.txt if present)")
    c.add_argument("--log", default=os.path.join("results", "validation_log.txt"))
    c.set_defaults(func=cmd_check)

    s = sub.add_parser("sample", help="list the seed-based sample of a tier")
    s.add_argument("--data", default=DEFAULT_DATA)
    s.add_argument("--tier", required=True, choices=TIERS)
    s.add_argument("--n", type=int, required=True)
    s.add_argument("--seed", type=int, default=GROUP_SEED)
    s.add_argument("--allow-short", action="store_true")
    s.set_defaults(func=cmd_sample)

    r = sub.add_parser("record-version", help="write data/DATASET_VERSION.txt with SHA-256 of every file")
    r.add_argument("--data", default=DEFAULT_DATA)
    r.add_argument("--version", required=True)
    r.add_argument("--out", default=os.path.join("data", "DATASET_VERSION.txt"))
    r.set_defaults(func=cmd_record)

    a = sub.add_parser("load", help="Module A: what to load on the truck (knapsack DP vs greedy baseline)")
    a.add_argument("--data", default=DEFAULT_DATA)
    a.add_argument("--case", help="case_id, e.g. 1-03")
    a.add_argument("--day", type=int, choices=sorted(CAMPAIGN_DAY_MULTIPLIERS),
                   help="apply the campaign values of this day (2 tools x2, 3 food x2, 5 medicine x3)")
    a.add_argument("--claims", action="store_true", help="compare the DP with cargo_opt on every tier-S case")
    a.set_defaults(func=cmd_load)

    e = sub.add_parser("radio", help="Module E: phrase search, report comparison, compact transmission")
    e.add_argument("--data", default=DEFAULT_DATA)
    e.add_argument("--case", help="case_id, e.g. 1-49")
    e.add_argument("--show", type=int, default=10, help="how many positions / edits to print (default 10)")
    e.add_argument("--check", action="store_true",
                   help="check every case: phrase counts, distance <= edit_bound, valid Huffman code")
    e.add_argument("--tier", choices=TIERS, help="with --check: only this tier")
    e.set_defaults(func=cmd_radio)

    b = sub.add_parser("route", help="Module B: reachability, cheapest route (Dijkstra vs Bellman-Ford), fewest roads (BFS)")
    b.add_argument("--data", default=DEFAULT_DATA)
    b.add_argument("--case", help="case_id, e.g. 3-48")
    b.add_argument("--day", type=int, choices=sorted(CAMPAIGN_DAY_TARGET),
                   help="campaign day: its closures, storm minutes (2), doubled penalties (4) and destination")
    b.add_argument("--target", type=int, help="destination loc_id (default: the three targets, or the day's one)")
    b.add_argument("--show", type=int, default=10, help="how many blocked roads to print (default 10)")
    b.add_argument("--check", action="store_true",
                   help="check every case: Dijkstra certificate, valid routes, Bellman-Ford agreement (V <= 200)")
    b.add_argument("--tier", choices=TIERS, help="with --check: only this tier")
    b.set_defaults(func=cmd_route)

    q = sub.add_parser("alarms", help="Module D: emergency queue (binary heap vs list scan, bucket queue extra)")
    q.add_argument("--data", default=DEFAULT_DATA)
    q.add_argument("--case", help="case_id, e.g. 1-43")
    q.add_argument("--day", type=int, choices=range(1, 8), metavar="1..7",
                   help="campaign day: Days 2 and 5 add a priority-9 / priority-10 alarm at tick 0")
    q.add_argument("--show", type=int, default=10, help="how many releases to print (default 10)")
    q.add_argument("--check", action="store_true",
                   help="every case: valid order, heap = buckets, heap = list scan (n <= 1000)")
    q.add_argument("--tier", choices=TIERS, help="with --check: only this tier")
    q.set_defaults(func=cmd_alarms)

    g = sub.add_parser("campaign", help="seven-day campaign: modules A, B, D, E on the calendar, primary vs baseline")
    g.add_argument("--data", default=DEFAULT_DATA)
    g.add_argument("--case", help="case_id, e.g. 3-48: print the seven days of this case")
    g.add_argument("--runs", action="store_true",
                   help="play the campaign cases and write <case>.txt + summary.md to --out")
    g.add_argument("--cases", nargs="+", metavar="ID",
                   help=f"with --runs: these case_ids ({LANDSLIDE!r} = first tier-S landslide case with a "
                        "trip cut off); default: 1-23 1-43 3-48 6-47 landslide")
    g.add_argument("--out", default=os.path.join("results", "campaign"), help="with --runs: output folder")
    g.set_defaults(func=cmd_campaign)

    h = sub.add_parser("bench", help="benchmark harness: plan, environment record, experiment runs, plots, fits")
    h.add_argument("--list", action="store_true", help="print the experiment plan (runs nothing)")
    h.add_argument("--env", action="store_true", help="write the hardware/software record")
    h.add_argument("--out", default=os.path.join("results", "environment.txt"), help="with --env: output file")
    h.add_argument("--fit", metavar="RESULTS_CSV", help="least-squares growth fits of a results file")
    h.add_argument("--metric", default="time_s", choices=("time_s", "ops", "mem_bytes"),
                   help="with --fit: which column to fit (default time_s)")
    h.add_argument("--run", nargs="+", metavar="NAME", help="run experiments (names from --list, or all)")
    h.add_argument("--data", default=DEFAULT_DATA, help="with --run: master folder (default data/master)")
    h.add_argument("--results", default=os.path.join("results", "results.csv"),
                   help="with --run: results file to append to (default results/results.csv)")
    h.add_argument("--replace", action="store_true",
                   help="with --run: remove the old rows of these experiments first")
    h.add_argument("--start", default=POOL_START, help=f"with --run: first pooled case (default {POOL_START})")
    h.add_argument("--nearmiss", default=NEARMISS_CASE,
                   help=f"with --run: trap-49 case for E1-nearmiss and E2-rec (default {NEARMISS_CASE})")
    h.add_argument("--report", metavar="RESULTS_CSV", help="write plots and tables of a results file")
    h.add_argument("--plots", default=os.path.join("results", "plots"), help="with --report: plot folder")
    h.add_argument("--tables", default=os.path.join("results", "tables.md"), help="with --report: tables file")
    h.set_defaults(func=cmd_bench)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (DataError, SampleError, InvalidInputError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
