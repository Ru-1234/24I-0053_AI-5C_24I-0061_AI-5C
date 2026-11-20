"""results.csv: one row per run, with exactly the columns of Section 7.3 of the statement.

  module, experiment, algorithm, instance, size, size2, time_s, time_iqr_s, ops, mem_bytes, status, note

* size / size2: the experiment's size variables (e.g. n and W); size2 is empty when unused.
* time_s / time_iqr_s: median and interquartile range of the 5 timed runs, in seconds (empty for DNF).
* ops: the experiment's main operation count (defined per experiment in src/bench/plan.py);
  preprocessing counts are written in the note as "pre: name=value".
* mem_bytes: peak Python allocation beyond the input (tracemalloc), empty if not measured.
* status: OK, DNF or FAIL.
"""
import csv
import os
from dataclasses import dataclass, asdict

from .timer import Measurement

COLUMNS = ["module", "experiment", "algorithm", "instance", "size", "size2", "time_s", "time_iqr_s",
           "ops", "mem_bytes", "status", "note"]
STATUSES = ("OK", "DNF", "FAIL")


@dataclass
class ResultRow:
    module: str
    experiment: str
    algorithm: str
    instance: str
    size: int
    size2: object = ""
    time_s: object = ""
    time_iqr_s: object = ""
    ops: object = ""
    mem_bytes: object = ""
    status: str = "OK"
    note: str = ""

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}, not {self.status!r}")


def row_from(measurement, module, experiment, algorithm, instance, size, size2="",
             op_key=None, pre_keys=(), note=""):
    """Turn a Measurement into a ResultRow. op_key picks the main count from measurement.ops."""
    m = measurement
    if not isinstance(m, Measurement):
        raise TypeError("measurement must be a Measurement")
    ops = m.ops.get(op_key, "") if op_key else ""
    parts = [p for p in (note, m.note) if p]
    pre = [f"{k}={m.ops[k]}" for k in pre_keys if k in m.ops]
    if pre:
        parts.append("pre: " + " ".join(pre))
    return ResultRow(module, experiment, algorithm, instance, size, size2,
                     "" if m.median_s is None else m.median_s,
                     "" if m.iqr_s is None else m.iqr_s,
                     ops, "" if m.mem_bytes is None else m.mem_bytes, m.status, "; ".join(parts))


def _fmt(v):
    if isinstance(v, float):
        return f"{v:.6g}"
    return "" if v is None else str(v)


def append_rows(path, rows):
    """Append rows to a results CSV; writes the header if the file is new or empty.

    Refuses to append to a file whose header is not COLUMNS (so two formats are never mixed).
    """
    rows = list(rows)
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    if not new:
        with open(path, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f), None)
        if header != COLUMNS:
            raise ValueError(f"{path} has header {header}, expected {COLUMNS}")
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(COLUMNS)
        for r in rows:
            d = asdict(r) if isinstance(r, ResultRow) else dict(r)
            w.writerow([_fmt(d.get(c, "")) for c in COLUMNS])
    return len(rows)


def _num(s):
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        return float(s)


def read_rows(path):
    """Read a results CSV back into ResultRow objects (numbers parsed, empty cells -> None/'')."""
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        if r.fieldnames != COLUMNS:
            raise ValueError(f"{path} has header {r.fieldnames}, expected {COLUMNS}")
        for d in r:
            out.append(ResultRow(
                d["module"], d["experiment"], d["algorithm"], d["instance"], _num(d["size"]),
                _num(d["size2"]) if d["size2"] != "" else "",
                _num(d["time_s"]), _num(d["time_iqr_s"]), _num(d["ops"]), _num(d["mem_bytes"]),
                d["status"], d["note"]))
    return out
