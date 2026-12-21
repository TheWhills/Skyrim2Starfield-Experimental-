"""creature_melee: a creature's Skyrim attacks as Starfield race attack data (synthetic records)."""
import os
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src"), os.path.join(ROOT, "scripts", "npc")]

from fo4sf import creature_melee as M, creature_race as R  # noqa: E402


def z(s):
    return s.encode() + b"\0"


def atkd(*f):
    """Skyrim's 44 bytes: 11 values, ints where Skyrim keeps FormIDs / flags (2, 3, 7)."""
    vals = list(f) + [0.0] * (11 - len(f))
    return b"".join(struct.pack("<I", int(v)) if i in (2, 3, 7) else struct.pack("<f", v) for i, v in enumerate(vals))


# Skyrim's DragonRace (Skyrim.esm 00012E82): bite straight ahead, wing at -90 degrees
SKY_RACE = [(b"EDID", z("DragonRace")), (b"ATKD", atkd(1.5, 1.0, 0, 0, 0.0, 25.0, 1.5, 0, 0, 0, 1.0)),
            (b"ATKE", z("attackStartBite")), (b"ATKD", atkd(1.0, 1.0, 0x1234, 4, -90.0, 35.0, 0.75, 0x99, 0, 1, 1.0)),
            (b"ATKE", z("attackStartWingLeft")), (b"NAM1", b"")]


class CreatureMeleeTests(unittest.TestCase):
    def test_event_names_keep_what_the_picker_keeps(self):
        self.assertEqual(M.starfield_event("attackStartBite"), "MeleeAttackStartBite")
        self.assertEqual(M.starfield_event("MeleeAttack_Head01"), "MeleeAttack_Head01")      # vanilla names stay
        self.assertEqual(M.starfield_event("syncAttackKill"), "syncAttackKill")
        self.assertTrue(all(M.starfield_event(n).lower().startswith(M.PREFIXES)
                            for n in ("attackStartTail", "bashStart", "x")))

    def test_skyrim_attacks_to_race_subs(self):
        attacks = M.skyrim_attacks(SKY_RACE)
        self.assertEqual([e for _a, e in attacks], ["attackStartBite", "attackStartWingLeft"])
        self.assertEqual(M.event_names(attacks), {"attackStartBite": "MeleeAttackStartBite",
                                                  "attackStartWingLeft": "MeleeAttackStartWingLeft"})
        subs, ch = M.attack_subs(attacks, 0x29EAEC)
        self.assertEqual([s for s, _d in subs], [b"ATKD", b"ATKE", b"ATKW"] * 2)
        bite, wing = struct.unpack("<12f", subs[0][1]), struct.unpack("<12f", subs[3][1])
        self.assertEqual([round(x, 3) for x in bite], [1.5, 1.0, 0, 0, 0, 25.0, 1.5, 0, 0, 0, 1.0, 0])
        self.assertEqual((wing[4], wing[5]), (-90.0, 35.0))           # Skyrim's attack / strike angle stay in place
        self.assertEqual(struct.unpack("<12I", subs[3][1])[2:4] + struct.unpack("<12I", subs[3][1])[7:8],
                         (0, 0, 0))                                   # Skyrim FormIDs and flags cleared
        self.assertEqual(subs[1][1], z("MeleeAttackStartBite"))
        self.assertEqual(subs[2][1], struct.pack("<I", 0x29EAEC))
        self.assertIn("cleared spell, flags, attack type", ch[1])
        self.assertNotIn("cleared", ch[0])
        with self.assertRaises(ValueError):
            M.attack_subs([(b"\0" * 48, "x")], 1)

    def test_set_attacks_replaces_or_inserts_before_nam1(self):
        new, _c = M.attack_subs(M.skyrim_attacks(SKY_RACE), 7)
        tmpl = [(b"EDID", z("R")), (b"UNAM", b""), (b"ATKD", b"\0" * 48), (b"ATKE", z("MeleeAttack01")),
                (b"ATKW", b"\0" * 4), (b"NAM1", b""), (b"MNAM", b"")]
        out, ch = M.set_attacks(tmpl, new)
        self.assertEqual([s for s, _d in out], [b"EDID", b"UNAM"] + [b"ATKD", b"ATKE", b"ATKW"] * 2 + [b"NAM1", b"MNAM"])
        self.assertEqual(ch, ["attacks: 1 -> 2 (Skyrim's)"])
        stripped = [x for x in tmpl if x[0] not in M.ATTACK_SIGS]           # the ranged spec dropped them before
        out2, _c = M.set_attacks(stripped, new)
        self.assertEqual(out2, out)
        with self.assertRaises(ValueError):
            M.set_attacks([(b"EDID", z("R"))], new)

    def test_as_starfield_ships_attacks(self):
        """No stamina cost; Skyrim's power (4) and turning (0x10) flags stay, its left-hand flag (8) goes."""
        def atkd(flags):
            return struct.pack("<ff2I4f3f", 1.5, 0.5, 0xB877E, flags, 90.0, 60.0, 0.0, 0.0, 0.0, 1.75, 1.0)
        attacks = [(atkd(0x4 | 0x8), "attackStart_Power"), (atkd(0x10), "attackStart_Right"), (atkd(0x8), "attackStart_Left")]
        flags, stamina = (lambda subs, i, f: [struct.unpack_from("<" + f, d, 4 * i)[0] for s, d in subs if s == b"ATKD"]), 10
        new, _c = M.attack_subs(attacks, 7, as_shipped=True)
        self.assertEqual((flags(new, 3, "I"), flags(new, stamina, "f")), ([4, 0x10, 0], [0.0] * 3))
        self.assertEqual(flags(new, 9, "f"), [1.75] * 3)                                      # Skyrim's recovery stays
        old, _c = M.attack_subs(attacks, 7)                                                    # the dragon's, as before
        self.assertEqual((flags(old, 3, "I"), flags(old, stamina, "f")), ([0] * 3, [1.0] * 3))

    def test_item_slot(self):
        self.assertEqual(M.item_slot([(b"EDID", z("W")), (b"ETYP", struct.pack("<I", 0x29EAEC))]), 0x29EAEC)
        with self.assertRaises(ValueError):
            M.item_slot([(b"EDID", z("W"))])

    def test_race_keeps_skyrim_attacks_when_ranged_drops_melee(self):
        """The dragon's breath spec has melee False (no template attacks in flight); Skyrim's are written anyway."""
        new, _c = M.attack_subs(M.skyrim_attacks(SKY_RACE), 7)
        race = [(b"EDID", z("R")), (b"ATKD", b"\0" * 48), (b"ATKE", z("MeleeAttack01")), (b"NAM1", b""),
                (b"QNAM", struct.pack("<I", 1)), (b"ZNAM", z("b"))]
        out, _c = M.set_attacks(race, new)
        kept, ch = R.set_ranged_slot(out, 0x1F680A, melee=True)
        self.assertEqual(sum(1 for s, _d in kept if s == b"ATKE"), 2)
        self.assertFalse(any("removed" in c for c in ch))


class MeleeEventInfoTests(unittest.TestCase):
    def test_melee_clips_become_event_records(self):
        import creature_tables as CT
        from fo4sf import animeventinfo as AEI
        fly = "AnimTextData\\Tables\\Graphs\\Creature_Flying.agx"
        p = SimpleNamespace(name="dragon", plugin_folder="Actors\\S2S\\Dragon")
        reps = {"dragon": {"melee_clips": {"graph": fly, "clips": {"MeleeAttackStartBite": "CLIP_Bite"}}}}
        index = {}
        with tempfile.TemporaryDirectory() as out:
            CT.write_event_info([p], reps, index.get, index, out)
            d = os.path.join(out, *AEI.DIR.strip("/").split("/"))
            files = os.listdir(d)
            self.assertEqual(len(files), 1)
            with open(os.path.join(d, files[0]), "rb") as fh:
                t = AEI.parse(fh.read())
        self.assertEqual(t.graph, fly)
        self.assertEqual([r.event for r in t.records], ["MeleeAttackStartBite"])
        self.assertEqual(reps["dragon"]["event_info"][0]["added"], {"MeleeAttackStartBite": "CLIP_Bite"})

    def test_attack_clips_join_the_graphs_clip_names(self):
        """The clip lookup needs the name in the graph's ClipGeneratorData (run 87): ours added with the tail of the
        shipped table's melee entries (AttackEnd), the shipped entries kept byte for byte."""
        import creature_tables as CT
        from fo4sf import clipgendata as CG
        fly = "AnimTextData\\Tables\\Graphs\\Creature_Flying.agx"
        melee_tail = CG.PLAIN_TAIL[:14] + struct.pack("<I", 1) + bytes([10]) + b"AttackEnd\0" + bytes(4) + b"\x01"
        shipped = CG.to_bytes(CG.Table(fly, [("CastSelf", "CastSelf", CG.PLAIN_TAIL),
                                             ("MeleeAttack_Head01", "MeleeAttack_Head01", melee_tail)]))
        self.assertEqual(CG.to_bytes(CG.parse(shipped)), shipped)           # entries with events read whole
        key = f"{CG.DIR}1848208465.txt"
        index = {key: shipped}
        p = SimpleNamespace(name="dragon", plugin_folder="Actors\\S2S\\Dragon")
        reps = {"dragon": {"melee_clips": {"graph": fly, "clips": {"MeleeAttackStartBite": "CLIP_Bite",
                                                                    "MeleeAttackStartBiteLeft": "CLIP_Bite"}}}}
        with tempfile.TemporaryDirectory() as out:
            CT.write_event_info([p], reps, index.get, index, out)
            with open(os.path.join(out, *key.split("/")), "rb") as fh:
                t = CG.parse(fh.read())
        self.assertEqual([c[0] for c in t.clips], ["CastSelf", "MeleeAttack_Head01", "CLIP_Bite"])
        self.assertEqual(t.clips[2], ("CLIP_Bite", "CLIP_Bite", melee_tail))
        self.assertEqual(reps["dragon"]["attack_clip_names"]["added"], ["CLIP_Bite"])
        with self.assertRaises(ValueError):
            CG.parse(shipped[:-1])


class GraphSideTests(unittest.TestCase):
    AFX = (b'<?xml version="1.0"?><descriptor><tag>T</tag><filename>T.af</filename><events><event><frame>90</frame>'
           b'<name>endGroundAttack</name><payload></payload></event></events></descriptor>')

    def test_rename_behavior_events(self):
        import creature_build as B
        b = {"events": ["attackStartBite", "shoutStart", "AttackStartTail"]}
        B.rename_behavior_events(b, {"attackstartbite": "MeleeAttackStartBite", "attackStartTail": "MeleeTail"})
        self.assertEqual(b["events"], ["MeleeAttackStartBite", "shoutStart", "MeleeTail"])
        B.rename_behavior_events(b, None)
        self.assertEqual(b["events"][1], "shoutStart")

    def test_hit_markers_added_where_the_descriptor_lacks_them(self):
        import creature_build as B
        from fo4sf import agx
        ev = [{"time": 43 / 30, "text": "preHitFrame"}, {"time": 47 / 30, "text": "HitFrame"},
              {"time": 90 / 30, "text": "endGroundAttack"}, {"time": 1.0, "text": "SoundPlay.X"}]
        out = B.graph_clip_events_into(self.AFX, ev, {"endgroundattack": "endGroundAttack"}, 91)
        names = [(f, n) for f, n, _p in agx.read_descriptor(out)["events"]]
        self.assertEqual(sorted(names), [(43, "PreHitFrame"), (47, "HitFrame"), (90, "endGroundAttack"),
                                         (90, "endGroundAttack")])     # the graph event as before: added by name
        again = B.graph_clip_events_into(out, ev[:2], {}, 91)          # present already: not doubled
        self.assertEqual(sum(1 for _f, n, _p in agx.read_descriptor(again)["events"] if n == "HitFrame"), 1)


if __name__ == "__main__":
    unittest.main()
