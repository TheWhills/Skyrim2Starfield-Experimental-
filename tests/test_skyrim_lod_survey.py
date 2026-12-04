import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "terrain"))
import skyrim_lod_survey  # noqa: E402


def inst(fid):
    return struct.pack("<5fIII", 1.0, 2.0, 3.0, 0.5, 1.0, fid, 0, 0)


class ReadBttTest(unittest.TestCase):
    def test_types_and_references(self):
        d = struct.pack("<I", 2) + struct.pack("<II", 3, 2) + inst(0x062996) + inst(0x0100AA) \
            + struct.pack("<II", 7, 1) + inst(0x123)
        self.assertEqual(skyrim_lod_survey.read_btt(d), {0x062996: 3, 0x0100AA: 3, 0x123: 7})

    def test_leftover_bytes_rejected(self):
        d = struct.pack("<I", 1) + struct.pack("<II", 0, 1) + inst(1) + b"\0"
        with self.assertRaises(ValueError):
            skyrim_lod_survey.read_btt(d)


if __name__ == "__main__":
    unittest.main()
