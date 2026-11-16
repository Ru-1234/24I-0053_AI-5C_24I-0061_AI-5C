import os
import tempfile
import unittest

from src.loader import load
from src.validation import validate_dataset, require, usable_ids, InvalidInputError
from tests import fixtures as fx


class ValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def load_with(self, change=None):
        t = fx.tables()
        if change:
            change(t)
        return validate_dataset(load(fx.write_csv_folder(os.path.join(self.tmp.name, "m"), t)))

    def assert_only_bad(self, ds, part, words, case_id="10-03"):
        c = ds.cases[case_id]
        self.assertEqual(c.bad_parts(), {part}, [str(i) for i in c.issues])
        self.assertTrue(any(words in i.message for i in c.issues), [str(i) for i in c.issues])

    def test_valid_fixture_has_no_issues(self):
        ds = self.load_with()
        for c in ds:
            self.assertEqual(c.issues, [], [str(i) for i in c.issues])
        for m in ("A", "B", "D", "E", "CAMPAIGN"):
            self.assertEqual(usable_ids(ds, m), ["10-03", "10-26"])

    # crates (module A)
    def test_weight_zero(self):
        def ch(t): t["crates"][fx.find_row(t, "crates", "10-03", 1)][3] = 0
        ds = self.load_with(ch)
        self.assert_only_bad(ds, "crates", "weight")
        with self.assertRaises(InvalidInputError):
            require(ds.cases["10-03"], "A")
        require(ds.cases["10-03"], "B")  # other modules still run

    def test_crate_id_gap(self):
        def ch(t): t["crates"][fx.find_row(t, "crates", "10-03", 3)][1] = 5
        self.assert_only_bad(self.load_with(ch), "crates", "crate_id")

    def test_capacity_zero(self):
        def ch(t): t["cases"][1][5] = 0
        self.assert_only_bad(self.load_with(ch), "crates", "capacity")

    # network (module B)
    def test_road_to_missing_location(self):
        def ch(t): t["roads"][fx.find_row(t, "roads", "10-03", 4)][3] = 9
        self.assert_only_bad(self.load_with(ch), "network", "missing location")

    def test_zero_minutes_breaks_dijkstra_assumption(self):
        def ch(t): t["roads"][fx.find_row(t, "roads", "10-03", 0)][4] = 0
        self.assert_only_bad(self.load_with(ch), "network", "minutes")

    def test_wave_closes_missing_road(self):
        def ch(t): t["waves"][fx.find_row(t, "waves", "10-03", 2)][2] = 77
        self.assert_only_bad(self.load_with(ch), "network", "does not exist")

    def test_waves_not_disjoint(self):
        def ch(t): t["waves"][fx.find_row(t, "waves", "10-03", 2)][2] = 1
        self.assert_only_bad(self.load_with(ch), "network", "disjoint")

    def test_waves_numbered_from_zero_are_fine(self):
        def ch(t):
            for r in t["waves"][1:]:
                r[1] -= 1  # 1,2 -> 0,1 (several groups in the master release do this)
        ds = self.load_with(ch)
        self.assertEqual(ds.cases["10-03"].issues, [])
        self.assertEqual(ds.cases["10-03"].waves, [[1], [3]])

    def test_waves_with_a_gap(self):
        def ch(t): t["waves"][fx.find_row(t, "waves", "10-03", 2)][1] = 4
        self.assert_only_bad(self.load_with(ch), "network", "wave numbers")

    def test_target_is_junction(self):
        def ch(t): t["cases"][1][8] = 3  # location 3 is a junction
        self.assert_only_bad(self.load_with(ch), "network", "target 3")

    def test_disconnected_network(self):
        def ch(t):
            t["roads"] = [r for r in t["roads"] if not (r[0] == "10-03" and r[1] in (3, 4))]
            t["waves"] = [r for r in t["waves"] if not (r[0] == "10-03" and r[2] == 3)]
        self.assert_only_bad(self.load_with(ch), "network", "not connected")

    def test_hq_not_depot(self):
        def ch(t): t["locations"][fx.find_row(t, "locations", "10-03", 0)][2] = "S"
        self.assert_only_bad(self.load_with(ch), "network", "HQ")

    # incidents (module D)
    def test_priority_eleven(self):
        def ch(t): t["incidents"][fx.find_row(t, "incidents", "10-26", 2)][3] = 11
        ds = self.load_with(ch)
        self.assert_only_bad(ds, "incidents", "priority", case_id="10-26")
        self.assertEqual(usable_ids(ds, "D"), ["10-03"])

    def test_ticks_decrease(self):
        def ch(t): t["incidents"][fx.find_row(t, "incidents", "10-03", 3)][2] = -1
        self.assert_only_bad(self.load_with(ch), "incidents", "ticks")

    # radio (module E)
    def test_log_symbol_outside_alphabet(self):
        def ch(t): t["radio_log"][fx.find_row(t, "radio_log", "10-03", 1)][2] = "ab#"
        self.assert_only_bad(self.load_with(ch), "radio", "alphabet")

    def test_wrong_pattern_length(self):
        def ch(t): t["radio_patterns"][fx.find_row(t, "radio_patterns", "10-03", 5)][2] = "AB"
        self.assert_only_bad(self.load_with(ch), "radio", "lengths")

    def test_edit_bound_too_large(self):
        def ch(t): t["cases"][1][9] = 99
        self.assert_only_bad(self.load_with(ch), "radio", "edit_bound")

    # identity / claims
    def test_wrong_tier(self):
        def ch(t): t["cases"][1][3] = "M"
        self.assert_only_bad(self.load_with(ch), "cases", "tier")

    def test_tier_s_without_claims(self):
        def ch(t): t["claims"] = t["claims"][:1]
        ds = self.load_with(ch)
        self.assert_only_bad(ds, "cases", "claims")
        with self.assertRaises(InvalidInputError):
            require(ds.cases["10-03"], "B")  # a bad cases row blocks every module

    def test_unknown_module(self):
        ds = self.load_with()
        with self.assertRaises(InvalidInputError):
            require(ds.cases["10-03"], "Z")


if __name__ == "__main__":
    unittest.main()
