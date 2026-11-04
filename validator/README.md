# LIFELINE validator (Iteration 1)

Recomputes every rule of Section 4 (V1 to V8) from the raw cells of `cases.xlsx`. It does not import the
generator and does not trust any derived field (tour length, pattern counts, edit bound, claims, ...).
Claims on tier S are re-derived with different code from the generator (dictionary knapsack, time-indexed
interval DP, memoised drum cut, brute-force permutations, bitmask subset search).

## Check a workbook

```
python validator/validate.py cases.xlsx
```

Prints `PASS` or the broken rules for every case, then a summary. Exit code 0 only if everything passes.
The group seed is taken from the case ids; override with `--seed 10`.

## Tests: valid cases that are broken on purpose

```
python validator/make_broken.py cases.xlsx                       # rebuilds validator/tests/
python validator/run_all.py cases.xlsx validation_report.txt     # runs everything, writes the report
```

`validator/tests/` holds six valid one-case workbooks (`valid_10-03.xlsx` tier S, `valid_10-26.xlsx` tier M, and
the four trap cases `valid_10-46` to `valid_10-49`) and 44 broken copies (21 breaks of case 10-03, 18 of case 10-26,
and 5 breaks of the trap cases that trigger V6 and V8), named `broken_<case>_<what>.xlsx`.
`tests/manifest.txt` lists the rule each break must trigger. Test files hold a single case, so they are checked
with `--allow-partial`, which skips only the "50 cases" count and the cross-case variety rules.

## Rule coverage

| Rule | Where |
|---|---|
| V1 | `load()` (sheets, headers, types, formulas, merged cells, ASCII, sort order), start of `check_case` (ids, tier, scenario) |
| V2 | ranges for every size and value (`RANGES`, trap overrides in `ranges_for`) |
| V3 | consecutive ids, existing references, distinct targets, no repeated road |
| V4 | connectivity before closures, wave disjointness and size limit |
| V5 | log parts and alphabet, pattern counts, `edit_bound`, tier-S claims |
| V6 | planted tour and its length, cover, safety assignment, ration selection |
| V7 | `s_signature` (case studies 1 to 6) and the four variety rules in `validate()` |
| V8 | `s_trap` (cases 46 to 49) |
