import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
import skyrim_water_survey as s  # noqa: E402


def key(fid):
    return f"{fid & 0xFFFFFF:06X}:Skyrim.esm"


class CellInfo(unittest.TestCase):
    def test_river_cell(self):
        f = [("EDID", b"RiverCell\0"), ("DATA", b"\x02\x00"), ("XCLC", struct.pack("<iiI", 3, -4, 0)),
             ("XCLW", struct.pack("<f", -7000.0)), ("XCWT", struct.pack("<I", 0x01001232))]
        c = s.cell_info(f, key)
        self.assertEqual((c["xy"], c["has_water"], c["level"], c["type"], c["edid"]),
                         ((3, -4), True, -7000.0, "001232:Skyrim.esm", "RiverCell"))

    def test_default_level(self):
        f = [("DATA", b"\x02\x00"), ("XCLC", struct.pack("<ii", 0, 0)), ("XCLW", struct.pack("<I", s.NO_WATER))]
        c = s.cell_info(f, key)
        self.assertIsNone(c["level"])                  # 0x7F7FFFFF: the world's default water height
        self.assertIsNone(c["type"])
        self.assertEqual(s.cell_info([("XCLC", struct.pack("<ii", 1, 1))], key)["level"], "default")


if __name__ == "__main__":
    unittest.main()
