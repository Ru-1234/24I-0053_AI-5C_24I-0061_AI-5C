# 7. Seven-day campaign

Owner: Maham Anjum (24I-0053). Code: `src/campaign/` (`coordinator.py`, `render.py`, `runs.py`), command `campaign` in `src/main.py`. Tests: `tests/unit/test_campaign.py`, `tests/integration/test_campaign_master.py`. Output: `results/campaign/`.

## 7.1 What the campaign plays

The campaign plays seven days on one master case (Section 7.4 of the statement). Every day the player starts at the HQ (location 0), and the case gives the destination and the closed roads of the day; wave *i* means wave (*i* mod number of waves) in ascending `wave_no` order.

| Day | Event | Change to the world | Roads closed | Destination |
|---|---|---|---|---|
| 1 | Normal | none | none | target_0 |
| 2 | Storm | minutes ×1.5 rounded up; tool crates ×2; one priority-9 alarm at tick 0 | wave 0 | target_1 |
| 3 | Food shortage | food crates ×2 | wave 1 | target_2 |
| 4 | Dangerous area | every penalty ≥ 2 doubled | wave 2 | target_0 |
| 5 | Medical emergency | medicine crates ×3; one priority-10 alarm at tick 0 | wave 3 | target_1 |
| 6 | Flood | none | all waves (they stay closed) | target_2 |
| 7 | Evacuation | no loading; one-way trip | all waves | target_0 |

Four of our modules work together: Module B chooses the route, Module A loads the truck, Module D answers the alarms, and Module E handles the radio traffic of the case. Rescue windows (Module C) are not among our modules, so the window filter of Section 7.4 is not played.

## 7.2 How one day is played

The coordinator (`play_day`) runs the same steps every day:

1. **Apply the changes.** Today's map is built with the day's minutes (Day 2), penalties (Day 4) and closures; the crate values are floor(value × multiplier) of the day; the alarm stream gets the day's extra alarm (Days 2 and 5).
2. **Check reachability.** A BFS from the HQ on today's open roads decides whether the destination can be reached. If not, the trip is skipped: there is no route and no loading.
3. **Choose the route.** Dijkstra gives the cheapest route. The fewest-roads route (the BFS route) is shown next to it as the simple choice a dispatcher might make.
4. **Load the truck.** On Days 1–6, and only if the trip is made, the knapsack DP chooses the crates with the values of the day. Day 7 has no loading.
5. **Answer the alarms.** The binary heap releases the day's alarm stream, one alarm per tick. This is done every day, also when the trip is skipped, because the command keeps receiving alarms.

Module E does not depend on the calendar (the log and the reports are the same every day), so it runs once per campaign: KMP counts the six phrases and compares them with the published counts, the edit-distance DP compares the first report pair and checks the distance against `edit_bound`, and the Huffman code compresses the log.

The campaign responds to the calendar through the data the modules receive: the closed waves and storm minutes change Dijkstra's route (or remove it), the multipliers change which crates the DP loads, and the extra alarms change the release order.

## 7.3 Constraints checked and measures

Every output is checked against its contract on every day, in both runs:

| Step | Constraint checked |
|---|---|
| Reachability | the destination is in the BFS reachable set; if not, no route and no load are produced |
| Route | starts at the HQ, ends at the destination, uses only roads open today, no location twice, and its cost recomputed on today's map equals the reported cost (`check_route`) |
| Load | total weight ≤ capacity, each crate at most once, totals recomputed with the values of the day (`check_load`) |
| Alarms | every alarm released exactly once, never before it arrives, at most one per tick, no tick left unanswered while alarms wait, and each release the most urgent waiting alarm (`check_dispatch`) |
| Radio | found counts = published counts, edit script turns report a into report b, distance ≤ `edit_bound`, code prefix-free and decode(encode(log)) = log |
| Primary vs baseline | same route cost, same release order, DP load never worth less than the greedy load |

A failed check is printed on its day and makes the command exit with code 3; it never stops the campaign.

The measures of a run are: trips made and days skipped; total route cost and roads driven; total cargo value delivered; alarms answered, the mean and the longest wait, and the share of alarms still waiting after the last arrival tick; the operation counts of each module (route relaxations, DP cells or greedy comparisons, alarm comparisons); and the time of the seven days.

## 7.4 Baseline run

The same seven days are played a second time on identical inputs with the baseline of every module: Bellman-Ford instead of Dijkstra, the greedy-by-ratio load instead of the DP, the list scan instead of the binary heap, and naive search, plain recursion and the fixed 6-bit code for Module E. `compare` puts the two runs side by side day by day. Bellman-Ford must give the same route cost and the list scan the same release order, so their difference is the work done (relaxations, comparisons, time). The greedy load can be worth less than the DP load, and that difference is the value lost.

## 7.5 Cases and the difficult scenario

The campaign runs (`python -m src.main campaign --runs`) use five master cases:

| Case | Why it was chosen |
|---|---|
| 1-23 | tier M sample (seed 10) |
| 1-43 | tier L sample (seed 10) |
| 3-48 | trap 48: the fewest-roads route costs at least 1.5 × the cheapest |
| 6-47 | trap 47: greedy loading gets at most 60 % of the optimum |
| landslide case | the first tier-S case of scenario 5 (in master order) whose day-6 or day-7 destination is cut off; found by the program, so the run is reproducible |

**Difficult scenario 1: the greedy load (trap 47).** On case 6-47, day 1, the greedy load is worth 59 and the DP load 100. Crate 1 has ratio 59/7 ≈ 8.43 and crate 2 ratio 100/12 ≈ 8.33; greedy takes crate 1 first, and crate 2 no longer fits. The DP compares every capacity and finds the better crate. Remaining limitation: the DP needs time and memory proportional to n·W, so a much larger truck capacity would make it slow.

**Difficult scenario 2: the fewest-roads route (trap 48).** On case 3-48, day 1, the fewest-roads route uses 2 roads but costs 122, while Dijkstra's route uses 6 roads and costs 9 (13.6 times cheaper). Counting roads is a poor measure of a route on this map. Remaining limitation: Dijkstra minimises the cost only; a route with many more roads may still be unwelcome in practice, and Dijkstra does not trade cost against the number of roads.

**Infeasible day: the landslide.** On the landslide case the closed waves cut the destination off from the HQ, so no algorithm can make the trip. BFS detects this before any route is searched, the trip is skipped without loading, and the day's alarms are still answered. Remaining limitation: the coordinator does not try another destination or wait for roads to reopen; the statement fixes the destination of every day.

## 7.6 Results

`results/campaign/summary.md` holds the tables of the five runs, generated by `campaign --runs` on master_release_v1: the cases, the measures of the primary and the baseline run of each case, a day-by-day table (destination, trip, route cost, fewest-roads cost, DP and greedy value, alarm comparisons of the heap and the list scan, alarms still waiting after the last arrival), every day where a simple choice performs poorly or the trip is infeasible, and the Module E results. `results/campaign/<case_id>.txt` holds the full day-by-day output of each case: input, decisions of both runs, constraints checked and outcome.
