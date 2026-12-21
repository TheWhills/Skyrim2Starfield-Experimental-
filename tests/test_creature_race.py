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

    def test_set_height(self):
        subs = [(b"EDID", z("R")), (b"DAT2", struct.pack("<3f", 1.0, 0.9, 7.0))]
        out, ch = R.set_height(subs, 1.2)
        for a, b in zip(struct.unpack("<3f", dict(out)[b"DAT2"]), (1.2, 1.08, 7.0)):    # the rest of DAT2 kept
            self.assertAlmostEqual(a, b, places=5)
        self.assertEqual(len(ch), 1)
        self.assertEqual(R.set_height(subs, 1.0), (subs, []))
        with self.assertRaises(ValueError):
            R.set_height(subs[:1], 1.2)

    def test_flight_radius(self):
        sky = bytearray(164)
        struct.pack_into("<f", sky, R.SKYRIM_FLIGHT_RADIUS_AT, 400.0)       # Skyrim's DragonRace
        self.assertAlmostEqual(R.skyrim_flight_radius(bytes(sky)), 400 / 70, places=5)
        self.assertIsNone(R.skyrim_flight_radius(bytes(164)))               # every other Skyrim race: 0
        self.assertIsNone(R.skyrim_flight_radius(b"\0" * 40))
        dat2 = bytearray(221)
        struct.pack_into("<f", dat2, R.FLIGHT_RADIUS_AT, 20.0)              # FlyerA's
        struct.pack_into("<f", dat2, 0, 1.0)
        subs = [(b"EDID", z("R")), (b"DAT2", bytes(dat2))]
        out, ch = R.set_flight_radius(subs, 400 / 70)
        new = dict(out)[b"DAT2"]
        self.assertAlmostEqual(struct.unpack_from("<f", new, R.FLIGHT_RADIUS_AT)[0], 400 / 70, places=5)
        self.assertEqual(new[:R.FLIGHT_RADIUS_AT], bytes(dat2[:R.FLIGHT_RADIUS_AT]))       # the rest kept
        self.assertEqual(new[R.FLIGHT_RADIUS_AT + 4:], bytes(dat2[R.FLIGHT_RADIUS_AT + 4:]))
        self.assertEqual(len(ch), 1)
        self.assertEqual(R.set_flight_radius(subs, None), (subs, []))
        with self.assertRaises(ValueError):
            R.set_flight_radius(subs[:1], 5.0)

    def test_set_flies(self):
        dat2 = bytearray(221)
        struct.pack_into("<Q", dat2, R.RACE_FLAGS_AT, 0x2420400108819)      # S2S_DragonRace's flags, Flies off
        subs = [(b"EDID", z("R")), (b"DAT2", bytes(dat2))]
        out, ch = R.set_flies(subs)
        new = dict(out)[b"DAT2"]
        self.assertEqual(struct.unpack_from("<Q", new, R.RACE_FLAGS_AT)[0], 0x2420400108899)   # as the probe's flag
        self.assertEqual(new[:R.RACE_FLAGS_AT] + new[R.RACE_FLAGS_AT + 8:],
                         bytes(dat2[:R.RACE_FLAGS_AT] + dat2[R.RACE_FLAGS_AT + 8:]))
        self.assertEqual(ch, ["DAT2 flags 2420400108819 -> 2420400108899 (Flies)"])
        again, ch2 = R.set_flies(out)
        self.assertEqual(again, out)
        self.assertEqual(ch2, ["DAT2 flags: Flies already set"])
        with self.assertRaises(ValueError):
            R.set_flies(subs[:1])

    def test_set_flies_walks(self):
        # Skyrim's DragonRace has Flies and Walks; the FlyerARace template's Floats makes the engine ask for a landed
        # actor's paths from the flight space (run 97), so a race that walks keeps Walks and loses Floats
        dat2 = bytearray(221)
        struct.pack_into("<Q", dat2, R.RACE_FLAGS_AT, 0x2420400108819)      # FlyerARace's flags: Floats (bit 34)
        subs = [(b"EDID", z("R")), (b"DAT2", bytes(dat2))]
        out, ch = R.set_flies(subs, walks=True)
        flags = struct.unpack_from("<Q", dict(out)[b"DAT2"], R.RACE_FLAGS_AT)[0]
        self.assertEqual(flags, (0x2420400108819 | R.RACE_FLIES | R.RACE_WALKS) & ~R.RACE_FLOATS)
        self.assertEqual(flags, 0x2420000108999)
        self.assertEqual(ch, ["DAT2 flags 2420400108819 -> 2420000108999 (Flies, Walks, Floats cleared)"])
        again, ch2 = R.set_flies(out, walks=True)
        self.assertEqual(again, out)
        self.assertEqual(ch2, ["DAT2 flags: Flies, Walks, Floats cleared already set"])
        only, _ = R.set_flies(subs)                                           # flies only: Floats kept
        self.assertTrue(struct.unpack_from("<Q", dict(only)[b"DAT2"], R.RACE_FLAGS_AT)[0] & R.RACE_FLOATS)

    def test_set_bounds(self):
        subs = [(b"EDID", z("N")), (b"OBND", struct.pack("<6f", -1, -1, 0, 1, 1, 1))]
        out, ch = R.set_bounds(subs, ((0, 0, 2.5), (4.5, 5, 2.5)))
        self.assertEqual(struct.unpack("<6f", dict(out)[b"OBND"]), (-4.5, -5, 0, 4.5, 5, 5))
        self.assertEqual(len(ch), 1)
        self.assertEqual(R.set_bounds(subs, None), (subs, []))
        with self.assertRaises(ValueError):
            R.set_bounds(subs[:1], ((0, 0, 1), (1, 1, 1)))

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

    def test_build_plugin_multi_extra(self):
        info = {"hedr_version": 0.96, "form_version": 555}
        args = (RACE, SKIN, ADDON, NPC, "Actors\\Critter", "Actors\\S2S\\Chicken", "Chicken", "S2S_Chicken",
                (0, 1, 2, 3))
        extra = [(b"IDLE", b"IDLE" + bytes(20), [(b"EDID", b"S2S_Chicken_Hover\0")], 0x01000900)]
        data, rep = R.build_plugin_multi([R.CreatureRecords(*args)], info, extra=extra)
        self.assertEqual(rep["form_ids"]["S2S_Chicken_Hover"], "01000900")
        self.assertIn(b"S2S_Chicken_Hover", data)
        taken = int(rep["form_ids"]["S2S_Chicken"], 16)
        with self.assertRaises(ValueError):
            R.build_plugin_multi([R.CreatureRecords(*args)], info,
                                 extra=[(b"IDLE", b"IDLE" + bytes(20), [(b"EDID", b"X\0")], taken)])

    def test_set_ranged_slot_and_inventory(self):
        # MantaA lists CreatureRangedMouth1 after FlyerA's slots, each QNAM with its ZNAM; melee False drops ATK*
        race = [(b"EDID", z("R")), (b"ATKD", bytes(48)), (b"ATKE", z("MeleeAttack01")), (b"ATKW", u(0x29EAEC)),
                (b"QNAM", u(0x29EAEC)), (b"ZNAM", z("C_Spine3")), (b"QNAM", u(0x2D01C9)), (b"ZNAM", z("C_Spine3")),
                (b"UNWP", bytes(4))]
        out, ch = R.set_ranged_slot(race, 0x1F680A, melee=False)
        self.assertEqual([s for s, _d in out], [b"EDID", b"QNAM", b"ZNAM", b"QNAM", b"ZNAM", b"QNAM", b"ZNAM", b"UNWP"])
        self.assertEqual(out[5], (b"QNAM", u(0x1F680A)))
        self.assertEqual(out[6], (b"ZNAM", z("C_Spine3")))
        self.assertEqual(ch, ["attacks: 1 removed", "QNAM + 001F680A"])
        on, _c = R.set_ranged_slot(race, 0x1F680A, bone="NPC Head MagicNode [Hmag]")   # a bone of the creature's rig
        self.assertEqual(on[-2], (b"ZNAM", z("NPC Head MagicNode [Hmag]")))
        csgd = struct.pack("<15f", *range(15))
        self.assertEqual(struct.unpack("<15f", R.set_weights(csgd, (0, 0, 10, 0, 0, 0))),
                         (0, 1, 2, 0, 0, 10, 0, 0, 0, 9, 10, 11, 12, 13, 14))
        with self.assertRaises(ValueError):
            R.set_weights(csgd[:20], (0,) * 6)
        again, ch2 = R.set_ranged_slot(out, 0x1F680A)
        self.assertEqual((again, ch2), (out, []))
        kept, _c = R.set_ranged_slot(race, 0x1F680A)
        self.assertIn(b"ATKD", [s for s, _d in kept])
        with self.assertRaises(ValueError):
            R.set_ranged_slot([(b"EDID", z("R"))], 1)
        npc = [(b"EDID", z("N")), (b"PRPS", bytes(8)), (b"AIDT", bytes(20)), (b"CNAM", u(1))]
        out, ch = R.set_inventory(npc, [(0x297F6, 1), (0x297F4, 1)])
        self.assertEqual([s for s, _d in out], [b"EDID", b"PRPS", b"COCT", b"CNTO", b"CNTO", b"AIDT", b"CNAM"])
        self.assertEqual(dict(out)[b"COCT"], u(2))
        self.assertEqual(out[3][1], struct.pack("<Ii", 0x297F6, 1))
        self.assertEqual(ch, ["CNTO + 000297F6 x1", "CNTO + 000297F4 x1"])
        self.assertEqual(R.set_inventory(out, [(0x297F6, 1)])[1], [])
        empty, ch = R.set_inventory(npc, [])                       # nothing to carry: no COCT / CNTO
        self.assertEqual(([s for s, _d in empty if s in (b"COCT", b"CNTO")], ch), ([], []))
        with self.assertRaises(ValueError):
            R.set_inventory(npc[:2], [(1, 1)])

    def test_race_speeds(self):
        # a flyer's own speeds for the template's movement type (FlyerA_Default_MT, run 10 m/s) on its race: an MTYP +
        # SPED pair after RBPC (as LarvaARace's), the forward speeds scaled so the run is Skyrim's cruise (the dragon's
        # Dragon_Flying_MT forward walk 2000 units/s = 28.6 m/s); the movement type itself is not copied
        sped = [0.0] * 63
        sped[0:7] = [0.0, 6.0, 9.9, 10.0, 14.0, 1.0, 1.0]
        sped[7:14] = [0.0, 6.0, 9.9, 0.0, 0.0, 1.0, 1.0]
        flyer = (b"MOVT", HDR, [(b"EDID", z("FlyerA_Default_MT")), (b"MNAM", z("FlyerADefault")),
                                (b"SPED", struct.pack("<63f", *sped)), (b"LNAM", u(0))], 0xE66A5)
        sky_fly = struct.pack("<10f", 0, 0, 0, 0, 2000, 7400, 0, 0, 1.57, 1.57)
        self.assertAlmostEqual(R.skyrim_cruise(sky_fly), 2000 / 70, places=4)
        self.assertIsNone(R.skyrim_cruise(struct.pack("<10f", *[0.0] * 8, 0.8, 0.8)))     # Dragon_Hovering_MT
        self.assertIsNone(R.skyrim_cruise(b""))
        data = bytearray(40)
        struct.pack_into("<I", data, 32, 0x780)                                          # Flies, Walks, NotPushable
        self.assertTrue(R.skyrim_flies(bytes(data)))
        self.assertFalse(R.skyrim_flies(bytes(40)))
        self.assertTrue(R.skyrim_walks(bytes(data)))
        struct.pack_into("<I", data, 32, 0x80)                                           # Flies alone
        self.assertFalse(R.skyrim_walks(bytes(data)))
        self.assertFalse(R.skyrim_walks(b""))
        table, line = R.scaled_speeds(flyer, 2000 / 70)
        f = struct.unpack("<63f", table)
        k = 2000 / 70 / 10
        for got, want in zip(f[:7], (0.0, 6 * k, 9.9 * k, 2000 / 70, 14 * k, 1.0, 1.0)):
            self.assertAlmostEqual(got, want, places=3)
        self.assertEqual(f[7:], tuple(struct.unpack("<56f", struct.pack("<56f", *sped[7:]))))   # the rest kept
        self.assertIn("-> 17.1 / 28.3 / 28.6 / 40.0 m/s", line)
        race = (b"RACE", HDR, RACE[2][:3] + [(b"RBPC", bytes(8)), (b"VNAM", bytes(4)), (b"WKMV", u(0xE66A5)),
                                              (b"FLMV", u(0xE66A5))], RACE[3])
        npc = (b"NPC_", HDR, NPC[2] + [(b"NAM5", b"\xff\0")], NPC[3])
        info = {"hedr_version": 0.96, "form_version": 555}
        sf = (b"CSTY", HDR, [(b"EDID", z("cs_Flyer")), (b"CSFL", struct.pack("<8f", *[0.5] * 8))], 0x295BA3)
        data, rep = R.build_plugin_multi([R.CreatureRecords(
            race, SKIN, ADDON, npc, "a", "b", "Dragon", "S2S_Dragon", (24, 25, 26, 27), movement=[(flyer, 2000 / 70)],
            style=(sf, struct.pack("<8f", *[0.1] * 8), 0x406))], info)
        self.assertEqual(rep["form_ids"]["S2S_Dragon_CombatStyle"], "01000C06")     # with a combat style too
        self.assertIn(line, rep["changes"]["S2S_DragonRace"])
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "S2SCreatures.esm")
            open(p, "wb").write(data)
            recs = {r[0]: r for r in sfplugin.records(p, [b"RACE", b"MOVT"])}
        self.assertNotIn(b"MOVT", recs)
        subs = recs[b"RACE"][2]
        sigs = [s for s, _d in subs]
        at = sigs.index(b"MTYP")
        self.assertEqual(sigs[at - 1:at + 3], [b"RBPC", b"MTYP", b"SPED", b"VNAM"])
        self.assertEqual((bytes(subs[at][1]), bytes(subs[at + 1][1])), (u(0xE66A5), table))
        self.assertEqual((dict(subs)[b"WKMV"], dict(subs)[b"FLMV"]), (u(0xE66A5), u(0xE66A5)))   # unchanged
        # a race that has a pair for the type: replaced, not doubled
        again, _ch = R.set_speeds(subs, [(0xE66A5, bytes(252), "x")])
        self.assertEqual([s for s, _d in again].count(b"MTYP"), 1)
        self.assertEqual(bytes(dict(again)[b"SPED"]), bytes(252))

    def test_combat_style(self):
        # a flyer without a combat style (as every FlyerA NPC): its own CSTY, Starfield's with Skyrim's CSFL, and ZNAM
        # right before NAM5
        sf = (b"CSTY", HDR, [(b"EDID", z("cs_Flyer")), (b"CSGD", bytes(60)),
                             (b"CSFL", struct.pack("<8f", 0.5, 1, 0.5, 0.5, 0.5, 0.5, 0.5, 0.75)), (b"UNAM", bytes(68))],
              0x295BA3)
        sky = struct.pack("<8f", 0.52, 0.36, 0, 0.42, 0, 0.5, 0.5, 0.75)
        npc = (b"NPC_", HDR, NPC[2] + [(b"DNAM", bytes(8)), (b"NAM5", b"\xff\0"), (b"NAM6", bytes(4))], NPC[3])
        info = {"hedr_version": 0.96, "form_version": 555}
        args = (RACE, SKIN, ADDON, npc, "a", "b", "Dragon", "S2S_Dragon", (24, 25, 26, 27))
        data, rep = R.build_plugin_multi([R.CreatureRecords(*args, style=(sf, sky, 0x406))], info)
        self.assertEqual(rep["form_ids"]["S2S_Dragon_CombatStyle"], "01000C06")
        self.assertIn("ZNAM - -> 01000C06", rep["changes"]["S2S_Dragon"])
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "S2SCreatures.esm")
            open(p, "wb").write(data)
            recs = {r[0]: r for r in sfplugin.records(p, [b"NPC_", b"CSTY"])}
        style = recs[b"CSTY"]
        self.assertEqual((sfplugin.edid(style[2]), style[3]), ("S2S_Dragon_CombatStyle", 0x01000C06))
        self.assertEqual([s for s, _d in style[2]], [s for s, _d in sf[2]])
        # Skyrim's flight section, the hover time in seconds: 0.42 = 9.5 s there, under Starfield's 10 s, so 0
        want = sky[:12] + struct.pack("<f", 0.0) + sky[16:]
        self.assertEqual(dict(style[2])[b"CSFL"], want)
        self.assertAlmostEqual(R.hover_time(1.0), 5 / 110)               # 15 s
        self.assertEqual(R.hover_time(0.0), 0.0)
        sigs = [s for s, _d in recs[b"NPC_"][2]]
        # with a ranged attack: the style takes the ranged style's CSRA / CSLR, the NPC its weapon, the race its slot
        sf2 = (sf[0], sf[1], sf[2] + [(b"CSRA", struct.pack("<6f", 0.75, 0.2, 1, 1, 1, 0.01))], sf[3])
        race = (b"RACE", HDR, RACE[2] + [(b"QNAM", u(0x29EAEC)), (b"ZNAM", z("C_Spine3"))], RACE[3])
        npc2 = (b"NPC_", HDR, npc[2][:1] + [(b"AIDT", bytes(20))] + npc[2][1:], npc[3])
        ranged = {"slot": 0x1F680A, "items": [(0x297F6, 1)], "melee": True,
                  "style": {b"CSRA": struct.pack("<6f", 0.8, 0.2, 1, 1, 1, 1.0)}, "weights": (0, 0, 10, 0, 0, 0)}
        data2, rep2 = R.build_plugin_multi([R.CreatureRecords(race, SKIN, ADDON, npc2, "a", "b", "Dragon", "S2S_Dragon",
                                                              (24, 25, 26, 27), style=(sf2, sky, 0x406), ranged=ranged)],
                                           info)
        self.assertIn("QNAM + 001F680A", rep2["changes"]["S2S_DragonRace"])
        self.assertIn("CNTO + 000297F6 x1", rep2["changes"]["S2S_Dragon"])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "S2SCreatures.esm")
            open(p, "wb").write(data2)
            st = next(r for r in sfplugin.records(p, [b"CSTY"]))
        self.assertEqual(dict(st[2])[b"CSRA"], ranged["style"][b"CSRA"])
        if b"CSGD" in dict(st[2]):
            self.assertEqual(struct.unpack_from("<6f", dict(st[2])[b"CSGD"], 12), (0, 0, 10, 0, 0, 0))
        self.assertEqual(dict(st[2])[b"CSFL"], want)
        self.assertEqual(sigs[-4:], [b"DNAM", b"ZNAM", b"NAM5", b"NAM6"])
        self.assertEqual(dict(recs[b"NPC_"][2])[b"ZNAM"], u(0x01000C06))
        # without one: the same four records as ever, no CSTY
        _d, plain = R.build_plugin_multi([R.CreatureRecords(*args)], info)
        self.assertEqual(len(plain["form_ids"]), 4)
        self.assertFalse(any(c.startswith("ZNAM") for c in plain["changes"]["S2S_Dragon"]))
        # an existing ZNAM is replaced in place; Skyrim's 28-byte CSFL keeps the template's last float
        out, ch = R.set_combat_style([(b"EDID", z("x")), (b"ZNAM", u(5)), (b"NAM5", b"\0\0")], 7)
        self.assertEqual((out[1], ch), ((b"ZNAM", u(7)), ["ZNAM 00000005 -> 00000007"]))
        short = dict(R.combat_style(sf, sky[:28], "S", 1)[2])[b"CSFL"]
        self.assertEqual(short, want[:28] + struct.pack("<f", 0.75))
        with self.assertRaisesRegex(ValueError, "neither ZNAM nor NAM5"):
            R.set_combat_style(NPC[2], 7)
        with self.assertRaisesRegex(ValueError, "not 28 or 32"):
            R.combat_style(sf, bytes(16), "S", 1)
        with self.assertRaisesRegex(ValueError, "is taken"):
            R.build_plugin_multi([R.CreatureRecords(*args, style=(sf, sky, 25))], info)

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

    def test_wild(self):
        # the borrowed trilobite (its own sandbox package, no combat packages) and the Bat's audio template (keywords,
        # no packages at all) become wild animals; every field where Starfield.esm's own NPCs have it
        tri = [(b"EDID", z("T")), (b"RNAM", u(1)), (b"ATKR", u(1)), (b"PRPS", bytes(8)),
               (b"AIDT", bytes.fromhex("00003203000100")), (b"PKID", u(0x89605)), (b"STOP", b""), (b"CNAM", u(5)),
               (b"NAM5", b"\xff\0"), (b"DPLT", u(0x26F68A)), (b"EDCT", b"\0")]
        wild = {"combat": 0x102ED, "default": 0x26F68A, "class": 0x1CD, "keyword": 0x258350, "style": None,
                "reaction": bytes(160)}
        out, ch = R.set_wild(tri, wild)
        self.assertEqual([s.decode() for s, _d in out], ["EDID", "RNAM", "ATKR", "ECOR", "PRPS", "AIDT", "RDSA", "KSIZ",
                                                         "KWDA", "STOP", "CNAM", "NAM5", "DPLT", "EDCT"])
        got = dict(out)
        self.assertEqual(got[b"AIDT"], bytes.fromhex("00003203000101"))          # the reaction flag goes with RDSA
        self.assertEqual((got[b"RDSA"], got[b"ECOR"], got[b"CNAM"]), (bytes(160), u(0x102ED), u(0x1CD)))
        self.assertEqual((got[b"KSIZ"], got[b"KWDA"]), (u(1), u(0x258350)))
        self.assertIn("PKID: 1 removed", ch)
        self.assertFalse(any(c.startswith("DPLT") for c in ch))                  # it had that one already
        self.assertEqual(R.set_wild(out, wild), (out, ["RDSA 2 reaction radii, AIDT[6] 1"]))     # twice: the same
        bat = [(b"EDID", z("B")), (b"PRPS", bytes(8)), (b"AIDT", bytes.fromhex("00023203000101")), (b"RDSA", bytes(80)),
               (b"KSIZ", u(2)), (b"KWDA", u(7) + u(8)), (b"CNAM", u(5)), (b"NAM5", b"\xff\0"), (b"EDCT", b"\0")]
        out, _ch = R.set_wild(bat, dict(wild, reaction=None, style=0xA576C))
        self.assertEqual([s.decode() for s, _d in out], ["EDID", "ECOR", "PRPS", "AIDT", "KSIZ", "KWDA", "CNAM", "ZNAM",
                                                         "NAM5", "DPLT", "EDCT"])
        self.assertEqual(dict(out)[b"KWDA"], u(7) + u(8) + u(0x258350))
        self.assertEqual((dict(out)[b"AIDT"][6], dict(out)[b"ZNAM"]), (0, u(0xA576C)))
        with self.assertRaisesRegex(ValueError, "no place for ECOR / DPLT"):
            R.set_wild([s for s in tri if s[0] not in (b"PRPS", b"EDCT")], wild)


if __name__ == "__main__":
    unittest.main()
