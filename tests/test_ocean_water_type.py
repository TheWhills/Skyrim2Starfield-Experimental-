"""The planet ocean's water type patched in place (2026-12-07, scripts/terrain/ocean_water_type.py). Synthetic plugin."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))

import ocean_water_type as t  # noqa: E402


def record(typ, fid, *fields):
    body = b"".join(s + struct.pack("<H", len(d)) + d for s, d in fields)
    return struct.pack("<4sIIIIHH", typ, len(body), 0, fid, 0, 581, 0) + body


def plugin(*biomes):
    tes4 = record(b"TES4", 0, (b"HEDR", struct.pack("<fII", 0.96, 2, 0x900)))
    body = b"".join(biomes)
    return tes4 + struct.pack("<4sI4sIII", b"GRUP", 24 + len(body), b"BIOM", 0, 0, 0) + body


class OceanWater(unittest.TestCase):
    def test_patch(self):
        other = record(b"BIOM", 0x02000900, (b"EDID", b"Land\0"), (b"INAM", struct.pack("<I", 0x18)))
        ocean = record(b"BIOM", 0x02000801, (b"EDID", b"NirnOceanNoCoating\0"), (b"JNAM", b"w.mat\0"),
                       (b"INAM", struct.pack("<I", 0x0560CF)))
        p = plugin(other, ocean)
        new, edid, old = t.set_ocean_water(p, 0x0560D0)
        self.assertEqual((edid, old, len(new)), ("NirnOceanNoCoating", 0x0560CF, len(p)))
        self.assertEqual(new.count(struct.pack("<I", 0x0560D0)), 1)
        self.assertIn(struct.pack("<I", 0x18), new)                               # the other biome untouched
        self.assertEqual(t.set_ocean_water(new, 0x0560D0)[0], new)

    def test_needs_one_ocean(self):
        with self.assertRaises(ValueError):
            t.set_ocean_water(plugin(record(b"BIOM", 1, (b"EDID", b"Land\0"))), 0x0560D0)


if __name__ == "__main__":
    unittest.main()
