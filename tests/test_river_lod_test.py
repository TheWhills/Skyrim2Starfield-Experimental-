"""River water in object LOD test (2026-12-07, scripts/terrain/river_lod_test.py): the river base, the pieces added to
the existing block files at the wanted levels, blocks without a file left out. Synthetic data only."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))

from fo4sf import objectlod  # noqa: E402
import river_lod_test as t  # noqa: E402


def objects(patched=True):
    b = {"edid": t.RIVER_EDID, "vanilla": "039FD6", "model": ""}
    if patched:
        b.update(water_type="0560D0", patched_base="03A44B")
    return {"bases": [{"edid": "SKY_Rock", "model": "r.nif"}, b],
            "refs": [{"src": "000E07:Skyrim.esm", "base": 0, "pos": [50.0, 50.0, 0.0]},
                     {"src": "river_water_vanilla:0", "base": 1, "pos": [50.0, 50.0, 380.0], "rot": [0, 0, 0],
                      "scale": 1.03},
                     {"src": "river_water_vanilla:1", "base": 1, "pos": [950.0, 50.0, 380.0], "rot": [0, 0, 0],
                      "scale": 1.03}]}


class RiverLod(unittest.TestCase):
    def test_base(self):
        self.assertEqual(t.river_base(objects(), 1)[0], 0x0103A44B)
        self.assertEqual(t.river_base(objects(False), 1)[0], 0x00039FD6)          # vanilla: master 0

    def test_add_to_existing_blocks(self):
        rock = (objectlod.model_hashes("r.nif"), [b"\0" * 64])
        files = {(1, 0, 0): {0x01000801: rock}, (2, 0, 0): {0x01000801: rock}}   # no level-1 file for cell 9
        rivers = t.river_instances(objects())
        self.assertEqual([c for c, _i in rivers], [(0, 0), (9, 0)])
        h = objectlod.model_hashes(t.WATER16M_MODEL)
        new, rep = t.add_rivers(files, (0, 0), [1, 2], 0x0103A44B, h, rivers)
        self.assertEqual(len(new[(1, 0, 0)][0x0103A44B][1]), 1)
        self.assertEqual(len(new[(2, 0, 0)][0x0103A44B][1]), 1)                 # cell 9 is not in block (0, 0) of 2
        self.assertEqual(list(new[(1, 0, 0)]), [0x01000801, 0x0103A44B])        # sorted by FormID
        self.assertEqual(files[(1, 0, 0)][0x01000801][1], [b"\0" * 64])         # input not changed
        self.assertEqual(rep["level 1: no LOD file for the block (left out)"], 1)
        self.assertEqual(rep["level 1"], 1)


if __name__ == "__main__":
    unittest.main()
