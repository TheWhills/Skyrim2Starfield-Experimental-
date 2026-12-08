"""refresh_town_npcs.py on synthetic plugins: a town's face-NPC override brought up to date with the face plugin
(links moved between the two master lists), the town's own schedule / factions / flags kept, everything else written
back byte for byte (2026-12-08: Gerdur, Embry, Irileth in spacesuits after later face_fit runs)."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))

from fo4sf import sfplugin  # noqa: E402
import refresh_town_npcs as R  # noqa: E402

INFO = {"hedr_version": 0.96, "form_version": 555}
HDR = struct.pack("<4sIII", b"NPC_", 0, 0, 0) + bytes(8)


def fid(i, n):
    return struct.pack("<I", (i << 24) | n)


def npc(edid, head, outfit, flags=5, extra=()):
    return [(b"EDID", sfplugin.zs(edid)), (b"ACBS", struct.pack("<I", flags) + bytes(12)),
            (b"RNAM", fid(0, 0x1234)), (b"PNAM", head), (b"DOFT", outfit), (b"SOFT", outfit),
            (b"MNAM", b"\1\0\0\0"), (b"INTV", b"\2\0\0\0"), (b"MNAM", b"\3\0\0\0")] + list(extra)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # the face plugin: masters Starfield.esm (0), S2SClothes.esm (1); itself 2. Its NPC Gerdur now has head part
        # 2:000901 and outfit 1:000850 (a later face_fit run renumbered them)
        self.face = os.path.join(self.tmp, "S2SFaceTest.esm")
        recs = [(b"NPC_", HDR, npc("S2SFace_Gerdur", fid(2, 0x901), fid(1, 0x850)), (2 << 24) | 0x800),
                (b"NPC_", HDR, npc("S2SFace_Embry", fid(2, 0x902), fid(2, 0x903)), (2 << 24) | 0x801)]
        with open(self.face, "wb") as fh:
            fh.write(sfplugin.build(recs, INFO, masters=("Starfield.esm", "S2SClothes.esm")))
        # the town plugin: masters Starfield.esm (0), Terrain (1), S2SClothes.esm (2), S2SFaceTest.esm (3); itself 4.
        # Gerdur's override is stale (old head 3:000880, old outfit 3:000881); it has the town's schedule (PKID),
        # faction (SNAM) and cleared flags (1 instead of 5). Embry's is already current. Plus a STAT of its own.
        self.town = os.path.join(self.tmp, "SkyrimTown.esm")
        town = [(b"NPC_", HDR, [(b"EDID", sfplugin.zs("S2SFace_Gerdur")), (b"ACBS", struct.pack("<I", 1) + bytes(12)),
                                (b"RNAM", fid(0, 0x1234)), (b"PNAM", fid(3, 0x880)), (b"DOFT", fid(3, 0x881)),
                                (b"SOFT", fid(3, 0x881)), (b"MNAM", b"\1\0\0\0"), (b"INTV", b"\2\0\0\0"),
                                (b"MNAM", b"\3\0\0\0"), (b"SNAM", fid(4, 0x990) + b"\0"), (b"PKID", fid(4, 0x991))],
                 (3 << 24) | 0x800),
                (b"NPC_", HDR, R.refreshed(npc("S2SFace_Embry", fid(2, 0x902), fid(2, 0x903), flags=1),
                                           npc("S2SFace_Embry", fid(2, 0x902), fid(2, 0x903)),
                                           {0: 0, 1: 2, 2: 3})[0], (3 << 24) | 0x801),
                (b"STAT", struct.pack("<4sIII", b"STAT", 0, 0, 0) + bytes(8), [(b"EDID", sfplugin.zs("Rock"))],
                 (4 << 24) | 0x800)]
        with open(self.town, "wb") as fh:
            fh.write(sfplugin.build(town, INFO, masters=("Starfield.esm", "Terrain.esm", "S2SClothes.esm",
                                                         "S2SFaceTest.esm")))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def read(self):
        with open(self.town, "rb") as fh:
            return fh.read()

    def subs(self, edid):
        return next(s for _t, _h, s, _f in sfplugin.records(self.town, [b"NPC_"]) if sfplugin.edid(s) == edid)

    def test_stale_override_takes_the_face_record_and_keeps_the_towns_parts(self):
        before = self.read()
        rep = R.refresh(self.town, self.face)
        self.assertEqual(rep["overrides"], 2)
        self.assertEqual(rep["stale"], ["S2SFace_Gerdur"])
        self.assertTrue(rep["written"])
        s = self.subs("S2SFace_Gerdur")
        get = lambda sig: [d for g, d in s if g == sig]  # noqa: E731
        self.assertEqual(get(b"PNAM"), [fid(3, 0x901)])          # face's 2:000901 -> town's index 3
        self.assertEqual(get(b"DOFT"), [fid(2, 0x850)])          # S2SClothes 1 -> 2
        self.assertEqual(get(b"RNAM"), [fid(0, 0x1234)])         # Starfield.esm stays 0
        self.assertEqual(get(b"PKID"), [fid(4, 0x991)])          # the town's schedule
        self.assertEqual(get(b"SNAM"), [fid(4, 0x990) + b"\0"])  # and faction
        self.assertEqual(get(b"ACBS")[0][:4], struct.pack("<I", 1))   # the town's flags
        self.assertEqual([g for g, _d in s], [b"EDID", b"ACBS", b"RNAM", b"PNAM", b"DOFT", b"SOFT", b"MNAM", b"INTV",
                                              b"MNAM", b"SNAM", b"PKID"])   # the town copy's field order
        self.assertEqual(len(self.read()), len(before))
        stat = [r for r in sfplugin.records(self.town, [b"STAT"])]
        self.assertEqual(sfplugin.edid(stat[0][2]), "Rock")
        # a second run finds nothing to do and writes nothing
        again = R.refresh(self.town, self.face)
        self.assertEqual((again["stale"], again["written"]), ([], False))

    def test_check_writes_nothing(self):
        before = self.read()
        rep = R.refresh(self.town, self.face, write=False)
        self.assertEqual(rep["stale"], ["S2SFace_Gerdur"])
        self.assertEqual(self.read(), before)

    def test_link_into_a_master_the_town_lacks_leaves_the_npc(self):
        new, missing = R.refreshed(npc("X", fid(1, 0x850), fid(1, 0x850)), npc("X", fid(5, 0x10), fid(1, 0x850)),
                                   {0: 0, 1: 2, 2: 3})
        self.assertEqual(missing, ["PNAM 05000010"])

    def test_repeated_fields_keep_their_places(self):
        town = [(b"MNAM", b"a"), (b"INTV", b"b"), (b"MNAM", b"c"), (b"PKID", fid(4, 1))]
        face = [(b"MNAM", b"A"), (b"INTV", b"B"), (b"MNAM", b"C"), (b"VMAD", b"script")]
        new, _m = R.refreshed(town, face, {0: 0})
        self.assertEqual(new, [(b"MNAM", b"A"), (b"INTV", b"B"), (b"MNAM", b"C"), (b"PKID", fid(4, 1))])

    def test_field_new_in_the_face_record_goes_after_its_predecessor(self):
        town = [(b"EDID", b"e"), (b"PNAM", fid(0, 1)), (b"PKID", fid(4, 1))]
        face = [(b"EDID", b"e"), (b"PNAM", fid(0, 1)), (b"PNAM", fid(0, 2)), (b"HCLF", fid(0, 3))]
        new, _m = R.refreshed(town, face, {0: 0})
        self.assertEqual([g for g, _d in new], [b"EDID", b"PNAM", b"PNAM", b"HCLF", b"PKID"])


if __name__ == "__main__":
    unittest.main()
