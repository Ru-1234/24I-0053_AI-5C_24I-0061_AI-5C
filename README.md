# LIFELINE — Algorithmic Relief-Command Engine (Iteration 2)

Group 10 · Section AI-5C · Maham Anjum (24I-0053), Romaisa (24I-0061)
Repository: https://github.com/Ru-1234/24I-0053_AI-5C_24I-0061_AI-5C

## 1. What is in the repository

| Path | Contents |
|---|---|
| `generator/`, `validator/`, `cases.xlsx`, `approach.md`, `validation_report.txt`, approach-note PDF | Iteration 1 deliverables (data generator, validator, 50-case dataset, approach note) |
| `src/loader/` | Reads the master dataset into typed case objects |
| `src/validation/` | Checks the data contract the algorithms rely on |
| `src/modules/inventory.py` | Module A (relief inventory): knapsack DP and the greedy-by-ratio baseline |
| `src/modules/routes.py` | Module B (route planning): Dijkstra on our own binary heap, BFS reachability and fewest-roads route; baseline Bellman-Ford |
| `src/modules/alarms.py` | Module D (emergency queue): release order with our own binary heap; baseline list scan; extra bucket queue (one FIFO per priority) |
| `src/modules/radio.py` | Module E (radio logs): KMP phrase search, edit-distance DP with edit script, Huffman code; baselines naive search, plain recursion, fixed 6-bit code |
| `src/campaign/` | Seven-day campaign coordinator: modules A, B, D and E on the calendar of one case, primary and baseline runs, readable day-by-day output and a summary of several cases |
| `src/bench/` | Benchmark harness: timer (warm-up, median of 5, IQR), operation counts, memory, `results.csv` writer, pooling, synthetic maps, growth fits, the experiment plan, the experiment runners (`run.py`) and the plots and tables (`report.py`) |
| `src/main.py` | Command line: `check`, `sample`, `record-version`, `load`, `route`, `alarms`, `radio`, `campaign`, `bench` |
| `tests/` | Unit and integration tests, plus our Iteration 1 one-case workbooks in `tests/data/` |
| `tests/reference/` | Trusted reference methods used only by the tests (exhaustive search for Module A; Floyd–Warshall for Module B; a tick-by-tick `heapq` simulation for Module D; `str.find`, memoised recursion and a heapq Huffman cost for Module E) |
| `tests/fault_injection/` | Fault-injection tests: four deliberate bugs (Module A loop bound, Module D tie rule reversed, Module B penalty on the source, Module E KMP failure function) and the checks that catch them |
| `data/` | Master dataset version record and checksums (the CSV files themselves are not committed) |
| `results/` | `environment.txt` (machine and method), `results.csv` (every experiment run), `plots/` (one figure per experiment), `tables.md` (comparison and growth-fit tables), `campaign/` (the campaign runs: one file per case and `summary.md`) |
| `report.pdf` | The final project report (title page and abstract, data, design, testing, experiments, campaign, screenshots, recommendation, limitations, work division, references) |
| `report/` | `report.docx` (editable source of `report.pdf`), `make_figures.py` and `figures/` (the figures of the report, drawn from `results/results.csv`), `drafts/` (the section drafts the report was assembled from) |
| `proposal/proposal.pdf` | The two-page algorithm-selection report of Iteration 1, as submitted (candidates for all nine modules A–I; the group built A, B, D and E, see Section 13) |
| `prediction_log.md` | Prediction log for the experiments (entries P1–P10, written before any run) |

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
python -m src.main route --case 3-48        # Module B on one case: reachable set, cheapest and fewest-roads routes, op counts
python -m src.main route --case 1-04 --day 6  # the same on campaign day 6 (all waves closed; the destination may be cut off)
python -m src.main route --check --tier S   # every tier-S case: Dijkstra certificate, valid routes, Bellman-Ford agreement
python -m src.main alarms --case 1-43        # Module D on one case: release order of all three queues, op counts, waits, backlog
python -m src.main alarms --case 1-43 --day 5  # the same on campaign day 5 (one priority-10 alarm added at tick 0)
python -m src.main alarms --check --tier S  # every tier-S case: valid order, heap = buckets = list scan
python -m src.main radio --case 1-49        # Module E on one case: matches, edit script, codes, op counts
python -m src.main radio --check --tier S   # every tier-S case: published counts, edit_bound, valid code
python -m src.main campaign --case 3-48     # seven-day campaign on one case: every day's input, decisions, checks, outcome; primary vs baseline
python -m src.main campaign --runs          # the campaign on five cases -> results/campaign/<case>.txt and summary.md
python -m src.main bench --list             # the experiment plan: inputs, sizes, algorithms, counted operations
python -m src.main bench --env              # write results/environment.txt (hardware, software, method)
python -m src.main bench --fit results/results.csv [--metric time_s|ops|mem_bytes]   # growth fits of a results file
python -m src.main bench --run all          # run every experiment of the plan, append to results/results.csv
python -m src.main bench --run D1 E3 --replace   # run some experiments again (their old rows are removed first)
python -m src.main bench --report results/results.csv   # results/plots/*.png and results/tables.md
python report/make_figures.py                           # report/figures/*.png (the figures of report.pdf)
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

294 tests. Tests that need the master dataset are skipped when `data/master/` is absent.

```
python -m tests.fault_injection.inject --list    # the four injected faults
python -m tests.fault_injection.inject --all     # put each fault into a temporary copy and show the unit tests fail
```

| Folder | Contents |
|---|---|
| `tests/unit/` | Loader, checksum, sample and validation-layer tests on a small hand-checked fixture (`tests/fixtures.py`). Also tests for the master-release format: extra columns, streaming, several report pairs, waves numbered from 0. Module A: DP against exhaustive search on 400 random small inputs (seed 10), capacity invariant, tie rule, exact ratio order, greedy trap, empty / zero-capacity / nothing-fits cases, invalid input, values of the day. Module B: hand distances on the fixture map, directed costs (the source penalty is never paid), rerouting around each wave, the landslide cut-off ("no route"), tie rules, a trap-48-style chain against a two-road detour, a 3,000-location path (no recursion), Dijkstra, Bellman-Ford and BFS against Floyd–Warshall on 300 random maps (seed 10), every route on open roads only, op counts, campaign-day changes, invalid input. Module D: the fixture stream, priority before arrival, both tie rules (earlier tick, then lower id), an idle gap where the clock jumps to the next arrival, a backlog that outlasts the last arrival, all three queues against the heapq reference on 500 random streams (seed 10) and on a stream with heavy ties, the list scan's q − 1 comparisons per release, the heap's logarithmic bound, at most 10 queues looked at per bucket release, our merge sort of unordered input, `check_dispatch` catching a wrong order, a missing or repeated alarm, an early release, two releases in one tick and an unanswered tick, no alarms, one alarm, invalid input, the extra alarm of campaign days 2 and 5. Module E: overlapping matches, failure function against its definition, KMP and naive search against `str.find` on 450 random texts (seed 10), the 2n comparison bound of KMP and the n·m cost of naive search on a near-miss text; edit-distance DP against memoised recursion and plain recursion on 340 random pairs, the edit script turns a into b with exactly `distance` edits, traceback tie rule, recursion DNF; Huffman cost equal to the heapq reference on 200 random logs, prefix-free check, decode(encode(log)) = log, tie rule, single-symbol log, fixed 6-bit code; our own frequency count equals `collections.Counter` and our leaf order equals `sorted()` on 300 random inputs each, and the Huffman and fixed-code functions contain no library count or sort; invalid input. Benchmark harness: the timer on a fake clock (warm-up discarded, median and IQR of 5 runs, input built once, DNF on a run over 5 minutes, FAIL on a wrong output or on counts that change between runs), memory beyond the input, the results.csv columns and round trip; the fits against a hand-computed example (slope, intercept, R², 95 % interval), exact power and exponential laws, `statistics.linear_regression` on 50 random data sets, and the interval's coverage (about 95 % on 400 noisy fits); pooling rules on the fixture (renumbered crates, shifted alarm ticks, logs joined by `_`); synthetic maps (connected, u < v, no repeated pair, minutes 1–60, penalties {0, 1, 2, 4, 6}, deep vs shallow, seeded). Experiment runners: every experiment and algorithm end to end on tiny sizes of the fixture (a row per size, all OK, the results.csv columns, the main counts and size2 of each experiment, primary and baseline on the same input), the duplicate guard and `--replace`, the DNF rules with a fake timer (a size predicted over 5 minutes is not run and its time is predicted; after a real DNF the larger sizes are not run; no prediction from one size), the figures and tables of the report, the BFS level check. Campaign: all seven days of the fixture case by hand (destinations of the calendar, storm minutes and the closed wave on day 2, doubled penalties on day 4, values of the day, the flood cutting off the destination on day 6 with alarms still answered, no loading on day 7, the extra alarms of days 2 and 5), the baseline run uses the baseline algorithms and gives the same route costs and release order, the measures, a small trap-47 load (greedy 59 vs DP 100) and a dearer fewest-roads route are reported, unusable incidents stop the campaign, an unusable radio log only skips Module E, invalid days and plans. |
| `tests/integration/` | The command line end-to-end. Every workbook in `tests/data/` (tier S, tier M, traps 48 and 49) must load with zero issues. When `data/master/` is present, the full master check must give `CHECKSUM OK` and 0 issues; the Module A DP must equal `cargo_opt` on every tier-S case; on every trap-47 case the DP must be valid and never worse than greedy; both algorithms must respect the capacity on the seed-10 samples. Module B: the `route` command on the fixture (one case, a flood day with no route, a dearer fewest-roads route, `--check`, an unusable network skipped). With the master: Dijkstra = Bellman-Ford = Floyd–Warshall on every tier-S case (open map and all waves closed); every campaign day of every tier-S case gives a valid route on open roads; on the seed-10 samples the Dijkstra certificate holds on every day and Bellman-Ford agrees on day 1; on every landslide case the "no route" answers match the reachable set; on every trap-48 case the fewest-roads route has the fewest roads and never costs less than the cheapest. Module D: the `alarms` command on the fixture (one case, campaign day 5, `--check`, unusable incidents skipped, an unknown case). With the master: on every tier-S case the binary heap, the list scan and the bucket queue give the reference order and pass `check_dispatch`; on the seed-10 samples of every tier they do so on all seven campaign days (the list scan above 1,000 alarms on day 1 only); the heap needs fewer comparisons than the list scan on the largest sample; a backlog remains after the last arrival on some sample. Module E: the `radio` command on the fixture (one case, `--check`, a wrong count and an edit_bound below the distance are reported with exit code 3). With the master: KMP finds exactly the published count of every phrase on every tier-S case and every trap-49 case, with at most 2n comparisons per phrase; on the seed-10 samples KMP = naive = `str.find`; the edit distance is ≤ `edit_bound` with a valid script on every tier-S and tier-M case and on the L/X samples; the Huffman code is valid and optimal on tier S and the samples; on the trap-49 samples at least four phrases are near misses at half of all start positions. Benchmark: `bench --list`, `--env`, `--fit` and their errors; with the master, the pools from 1-40 on reach the largest planned size of every experiment (1,600 crates, 16,000 alarms, 400,000 log symbols, 1,024-symbol reports) and case 1-49 is long enough for its experiments; every experiment runner builds its smallest planned input from the master and every algorithm's output on it passes the runner's check. Campaign: the `campaign` command on the fixture (one case, `--runs` writing one file per case and `summary.md`, a wrong published count reported with exit code 3, no landslide case, an unknown case). With the master: the five campaign cases include tier L and the traps; every check passes on every day of both runs; Bellman-Ford gives Dijkstra's cost and the list scan the heap's order on every day, and the DP load is never worth less than the greedy load; the landslide case skips a trip on day 6 or 7 and still answers its alarms; on 6-47 day 1 greedy loads 59 against the DP's 100; on 3-48 day 1 the fewest-roads route costs at least 1.5 times the cheapest. Nothing on the master is timed by the tests. |
| `tests/reference/` | `brute_force.py`: exhaustive search over all subsets (n ≤ 20), the reference for Module A. `route_reference.py`: Floyd–Warshall on an adjacency matrix (cheapest cost and fewest roads), the reference for Module B. `queue_reference.py`: steps the clock one tick at a time and keeps the waiting alarms in `heapq`, the reference for Module D. `radio_reference.py`: all overlapping matches with `str.find`, edit distance by memoised recursion, minimum code length by Huffman merges on `heapq`; the references for Module E. All are kept outside `src/`. |
| `tests/fault_injection/` | `faults.py` defines each fault as one exact line of our code and its wrong version; `test_fault_injection.py` compiles the wrong version into a separate in-memory module and asserts that the reference check finds it wrong, while the real module passes the same check (brute force for A, the heapq reference for D, Floyd–Warshall for B, `str.find` for E). If the targeted line ever changes, the test fails instead of silently testing nothing. `inject.py` copies `src/` and `tests/` to a temporary folder, puts the fault in the copy, runs the module's unit tests there and reports that they fail; the repository itself is never changed. |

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
| Primary | **Huffman code**, built with the two-queue method: leaves ordered by our own insertion sort in one queue, merged nodes (created in ascending weight) in the other. Frequencies are counted by our own loop. | O(n) counting + O(k²) sort, k ≤ 38 | O(k) |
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
- Huffman: `comparisons` = weight comparisons when choosing the next node, `merges` = internal nodes built, `symbols` = log symbols counted, `sort_comparisons` = key comparisons of the insertion sort that orders the leaves (preprocessing, at most 703 for 38 symbols). Fixed code: `symbols`.

## 8. Module B — route planning

**Problem.** Input: a road network with V locations (location 0 is the HQ, the source) and E roads, each with minutes ≥ 1; a penalty ≥ 0 per location; today's blocked roads. The directed step u → v costs minutes(u, v) + penalty(v), so costs are directed and the source's own penalty is never paid (Section 4.4 of the statement). Output: the set of locations reachable over open roads; a cheapest route to a target and its cost, or "no route"; and the fewest-roads route.

| | Algorithm | Time | Extra memory |
|---|---|---|---|
| Primary | **Dijkstra** with our own array binary heap of (cost, loc_id) pairs and lazy deletion (an improved location is pushed again; stale entries are skipped). Exact because every step costs ≥ 1. | O((V + E) log V) | O(V + E) |
| Primary | **BFS**, level by level with an explicit queue, neighbours in ascending id: reachable set and fewest-roads route. | O(V + E) | O(V) |
| Baseline | **Bellman-Ford**: passes over all 2E directed steps (road_no order, u→v then v→u), at most V − 1 passes, stopping after the first pass that lowers nothing. | O(V·E) worst case | O(V) |

- **Blocked roads** are removed when today's map is built (`build_network`), so no algorithm can use them. A blocked road number that does not exist raises `InvalidInputError`.
- **Fewest-roads route.** The route found by BFS from the HQ, visiting neighbours in ascending id (Section 4.4). It has the fewest roads but can cost much more than the cheapest route; the `route` command prints the ratio.
- **Tie rules.** Neighbours in ascending loc_id. Dijkstra pops by (cost, loc_id) and relaxes only on a strict improvement, so among equal-cost routes the first found keeps its parent. Bellman-Ford can pick another route on a tie, never another cost.
- **No route.** An unreachable target gives a `Route` with an empty path, cost `None` and a note; the campaign skips the trip.
- **Campaign days** (`--day 1..7`): day 2 minutes ×1.5 rounded up (`ceil(3m/2)`), day 4 penalties ≥ 2 doubled, wave i = the i-th wave in ascending `wave_no` order (i mod number of waves), days 6 and 7 all waves closed; the day's destination is the target of Section 7.4.
- **No recursion.** BFS depth reaches 500+ roads on trap 48 and up to about 0.67 V on landslide maps, beyond Python's recursion limit of 1,000.
- **Invariant checks.** `check_route` confirms that a route runs from the source to the target, every step is an existing open road joining those two locations, no location repeats, and the cost is right. `check_distances` is an O(V + E) optimality certificate for Dijkstra: no open step can lower any distance, every reached location has a tight parent step, and the reached set equals the BFS reachable set. The `route` command runs both on every output; `route --check` runs them on every case (open map and all waves closed) and compares Bellman-Ford with Dijkstra on every map with V ≤ 200 (tiers S and M). It exits with code 3 on any problem.
- **Trap 48 (shortest looks cheapest).** A chain of one-minute roads reaches a target cheaply, while a two-road detour is far dearer: the fewest-roads route costs at least 1.5 × the cheapest, and a long tail gives a BFS distance of at least 500 roads.
- **Invalid input.** Minutes below 1, a negative penalty, a road joining a location to itself, two roads between the same pair, or a source or target outside 0..V−1 raise `InvalidInputError`. `plan_route(case, target)` calls `require(case, "B")` first.

**Operation counts** (graph-search family; building the adjacency lists is preprocessing, `steps`):
- Dijkstra: `relaxations` = directed steps examined; `improvements` = distances lowered; `pushes`, `pops` = heap operations; `heap_comparisons` = key comparisons inside the heap.
- Bellman-Ford: `relaxations` = directed steps examined (passes × 2E); `improvements`; `passes`.
- BFS: `visits` = locations taken from the queue; `edges` = directed steps examined.

## 9. Module D — emergency queue

**Problem.** Input: n alarms, each with an `alarm_id`, an arrival tick ≥ 0 and a priority 1–10. At every tick the alarms that have arrived and are not answered yet are present, and exactly one of them is released: the most urgent. Urgency is the order of Section 4.4: priority descending, then tick ascending, then alarm_id ascending. Output: the release order, one alarm per tick, with the tick of every release.

| | Algorithm | Time | Extra memory |
|---|---|---|---|
| Primary | **Binary heap**: our own array min-heap of (urgency key, alarm). Arrivals are pushed, the top is popped once per tick. | O(n log q) | O(q) |
| Baseline | **List scan**: the alarms present in an unsorted list; every release scans the whole list for the most urgent one and moves the last entry into its place. | O(n·q) | O(q) |
| Extra | **Bucket queue**: ten FIFO queues, one per priority; a release takes the head of the highest non-empty queue. | O(n), at most 10 looks per release | O(n) |

q is the largest number of alarms waiting at once (q ≤ n).

- **The release loop** is the same for all three queues. Alarms are taken in (tick, alarm_id) order; at tick t every alarm with tick ≤ t joins the queue, then one is released. When nothing is waiting, the clock jumps to the next arrival (no alarm can arrive in between, so this gives the same ticks as stepping one tick at a time). The first release is at the first arrival tick. After the last arrival the loop keeps releasing one alarm per tick until the queue is empty.
- **Why the bucket queue is right.** Alarms join their queue in (tick, alarm_id) order, so each FIFO is already in tie-rule order, and the head of the highest non-empty queue is the most urgent alarm. It needs the small, fixed range of priorities (1–10).
- **Arrival order.** Case data is already in (tick, alarm_id) order (the validation layer checks that ticks never decrease with alarm_id), so the check costs n − 1 comparisons. Other input, for example a shuffled list, is put in that order by our own bottom-up merge sort; these comparisons are reported as preprocessing.
- **No library sort, heap or counter** inside the three algorithms (Section 7.1). `check_dispatch` uses `heapq`, but only to verify a result.
- **Campaign days** (`--day 1..7`): day 2 adds one alarm of priority 9 and day 5 one of priority 10, both at tick 0 with the next free alarm_id (Section 7.4). On day 2 the new alarm ties with any priority-9 alarm of tick 0, and the lower id goes first.
- **Invariant check.** `check_dispatch` confirms that every alarm is released exactly once, never before it arrives, one release per tick, that no tick passes unanswered while an alarm is waiting, and that every release is the most urgent alarm present (O(n log n)). The `alarms` command runs it on every output and compares the three orders; `alarms --check` does the same on every case, running the list scan on cases with up to 1,000 alarms (tiers S and M). It exits with code 3 on any problem.
- **Backlog.** The `alarms` command also prints the largest queue, the idle ticks, the mean and longest wait, and how many alarms are still waiting after the last arrival tick.
- **Invalid input.** A non-integer field, a negative tick, a priority outside 1–10 or a repeated alarm_id raise `InvalidInputError`. No alarms gives an empty answer with a note. `dispatch_alarms(case)` calls `require(case, "D")` first.

**Operation counts** (priority-queue family; ordering the arrivals is preprocessing, `sort_comparisons`):
- Binary heap: `comparisons` = urgency-key comparisons inside the heap (sift up and sift down).
- List scan: `comparisons` = urgency-key comparisons while scanning (q − 1 for a release from q waiting alarms).
- Bucket queue: `comparisons` = priority queues looked at to find the highest non-empty one (1 to 10 per release).
- All three: `pushes`, `pops` (= releases), `peak` (most alarms waiting at once), `idle_ticks`.

## 10. Benchmark harness

`src/bench/` measures the modules for the experiments of Section 7.3. It is used by the experiment runs; the tests only check that it measures correctly.

**Measurement method** (`timer.py`, the same for every experiment):
- The input is built once before timing (loading, pooling and map generation are never timed).
- One discarded warm-up run, then 5 timed runs with `time.perf_counter()`, single-threaded, garbage collector off during each run.
- Reported time = median of the 5 runs; spread = interquartile range Q3 − Q1 (`statistics.quantiles(..., method="inclusive")`).
- Operation counts come from each result's own `ops` dict. They are deterministic; a run with different counts is a FAIL.
- Memory = peak Python allocation during one extra run under `tracemalloc`, after the timed runs. The input exists before tracing starts, so this is memory beyond the input.
- DNF: a run over 5 minutes. If the warm-up is over the limit, the timed runs are skipped. A result whose note starts with `DNF` (the recursion budget) is also DNF. Before a size is run, `should_skip` predicts its time from the sizes already measured; if the prediction is over 5 minutes the size is recorded as DNF with the predicted time.
- An optional check function compares the output with its contract; any problem makes the row FAIL.
- `bench --env` writes the machine, OS, Python version, timer resolution and this method to `results/environment.txt`.

**results.csv** (`results.py`): one row per run with exactly the columns of Section 7.3: `module, experiment, algorithm, instance, size, size2, time_s, time_iqr_s, ops, mem_bytes, status, note`. `ops` is the experiment's main count; preprocessing counts go in the note as `pre: name=value`. Appending to a file with another header is refused.

**Inputs larger than one case** (`pool.py`, `synth.py`), following Section 4.3:
- Crates of consecutive master cases are appended and renumbered from 1.
- Alarm ticks of each case are shifted so that its first alarm comes one tick after the previous case's last; ids renumbered from 1.
- Logs are joined by one `_`. Reports are pooled the same way (the statement has no rule for reports; we use the log rule).
- Every pool is cut to exactly the requested size, and every case is validated and must be usable by the module.
- Networks are never pooled. Larger maps are synthetic, from seed 10: a random spanning tree plus extra roads, minutes 1–60, penalties from {0, 1, 2, 4, 6}, location 0 the HQ with penalty 0. Two shapes: a *corridor* (each location attached to one of the 8 before it, extra roads at most 16 back: deep routes) and a *random* map (uniform random tree and extra roads: shallow routes). Roads are shuffled before they are numbered, so Bellman-Ford's road order is not aligned with the tree.

**Growth fits** (`fit.py`, standard library only):
- Log-log least squares for polynomial growth (ln y = a + b ln x, slope b) and semi-log for exponential growth (ln y = a + b x, base e^b).
- Each fit reports the slope or base with its 95 % confidence interval (b ± t(0.975, n − 2)·SE(b), Student's t from a table), R², the relative error |prediction − measurement| / measurement at every size (mean and maximum), and a hold-out error: the fit without the largest size predicts it.
- A growth claim needs at least 5 sizes; fits on fewer are marked as such.

**Experiment runs** (`run.py`, `bench --run`):
- One runner for all ten experiments. At each size the input is built once (pool, prefix or synthetic map) and every algorithm of the experiment is measured on that identical input with the method above.
- Each output is checked once against its contract before the timed runs (`check_load`, `check_distances`, a BFS level check, `check_dispatch`, `str.find` positions, `check_script`, `check_code`); a problem makes the row FAIL.
- DNF: before each size the fit of the finished sizes predicts its time; if that is over 5 minutes the size is not run and the row is DNF with the predicted time in the note. After a real DNF the larger sizes of that algorithm are not run either. The largest finished size is the last OK row.
- Memory is traced only when the median run took at most 5 s (`tracemalloc` makes Python code up to about 25 times slower); longer rows say "memory not measured" in the note. The plain recursion of E2-rec is never traced (it keeps only its call stack).
- Rows are appended one by one, so an interrupted run keeps what it finished. An experiment that already has rows is not run again unless `--replace` is given.
- The note of each row keeps the facts the predictions refer to: the load value (A), Bellman-Ford passes and map depth (B), the peak queue (D), the number of matches (E1), the distance (E2), the encoded bits (E3), and the wall time of the whole measurement.

**Plots and tables** (`report.py`, `bench --report`): one figure per experiment in `results/plots/` — left the median time with IQR bars, right the counted operations; log-log axes (semi-log for E2-rec); one line per algorithm with a legend; DNF sizes as hollow markers at the predicted time; a caption under the figure. `results/tables.md` has, per experiment, the comparison table (time with IQR, operations and memory of every algorithm at every size, and the baseline / primary time ratio) and the growth fits of time, operations and memory.

**Results** (run on 2026-11-20, all 109 rows OK, no DNF, 24 minutes; figures in `results/plots/`, numbers in `results/tables.md`, analysis in `report/drafts/06_experiments.md`, outcomes of every prediction in `prediction_log.md`):
- Module A: the DP's cells are n·(W − 10) exactly and its time grows a little faster than n·W (slope 2.07 in n, 1.29 in W); greedy was 305× faster at n = 1,600 and within 0.11 % of the optimum on the pooled crates.
- Module B: on deep corridor maps Bellman-Ford needs about V / 13 passes and is 133× slower than Dijkstra at V = 16,000; on shallow random maps it needs 8–13 passes and was faster than Dijkstra at 4 of 5 sizes, because Dijkstra's heap is larger there.
- Module D: the backlog stays at about 37 % of n, so the list scan is quadratic; the heap was 43× faster at n = 16,000.
- Module E: KMP and naive make the same number of comparisons on ordinary logs (KMP still 5–52 % faster), and KMP is 7× faster on the trap-49 log; the plain recursion's calls grow by 5.5× per symbol (113.6 s at m = 12 vs 0.15 ms for the DP); Huffman saves 18–22 % of the bits at the same speed as the fixed code.

**Experiment plan** (`plan.py`, `bench --list`): ten experiments (A1-n, A2-W, B1-deep, B2-shallow, D1, E1-typical, E1-nearmiss, E2-dp, E2-rec, E3), each with its inputs, its sizes (ratio 2, at least 5), the primary and baseline algorithms on identical inputs, the counted operation and the growth model. The predictions for every experiment are in `prediction_log.md` (P1–P10), committed before any run.

## 11. Seven-day campaign

`src/campaign/` plays the seven days of Section 7.4 on one master case. Four modules work together: B (route), A (load), D (alarms) and E (radio). The player starts each day at the HQ (location 0).

| Day | Event | Changes applied | Roads closed | Destination |
|---|---|---|---|---|
| 1 | Normal | none | none | target_0 |
| 2 | Storm | minutes ×1.5 rounded up; tool crates (cat 3) ×2; one priority-9 alarm at tick 0 | wave 0 | target_1 |
| 3 | Food shortage | food crates (cat 0) ×2 | wave 1 | target_2 |
| 4 | Dangerous area | every penalty ≥ 2 doubled | wave 2 | target_0 |
| 5 | Medical emergency | medicine crates (cat 2) ×3; one priority-10 alarm at tick 0 | wave 3 | target_1 |
| 6 | Flood | none | all waves | target_2 |
| 7 | Evacuation | no loading; one-way trip | all waves | target_0 |

Wave *i* is the *i*-th wave in ascending `wave_no` order, *i* mod the number of waves. Values of the day are floor(value × multiplier).

**One day** (`play_day`):
1. Build today's map with the day's minutes, penalties and closures (`case_network`).
2. BFS from the HQ: is the destination reachable? If not, the trip is skipped: no route and no loading.
3. Choose the cheapest route (Module B). The fewest-roads route (BFS) is shown next to it as the *simple choice*.
4. Days 1–6, only if the trip is made: load the truck with the values of the day (Module A).
5. Release the day's alarm stream, one alarm per tick (Module D). This happens every day, also when the trip is skipped.

Module E does not depend on the calendar, so it runs once per campaign: phrase counts against the published counts, the edit distance of the first report pair against `edit_bound`, and the Huffman code of the log against the fixed 6-bit code.

**Primary and baseline runs.** Every campaign is played twice on identical inputs:

| Module | Primary | Baseline |
|---|---|---|
| B route | Dijkstra | Bellman-Ford |
| A load | knapsack DP | greedy by ratio |
| D alarms | binary heap | list scan |
| E radio | KMP / edit-distance DP / Huffman | naive search / plain recursion / fixed 6-bit code |

**Constraints checked every day**, in both runs: the destination's reachability; the route starts at the HQ, ends at the destination, uses only open roads, and its cost is recomputed on today's map (`check_route`); the load fits the capacity, uses each crate once and is valued with the day's values (`check_load`); every alarm is released once, never before it arrives, one per tick, most urgent first (`check_dispatch`). Between the two runs: the same route cost, the same release order, and the DP load never worth less than the greedy load. Any problem is printed on its day and gives exit code 3; it never stops the campaign.

**Measures** (per run): trips made and days skipped; total route cost and roads driven; total cargo value delivered; alarms answered, mean and longest wait, share still waiting after the last arrival tick; operation counts (route relaxations, DP cells or greedy comparisons, alarm comparisons); time of the days.

**Output.** `campaign --case ID` prints, for every day, the input (destination, roads closed, alarms), the decisions of both runs, the constraints checked and the outcome, then Module E and the measures side by side. `campaign --runs` plays the campaign cases and writes `results/campaign/<case_id>.txt` and `results/campaign/summary.md` (cases, measures, a day-by-day table, every day where a simple choice performs poorly or the trip is infeasible, and Module E).

**Campaign cases** (`--runs` without `--cases`):

| Case | Why |
|---|---|
| 1-23 | tier M sample |
| 1-43 | tier L sample |
| 3-48 | trap 48: the fewest-roads route costs ≥ 1.5 × the cheapest |
| 6-47 | trap 47: greedy loading ≤ 60 % of the optimum |
| first tier-S landslide case (scenario 5) whose day-6 or day-7 destination is cut off | an infeasible day: the trip must be skipped |

The fifth case is found in the data by the program (`find_cutoff_case`, master order), so the run is reproducible.

**Difficult scenarios.** Trap 47 makes the greedy load lose about 40 % of the value: on case 6-47, day 1, greedy loads 59 and the DP 100, because crate 1 (ratio 59/7) beats crate 2 (ratio 100/12) and blocks it. The DP is exact on every day; its limitation is time and memory proportional to n·W. Trap 48 makes the fewest-roads route expensive: on case 3-48, day 1, it uses 2 roads but costs 13.6 times the cheapest route of 6 roads. Dijkstra always gives the cheapest route, but the cheapest route can be much longer in roads. On the landslide case the destination is cut off by the flood, so no algorithm can make the trip; the coordinator detects this with BFS and skips the trip, while the alarms are still answered.

## 12. Architecture

```
master CSVs ──> src/loader ──> src/validation ──> src/modules
               (typed Case)    (Issues, require)   (A: inventory, B: routes, D: alarms, E: radio)
                                                         │
                                       src/bench ────────┤  (times the modules on pooled / synthetic inputs)
                                                         │
                                       src/campaign ─────┘  (plays the seven days: B route -> A load -> D alarms; E once)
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

## 13. Changes since the proposal

**Choices of the proposal (Iteration 1 algorithm-selection report): retained or changed**

| Module | Choice in the proposal | Retained or changed | Why |
|---|---|---|---|
| A | Primary: DP table over crates and capacity | Retained | Exact; DP = `cargo_opt` on all 1,429 tier-S cases; fast enough at master capacities (experiments A1-n, A2-W). |
| A | Baseline: greedy by value per kg | Retained | Sorted by our own merge sort, which keeps O(n log n) on trap 46's pre-sorted crates; greedy is the fast baseline of A1/A2. |
| A | Baseline: try all subsets on tier S | Changed | Exhaustive search is the reference of the unit tests (400 random inputs, n ≤ 12) instead of a timed baseline; the tier-S claims are checked against the DP, which matched all of them. |
| B | Primary: Dijkstra with a binary heap | Retained, heap changed | Our own heap instead of `heapq` (Section 7.1; row of 2026-11-19 below). |
| B | BFS for reachability and the fewest-roads route | Retained, route changed | The fewest-roads route is the statement's BFS route (row of 2026-11-19 below). |
| B | Baseline: Bellman-Ford | Retained | BF = Dijkstra on all 5,780 tier-S/M maps; baseline of B1/B2. |
| B | Baseline: BFS-only routing | Retained | The fewest-roads route is printed beside the cheapest one by `route` and by every campaign day; on trap 48 (3-48) it costs 13.56 times the cheapest. |
| D | Primary: binary heap | Retained | 42.8× faster than the list scan at n = 16,000 (D1). |
| D | Baseline: unsorted list scan | Retained | Quadratic with a backlog, as the proposal expected (D1). |
| D | Bucket queue for comparison | Retained | Same order as the heap on all 3,622 cases; not part of D1 (row of 2026-11-20 below). |
| D | Ties broken by the key (tick, id) | Retained | It is also the order of Section 4.4 of the statement. |
| E | KMP; baseline naive search | Retained | 7.7× faster on the trap-49 log (E1-nearmiss), never slower on ordinary logs (E1-typical). |
| E | Edit-distance DP with traceback; baseline plain recursion (tier S) | Retained, sizes changed | Recursion run on m = 6 … 12 symbols of the report pair of case 1-49 (row of 2026-11-20 below). |
| E | Huffman code built with a heap | Changed | Built with the two-queue method: the leaves are sorted once by our own insertion sort and merged nodes come out in ascending weight, so no heap is needed and no library heap is used (Section 7.1). Same optimal code length (tested against a heapq Huffman reference). |
| E | Baseline: fixed 6-bit code | Retained | Huffman saves 17.7–22.4 % of its bits (E3). |
| C, F, G, H, I | Proposed for Iteration 2 (C rescue scheduling, F network planning, G chains and cuts, H hard planning questions, I nearest sites and checksums) | Changed: not implemented | The group has two members instead of three, so it built the four modules it could finish with full tests, master checks and experiments (A, B, D, E). The campaign plays A, B, D and E (Section 11); rescue windows are not played (Section 15). |

**Changes in detail**

Master dataset used: **master_release_v1** (SHA-256 of every file in `data/DATASET_VERSION.txt`).

| Date | Change | Reason |
|---|---|---|
| 2026-11-16 | Campaign wave *i* = the *i*-th wave in ascending `wave_no` order (i mod number of waves). | The statement indexes waves from 0. In the release some groups number waves from 0 and others from 1, so the position in sorted order is used, not the number. |
| 2026-11-19 | Module B's fewest-roads route is the BFS route with neighbours in ascending id, as defined in Section 4.4 of the statement. | The Iteration 1 validator used the cheapest of all fewest-roads routes (its trap-48 check); the statement's definition fixes one route, so every correct implementation gives the same output. |
| 2026-11-19 | Dijkstra uses our own binary heap instead of Python's `heapq`. | Section 7.1: a library routine may not appear inside the algorithm being evaluated. |
| 2026-11-20 | Module E's Huffman and fixed code count symbol frequencies with our own loop instead of `collections.Counter`, and Huffman orders its leaves with our own insertion sort instead of `sorted()`. Output unchanged (same codes, same bits). | Section 7.1: a library routine may not appear inside the algorithm being evaluated. `collections.Counter` is still used in `check_code`, which only verifies results. |
| 2026-11-20 | The recursion baseline of Module E (experiment E2-rec) uses consecutive sizes m = 6 … 12 and a semi-log fit, not geometric sizes. | Section 7.3 asks for geometric sizes, but doubling an exponential algorithm's size (6, 12, 24) leaves one usable point; Section 7.3 also prescribes the semi-log fit for exponential growth, which needs evenly spaced sizes. |
| 2026-11-20 | Reports are pooled like logs (joined by `_`) for experiment E2-dp. | Section 4.3 gives pooling rules for logs but not for reports; reports are radio texts over the same alphabet. |
| 2026-11-20 | Module D has a third queue, a bucket queue (one FIFO per priority), next to the binary heap and the list-scan baseline. Experiment D1 still compares only the heap with the list scan. | Priorities take only ten values, so a bucket queue releases in O(1) per alarm (at most 10 looks). Prediction P5 was written for the heap and the list scan only. |
| 2026-11-21 | Memory is measured (one extra `tracemalloc` run) only for rows whose median run took at most 5 s. | `tracemalloc` slows our Python code down by up to about 25 times; for Bellman-Ford at V = 16,000 the memory run alone would take over 10 minutes. Times and operation counts are measured for every row as before. |
| 2026-11-16 | If a case has several report pairs, Module E uses the first pair in file order; all pairs are kept in `case.extra["report_pairs"]`. | Group 46's cases have 3–6 pairs each and were accepted by the course staff. |

## 14. Recommendation for the lead designer (Problem N)

This is our advice for the people who will run the relief command. Every number comes from our own runs on master_release_v1 (`results/tables.md`, `results/campaign/summary.md`, Sections 6–11).

**Module A — loading the truck. Ship the knapsack DP.**
- *Evidence:* it is exact (DP = `cargo_opt` on all 1,429 tier-S cases). On the trap-47 case 6-47 greedy loads 59 against the DP's 100. A load of 1,600 crates takes 4.02 s at W = 6,820 (A1-n).
- *Assumption:* the truck capacity W stays in the thousands. The DP does one step per crate and per unit of capacity (n·(W − 10) cells in A2-W).
- *Wrong when:* the capacity, or the number of crates, grows so much that n·W reaches tens of millions. Then one load takes many seconds: about 0.41 µs per cell on our laptop, 5.6 s at 13.6 million cells (A2-W, W = 8,525). *Watch:* the `cells` count of each load. Above about 10 million cells (about 4 s), use the greedy load. It was within 0.11 % of the optimum on ordinary crates, but it can lose about 40 % on trap-47-like crates.

**Module B — route planning. Ship Dijkstra (own binary heap), with BFS for reachability.**
- *Evidence:* Dijkstra gives Bellman-Ford's cost on all 5,780 tier-S/M maps and passes the optimality certificate on all 3,622 cases. On deep maps it is 133× faster than Bellman-Ford at V = 16,000 (B1-deep); on case 3-48 Bellman-Ford needed 370 passes (504.5 ms against 11.4 ms).
- *Assumption:* every step costs at least 1 minute (minutes 1–60, penalties ≥ 0). Dijkstra is only correct without negative step costs.
- *Wrong when:* a step can have a negative cost, for example a "bonus" for passing a supply point. Dijkstra then returns wrong routes without any error, and only Bellman-Ford remains correct. *Watch:* the smallest step cost (minutes + penalty of the location entered) on today's map. Our validation layer rejects minutes below 1 and negative penalties; if that rule is ever relaxed, switch to Bellman-Ford. On shallow maps (about 10 roads deep) Bellman-Ford was even a little faster (B2-shallow, 0.84× at V = 16,000), so the switch costs little there.

**Module D — the alarm queue. Ship the binary heap.**
- *Evidence:* the alarms build a backlog: the queue peaks at about 37 % of all alarms (D1). In the median master case 34.8 % of the alarms are still waiting when the last one arrives. With that backlog the list scan is quadratic, and the heap was 42.8× faster at 16,000 alarms (D1). The heap's order is valid on all 3,622 cases.
- *Assumption:* none about the priority scale. The heap works for any comparable urgency key.
- *Wrong when:* the priority scale stays fixed at 1–10 and the queue is long. Then the bucket queue (one FIFO per priority) does less work. *Watch:* the heap's comparisons per release (`comparisons / pops`). Once this is above 10 (the bucket queue's worst case), the bucket queue does less work. This is already the case at tier L: on case 1-43 the heap made 21.6 comparisons per release against 3.8 queue looks for the buckets (86.6 ms against 18.0 ms, single runs), with the same order on all 3,622 cases. If the 1–10 scale is guaranteed, ship the bucket queue. We ship the heap because it keeps working if the scale changes.

**Module E — radio logs. Ship KMP, the edit-distance DP and the Huffman code.**
- *Evidence:* KMP never made more than 2n comparisons per phrase. It was 7.7× faster than naive search on the trap-49 log (E1-nearmiss) and 5–52 % faster on ordinary logs (E1-typical). The DP compares two 1,024-symbol reports in 0.41 s with 4.36 MB (E2-dp), while the plain recursion needs 113.6 s at only 12 symbols (E2-rec). Huffman saves 17.7–22.4 % of the bits at the same speed as the fixed code (E3).
- *Assumption:* reports stay at most about 1,000 symbols long. The DP keeps the whole table (about 4.2 bytes per cell) for the edit script.
- *Wrong when:* reports grow to tens of thousands of symbols. The table then needs hundreds of megabytes: 10,000 + 10,000 symbols are 10⁸ cells, about 420 MB. *Watch:* |a|·|b| of each comparison. Above about 10⁷ cells (about 40 MB), switch to Hirschberg's linear-space method, which gives the same distance and script.

**The three failure modes of the whole engine that worry us most** (most serious first):
1. **Low-priority alarms wait too long.** Only one alarm is answered per tick, but tier M/L cases bring more than one per tick (1.65 on case 1-43). In the median case a third of the alarms are still waiting at the last arrival (90.5 % in the worst case), and on case 1-43 a priority-2 alarm waited 3,931 ticks. No queue structure fixes this, because it is a capacity problem: the engine answers in the right order, but too slowly. *Watch:* the share still waiting after the last arrival tick and the longest wait (`alarms --case`).
2. **A destination is cut off and nothing is delivered.** On landslide and flood days the closed waves can isolate the day's destination. The campaign then skips the trip (Section 11): no route, no cargo. In the five campaign runs, 15 of the 35 trips were skipped this way (5 of 7 on case 6-47, 4 of 7 on case 3-48). The engine does not choose another destination or wait for a road to reopen. *Watch:* the reachable count from the HQ and the skipped days in `results/campaign/summary.md`.
3. **The loading step becomes slow, or someone switches to greedy for speed.** The DP's time grows with the truck capacity (pseudo-polynomial). If the trucks get bigger and greedy loading is used to save time, trap-47-like crate sets lose about 40 % of the value without any warning (case 6-47: 59 against 100 on day 1, 118 against 200 over the campaign). *Watch:* the DP `cells` per load. If greedy is used, also run the DP on a sample of days and compare the two values.

## 15. Known limitations

- The validation layer checks what our algorithms assume. It does not re-check the Iteration 1 generation rules (signatures, variety, trap strength); the Iteration 1 validator in `validator/` does that.
- `iter_cases` needs every table grouped in the order of `cases.csv` (true for master_release_v1). If a table were not grouped that way, it stops with an error, and `load()` should be used instead.
- Module A's DP needs time and memory proportional to n·W. That is small for the master cases (W is a truck capacity), but it is pseudo-polynomial: a capacity in the millions would make it slow, and the greedy baseline would then be the only fast choice.
- Module E's edit-distance DP keeps the whole table for the traceback: about 4 MB for two 1,000-symbol reports. Much longer reports would need Hirschberg's linear-space method.
- The plain-recursion baseline finishes only on very short reports (two 8-symbol reports take about 400,000 calls; at 9 + 9 symbols it exceeds the 2,000,000-call budget), so on master reports it stops with DNF.
- Module B's Dijkstra uses lazy deletion, so the heap can hold up to one entry per improvement (at most E + 1), not V. A decrease-key heap would bound it by V at the cost of a position index.
- The Bellman-Ford baseline is O(V·E) in the worst case. `route --check` therefore compares it with Dijkstra only on maps with V ≤ 200 (tiers S and M); on larger maps the optimality certificate is used instead. Its early stop makes its pass count depend on the order of the roads: roads listed along a long chain can let it finish in very few passes.
- Module D's list-scan baseline is O(n·q): on a tier-L case with a backlog of about 2,000 alarms one run makes millions of comparisons. `alarms --check` therefore runs it only on cases with up to 1,000 alarms; larger cases are checked with `check_dispatch` and the bucket queue.
- Module D's bucket queue depends on priorities being a small fixed range (1–10). With an open range of priorities it would need one queue per value, and the binary heap would be the choice.
- The fault-injection tests cover four faults (one line each). They show that our checks catch those bugs, not that the checks catch every possible bug.
- The harness cannot stop a run in the middle: a run is recognised as DNF only after it ends (or skipped in advance when the fit of the smaller sizes predicts more than 5 minutes). A run that hangs must be stopped by hand.
- Memory is not measured for rows whose median run is over 5 s, nor for the plain recursion, so the memory fits of those algorithms use only the faster sizes.
- `tracemalloc` counts Python allocations only. All our data structures are Python objects or `array`s, so this covers them, but it does not see memory used inside C libraries.
- Times are wall-clock times on one laptop; background programs add noise, which the median and IQR of 5 runs reduce but do not remove.
- The campaign does not play the rescue windows of Section 7.4: Module C is not one of our modules.
- The campaign plays one truck trip per day from the HQ and loads the truck independently of the route (the statement links them only through whether the trip is made). The cargo is not carried from one day to the next.
- Module E's plain-recursion baseline stops with DNF on master report pairs in the campaign, as it does in the experiments, so only the DP gives a distance there.
