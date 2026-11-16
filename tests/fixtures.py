"""Tiny hand-checked master dataset (two cases) written as CSV files for tests.

tables() returns {sheet: [header, row, row, ...]}; tests change rows, then write_csv_folder().
Case 10-03 is tier S (with claims), case 10-26 is tier M. Values follow the data contract.
"""
import csv
import os

from src.loader.schema import SHEETS

P = ["AB", "ABAB", "ABABABAB", "AB" * 6, "AB" * 10, "AB" * 20]  # lengths 2,4,8,12,20,40


def _case_rows(cid, seed, k, tier, scen):
    r = {
        "cases": [[cid, seed, k, tier, scen, 12, 1, 2, 4, 3, 100, 6, 2, 6, 50]],
        "crates": [[cid, 1, 0, 5, 30, 100, 10000001],
                   [cid, 2, 2, 4, 40, 200, 10000002],
                   [cid, 3, 4, 6, 90, 300, 10000003]],
        "locations": [[cid, 0, "D", 0], [cid, 1, "S", 2], [cid, 2, "H", 0], [cid, 3, "J", 1], [cid, 4, "S", 4]],
        "roads": [[cid, 0, 0, 1, 5, 10], [cid, 1, 1, 2, 7, 20], [cid, 2, 2, 3, 3, 5],
                  [cid, 3, 0, 4, 10, 8], [cid, 4, 3, 4, 2, 9]],
        "waves": [[cid, 1, 1], [cid, 2, 3]],
        "radio_log": [[cid, 1, "ABAB_"], [cid, 2, "ABA-9"]],
        "radio_patterns": [[cid, i, p, 0] for i, p in enumerate(P)],
        "radio_reports": [[cid, "KITTEN", "SITTING"]],
        "windows": [[cid, 1, 0, 60, 10], [cid, 2, 60, 120, 20]],
        "incidents": [[cid, 1, 0, 5], [cid, 2, 0, 9], [cid, 3, 2, 1]],
        "sites": [[cid, 0, 0, 0], [cid, 1, 5, 5]],
        "tour": [[cid, 0, 0], [cid, 1, 1]],
        "pipeline_dims": [[cid, 0, 10], [cid, 1, 20]],
        "drum_prices": [[cid, 1, 3], [cid, 2, 7]],
        "sensor_edges": [[cid, 0, 1]],
        "sensor_cover": [[cid, 0]],
        "safety_rules": [[cid, 1, 1, -2, 3]],
        "safety_planted": [[cid, 1, 1], [cid, 2, 0], [cid, 3, 1]],
        "rations": [[cid, 0, 20, 1], [cid, 1, 30, 1]],
        "claims": [[cid, 120, 2, 30, 7, 20, 1]] if tier == "S" else [],
    }
    return r


def tables():
    out = {s: [list(cols)] for s, (cols, _) in SHEETS.items()}
    for spec in (("10-03", 10, 3, "S", 4), ("10-26", 10, 26, "M", 3)):
        for sheet, rows in _case_rows(*spec).items():
            out[sheet].extend(rows)
    return out


def write_csv_folder(folder, t=None, skip=()):
    t = tables() if t is None else t
    os.makedirs(folder, exist_ok=True)
    for sheet, rows in t.items():
        if sheet in skip:
            continue
        with open(os.path.join(folder, f"{sheet}.csv"), "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
    return folder


def find_row(t, sheet, case_id, key):
    """Index of the row in t[sheet] with this case_id and second column == key."""
    for i, r in enumerate(t[sheet]):
        if i and r[0] == case_id and r[1] == key:
            return i
    raise KeyError((sheet, case_id, key))
