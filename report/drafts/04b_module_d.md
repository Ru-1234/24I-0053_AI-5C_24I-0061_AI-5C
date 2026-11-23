# 4b. Module D — Emergency queue

Owner: Maham Anjum (24I-0053). Code: `src/modules/alarms.py`. Tests: `tests/unit/test_alarms.py`, `tests/integration/test_alarms_master.py`, reference `tests/reference/queue_reference.py`, fault injection `tests/fault_injection/`.

## 4b.1 Decision and the problem behind it

Alarms come in from the field while the relief command can answer only one per tick. Each alarm has an id, the tick at which it arrives and a priority from 1 to 10. At every tick the command answers the most urgent alarm that is waiting; urgency is priority descending, then arrival tick ascending, then alarm_id ascending (Section 4.4). The answer is the release order with the tick of every release.

| Decision in the game | Algorithmic problem | Output |
|---|---|---|
| Which alarm is answered at this tick? | Priority queue: insert arrivals, extract the minimum key once per tick | The release order, one alarm per tick |

Keys are compared as tuples (−priority, tick, alarm_id), so the order is total and every correct implementation gives the same release order.

## 4b.2 Algorithms

All three algorithms share one release loop. Alarms are taken in (tick, alarm_id) order. At tick t every alarm with tick ≤ t joins the queue and one alarm is released. When nothing is waiting, the clock jumps to the next arrival; since no alarm can arrive in between, this gives the same release ticks as stepping one tick at a time. After the last arrival the loop keeps releasing one alarm per tick until the queue is empty. Only the queue differs.

**Primary: binary heap.** Our own array min-heap of (key, alarm) pairs. A push sifts up, a pop moves the last entry to the root and sifts down. With at most q alarms waiting, each operation costs O(log q), so the whole stream costs O(n log q) time and O(q) memory.

**Baseline: list scan.** The waiting alarms are kept in an unsorted list. A push appends in O(1); a release scans the whole list for the most urgent alarm (q − 1 comparisons) and moves the last entry into its place. The stream costs O(n·q), which is O(n²) when a backlog builds up.

**Extra: bucket queue.** Priorities take only ten values, so there is one FIFO queue per priority. Alarms join in (tick, alarm_id) order, so each FIFO is already in tie-rule order and the head of the highest non-empty queue is the most urgent alarm. A release looks at most at 10 queues: O(n) for the stream. It works only because the range of priorities is small and fixed.

## 4b.3 Conventions

- **Arrival order.** Case data is already ordered by (tick, alarm_id); the validation layer checks that ticks never decrease with alarm_id. Other input is put in that order by our own bottom-up merge sort, counted as preprocessing.
- **Empty queue.** A tick with nothing waiting releases nothing (`idle_ticks` counts these ticks). No alarms at all gives an empty answer with a note.
- **Campaign days.** Day 2 adds one alarm of priority 9 and day 5 one of priority 10, both at tick 0 with the next free alarm_id (Section 7.4). On day 2 the new alarm ties with any priority-9 alarm of tick 0, and the lower id goes first.
- **Section 7.1.** No library sort, heap or counter inside the three algorithms. `heapq` appears only in the check function and in the reference.
- **Invalid input** (a non-integer field, a negative tick, a priority outside 1–10, a repeated alarm_id) raises `InvalidInputError`.

## 4b.4 Operation counts

| Algorithm | Counted operation (`comparisons`) | Also reported |
|---|---|---|
| Binary heap | urgency-key comparisons inside the heap | pushes, pops, peak queue, idle ticks |
| List scan | urgency-key comparisons while scanning (q − 1 per release) | the same |
| Bucket queue | priority queues looked at per release (1 to 10) | the same |
| Arrival order (preprocessing) | (tick, alarm_id) comparisons (`sort_comparisons`) | — |

The heap and the list scan count the same operation, so their counts compare directly on identical inputs (experiment D1).

## 4b.5 Correctness evidence

- **Reference outside `src/`.** A tick-by-tick simulation that keeps the waiting alarms in Python's `heapq`. It steps every tick instead of jumping, and uses a library heap instead of ours.
- **Random tests (seed 10).** On 500 random streams (0–60 alarms, ticks spread over 0 to 120 ticks, given in shuffled order) all three queues give exactly the reference release order and pass `check_dispatch`. A stream of 400 alarms at 2 per tick with only two priorities tests heavy ties.
- **Invariant checked on every output.** `check_dispatch`: every alarm is released exactly once, never before it arrives, one per tick, no tick passes unanswered while an alarm waits, and every release is the most urgent alarm present.
- **Hand cases.** The fixture stream (release order 2, 1, 3), priority before arrival, ties broken by the earlier tick and then by the lower id, an idle gap of 9 ticks, a backlog that outlasts the last arrival, and the extra alarms of days 2 and 5.
- **Op-count tests.** The list scan makes exactly Σ(q − 1) comparisons, the heap stays within its logarithmic bound, and the bucket queue looks at 1 to 10 queues per release.

## 4b.6 Fault injection

Section 7.2 asks for fault-injection tests. Each fault changes one exact line of our code:

| Fault | Line before | Line after | Caught by |
|---|---|---|---|
| A loop bound | `for c in range(W, w - 1, -1):` | `for c in range(W, w, -1):` | exhaustive search (the DP loses value) |
| D tie rule reversed | `return (-a.priority, a.tick, a.alarm_id)` | `return (-a.priority, -a.tick, -a.alarm_id)` | the heapq reference and the tie-rule hand cases |
| B penalty on source | `nd = d + m + pen[v]` | `nd = d + m + pen[u]` | Floyd–Warshall and the fixture distances |
| E failure function (KMP) | `fail[q] = k` | `fail[q] = 0` | `str.find` on overlapping and random matches, and the failure-function definition |

`tests/fault_injection/test_fault_injection.py` compiles each faulty version into a separate module in memory and asserts that the reference check finds it wrong, while the real module passes the same check. `python -m tests.fault_injection.inject --all` copies the code to a temporary folder, puts each fault in the copy and runs that module's unit tests, which fail. The repository is never changed.

The reversed tie rule changes the heap and the list scan but not the bucket queue, which has no key; the bucket queue then disagrees with the other two, so even the comparison of the three queues would expose this fault.

## 4b.7 Results on master_release_v1

- **Test suite.** 243 tests pass with the master present (about 205 s on our laptop).
- **All tiers, 3,622 cases, 3,193,832 alarms** (`alarms --check`, 122 s):

| Check | Result |
|---|---|
| Binary-heap order valid (urgency rule, one release per tick, `check_dispatch`) | 3,622/3,622 cases |
| Bucket queue = binary heap (same order, same ticks) | 3,622/3,622 cases |
| List scan = binary heap (every case with at most 1,000 alarms) | 2,890/2,890 cases |
| Share of alarms still waiting after the last arrival tick | median 34.8 %, maximum 90.5 % |
| Largest queue | 2,956 alarms (case 58-47) |
| Cases skipped (incident data unusable) | 0 |

  No incident data defect was found. In the median case about a third of the alarms are still waiting when the last one arrives, so the queue is long for most of the stream, which is the situation where the choice of queue matters.

- **Case 1-43** (tier L, scenario 2, `alarms --case 1-43`): 4,082 alarms arriving over ticks 0–2,475 (about 1.65 per tick), priorities 1–10. All three queues give the same release order and pass the check. The releases run from tick 0 to 4,081 with no idle tick; the queue peaks at 1,607 alarms, and 1,606 alarms (39.3 %) are still waiting after the last arrival. The mean wait is 801.84 ticks; the longest is 3,931 ticks, for alarm #27 (priority 2, arrived at tick 14), because a low-priority alarm keeps being passed over while more urgent ones arrive.

| Queue | Comparisons | Arrival-order check (preprocessing) | Time |
|---|---|---|---|
| Binary heap | 88,168 | 4,081 | 86.60 ms |
| List scan | 3,273,128 | 4,081 | 716.03 ms |
| Bucket queue | 15,711 | 4,081 | 18.02 ms |

  The list scan makes about 37 times as many comparisons as the heap and takes about 8 times as long. The bucket queue looks at 3.8 queues per release on average and is the fastest. The arrival order costs n − 1 = 4,081 comparisons for all three, because the case data is already ordered. These are single runs from the command line; the timed experiment with medians is D1 (Section 6).

- **Campaign day 5 on case 1-43** (`--day 5`): the priority-10 alarm #4083 is added at tick 0. It ties with alarm #4 (priority 10, tick 0), so #4 is released at tick 0 and #4083 at tick 1, ahead of #3 (priority 8). Every later release moves back one tick: the releases end at tick 4,082, the peak is 1,608 and 1,607 alarms (39.4 %) wait after the last arrival.
- **Fault injection** (`python -m tests.fault_injection.inject --all`): all 4 faults are detected. With the A loop bound, 7 of the 23 tests of `test_inventory` fail (among them the brute-force comparison and the exact-fit case). With the D tie rule reversed, 9 of the 29 tests of `test_alarms` fail (the reference comparisons and every tie-rule hand case). With the B penalty on the source, 9 of the 28 tests of `test_routes` fail (the fixture distances, the source-penalty test and the Floyd–Warshall comparison). With the KMP failure function broken (every border forgotten), 4 of the 32 tests of `test_radio` fail (the known failure tables, the failure function against its definition, the overlapping matches and the `str.find` comparison).
