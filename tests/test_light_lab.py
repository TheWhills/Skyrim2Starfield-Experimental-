"""Light lab (scripts/interior/light_lab.py; 2026-12-01, owner: "create a small contained room, and try to light it and
compare to a small lit room in Skyrim so we can stop rerunning large stuff for lighting")."""
import math
import os
import sys
import unittest

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "interior"))

import light_lab as LL  # noqa: E402


def box(W, D, H):
    c = [(x, y, z) for x in (0.0, W) for y in (0.0, D) for z in (0.0, H)]
    idx = {v: i for i, v in enumerate(c)}

    def quad(a, b, cc, d):
        return [(idx[a], idx[b], idx[cc]), (idx[a], idx[cc], idx[d])]
    tris = (quad((0, 0, 0), (W, 0, 0), (W, D, 0), (0, D, 0)) + quad((0, 0, H), (W, 0, H), (W, D, H), (0, D, H))
            + quad((0, 0, 0), (W, 0, 0), (W, 0, H), (0, 0, H)) + quad((0, D, 0), (W, D, 0), (W, D, H), (0, D, H))
            + quad((0, 0, 0), (0, D, 0), (0, D, H), (0, 0, H)) + quad((W, 0, 0), (W, D, 0), (W, D, H), (W, 0, H)))
    return np.asarray(c, float), np.asarray(tris, int)


class LightLabTests(unittest.TestCase):
    def test_variants_are_named_cells(self):
        vs = LL.parse_variants("old, rig:2,rig:4.5")
        self.assertEqual([v["tag"] for v in vs], ["old", "rig2", "rig4p5"])
        self.assertEqual([v["gain"] for v in vs], [None, 2.0, 4.5])
        for bad in ("rig", "old:1", "warm", "rig:2,rig:2"):
            with self.assertRaises(ValueError):
                LL.parse_variants(bad)
        cell = {"cell": "WhiterunBreezehome", "cell_formkey": "0165A8:Skyrim.esm", "refs": [], "sf_rig": {"lights": [1]}}
        old = LL.variant_cell(cell, vs[0])
        self.assertEqual((old["cell"], old["cell_formkey"]), ("Lab_old", None))
        self.assertNotIn("sf_rig", old)                       # the converted Skyrim lights
        rig = LL.variant_cell(cell, vs[1], rig={"lights": []})
        self.assertEqual((rig["cell"], rig["sf_rig"]), ("Lab_rig2", {"lights": []}))
        self.assertEqual(cell["cell"], "WhiterunBreezehome")  # the batch's own cell untouched
        base = {"IMAGE_SPACE": "1C6C37", "LIGHT_RIG": "starfield", "ENV_AMBIENT": "0"}
        self.assertEqual(LL.variant_lighting(base, vs[0]), {"IMAGE_SPACE": "1C6C37"})
        self.assertEqual(LL.variant_lighting({"IMAGE_SPACE": "1C6C37"}, vs[1])["LIGHT_RIG"], "starfield")

    def test_camera_spots_in_a_room(self):
        W, D, H = 10.0, 8.0, 3.5
        pts, tris = box(W, D, H)
        refs = [{"type": "Static", "base_editor_id": "COCMarkerHeading", "pos": [5 * 70, 1 * 70, 0.0]},
                {"type": "Light", "base_editor_id": "Hearth", "pos": [5 * 70, 6 * 70, 0.5 * 70],
                 "light": {"radius": 6 * 70}},
                {"type": "Light", "base_editor_id": "Candle", "pos": [2 * 70, 6 * 70, 1.0 * 70],
                 "light": {"radius": 2 * 70}},
                {"type": "Static", "base_editor_id": "Wall", "pos": [0.0, 0.0, 0.0]},
                {"type": "Static", "base_editor_id": "Wall", "pos": [W * 70, D * 70, H * 70]}]
        spots = {s["name"]: s for s in LL.camera_spots(refs, pts, tris)}
        self.assertEqual(set(spots), {"entrance", "hearth", "across"})   # one storey: no upstairs
        e = spots["entrance"]
        self.assertAlmostEqual(e["z"], 0.0, places=1)
        self.assertTrue(e["heading"] > 300 or e["heading"] < 60)         # north-ish, at the lights' middle (3.5, 6)
        h = spots["hearth"]
        self.assertAlmostEqual(math.hypot(h["x"] - 5, h["y"] - 6), LL.SPOT_BACK_M, delta=0.8)
        self.assertEqual(LL.heading_deg((0, 0), (0, 1)), 0.0)            # north
        self.assertEqual(LL.heading_deg((0, 0), (1, 0)), 90.0)           # east

    def test_measure_flags_pools_and_clipping(self):
        flat = np.full((90, 160, 3), 120, np.uint8)
        pools = flat.copy() // 6
        for cx in (30, 80, 130):                                        # three bright pools on a dark wall
            pools[20:70, cx - 12:cx + 12] = 255
        f, p = LL.image_stats(flat), LL.image_stats(pools)
        self.assertAlmostEqual(f["spottiness"], 0.0, places=3)
        self.assertEqual(f["clipped"], 0.0)
        self.assertGreater(p["spottiness"], 1.0)
        self.assertGreater(p["clipped"], 0.1)
        self.assertAlmostEqual(f["p50"], float(LL.srgb_to_linear(120)), places=4)
        c = LL.compare(p, f)
        self.assertLess(c["stops"], 0)                                   # the pooled image's median is darker
        self.assertGreater(c["spottiness_over"], 1.0)
        brighter = LL.compare({**f, "p50": f["p50"] * 4}, f)
        self.assertAlmostEqual(brighter["stops"], 2.0, places=2)

    def test_owner_script_runs_the_lab(self):
        with open(os.path.join(REPO, "tools", "owner", "light_lab.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        for s in ("scripts\\interior\\light_lab.py make", "--cells $Cell", "$env:PLUGIN_NAME = $Plugin",
                  'S2SLightLab.esm', "Get-Process Starfield", "[switch]$LightsOnly"):
            self.assertIn(s, ps)
        self.assertNotIn("--exterior", ps)                              # the lab's room has no doors to the outside


if __name__ == "__main__":
    unittest.main()
