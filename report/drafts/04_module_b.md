# 4. Module B — Route planning

Owner: Maham Anjum (24I-0053). Code: `src/modules/routes.py`. Tests: `tests/unit/test_routes.py`, `tests/integration/test_routes_master.py`, reference `tests/reference/route_reference.py`.

## 4.1 Decision and the problem behind it

Each day the truck leaves the HQ (location 0) for one target on a map where some roads are closed. The network has V locations, each with a risk penalty in {0, 1, 2, 4, 6}, and E undirected roads, each with minutes from 1 to 60. The directed step u → v costs minutes(u, v) + penalty(v): the penalty belongs to the location entered, so the cost of a road depends on the direction, and the source's own penalty is never paid. A route costs the sum of its steps.

| Decision in the game | Algorithmic problem | Output |
|---|---|---|
| Can the truck reach the destination today? | Reachability in a graph with deleted edges | The set of locations reachable over open roads |
| Which route should it drive? | Single-source shortest paths, non-negative directed weights | A cheapest route and its cost, or "no route" |
| Which route has the fewest roads? | Unweighted shortest path, level-by-level exploration | The fewest-roads route (neighbours in ascending id) and its cost |

## 4.2 Algorithms

**Cheapest route.** Primary: Dijkstra's algorithm with our own array binary heap of (cost, loc_id) pairs. Every step costs at least 1, so the location popped with the smallest tentative cost is final. We use lazy deletion: when a cost improves, the location is pushed again and the stale entry is skipped when it is popped. Each directed step is relaxed once, and each improvement costs one push of O(log V), so the running time is O((V + E) log V) and the heap holds at most E + 1 entries. Baseline: Bellman-Ford. It relaxes all 2E directed steps in passes, at most V − 1 passes, and stops after the first pass that lowers nothing. The worst case is O(V·E); the number of passes depends on how the order of the roads matches the shape of the cheapest-route tree.

**Reachability and fewest roads.** Breadth-first search from the HQ with an explicit queue, visiting neighbours in ascending id. A location's BFS level is its number of roads on the fewest-roads route, and the BFS parent pointers give that route, exactly as Section 4.4 of the statement defines it. O(V + E) time, O(V) memory. BFS is iterative because the maps are deep: the trap-48 tail gives BFS distances of 500 roads and more, and landslide maps reach about 0.67 V, beyond Python's recursion limit of 1,000.

**Blocked roads.** Today's map is built once per day (`build_network`): closed roads are left out of the adjacency lists, so no algorithm can use them. The campaign changes are applied at the same time: on day 2 the minutes become ⌈1.5 m⌉ = ⌈3m/2⌉ in integers, and on day 4 every penalty of 2 or more is doubled.

## 4.3 Conventions

- **Tie rules** (so every run gives the same output): neighbours in ascending loc_id; Dijkstra pops by (cost, loc_id) and changes a parent only on a strict improvement; Bellman-Ford scans the steps in road_no order (u → v, then v → u), also strictly. Bellman-Ford can therefore return another route of the same cost, never another cost.
- **No route.** An unreachable target gives a route with an empty path, cost `None` and a note. The campaign skips that day's trip.
- **Waves.** Wave i is the i-th wave in ascending `wave_no` order, i mod the number of waves; days 6 and 7 close the union of all waves.
- **Invalid input** (minutes below 1, a negative penalty, a self-loop, two roads between one pair, a blocked road that does not exist, a source or target outside 0..V − 1) raises `InvalidInputError`.

## 4.4 Operation counts

| Algorithm | Counted operation | Also reported |
|---|---|---|
| Dijkstra | directed steps examined (`relaxations`) | distances lowered, heap pushes and pops, key comparisons inside the heap |
| Bellman-Ford | directed steps examined (`relaxations` = passes × 2E) | distances lowered, passes |
| BFS | directed steps examined (`edges`) | locations taken from the queue (`visits`) |
| Map building (preprocessing) | directed steps placed in the adjacency lists | — |

Dijkstra and Bellman-Ford count the same operation, so their counts compare directly on identical inputs.

## 4.5 Correctness evidence

- **Reference outside `src/`.** Floyd–Warshall on an adjacency matrix, once with the directed step costs and once with every road counting 1. It uses a different method from the module.
- **Random tests (seed 10).** On 300 random connected maps (a random spanning tree plus extra roads, 1–25 locations, minutes 1–60, penalties from {0, 1, 2, 4, 6}, up to a third of the roads blocked, a random source), the Dijkstra and Bellman-Ford distances equal Floyd–Warshall and the BFS levels equal the fewest-roads counts. Every route of all three algorithms passes `check_route` and uses no blocked road, and every fewest-roads route has the minimum number of roads and never costs less than the cheapest.
- **Invariants checked on every output.** `check_route`: the route runs from the source to the target, every step is an existing open road joining those two locations, no location repeats, and the reported cost equals the recomputed cost. `check_distances`, an O(V + E) optimality certificate for Dijkstra: no open step can lower any distance, every reached location has a tight parent step, and the reached set equals the BFS reachable set.
- **Hand cases.** The fixture map (distances 0, 7, 14, 17, 14 from the HQ), directed costs (0 → 4 costs 14, 4 → 0 costs 10), rerouting around each wave (0-4-3-2 for 20, 0-1-2-3-4 for 24), the cut-off when both waves close (reachable {0, 1}, "no route" to 2, 3 and 4), the tie rules on a square, the storm and dangerous-area days, and a 3,000-location path (BFS depth 2,999 without recursion).
- **Against the master data.** The tests assert that Dijkstra = Bellman-Ford = Floyd–Warshall on every tier-S case with the open map and with all waves closed; that every campaign day of every tier-S case gives a valid route on open roads; that on the seed-10 samples the certificate holds on every day and Bellman-Ford agrees on day 1; that on every landslide case the "no route" answers match the reachable set; and that on every trap-48 case the fewest-roads route has the fewest roads and never costs less than the cheapest. `python -m src.main route --check` runs the certificate and route checks on any tier and compares Bellman-Ford on every map with V ≤ 200.

## 4.6 Trap 48 — shortest looks cheapest

A trap-48 map reaches a target through a long chain of one-minute roads, while a two-road detour from the HQ costs far more. BFS stops at the first level that contains the target, so the fewest-roads route takes the detour: it has 2 roads but costs at least 1.5 times the cheapest route (the trap rule). A tail of several hundred locations makes some BFS distance at least 500 roads. Our unit test builds the same shape (a 30-road chain of cost 30 against a 0–31–30 detour of 120): the fewest-roads route costs 4 times the cheapest. Dijkstra is not misled, because it orders locations by cost, not by number of roads.

## 4.7 Results on master_release_v1

- **Test suite.** 156 tests pass with the master present (about 158 s on our laptop).
- **All tiers, 3,622 cases** (`route --check`, 85 s; tier S alone 30 s), each on the open map and with all waves closed:

| Check | Result |
|---|---|
| Dijkstra optimality certificate holds | 3,622/3,622 cases |
| Every route valid (open roads only, correct cost) | 3,622/3,622 cases |
| Bellman-Ford = Dijkstra distances (every map with V ≤ 200, i.e. all tier S and M) | 5,780/5,780 maps |
| Some fewest-roads route costs more than the cheapest | 2,474/3,622 cases (68%); tier S 983/1,429 |
| Landslide (scenario 5): a target is cut off after all waves | 512/512 cases (tier S 216/216) |
| Trap 48: fewest-roads route ≥ 1.5 × the cheapest | 73/73 cases |
| Trap 48: some BFS distance ≥ 500 roads | 73/73 cases |
| Cases skipped (network data unusable) | 0 |

  No network data defect was found. On the cut-off cases, Dijkstra, Bellman-Ford and BFS all return "no route" exactly for the targets outside the reachable set.

- **Trap case 3-48** (`route --case 3-48`, open map): V = 1,844 locations, E = 2,194 roads, 3 waves. All 1,844 locations are reachable, and the deepest one is 724 roads from the HQ. Dijkstra and Bellman-Ford give the same distances, and the certificate holds.

| Target | Cheapest cost (roads) | Fewest-roads cost (roads) | Ratio |
|---|---|---|---|
| 723 (H) | 9 (6) | 122 (2) | 13.56 |
| 721 (S) | 17,704 (721) | 17,704 (721) | 1.00 |
| 979 (H) | 13,867 (562) | 13,867 (562) | 1.00 |

| Algorithm | Relaxations | Other counts | Time |
|---|---|---|---|
| Dijkstra | 4,388 (= 2E, each step once) | 1,936 improvements, 1,937 pushes and pops, 6,757 heap comparisons | 11.4 ms |
| Bellman-Ford | 1,623,560 (370 passes × 4,388) | 2,135 improvements | 504.5 ms |
| BFS | 4,388 edges | 1,844 visits | 2.4 ms |

  For target 723 the trap works as designed. The cheap route takes 6 roads through the chain 724–728 for a cost of 9. The 2-road detour through 722 costs 122, 13.56 times as much, and BFS takes it because BFS counts roads, not cost. For the two far targets every route runs along the single long corridor, so the fewest-roads route and the cheapest route are the same. On this map Bellman-Ford needs 370 passes, because its distances must spread along a 700-road corridor. It examines 370 times as many steps as Dijkstra and runs about 44 times slower.

- **Landslide case 1-04 on day 6** (`route --case 1-04 --day 6`): the flood closes all waves (5 of 11 roads), and only 7 of the 10 locations stay reachable. The day's destination, target_2 = location 3, is still reachable at cost 59 by 0–1–3. Dijkstra, Bellman-Ford and BFS agree on that route.
