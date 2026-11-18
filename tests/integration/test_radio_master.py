"""Module E end to end: the `radio` command, and the master dataset (published counts,
edit_bound, Huffman validity, trap 49).

The master tests run only when data/master/cases.csv exists (the CSVs are not in the repository).
On the master, the published phrase counts are overlapping occurrence counts (the Iteration 1
validator counts them with str.find from i + 1), and edit_bound lies between the true edit
distance and len(a) + len(b).
"""
import contextlib
import io
import os
import tempfile
import unittest

from src.loader import load, load_index, sample_ids
from src.main import main
from src.modules.radio import (search_phrases, count_mismatches, compare_reports, compress_log,
                               check_script, check_code, kmp_search, naive_search)
from src.validation import validate_case
from tests import fixtures as fx
from tests.reference.radio_reference import all_occurrences, optimal_code_length

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))
E_SHEETS = ("cases", "radio_log", "radio_patterns", "radio_reports")


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


def true_count_tables():
    """Fixture tables with the real overlapping counts of the fixture log (AB 3, ABAB 1, others 0)."""
    t = fx.tables()
    for cid in ("10-03", "10-26"):
        for pno, count in ((0, 3), (1, 1)):
            t["radio_patterns"][fx.find_row(t, "radio_patterns", cid, pno)][3] = count
    return t


class RadioCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def test_radio_one_case(self):
        code, out, _ = run_cli(["radio", "--case", "10-03", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 0)
        self.assertIn("3 matches [0, 2, 5]", out)
        self.assertIn("dp: distance 3, 3 edits", out)
        self.assertIn("replace a[0] K->S; replace a[4] E->I; insert G before a[6]", out)
        self.assertIn("edit_bound 3: OK", out)
        self.assertIn("recursion: distance 3", out)
        self.assertIn("huffman: 21 bits", out)
        self.assertIn("fixed: 60 bits", out)
        self.assertEqual(out.count("check: OK"), 3)
        self.assertNotIn("DIFFER", out)

    def test_check_command(self):
        code, out, _ = run_cli(["radio", "--check", "--data", fx.write_csv_folder(self.dir, true_count_tables())])
        self.assertEqual(code, 0, out)
        self.assertIn("published counts: 2/2", out)
        self.assertIn("valid script:    2/2", out)

    def test_check_command_reports_a_wrong_count(self):
        # the fixture's own counts are 0, so phrases #0 and #1 are reported as possible data defects
        code, out, _ = run_cli(["radio", "--check", "--tier", "S", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 3)
        self.assertIn("10-03: phrase #0 found 3 times, published count 0", out)
        self.assertNotIn("10-26", out)

    def test_check_command_reports_a_bound_below_the_distance(self):
        t = true_count_tables()
        t["cases"][fx.find_row(t, "cases", "10-26", 10)][9] = 2    # edit_bound 2 < distance 3
        code, out, _ = run_cli(["radio", "--check", "--data", fx.write_csv_folder(self.dir, t)])
        self.assertEqual(code, 3)
        self.assertIn("10-26: edit distance 3, edit_bound 2", out)

    def test_unknown_case_is_an_error_not_a_crash(self):
        code, _, err = run_cli(["radio", "--case", "99-99", "--data", fx.write_csv_folder(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("99-99", err)


@unittest.skipUnless(HAVE_MASTER, "master dataset not present in data/master/")
class MasterModuleETest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = load_index(MASTER)
        cls.s_ids = index.ids_of_tier("S")
        cls.m_ids = index.ids_of_tier("M")
        cls.samples = [cid for t in ("S", "M", "L", "X") for cid in sample_ids(index, t, 5)]
        cls.trap49 = [c for c in index.order if index.cases[c].case_no == 49]
        ids = list(dict.fromkeys(cls.s_ids + cls.m_ids + cls.samples + cls.trap49))
        cls.ds = load(MASTER, case_ids=ids, sheets=E_SHEETS)   # one read of the radio files
        for cid in ids:
            validate_case(cls.ds.cases[cid])

    def test_phrase_counts_tier_s(self):
        """KMP finds exactly the published number of matches of every phrase on every tier-S case."""
        wrong = []
        for cid in self.s_ids:
            c = self.ds.cases[cid]
            wrong += [(cid,) + w for w in count_mismatches(c, search_phrases(c, "kmp"))]
        self.assertEqual(wrong, [], f"{len(wrong)} (case, phrase, found, count): {wrong[:10]}")

    def test_seed_10_samples_kmp_naive_reference_agree(self):
        """On the seed-10 samples of every tier: KMP = naive = str.find reference = published count."""
        for cid in self.samples:
            c = self.ds.cases[cid]
            kmp, naive = search_phrases(c, "kmp"), search_phrases(c, "naive")
            for p, k, nv in zip(c.patterns, kmp, naive):
                self.assertEqual(k.positions, nv.positions, f"{cid} #{p.pattern_no}")
                self.assertEqual(list(k.positions), all_occurrences(c.radio_log, p.pattern), f"{cid} #{p.pattern_no}")
                self.assertEqual(len(k.positions), p.count, f"{cid} #{p.pattern_no}")
                self.assertLessEqual(k.ops["comparisons"], 2 * len(c.radio_log), cid)

    def test_edit_distance_tiers_s_and_m(self):
        """distance <= edit_bound and the script turns a into b, on every tier-S and tier-M case."""
        wrong = []
        for cid in self.s_ids + self.m_ids:
            c = self.ds.cases[cid]
            dp = compare_reports(c)
            problems = check_script(c.report_a, c.report_b, dp)
            if problems or dp.distance > c.edit_bound:
                wrong.append((cid, dp.distance, c.edit_bound, problems))
        self.assertEqual(wrong, [], f"{len(wrong)} (case, distance, edit_bound, problems): {wrong[:10]}")

    def test_edit_distance_seed_10_samples(self):
        """Same check on the long reports of the seed-10 samples of tiers L and X (up to 1,000 symbols)."""
        for cid in self.samples[10:]:
            c = self.ds.cases[cid]
            dp = compare_reports(c)
            self.assertEqual(check_script(c.report_a, c.report_b, dp), [], cid)
            self.assertLessEqual(dp.distance, c.edit_bound, cid)

    def test_huffman_seed_10_samples_and_tier_s(self):
        """Valid, prefix-free, optimal (= heapq reference) and never longer than the 6-bit code."""
        for cid in self.s_ids + self.samples:
            c = self.ds.cases[cid]
            h = compress_log(c)
            self.assertEqual(check_code(c.radio_log, h), [], cid)
            self.assertEqual(h.total_bits, optimal_code_length(c.radio_log), cid)

    def test_trap_49_near_miss(self):
        """Trap 49: the log is almost one repeated block and at least four phrases match except for
        their last symbol at half of all start positions. KMP still finds the published counts with at
        most 2n comparisons per phrase on every trap-49 case. On the seed-10 trap-49 samples the naive
        search agrees and pays at least m - 1 comparisons at every near-miss start."""
        self.assertTrue(self.trap49)
        for cid in self.trap49:
            c = self.ds.cases[cid]
            kmp = search_phrases(c, "kmp")
            self.assertEqual(count_mismatches(c, kmp), [], cid)
            for k in kmp:
                self.assertLessEqual(k.ops["comparisons"], 2 * len(c.radio_log), cid)
        for cid in [x for x in self.samples if x in self.trap49]:
            c = self.ds.cases[cid]
            log, n = c.radio_log, len(c.radio_log)
            near_miss = 0
            for p in c.patterns:
                m = len(p.pattern)
                starts = [i for i in all_occurrences(log, p.pattern[:-1]) if i <= n - m]
                k, nv = kmp_search(log, p.pattern), naive_search(log, p.pattern)
                self.assertEqual(k.positions, nv.positions, f"{cid} #{p.pattern_no}")
                self.assertGreaterEqual(nv.ops["comparisons"], (m - 1) * len(starts), f"{cid} #{p.pattern_no}")
                near_miss += 2 * len(starts) >= n - m + 1
            self.assertGreaterEqual(near_miss, 4, f"{cid}: only {near_miss} near-miss phrases")


if __name__ == "__main__":
    unittest.main()
