# 5. Experiments — method

Code: `src/bench/` (`timer.py`, `results.py`, `pool.py`, `synth.py`, `fit.py`, `plan.py`, `env.py`) and the `bench` command in `src/main.py`. Tests: `tests/unit/test_bench.py`, `tests/unit/test_pool_synth.py`, `tests/integration/test_bench_master.py`. Predictions: `prediction_log.md`, entries P1–P10.

This section fixes how every experiment is measured, before any experiment is run. The results, plots and fit tables follow in Section 6.

## 5.1 What is measured

| Quantity | How | Statement rule (Section 7.3) |
|---|---|---|
| Time | One discarded warm-up run, then the median of 5 timed runs with `time.perf_counter()`; spread = interquartile range Q3 − Q1 (inclusive quartiles). Single thread, garbage collector off during each run. | warm-up, median of 5, IQR, single-threaded |
| What is timed | Only the algorithm call. The input (loaded cases, pools, synthetic maps, adjacency lists) is built once before the first run. | excluding data loading |
| Memory | Peak Python allocation during one extra run under `tracemalloc`, after the timed runs, so tracing never slows a timed run. The input exists before tracing starts. Only for rows whose median run took at most 5 s (tracing makes our code up to about 25 times slower), and never for the plain recursion. | memory beyond the input |
| Operations | The counters each module already returns in its `ops` dict; preprocessing counters kept apart. The counts are deterministic: a timed run whose counts differ from the warm-up's is a FAIL. | one meaningful operation per family, preprocessing separately |
| DNF | A run over 5 minutes. When the warm-up is over the limit the remaining runs are skipped. Before each size, the fit of the smaller sizes predicts its time; a size predicted over 5 minutes is recorded as DNF with the predicted value. | DNF after 5 minutes; report the largest finished size and predict the missing point |
| Correctness | An optional check compares each output with its contract (e.g. route on open roads, load within capacity); a problem makes the row FAIL. | — |

## 5.2 Counted operations

| Experiment | Primary: count | Baseline: count | Preprocessing (note) |
|---|---|---|---|
| A1-n, A2-W | DP: table cells computed | greedy: crates examined | greedy: merge-sort comparisons and moves |
| B1-deep, B2-shallow | Dijkstra: relaxations; BFS: edges examined | Bellman-Ford: relaxations | adjacency steps built |
| D1 | binary heap: key comparisons | list scan: key comparisons | — |
| E1-typical, E1-nearmiss | KMP: symbol comparisons | naive: symbol comparisons | KMP failure-function comparisons |
| E2-dp, E2-rec | DP: cells | recursion: calls | DP traceback steps |
| E3 | Huffman: symbols counted | fixed code: symbols counted | Huffman weight comparisons and merges |

## 5.3 Inputs and sizes

Sizes grow by a factor of 2, with at least 5 sizes per experiment. Primary and baseline always run on the identical input.

| Experiment | Input | Sizes |
|---|---|---|
| A1-n | first n crates pooled from 1-40 on; W = 40 % of their total weight | n = 100 … 1,600 |
| A2-W | the same 1,600 crates; W = total weight // d | d = 32, 16, 8, 4, 2 (W ≈ 525 … 8,400) |
| B1-deep | synthetic corridor map, seed 10, E = 1.5 (V − 1) | V = 1,000 … 16,000 |
| B2-shallow | synthetic random map, seed 10, E = 1.5 (V − 1) | V = 1,000 … 16,000 |
| D1 | first n alarms pooled from 1-40 on | n = 1,000 … 16,000 |
| E1-typical | first n symbols of the logs pooled from 1-40 on; the 6 phrases of 1-40 | n = 25,000 … 400,000 |
| E1-nearmiss | first n symbols of the trap-49 log of 1-49; its 6 phrases | n = 4,000 … 64,000 |
| E2-dp | first m symbols of the pooled report_a and report_b | m = 64 … 1,024 |
| E2-rec | first m symbols of the report pair of 1-49 | m = 6, 7, …, 12 |
| E3 | the logs of E1-typical | n = 25,000 … 400,000 |

**Pooling** follows Section 4.3: crates appended and renumbered from 1; alarm ticks of each case shifted to start one tick after the previous case's last tick; logs joined by one underscore. Reports have no pooling rule in the statement; we join them like logs. Every pool is cut to exactly the requested size, and every pooled case is validated first.

**Synthetic maps.** Networks are never pooled. A map has a random spanning tree plus extra roads, minutes uniform 1–60, penalties from {0, 1, 2, 4, 6}, location 0 the HQ with penalty 0, all from `random.Random(10)`. The corridor shape attaches each location to one of the 8 before it and allows extra roads at most 16 back, which gives deep cheapest routes (like the landslide and trap-48 maps). The random shape attaches each location to any earlier one, which gives a depth of a few tens. The roads are shuffled before they are numbered, so Bellman-Ford's scan order does not follow the tree; listing roads along the tree would let it finish in a few passes and hide its worst case.

## 5.4 Growth fits

For polynomial growth we fit ln y = a + b ln x by least squares (log-log; slope b); for exponential growth ln y = a + b x (semi-log; base e^b). For each fit we report:
- the slope (or base) with its 95 % confidence interval, b ± t(0.975, n − 2)·SE(b), where SE(b) = √(SSE / (n − 2) / Sxx) in log coordinates and t comes from Student's table;
- R² in log coordinates;
- the relative error |prediction − measurement| / measurement at every size, and a hold-out error: the fit without the largest size predicts the largest.

The fit code uses only the standard library. Its tests compare it with a hand-computed example (x = 1…5, y = 2, 4, 5, 4, 5 in log coordinates: slope 0.6, intercept 2.2, R² 0.6, interval [−0.30, 1.50]), with exact power and exponential laws, with `statistics.linear_regression` on 50 random data sets, and check that the 95 % interval contains the true slope in about 95 % of 400 noisy fits.

## 5.5 Choices and clashes

- **Exponential baseline sizes.** Section 7.3 asks for geometric sizes, but for the plain recursion of E2 doubling (6, 12, 24, …) gives only one more usable point: m = 24 would run for years. E2-rec therefore uses consecutive sizes 6 … 12 with a semi-log fit, which is the fit Section 7.3 asks for exponential growth.
- **A2-W.** The size variable of A2 is the capacity W, not n; the fit uses W (column `size2`).
- **E2-rec has no call budget.** In the `radio` command the recursion stops after 2,000,000 calls; in the experiment only the 5-minute DNF rule applies, so the real growth is measured.
- **Memory only for runs up to 5 s.** `tracemalloc` traces every new Python object, which made our code up to about 25 times slower in trial runs; for Bellman-Ford at V = 16,000 the memory run alone would take over 10 minutes. Rows with a median over 5 s therefore have no memory value (the note says so).
- **D1** is planned and predicted now, before Module D exists (Day 6), so the prediction cannot be shaped by its first runs.

## 5.6 Hardware and software

Every time in Section 6 was measured on this machine (recorded on 2026-11-20 with `python -m src.main bench --env`, file `results/environment.txt`; CPU model and memory from Windows Task Manager):

| Item | Value |
|---|---|
| CPU | Intel Core i5-8365U @ 1.60 GHz (base speed 1.90 GHz), 4 cores, 8 logical processors; L1 256 KB, L2 1.0 MB, L3 6.0 MB |
| Memory | 7.8 GB |
| Storage | NVMe SSD |
| Operating system | Windows 11 (10.0.26200), 64-bit (AMD64) |
| Python | CPython 3.13.9 |
| Timer | `time.perf_counter` (QueryPerformanceCounter), resolution 1.0 × 10⁻⁷ s |
| Method | single thread, 1 discarded warm-up run, median of 5 timed runs with IQR, garbage collector off during each run, input built before timing, memory by `tracemalloc` in a separate run, DNF if a run exceeds 300 s |

The clock speed of this laptop CPU changes with load and temperature (Turbo Boost: Task Manager showed 2.99 GHz at 4 % load against the 1.90 GHz base), which is one reason we report the median and IQR of 5 runs rather than a single run.

**Checks before the experiments.** On this machine the full test suite (195 tests, including the master-dataset tests) passes in 154 s. The pools that start at case 1-40 hold 12,274 crates (the first 1,600 weigh 17,051 in total), 33,938 alarms and 576,415 log symbols, so every planned size can be built from consecutive master cases.
