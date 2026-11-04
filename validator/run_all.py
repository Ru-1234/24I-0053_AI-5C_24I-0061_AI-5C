#!/usr/bin/env python3
"""Run the validator on cases.xlsx and on every test workbook; write validation_report.txt.

    python validator/run_all.py cases.xlsx validation_report.txt
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATE = os.path.join(HERE, "validate.py")
TESTS = os.path.join(HERE, "tests")


def run(path, partial):
    cmd = [sys.executable, VALIDATE, path] + (["--allow-partial"] if partial else [])
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout.strip()


def main():
    xlsx, report = sys.argv[1], sys.argv[2]
    out, ok = ["LIFELINE validation report", "Validator: validator/validate.py (rules V1-V8 of Section 4)", ""], True

    out.append("=" * 78)
    out.append("1. cases.xlsx - full validation, 50 cases")
    out.append("=" * 78)
    rc, txt = run(xlsx, False)
    out.append(txt)
    n_pass = sum(1 for line in txt.splitlines()
                 if line.endswith(" PASS") and re.match(r"^\d+-\d\d PASS$", line))
    all_pass = rc == 0 and n_pass == 50
    out.append(f"RESULT: {'PASS for all 50 cases' if all_pass else 'NOT ALL CASES PASS'}")
    ok &= all_pass
    out.append("")

    manifest = [l.split("|") for l in open(os.path.join(TESTS, "manifest.txt")).read().splitlines() if l]
    valid = [m for m in manifest if m[1] == "VALID"]
    broken = [m for m in manifest if m[1] != "VALID"]

    out.append("=" * 78)
    out.append("2. valid test cases (validator/tests/) - must PASS")
    out.append("=" * 78)
    for fn, _, desc in valid:
        rc, txt = run(os.path.join(TESTS, fn), True)
        good = rc == 0
        ok &= good
        out.append(f"{fn}: {'PASS' if good else 'UNEXPECTED FAILURE'}  ({desc})")
        if not good:
            out.append(txt)
    out.append("")

    out.append("=" * 78)
    out.append(f"3. broken copies - every one must be REJECTED ({len(broken)} copies)")
    out.append("=" * 78)
    rejected = 0
    for fn, rule, desc in broken:
        rc, txt = run(os.path.join(TESTS, fn), True)
        hit = f"[{rule}]" in txt
        good = rc != 0 and hit
        rejected += good
        ok &= good
        out.append(f"{fn}")
        out.append(f"    broken : {desc}")
        out.append(f"    expect : rule {rule}")
        out.append(f"    result : {'REJECTED' if good else 'NOT REJECTED AS EXPECTED'}")
        for line in txt.splitlines():
            if line.startswith("    ["):
                out.append("  " + line)
    out.append("")
    per_case = {}
    for fn, _, _ in broken:
        per_case[fn.split("_")[1]] = per_case.get(fn.split("_")[1], 0) + 1
    out.append(f"SUMMARY: {rejected}/{len(broken)} broken copies rejected "
               f"({', '.join(f'case {c}: {n} breaks' for c, n in per_case.items())})")
    out.append(f"OVERALL: {'OK' if ok else 'PROBLEMS FOUND'}")
    with open(report, "w") as fh:
        fh.write("\n".join(out) + "\n")
    print("\n".join(out[-3:]))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
