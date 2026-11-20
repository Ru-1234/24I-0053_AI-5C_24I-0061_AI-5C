"""Trusted reference for Module D, written independently of src/modules/alarms.py.

Steps the clock one tick at a time and keeps the waiting alarms in Python's heapq (a library
routine is fine here: this is verification, not the algorithm being evaluated).
"""
import heapq


def release_order(alarms):
    """[(tick, alarm_id), ...] in release order: one release per tick, the most urgent alarm present
    first (priority descending, then tick ascending, then alarm_id ascending)."""
    arr = sorted(alarms, key=lambda a: (a.tick, a.alarm_id))
    out, heap, i = [], [], 0
    t = arr[0].tick if arr else 0
    while i < len(arr) or heap:
        while i < len(arr) and arr[i].tick <= t:
            a = arr[i]
            heapq.heappush(heap, (-a.priority, a.tick, a.alarm_id))
            i += 1
        if heap:
            out.append((t, heapq.heappop(heap)[2]))
        t += 1
    return out
