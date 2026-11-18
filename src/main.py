"""LIFELINE command line.

  python -m src.main check  [--data data/master] [--checksums data/master/CHECKSUMS.txt] [--log results/validation_log.txt]
  python -m src.main sample --tier M --n 5 [--data data/master] [--seed 10]
  python -m src.main record-version --version master_release_v1 [--data data/master] [--out data/DATASET_VERSION.txt]
  python -m src.main load --case 1-03 [--day 1..6] [--data data/master]      Module A on one case
  python -m src.main load --claims [--data data/master]                      Module A vs tier-S cargo_opt claims
  python -m src.main radio --case 1-49 [--show 10] [--data data/master]    Module E on one case
  python -m src.main radio --check [--tier S] [--data data/master]           Module E vs published counts, edit_bound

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
