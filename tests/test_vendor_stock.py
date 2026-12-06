"""scripts/interior/vendor_stock.py (2026-12-04, vendors' stock) on a synthetic Skyrim index."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "interior"))

import vendor_stock as V  # noqa: E402


class FakeIndex:
    """records {fid: (kind, subs)} with the packages.Index calls collect uses."""

    def __init__(self, recs):
        self.recs = recs
        self.records = {f: None for f in recs}

    def kind(self, fid):
        return self.recs[fid][0]

    def subs(self, fid):
        return self.recs[fid][1]

    def edid(self, fid):
        return next(d.split(b"\0")[0].decode() for s, d in self.recs[fid][1] if s == b"EDID")


def lvlo(level, item, count):
    return (b"LVLO", V.LVLO.pack(level, 0, item, count, 0))


CHEST_REF, CHEST, LIST_A, LIST_B, POTION, SWORD, GOLD, BOOK = 0x78C0B, 0x78C0C, 0x100, 0x101, 0x200, 0x201, 0xF, 0x202


def fake():
    return FakeIndex({
        CHEST_REF: ("REFR", [(b"EDID", b"Chest\0"), (b"NAME", struct.pack("<I", CHEST))]),
        CHEST: ("CONT", [(b"EDID", b"MerchantChest\0"), (b"CNTO", struct.pack("<Ii", LIST_A, 15)),
                         (b"CNTO", struct.pack("<Ii", BOOK, 1)), (b"CNTO", struct.pack("<Ii", 0x999, 1))]),
        LIST_A: ("LVLI", [(b"EDID", b"LItemVendor75\0"), (b"LVLD", bytes([25])), (b"LVLF", bytes([3])),
                          lvlo(1, POTION, 2), lvlo(6, LIST_B, 1), lvlo(1, SWORD, 1)]),
        LIST_B: ("LVLI", [(b"EDID", b"LItemInner\0"), (b"LVLF", bytes([4])), (b"LVLG", struct.pack("<I", 0x300)),
                          lvlo(1, GOLD, 25), lvlo(1, LIST_A, 1)]),       # a list inside itself (via A)
        POTION: ("ALCH", [(b"EDID", b"RestoreHealth01\0"), (b"MODL", b"Clutter\\Potion01.nif\0")]),
        SWORD: ("WEAP", [(b"EDID", b"IronSword\0"), (b"MODL", b"Weapons\\Iron\\Sword.nif\0")]),
        GOLD: ("MISC", [(b"EDID", b"Gold001\0"), (b"MODL", b"Clutter\\Coin01.nif\0")]),
        BOOK: ("BOOK", [(b"EDID", b"SpellTomeFury\0"), (b"MODL", b"Clutter\\Books\\Tome.nif\0")]),
    })


class CollectTests(unittest.TestCase):
    def test_chest_lists_and_items(self):
        st = V.collect(fake(), ["078C0B:Skyrim.esm", "0ABCDE:Skyrim.esm"])
        self.assertEqual(st["missing"], ["0ABCDE:Skyrim.esm", "000999:Skyrim.esm"])
        ch = st["chests"]["078C0B:Skyrim.esm"]
        self.assertEqual((ch["base"], ch["edid"]), ("078C0C:Skyrim.esm", "MerchantChest"))
        self.assertEqual(ch["entries"][0], {"ref": "000100:Skyrim.esm", "count": 15})
        a = st["lists"]["000100:Skyrim.esm"]
        self.assertEqual((a["edid"], a["flags"], a["chance_none"], a["global"]), ("LItemVendor75", 3, 25, None))
        self.assertEqual(a["entries"][1], {"level": 6, "ref": "000101:Skyrim.esm", "count": 1})
        b = st["lists"]["000101:Skyrim.esm"]
        self.assertEqual((b["flags"], b["chance_none"], b["global"]), (4, 0, "000300:Skyrim.esm"))
        lv = st["leaves"]
        self.assertTrue(lv["000200:Skyrim.esm"]["stock"])
        self.assertFalse(lv["000201:Skyrim.esm"]["stock"])                 # weapons: a step of their own
        self.assertTrue(lv["000202:Skyrim.esm"]["stock"])                  # books: clutter-like items
        self.assertEqual(lv["00000F:Skyrim.esm"]["edid"], "Gold001")       # gold: credits, PluginSpike
        self.assertEqual(len(st["lists"]), 2)                              # the loop walked once

    def test_summary(self):
        s = V.summary(V.collect(fake(), ["078C0B:Skyrim.esm"]))
        self.assertIn("2 lists, 4 items", s)
        self.assertIn("left out: WEAP 1", s)
        self.assertIn("ALCH 1", s)

    def test_batch_adds_stock_models_not_gold(self):
        import make_skyrim_interior as MSI
        from unittest import mock
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            vj = os.path.join(d, "vendors.json")
            with open(vj, "w") as fh:
                json.dump({"vendors": [{"chest": "078C0B:Skyrim.esm"}]}, fh)
            ix = fake()
            ix.close = lambda: None
            by_model = {}
            with mock.patch("fo4sf.packages.Index", return_value=ix):
                st = MSI.vendor_stock_models("Skyrim.esm", vj, by_model)
            models = {v["model"]: v["type"] for v in by_model.values()}
            self.assertEqual(models, {"Clutter\\Potion01.nif": "Ingestible", "Clutter\\Books\\Tome.nif": "MiscItem"})
            self.assertIn("078C0B:Skyrim.esm", st["chests"])


if __name__ == "__main__":
    unittest.main()
