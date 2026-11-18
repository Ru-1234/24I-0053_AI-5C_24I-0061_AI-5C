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
| `src/modules/radio.py` | Module E (radio logs): KMP phrase search, edit-distance DP with edit script, Huffman code; baselines naive search, plain recursion, fixed 6-bit code |
| `src/main.py` | Command line: `check`, `sample`, `record-version`, `load`, `radio` |
| `tests/` | Unit and integration tests, plus our Iteration 1 one-case workbooks in `tests/data/` |
| `tests/reference/` | Trusted reference methods used only by the tests (exhaustive search for Module A; `str.find`, memoised recursion and a heapq Huffman cost for Module E) |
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
python -m src.main radio --case 1-49        # Module E on one case: matches, edit script, codes, op counts
python -m src.main radio --check --tier S   # every tier-S case: published counts, edit_bound, valid code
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

117 tests. Tests that need the master dataset are skipped when `data/master/` is absent.

| Folder | Contents |
|---|---|
| `tests/unit/` | Loader, checksum, sample and validation-layer tests on a small hand-checked fixture (`tests/fixtures.py`). Also tests for the master-release format: extra columns, streaming, several report pairs, waves numbered from 0. Module A: DP against exhaustive search on 400 random small inputs (seed 10), capacity invariant, tie rule, exact ratio order, greedy trap, empty / zero-capacity / nothing-fits cases, invalid input, values of the day. Module E: overlapping matches, failure function against its definition, KMP and naive search against `str.find` on 450 random texts (seed 10), the 2n comparison bound of KMP and the n·m cost of naive search on a near-miss text; edit-distance DP against memoised recursion and plain recursion on 340 random pairs, the edit script turns a into b with exactly `distance` edits, traceback tie rule, recursion DNF; Huffman cost equal to the heapq reference on 200 random logs, prefix-free check, decode(encode(log)) = log, tie rule, single-symbol log, fixed 6-bit code; invalid input. |
| `tests/integration/` | The command line end-to-end. Every workbook in `tests/data/` (tier S, tier M, traps 48 and 49) must load with zero issues. When `data/master/` is present, the full master check must give `CHECKSUM OK` and 0 issues; the Module A DP must equal `cargo_opt` on every tier-S case; on every trap-47 case the DP must be valid and never worse than greedy; both algorithms must respect the capacity on the seed-10 samples. Module E: the `radio` command on the fixture (one case, `--check`, a wrong count and an edit_bound below the distance are reported with exit code 3). With the master: KMP finds exactly the published count of every phrase on every tier-S case and every trap-49 case, with at most 2n comparisons per phrase; on the seed-10 samples KMP = naive = `str.find`; the edit distance is ≤ `edit_bound` with a valid script on every tier-S and tier-M case and on the L/X samples; the Huffman code is valid and optimal on tier S and the samples; on the trap-49 samples at least four phrases are near misses at half of all start positions. |
| `tests/reference/` | `brute_force.py`: exhaustive search over all subsets (n ≤ 20), the reference for Module A. `radio_reference.py`: all overlapping matches with `str.find`, edit distance by memoised recursion, minimum code length by Huffman merges on `heapq`; the references for Module E. Both are kept outside `src/`. |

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

## 7. Module E — radio logs

**Problems.** The radio data of a case is a log of n symbols over the 38-symbol alphabet (A–Z, 0–9, `_`, `-`), six phrases of lengths 2, 4, 8, 12, 20 and 40 with their published counts, and two garbled reports a and b.
1. **Phrase search.** Every start position i with log[i : i+m] = phrase, overlaps included (positions are 0-based).
2. **Report comparison.** The minimum number of insertions, deletions and replacements that turn a into b (edit distance), with an edit script.
3. **Compact transmission.** A prefix-free binary code for the log's symbols with minimum total length Σ frequency × codeword length.

| | Algorithm | Time | Extra memory |
|---|---|---|---|
| Primary | **KMP**: failure function, then one left-to-right scan; after a full match it continues from `fail[m-1]`, so overlapping matches are found. At most 2n comparisons in the scan, 2m in the table. | O(n + m) | O(m) |
| Baseline | **Naive search**: try every start, compare until a mismatch. | O(n·m) worst case | O(1) |
| Primary | **Edit-distance DP** over prefixes, `D[i][j] = min(D[i-1][j-1] + [a_i ≠ b_j], D[i-1][j] + 1, D[i][j-1] + 1)`; the whole table is kept (one array of unsigned ints per row) and a traceback from (\|a\|, \|b\|) gives the script. | O(\|a\|·\|b\|) | O(\|a\|·\|b\|) |
| Baseline | **Plain recursion** on the same recurrence, no memo, distance only. It stops with a DNF note after 2,000,000 calls (or if \|a\| + \|b\| > 900). | exponential | O(\|a\| + \|b\|) stack |
| Primary | **Huffman code**, built with the two-queue method: sorted leaves in one queue, merged nodes (created in ascending weight) in the other. | O(n) counting + O(k log k), k ≤ 38 | O(k) |
| Baseline | **Fixed code**: 6 bits per symbol (the position of the symbol in the alphabet). | O(n) | O(1) |

- **Edit script.** Each edit names a position in the original report a: `replace a[i] X->Y`, `delete a[i] X`, `insert Y before a[i]`. `apply_script(a, script)` rebuilds b; `check_script` confirms that it gives b, that it has exactly `distance` edits and that no replace keeps the same symbol.
- **Tie rules.** Traceback: diagonal move (keep or replace) first, then delete, then insert. Huffman: leaves ordered by (frequency, position in the alphabet `A…Z0…9_-`); a leaf is taken before a merged node of equal weight; the first node taken in a merge gets bit 0.
- **Single-symbol log.** It gets the codeword `0`, one bit per symbol (an empty codeword cannot be decoded).
- **Invariant checks.** `check_code` confirms that every symbol has a codeword, the code is prefix-free, the total is right and at most 6n bits, and decoding the encoding gives the log back. The `radio` command runs `check_script` and `check_code` on every output.
- **Checks against the data.** The published count of a phrase is its number of overlapping occurrences, and `edit_bound` lies between the true edit distance and \|a\| + \|b\| (both are rules of the Iteration 1 validator). `radio --check` reports any case where the KMP count differs from the published count or the distance exceeds `edit_bound` as a possible data defect (exit code 3).
- **Trap 49 (near miss).** The log is at least 90% one repeated block of ≤ 8 symbols, and at least four phrases match except for their last symbol at half of all start positions. The naive search then pays about m comparisons at those starts, Θ(n·m) in total, while KMP stays within 2n.
- **Invalid input.** An empty phrase, an empty log for the code, a symbol outside the alphabet or a non-string raise `InvalidInputError`. A phrase longer than the log gives no matches with a note. `search_phrases`, `compare_reports` and `compress_log` call `require(case, "E")` first.

**Operation counts** (string-processing family, preprocessing separate):
- KMP: `comparisons` = symbol comparisons in the scan; `table_comparisons` = symbol comparisons while building the failure function (preprocessing).
- Naive search: `comparisons` = symbol comparisons.
- Edit-distance DP: `cells` = table cells filled (\|a\|·\|b\|); `trace_steps` = traceback moves. Recursion: `calls`.
- Huffman: `comparisons` = weight comparisons when choosing the next node, `merges` = internal nodes built, `symbols` = log symbols counted. Fixed code: `symbols`.

## 8. Architecture

```
master CSVs ──> src/loader ──> src/validation ──> src/modules
               (typed Case)    (Issues, require)   (A: inventory, E: radio)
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

## 9. Changes since the proposal

Master dataset used: **master_release_v1** (SHA-256 of every file in `data/DATASET_VERSION.txt`).

| Date | Change | Reason |
|---|---|---|
| 2026-11-16 | Campaign wave *i* = the *i*-th wave in ascending `wave_no` order (i mod number of waves). | The statement indexes waves from 0. In the release some groups number waves from 0 and others from 1, so the position in sorted order is used, not the number. |
| 2026-11-16 | If a case has several report pairs, Module E uses the first pair in file order; all pairs are kept in `case.extra["report_pairs"]`. | Group 46's cases have 3–6 pairs each and were accepted by the course staff. |

## 10. Known limitations

- The validation layer checks what our algorithms assume. It does not re-check the Iteration 1 generation rules (signatures, variety, trap strength); the Iteration 1 validator in `validator/` does that.
- `iter_cases` needs every table grouped in the order of `cases.csv` (true for master_release_v1). If a table were not grouped that way, it stops with an error, and `load()` should be used instead.
- Module A's DP needs time and memory proportional to n·W. That is small for the master cases (W is a truck capacity), but it is pseudo-polynomial: a capacity in the millions would make it slow, and the greedy baseline would then be the only fast choice.
- Module E's edit-distance DP keeps the whole table for the traceback: about 4 MB for two 1,000-symbol reports. Much longer reports would need Hirschberg's linear-space method.
- The plain-recursion baseline finishes only on very short reports (two 8-symbol reports take about 400,000 calls; at 9 + 9 symbols it exceeds the 2,000,000-call budget), so on master reports it stops with DNF.
