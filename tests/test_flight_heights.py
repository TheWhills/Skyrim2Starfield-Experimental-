"""fo4sf.flight_heights on a synthetic Skyrim MHDT (no game files)."""
import os
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))
from fo4sf import flight_heights as FH, sfplugin  # noqa: E402
import flight_heights as tool  # noqa: E402

INFO = {"hedr_version": 0.96, "form_version": 555}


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

    def test_cell_mhdt(self):
        # a ramp in x plus a 600 m spike: the base drops so the spike fits 255 steps, lower values are raised
        def ceiling(x, y):
            return 900.0 if (x - 300 >= 90 and y - 100 >= 90) else 100.0 + (x - 300)
        data = FH.cell_mhdt(ceiling, 3, 1)
        self.assertEqual(len(data), 4 + 50 * 50)                       # vanilla CELL MHDT: 2,504 bytes
        base, = struct.unpack_from("<f", data, 0)
        self.assertEqual(base, 900 - 510)
        self.assertEqual(FH.cell_ceiling_at(data, 3, 1, 395, 195), 900)
        self.assertEqual(FH.cell_ceiling_at(data, 3, 1, 301, 101), 390)  # 102 m wanted: raised to the base
        flat = FH.cell_mhdt(lambda x, y: 100.0 + (x - 300), 3, 1)
        for x, y in ((300.5, 100.5), (351, 150), (380.2, 199.9)):
            got = FH.cell_ceiling_at(flat, 3, 1, x, y)
            self.assertGreaterEqual(got, 100.0 + (x - 300))            # never below the source
            self.assertLess(got, 100.0 + (x - 300) + 2 + 2)             # within one 2 m square and one step
        # x-major: moving in x changes the row (50 bytes), in y the column
        self.assertEqual(flat[4 + 50], flat[4] + 1)
        self.assertEqual(flat[4 + 1], flat[4])

    def test_with_cell_mhdt(self):
        subs = [(b"EDID", b"C\0"), (b"DATA", b"d"), (b"XCLC", b"xy"), (b"LTMP", b"l")]
        self.assertEqual([s for s, _ in FH.with_cell_mhdt(subs, b"m")], [b"EDID", b"DATA", b"XCLC", b"MHDT", b"LTMP"])
        self.assertEqual(FH.with_cell_mhdt(subs + [(b"MHDT", b"old")], b"m")[3], (b"MHDT", b"m"))

    def test_plugin_round_trip(self):
        # a world plugin (one WRLD), then the override plugin with the world's MHDT and two cells carrying their own
        with tempfile.TemporaryDirectory() as tmp:
            world = os.path.join(tmp, "World.esm")
            head = struct.pack("<4sIII", b"WRLD", 0, 0, 0x01000803) + bytes(8)
            with open(world, "wb") as fh:
                fh.write(sfplugin.build([(b"WRLD", head, [(b"EDID", b"SKY_W\0"), (b"DNAM", b"d")], 0x01000803)],
                                        INFO, masters=("Starfield.esm",)))
            chead = struct.pack("<4sIII", b"CELL", 0, 0, 0) + bytes(8)

            def cell(fid, x, y):
                subs = [(b"DATA", b"\0\0"), (b"XCLC", struct.pack("<iiI", x, y, 0))]
                return (chead, FH.with_cell_mhdt(subs, FH.cell_mhdt(lambda a, b: 500.0, x, y)), fid,
                        struct.pack("<hh", y >> 5, x >> 5), struct.pack("<hh", y >> 3, x >> 3))
            out = os.path.join(tmp, "Out.esm")
            with open(out, "wb") as fh:
                fh.write(tool.build(world, "SKY_W", b"\x01\0\x01\0\x01\0\x01\0ABCD", INFO,
                                    [cell(0x01000900, 1, -2), cell(0x01000901, 2, -2)]))
            self.assertEqual(tool.plugin_masters(out), ["Starfield.esm", "World.esm"])
            wrld = sfplugin.records(out, [b"WRLD"])
            self.assertEqual([s for s, _ in wrld[0][2]], [b"EDID", b"MHDT", b"DNAM"])
            got = tool.world_cells(out, 0x01000803, {(1, -2), (2, -2), (3, -2)})
            self.assertEqual(sorted(got), [(1, -2), (2, -2)])
            _h, subs, fid, block, sub = got[(1, -2)]
            self.assertEqual(fid, 0x01000900)
            self.assertEqual([s for s, _ in subs], [b"DATA", b"XCLC", b"MHDT"])
            self.assertEqual(FH.cell_ceiling_at(dict(subs)[b"MHDT"], 1, -2, 150, -150), 500.0)
            self.assertEqual((block, sub), (struct.pack("<hh", -1, 0), struct.pack("<hh", -1, 0)))
            self.assertTrue(tool.usable(world, ["Starfield.esm", "World.esm", "Later.esm"]))
            self.assertFalse(tool.usable(world, ["Starfield.esm", "Other.esm", "World.esm"]))


    def test_cells_from_plugins_with_other_masters(self):
        # Town.esm overrides World.esm's cells under another master list; RivalWorld.esm is another world that happens
        # to have the same raw FormID and EDID (as a town's own worldspace did); the output carries Town's cells with
        # their FormIDs translated, never Rival's
        with tempfile.TemporaryDirectory() as tmp:
            def world_plugin(name):
                path = os.path.join(tmp, name)
                head = struct.pack("<4sIII", b"WRLD", 0, 0, 0x01000803) + bytes(8)
                with open(path, "wb") as fh:
                    fh.write(sfplugin.build([(b"WRLD", head, [(b"EDID", b"SKY_W\0")], 0x01000803)], INFO,
                                            masters=("Starfield.esm",)))
                return path
            world, rival_world = world_plugin("World.esm"), world_plugin("RivalWorld.esm")
            chead = struct.pack("<4sIII", b"CELL", 0, 0, 0) + bytes(8)

            def cell(fid, x, y, extra=()):
                subs = [(b"DATA", b"\0\0"), (b"XCLC", struct.pack("<iiI", x, y, 0)), (b"XILS", b"\0\0\x80?")]
                return (chead, subs + list(extra), fid, struct.pack("<hh", y >> 5, x >> 5),
                        struct.pack("<hh", y >> 3, x >> 3))
            mhdt = b"\x01\0\x01\0\x01\0\x01\0ABCD"
            town = os.path.join(tmp, "Town.esm")
            with open(town, "wb") as fh:   # World is index 1, Other.esm (the water type's file) index 3
                fh.write(tool.build(world, "SKY_W", mhdt, INFO,
                                    [cell(0x01000900, 1, -2, [(b"XCWT", struct.pack("<I", 0x03000555))]),
                                     cell(0x01000901, 2, -2)],
                                    masters=["Starfield.esm", "World.esm", "Extra.esm", "Other.esm"]))
            rival = os.path.join(tmp, "Rival.esm")
            with open(rival, "wb") as fh:
                fh.write(tool.build(rival_world, "SKY_W", mhdt, INFO, [cell(0x01000999, 1, -2)]))
            order = ["Starfield.esm", "World.esm", "Extra.esm", "Other.esm", "Town.esm", "RivalWorld.esm",
                     "Rival.esm", "Out.esm"]
            paths = {os.path.basename(q).lower(): q for q in (world, rival_world, town, rival)}
            win = tool.winning_cells(order, lambda n: paths.get(n.lower()), ("World.esm", 0x803),
                                     {(1, -2), (2, -2)}, skip=["Out.esm"])
            self.assertEqual({xy: w[0] for xy, w in win.items()}, {(1, -2): "Town.esm", (2, -2): "Town.esm"})
            base = tool.plugin_names(world)
            masters = tool.out_masters(base, win, order)
            self.assertEqual(masters, ["Starfield.esm", "World.esm", "Other.esm", "Town.esm"])
            _n, names, (_h, subs, fid, _b, _s) = win[(1, -2)]
            subs2, fid2 = tool.remap_cell(subs, fid, names, masters)
            self.assertEqual(fid2, 0x01000900)
            self.assertEqual(dict(subs2)[b"XCWT"], struct.pack("<I", 0x02000555))
            with self.assertRaises(ValueError):    # a field that might hold a FormID is not guessed at
                tool.remap_cell(subs + [(b"XNEW", b"abcd")], fid, names, masters)
            with self.assertRaises(KeyError):      # a file the output does not see
                tool.remap_cell(subs, fid, names, base)
            out = os.path.join(tmp, "Out.esm")
            with open(out, "wb") as fh:
                fh.write(tool.build(world, "SKY_W", mhdt, INFO,
                                    [(chead, FH.with_cell_mhdt(subs2, b"m"), fid2, _b, _s)], masters))
            self.assertEqual(tool.plugin_masters(out), masters)
            got = tool.world_cells(out, 0x01000803, {(1, -2)})
            self.assertEqual(dict(got[(1, -2)][1])[b"MHDT"], b"m")
            with self.assertRaises(ValueError):    # the world plugin's own masters must come first
                tool.build(world, "SKY_W", mhdt, INFO, [], ["Starfield.esm", "Other.esm", "World.esm"])

if __name__ == "__main__":
    unittest.main()
