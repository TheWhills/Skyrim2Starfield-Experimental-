"""Tamriel's rivers as another water type on a staged exterior (2026-12-07, scripts/terrain/river_water_type.py):
a copy of the vanilla water activator with its own WTFM, the river pieces pointed at it, re-runs change it in place.
Synthetic plugins only."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))

from fo4sf import esm_patch, fo4land  # noqa: E402
import river_water_type as rwt  # noqa: E402

REC = struct.Struct("<4sIIIIHH")


def field(sig, data):
    return sig + struct.pack("<H", len(data)) + data


def record(typ, fid, *fields):
    body = b"".join(fields)
    return REC.pack(typ, len(body), 0, fid, 0, 581, 0) + body


def group(label, *items):
    body = b"".join(items)
    return struct.pack("<4sI4sIII", b"GRUP", 24 + len(body), label, 0, 0, 0) + body


def plugin():
    tes4 = record(b"TES4", 0, field(b"HEDR", struct.pack("<fII", 0.96, 6, 0x900)),
                  field(b"MAST", b"Starfield.esm\0"), field(b"DATA", bytes(8)))
    refs = [record(b"REFR", 0x01000850 + i, field(b"NAME", struct.pack("<I", 0x039FD6)),
                   field(b"DATA", bytes(24))) for i in range(2)]
    other = record(b"REFR", 0x01000860, field(b"NAME", struct.pack("<I", 0x01000801)), field(b"DATA", bytes(24)))
    return tes4 + group(b"STAT", record(b"STAT", 0x01000801, field(b"EDID", b"S\0"))) \
        + group(b"WRLD", record(b"WRLD", 0x01000802, field(b"EDID", b"W\0")), *refs, other)


TEMPLATE = (REC.unpack(record(b"ACTI", 0x039FD6)[:24]),
            [(b"EDID", b"Water16mClearLake\0"), (b"MODL", b"Water\\Water16m.nif\0"),
             (b"WTFM", struct.pack("<I", 0x01C0CC))])


def objects():
    return {"bases": [{"edid": "SKY_Rock"},
                      {"edid": rwt.RIVER_EDID, "vanilla": "039FD6", "model": ""}],
            "refs": [{"src": "river_water_vanilla:0", "base": 1}, {"src": "river_water_vanilla:1", "base": 1},
                     {"src": "000E07:Skyrim.esm", "base": 0}]}


FORMIDS = {"refs": {"river_water_vanilla:0": "000850", "river_water_vanilla:1": "000851",
                    "000E07:Skyrim.esm": "000860"}, "bases": {}}


def names(buf):
    out = {}
    for it in fo4land.iter_items(buf, esm_patch.len_tes4(buf), len(buf)):
        if it[0] == "GRUP":
            for r in fo4land.iter_items(buf, it[1] + 24, it[2]):
                if r[0] == b"REFR":
                    out[r[3]] = dict(esm_patch._fields(fo4land.record_data(buf, r[1])))[b"NAME"]
    return {k: struct.unpack("<I", v)[0] for k, v in out.items()}


def wtfm(buf, fid):
    return struct.unpack("<I", dict(rwt.read_record(buf, b"ACTI", fid)[1])[b"WTFM"])[0]


class RiverWaterType(unittest.TestCase):
    def test_new_activator_and_pieces(self):
        out, o, _f, rep = rwt.patch(plugin(), objects(), FORMIDS, TEMPLATE, "0560d0")
        self.assertEqual(rep["references"], 2)
        self.assertEqual(wtfm(out, 0x01000900), 0x0560D0)
        self.assertEqual(dict(rwt.read_record(out, b"ACTI", 0x01000900)[1])[b"EDID"], b"SKY_RiverWater\0")
        n = names(out)
        self.assertEqual((n[0x01000850], n[0x01000851]), (0x01000900, 0x01000900))
        self.assertEqual(n[0x01000860], 0x01000801)                       # other references untouched
        self.assertEqual(esm_patch.header(out)[:2], (8, 0x901))           # record + its new group counted
        tops = [it[3] for it in fo4land.iter_items(out, esm_patch.len_tes4(out), len(out)) if it[0] == "GRUP"]
        self.assertEqual(tops, [b"ACTI", b"STAT", b"WRLD"])
        self.assertEqual(o["bases"][1]["vanilla"], "039FD6")              # LOD / test scripts still see vanilla water
        self.assertEqual((o["bases"][1]["water_type"], o["bases"][1]["patched_base"]), ("0560D0", "000900"))

    def test_rerun_changes_in_place(self):
        out, o, f, _r = rwt.patch(plugin(), objects(), FORMIDS, TEMPLATE, "0560D0")
        out2, o2, _f, rep = rwt.patch(out, o, f, TEMPLATE, "0560CF")
        self.assertEqual(len(out2), len(out))
        self.assertEqual(wtfm(out2, 0x01000900), 0x0560CF)
        self.assertEqual(rep["references"], 0)
        self.assertEqual(o2["bases"][1]["water_type"], "0560CF")

    def test_needs_the_16m_pieces(self):
        o = objects()
        o["bases"][1]["vanilla"] = "05486F"
        with self.assertRaises(ValueError):
            rwt.patch(plugin(), o, FORMIDS, TEMPLATE, "0560D0")


if __name__ == "__main__":
    unittest.main()
