"""Seven-day campaign coordinator on the hand-checked fixture (tests/fixtures.py).

Fixture case 10-03: capacity 12; crates (id, cat, weight, value) 1 (0, 5, 30), 2 (2, 4, 40), 3 (4, 6, 90);
map 0-1 5, 1-2 7, 2-3 3, 0-4 10, 3-4 2 (roads 0..4), penalties [0, 2, 0, 1, 4]; waves [road 1], [road 3];
targets (1, 2, 4); alarms (1, t0, p5), (2, t0, p9), (3, t2, p1).
"""
import os
import tempfile
import unittest

from src.campaign import (DAYS, PLANS, CAMPAIGN_SHEETS, play_day, run_campaign, compare, difference_problems,
                          render_campaign, render_summary, all_problems, radio_summary)
from src.loader import load
from src.validation import validate_case, InvalidInputError
from tests import fixtures as fx


def fixture_tables():
    """The fixture with the true phrase counts of its log "ABAB_ABA-9" (AB 3, ABAB 1, others 0)."""
    t = fx.tables()
    for cid in ("10-03", "10-26"):
        t["radio_patterns"][fx.find_row(t, "radio_patterns", cid, 0)][3] = 3
        t["radio_patterns"][fx.find_row(t, "radio_patterns", cid, 1)][3] = 1
    return t


def load_case(t=None, cid="10-03"):
    with tempfile.TemporaryDirectory() as tmp:
        folder = fx.write_csv_folder(os.path.join(tmp, "m"), fixture_tables() if t is None else t)
        c = load(folder, case_ids=[cid], sheets=CAMPAIGN_SHEETS).cases[cid]
    validate_case(c)
    return c


class CampaignDaysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case()
        cls.p = run_campaign(cls.case, "primary")
        cls.b = run_campaign(cls.case, "baseline")

    def test_seven_days_in_order_and_no_problems(self):
        self.assertEqual([d.day for d in self.p.days], list(DAYS))
        self.assertEqual([d.event for d in self.p.days],
                         ["Normal", "Storm", "Food shortage", "Dangerous area", "Medical emergency", "Flood",
                          "Evacuation"])
        self.assertEqual(self.p.problems, [])
        self.assertEqual(self.b.problems, [])
        self.assertEqual(difference_problems(compare(self.p, self.b)), [])

    def test_destinations_of_the_calendar(self):
        self.assertEqual([d.target for d in self.p.days], [1, 2, 4, 1, 2, 4, 1])   # target_0,1,2,0,1,2,0

    def test_day_1_cheapest_route(self):
        d = self.p.days[0]
        self.assertTrue(d.trip)
        self.assertEqual((d.route.path, d.cost), ((0, 1), 7))      # 5 minutes + penalty 2 of location 1

    def test_day_2_storm_minutes_and_wave_0(self):
        d = self.p.days[1]                                        # road 1 (1-2) closed
        self.assertEqual(d.blocked, 1)
        # 0-4-3-2: ceil(1.5*10)=15 + 4, ceil(1.5*2)=3 + 1, ceil(1.5*3)=5 + 0
        self.assertEqual((d.route.path, d.cost), ((0, 4, 3, 2), 28))

    def test_day_4_doubled_penalties(self):
        d = self.p.days[3]                                        # penalty 2 of location 1 becomes 4
        self.assertEqual((d.route.path, d.cost), ((0, 1), 9))

    def test_day_6_flood_cuts_off_the_destination(self):
        d = self.p.days[5]                                        # roads 1 and 3 closed: only 0-1 left
        self.assertFalse(d.trip)
        self.assertIsNone(d.route)
        self.assertIsNone(d.load)
        self.assertEqual(d.reachable, 2)
        self.assertEqual(len(d.dispatch.order), 3)                # alarms are still answered
        self.assertIn("trip skipped", " ".join(d.checks))

    def test_day_7_evacuation_has_no_loading(self):
        d = self.p.days[6]
        self.assertTrue(d.trip)
        self.assertIsNone(d.load)
        self.assertEqual(d.cost, 7)

    def test_values_of_the_day(self):
        values = [d.value for d in self.p.days]
        # day 1: {2, 3} 130; day 3 food x2: crate 1 worth 60 -> {1, 3} 150; day 5 medicine x3: crate 2 worth 120
        self.assertEqual(values, [130, 130, 150, 130, 210, 0, 0])
        self.assertEqual(self.p.days[2].load.crate_ids, (1, 3))

    def test_extra_alarms_of_days_2_and_5(self):
        d2, d5 = self.p.days[1], self.p.days[4]
        self.assertEqual((d2.extra_alarm, d5.extra_alarm), (9, 10))
        self.assertEqual(d2.dispatch.order[:2], (2, 4))           # two priority-9 alarms at tick 0: lower id first
        self.assertEqual(d5.dispatch.order[0], 4)                 # the priority-10 alarm goes first
        self.assertEqual(self.p.days[0].dispatch.order, (2, 1, 3))

    def test_baseline_uses_the_baseline_algorithms(self):
        d = self.b.days[0]
        self.assertEqual((d.route.algorithm, d.load.algorithm, d.dispatch.algorithm),
                         ("bellman-ford", "greedy", "list-scan"))
        self.assertEqual(self.b.radio.search, "naive")

    def test_compare_same_costs_and_orders(self):
        diffs = compare(self.p, self.b)
        self.assertEqual(len(diffs), 7)
        for d in diffs:
            self.assertEqual(d.cost, d.baseline_cost)
            self.assertTrue(d.same_order)
            self.assertGreaterEqual(d.value, d.baseline_value)
        self.assertGreater(diffs[0].baseline_route_ops, diffs[0].route_ops)   # BF examines more steps

    def test_measures(self):
        m = self.p.measures()
        self.assertEqual(m["trips"], 6)
        self.assertEqual(m["skipped"], [6])
        self.assertEqual(m["route_cost"], 7 + 28 + 24 + 9 + 14 + 7)
        self.assertEqual(m["cargo_value"], 750)
        self.assertEqual(m["alarms_answered"], 3 * 5 + 4 * 2)
        self.assertEqual(m["problems"], 0)

    def test_radio_summary(self):
        r = self.p.radio
        self.assertEqual([f for _, _, f, _ in r.phrases], [3, 1, 0, 0, 0, 0])
        self.assertEqual((r.distance, r.bits, r.fixed_bits), (3, 21, 60))
        self.assertEqual(self.b.radio.distance, 3)                # the recursion finishes on KITTEN/SITTING
        self.assertEqual(r.problems, [])

    def test_render(self):
        text = render_campaign(self.p, self.b)
        self.assertIn("Seven-day campaign on case 10-03", text)
        self.assertEqual(text.count("result: all OK"), 7)
        self.assertIn("trip skipped: the destination is cut off", text)
        self.assertIn("load: none (evacuation day, no loading)", text)
        self.assertIn("Constraints: all checks passed", text)
        md = render_summary([(self.p, self.b)], {"10-03": "fixture"})
        self.assertIn("| 10-03 | S | 4 |", md)
        self.assertIn("10-03 day 6 (Flood): destination 4 cut off", md)


class CampaignScenariosTest(unittest.TestCase):
    def test_greedy_trap_is_reported(self):
        t = fixture_tables()
        crates = t["crates"]
        # trap 47 in small: capacity 12; crate 1 ratio 59/7 beats crate 2 ratio 100/12 and blocks it
        crates[fx.find_row(t, "crates", "10-03", 1)][3:5] = [7, 59]
        crates[fx.find_row(t, "crates", "10-03", 2)][3:5] = [12, 100]
        crates[fx.find_row(t, "crates", "10-03", 3)][3:5] = [6, 10]
        c = load_case(t)
        p, b = run_campaign(c, "primary"), run_campaign(c, "baseline")
        d = compare(p, b)[0]
        self.assertEqual((d.value, d.baseline_value, d.value_gap), (100, 59, 41))
        self.assertEqual(all_problems(p, b), [])
        self.assertIn("greedy load 59 vs DP 100 (41.00 % lost)", render_summary([(p, b)]))

    def test_dearer_fewest_roads_route(self):
        t = fixture_tables()
        t["roads"][fx.find_row(t, "roads", "10-03", 0)][4] = 60      # road 0-1 now 60 minutes
        c = load_case(t)
        p, b = run_campaign(c, "primary"), run_campaign(c, "baseline")
        d, day1 = compare(p, b)[0], p.days[0]                        # day 1: destination 1, open map
        # cheapest 0-4-3-2-1: (10+4) + (2+1) + (3+0) + (7+2) = 29; fewest roads 0-1: 60 + 2 = 62
        self.assertEqual((day1.route.path, d.cost), ((0, 4, 3, 2, 1), 29))
        self.assertEqual((day1.fewest.path, d.fewest_cost), ((0, 1), 62))
        self.assertAlmostEqual(d.fewest_ratio, 62 / 29)
        self.assertEqual(all_problems(p, b), [])
        self.assertIn("fewest-roads route (1 roads) costs 2.14 x the cheapest (4 roads)", render_summary([(p, b)]))

    def test_unusable_incidents_stop_the_campaign(self):
        t = fixture_tables()
        t["incidents"][fx.find_row(t, "incidents", "10-03", 1)][3] = 0   # priority 0 is invalid
        c = load_case(t)
        with self.assertRaises(InvalidInputError):
            run_campaign(c)

    def test_unusable_radio_only_skips_module_e(self):
        t = fixture_tables()
        t["radio_log"][fx.find_row(t, "radio_log", "10-03", 1)][2] = "ab!"   # not in the alphabet
        c = load_case(t)
        p = run_campaign(c)
        self.assertIn("Module E skipped", p.radio.note)
        self.assertEqual(p.problems, [])
        self.assertEqual(len(p.days), 7)

    def test_bad_day_and_plan(self):
        c = load_case()
        with self.assertRaises(InvalidInputError):
            play_day(c, 8)
        with self.assertRaises(InvalidInputError):
            play_day(c, 1, "fastest")
        self.assertEqual(sorted(PLANS), ["baseline", "primary"])

    def test_compare_needs_the_same_case(self):
        p = run_campaign(load_case(), "primary")
        q = run_campaign(load_case(cid="10-26"), "baseline")
        with self.assertRaises(InvalidInputError):
            compare(p, q)

    def test_radio_summary_alone(self):
        s = radio_summary(load_case(), "baseline")
        self.assertEqual((s.search, s.edit, s.code), ("naive", "recursion", "fixed"))
        self.assertEqual(s.bits, 60)


if __name__ == "__main__":
    unittest.main()
