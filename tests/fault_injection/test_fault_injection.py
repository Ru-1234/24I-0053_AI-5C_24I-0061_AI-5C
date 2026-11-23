"""Fault-injection tests: each injected bug must be caught, and the real code must pass the same check.

These tests pass when the checks WORK, i.e. when every fault is detected. To see the ordinary unit
tests fail on a faulty copy of the code, run:  python -m tests.fault_injection.inject --all
"""
import unittest

from tests.fault_injection.faults import FAULTS, DETECTORS, load_mutant, load_original, faulty_source


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class FaultInjectionTest(unittest.TestCase):
    def _check(self, name):
        fault = next(f for f in FAULTS if f.name == name)
        detector = DETECTORS[name]
        self.assertEqual(detector(load_original(fault)), [], f"{name}: the real code fails its own check")
        wrong = detector(load_mutant(fault))
        self.assertGreater(len(wrong), 0, f"{name}: the injected fault was NOT detected")
        return wrong

    def test_every_fault_targets_one_real_line(self):
        for fault in FAULTS:
            self.assertNotEqual(faulty_source(fault), _read(fault.path), fault.name)

    def test_A_loop_bound_is_caught_by_brute_force(self):
        wrong = self._check("A-loop-bound")
        self.assertTrue(all(got < ref for _, _, _, got, ref in wrong))   # the bug only loses value

    def test_D_reversed_tie_rule_is_caught_by_the_reference(self):
        wrong = self._check("D-tie-rule-reversed")
        self.assertIn((0, "binary-heap"), wrong)       # the hand example with three priority-7 alarms
        self.assertIn((0, "list-scan"), wrong)
        self.assertNotIn((0, "bucket"), wrong)          # the bucket queue has no key: it stays right

    def test_B_penalty_on_source_is_caught_by_floyd_warshall(self):
        wrong = self._check("B-penalty-on-source")
        self.assertIn(0, wrong)                         # the fixture map already shows it

    def test_E_failure_function_is_caught_by_str_find(self):
        wrong = self._check("E-failure-function")
        self.assertIn(0, [t for t, _, _ in wrong])      # "AAB" in "AAAB": the match inside a partial match
        self.assertIn(1, [t for t, _, _ in wrong])      # "ABA" in "ABABABA": overlapping matches
        self.assertNotIn(2, [t for t, _, _ in wrong])   # "AB" has no border, so the bug cannot show there

    def test_mutant_is_a_separate_module(self):
        fault = FAULTS[0]
        self.assertIsNot(load_mutant(fault), load_original(fault))
        self.assertIn(fault.original, _read(fault.path))   # file untouched


if __name__ == "__main__":
    unittest.main()
