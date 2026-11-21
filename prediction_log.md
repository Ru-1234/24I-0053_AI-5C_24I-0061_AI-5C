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

Added after the runs. The predictions above are unchanged. The runs were done on 2026-11-20 in the evening, on the machine in `results/environment.txt`, with `python -m src.main bench --run all` (109 rows, all OK, no DNF, 1,456 s in total). P1–P10 had already been committed (0c709e7, 20 Nov morning). All numbers are from `results/results.csv` and `results/tables.md`. "Held" means the result was inside the predicted range, "missed" that it was outside it.

### P1 · A1-n — outcome
- Held: DP cells 4.21–4.36 n² (10,896,549 at n = 1,600, predicted about 10.7 million). Cells slope 1.991 [1.973, 2.008].
- Held: DP time slope 2.067 [1.937, 2.198]. DP time at n = 1,600: 4.02 s (predicted about 2 s, range 0.7–6 s).
- Held: Greedy time slope 1.043 (the 95 % CI is wide, [0.19, 1.90], because n = 400 was a slow outlier). Greedy at n = 1,600: 13.2 ms (range 5–45 ms). Merge-sort comparisons 15,378 against n log₂ n − n = 15,430.
- Held: DP / greedy time ratio at n = 1,600: 305× (range 50×–500×).
- Held: Greedy value ≥ 99.89 % of the DP value at every size (it lost 4, 1, 1, 9, 4 value points).
- Missed: DP memory slope 1.43 [1.25, 1.61], not 1.8–2.1.
- **What we got wrong:** the memory. At n = 1,600 the measured 1.53 MiB is close to the n·(W + 1) bits of the traceback table (1.36 MB). At small n, other allocations that do not grow with n·W (the value row, Python int objects per row) are a large part of the total, which flattens the slope. The time was also about 2× our central guess; the slope above 2 that we expected from the big-integer bit sets did appear (2.07).

### P2 · A2-W — outcome
- Held: DP cells slope 1.006 [1.002, 1.010]. Cells = n·(W − 10) to within 0.1 % at every W.
- Held: DP time slope 1.288 [1.070, 1.506] (range 1.0–1.3).
- Held: Greedy counts identical at every W (slope 0.000 exactly). Greedy time slope −0.070 [−0.37, 0.23].
- Missed: DP memory slope 0.75 from 4 sizes (range 0.9–1.1). The largest W (5.6 s per run) has no memory value because of the 5-second rule, so this is not a growth claim.
- Extra: greedy found the optimum at d = 32, 16, 8 and 4, and lost 8 value points at d = 2.
- **What we got wrong:** the memory slope, for the same reason as in P1: a fixed part of the memory hides the n·W part at small W. The time slope is near the top of our range, again because the bit sets get longer as W grows.

### P3 · B1-deep — outcome
- Held: Dijkstra relaxations = 2E exactly at every size. Time slope 1.099 [0.853, 1.346]. Time at V = 16,000: 0.107 s (range 0.04–0.3 s).
- Held: Bellman-Ford passes 79, 142, 309, 578, 1,158, about V / 13 (range V / 30 to V / 5). Map depth / passes = 1.59–1.75, close to the 1.7 roads per pass in our reasoning. Relaxation slope 1.977 [1.911, 2.044]. Time slope 2.005 [1.954, 2.055]. Time at V = 16,000: 14.2 s (range 8–60 s), no DNF.
- Held: Bellman-Ford / Dijkstra time ratio at V = 16,000: 133× (range 80×–720×).
- Held: BFS edges = 2E exactly. Missed: BFS time slope 1.22 [0.93, 1.51], outside 1.0 ± 0.1.
- **What we got wrong:** the BFS time slope. The BFS times are 0.65 to 20 ms, so the smallest sizes are the most affected by timer and clock-speed noise; its operation count grows exactly linearly. Bellman-Ford did about 0.22 V² relaxations, not 0.3 V², because it needed fewer passes than V / 10.

### P4 · B2-shallow — outcome
- Held: Bellman-Ford passes 8, 13, 10, 10, 12 (range 8–30). Relaxation slope 1.079 [0.799, 1.360].
- Held: Ratio at V = 1,000: 0.80× (range 0.7×–2×). Bellman-Ford was already faster there.
- Missed: Ratio at V = 16,000: 0.84× (range 1.5×–6×). **Bellman-Ford was faster than Dijkstra at 4 of the 5 sizes** (0.65×–0.96×; Dijkstra won only at V = 2,000, 1.87×).
- Held: Dijkstra and BFS counts = 2E exactly. Dijkstra time slope 1.171 (within P3's 1.05–1.20).
- **What we got wrong:** we assumed that one Dijkstra relaxation costs about 8 Bellman-Ford relaxations. Here it cost 7–15 (2.5–4.4 µs against 0.23–0.39 µs). The relaxation count hides the heap work. On the same seed-10 maps, Dijkstra makes 5.7–8.7 heap comparisons per relaxation on the random maps against 2.3–2.5 on the corridor maps (counts from the same code; they do not depend on the machine). On a corridor map the heap only holds a narrow band of locations near the frontier. On a random map the frontier spreads over the whole map at once, so the heap is large and every push and pop costs more, growing like log V. With only 10–12 passes, Bellman-Ford's cheap scans then win. The prediction for P3 (deep maps) held. So the choice between the two depends on the depth of the map, as P3 and P4 together were meant to show, but the crossover is on the other side of what we predicted for shallow maps.

### P5 · D1 — outcome
- Missed: List-scan comparisons slope 2.014 [2.005, 2.023], just above the predicted 1.7–2.0. Held: Count about n² / 6 × 1.13 (48.1 million at n = 16,000, predicted about 43 million, within a factor of 2). Held: Time at n = 16,000: 8.36 s (range 1–10 s; central guess 3.5 s).
- Held: Heap comparisons slope 1.174 [1.147, 1.201]. Count 423,899 at n = 16,000 (predicted about 365,000). Held: Time 0.195 s (range 0.05–0.6 s).
- Held: List-scan / heap time ratio at n = 16,000: 42.8× (range 5×–50×; central guess 15×).
- **What we got wrong:** the backlog does not level off: the peak queue is 36.5–37.2 % of n at every size, so the queue grows in proportion to n and the list scan is fully quadratic (slope slightly above 2, not below). The large ratio comes from that and from the list scan's Python-level loop costing more per comparison (174 ns) than the heap (461 ns per comparison, but 113 times fewer comparisons).

### P6 · E1-typical — outcome
- Held: KMP comparisons 6.23–6.34 n (predicted 6.2 n ± 10 %). Held: Naive comparisons 1.015–1.018 × KMP's (range 0.9–1.5).
- Naive / KMP time ratio 1.52, 1.22, 1.44, 1.19, 1.05: held at 4 sizes, missed at n = 25,000 (1.52 > 1.5).
- Held: Comparison slopes 1.005 and 1.004; KMP time slope 1.027. Missed: Naive time slope 0.918 [0.830, 1.006].
- Held: Failure-function comparisons 85 at every n (bound 172). Held: KMP time at n = 400,000: 0.415 s (range 0.3–1.2 s).
- **What we got wrong:** the winner. The counts are a tie, as predicted (naive makes only 1.6 % more comparisons), but KMP was faster at every size (5–52 %), where we thought naive might be slightly faster. With equal counts the difference is the cost per comparison in our Python code: naive restarts its inner loop at every start position (`j = 0`, the `j < m` test and the `s + j` index), which costs more per comparison (171–231 ns) than KMP's single loop (141–174 ns). Naive's per-comparison time fell as n grew, which also gave its time slope below 1. We think this comes from clock-speed changes (Turbo Boost, see Section 5.6 of the report draft) and short runs at the small sizes, but we did not measure it separately.

### P7 · E1-nearmiss — outcome
- Held: KMP comparisons 11.94–11.97 n (predicted 12.0 n ± 5 %). Held: Naive 78.6–80.8 n (predicted 80.8 n ± 8 %). Held: Comparison ratio 6.58–6.75 (6.75 ± 0.5).
- Time ratio 8.09, 5.61, 6.06, 6.87, 7.68: held at 4 sizes, missed at n = 4,000 (8.09 > 7.9).
- Missed: Absolute times at n = 64,000: KMP 0.083 s (predicted 0.19 s ± 40 %), naive 0.635 s (predicted 1.2 s ± 40 %). Both about 2× faster.
- Held: Naive time slope 0.958; comparison slopes 1.001 and 1.010. Missed: KMP time slope 0.943 (just below 0.95).
- **What we got wrong:** the absolute times. We took them from Day 3's `radio` command (0.25 µs per comparison), which times one run with the garbage collector on and no warm-up. The harness (warm-up, gc off, median of 5) measured 0.11–0.17 µs per comparison. The counts, which do not depend on the machine, matched to within 3 %.

### P8 · E2-dp — outcome
- Held: Cells = m² exactly (4,096 … 1,048,576); slope 2.000.
- Held: Time slope 2.047 [1.883, 2.211]. Time at m = 1,024: 0.412 s (range 0.3–1.3 s; central guess 0.66 s).
- Missed: Memory slope 1.864 [1.774, 1.953], just below 1.9–2.0. Held: Memory at m = 1,024: 4.36 MB (predicted 4.2 MB ± 30 %).
- Held: Traceback steps 67 … 1,080, at most 2m.
- **What we got wrong:** a slightly low memory slope, from a fixed part again: 6.2 bytes per cell at m = 64 falling to 4.2 bytes per cell (the 4-byte array cells) at m = 1,024. Per cell, the DP took 0.29–0.39 µs, half the 0.63 µs we had from Day 3 (same reason as in P7).

### P9 · E2-rec — outcome
- Held: Recursion calls exactly 13,483 / 72,958 / 398,593 / 2,193,844 / 12,146,179 / 67,570,078 / 377,393,953 (tolerance 0 held).
- Held: Semi-log base of the calls 5.513 [5.479, 5.547] (5.45 ± 0.1).
- Missed: Time per call 0.20–0.30 µs (predicted 0.3–0.8 µs). m = 11: 13.4 s (predicted 20–55 s). m = 12: 113.6 s (predicted 115–300 s, just below). m = 12 finished; it did not go DNF.
- Held: Time base 5.735 [5.291, 6.216] (5.45 ± 0.3; at the top of the range). The fit of m = 6 … 11 predicts 82 s for m = 12 against 113.6 s measured (hold-out error 27.7 %). The time per call at m = 12 (0.30 µs) was higher than at m = 6–11 (0.20–0.28 µs), and m = 11 had a large IQR (3.8 s), so the laptop's speed was not steady during these long runs.
- Held: DP faster by 202,660× at m = 11 (predicted more than 100,000×) and 749,974× at m = 12.
- **What we got wrong:** only the speed per call (about 2× faster than our guess, as in P7–P8). The exponential growth itself was exact.

### P10 · E3 — outcome
- **Change since this prediction:** P10 was written at 10:20 PKT on 20 Nov, when both codes counted symbols with `collections.Counter`. Later that day, before any experiment ran, commit a2e0065 replaced it with our own counting loop (`_frequencies`) and replaced `sorted()` with our own insertion sort for Huffman's leaves (Section 7.1 of the statement). So the "time is spent in collections.Counter" reasoning is out of date. Both codes still share the same counting pass, so the prediction that the times are nearly equal still applied; only the absolute times changed (our loop: about 170 ns per symbol at n = 400,000). The Counter version was never timed, so we cannot give its numbers.
- Held: Symbols counted = n for both. Held: Huffman merges = 37 at every n (38 distinct symbols).
- Huffman saves 17.95 %, 17.71 %, 22.39 %, 20.89 %, 19.42 % of the fixed code's bits: held (inside 8–22 %) at 4 sizes, missed at n = 100,000 (22.39 %). Missed: the spread is 4.7 points, more than ±3.
- Held: Fixed-code time slope 0.988. Missed: Huffman time slope 0.931 [0.756, 1.106].
- Huffman / fixed time ratio 1.27, 1.06, 0.98, 0.99, 1.07: held at 3 sizes, missed at 100,000 and 200,000 (0.98, 0.99, just below 1.0; the two codes were equal within their IQRs).
- **What we got wrong:** the savings change more with n than we expected. Each size adds logs of different cases to the pool, and the cases of different groups use the 38 symbols more or less evenly. At n = 25,000 the Huffman tree work (about 470 insertion-sort comparisons and 37 merges, the same at every n) is still visible (ratio 1.27); from n = 50,000 on it disappears into the counting pass, as predicted.

### Summary: what we got wrong
1. **Shallow maps (P4):** Bellman-Ford beat Dijkstra at 4 of 5 sizes. Counting relaxations hid the heap work per relaxation, which is 2.4–3.6× larger on random maps than on corridor maps.
2. **Phrase search on ordinary logs (P6):** equal comparison counts as predicted, but KMP won on time because naive's restarted inner loop costs more per comparison in Python.
3. **Absolute speeds (P7, P8, P9):** about 2× faster than our guesses, because those guesses came from single, gc-on timings of the CLI commands on Days 3–4.
4. **Memory slopes (P1, P2, P8):** lower than the table size suggests, because a fixed part of the allocations matters at the small sizes; at the largest size the measured memory matches the table.
5. **The D1 backlog (P5)** grows in proportion to n (about 37 % of n at the peak), so the list scan is fully quadratic, and its gap to the heap (43×) was near the top of our range.
6. **Every operation-count prediction that was exact by construction held exactly:** DP cells (n·(W − 10), m²), Dijkstra and BFS = 2E, the recursion's call counts, symbols = n.
