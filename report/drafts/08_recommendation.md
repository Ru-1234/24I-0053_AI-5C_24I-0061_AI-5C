# 8. Recommendation (Problem N)

The same text is in the README (Section 14), as Section 7.5 of the statement asks; it is written for the lead designer of the relief command. Every number comes from the group's own runs on master_release_v1: the experiments of Section 6 (`results/tables.md`), the master checks of Sections 2–4b and the campaign of Section 7 (`results/campaign/summary.md`).

**Module A — loading the truck. Ship the knapsack DP.**
- *Evidence:* it is exact (DP = `cargo_opt` on all 1,429 tier-S cases). On the trap-47 case 6-47 greedy loads 59 against the DP's 100. A load of 1,600 crates takes 4.02 s at W = 6,820 (A1-n).
- *Assumption:* the truck capacity W stays in the thousands. The DP does one step per crate and per unit of capacity (n·(W − 10) cells in A2-W).
- *Wrong when:* the capacity, or the number of crates, grows so much that n·W reaches tens of millions. Then one load takes many seconds: about 0.41 µs per cell on the group's laptop, 5.6 s at 13.6 million cells (A2-W, W = 8,525). *Watch:* the `cells` count of each load. Above about 10 million cells (about 4 s), use the greedy load. It was within 0.11 % of the optimum on ordinary crates, but it can lose about 40 % on trap-47-like crates.

**Module B — route planning. Ship Dijkstra (own binary heap), with BFS for reachability.**
- *Evidence:* Dijkstra gives Bellman-Ford's cost on all 5,780 tier-S/M maps and passes the optimality certificate on all 3,622 cases. On deep maps it is 133× faster than Bellman-Ford at V = 16,000 (B1-deep); on case 3-48 Bellman-Ford needed 370 passes (504.5 ms against 11.4 ms).
- *Assumption:* every step costs at least 1 minute (minutes 1–60, penalties ≥ 0). Dijkstra is only correct without negative step costs.
- *Wrong when:* a step can have a negative cost, for example a "bonus" for passing a supply point. Dijkstra then returns wrong routes without any error, and only Bellman-Ford remains correct. *Watch:* the smallest step cost (minutes + penalty of the location entered) on today's map. The validation layer rejects minutes below 1 and negative penalties; if that rule is ever relaxed, switch to Bellman-Ford. On shallow maps (about 10 roads deep) Bellman-Ford was even a little faster (B2-shallow, 0.84× at V = 16,000), so the switch costs little there.

**Module D — the alarm queue. Ship the binary heap.**
- *Evidence:* the alarms build a backlog: the queue peaks at about 37 % of all alarms (D1). In the median master case 34.8 % of the alarms are still waiting when the last one arrives. With that backlog the list scan is quadratic, and the heap was 42.8× faster at 16,000 alarms (D1). The heap's order is valid on all 3,622 cases.
- *Assumption:* none about the priority scale. The heap works for any comparable urgency key.
- *Wrong when:* the priority scale stays fixed at 1–10 and the queue is long. Then the bucket queue (one FIFO per priority) does less work. *Watch:* the heap's comparisons per release (`comparisons / pops`). Once this is above 10 (the bucket queue's worst case), the bucket queue does less work. This is already the case at tier L: on case 1-43 the heap made 21.6 comparisons per release against 3.8 queue looks for the buckets (86.6 ms against 18.0 ms, single runs), with the same order on all 3,622 cases. If the 1–10 scale is guaranteed, ship the bucket queue. The heap is recommended because it keeps working if the scale changes.

**Module E — radio logs. Ship KMP, the edit-distance DP and the Huffman code.**
- *Evidence:* KMP never made more than 2n comparisons per phrase. It was 7.7× faster than naive search on the trap-49 log (E1-nearmiss) and 5–52 % faster on ordinary logs (E1-typical). The DP compares two 1,024-symbol reports in 0.41 s with 4.36 MB (E2-dp), while the plain recursion needs 113.6 s at only 12 symbols (E2-rec). Huffman saves 17.7–22.4 % of the bits at the same speed as the fixed code (E3).
- *Assumption:* reports stay at most about 1,000 symbols long. The DP keeps the whole table (about 4.2 bytes per cell) for the edit script.
- *Wrong when:* reports grow to tens of thousands of symbols. The table then needs hundreds of megabytes: 10,000 + 10,000 symbols are 10⁸ cells, about 420 MB. *Watch:* |a|·|b| of each comparison. Above about 10⁷ cells (about 40 MB), switch to Hirschberg's linear-space method, which gives the same distance and script.

## 8.1 The three failure modes that worry the group most

Ranked, most serious first:
1. **Low-priority alarms wait too long.** Only one alarm is answered per tick, but tier M/L cases bring more than one per tick (1.65 on case 1-43). In the median case a third of the alarms are still waiting at the last arrival (90.5 % in the worst case), and on case 1-43 a priority-2 alarm waited 3,931 ticks. No queue structure fixes this, because it is a capacity problem: the engine answers in the right order, but too slowly. *Watch:* the share still waiting after the last arrival tick and the longest wait (`alarms --case`).
2. **A destination is cut off and nothing is delivered.** On landslide and flood days the closed waves can isolate the day's destination. The campaign then skips the trip (Section 7): no route, no cargo. In the five campaign runs, 15 of the 35 trips were skipped this way (5 of 7 on case 6-47, 4 of 7 on case 3-48). The engine does not choose another destination or wait for a road to reopen. *Watch:* the reachable count from the HQ and the skipped days in `results/campaign/summary.md`.
3. **The loading step becomes slow, or someone switches to greedy for speed.** The DP's time grows with the truck capacity (pseudo-polynomial). If the trucks get bigger and greedy loading is used to save time, trap-47-like crate sets lose about 40 % of the value without any warning (case 6-47: 59 against 100 on day 1, 118 against 200 over the campaign). *Watch:* the DP `cells` per load. If greedy is used, also run the DP on a sample of days and compare the two values.
