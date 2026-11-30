"""fo4sf.creature_race on synthetic records: paths moved to our folder, FormIDs pointed at the copies, the chain found
from the race, and the plugin written."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import creature_race as R, fo4land, sfplugin  # noqa: E402

z = sfplugin.zs
u = lambda v: struct.pack("<I", v)  # noqa: E731
HDR = struct.pack("<4sIII", b"RACE", 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)
RACE = (b"RACE", HDR, [(b"EDID", z("CritterRace")), (b"FULL", u(1234)), (b"DESC", u(9)),
                       (b"ANAM", z("Actors\\Critter\\CharacterAssets\\skeleton.nif")),
                       (b"NAM5", z("actors\\critter\\characterassets\\skeleton.rig")),
                       (b"NAM6", z("AnimTextData\\Tables\\Graphs\\Critter_Root.agx")),
                       (b"DNAM", z("Actors\\Critter\\Animations")), (b"WNAM", u(0x100)), (b"RNAM", u(0x176B6)),
                       (b"SGNM", z("AnimTextData\\Tables\\Graphs\\Critter_NonStrafing.agx")),
                       (b"SAPT", z("Actors\\Critter\\Animations")), (b"SRAF", b"\x01\x00\x00\x00")], 0x176B6)
SKIN = (b"ARMO", HDR, [(b"EDID", z("Skin_Critter_Trilobite")), (b"RNAM", u(0x176B6)), (b"INDX", b"\0\0"),
                       (b"MODL", u(0x200))], 0x100)
ADDON = (b"ARMA", HDR, [(b"EDID", z("AA_Critter_Trilobite")), (b"RNAM", u(0x176B6)),
                        (b"MOD2", z("Actors\\Critter\\Mesh\\Critter_Trilobite\\Critter_Trilobite.nif"))], 0x200)
NPC = (b"NPC_", HDR, [(b"EDID", z("Traits_Critter_Trilobite")), (b"FULL", u(77)), (b"RNAM", u(0x176B6)),
                      (b"WNAM", u(0x100))], 0x2C180F)


class RaceTests(unittest.TestCase):
    def test_redirect(self):
        self.assertEqual(R.redirect("Actors\\Critter\\Animations", "Actors\\Critter", "Actors\\S2S\\Chicken"),
                         "Actors\\S2S\\Chicken\\Animations")
        self.assertEqual(R.redirect("actors/critter/x.rig", "Actors\\Critter", "Actors\\S2S\\Chicken"),
                         "Actors\\S2S\\Chicken\\x.rig")
        self.assertEqual(R.redirect("Actors\\Critterling\\x", "Actors\\Critter", "B"), "Actors\\Critterling\\x")

    def test_find_chain(self):
        by = {b"RACE": [RACE], b"ARMO": [SKIN], b"ARMA": [ADDON], b"NPC_": [NPC]}
        self.assertEqual(R.find_chain(by, "CritterRace", 0x2C180F), (RACE, SKIN, ADDON, NPC))
        with self.assertRaises(KeyError):
            R.find_chain(by, "NoRace", 0x2C180F)

    def test_build_plugin(self):
        data, rep = R.build_plugin(RACE, SKIN, ADDON, NPC, {"hedr_version": 0.96, "form_version": 555},
                                   "Actors\\Critter", "Actors\\S2S\\Chicken", "Chicken")
        new = {k: int(v, 16) for k, v in rep["form_ids"].items()}
        self.assertEqual(new["S2S_ChickenRace"], 0x01000800)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "S2SCreatures.esm")
            open(p, "wb").write(data)
            recs = {r[0]: dict(r[2]) for r in sfplugin.records(p, [b"RACE", b"ARMO", b"ARMA", b"NPC_"])}
        race = recs[b"RACE"]
        self.assertEqual(fo4land.zstring(race[b"ANAM"]), "Actors\\S2S\\Chicken\\CharacterAssets\\skeleton.nif")
        self.assertEqual(fo4land.zstring(race[b"NAM5"]), "Actors\\S2S\\Chicken\\characterassets\\skeleton.rig")
        self.assertEqual(fo4land.zstring(race[b"DNAM"]), "Actors\\S2S\\Chicken\\Animations")
        self.assertEqual(fo4land.zstring(race[b"SAPT"]), "Actors\\S2S\\Chicken\\Animations")
        self.assertEqual(fo4land.zstring(race[b"NAM6"]), "AnimTextData\\Tables\\Graphs\\Critter_Root.agx")   # graph kept
        self.assertEqual(fo4land.zstring(race[b"FULL"]), "Chicken")
        self.assertNotIn(b"DESC", race)
        self.assertEqual(struct.unpack("<I", race[b"WNAM"])[0], new["S2S_Chicken_Skin"])
        self.assertEqual(struct.unpack("<I", race[b"RNAM"])[0], new["S2S_ChickenRace"])
        self.assertEqual(struct.unpack("<I", recs[b"ARMO"][b"MODL"])[0], new["S2S_Chicken_SkinAA"])
        self.assertEqual(fo4land.zstring(recs[b"ARMA"][b"MOD2"]),
                         "Actors\\S2S\\Chicken\\Mesh\\Critter_Trilobite\\Critter_Trilobite.nif")
        npc = recs[b"NPC_"]
        self.assertEqual(struct.unpack("<I", npc[b"RNAM"])[0], new["S2S_ChickenRace"])
        self.assertEqual(struct.unpack("<I", npc[b"WNAM"])[0], new["S2S_Chicken_Skin"])
        self.assertEqual(fo4land.zstring(npc[b"EDID"]), "S2S_Chicken")

    def test_build_plugin_multi(self):
        # two creatures in one plugin: the chicken keeps objects 0-3; a quadruped (its own race chain, the
        # trilobite's NPC borrowed) takes slot 1 and the borrowed NPC is rebound to its race and skin
        hdr = HDR
        qrace = (b"RACE", hdr, [(b"EDID", z("QuadrupedARace")), (b"ANAM", z("Actors\\QuadrupedA\\CharacterAssets\\s.nif")),
                                (b"WNAM", u(0x300))], 0x50301)
        qskin = (b"ARMO", hdr, [(b"EDID", z("Skin_QuadrupedA_AkilaApex")), (b"RNAM", u(0x50301)), (b"MODL", u(0x400))],
                 0x300)
        qaddon = (b"ARMA", hdr, [(b"EDID", z("AA_QuadrupedA_AkilaApex")), (b"RNAM", u(0x50301)),
                                 (b"MOD2", z("Actors\\QuadrupedA\\Mesh\\A\\A.nif"))], 0x400)
        info = {"hedr_version": 0.96, "form_version": 555}
        data, rep = R.build_plugin_multi([
            R.CreatureRecords(RACE, SKIN, ADDON, NPC, "Actors\\Critter", "Actors\\S2S\\Chicken", "Chicken",
                              "S2S_Chicken", (0, 1, 2, 3)),
            R.CreatureRecords(qrace, qskin, qaddon, NPC, "Actors\\QuadrupedA", "Actors\\S2S\\Wolf", "Wolf", "S2S_Wolf",
                              (4, 5, 6, 7))], info)
        ids = {k: int(v, 16) for k, v in rep["form_ids"].items()}
        self.assertEqual(ids["S2S_ChickenRace"], 0x01000800)
        self.assertEqual(ids["S2S_WolfRace"], 0x01000804)
        self.assertEqual(ids["S2S_Wolf"], 0x01000807)
        self.assertIn("RNAM -> 01000804 (rebound)", rep["changes"]["S2S_Wolf"])
        self.assertFalse(any("rebound" in c for c in rep["changes"]["S2S_Chicken"]))   # already its own race's copy
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "S2SCreatures.esm")
            open(p, "wb").write(data)
            recs = {(r[0], r[3]): dict(r[2]) for r in sfplugin.records(p, [b"RACE", b"ARMO", b"ARMA", b"NPC_"])}
        wolf = recs[(b"NPC_", ids["S2S_Wolf"])]
        self.assertEqual(struct.unpack("<I", wolf[b"RNAM"])[0], ids["S2S_WolfRace"])
        self.assertEqual(struct.unpack("<I", wolf[b"WNAM"])[0], ids["S2S_Wolf_Skin"])
        self.assertEqual(fo4land.zstring(recs[(b"ARMA", ids["S2S_Wolf_SkinAA"])][b"MOD2"]),
                         "Actors\\S2S\\Wolf\\Mesh\\A\\A.nif")
        # the single-creature call writes the same bytes as before
        one, _r = R.build_plugin(RACE, SKIN, ADDON, NPC, info, "Actors\\Critter", "Actors\\S2S\\Chicken", "Chicken")
        multi, _r = R.build_plugin_multi([R.CreatureRecords(RACE, SKIN, ADDON, NPC, "Actors\\Critter",
                                                            "Actors\\S2S\\Chicken", "Chicken", "S2S_Chicken",
                                                            (0, 1, 2, 3))], info)
        self.assertEqual(one, multi)
        with self.assertRaises(ValueError):                  # two creatures in one slot
            R.build_plugin_multi([R.CreatureRecords(RACE, SKIN, ADDON, NPC, "a", "b", "C", "S2S_C", (0, 1, 2, 3)),
                                  R.CreatureRecords(qrace, qskin, qaddon, NPC, "a", "b", "W", "S2S_W", (3, 4, 5, 6))],
                                 info)

    def test_npc_hostility(self):
        # the borrowed trilobite: unaggressive, CreatureFaction, attacks from CritterRace (ATKR). On a QuadrupedA copy
        # ATKR follows our race, AIDT takes the profile's bytes, the factions are replaced
        npc = (b"NPC_", HDR, [(b"EDID", z("Traits_Critter_Trilobite")), (b"ACBS", bytes(16)),
                              (b"SNAM", u(0x22B31) + b"\0"), (b"RNAM", u(0x176B6)), (b"WNAM", u(0x100)),
                              (b"ATKR", u(0x176B6)), (b"AIDT", bytes.fromhex("00003203000100"))], 0x2C180F)
        qrace = (b"RACE", HDR, [(b"EDID", z("QuadrupedARace")), (b"WNAM", u(0x300))], 0x50301)
        qskin = (b"ARMO", HDR, [(b"EDID", z("S")), (b"MODL", u(0x400))], 0x300)
        qaddon = (b"ARMA", HDR, [(b"EDID", z("A"))], 0x400)
        info = {"hedr_version": 0.96, "form_version": 555}
        data, rep = R.build_plugin_multi([R.CreatureRecords(
            qrace, qskin, qaddon, npc, "Actors\\QuadrupedA", "Actors\\S2S\\Wolf", "Wolf", "S2S_Wolf", (4, 5, 6, 7),
            ai={0: 1, 1: 4}, factions=[0x2C0B3D, 0x106C2F])], info)
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "S2SCreatures.esm")
            open(p, "wb").write(data)
            subs = next(r[2] for r in sfplugin.records(p, [b"NPC_"]))
        get = lambda sig: [d for s, d in subs if s == sig]  # noqa: E731
        self.assertEqual(get(b"ATKR"), [u(0x01000804)])
        self.assertEqual(get(b"AIDT"), [bytes.fromhex("01043203000100")])
        self.assertEqual(get(b"SNAM"), [u(0x2C0B3D) + b"\0", u(0x106C2F) + b"\0"])
        self.assertEqual([s for s, _d in subs][:4], [b"EDID", b"FULL", b"ACBS", b"SNAM"])   # factions where they were
        self.assertIn("AIDT[0] 0 -> 1", rep["changes"]["S2S_Wolf"])
        # no ATKR: none added; factions None: kept; empty list: all removed
        bare = (b"NPC_", HDR, [s for s in npc[2] if s[0] != b"ATKR"], 0x2C180F)
        _d, rep2 = R.build_plugin_multi([R.CreatureRecords(qrace, qskin, qaddon, bare, "a", "b", "W", "S2S_W",
                                                           (4, 5, 6, 7))], info)
        self.assertFalse(any(c.startswith("ATKR") or c.startswith("SNAM") for c in rep2["changes"]["S2S_W"]))
        out, ch = R.set_factions(npc[2], [])
        self.assertFalse(any(s == b"SNAM" for s, _d in out))
        self.assertEqual(ch, ["SNAM 00022B31 -> -"])
        with self.assertRaisesRegex(ValueError, "byte 9"):
            R.set_ai(npc[2], {9: 1})


if __name__ == "__main__":
    unittest.main()
