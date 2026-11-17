# 3. Module A — Relief inventory

*Draft section for the final report. Author: Maham Anjum (24I-0053).*

## 3.1 Problem

Each morning the relief truck leaves the HQ with a set of crates. Every crate has a category (0 Food to 4 Rare), an integer weight wᵢ between 1 and 20, a value vᵢ, an expiry hour and a serial number. The truck can carry total weight W. The decision is which crates to load: a set of indivisible crates of total weight at most W with the largest total value. This is the 0/1 knapsack problem, with n crates and capacity W.

During the seven-day campaign the values change by day. The value of the day is floor(base value × multiplier): tool crates count twice on day 2, food crates twice on day 3 and medicine crates three times on day 5. Module A takes the values of the day as input, so the same code serves every day.

## 3.2 Algorithms

**Primary: dynamic programming, O(n·W) time.** The algorithm keeps one row best[0..W], where best[c] is the largest value reachable with total weight at most c using the crates processed so far. For crate i it updates the row from c = W down to c = wᵢ:

best[c] ← max(best[c], best[c − wᵢ] + vᵢ).

Going downwards means best[c − wᵢ] still refers to the row before crate i, so no crate is used twice. After the last crate, best[W] is the optimum.

A 1-D row does not remember which crates were taken. For the traceback the algorithm also stores, for each crate, a bit set of W + 1 bits (a Python integer). Bit c is set when crate i improved best[c]. Walking the crates backwards from c = W, a set bit means crate i is in the load and c decreases by wᵢ. Memory is W + 1 integers for the row plus n·(W + 1) bits for the table, eight times less than a full table of booleans stored as bytes. The code checks that the value of the rebuilt load equals best[W].

**Tie rule.** A crate replaces the current best only when it is strictly better. Among several optimal loads the DP therefore keeps the one built from earlier crates. The output lists crate ids in ascending order, so every run gives the same answer.

**Baseline: greedy by ratio, O(n log n).** Crates are sorted by ratio vᵢ/wᵢ in descending order with a bottom-up merge sort. Following Section 4.4 of the project statement, ratios are compared exactly by cross-multiplication (vₐ·w_b against v_b·wₐ), never as floats, and ties are broken by crate_id ascending. The greedy then scans the order once and loads every crate that still fits. It keeps scanning after a crate does not fit, so smaller crates later in the order can still be loaded.

The greedy is fast but not optimal. One crate with a high ratio can take space that two lower-ratio crates would fill better. With crates (5, 50), (5, 50), (6, 66) and W = 10, the greedy takes only the third crate (ratio 11, value 66), while the DP takes the first two (value 100). Trap case 47 of every group is built around this weakness.

## 3.3 Invalid and infeasible input

Before running, `plan_load(case)` calls `require(case, "A")`, so a case whose crate data failed validation is refused with `InvalidInputError`. The algorithms also check their own arguments. A negative or non-integer capacity, a weight below 1, a negative value, duplicate crate ids or a values list of the wrong length raise `InvalidInputError`. Floats are rejected as multipliers, because floor of a float product can be off by one. Capacity 0, an empty crate list and a truck too small for every crate are valid inputs: they return an empty load with a note (for example "no crate fits (insufficient capacity)"), not an error and not a crash.

## 3.4 Operation counts

Both algorithms count operations of the selection-and-tabulation family. Preprocessing is counted separately.

| Algorithm | Counter | Meaning |
|---|---|---|
| DP | cells | table cells computed: one per crate i and capacity c from W down to wᵢ |
| DP | items | crates examined |
| Greedy | comparisons | key comparisons in the merge sort (preprocessing) |
| Greedy | moves | element placements in the merge sort (preprocessing) |
| Greedy | items | crates examined in the selection scan |

For the DP, cells = Σ max(0, W − wᵢ + 1), which grows as n·W. For the greedy, moves = n·⌈log₂ n⌉ for the merge sort.

## 3.5 Testing

The tests are in `tests/unit/test_inventory.py` and `tests/integration/test_inventory_master.py`. The reference method, exhaustive search over all 2ⁿ subsets, is in `tests/reference/brute_force.py`, separate from the submitted implementation.

- **Reference comparison.** On 400 random instances with n ≤ 12 and W ≤ 60 (seed 10), the DP value equals the exhaustive-search optimum every time.
- **Tier-S claims.** When the master dataset is present, the DP value must equal `cargo_opt`, the optimum the case authors computed by exhaustive search, on every tier-S case. `python -m src.main load --claims` prints the same comparison.
- **Trap 47.** On every trap-47 case of the master dataset both loads must pass the invariant check, the DP must never be worse than the greedy, and the greedy must lose on at least one case.
- **Invariants.** Every output of both algorithms is checked with `check_load`: each crate id exists and appears once, the reported totals are right, and the total weight is at most W. The check runs on 100 random instances, on the seed-10 samples of all four tiers, and in the `load` command.
- **Ordering.** Ratio order is tested for exact ties (20/2 = 30/3, broken by id) and for a pair that floats cannot separate (10¹⁶+1 over 10¹⁶ against 1 over 1).
- **Boundary and malformed input.** Empty crate list, capacity 0, nothing fits, everything fits, exact fit at capacity, and seven kinds of invalid argument.
- **Values of the day.** Floor of the multiplied value, rejection of float multipliers, and a case where the day-5 medicine bonus changes the chosen load.
