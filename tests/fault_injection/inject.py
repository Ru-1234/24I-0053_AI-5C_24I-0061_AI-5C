"""Show that the ordinary test suite FAILS when a fault is injected (statement 7.2).

  python -m tests.fault_injection.inject --list
  python -m tests.fault_injection.inject --fault A-loop-bound [--full]
  python -m tests.fault_injection.inject --all [--full]

For each fault: copy src/ and tests/ into a temporary folder, change the one line in the copy,
run the fault's unit-test module there (with --full: the whole suite, master tests included if
data/master exists), and report whether the suite failed. The repository itself is never changed.
Exit code 0 = every fault was detected, 1 = at least one fault went unnoticed.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

from tests.fault_injection.faults import FAULTS, BY_NAME, ROOT, faulty_source


def _copy_tree(dst):
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for d in ("src", "tests"):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(dst, d), ignore=ignore)
    master = os.path.join(ROOT, "data", "master")
    if os.path.isdir(master):          # link the master instead of copying 342 MB
        os.makedirs(os.path.join(dst, "data"), exist_ok=True)
        try:
            os.symlink(master, os.path.join(dst, "data", "master"), target_is_directory=True)
        except (OSError, NotImplementedError):
            pass                       # Windows without symlink rights: master tests are skipped


def run_fault(fault, full=False):
    """Returns (detected, summary line, last lines of the test output)."""
    with tempfile.TemporaryDirectory() as tmp:
        _copy_tree(tmp)
        rel = os.path.relpath(fault.path, ROOT)
        with open(os.path.join(tmp, rel), "w", encoding="utf-8") as f:
            f.write(faulty_source(fault))
        if full:
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."]
        else:
            cmd = [sys.executable, "-m", "unittest", *fault.unit_tests]
        p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    tail = [ln for ln in out if ln.startswith(("FAIL:", "ERROR:", "Ran ", "FAILED", "OK"))]
    m = re.search(r"FAILED \((.*)\)", p.stdout + p.stderr)
    detected = p.returncode != 0
    line = (f"DETECTED: the suite fails ({m.group(1) if m else 'non-zero exit'})" if detected
            else "NOT DETECTED: the suite still passes")
    return detected, line, tail


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m tests.fault_injection.inject")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true", help="list the faults")
    g.add_argument("--fault", choices=sorted(BY_NAME), help="inject one fault")
    g.add_argument("--all", action="store_true", help="inject every fault, one at a time")
    ap.add_argument("--full", action="store_true", help="run the whole suite, not only the module's unit tests")
    args = ap.parse_args(argv)
    if args.list:
        for f in FAULTS:
            print(f"{f.name}\n  file   : {os.path.relpath(f.path, ROOT)}\n  before : {f.original}\n"
                  f"  after  : {f.mutant}\n  meaning: {f.what}\n")
        return 0
    chosen = FAULTS if args.all else (BY_NAME[args.fault],)
    missed = 0
    for f in chosen:
        print(f"=== {f.name}: {os.path.relpath(f.path, ROOT)}")
        print(f"    before: {f.original}")
        print(f"    after : {f.mutant}")
        print(f"    tests : {'whole suite' if args.full else ', '.join(f.unit_tests)}")
        detected, line, tail = run_fault(f, args.full)
        for ln in tail[:12]:
            print("    | " + ln)
        if len(tail) > 12:
            print(f"    | ... {len(tail) - 12} more lines")
        print("    " + line + "\n")
        missed += not detected
    print(f"{len(chosen) - missed}/{len(chosen)} injected faults detected")
    return 0 if not missed else 1


if __name__ == "__main__":
    sys.exit(main())
