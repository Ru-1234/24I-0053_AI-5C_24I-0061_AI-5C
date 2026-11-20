"""Module D: emergency queue (which alarm to answer first).

Problem: n alarms, each with an alarm_id, an arrival tick >= 0 and a priority 1..10. Time runs in
ticks. At every tick the alarms that have arrived (tick <= now) and are not answered yet are
"present", and exactly one of them is released (answered): the most urgent one. Urgency is the
total order of the statement (Section 4.4): priority descending, then tick ascending, then
alarm_id ascending. When no alarm is present the tick passes with no release; the clock then
jumps to the next arrival (nothing can happen in between, so the release ticks are the same as
stepping one tick at a time). Output: the release order and the tick of every release.

Primary:  binary-heap  our own array binary heap keyed by urgency       O(n log q) time, O(q) memory
Baseline: list-scan    unsorted list of the alarms present; every release
                       scans the whole list for the most urgent one       O(n q) time, O(q) memory
Extra:    bucket       ten FIFO queues, one per priority (only 10 values
                       exist); an alarm joins its queue in arrival order  O(n + 10 r) time, O(n) memory
Here q is the largest number of alarms waiting at once (q <= n) and r = n is the number of releases.

Why the bucket queue is right: alarms enter in (tick, alarm_id) order, so every FIFO already holds
its alarms in tie-rule order, and the head of the highest non-empty queue is the most urgent alarm.

Conventions:
  * arrivals are processed in (tick, alarm_id) order. Case data already comes in that order
    (the validator checks it); other input is put in that order by our own merge sort, whose
    comparisons are reported as preprocessing ("sort_comparisons").
  * no library sort, heap or counter is used inside the three algorithms (statement 7.1).
    check_dispatch() uses heapq, but only to verify an answer (like radio.check_code).

Operation counts (priority-queue family; sorting the arrivals is preprocessing):
  * binary-heap: "comparisons" = urgency-key comparisons inside the heap (sift up and sift down).
  * list-scan:   "comparisons" = urgency-key comparisons while scanning for the most urgent alarm
                 (q - 1 for a release from a queue of q alarms).
  * bucket:      "comparisons" = priority queues looked at to find the highest non-empty one
                 (1 to 10 per release).
  * all three:   "pushes", "pops" (= releases), "peak" = most alarms waiting at once,
                 "idle_ticks" = ticks between the first arrival and the last release with nothing
                 to answer, "sort_comparisons" = preprocessing (0 when the input is already ordered).
"""
import heapq
from dataclasses import dataclass, field

from ..validation import InvalidInputError, require
from ..loader.master import Alarm

PRIORITIES = range(1, 11)

# Campaign calendar (Section 7.4): one extra alarm of this priority arrives at tick 0 on that day.
CAMPAIGN_DAY_ALARM = {2: 9, 5: 10}


@dataclass
class Dispatch:
    """The answer of one run. order[k] is the alarm_id released at tick ticks[k]."""
    algorithm: str
    order: tuple
    ticks: tuple
    ops: dict = field(default_factory=dict)
    note: str = ""

    def releases(self):
        return list(zip(self.ticks, self.order))

    def __str__(self):
        if not self.order:
            return f"{self.algorithm}: no releases" + (f" ({self.note})" if self.note else "")
        head = ", ".join(f"#{a}@{t}" for t, a in self.releases()[:8])
        more = ", ..." if len(self.order) > 8 else ""
        return (f"{self.algorithm}: {len(self.order)} releases, ticks {self.ticks[0]}..{self.ticks[-1]} "
                f"[{head}{more}]" + (f"  ({self.note})" if self.note else ""))


# ---------------------------------------------------------------- input handling

def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def urgency_key(a):
    """Smaller key = more urgent: priority descending, then tick ascending, then alarm_id ascending."""
    return (-a.priority, a.tick, a.alarm_id)


def _validate(alarms):
    alarms = list(alarms)
    seen = set()
    for a in alarms:
        if not (_is_int(a.alarm_id) and _is_int(a.tick) and _is_int(a.priority)):
            raise InvalidInputError(f"alarm {a!r}: alarm_id, tick and priority must be integers")
        if a.tick < 0:
            raise InvalidInputError(f"alarm {a.alarm_id}: tick {a.tick} is negative")
        if not 1 <= a.priority <= 10:
            raise InvalidInputError(f"alarm {a.alarm_id}: priority {a.priority} is not 1..10")
        if a.alarm_id in seen:
            raise InvalidInputError(f"alarm_id {a.alarm_id} appears twice")
        seen.add(a.alarm_id)
    return alarms


def _arrives_before(a, b):
    return a.tick < b.tick or (a.tick == b.tick and a.alarm_id < b.alarm_id)


def arrival_order(alarms, ops=None):
    """The alarms in (tick, alarm_id) order. Already-ordered input costs n - 1 comparisons and is
    returned as it is; anything else goes through our bottom-up merge sort (no recursion).
    ops (a dict) receives "sort_comparisons"."""
    a = _validate(alarms)
    n = len(a)
    comps = 0
    ordered = True
    for i in range(1, n):
        comps += 1
        if not _arrives_before(a[i - 1], a[i]):
            ordered = False
            break
    if not ordered:
        width = 1
        while width < n:
            merged = []
            for lo in range(0, n, 2 * width):
                mid, hi = min(lo + width, n), min(lo + 2 * width, n)
                i, j = lo, mid
                while i < mid and j < hi:
                    comps += 1
                    if _arrives_before(a[j], a[i]):
                        merged.append(a[j])
                        j += 1
                    else:
                        merged.append(a[i])
                        i += 1
                merged.extend(a[i:mid])
                merged.extend(a[j:hi])
            a = merged
            width *= 2
    if ops is not None:
        ops["sort_comparisons"] = ops.get("sort_comparisons", 0) + comps
    return a


# ---------------------------------------------------------------- the three queues

class _UrgencyHeap:
    """Primary: array binary min-heap of (urgency key, alarm). Counts key comparisons."""

    def __init__(self):
        self.a = []
        self.comparisons = 0

    def __len__(self):
        return len(self.a)

    def _less(self, i, j):
        self.comparisons += 1
        return self.a[i][0] < self.a[j][0]

    def push(self, alarm):
        a = self.a
        a.append((urgency_key(alarm), alarm))
        i = len(a) - 1
        while i > 0:
            p = (i - 1) // 2
            if not self._less(i, p):
                break
            a[i], a[p] = a[p], a[i]
            i = p

    def pop(self):
        a = self.a
        top, last = a[0], a.pop()
        if a:
            a[0] = last
            i, n = 0, len(a)
            while True:
                l, r, m = 2 * i + 1, 2 * i + 2, i
                if l < n and self._less(l, m):
                    m = l
                if r < n and self._less(r, m):
                    m = r
                if m == i:
                    break
                a[i], a[m] = a[m], a[i]
                i = m
        return top[1]


class _ListScan:
    """Baseline: the alarms present in an unsorted list; pop scans all of them."""

    def __init__(self):
        self.a = []
        self.comparisons = 0

    def __len__(self):
        return len(self.a)

    def push(self, alarm):
        self.a.append((urgency_key(alarm), alarm))

    def pop(self):
        a = self.a
        best = 0
        for i in range(1, len(a)):
            self.comparisons += 1
            if a[i][0] < a[best][0]:
                best = i
        top = a[best]
        a[best] = a[-1]       # O(1) removal: move the last entry into the hole
        a.pop()
        return top[1]


class _Buckets:
    """Extra: one FIFO per priority (list + head index). pop looks from priority 10 down."""

    def __init__(self):
        self.q = [[] for _ in range(11)]      # q[p] for p = 1..10; q[0] unused
        self.head = [0] * 11
        self.size = 0
        self.comparisons = 0

    def __len__(self):
        return self.size

    def push(self, alarm):
        self.q[alarm.priority].append(alarm)
        self.size += 1

    def pop(self):
        for p in range(10, 0, -1):
            self.comparisons += 1
            h = self.head[p]
            if h < len(self.q[p]):
                self.head[p] = h + 1
                self.size -= 1
                return self.q[p][h]
        raise IndexError("pop from an empty bucket queue")


QUEUES = {"binary-heap": _UrgencyHeap, "list-scan": _ListScan, "bucket": _Buckets}


# ---------------------------------------------------------------- the release loop (shared)

def _run(name, alarms):
    ops = {}
    arr = arrival_order(alarms, ops)
    q = QUEUES[name]()
    n = len(arr)
    order, ticks = [], []
    if not n:
        ops.update(comparisons=0, pushes=0, pops=0, peak=0, idle_ticks=0)
        return Dispatch(name, (), (), ops, "no alarms")
    i, now, peak, idle = 0, arr[0].tick, 0, 0
    while i < n or len(q):
        if not len(q) and arr[i].tick > now:      # nothing waiting: the clock jumps to the next arrival
            idle += arr[i].tick - now
            now = arr[i].tick
        while i < n and arr[i].tick <= now:
            q.push(arr[i])
            i += 1
        if len(q) > peak:
            peak = len(q)
        a = q.pop()
        order.append(a.alarm_id)
        ticks.append(now)
        now += 1
    ops.update(comparisons=q.comparisons, pushes=n, pops=n, peak=peak, idle_ticks=idle)
    return Dispatch(name, tuple(order), tuple(ticks), ops)


def binary_heap(alarms):
    """Primary: release order with our binary heap. O(n log q)."""
    return _run("binary-heap", alarms)


def list_scan(alarms):
    """Baseline: release order with a linear scan of the waiting alarms per release. O(n q)."""
    return _run("list-scan", alarms)


def bucket_queue(alarms):
    """Extra: release order with ten FIFO queues (priorities are 1..10). O(n + 10 n)."""
    return _run("bucket", alarms)


ALGORITHMS = {"binary-heap": binary_heap, "list-scan": list_scan, "bucket": bucket_queue}


# ---------------------------------------------------------------- checks and summaries

def check_dispatch(alarms, dispatch):
    """Problems with an answer (empty list = valid), in O(n log n). Verification only (uses heapq):
    every alarm is released exactly once, never before it arrives, one release per tick, no tick
    passes unanswered while an alarm is waiting, and every release is the most urgent alarm present."""
    alarms = _validate(alarms)
    by_id = {a.alarm_id: a for a in alarms}
    order, ticks = list(dispatch.order), list(dispatch.ticks)
    problems = []
    if len(order) != len(ticks):
        return [f"{len(order)} releases but {len(ticks)} ticks"]
    if len(set(order)) != len(order):
        problems.append("an alarm is released twice")
    unknown = [x for x in order if x not in by_id]
    if unknown:
        problems.append(f"unknown alarm ids {unknown[:5]}")
    missing = len(set(by_id) - set(order))
    if missing:
        problems.append(f"{missing} alarm(s) never released")
    if any(b <= a for a, b in zip(ticks, ticks[1:])):
        problems.append("two releases in one tick, or ticks out of order")
    if problems or not alarms:
        return problems
    arr = sorted(alarms, key=lambda a: (a.tick, a.alarm_id))
    key = lambda a: (-a.priority, a.tick, a.alarm_id)   # written out again, independent of urgency_key
    heap, i = [], 0

    def arrive_until(t):
        nonlocal i
        while i < len(arr) and arr[i].tick <= t:
            heapq.heappush(heap, key(arr[i]))
            i += 1

    if ticks[0] != arr[0].tick:
        problems.append(f"first release at tick {ticks[0]}, first arrival at tick {arr[0].tick}")
    for k, (t, aid) in enumerate(zip(ticks, order)):
        if k and t > ticks[k - 1] + 1:               # a gap: nobody may be waiting at tick prev + 1
            arrive_until(ticks[k - 1] + 1)
            if heap:
                problems.append(f"tick {ticks[k - 1] + 1} passes unanswered while {len(heap)} alarm(s) wait")
                break
        arrive_until(t)
        a = by_id[aid]
        if a.tick > t:
            problems.append(f"alarm {aid} released at tick {t} before it arrives (tick {a.tick})")
            break
        best = heapq.heappop(heap)
        if best != key(a):
            problems.append(f"tick {t}: released alarm {aid} but alarm {best[2]} is more urgent")
            break
    return problems


def summary(alarms, dispatch):
    """Numbers for the CLI and the report: waits, peak, and the backlog when the last alarm arrives."""
    alarms = list(alarms)
    if not dispatch.order:
        return {"alarms": 0}
    by_id = {a.alarm_id: a for a in alarms}
    waits = [t - by_id[a].tick for t, a in dispatch.releases()]
    last_arrival = max(a.tick for a in alarms)
    answered = sum(1 for t in dispatch.ticks if t <= last_arrival)
    k = max(range(len(waits)), key=lambda j: (waits[j], -j))
    worst = by_id[dispatch.order[k]]
    return {"alarms": len(alarms), "first_tick": dispatch.ticks[0], "last_release": dispatch.ticks[-1],
            "last_arrival": last_arrival, "waiting_at_last_arrival": len(alarms) - answered,
            "mean_wait": sum(waits) / len(waits), "max_wait": waits[k], "max_wait_alarm": worst,
            "peak": dispatch.ops.get("peak", 0), "idle_ticks": dispatch.ops.get("idle_ticks", 0)}


# ---------------------------------------------------------------- case entry points

def day_alarms(case, day=None):
    """The alarm stream of a campaign day: the case's alarms, plus on Days 2 and 5 one extra alarm
    (priority 9 / 10) at tick 0 with the next free alarm_id."""
    if day is not None and day not in range(1, 8):
        raise InvalidInputError(f"campaign day {day!r} is not 1..7")
    alarms = list(case.incidents)
    if day in CAMPAIGN_DAY_ALARM:
        next_id = max((a.alarm_id for a in alarms), default=0) + 1
        k = 0
        while k < len(alarms) and alarms[k].tick <= 0:   # keep (tick, alarm_id) order: after the tick-0 alarms
            k += 1
        alarms.insert(k, Alarm(next_id, 0, CAMPAIGN_DAY_ALARM[day]))
    return alarms


def dispatch_alarms(case, algorithm="binary-heap", day=None):
    """Run Module D on a loaded, validated case. Raises InvalidInputError if the case is unusable."""
    require(case, "D")
    if algorithm not in ALGORITHMS:
        raise InvalidInputError(f"unknown Module D algorithm {algorithm!r}; use one of {sorted(ALGORITHMS)}")
    return ALGORITHMS[algorithm](day_alarms(case, day))
