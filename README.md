# LIFELINE — Algorithmic Relief-Command Engine (Iteration 2)

Group 10 · Section AI-5C · Maham Anjum (24I-0053), Romaisa (24I-0061)
Repository: https://github.com/Ru-1234/24I-0053_AI-5C_24I-0061_AI-5C

## 1. What is in the repository

| Path | Contents |
|---|---|
| `generator/`, `validator/`, `cases.xlsx`, `approach.md`, `validation_report.txt`, PDFs | Iteration 1 deliverables (data generator, validator, 50-case dataset, proposal) |
| `src/loader/` | Reads the master dataset into typed case objects |
| `src/validation/` | Checks the data contract the algorithms rely on |
| `src/modules/inventory.py` | Module A (relief inventory): knapsack DP and the greedy-by-ratio baseline |
| `src/main.py` | Command line: `check`, `sample`, `record-version`, `load` |
| `tests/` | Unit and integration tests, plus our Iteration 1 one-case workbooks in `tests/data/` |
| `tests/reference/` | Trusted reference methods used only by the tests (exhaustive search for Module A) |
| `data/` | Master dataset version record and checksums (the CSV files themselves are not committed) |
| `report/drafts/` | Draft sections of the final report |
| `prediction_log.md` | Prediction log for the experiments |

## 2. Setup

- Python 3.9 or newer. The engine uses only the standard library.
- `openpyxl` is needed only to read `.xlsx` files (`pip install openpyxl`). The master dataset is CSV, so it needs nothing extra.

## 3. Data

Iteration 2 uses only the **master dataset, release `master_release_v1`** (2026-11-12): 75 groups, 3,622 cases (tier S 1,429, M 1,461, L 440, X 292).

The release has one CSV file per table (342 MB in total) plus `CHECKSUMS.txt` (SHA-256 of every file). The CSV files are **not** in the repository. GitHub rejects files over 100 MB, and the dataset is shared by the course anyway.

To reproduce:
1. Unzip the release into `data/master/`, so that `data/master/cases.csv` and `data/master/CHECKSUMS.txt` exist. The CSVs are git-ignored; `CHECKSUMS.txt` and the release `README.md` are committed.
2. Run `python -m src.main check`.

`data/DATASET_VERSION.txt` records the version used and the SHA-256 of every file. It is written by:

```
python -m src.main record-version --version master_release_v1
```

**Observed in the release**
- Every table has two extra columns, `group_no` and `orig_case_id`. They are ignored.
- Every table is grouped by `case_id` in the order of `cases.csv`.
- Some groups number closure waves from 0, others from 1.
- Group 46 gives 3–6 report pairs per case instead of one.

Our validation layer finds **0 issues in all 3,622 cases**. Every case is usable by modules A, B, D and E.

## 4. Run

```
python -m src.main check                    # SHA-256 check + validate all 3,622 cases (about 25 s, 35 MB memory)
python -m src.main sample --tier M --n 5    # the seed-10 sample of a tier
python -m src.main load --case 1-03         # Module A on one case: DP load, greedy load, gap, op counts
python -m src.main load --case 6-47 --day 5 # the same with the campaign values of day 5 (medicine x3)
python -m src.main load --claims            # DP against cargo_opt on every tier-S case
```

- `check` streams the dataset one case at a time and writes the full issue list to `results/validation_log.txt`.
- `sample` lists the seed-10 sample: positions 3, 10, 17, … of the tier, in master order (Section 4.3 of the project statement).
- The default `--data` is `data/master`. Both commands also accept an `.xlsx` workbook as `--data`.

**Seed-10 samples (first five of each tier, master_release_v1)**

| Tier | case_ids |
|---|---|
| S | 1-03, 1-10, 1-17, 2-04, 2-11 |
| M | 1-23, 1-30, 1-37, 2-24, 2-31 |
| L | 1-43, 2-44, 3-45, 6-40, 7-41 |
| X | 1-49, 3-48, 6-47, 8-46, 9-49 (one of each trap type) |

**Using the loader in code**

```python
from src.loader import load, load_index, sample_ids
from src.validation import require

index = load_index("data/master")                    # cases sheet only: master order and tiers
ids = sample_ids(index, "M", 5)                      # seed 10 -> positions 3, 10, 17, ...
ds = load("data/master", case_ids=ids)               # only these cases, in memory
case = require(ds.cases[ids[0]], "A")                # raises InvalidInputError if unusable
case.crates, case.capacity, case.claims              # typed data for the module
```

`load()` reads the sheets our modules need: crates, network, radio, incidents and claims. It skips `windows` and the Module G/H/I sheets unless they are passed in `sheets=`.

## 5. Tests

```
python -m unittest discover -s tests -t .
```

79 tests. Tests that need the master dataset are skipped when `data/master/` is absent.

| Folder | Contents |
|---|---|
| `tests/unit/` | Loader, checksum, sample and validation-layer tests on a small hand-checked fixture (`tests/fixtures.py`). Also tests for the master-release format: extra columns, streaming, several report pairs, waves numbered from 0. Module A: DP against exhaustive search on 400 random small inputs (seed 10), capacity invariant, tie rule, exact ratio order, greedy trap, empty / zero-capacity / nothing-fits cases, invalid input, values of the day. |
| `tests/integration/` | The command line end-to-end. Every workbook in `tests/data/` (tier S, tier M, traps 48 and 49) must load with zero issues. When `data/master/` is present, the full master check must give `CHECKSUM OK` and 0 issues; the Module A DP must equal `cargo_opt` on every tier-S case; on every trap-47 case the DP must be valid and never worse than greedy; both algorithms must respect the capacity on the seed-10 samples. |
| `tests/reference/` | Exhaustive search over all subsets (n ≤ 20), the trusted reference for Module A. It is kept outside `src/`. |

## 6. Module A — relief inventory

**Problem.** Input: n crates with integer weight wᵢ ≥ 1 and value vᵢ ≥ 0 (the values of the day), and the truck capacity W. Output: a set of crates with total weight ≤ W and maximum total value (0/1 knapsack).

| | Algorithm | Time | Extra memory |
|---|---|---|---|
| Primary | Dynamic programming over capacities: one row `best[0..W]`, updated from W down to wᵢ so each crate is used once. A bit table (`n` Python integers of W + 1 bits) records which crate improved which capacity, and a traceback from W rebuilds the load. | O(n·W) | O(W) words + n·(W+1) bits |
| Baseline | Greedy: merge sort by ratio vᵢ/wᵢ descending (exact, by cross-multiplication; ties by crate_id), then load every crate that still fits. | O(n log n) | O(n) |

- **Tie rule (DP).** A crate replaces the current best only if it is strictly better, so among several optimal loads the DP keeps the one built from earlier crates. Output crate ids are sorted ascending.
- **Values of the day.** `floor(base value × multiplier)` by category: day 2 tools ×2, day 3 food ×2, day 5 medicine ×3 (`CAMPAIGN_DAY_MULTIPLIERS`). Multipliers must be integers or `Fraction`s; floats are rejected.
- **Invalid or infeasible input.** A negative or non-integer capacity, a weight below 1, a negative value, duplicate crate ids or a values list of the wrong length raise `InvalidInputError`. Capacity 0, no crates, or no crate that fits return an empty load with a note, never a crash. `plan_load(case)` calls `require(case, "A")` first.
- **Invariant check.** `check_load` confirms that every loaded id exists once, the totals are right and the weight is ≤ W. The `load` command runs it on every output.

**Operation counts** (Selection and tabulation family, preprocessing separate):
- DP: `cells` = table cells computed (one per crate and capacity evaluated); `items` = crates examined.
- Greedy: `comparisons` and `moves` (placements) in the merge sort, counted as preprocessing; `items` = crates examined in the selection scan.

## 7. Architecture

```
master CSVs ──> src/loader ──> src/validation ──> src/modules
               (typed Case)    (Issues, require)   (A: inventory)
```

**Loader** (`src/loader/`). It has three entry points:
- `load_index(path)` reads the cases sheet only (master order, tiers), for picking samples.
- `load(path, case_ids=[...])` loads only the requested cases into memory.
- `iter_cases(path)` streams every case one at a time with constant memory, for the full check.

The loader turns every row into typed records (`Crate`, `Location`, `Road`, `Alarm`, …). It sorts rows by their id, joins the radio log parts in order, and keeps waves in ascending `wave_no` order. It never crashes on a bad cell: the problem is recorded as an `Issue` on that case.

**Validation layer** (`src/validation/`). It checks the contract the algorithms rely on:
- consecutive ids and references between sheets
- value ranges (e.g. minutes ≥ 1 so Dijkstra is correct, priority 1–10)
- the 38-symbol alphabet
- disjoint waves numbered from 0 or 1
- a network that is connected before closures (checked with an iterative search, because a recursive one can nest as deep as the number of locations, up to about 3,000)

Issues are tagged by data part (`crates`, `network`, `incidents`, `radio`), so a bad radio log blocks only Module E. A module calls `require(case, "A")` before it runs. This raises `InvalidInputError` with a readable message instead of returning a wrong answer.

## 8. Changes since the proposal

Master dataset used: **master_release_v1** (SHA-256 of every file in `data/DATASET_VERSION.txt`).

| Date | Change | Reason |
|---|---|---|
| 2026-11-16 | Campaign wave *i* = the *i*-th wave in ascending `wave_no` order (i mod number of waves). | The statement indexes waves from 0. In the release some groups number waves from 0 and others from 1, so the position in sorted order is used, not the number. |
| 2026-11-16 | If a case has several report pairs, Module E uses the first pair in file order; all pairs are kept in `case.extra["report_pairs"]`. | Group 46's cases have 3–6 pairs each and were accepted by the course staff. |

## 9. Known limitations

- The validation layer checks what our algorithms assume. It does not re-check the Iteration 1 generation rules (signatures, variety, trap strength); the Iteration 1 validator in `validator/` does that.
- `iter_cases` needs every table grouped in the order of `cases.csv` (true for master_release_v1). If a table were not grouped that way, it stops with an error, and `load()` should be used instead.
- Module A's DP needs time and memory proportional to n·W. That is small for the master cases (W is a truck capacity), but it is pseudo-polynomial: a capacity in the millions would make it slow, and the greedy baseline would then be the only fast choice.
