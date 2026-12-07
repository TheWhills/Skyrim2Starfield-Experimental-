import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
import river_flow_test as t  # noqa: E402


def piece(x, y, z, i):
    return {"src": f"river_water_vanilla:{i}", "pos": [x, y, z]}


class Selection(unittest.TestCase):
    def test_axis_downhill_and_runs(self):
        ps = [piece(0, 0, 10.0, 0), piece(16, 0, 10.0, 1)]                      # upstream, high
        ps += [piece(32 + 16 * i, 0, 8.0, 10 + i) for i in range(10)]           # main stretch
        ps += [piece(200, 0, 5.0, 30)]                                          # downstream, low
        ax = t.flow_axis(ps)
        self.assertAlmostEqual(ax[0], 1.0, 3)
        parts = t.split(ps, ax, 4)
        self.assertEqual([len(p) for p in parts], [2, 3, 2, 3])
        self.assertEqual(sum(parts, []), sorted(sum(parts, []), key=lambda r: r["pos"][0]))   # upstream first
        self.assertTrue(all(r["pos"][2] == 8.0 for p in parts for r in p))                   # the main level only

    def test_one_level_has_no_axis(self):
        with self.assertRaises(ValueError):
            t.flow_axis([piece(0, 0, 1.0, 0), piece(16, 0, 1.0, 1)])

    def test_near_pieces_only_vanilla_water(self):
        o = {"refs": [piece(0, 0, 1.0, 0), {"src": "000E07:Skyrim.esm", "pos": [0, 0, 0]}, piece(900, 0, 1.0, 1)]}
        self.assertEqual(len(t.near_pieces(o, (0, 0), 300)), 1)

    def test_compass(self):
        self.assertEqual(t.compass((0.727, 0.687)), "north-east")
        self.assertEqual(t.compass((-1.0, 0.0)), "west")
        self.assertEqual(t.compass((0.0, -1.0)), "south")


class Variants(unittest.TestCase):
    def test_own_colour_per_moving_speed(self):
        vs = t.variants([0, 5, 20.5], (0.6, 0.8))
        self.assertEqual(vs[0], ("Speed0_WaterClearLake", None, None))                     # unchanged
        self.assertEqual(vs[1], ("Speed5_WaterSilt", "190D1F", [3.0, 4.0, 0.0]))
        self.assertEqual(vs[2][:2], ("Speed20p5_WaterOceanAlgae", "0560D1"))
        self.assertEqual(len({v[1] for v in vs}), 3)                                       # all colours differ

    def test_too_many_speeds(self):
        with self.assertRaises(ValueError):
            t.variants(list(range(1, len(t.COLOURS) + 2)), (1.0, 0.0))


if __name__ == "__main__":
    unittest.main()
