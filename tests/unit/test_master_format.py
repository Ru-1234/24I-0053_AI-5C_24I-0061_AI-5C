"""Loader behaviour needed for the master release (master_release_v1).

The release adds group_no and orig_case_id columns, is ~340 MB, keeps every table grouped in
cases order, and group 46 gives several report pairs per case.
"""
import os
import tempfile
import unittest

from src.loader import load, load_index, iter_cases, DataError
from src.validation import validate_case, require, InvalidInputError
from tests import fixtures as fx


def with_master_columns(t):
    """Append group_no and orig_case_id to every sheet, like the master release."""
    for sheet, rows in t.items():
        rows[0] = rows[0] + ["group_no", "orig_case_id"]
        for r in rows[1:]:
            r.extend([r[0].split("-")[0], r[0]])
    return t


class MasterFormatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "m")

    def tearDown(self):
        self.tmp.cleanup()

    def test_extra_columns_are_ignored(self):
        ds = load(fx.write_csv_folder(self.dir, with_master_columns(fx.tables())))
        for c in ds:
            validate_case(c)
            self.assertEqual(c.issues, [], [str(i) for i in c.issues])

    def test_load_only_requested_cases(self):
        ds = load(fx.write_csv_folder(self.dir), case_ids=["10-26"])
        self.assertEqual(ds.order, ["10-26"])
        self.assertEqual(len(ds.cases["10-26"].crates), 3)

    def test_unknown_requested_case(self):
        with self.assertRaises(DataError):
            load(fx.write_csv_folder(self.dir), case_ids=["77-01"])

    def test_iter_cases_matches_load(self):
        d = fx.write_csv_folder(self.dir)
        full = load(d)
        streamed = list(iter_cases(d))
        self.assertEqual([c.case_id for c in streamed], full.order)
        for c in streamed:
            f = full.cases[c.case_id]
            for attr in ("crates", "locations", "roads", "waves", "radio_log", "patterns",
                         "report_a", "report_b", "incidents", "claims"):
                self.assertEqual(getattr(c, attr), getattr(f, attr), attr)

    def test_iter_cases_rejects_ungrouped_sheet_but_load_works(self):
        t = fx.tables()
        inc = t["incidents"]
        t["incidents"] = [inc[0]] + [r for r in inc[1:] if r[0] == "10-26"] + [r for r in inc[1:] if r[0] == "10-03"]
        d = fx.write_csv_folder(self.dir, t)
        with self.assertRaises(DataError):
            list(iter_cases(d))
        self.assertEqual(len(load(d).cases["10-03"].incidents), 3)

    def test_several_report_pairs_are_accepted(self):
        t = fx.tables()
        t["radio_reports"].insert(2, ["10-03", "ABC", "ABD"])
        c = load(fx.write_csv_folder(self.dir, t)).cases["10-03"]
        validate_case(c)
        self.assertEqual(c.issues, [], [str(i) for i in c.issues])
        self.assertEqual((c.report_a, c.report_b), ("KITTEN", "SITTING"))  # first pair in file order
        self.assertEqual(len(c.extra["report_pairs"]), 2)

    def test_default_sheets_skip_windows_and_require_says_so(self):
        c = load(fx.write_csv_folder(self.dir)).cases["10-03"]
        self.assertEqual(c.windows, [])
        validate_case(c)
        self.assertEqual(c.issues, [])
        require(c, "A")
        with self.assertRaises(InvalidInputError) as cm:
            require(c, "C")
        self.assertIn("not loaded", str(cm.exception))
        c2 = load(self.dir, sheets=("windows",)).cases["10-03"]
        self.assertEqual(len(c2.windows), 2)

    def test_index_only(self):
        idx = load_index(fx.write_csv_folder(self.dir))
        self.assertEqual(idx.order, ["10-03", "10-26"])
        self.assertEqual(idx.ids_of_tier("M"), ["10-26"])
        with self.assertRaises(InvalidInputError):
            require(idx.cases["10-03"], "A")  # no module data in an index


if __name__ == "__main__":
    unittest.main()
