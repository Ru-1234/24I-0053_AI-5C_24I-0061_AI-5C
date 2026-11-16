"""Load the LIFELINE master dataset into typed Case objects.

Sources:
  * a folder of CSV files, one per sheet (<sheet>.csv), as released for Iteration 2
  * an .xlsx workbook with the same sheets (our Iteration 1 cases.xlsx, test files)

Three entry points:
  * load_index(path)            cases sheet only (master order, tiers) - for picking samples
  * load(path, case_ids=[...])  only the requested cases, in memory - for modules, experiments, campaign
  * iter_cases(path)            every case, one at a time (constant memory) - for the full check

The loader never crashes on bad cells. Every problem becomes an Issue attached to the case
(or to the dataset when no case can be named); the validation layer decides what is usable.
Only standard-library code is used here (openpyxl is imported lazily for .xlsx input).
"""
import csv
import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from typing import NamedTuple, Optional

from .schema import SHEETS, REQUIRED_SHEETS

csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))  # log parts are long text cells


class DataError(Exception):
    """The dataset as a whole cannot be read (missing file, missing column, no cases)."""


@dataclass(frozen=True)
class Issue:
    case_id: str   # "*" when the problem is not tied to one case
    part: str      # data part: cases, crates, network, radio, windows, incidents, other
    message: str

    def __str__(self):
        return f"[{self.case_id}] {self.part}: {self.message}"


# Typed records (field order follows the sheet columns, minus case_id).
class Crate(NamedTuple):
    crate_id: int
    cat: int
    weight: int
    value: int
    expiry: int
    serial: int


class Location(NamedTuple):
    loc_id: int
    type: str
    penalty: int


class Road(NamedTuple):
    road_no: int
    u: int
    v: int
    minutes: int
    cable: int


class Pattern(NamedTuple):
    pattern_no: int
    pattern: str
    count: int


class Window(NamedTuple):
    window_id: int
    start: int
    finish: int
    value: int


class Alarm(NamedTuple):
    alarm_id: int
    tick: int
    priority: int


class Site(NamedTuple):
    site_no: int
    x: int
    y: int


# Which data part a sheet belongs to (for issue tagging and module usability).
PART_OF_SHEET = {
    "cases": "cases", "crates": "crates", "claims": "cases",
    "locations": "network", "roads": "network", "waves": "network",
    "radio_log": "radio", "radio_patterns": "radio", "radio_reports": "radio",
    "windows": "windows", "incidents": "incidents",
}


@dataclass
class Case:
    case_id: str
    group_seed: int
    case_no: int
    tier: str
    scenario: int
    capacity: int
    targets: tuple
    edit_bound: int
    crates: list = field(default_factory=list)       # Crate, in crate_id order
    locations: list = field(default_factory=list)    # Location, index == loc_id
    roads: list = field(default_factory=list)        # Road, index == road_no
    waves: list = field(default_factory=list)        # list of road_no lists, in wave_no order
    radio_log: str = ""                              # parts joined in part order
    patterns: list = field(default_factory=list)     # Pattern, in pattern_no order
    report_a: str = ""
    report_b: str = ""
    windows: list = field(default_factory=list)      # Window, in window_id order
    incidents: list = field(default_factory=list)    # Alarm, in alarm_id order
    sites: list = field(default_factory=list)        # Site, in site_no order
    claims: Optional[dict] = None                    # tier S only
    extra: dict = field(default_factory=dict)        # other sheets, raw tuples (not used by our modules)
    issues: list = field(default_factory=list)       # Issue objects (loader + validation)

    def bad_parts(self):
        return {i.part for i in self.issues}

    def usable(self, parts):
        """True if none of the given data parts has an issue."""
        bad = self.bad_parts()
        return not any(p in bad for p in parts)


@dataclass
class Dataset:
    order: list                  # case_ids in master order (row order of the cases sheet)
    cases: dict                  # case_id -> Case
    issues: list                 # dataset-level issues (case_id "*" or unknown case_ids)
    source: str = ""

    def __len__(self):
        return len(self.order)

    def __iter__(self):
        return (self.cases[c] for c in self.order)

    def ids_of_tier(self, tier):
        return [c for c in self.order if self.cases[c].tier == tier]


# ---------------------------------------------------------------- reading raw tables

# Sheets our engine reads by default. The others (sites, tour, pipeline, drum, sensors, safety,
# rations, windows) are skipped unless asked for: the master release is ~340 MB.
DEFAULT_SHEETS = ("cases", "crates", "locations", "roads", "waves", "radio_log",
                  "radio_patterns", "radio_reports", "incidents", "claims")


def to_int(value):
    """Exact integer from a cell. Accepts 12, '12', '12.0'; rejects '', '12.5', True, None."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"not an integer: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        raise ValueError(f"not an integer: {value!r}")
    s = str(value).strip()
    if s == "":
        raise ValueError("empty cell")
    try:
        return int(s)
    except ValueError:
        f = float(s)  # raises ValueError for text
        if f.is_integer():
            return int(f)
        raise ValueError(f"not an integer: {value!r}")


class _Source:
    """Opens the sheets of a CSV folder or a workbook and yields (row_number, cells) lazily."""

    def __init__(self, path, sheets):
        self.path = path
        self.sheets = tuple(dict.fromkeys(("cases",) + tuple(sheets)))
        unknown = [s for s in self.sheets if s not in SHEETS]
        if unknown:
            raise DataError(f"unknown sheets requested: {unknown}")
        self.is_dir = os.path.isdir(path)
        self.wb = None
        if self.is_dir:
            present = {s for s in self.sheets if os.path.exists(os.path.join(path, f"{s}.csv"))}
        elif path.lower().endswith((".xlsx", ".xlsm")) and os.path.isfile(path):
            try:
                from openpyxl import load_workbook  # optional dependency, only for .xlsx input
            except ImportError as e:
                raise DataError("reading .xlsx needs openpyxl (pip install openpyxl); CSV input does not") from e
            self.wb = load_workbook(path, read_only=True, data_only=True)
            present = {s for s in self.sheets if s in self.wb.sheetnames}
        else:
            raise DataError(f"expected a folder of CSV files or an .xlsx workbook, got: {path}")
        missing = [s for s in self.sheets if s not in present and s in REQUIRED_SHEETS]
        if missing:
            raise DataError(f"required sheets/files missing: {missing}")
        self.present = [s for s in self.sheets if s in present]

    def rows(self, sheet):
        cols = SHEETS[sheet][0]
        if self.is_dir:
            return self._csv_rows(os.path.join(self.path, f"{sheet}.csv"), sheet, cols)
        it = self.wb[sheet].iter_rows(values_only=True)
        header = next(it, None)
        header = [] if header is None else [("" if c is None else str(c)) for c in header]
        return _select_columns(sheet, header, cols, ((n, list(r)) for n, r in enumerate(it, start=2)))

    @staticmethod
    def _csv_rows(path, sheet, cols):
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            yield from _select_columns(sheet, header, cols, enumerate(reader, start=2))

    def close(self):
        if self.wb is not None:
            self.wb.close()


def _select_columns(sheet, header, cols, numbered_rows):
    """Yield (row_number, cells in our column order). Extra columns (group_no, ...) are ignored."""
    if not header:
        raise DataError(f"{sheet}: file is empty (no header row)")
    header = [h.strip() for h in header]
    lack = [c for c in cols if c not in header]
    if lack:
        raise DataError(f"{sheet}: missing columns {lack}; found {header}")
    pos = [header.index(c) for c in cols]
    width = max(pos) + 1
    for n, row in numbered_rows:
        if len(row) < width:
            row = list(row) + [None] * (width - len(row))
        if all(c is None or str(c).strip() == "" for c in row):
            continue  # blank line
        yield n, [row[p] for p in pos]


# ---------------------------------------------------------------- building cases

def _read_index(src):
    """Parse the cases sheet: master order, Case headers (no module data yet), dataset issues."""
    issues, order, cases = [], [], {}
    types = SHEETS["cases"][1]
    for n, row in src.rows("cases"):
        cid = _text(row[0])
        if not cid:
            issues.append(Issue("*", "cases", f"cases row {n}: empty case_id"))
            continue
        if cid in cases:
            issues.append(Issue(cid, "cases", f"cases row {n}: duplicate case_id"))
            continue
        try:
            v = _parse_row(row, types)
        except ValueError as e:
            issues.append(Issue(cid, "cases", f"cases row {n}: {e}; case skipped"))
            continue
        (_, seed, k, tier, scen, cap, t0, t1, t2, eb) = v[:10]
        cases[cid] = Case(cid, seed, k, tier, scen, cap, (t0, t1, t2), eb)
        cases[cid].extra["loaded"] = {"cases"}  # replaced by _fill_case when module data is read
        order.append(cid)
    if not order:
        raise DataError("no readable case in the cases sheet")
    return order, cases, issues


def _fill_case(c, raw, loaded):
    """raw: {sheet: [(row_number, cells), ...]} for this case. Parses cells, fills c, records issues."""
    g = {}
    for sheet in loaded:
        if sheet == "cases":
            continue
        types = SHEETS[sheet][1]
        part = PART_OF_SHEET.get(sheet, "other")
        parsed = []
        for n, row in raw.get(sheet, ()):
            try:
                parsed.append(_parse_row(row, types)[1:])
            except ValueError as e:
                c.issues.append(Issue(c.case_id, part, f"{sheet} row {n}: {e}"))
        if sheet != "radio_reports":  # report pairs keep file order; everything else sorts by id
            parsed.sort(key=_sort_key)
        g[sheet] = parsed

    c.extra["loaded"] = set(loaded)
    c.crates = [Crate(*r) for r in g.get("crates", [])]
    c.locations = [Location(*r) for r in g.get("locations", [])]
    c.roads = [Road(*r) for r in g.get("roads", [])]
    waves = defaultdict(list)
    for wave_no, road_no in g.get("waves", []):
        waves[wave_no].append(road_no)
    c.waves = [sorted(waves[w]) for w in sorted(waves)]
    c.extra["wave_numbers"] = sorted(waves)
    c.radio_log = "".join(text for _, text in g.get("radio_log", []))
    c.extra["log_parts"] = [p for p, _ in g.get("radio_log", [])]
    c.patterns = [Pattern(*r) for r in g.get("radio_patterns", [])]
    pairs = g.get("radio_reports", [])
    c.extra["report_pairs"] = pairs
    if "radio_reports" in loaded and not pairs:
        c.issues.append(Issue(c.case_id, "radio", "no radio_reports row"))
    if pairs:  # some groups (e.g. group 46) give several pairs; modules use the first
        c.report_a, c.report_b = pairs[0]
    c.windows = [Window(*r) for r in g.get("windows", [])]
    c.incidents = [Alarm(*r) for r in g.get("incidents", [])]
    c.sites = [Site(*r) for r in g.get("sites", [])]
    cl = g.get("claims", [])
    if cl:
        c.claims = dict(zip(SHEETS["claims"][0][1:], cl[0]))
    for s in ("tour", "pipeline_dims", "drum_prices", "sensor_edges", "sensor_cover",
              "safety_rules", "safety_planted", "rations"):
        if s in g:
            c.extra[s] = g[s]
    return c


def _text(v):
    return "" if v is None else str(v).strip()


def _parse_row(row, types):
    out = []
    for col, (cell, t) in enumerate(zip(row, types)):
        if t == "i":
            out.append(to_int(cell))
        else:
            if cell is None:
                raise ValueError(f"column {col + 1}: empty text cell")
            out.append(str(cell).strip())
    return tuple(out)


def _sort_key(r):
    return r[0] if r and isinstance(r[0], int) else 0


# ---------------------------------------------------------------- public entry points

def load_index(path):
    """Only the cases sheet: master order, tiers and headers. Fast; used to pick samples."""
    src = _Source(path, ("cases",))
    try:
        order, cases, issues = _read_index(src)
    finally:
        src.close()
    return Dataset(order, cases, issues, os.path.abspath(path))


def load(path, case_ids=None, sheets=DEFAULT_SHEETS):
    """Load cases into memory (all of them, or only case_ids). Works for any row order.

    For the full master release prefer iter_cases(), which keeps one case in memory at a time.
    """
    src = _Source(path, sheets)
    try:
        order, cases, issues = _read_index(src)
        if case_ids is not None:
            wanted = list(dict.fromkeys(case_ids))
            for cid in wanted:
                if cid not in cases:
                    raise DataError(f"case_id {cid!r} is not in the cases sheet")
            order = [c for c in order if c in set(wanted)]
            cases = {c: cases[c] for c in order}
        raw = defaultdict(lambda: defaultdict(list))
        for sheet in src.present:
            if sheet == "cases":
                continue
            unknown = set()
            for n, row in src.rows(sheet):
                cid = _text(row[0])
                if cid in cases:
                    raw[cid][sheet].append((n, row))
                elif case_ids is None:
                    unknown.add(cid)
            for cid in sorted(unknown)[:5]:
                issues.append(Issue("*", PART_OF_SHEET.get(sheet, "other"),
                                    f"{sheet}: rows for case_id {cid!r} that is not in the cases sheet"))
        for cid in order:
            _fill_case(cases[cid], raw.pop(cid, {}), src.present)
    finally:
        src.close()
    return Dataset(order, cases, issues, os.path.abspath(path))


def iter_cases(path, sheets=DEFAULT_SHEETS, dataset_issues=None):
    """Yield filled Case objects one at a time, in master order, with constant memory.

    Needs every sheet grouped by case_id in the order of the cases sheet (true for the master
    release). Raises DataError if a sheet breaks that order; use load(case_ids=...) instead.
    Dataset-level issues are appended to dataset_issues if a list is given.
    """
    src = _Source(path, sheets)
    try:
        order, cases, issues = _read_index(src)
        pos = {cid: i for i, cid in enumerate(order)}
        streams = {s: src.rows(s) for s in src.present if s != "cases"}
        ahead = {s: next(it, None) for s, it in streams.items()}
        unknown = defaultdict(set)
        for i, cid in enumerate(order):
            raw = {}
            for s, it in streams.items():
                bucket = raw.setdefault(s, [])
                while ahead[s] is not None:
                    n, row = ahead[s]
                    rid = _text(row[0])
                    p = pos.get(rid)
                    if p is None:
                        unknown[s].add(rid)
                    elif p == i:
                        bucket.append((n, row))
                    elif p > i:
                        break
                    else:
                        raise DataError(f"{s} row {n}: case {rid} appears after case {cid}; the sheet is "
                                        f"not grouped in cases order (use load(case_ids=...) instead)")
                    ahead[s] = next(it, None)
            yield _fill_case(cases.pop(cid), raw, src.present)
        for s, ids in unknown.items():
            for rid in sorted(ids)[:5]:
                issues.append(Issue("*", PART_OF_SHEET.get(s, "other"),
                                    f"{s}: rows for case_id {rid!r} that is not in the cases sheet"))
        if dataset_issues is not None:
            dataset_issues.extend(issues)
    finally:
        src.close()
