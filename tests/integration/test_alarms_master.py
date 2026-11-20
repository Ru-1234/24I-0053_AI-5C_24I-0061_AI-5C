"""Module D end to end: the `alarms` command, and the master dataset (reference order on tier S,
all three queues on the seed-10 samples, every campaign day, backlog on the busy scenarios).

The master tests run only when data/master/cases.csv exists (the CSVs are not in the repository).
"""
import contextlib
import io
import os
import tempfile
import unittest

from src.loader import load, load_index, sample_ids
from src.main import main
from src.modules.alarms import dispatch_alarms, day_alarms, check_dispatch, summary, ALGORITHMS
from src.validation import validate_case
from tests import fixtures as fx
from tests.reference.queue_reference import release_order

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))
D_SHEETS = ("cases", "incidents")


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class AlarmsCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def test_alarms_one_case(self):
        code, out, _ = run_cli(["alarms", "--case", "10-03", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0, out)
        self.assertIn("3 alarms, ticks 0..2, priorities 1..9", out)
        self.assertEqual(out.count("check: OK"), 3)                # binary-heap, list-scan, bucket
        self.assertIn("Same release order from all three: yes", out)
        self.assertIn("0: #2 p9 t0, 1: #1 p5 t0, 2: #3 p1 t2", out)
        self.assertIn("Still waiting after the last arrival tick (2): 0 of 3", out)

    def test_campaign_day_5_adds_a_priority_10_alarm(self):
        code, out, _ = run_cli(["alarms", "--case", "10-03", "--day", "5", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0, out)
        self.assertIn("alarm #4 of priority 10 added at tick 0", out)
        self.assertIn("0: #4 p10 t0, 1: #2 p9 t0", out)

    def test_check_command(self):
        code, out, _ = run_cli(["alarms", "--check", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0, out)
        self.assertIn("binary-heap order valid (urgency, one per tick): 2/2 cases", out)
        self.assertIn("bucket = binary-heap:                          2/2 cases", out)
        self.assertIn("2/2 cases", out)

    def test_check_skips_unusable_incidents(self):
        t = fx.tables()
        t["incidents"][fx.find_row(t, "incidents", "10-26", 1)][3] = 0       # priority 0
        code, out, _ = run_cli(["alarms", "--check", "--data", fx.write_csv_folder(self.dir, t)])
        self.assertEqual(code, 0, out)
        self.assertIn("1/1 cases", out)
        self.assertIn("1 skipped (incident data unusable)", out)

    def test_unknown_case_is_an_error_not_a_crash(self):
        code, _, err = run_cli(["alarms", "--case", "99-99", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("99-99", err)


@unittest.skipUnless(HAVE_MASTER, "master dataset not present in data/master/")
class MasterModuleDTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = load_index(MASTER)
        cls.s_ids = index.ids_of_tier("S")
        cls.samples = [cid for t in ("S", "M", "L", "X") for cid in sample_ids(index, t, 5, allow_short=True)]
        ids = list(dict.fromkeys(cls.s_ids + cls.samples))
        cls.ds = load(MASTER, case_ids=ids, sheets=D_SHEETS)     # one read of the incidents file
        for cid in ids:
            validate_case(cls.ds.cases[cid])

    def test_tier_s_all_queues_match_the_reference(self):
        """Every tier-S case: binary heap = list scan = buckets = the heapq reference, valid order."""
        wrong = []
        for cid in self.s_ids:
            c = self.ds.cases[cid]
            ref = release_order(c.incidents)
            for algo in ALGORITHMS:
                d = dispatch_alarms(c, algo)
                if d.releases() != ref or check_dispatch(c.incidents, d):
                    wrong.append((cid, algo))
        self.assertEqual(wrong, [], f"{len(wrong)} problems: {wrong[:10]}")

    def test_samples_every_campaign_day(self):
        """Seed-10 samples of every tier, Days 1-7: heap = buckets = reference; the list scan agrees too
        (on every day up to 1,000 alarms, on Day 1 only above that, to keep the test short)."""
        wrong = []
        for cid in self.samples:
            c = self.ds.cases[cid]
            for day in range(1, 8):
                alarms = day_alarms(c, day)
                ref = release_order(alarms)
                algos = ALGORITHMS if day == 1 or len(alarms) <= 1000 else ("binary-heap", "bucket")
                for algo in algos:
                    d = dispatch_alarms(c, algo, day)
                    if d.releases() != ref or check_dispatch(alarms, d):
                        wrong.append((cid, day, algo))
        self.assertEqual(wrong, [], f"{len(wrong)} problems: {wrong[:10]}")

    def test_heap_beats_list_scan_on_the_largest_sample(self):
        c = max((self.ds.cases[cid] for cid in self.samples), key=lambda c: len(c.incidents))
        h, ls = dispatch_alarms(c, "binary-heap"), dispatch_alarms(c, "list-scan")
        self.assertLess(h.ops["comparisons"], ls.ops["comparisons"], c.case_id)

    def test_a_backlog_builds_up_somewhere(self):
        """More than one arrival per tick on average leaves alarms waiting after the last arrival."""
        shares = []
        for cid in self.samples:
            c = self.ds.cases[cid]
            s = summary(c.incidents, dispatch_alarms(c))
            shares.append(s["waiting_at_last_arrival"] / s["alarms"])
        self.assertGreater(max(shares), 0.1)


if __name__ == "__main__":
    unittest.main()
