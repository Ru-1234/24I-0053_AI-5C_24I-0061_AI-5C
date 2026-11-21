"""With the master dataset: every experiment runner builds its smallest planned input from the real
cases, and every algorithm's output on it passes the runner's check. One call each, nothing is
timed and results.csv is not written (the experiments themselves are run with `bench --run`)."""
import os
import unittest

from src.bench import EXPERIMENTS
from src.bench.plan import POOL_START, NEARMISS_CASE
from src.bench.run import RUNNERS, Context, _a2
from src.loader import load_index

MASTER = os.path.join("data", "master")
HAVE_MASTER = os.path.exists(os.path.join(MASTER, "cases.csv"))


@unittest.skipUnless(HAVE_MASTER, "master dataset not in data/master")
class RunnerInputsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = load_index(MASTER)
        start = POOL_START if POOL_START in index.cases else \
            next(cid for cid in index.order if index.cases[cid].case_no == 40)   # stand-in datasets
        near = NEARMISS_CASE if NEARMISS_CASE in index.cases else \
            next(cid for cid in index.order if index.cases[cid].case_no == 49)
        cls.ctx = Context(MASTER, start, near)

    def test_smallest_planned_input_of_every_experiment(self):
        for e in EXPERIMENTS:
            build, algos = RUNNERS[e.name]
            size = e.sizes[0]
            prep = _a2(self.ctx, size, e, 1600) if e.name == "A2-W" else build(self.ctx, size, e)
            for alg in e.algorithms:
                fn, check = algos[alg]
                with self.subTest(experiment=e.name, algorithm=alg):
                    out = fn(prep.input)
                    self.assertEqual(check(prep.input, out), [])
                    self.assertIn(e.ops[alg][0], out.ops)


if __name__ == "__main__":
    unittest.main()
