"""Pools of master data for experiments that need more elements than one case holds.

Pooling follows Section 4.3 of the statement: the same data of consecutive master cases is joined
and the ids are renumbered from 1.
  * crates  (Module A): appended in case order, crate_id renumbered 1..n.
  * alarms  (Module D): appended in case order; the ticks of each case are shifted so that its
            first alarm comes one tick after the last (shifted) tick of the previous case;
            alarm_id renumbered 1..n.
  * logs    (Module E): joined by one underscore "_".
  * reports (Module E, our extension): report_a of consecutive cases joined by "_", and the same
            for report_b. The statement gives no rule for reports; we use the log rule, since a
            report is a radio text over the same alphabet.
Networks are never pooled (a disjoint union is not connected): see synth.py.

Every pool function takes the cases in master order and a target size n, and returns exactly n
elements (the pool is cut after n). It raises PoolError if the cases do not hold n elements.
Each case is validated and must be usable by the module (require() is called on it first).
"""
from ..loader.master import Crate, Alarm
from ..validation import require, validate_case


class PoolError(ValueError):
    pass


def _usable(case, module):
    """Validate the case once (pooling may be the first thing to touch it), then require()."""
    if not case.extra.get("pool_validated"):
        validate_case(case)
        case.extra["pool_validated"] = True
    return require(case, module)


def consecutive_ids(index, start_id, count):
    """`count` case_ids in master order starting at start_id (index = load_index(...))."""
    order = list(index.order)
    if start_id not in order:
        raise PoolError(f"case {start_id} is not in the dataset")
    i = order.index(start_id)
    ids = order[i:i + count]
    if len(ids) < count:
        raise PoolError(f"only {len(ids)} cases from {start_id} to the end of the dataset, {count} needed")
    return ids


def _need(n, have, what):
    if n is None:
        return have
    if not isinstance(n, int) or n < 1:
        raise PoolError(f"pool size must be a positive integer, not {n!r}")
    if have < n:
        raise PoolError(f"the cases hold {have} {what}, {n} needed: add more cases")
    return n


def pool_crates(cases, n=None):
    """Crates of the cases in order, renumbered 1..n. Returns a list of Crate."""
    out = []
    for c in cases:
        _usable(c, "A")
        out.extend(c.crates)
    n = _need(n, len(out), "crates")
    return [Crate(i + 1, k.cat, k.weight, k.value, k.expiry, k.serial) for i, k in enumerate(out[:n])]


def pool_alarms(cases, n=None):
    """Alarms of the cases in order, ticks shifted past the previous case, renumbered 1..n."""
    out, offset = [], 0
    for c in cases:
        _usable(c, "D")
        alarms = sorted(c.incidents, key=lambda a: (a.tick, a.alarm_id))
        if not alarms:
            continue
        first = alarms[0].tick
        shift = offset - first
        for a in alarms:
            out.append((a.tick + shift, a.priority))
        offset = out[-1][0] + 1          # the next case starts one tick after this case's last tick
    n = _need(n, len(out), "alarms")
    return [Alarm(i + 1, t, p) for i, (t, p) in enumerate(out[:n])]


def pool_log(cases, n=None):
    """Radio logs of the cases joined by '_', cut to n symbols."""
    parts = []
    for c in cases:
        _usable(c, "E")
        parts.append(c.radio_log)
    log = "_".join(parts)
    n = _need(n, len(log), "log symbols")
    return log[:n]


def pool_reports(cases, n=None):
    """(report_a, report_b): the first report pair of each case joined by '_', each cut to n."""
    a_parts, b_parts = [], []
    for c in cases:
        _usable(c, "E")
        a_parts.append(c.report_a)
        b_parts.append(c.report_b)
    a, b = "_".join(a_parts), "_".join(b_parts)
    if n is None:
        return a, b
    n = _need(n, min(len(a), len(b)), "report symbols (shorter report)")
    return a[:n], b[:n]
