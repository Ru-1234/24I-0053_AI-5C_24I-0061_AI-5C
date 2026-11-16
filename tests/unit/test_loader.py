import os
import tempfile
import unittest

from src.loader import load, DataError, sample_ids, SampleError
from src.loader import checksum
from src.loader.master import to_int, Dataset, Case
from tests import fixtures as fx


class LoaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "master")

    def tearDown(self):
        self.tmp.cleanup()

    def test_loads_valid_folder_in_master_order(self):
        ds = load(fx.write_csv_folder(self.dir))
        self.assertEqual(ds.order, ["10-03", "10-26"])
        c = ds.cases["10-03"]
        self.assertEqual((c.tier, c.capacity, c.targets), ("S", 12, (1, 2, 4)))
        self.assertEqual([x.weight for x in c.crates], [5, 4, 6])
        self.assertEqual(len(c.locations), 5)
        self.assertEqual(c.roads[3].u, 0)
        self.assertEqual(c.waves, [[1], [3]])
        self.assertEqual(c.radio_log, "ABAB_ABA-9")  # parts joined in part order
        self.assertEqual((c.report_a, c.report_b), ("KITTEN", "SITTING"))
        self.assertEqual(c.claims["cargo_opt"], 120)
        self.assertIsNone(ds.cases["10-26"].claims)
        self.assertEqual(ds.issues, [])

    def test_rows_out_of_order_are_sorted_by_id(self):
        t = fx.tables()
        crates = t["crates"]
        crates[1], crates[3] = crates[3], crates[1]
        parts = t["radio_log"]
        parts[1], parts[2] = parts[2], parts[1]
        c = load(fx.write_csv_folder(self.dir, t)).cases["10-03"]
        self.assertEqual([x.crate_id for x in c.crates], [1, 2, 3])
        self.assertEqual(c.radio_log, "ABAB_ABA-9")

    def test_missing_required_file_is_fatal(self):
        with self.assertRaises(DataError) as cm:
            load(fx.write_csv_folder(self.dir, skip=("roads",)))
        self.assertIn("roads", str(cm.exception))

    def test_missing_optional_file_is_fine(self):
        ds = load(fx.write_csv_folder(self.dir, skip=("sensor_edges",)))
        self.assertEqual(len(ds), 2)

    def test_missing_column_is_fatal(self):
        t = fx.tables()
        t["incidents"] = [[r[0], r[1], r[3]] for r in t["incidents"]]  # drop "tick"
        with self.assertRaises(DataError) as cm:
            load(fx.write_csv_folder(self.dir, t))
        self.assertIn("tick", str(cm.exception))

    def test_bad_cell_becomes_issue_not_crash(self):
        t = fx.tables()
        t["crates"][fx.find_row(t, "crates", "10-03", 2)][3] = "heavy"
        ds = load(fx.write_csv_folder(self.dir, t))
        c = ds.cases["10-03"]
        self.assertEqual(len(c.crates), 2)
        self.assertIn("crates", c.bad_parts())
        self.assertTrue(c.usable(("network",)))

    def test_unknown_case_id_reported(self):
        t = fx.tables()
        t["incidents"].append(["99-01", 1, 0, 5])
        ds = load(fx.write_csv_folder(self.dir, t))
        self.assertTrue(any("99-01" in i.message for i in ds.issues))

    def test_duplicate_case_id_reported(self):
        t = fx.tables()
        t["cases"].append(list(t["cases"][1]))
        ds = load(fx.write_csv_folder(self.dir, t))
        self.assertEqual(len(ds), 2)
        self.assertTrue(any("duplicate" in i.message for i in ds.issues))

    def test_not_a_dataset_path(self):
        with self.assertRaises(DataError):
            load(os.path.join(self.tmp.name, "nothing.txt"))

    def test_to_int(self):
        self.assertEqual(to_int("12"), 12)
        self.assertEqual(to_int("12.0"), 12)
        self.assertEqual(to_int(7), 7)
        for bad in ("12.5", "", "x", None, True, 3.5):
            with self.assertRaises(ValueError):
                to_int(bad)


class ChecksumTest(unittest.TestCase):
    def test_verify_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = fx.write_csv_folder(os.path.join(tmp, "m"))
            sums = os.path.join(tmp, "SHA256SUMS")
            with open(sums, "w") as f:
                for name, h in checksum.compute(d).items():
                    f.write(f"{h}  {name}\n")
            self.assertEqual(checksum.verify(d, sums), [])
            with open(os.path.join(d, "crates.csv"), "a") as f:
                f.write("10-03,4,0,1,10,0,10000004\n")
            problems = checksum.verify(d, sums)
            self.assertEqual(len(problems), 1)
            self.assertIn("crates.csv", problems[0])

    def test_version_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = fx.write_csv_folder(os.path.join(tmp, "m"))
            out = checksum.write_version_record(d, "v1.0", os.path.join(tmp, "data", "DATASET_VERSION.txt"))
            with open(out) as f:
                text = f.read()
            self.assertIn("version: v1.0", text)
            self.assertIn("cases.csv", text)


class SampleTest(unittest.TestCase):
    def _dataset(self, n_m):
        order, cases = [], {}
        for i in range(n_m):
            cid = f"g{i}-2{i % 10}"
            cases[cid] = Case(cid, 0, 20 + i % 20, "M", 1, 1, (1, 2, 3), 0)
            order.append(cid)
        return Dataset(order, cases, [])

    def test_seed_10_positions(self):
        ds = self._dataset(30)
        ids = sample_ids(ds, "M", 4, seed=10)
        self.assertEqual(ids, [ds.order[p] for p in (3, 10, 17, 24)])

    def test_short_tier_raises_unless_allowed(self):
        ds = self._dataset(12)  # positions 3 and 10 only
        with self.assertRaises(SampleError):
            sample_ids(ds, "M", 3, seed=10)
        self.assertEqual(len(sample_ids(ds, "M", 3, seed=10, allow_short=True)), 2)


if __name__ == "__main__":
    unittest.main()
