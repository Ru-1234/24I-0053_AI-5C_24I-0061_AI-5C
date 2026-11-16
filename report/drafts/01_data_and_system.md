# Data and System Design: Loader and Validation Layer

## Data

The engine reads only the master dataset, release **master_release_v1** (12 November 2026). The release merges the accepted Iteration 1 cases of 75 groups: 3,622 cases in total (tier S 1,429, tier M 1,461, tier L 440, tier X 292). It is distributed as one CSV file per table (342 MB, the largest table 3.19 million alarm rows), with a SHA-256 checksum for every file. The group verified all checksums and recorded them in `data/DATASET_VERSION.txt`.

Master order is the row order of `cases.csv`. A sample of *N* cases of a tier takes the cases of that tier at positions *s* mod 7, *s* mod 7 + 7, … in master order. With the group seed *s* = 10, these are positions 3, 10, 17, …

**Table 1.** First five sample cases of each tier (seed 10).

| Tier | case_ids | Size range in the sample |
|---|---|---|
| S | 1-03, 1-10, 1-17, 2-04, 2-11 | 8–10 crates, V 7–12 |
| M | 1-23, 1-30, 1-37, 2-24, 2-31 | 47–144 crates, V 41–131 |
| L | 1-43, 2-44, 3-45, 6-40, 7-41 | 570–1,118 crates, V 506–1,213 |
| X | 1-49, 3-48, 6-47, 8-46, 9-49 | one case of each trap type (46–49) |

Four properties of the release shaped the loader:
1. Every table carries two extra columns, `group_no` and `orig_case_id`.
2. Every table is grouped by `case_id` in the order of `cases.csv`.
3. Some groups number closure waves from 0 and others from 1.
4. Group 46 provides three to six report pairs per case instead of one.

The validation layer reports **zero issues in all 3,622 cases**, so every case can be used by Modules A, B, D and E.

## Loader

The loader accepts a CSV folder or a workbook. It has three entry points:
- `load_index` reads only the cases table (master order and tiers) and is used to pick samples.
- `load(case_ids=…)` reads only the requested cases into memory.
- `iter_cases` streams every case one at a time, using the fact that each table is grouped in cases order. Checking all 3,622 cases takes about 23 seconds with a peak memory of 33 MB.

By default the loader reads only the tables the group's modules use. Windows and the Module G/H/I tables are skipped unless requested.

The loader checks that every required table and column exists; extra columns are ignored. A missing file or column is the only fatal error. Every cell is parsed as an exact integer or as text: the string `"12.0"` is accepted as 12, while `"12.5"` and empty cells are rejected.

Rows are sorted by their id column, so input order does not matter. Radio-log parts are joined in part order. Closure waves are kept in ascending `wave_no` order, so wave *i* is the *i*-th wave in that order, whether a group numbered waves from 0 or from 1. When a case has several report pairs, all pairs are kept and the first pair in file order is used as the case's report pair; this decision is recorded in the README.

A cell that cannot be parsed does not stop the program. It becomes an `Issue` on its case, tagged with the data part it belongs to.

## Validation Layer

The validation layer checks the assumptions the algorithms rely on.

**Table 2.** Checks of the validation layer.

| Data part | Checks | Algorithm assumption protected |
|---|---|---|
| crates | ids 1..n, category 0–4, weight 1–20, value 10–100, distinct serials, capacity ≥ 1 | DP table indexed by integer weight |
| network | ids 0..V−1, HQ is location 0, penalties in {0,1,2,4,6}, minutes 1–60, roads reference existing locations, no repeated road, targets are shelters/hospitals, waves numbered consecutively from 0 or 1 and disjoint, connected before closures | Dijkstra needs non-negative step costs; routes must use real roads |
| incidents | ids 1..m, priority 1–10, ticks start ≥ 0 and never decrease | One release per tick in urgency order |
| radio | log non-empty, parts 1..k, 38-symbol alphabet, six patterns of lengths 2–40, edit_bound ≤ len(a)+len(b) | KMP and Huffman work over the fixed alphabet |

Each module calls `require(case, module)` before it runs. If the data part that module needs has an issue, the call raises `InvalidInputError` with the reason. Problems in one data part do not block modules that do not use it.

The connectivity check uses an iterative search. A recursive depth-first search can nest as deep as the number of locations. Tier X networks have up to about 3,000 locations, and trap 48 has a path of more than 500 roads, so recursion could exceed Python's default limit of 1,000 frames.

## Testing of the Loader and Validation Layer

The loader and validation tests use a two-case fixture that was checked by hand. Each validation test changes one cell to break one rule, and checks that only the expected data part is flagged. The integration tests load the group's own Iteration 1 workbooks (tier S, tier M, traps 48 and 49) and require zero issues. Further tests reproduce the master-release format (extra columns, several report pairs, waves numbered from 0). They also check that streaming gives the same cases as in-memory loading, and that a table not grouped in cases order is rejected by the streaming reader but still read correctly by `load`. All 48 tests pass.