"""scripts/armor/fit_bench.py: the outfit fit benchmark runs on its synthetic meshes and compares two results."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
sys.path.insert(0, os.path.join(ROOT, "src"))
import fit_bench  # noqa: E402


class FitBenchTests(unittest.TestCase):
    def test_small_run_and_compare(self):
        data = fit_bench.build(sky_k=12, sf_k=16, gear_scale=0.25)
        r = fit_bench.run(*data)
        self.assertEqual(len(r["pts"]), 3)                           # the dress and two boots
        self.assertTrue(all(np.isfinite(p).all() for p in r["pts"]))
        self.assertEqual(len(r["files"]), 3)                         # a morph file per shape
        same = fit_bench.compare(r, r)
        self.assertTrue(all("identical" in line for line in same))
        moved = dict(r, pts=[p + 0.001 for p in r["pts"]])
        self.assertIn("max diff 0.001 m", fit_bench.compare(r, moved)[0])


if __name__ == "__main__":
    unittest.main()
