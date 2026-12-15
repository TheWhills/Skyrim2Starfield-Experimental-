"""fo4sf.flight_heights on a synthetic Skyrim MHDT (no game files)."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import flight_heights as FH  # noqa: E402


def sky_mhdt(x0, y0, x1, y1, fn):
    """A Skyrim MHDT whose byte at cell (x, y), quadrant q is fn(x, y, q) (unsigned)."""
    out = bytearray(struct.pack("<4h", x0, y0, x1, y1))
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            out += bytes(fn(x, y, q) for q in range(4))
    return bytes(out)


class FlightHeightTests(unittest.TestCase):
    def test_skyrim_reading(self):
        # (y - minY) + ny * (x - minX); qx 0 = west half, qy 0 = south half, in negative cells too
        m = FH.read(sky_mhdt(-1, -1, 0, 0, lambda x, y, q: 64 + 10 * (x + 1) + 20 * (y + 1) + q))
        self.assertEqual(FH.skyrim_ceiling(m, -4000, -4000), 0)              # cell (-1,-1), west / south
        self.assertEqual(FH.skyrim_ceiling(m, -100, -4000), 1 * 256)          # east half: q 1
        self.assertEqual(FH.skyrim_ceiling(m, -4000, -100), 2 * 256)          # north half: q 2
        self.assertEqual(FH.skyrim_ceiling(m, 100, -4000), (10 + 0) * 256)    # cell (0,-1)
        self.assertEqual(FH.skyrim_ceiling(m, -100, 3000), (20 + 3) * 256)    # cell (-1,0), q 3
        self.assertIsNone(FH.skyrim_ceiling(m, 5000, 0))

    def test_starfield_byte_and_encoding(self):
        self.assertEqual(FH.starfield_byte(10, 10), 0)
        self.assertEqual(FH.starfield_byte(60, 10), 1)
        self.assertEqual(FH.starfield_byte(10, 160), 2)
        self.assertEqual(FH.starfield_byte(-10, -10), 0)      # the |x| quirk: east half of a negative cell is 0
        self.assertEqual(FH.starfield_byte(-60, -10), 1)
        self.assertEqual(FH.encode(0), 64)
        self.assertEqual(FH.encode(1), 65)                    # rounded up: never below the source
        self.assertEqual(FH.encode(256), 65)
        self.assertEqual(FH.encode(-300), 63)                   # -256 m: still at or above -300
        self.assertEqual(FH.encode(1e9), 127)

    def test_from_skyrim(self):
        # Skyrim: 2 x 2 cells around the origin, flat 512 units everywhere except one high quadrant in cell (0, 0)
        def fn(x, y, q):
            return 64 + 2 + (60 if (x, y, q) == (0, 0, 3) else 0)
        data = FH.from_skyrim(FH.read(sky_mhdt(-1, -1, 0, 0, fn)), offset_m=385.0)
        x0, y0, x1, y1 = struct.unpack_from("<4h", data, 0)
        self.assertEqual((x0, y0, x1, y1), (-1, -1, 0, 0))          # +-4096 units = +-58.5 m: one 100 m cell each way
        self.assertEqual(len(data), 8 + 4 * 4)
        low = 512 / 70 + 385                                         # 392.3 m -> next 256 m step: 512
        self.assertEqual(FH.ceiling_at(data, -80, -80), 512)
        self.assertGreaterEqual(FH.ceiling_at(data, -80, -80), low)
        high = (62 * 256) / 70 + 385                                 # Skyrim quadrant x 2048..4096 units = 29..58.5 m
        self.assertEqual(FH.ceiling_at(data, 40, 40), 768)          # Starfield quadrant 0..50 m overlaps it
        self.assertGreaterEqual(768, high)
        self.assertEqual(FH.ceiling_at(data, 70, 70), 768)          # 50..100 m reaches it too (Skyrim ends at 58.5 m)
        self.assertEqual(FH.ceiling_at(data, -30, 70), 512)         # west of x 0: only the flat quadrants
        self.assertIsNone(FH.ceiling_at(data, 150, 0))

    def test_with_mhdt(self):
        subs = [(b"EDID", b"W\0"), (b"RNAM", b"a"), (b"MHDT", b"old"), (b"FULL", b"x"), (b"OFST", b"o")]
        self.assertEqual(FH.with_mhdt(subs, b"new"),
                         [(b"EDID", b"W\0"), (b"RNAM", b"a"), (b"MHDT", b"new"), (b"FULL", b"x"), (b"OFST", b"o")])
        self.assertEqual(FH.with_mhdt([(b"EDID", b"W\0"), (b"DNAM", b"d")], b"m"),
                         [(b"EDID", b"W\0"), (b"MHDT", b"m"), (b"DNAM", b"d")])


if __name__ == "__main__":
    unittest.main()
