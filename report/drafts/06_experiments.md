# 6. Experiments and analysis

Data: `results/results.csv` (109 rows, one per algorithm and size). Figures: `results/plots/<experiment>.png`. Full comparison and fit tables: `results/tables.md`. Produced with `python -m src.main bench --run all` and `python -m src.main bench --report results/results.csv`, on the machine of Section 5.6. The method is in Section 5; the predictions (P1–P10) were committed before the runs, and their outcomes are in `prediction_log.md`.

All 109 rows finished with status OK: no output failed its check, and no run went over the 5-minute DNF limit. The longest single run was the plain recursion at m = 12 (113.6 s). The whole plan took 1,456 s (about 24 minutes), including the memory runs. Memory was not measured for the three rows whose median run was over 5 s (A2-W DP at W = 8,525, B1 Bellman-Ford at V = 16,000, D1 list scan at n = 16,000) or for the seven rows of the plain recursion (Section 5.5).

## 6.1 Overview

| Experiment | Primary vs baseline | Largest size | Primary | Baseline | Baseline / primary | Time slope (or base), primary / baseline |
|---|---|---|---|---|---|---|
| A1-n | knapsack DP vs greedy | n = 1,600, W = 6,820 | 4.02 s | 13.2 ms | 0.003× (greedy faster) | 2.07 / 1.04 |
| A2-W | knapsack DP vs greedy | W = 8,525 (n = 1,600) | 5.60 s | 12.3 ms | 0.002× (greedy faster) | 1.29 / −0.07 (in W) |
| B1-deep | Dijkstra vs Bellman-Ford (BFS) | V = 16,000 | 0.107 s | 14.2 s | 133× | 1.10 / 2.01 |
| B2-shallow | Dijkstra vs Bellman-Ford (BFS) | V = 16,000 | 0.210 s | 0.176 s | 0.84× (Bellman-Ford faster) | 1.17 / 1.03 |
| D1 | binary heap vs list scan | n = 16,000 | 0.195 s | 8.36 s | 42.8× | 1.07 / 1.96 |
| E1-typical | KMP vs naive | n = 400,000 | 0.415 s | 0.437 s | 1.05× | 1.03 / 0.92 |
| E1-nearmiss | KMP vs naive | n = 64,000 | 82.6 ms | 635 ms | 7.7× | 0.94 / 0.96 |
| E2-dp | edit-distance DP | m = 1,024 | 0.412 s | — | — | 2.05 |
| E2-rec | DP vs plain recursion | m = 12 | 0.15 ms | 113.6 s | 749,974× | base 1.40 / base 5.74 |
| E3 | Huffman vs fixed 6-bit | n = 400,000 | 71.5 ms | 66.7 ms | 0.93× | 0.93 / 0.99 |

For Module A the primary algorithm (DP) is meant to be slower: it buys the optimum. Greedy was within 0.11 % of the DP value at every size of A1 and A2.

## 6.2 Module A — knapsack DP vs greedy (A1-n, A2-W; Figures A1-n, A2-W)

**A1-n (n and W grow together).** The DP computed 4.21–4.36 n² cells (W = 40 % of the total weight ≈ 4.2–4.4 n, since the pooled crates weigh about 10.6 on average), with a cells slope of 1.991. Its time slope is 2.07 [1.94, 2.20], a little above the cell slope: each improvement updates a traceback bit set stored as a Python integer of up to W bits, and that costs more as W grows. Greedy's time grows almost linearly (slope 1.04; merge sort with 15,378 comparisons at n = 1,600, close to n log₂ n − n = 15,430). At n = 1,600 the DP took 4.02 s and greedy 13.2 ms (305×). Greedy's value was 99.89–99.99 % of the optimum (it lost 1 to 9 value points out of thousands).

**A2-W (W grows, n = 1,600 fixed).** This isolates the pseudo-polynomial factor. The DP's cells are n·(W − 10) to within 0.1 % (slope 1.006), and its time slope in W is 1.29 [1.07, 1.51]. Greedy did exactly the same work at every W (slope 0 in its counts, −0.07 ± 0.30 in time). Greedy found the optimum at four of the five capacities and lost 8 value points at W = 8,525.

**Memory.** The DP's memory slope was 1.43 in A1 (n = 1,600: 1.53 MiB, close to the n·(W + 1) bits of the traceback table, 1.36 MB) and 0.75 in A2 from four sizes. At small sizes, allocations that do not grow with n·W are a large part of the total, which lowers the slopes.

**Takeaway.** On master-sized trucks (W in the hundreds to a few thousand) the DP is fast enough (well under a second up to W ≈ 2,000) and exact. Its cost is linear in the number W, so a capacity in the tens of thousands would make greedy the only fast option, and greedy's loss on these pooled crates was tiny. On the trap-47 cases greedy is far worse (Day 2: 59 vs 100 on case 6-47).

## 6.3 Module B — Dijkstra vs Bellman-Ford vs BFS (B1-deep, B2-shallow)

**Deep corridor maps (B1).** Dijkstra and BFS each looked at every road from both ends (2E relaxations / edges, exactly). Bellman-Ford needed 79 to 1,158 passes (about V / 13) because the cheapest routes are deep (126 to 2,012 roads); each pass carries correct distances about 1.6–1.75 roads further along a route, since the roads are numbered in random order. Its relaxations grew with slope 1.98 and its time with slope 2.01 [1.95, 2.06], against 1.10 for Dijkstra. At V = 16,000 Bellman-Ford took 14.2 s and Dijkstra 0.107 s (133×).

**Shallow random maps (B2).** Bellman-Ford needed only 8–13 passes (map depth 8–11 roads), and it was **faster than Dijkstra at four of the five sizes** (Bellman-Ford / Dijkstra 0.65×–0.96×; only V = 2,000 went to Dijkstra, 1.87×). This was our largest miss (P4). The relaxation count hides Dijkstra's heap work. On the same seed-10 maps Dijkstra makes 5.7–8.7 heap comparisons per relaxation on the random maps, against 2.3–2.5 on the corridor maps. On a corridor map the frontier is a narrow band, so the heap stays small. On a random map the frontier covers the whole map at once, so the heap holds thousands of entries. One Dijkstra relaxation cost 2.5–4.4 µs here, against 0.23–0.39 µs for a Bellman-Ford relaxation. With about ten passes, the simple scans win.

**BFS** was the fastest of the three on both shapes (20–28 ms at V = 16,000). It answers the easier fewest-roads question, which is what Module B uses it for.

**Takeaway.** Bellman-Ford's cost depends on the depth of the map, not only on V and E: quadratic on deep maps, near-linear on shallow ones. Dijkstra's cost depends on V, E and the heap size. Dijkstra remains the right default for Module B: it is never far behind on shallow maps (at most about 1.5× slower here), it is up to 133× faster on deep ones, and the campaign maps include deep landslide and trap-48 maps (Day 4: case 3-48 needed 370 Bellman-Ford passes).

## 6.4 Module D — binary heap vs list scan (D1)

The pooled alarms build a backlog: one alarm is released per tick, but more arrive, and the peak queue was 36.5–37.2 % of n at every size. The list scan compares every waiting alarm at each release, so its comparisons grow as n² (slope 2.014, about 1.13 × n² / 6, 48.1 million at n = 16,000). The heap's comparisons grew with slope 1.17 (about 2 n log₂(n / 6) × 1.16, 423,899 at n = 16,000). In time: list scan slope 1.96 [1.84, 2.08], heap 1.07 [0.80, 1.33]. At n = 16,000 the list scan took 8.36 s and the heap 0.195 s (42.8×). The gap grows with n: 4.1× at n = 1,000, 14.1× at 4,000, 42.8× at 16,000. Both use the same memory (the alarm list and the queue).

**Takeaway.** With a backlog that grows with the number of alarms, the list scan is quadratic and unusable at tier-L sizes. The heap stays near n log n.

## 6.5 Module E — radio logs

**Phrase search on ordinary logs (E1-typical).** KMP and naive search made almost the same number of comparisons (naive 1.6 % more; about 6.3 per symbol for six phrases), because on these logs a window rarely matches beyond its first symbol. Both grew linearly (comparison slopes 1.005 and 1.004). KMP was nevertheless faster at every size, by 5–52 % (1.05× at n = 400,000). With equal counts, the difference is the cost per comparison in our Python code: the naive search restarts its inner loop at every start position. The failure function cost 85 comparisons at every size (preprocessing, negligible).

**Phrase search on the near-miss log (E1-nearmiss).** On the trap-49 log of case 1-49, KMP made 11.9–12.0 comparisons per symbol (its 2n-per-phrase worst case, never above it) and naive 78.6–80.8, a ratio of 6.6–6.75 at every size. The time ratio was 5.6–8.1× (7.7× at n = 64,000). Both stay linear (time slopes 0.94 and 0.96), because the log repeats one short block: only the constant differs, as predicted.

**Edit-distance DP (E2-dp).** Exactly m² cells (slope 2.000), time slope 2.05 [1.88, 2.21], 0.41 s at m = 1,024. Memory slope 1.86, 4.36 MB at m = 1,024 (about 4.2 bytes per cell: the whole table of 4-byte cells is kept for the traceback). The traceback took at most 2m steps (1,080 at m = 1,024).

**Plain recursion vs DP (E2-rec).** The recursion's calls matched our hand-computed counts exactly (13,483 at m = 6 to 377,393,953 at m = 12). The semi-log fit of the calls gives a base of 5.51 [5.48, 5.55] per extra symbol on each report (the limit is 3 + 2√2 ≈ 5.83), and the time fit a base of 5.74 [5.29, 6.22]. At m = 12 one run took 113.6 s, against 0.15 ms for the DP on the same reports (749,974×). The fit of m = 6 … 11 predicts 82 s for m = 12 (hold-out error 28 %); the per-call time rose at m = 12 (0.30 µs against about 0.20 µs), and m = 11 had a large IQR (3.8 s). Long runs on this laptop are less steady (clock speed changes with temperature), which we note as a limit of the timings. At this growth rate, m = 13 would take about 11 minutes per run and would be DNF; the master reports have hundreds of symbols.

**Huffman vs fixed 6-bit code (E3).** Huffman saved 17.7–22.4 % of the fixed code's bits (19.4 % at n = 400,000). Both codes spend their time in the same counting pass over the log (since 20 Nov our own loop, not `collections.Counter`; see the P10 outcome), so their times are equal within noise from n = 50,000 on (ratio 0.98–1.07). At n = 25,000 Huffman's fixed tree work (about 470 insertion-sort comparisons and 37 merges, the same at every n) still shows (ratio 1.27). Both are linear (time slopes 0.93 and 0.99). Memory is constant (5–7 KiB): the 38 counts and the code table.

**Takeaway.** KMP is never worse than naive search and is 7× faster on repetitive near-miss logs; the DP is the only usable edit-distance method beyond about 12 symbols; Huffman's saving costs no extra time.

## 6.6 What we got wrong

The full list is in the Outcomes part of `prediction_log.md`. In short:
1. **Shallow maps (P4):** we predicted Dijkstra would win by 1.5–6× at V = 16,000; Bellman-Ford won (0.84×). We had treated a Dijkstra relaxation as a fixed cost, but its heap work is 2.4–3.6× larger on random maps.
2. **Ordinary logs (P6):** the comparison counts were a tie as predicted, but KMP, not naive, was faster in time.
3. **Absolute times (P7–P9):** about 2× faster than predicted, because we based the guesses on the single, gc-on timings of the Day 3 and Day 4 commands. The counts matched.
4. **Memory slopes (P1, P2, P8):** lower than the table sizes suggest, because of allocations that do not grow with the table.
5. **The D1 backlog (P5)** stayed at about 37 % of n, so the list scan was fully quadratic and the heap's advantage (43×) was near the top of our range.

All operation-count predictions that were exact by construction held exactly.

## 6.7 Limits of these measurements

- One laptop (Section 5.6). Its clock speed changes with load and temperature, which shows as larger IQRs on the long runs (E2-rec at m = 11–12, B1 Bellman-Ford at V = 16,000) and on very short ones (BFS, small sizes).
- Times under about 5 ms (small sizes of BFS, E2-rec DP, E3) are affected by timer and scheduling noise, which is why some time slopes (BFS 1.22 and 1.41, naive 0.92) are further from the operation-count slopes than the counts would suggest.
- Memory is missing for runs over 5 s and for the recursion (Section 5.5), so three memory fits use four sizes and make no growth claim.
- Module B uses synthetic maps (networks cannot be pooled); the two shapes were chosen to cover deep and shallow maps.
- The pools use the first 20 cases from 1-40 on; other parts of the master (other groups' generators) could give different backlogs (D1) and Huffman savings (E3).
