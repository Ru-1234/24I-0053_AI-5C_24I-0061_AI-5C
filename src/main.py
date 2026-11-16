"""LIFELINE command line.

  python -m src.main check  [--data data/master] [--checksums data/master/CHECKSUMS.txt] [--log results/validation_log.txt]
  python -m src.main sample --tier M --n 5 [--data data/master] [--seed 10]
  python -m src.main record-version --version master_release_v1 [--data data/master] [--out data/DATASET_VERSION.txt]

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
