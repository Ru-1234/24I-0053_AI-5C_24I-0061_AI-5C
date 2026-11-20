"""Module E unit tests: KMP vs naive search, edit distance DP vs recursion, Huffman vs fixed code.

Hand-checked cases, plus random small inputs (seed 10) checked against the references in
tests/reference/radio_reference.py, which use different methods (str.find, memoised recursion, heapq).
"""
import inspect
import os
import random
import tempfile
import unittest
from collections import Counter

from src.loader import load
from src.modules.radio import (SYMBOLS, EditOp, EditResult, Code, failure_function, kmp_search,
                               naive_search, edit_distance_dp, edit_distance_recursive, apply_script,
                               check_script, huffman_code, fixed_code, encode, decode, is_prefix_free,
                               check_code, search_phrases, count_mismatches, compare_reports,
                               compress_log)
from src.modules import radio as radio_module
from src.validation import InvalidInputError, validate_case
from tests import fixtures as fx
from tests.reference.radio_reference import all_occurrences, edit_distance, optimal_code_length

E_SHEETS = ("cases", "radio_log", "radio_patterns", "radio_reports")


def random_text(rng, alphabet, lo, hi):
    return "".join(rng.choice(alphabet) for _ in range(rng.randint(lo, hi)))


class FailureFunctionTest(unittest.TestCase):
    def test_known_tables(self):
        self.assertEqual(failure_function("ABABAC"), [0, 0, 1, 2, 3, 0])
        self.assertEqual(failure_function("AAAA"), [0, 1, 2, 3])
        self.assertEqual(failure_function("ABCD"), [0, 0, 0, 0])
        self.assertEqual(failure_function("AABAAA"), [0, 1, 0, 1, 2, 2])
        self.assertEqual(failure_function("A"), [0])

    def test_matches_definition_on_random_patterns(self):
        rng = random.Random(10)
        for _ in range(200):
            p = random_text(rng, "AB", 1, 20)
            expected = [max(k for k in range(q + 1) if k <= q and p[:k] == p[q + 1 - k:q + 1])
                        for q in range(len(p))]
            self.assertEqual(failure_function(p), expected, p)

    def test_table_comparisons_are_linear(self):
        ops = {}
        failure_function("A" * 50 + "B", ops)
        self.assertLessEqual(ops["table_comparisons"], 2 * 51)

    def test_empty_pattern_is_rejected(self):
        with self.assertRaises(InvalidInputError):
            failure_function("")


class PhraseSearchTest(unittest.TestCase):
    def test_overlapping_matches(self):
        for search in (kmp_search, naive_search):
            self.assertEqual(search("AAAAAA", "AAAA").positions, (0, 1, 2), search.__name__)
            self.assertEqual(search("ABABABA", "ABA").positions, (0, 2, 4), search.__name__)
            self.assertEqual(search("ABAB_ABA-9", "AB").positions, (0, 2, 5), search.__name__)

    def test_no_match_and_edges(self):
        for search in (kmp_search, naive_search):
            self.assertEqual(search("ABC", "X").positions, ())
            self.assertEqual(search("ABC", "ABC").positions, (0,))
            self.assertEqual(search("", "A").positions, ())
            r = search("AB", "ABAB")
            self.assertEqual(r.positions, ())
            self.assertIn("longer", r.note)

    def test_random_against_reference(self):
        rng = random.Random(10)
        for alphabet in ("AB", "AB_", "AB-9X"):
            for _ in range(150):
                t = random_text(rng, alphabet, 0, 80)
                p = random_text(rng, alphabet, 1, 6)
                ref = tuple(all_occurrences(t, p))
                k, nv = kmp_search(t, p), naive_search(t, p)
                self.assertEqual(k.positions, ref, (t, p))
                self.assertEqual(nv.positions, ref, (t, p))
                self.assertLessEqual(k.ops["comparisons"], 2 * len(t), (t, p))
                self.assertLessEqual(k.ops["table_comparisons"], 2 * len(p), (t, p))

    def test_naive_is_quadratic_on_a_near_miss_text(self):
        """Trap-49 shape: the phrase's first m-1 symbols match almost everywhere."""
        t, p = "A" * 2000, "A" * 39 + "B"
        k, nv = kmp_search(t, p), naive_search(t, p)
        self.assertEqual(k.positions, ())
        self.assertEqual(nv.positions, ())
        self.assertEqual(nv.ops["comparisons"], 40 * (2000 - 40 + 1))
        self.assertLessEqual(k.ops["comparisons"], 2 * 2000)
        self.assertGreater(nv.ops["comparisons"], 10 * k.ops["comparisons"])

    def test_invalid_input(self):
        for search in (kmp_search, naive_search):
            with self.assertRaises(InvalidInputError):
                search("ABC", "")
            with self.assertRaises(InvalidInputError):
                search(None, "A")


class EditDistanceTest(unittest.TestCase):
    def test_known_distances(self):
        for a, b, d in (("KITTEN", "SITTING", 3), ("", "ABC", 3), ("ABC", "", 3), ("", "", 0),
                        ("SAME", "SAME", 0), ("AB", "BA", 2), ("FLAW", "LAWN", 2)):
            dp = edit_distance_dp(a, b)
            self.assertEqual(dp.distance, d, (a, b))
            self.assertEqual(check_script(a, b, dp), [], (a, b))
            self.assertEqual(edit_distance_recursive(a, b).distance, d, (a, b))

    def test_script_and_tie_rule(self):
        dp = edit_distance_dp("KITTEN", "SITTING")
        self.assertEqual([str(op) for op in dp.script],
                         ["replace a[0] K->S", "replace a[4] E->I", "insert G before a[6]"])
        # tie: "AB" -> "BA" could be delete+insert or two replaces; the diagonal move is preferred
        self.assertEqual([op.kind for op in edit_distance_dp("AB", "BA").script], ["replace", "replace"])
        self.assertEqual(edit_distance_dp("ABC", "").script,
                         (EditOp("delete", 0, "A"), EditOp("delete", 1, "B"), EditOp("delete", 2, "C")))
        self.assertEqual(apply_script("", (EditOp("insert", 0, "", "X"),)), "X")

    def test_random_against_reference(self):
        """DP = memoised reference = plain recursion; the script turns a into b with distance edits."""
        rng = random.Random(10)
        for _ in range(300):
            a = random_text(rng, "AB_", 0, 7)
            b = random_text(rng, "AB_", 0, 7)
            dp = edit_distance_dp(a, b)
            self.assertEqual(dp.distance, edit_distance(a, b), (a, b))
            self.assertEqual(edit_distance_recursive(a, b).distance, dp.distance, (a, b))
            self.assertEqual(apply_script(a, dp.script), b, (a, b))
            self.assertEqual(check_script(a, b, dp), [], (a, b))
            self.assertEqual(dp.ops["cells"], len(a) * len(b))

    def test_longer_random_reports_against_reference(self):
        rng = random.Random(10)
        for _ in range(40):
            a = random_text(rng, SYMBOLS[:6], 20, 120)
            b = random_text(rng, SYMBOLS[:6], 20, 120)
            dp = edit_distance_dp(a, b)
            self.assertEqual(dp.distance, edit_distance(a, b))
            self.assertEqual(check_script(a, b, dp), [])

    def test_recursion_stops_with_dnf(self):
        r = edit_distance_recursive("ABCDEFGHIJKLMNOP", "PONMLKJIHGFEDCBA", budget=10_000)
        self.assertIsNone(r.distance)
        self.assertIn("DNF", r.note)
        self.assertIn("DNF", edit_distance_recursive("A" * 500, "B" * 500).note)
        self.assertEqual(check_script("A", "B", r), ["no distance (the algorithm did not finish)"])

    def test_check_script_finds_a_wrong_script(self):
        good = edit_distance_dp("KITTEN", "SITTING")
        short = EditResult("dp", 3, good.script[:2])
        self.assertTrue(check_script("KITTEN", "SITTING", short))
        wrong_symbol = EditResult("dp", 1, (EditOp("replace", 0, "X", "S"),))
        self.assertTrue(check_script("KITTEN", "SITTEN", wrong_symbol))
        no_change = EditResult("dp", 1, (EditOp("replace", 0, "K", "K"),))
        self.assertTrue(check_script("KITTEN", "KITTEN", no_change))
        with self.assertRaises(InvalidInputError):
            apply_script("ABC", (EditOp("delete", 2, "C"), EditOp("delete", 0, "A")))

    def test_invalid_input(self):
        with self.assertRaises(InvalidInputError):
            edit_distance_dp("A", None)


class HuffmanTest(unittest.TestCase):
    def test_known_code_and_tie_rule(self):
        # A:2 B:1 C:1 -> leaves B, C, A; B+C = 2 ties with leaf A, the leaf is taken first
        c = huffman_code("AABC")
        self.assertEqual(c.codes, {"A": "0", "B": "10", "C": "11"})
        self.assertEqual(c.total_bits, 6)
        # fixture log: A4 B3 and one each of 9, _, - (symbol order breaks the frequency ties)
        c = huffman_code("ABAB_ABA-9")
        self.assertEqual(c.codes, {"A": "0", "B": "10", "-": "110", "9": "1110", "_": "1111"})
        self.assertEqual(c.total_bits, 21)
        self.assertEqual(c.ops["merges"], 4)

    def test_single_symbol(self):
        c = huffman_code("AAAA")
        self.assertEqual(c.codes, {"A": "0"})
        self.assertEqual(c.total_bits, 4)
        self.assertEqual(check_code("AAAA", c), [])
        self.assertEqual(decode(encode("AAAA", c.codes), c.codes), "AAAA")

    def test_random_logs_are_optimal_and_valid(self):
        rng = random.Random(10)
        for _ in range(200):
            alphabet = SYMBOLS[:rng.randint(1, 38)]
            log = random_text(rng, alphabet, 1, 300)
            h, f = huffman_code(log), fixed_code(log)
            self.assertEqual(h.total_bits, optimal_code_length(log), log)
            self.assertEqual(check_code(log, h), [], log)
            self.assertEqual(check_code(log, f), [], log)
            self.assertLessEqual(h.total_bits, f.total_bits)

    def test_skewed_log(self):
        log = "A" * 900 + "B" * 50 + "C" * 30 + "D" * 20
        h = huffman_code(log)
        self.assertEqual(len(h.codes["A"]), 1)
        self.assertEqual(h.total_bits, optimal_code_length(log))
        self.assertLess(h.total_bits, fixed_code(log).total_bits / 4)

    def test_fixed_code(self):
        f = fixed_code(SYMBOLS)
        self.assertEqual(len(f.codes), 38)
        self.assertTrue(all(len(w) == 6 for w in f.codes.values()))
        self.assertEqual(f.codes["A"], "000000")
        self.assertEqual(f.codes["-"], format(37, "06b"))
        self.assertEqual(f.total_bits, 6 * 38)
        self.assertEqual(decode(encode(SYMBOLS, f.codes), f.codes), SYMBOLS)

    def test_prefix_free_check(self):
        self.assertTrue(is_prefix_free({"A": "0", "B": "10", "C": "11"}))
        self.assertFalse(is_prefix_free({"A": "0", "B": "01"}))
        self.assertFalse(is_prefix_free({"A": "", "B": "1"}))
        bad = Code("x", {"A": "0", "B": "01"}, 3)
        self.assertEqual(check_code("AB", bad), ["the code is not prefix-free"])
        wrong_total = Code("x", {"A": "0", "B": "1"}, 5)
        self.assertTrue(check_code("AB", wrong_total))
        missing = Code("x", {"A": "0"}, 1)
        self.assertTrue(check_code("AB", missing))
        with self.assertRaises(InvalidInputError):
            decode("011", {"A": "0", "B": "10"})     # ends in the middle of a codeword

    def test_invalid_input(self):
        with self.assertRaises(InvalidInputError):
            huffman_code("")
        with self.assertRaises(InvalidInputError):
            huffman_code("ab")     # lower case is outside the alphabet
        with self.assertRaises(InvalidInputError):
            fixed_code("A B")


class OwnCountAndSortTest(unittest.TestCase):
    """Section 7.1: Huffman and the fixed code count symbols and order leaves with our own code.
    collections.Counter and sorted() appear here only as references."""

    def test_frequencies_equal_counter(self):
        rng = random.Random(10)
        for _ in range(300):
            log = random_text(rng, SYMBOLS[:rng.randint(1, 38)], 1, 500)
            self.assertEqual(radio_module._frequencies(log), dict(Counter(log)), log)

    def test_leaf_order_equals_sorted(self):
        rng = random.Random(10)
        for _ in range(300):
            symbols = rng.sample(SYMBOLS, rng.randint(1, 38))
            freq = {s: rng.randint(1, 6) for s in SYMBOLS if s in symbols}   # many equal frequencies
            ops = {}
            order = radio_module._leaf_order(freq, ops)
            ref = sorted(freq, key=lambda s: (freq[s], SYMBOLS.index(s)))
            self.assertEqual(order, ref)
            k = len(freq)
            self.assertLessEqual(ops["sort_comparisons"], k * (k - 1) // 2)
            self.assertGreaterEqual(ops["sort_comparisons"], k - 1)

    def test_sort_comparisons_reported(self):
        c = huffman_code("ABAB_ABA-9")          # 5 distinct symbols
        self.assertIn("sort_comparisons", c.ops)
        self.assertLessEqual(c.ops["sort_comparisons"], 10)
        self.assertEqual(huffman_code("AAAA").ops["sort_comparisons"], 0)

    def test_no_library_count_or_sort_in_the_algorithms(self):
        for fn in (radio_module._frequencies, radio_module._leaf_order, huffman_code, fixed_code):
            src = inspect.getsource(fn)
            self.assertNotIn("Counter(", src, fn.__name__)
            self.assertNotIn("sorted(", src, fn.__name__)
            self.assertNotIn(".sort(", src, fn.__name__)

    def test_bad_symbols_listed_in_log_order(self):
        with self.assertRaises(InvalidInputError) as cm:
            huffman_code("AbAcAb")
        self.assertIn("['b', 'c']", str(cm.exception))


class CaseEntryPointTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def _case(self, t=None, sheets=E_SHEETS):
        c = load(fx.write_csv_folder(self.dir, t), case_ids=["10-03"], sheets=sheets).cases["10-03"]
        validate_case(c)
        return c

    def test_fixture_case(self):
        c = self._case()
        kmp, naive = search_phrases(c, "kmp"), search_phrases(c, "naive")
        self.assertEqual([m.positions for m in kmp], [m.positions for m in naive])
        self.assertEqual(kmp[0].positions, (0, 2, 5))
        # the fixture's counts are all 0, so the two phrases that occur are reported
        self.assertEqual(count_mismatches(c, kmp), [(0, 3, 0), (1, 1, 0)])
        dp = compare_reports(c)
        self.assertEqual(dp.distance, 3)
        self.assertLessEqual(dp.distance, c.edit_bound)
        self.assertEqual(compress_log(c).total_bits, 21)
        self.assertEqual(compress_log(c, "fixed").total_bits, 60)

    def test_true_counts_give_no_mismatch(self):
        t = fx.tables()
        for pno, count in ((0, 3), (1, 1)):
            t["radio_patterns"][fx.find_row(t, "radio_patterns", "10-03", pno)][3] = count
        c = self._case(t)
        self.assertEqual(count_mismatches(c, search_phrases(c)), [])

    def test_unusable_or_unloaded_case_is_rejected(self):
        c = self._case(sheets=("cases", "crates"))
        with self.assertRaises(InvalidInputError):
            search_phrases(c)
        t = fx.tables()
        t["radio_log"][fx.find_row(t, "radio_log", "10-03", 1)][2] = "ab#"
        c = self._case(t)
        for f in (search_phrases, compare_reports, compress_log):
            with self.assertRaises(InvalidInputError):
                f(c)

    def test_unknown_algorithm(self):
        c = self._case()
        with self.assertRaises(InvalidInputError):
            search_phrases(c, "boyer-moore")
        with self.assertRaises(InvalidInputError):
            compare_reports(c, "greedy")
        with self.assertRaises(InvalidInputError):
            compress_log(c, "lz77")


if __name__ == "__main__":
    unittest.main()
