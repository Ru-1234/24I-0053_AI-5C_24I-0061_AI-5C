# Prediction log

Rule: each entry is written and committed before its experiment runs. After the run, the "Outcome" part is added in a later commit.

Each entry records:
- the date and time
- the experiment
- the algorithm expected to win
- a numerical prediction with a tolerance
- the reasoning

The experiments, their inputs and sizes are fixed in `src/bench/plan.py` (`python -m src.main bench --list`). Times are the median of 5 runs on the machine in `results/environment.txt`. "Slope" is the exponent of a log-log least-squares fit; "base" is the growth factor per size step of a semi-log fit.

Numbers we already had before writing these entries (from earlier commits, not from these experiments):
- Day 3, case 1-49 (68,127 symbols): KMP about 135.8k comparisons per phrase; naive 135,902 / 270,399 / 535,216 / 794,575 / 1,297,619 / 2,468,860 for phrase lengths 2–40; KMP 207 ms vs naive 1,317 ms for all six; edit-distance DP 82,368 cells in 52 ms.
- Day 4, case 3-48 (V 1,844, E 2,194): Dijkstra 4,388 relaxations in 11.4 ms; Bellman-Ford 370 passes, 1,623,560 relaxations in 504.5 ms.
- From these: about 0.25 µs per symbol comparison, 0.63 µs per DP cell, 2.6 µs per Dijkstra relaxation (heap work included), 0.31 µs per Bellman-Ford relaxation.

---

## P1 · A1-n — knapsack DP vs greedy, n and W grow together

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** first n pooled crates from case 1-40 on, n = 100, 200, 400, 800, 1,600; W = 40 % of their total weight.
- **Expected winner:** greedy is faster at every size; DP gives the optimum.
- **Predictions:**
  - DP cells ≈ 4.2 n² (about 10.7 million at n = 1,600), ±15 %. Log-log slope of cells 2.00 ± 0.05.
  - DP time slope 2.0 to 2.4. DP time at n = 1,600 about 2 s, within a factor of 3 (0.7 to 6 s).
  - Greedy time slope 1.1 ± 0.15; about 15 ms at n = 1,600, within a factor of 3. Greedy merge-sort comparisons ≈ n log₂ n − n (about 15,400 at n = 1,600), ±10 %.
  - DP / greedy time ratio at n = 1,600 about 150×, between 50× and 500×.
  - Greedy value ≥ 99.5 % of the DP value at every size.
  - DP memory slope 1.8 to 2.1 (the traceback bit table has n·(W + 1) bits).
- **Reasoning:** crate weights are 1–20 (mean about 10.5), so W ≈ 0.4 × 10.5 n = 4.2 n and the DP computes about n·W = 4.2 n² cells. The time may grow faster than the cells because each improvement does `bits |= 1 << c` on a Python integer of up to W bits, which costs more as W grows. Greedy is a merge sort plus one scan, O(n log n). With hundreds of small crates, the greedy loses at most about one crate's value against the optimum, which is small compared with the total value.

## P2 · A2-W — knapsack DP vs greedy, W grows, n fixed

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** the same 1,600 pooled crates; W = total weight // d for d = 32, 16, 8, 4, 2 (W from about 525 to about 8,400). The fit uses W as x.
- **Expected winner:** greedy, by a margin that grows with W.
- **Predictions:**
  - DP cells slope in W 1.00 to 1.03 (cells = Σ (W − wᵢ + 1) ≈ n·(W − 10)).
  - DP time slope 1.0 to 1.3.
  - Greedy operation counts identical at every W (slope 0 exactly); greedy time slope 0.0 ± 0.15.
  - DP memory slope in W 0.9 to 1.1.
- **Reasoning:** this isolates the pseudo-polynomial factor: the DP is linear in W, and W is a number, not an input length. Greedy uses W only in the "does it still fit" test of its scan, so its sort and its scan do the same work at every W. Any time slope above 1 comes from the big-integer bit sets (as in P1).

## P3 · B1-deep — Dijkstra vs Bellman-Ford vs BFS on deep corridor maps

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** `synthetic_network(V, extra=0.5, window=8, seed=10)`, V = 1,000 to 16,000, E = 1.5 (V − 1), all roads open, source 0.
- **Expected winner:** Dijkstra over Bellman-Ford at every size, by a growing margin; BFS fastest (it solves the easier fewest-roads problem).
- **Predictions:**
  - Dijkstra relaxations = 2E exactly at every size (every location is reached and scanned once). Time slope 1.05 to 1.20 (the log V of the heap). Time at V = 16,000 about 0.1 s, between 0.04 and 0.3 s.
  - Bellman-Ford passes about V / 10, between V / 30 and V / 5. Relaxation slope 2.0 ± 0.1, time slope 2.0 ± 0.15. Time at V = 16,000 about 24 s, between 8 and 60 s (no DNF).
  - Bellman-Ford / Dijkstra time ratio at V = 16,000 about 240×, within a factor of 3.
  - BFS edges = 2E exactly; time slope 1.0 ± 0.1.
- **Reasoning:** each location hangs off one of the 8 before it, and extra roads reach at most 16 back, so a cheapest route from location 0 to the far end needs hundreds or thousands of roads. Roads are shuffled before numbering, so one Bellman-Ford pass carries the correct distances only about 1.7 roads further along a route on average (the expected length of a run of steps that happen to come in the right order). Passes ≈ depth / 1.7, and each pass costs 2E relaxations, so the total is about 0.3 V². Day 4's trap 48 (370 passes for V = 1,844) points the same way.

## P4 · B2-shallow — the same on shallow random maps

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** `synthetic_network(V, extra=0.5, window=None, seed=10)`, V = 1,000 to 16,000.
- **Expected winner:** Dijkstra, but only by a small factor; at V = 1,000 it may be a near tie.
- **Predictions:**
  - Bellman-Ford passes between 8 and 30 at every size, growing slowly (like log V). Relaxation slope 1.05 to 1.25.
  - Bellman-Ford / Dijkstra time ratio at V = 16,000 between 1.5× and 6×; at V = 1,000 between 0.7× and 2× (a crossover in favour of Bellman-Ford is possible at the smallest size).
  - Dijkstra and BFS: same counts and slopes as in P3.
- **Reasoning:** a random recursive tree with random extra roads has depth of a few tens, so Bellman-Ford needs few passes. One Dijkstra relaxation costs about 8 times a Bellman-Ford relaxation in our code (2.6 µs vs 0.31 µs on Day 4: heap pushes and pops are Python-level). With about 10–20 passes, the two end up close. P3 and P4 together show that Bellman-Ford's cost depends on the map's depth, not only on V and E.

## P5 · D1 — binary heap vs list scan (Module D, code added on Day 6)

- **Written:** 2026-11-20, 10:20 PKT, before Module D exists and before any experiment run.
- **Experiment:** first n pooled alarms from 1-40 on, n = 1,000 to 16,000; one alarm released per tick, the most urgent present first.
- **Expected winner:** the binary heap, by a margin that grows with n.
- **Predictions:**
  - List-scan comparisons slope 1.7 to 2.0; about n² / 6 (about 43 million at n = 16,000), within a factor of 2. Time at n = 16,000 about 3.5 s, between 1 and 10 s.
  - Heap comparisons slope 1.0 to 1.2; about 2 n log₂(n / 6) (about 365,000 at n = 16,000), within a factor of 2. Time at n = 16,000 about 0.2 s, between 0.05 and 0.6 s.
  - List-scan / heap time ratio at n = 16,000 about 15×, between 5× and 50×.
- **Reasoning:** our Iteration 1 generator places alarms at about 1.2–1.8 per tick (other groups' generators may differ) while one is released per tick, so a backlog builds up: about a third of a case's alarms are waiting at its end, and pooling (each case starts one tick after the previous one ends) carries the backlog over. The average queue length is then about n / 6. The list scan looks at the whole queue for every release (about n²/6 comparisons); the heap does about 2 log₂(queue) per push/pop. The uncertainty is large because the master's 75 groups may spread their ticks differently, and because Module D's exact counting rule is fixed on Day 6.

## P6 · E1-typical — KMP vs naive phrase search on ordinary logs

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** first n symbols of the logs pooled from 1-40 on, n = 25,000 to 400,000; the six phrases of 1-40, all six per run.
- **Expected winner:** neither: we predict a near tie, with naive possibly slightly faster.
- **Predictions:**
  - KMP comparisons ≈ 6.2 n in total (six phrases), ±10 %; naive comparisons within 0.9× to 1.5× of KMP's.
  - Naive / KMP time ratio between 0.8 and 1.5 at every size.
  - Both slopes 1.00 ± 0.03 (comparisons and time). Failure-function comparisons the same at every n (≤ 2 × 86 = 172): preprocessing is negligible.
  - KMP time at n = 400,000 about 0.6 s, between 0.3 and 1.2 s.
- **Reasoning:** on a log that looks random over 38 symbols, a window rarely matches beyond its first symbol, so the naive search also makes only about n (1 + 1/38 + …) comparisons per phrase, the same as KMP. KMP's advantage needs long partial matches, which ordinary logs do not have. Planted phrase copies push naive up a little, hence the upper tolerance of 1.5.

## P7 · E1-nearmiss — KMP vs naive on the trap-49 log

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** first n symbols of the log of 1-49, n = 4,000 to 64,000; its six phrases.
- **Expected winner:** KMP, by a factor that stays about constant across n.
- **Predictions:**
  - KMP comparisons ≈ 12.0 n in total, ±5 % (about 2 n per phrase, its worst case).
  - Naive comparisons ≈ 80.8 n in total, ±8 %; naive / KMP comparison ratio 6.75 ± 0.5 at every size.
  - Naive / KMP time ratio 6.4 ± 1.5. At n = 64,000: KMP about 0.19 s, naive about 1.2 s (each ±40 %).
  - Both slopes 1.00 ± 0.05.
- **Reasoning:** these are the Day 3 per-symbol counts on the full log (KMP 815k and naive 5.50 million comparisons for 68,127 symbols). The log is at least 90 % one short repeated block, so every prefix has about the same per-symbol cost and both algorithms stay linear in n; only the constant differs. The tolerance on the small sizes is wider because the first few thousand symbols may include the non-repeating 10 %.

## P8 · E2-dp — edit-distance DP

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** prefixes of length m of the pooled report_a and report_b from 1-40 on, m = 64 to 1,024.
- **Predictions:**
  - Cells = m² exactly (4,096 / 16,384 / 65,536 / 262,144 / 1,048,576); slope 2.000.
  - Time slope 1.95 to 2.10; time at m = 1,024 about 0.66 s, between 0.3 and 1.3 s.
  - Memory slope 1.9 to 2.0; about 4.2 MB at m = 1,024 (4-byte cells), within ±30 %.
  - Traceback steps ≤ 2m (preprocessing-free, linear).
- **Reasoning:** the table has one cell per pair of positions and stores every row (array of 4-byte unsigned ints) for the traceback. Day 3 measured about 0.63 µs per cell.

## P9 · E2-rec — plain recursion vs DP (exponential baseline)

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** the first m symbols of each report of 1-49, m = 6 to 12 (consecutive sizes, semi-log fit), recursion with no call budget; the DP on the same prefixes.
- **Expected winner:** DP, by more than a factor of 100,000 at m = 11.
- **Predictions:**
  - Recursion calls exactly 13,483 / 72,958 / 398,593 / 2,193,844 / 12,146,179 / 67,570,078 / 377,393,953 for m = 6 … 12 (tolerance 0).
  - Semi-log base of the calls 5.45 ± 0.1 per extra symbol on each report (the limit for large m is 3 + 2√2 ≈ 5.83).
  - Time 0.3 to 0.8 µs per call: m = 11 takes 20 to 55 s; m = 12 takes 115 to 300 s, so it finishes but is close to the DNF limit (we give it a 30 % chance of DNF on a slower laptop). Base of the time fit 5.45 ± 0.3.
  - If m = 12 is DNF, the fit of m = 6 … 11 predicts it at about 5.5 × the m = 11 time.
- **Reasoning:** the code always makes the three recursive calls, whatever the symbols, so the number of calls depends only on the lengths: C(i, j) = 1 + C(i−1, j−1) + C(i−1, j) + C(i, j−1), C(0, j) = C(i, 0) = 1. We computed these counts from the recurrence by hand arithmetic (a formula, not a run of the algorithm). Day 3's "8 + 8 symbols ≈ 400,000 calls" matches C(8, 8) = 398,593.
- **Clash:** Section 7.3 asks for geometric sizes; for an exponential algorithm doubling the size (6, 12, 24, …) gives one usable point after 6, since m = 24 would take years. We use consecutive sizes and a semi-log fit, which is what Section 7.3 prescribes for exponential growth.

## P10 · E3 — Huffman vs fixed 6-bit code

- **Written:** 2026-11-20, 10:20 PKT, before any experiment run.
- **Experiment:** the same pooled logs as P6, n = 25,000 to 400,000.
- **Expected winner:** Huffman on size (fewer bits); a tie on time.
- **Predictions:**
  - Symbols counted = n for both (exact). Huffman merges = (distinct symbols − 1) ≤ 37 at every n.
  - Huffman saves 15 % of the fixed code's 6n bits, between 8 % and 22 %, about the same (±3 points) at every size.
  - Both time slopes 1.00 ± 0.05; Huffman / fixed time ratio between 1.0 and 1.3.
- **Reasoning:** a near-uniform log over 38 symbols has entropy log₂ 38 ≈ 5.25 bits, 12.5 % below 6 bits; uneven symbol use in the pooled logs saves a little more. The trap-49 log saved 82.9 % on Day 3, but it is not in this pool. Both codes spend almost all their time counting the n symbols (collections.Counter, the same O(n) pass in both); the tree for at most 38 symbols costs microseconds, so the times are nearly equal.

---

## Outcomes

(Added after the runs, in a later commit: what we got wrong and why.)
