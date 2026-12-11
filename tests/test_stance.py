"""Stances: scripts/armor/stance_plugin.py (S2SStances.esm from a synthetic Starfield.esm), stance_pack.plan on
synthetic folders, and sfplugin's XXXX fields (no game files)."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
from fo4sf import fo4land, sfplugin, subgraph  # noqa: E402
import stance_plugin as SP  # noqa: E402

try:
    import stance_pack as PK  # noqa: E402  (imports numpy through hkx_to_af)
except ImportError:                                   # pragma: no cover
    PK = None

PLAYER, MELEE1H, GUN = 0x000A0010, 0x000A0011, 0x000A0012
z_ = sfplugin.zs


def entry(actor, target, graph, paths):
    return subgraph.build({"actor_keywords": actor, "target_keywords": target, "graph": graph, "paths": paths})


def starfield_esm(path, big=False):
    hdr = lambda t: struct.pack("<4sIII", t, 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)  # noqa: E731
    race = [(b"EDID", b"HumanRace\0"), (b"NAM6", b"Human_Root.agx\0")]
    if big:
        race.append((b"BIGD", bytes(70000)))           # a field over 64 KiB (XXXX)
    race += entry([PLAYER], [MELEE1H], "AnimTextData\\Tables\\Graphs\\Player_Melee.agx",
                  ["actors\\human\\animations\\melee\\onehanded\\player\\sword", "actors\\human\\animations\\melee\\onehanded\\player"])
    race += entry([PLAYER], [MELEE1H], "AnimTextData\\Tables\\Graphs\\1stPerson_Melee.agx",
                  ["actors\\human\\_1stperson\\animations\\melee\\onehanded"])
    race += entry([PLAYER], [GUN], "AnimTextData\\Tables\\Graphs\\Gun.agx", ["actors\\human\\animations\\gun\\common"])
    race.append((b"DNAM", b"actors\\human\\animations\\common\0"))
    recs = [(b"KYWD", hdr(b"KYWD"), [(b"EDID", b"ActorTypeHuman\0"), (b"FULL", struct.pack("<I", 5))], 0x000A0001),
            (b"RACE", hdr(b"RACE"), race, 0x00003CDB)]
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}, masters=()))


class StancePluginTests(unittest.TestCase):
    def test_keywords_and_race_entries(self):
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            starfield_esm(esm, big=True)
            data, rep = SP.build(esm, furniture_sets=())
            out = os.path.join(d, SP.PLUGIN)
            with open(out, "wb") as fh:
                fh.write(data)
            kw = {sfplugin.edid(s): fid for _t, _h, s, fid in sfplugin.records(out, [b"KYWD"])}
            self.assertEqual(sorted(kw), ["S2S_StanceHigh", "S2S_StanceLow", "S2S_StanceMid"])
            self.assertTrue(all(fid >> 24 == 1 for fid in kw.values()))          # new records of this plugin
            race = sfplugin.records(out, [b"RACE"])[0]
            self.assertEqual(race[3], 0x00003CDB)                               # an override of the game's race
            subs = race[2]
            self.assertEqual(len(dict(subs)[b"BIGD"]), 70000)                  # the big field survives (XXXX)
            ents = subgraph.parse(subs)
            self.assertEqual(rep["melee_entries"], 1)                          # third person only by default
            self.assertEqual(len(ents), 3 + 3)
            for e, stance in zip(ents[:3], SP.STANCES):                         # copies come first
                self.assertEqual(e["actor_keywords"], [PLAYER, kw[SP.keyword_edid(stance)]])
                self.assertEqual(e["paths"][0], SP.stance_folder(stance))
                self.assertEqual(e["paths"][1:], ents[3]["paths"])
                self.assertEqual(e["target_keywords"], [MELEE1H])
            self.assertEqual([e["actor_keywords"] for e in ents[3:]], [[PLAYER]] * 3)   # originals unchanged
            self.assertEqual(dict(subs)[b"DNAM"], b"actors\\human\\animations\\common\0")
            data1, rep1 = SP.build(esm, first_person=True)
            self.assertEqual(rep1["added_entries"], 6)

    def test_race_labels_written_as_text(self):
        # 2026-12-07: the HumanRace override copied the esm's string ids (looks-menu rows read "Z", "I%I")
        I = lambda v: struct.pack("<I", v)  # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            starfield_esm(esm)
            recs = sfplugin.records(esm, [b"KYWD", b"RACE"])
            race = next(r for r in recs if r[0] == b"RACE")
            labels = [(b"FULL", I(11)), (b"FMRN", I(12)), (b"FDSL", I(13)), (b"FDSL", I(99)), (b"MPPN", I(0))]
            recs = [r if r[0] != b"RACE" else (r[0], r[1], [r[2][0]] + labels + list(r[2][1:]), r[3]) for r in recs]
            with open(esm, "wb") as fh:
                fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}, masters=()))
            tables = {"strings": {11: "Human", 12: "Eye Color", 13: "Nose"}}
            data, _rep = SP.build(esm, furniture_sets=(), strings=tables)
            out = os.path.join(d, SP.PLUGIN)
            with open(out, "wb") as fh:
                fh.write(data)
            subs = [(s, bytes(v)) for s, v in sfplugin.records(out, [b"RACE"])[0][2]]
            got = [(s, v) for s, v in subs if s in (b"FULL", b"FMRN", b"FDSL", b"MPPN")]
            self.assertEqual(got, [(b"FULL", z_("Human")), (b"FMRN", z_("Eye Color")), (b"FDSL", z_("Nose")),
                                   (b"FDSL", z_("")), (b"MPPN", I(0))])
            self.assertTrue(subgraph.parse(subs))                              # the animation entries still parse
            _data, _rep = SP.build(esm, furniture_sets=())                     # no tables: ids kept (old behaviour)

    def test_dual_stance_keeps_the_three_stance_ids(self):
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            starfield_esm(esm, big=True)
            _data, rep3 = SP.build(esm)
            _data, rep4 = SP.build(esm, stances=SP.STANCES_DUAL)
            self.assertEqual(SP.STANCES_DUAL[-1], "Dual")
            for k, v in rep3["keywords"].items():                              # saves keep their keywords
                self.assertEqual(rep4["keywords"][k], v)
            self.assertIn("S2S_StanceDual", rep4["keywords"])
            self.assertEqual(rep4["folders"]["Dual"], "actors\\human\\animations\\melee\\s2s_stances\\dual")
            self.assertEqual(rep4["added_entries"], 4)

    def test_no_melee_entries(self):
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            hdr = struct.pack("<4sIII", b"RACE", 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)
            kh = struct.pack("<4sIII", b"KYWD", 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)
            with open(esm, "wb") as fh:
                fh.write(sfplugin.build([(b"KYWD", kh, [(b"EDID", b"K\0")], 1),
                                         (b"RACE", hdr, [(b"EDID", b"HumanRace\0")], 2)],
                                        {"hedr_version": 0.96, "form_version": 555}, masters=()))
            with self.assertRaises(SystemExit):
                SP.build(esm)

    def test_entry_race_field_kept(self):
        subs = [(b"SADD", struct.pack("<I", 0x3CDB))] + entry([PLAYER], [MELEE1H], "G.agx", ["actors\\human\\animations\\melee"])
        e = subgraph.parse(subs)
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]["race"], 0x3CDB)
        self.assertEqual(subgraph.build(e[0])[0], (b"SADD", struct.pack("<I", 0x3CDB)))
        out, _rep = SP.race_with_stances(subs, {"High": 0x01000800})
        copies = subgraph.parse(out)
        self.assertEqual([c["race"] for c in copies], [0x3CDB, 0x3CDB])

    def test_xxxx_round_trip(self):
        raw = sfplugin.subrecord_bytes(b"BIGD", b"x" * 70000) + sfplugin.subrecord_bytes(b"EDID", b"A\0")
        self.assertEqual(list(fo4land.iter_subrecords(raw)), [(b"BIGD", b"x" * 70000), (b"EDID", b"A\0")])


TABLE = ("Role\tPerspective\tActor Keyword(s)\tTarget Keyword(s)\tBehavior Path\tAnimation Path(s)\n"
         "MT\t3rd\t\t\tAnimTextData\\Tables\\Graphs\\NPC_MT_Wrapping.agx\tactors\\human\\animations\\melee\\unarmed\n"
         "Weapon\t3rd\tAnimArchetypePlayer\tAnimOneHanded, AnimSword\tAnimTextData\\Tables\\Graphs\\Player_Melee.agx\t"
         "actors\\human\\animations\\melee\\onehanded\\player\\sword, actors\\human\\animations\\melee\\onehanded\\player\r\n"
         "Weapon\t3rd\tAnimArchetypePlayer, Female\tAnimOneHanded\tAnimTextData\\Tables\\Graphs\\Player_Melee.agx\t"
         "actors\\human\\animations\\melee\\onehanded\\player\\female\n"
         "Weapon\t1st\tAnimArchetypePlayer\tAnimOneHanded\tAnimTextData\\Tables\\Graphs\\1stPerson_Melee.agx\tx\n"
         "Weapon\t3rd\t\tAnimOneHanded, AnimSword\tAnimTextData\\Tables\\Graphs\\NPC_Melee.agx\ty\n"
         "Weapon\t3rd\tAnimArchetypePlayer\tAnimGripRifle\tAnimTextData\\Tables\\Graphs\\Player_Gun.agx\tz\n")


class StanceTableTests(unittest.TestCase):
    """The player's weapon sets live in the game's generated HumanRace table, not the esm (owner's archives)."""

    def test_parse_and_pick_player_one_handed_rows(self):
        rows = SP.parse_table(TABLE)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[1]["target"], ["AnimOneHanded", "AnimSword"])
        self.assertEqual(rows[1]["paths"][-1], "actors\\human\\animations\\melee\\onehanded\\player")   # \r stripped
        picked = SP.player_weapon_rows(rows)
        self.assertEqual([r["actor"] for r in picked], [["AnimArchetypePlayer"], ["AnimArchetypePlayer", "Female"]])

    def test_entries_from_table_rows(self):
        ids = {"animarchetypeplayer": PLAYER, "animonehanded": MELEE1H, "animsword": 0x000A0020}
        subs = [(b"EDID", b"HumanRace\0")] + entry([PLAYER], [GUN], "Gun.agx", ["gun"])
        rows = SP.player_weapon_rows(SP.parse_table(TABLE))
        out, rep = SP.race_with_stances(subs, {"High": 0x01000800, "Low": 0x01000802}, table_rows=rows,
                                        keyword_ids=ids)
        self.assertEqual(rep["source"], "generated table weapon rows")
        self.assertEqual((rep["melee_entries"], rep["added_entries"]), (1, 3))   # the Female row: keyword unknown here
        self.assertEqual(rep["neutral_entries"], 1)
        self.assertEqual(rep["unresolved_keywords"], ["Female"])
        ents = subgraph.parse(out)
        high = ents[0]
        self.assertEqual(high["actor_keywords"], [PLAYER, 0x01000800])
        self.assertEqual(high["target_keywords"], [MELEE1H, 0x000A0020])
        self.assertEqual(high["graph"], "AnimTextData\\Tables\\Graphs\\Player_Melee.agx")
        self.assertEqual(high["paths"], [SP.stance_folder("High"), SP.common_folder(),
                                         "actors\\human\\animations\\melee\\onehanded\\player\\sword",
                                         "actors\\human\\animations\\melee\\onehanded\\player"])
        self.assertEqual(high["flags"], "01 00 00 00")                          # role Weapon, third person
        self.assertEqual(ents[1]["actor_keywords"], [PLAYER, 0x01000802])
        neutral = ents[2]                                                     # shared folder first, no stance keyword
        self.assertEqual(neutral["actor_keywords"], [PLAYER])
        self.assertEqual(neutral["paths"][0], "actors\\human\\animations\\melee\\s2s_stances\\common")
        self.assertEqual(neutral["paths"][1:], high["paths"][2:])
        self.assertEqual(ents[3]["graph"], "Gun.agx")                           # the race's own entry kept, after
        out2, rep2 = SP.race_with_stances(subs, {"High": 0x01000800}, table_rows=rows, keyword_ids=ids, common=False)
        self.assertEqual((rep2["added_entries"], rep2["neutral_entries"]), (1, 0))
        self.assertEqual(subgraph.parse(out2)[0]["paths"][0:2], [SP.stance_folder("High"),
                                                                 "actors\\human\\animations\\melee\\onehanded\\player\\sword"])

    def test_weapon_type_entries_come_first(self):
        """A converted greatsword keeps AnimSword and carries S2S_AnimGreatsword: its entries (one keyword more on the
        weapon side) put the type folder first, per stance its stance folder before that (owner 2026-11-09)."""
        ids = {"animarchetypeplayer": PLAYER, "animonehanded": MELEE1H, "animsword": 0x000A0020}
        subs = [(b"EDID", b"HumanRace\0")] + entry([PLAYER], [GUN], "Gun.agx", ["gun"])
        rows = SP.player_weapon_rows(SP.parse_table(TABLE))
        gs, axe = 0x0100080B, 0x01000809
        out, rep = SP.race_with_stances(subs, {"High": 0x01000800}, table_rows=rows, keyword_ids=ids,
                                        types={"Greatsword": gs, "WarAxe": axe})
        ents = subgraph.parse(out)
        self.assertEqual(rep["type_entries"], 4)                    # 2 types x (1 stance + neutral), one row
        self.assertEqual(rep["added_entries"], 4 + 1 + 1)
        e = ents[0]
        self.assertEqual(e["actor_keywords"], [PLAYER, 0x01000800])
        self.assertEqual(e["target_keywords"], [MELEE1H, 0x000A0020, gs])
        self.assertEqual(e["paths"][:3], [SP.type_folder("Greatsword", "High"), SP.type_folder("Greatsword"),
                                          SP.common_folder()])
        self.assertEqual(e["paths"][3:], rows[0]["paths"])           # then the vanilla sword folders
        self.assertEqual(ents[1]["target_keywords"][-1], axe)
        neutral_gs = ents[2]
        self.assertEqual((neutral_gs["actor_keywords"], neutral_gs["target_keywords"][-1]), ([PLAYER], gs))
        self.assertEqual(neutral_gs["paths"][0], "actors\\human\\animations\\melee\\s2s_types\\greatsword")
        self.assertEqual(ents[4]["paths"][0], SP.stance_folder("High"))     # the sword stances after the types
        self.assertEqual(ents[-1]["graph"], "Gun.agx")

    def test_build_writes_type_keywords_after_the_stances(self):
        table = TABLE.replace("AnimArchetypePlayer, Female", "AnimArchetypePlayer")
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            starfield_esm(esm)
            with open(esm, "rb") as fh:
                raw = fh.read()
            hdr = lambda t: struct.pack("<4sIII", t, 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)  # noqa: E731
            recs = sfplugin.records(esm, [b"KYWD", b"RACE"])
            recs += [(b"KYWD", hdr(b"KYWD"), [(b"EDID", z_(n))], fid) for n, fid in
                     (("AnimArchetypePlayer", PLAYER), ("AnimOneHanded", MELEE1H), ("AnimSword", 0x000A0020))]
            with open(esm, "wb") as fh:
                fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}, masters=()))
            self.assertTrue(raw)
            data, rep = SP.build(esm, stances=SP.STANCES_DUAL, table_text=table)
            data2, rep2 = SP.build(esm, stances=SP.STANCES, table_text=table)
            out = os.path.join(d, SP.PLUGIN)
            with open(out, "wb") as fh:
                fh.write(data)
            kw = {sfplugin.edid(s): fid for _t, _h, s, fid in sfplugin.records(out, [b"KYWD"])}
            race = next(s for _t, _h, s, _f in sfplugin.records(out, [b"RACE"]))
            _d, rep3 = SP.build(esm, table_text=table, weapon_types=())
        self.assertEqual(kw["S2S_AnimGreatsword"], sfplugin.new_form_id(SP.TYPE_INDEX + 3))
        self.assertEqual(kw["S2S_StanceHigh"], sfplugin.new_form_id(0))
        self.assertEqual(rep["type_keywords"], rep2["type_keywords"])     # the same ids with or without Dual
        self.assertEqual(len(rep["type_keywords"]), len(SP.WEAPON_TYPES))
        # 2 player rows x 6 types x (4 stances + neutral)
        self.assertEqual(rep["type_entries"], 2 * 6 * 5)
        self.assertEqual((rep3["type_keywords"], rep3["type_entries"]), ({}, 0))
        # the table's 1st-person AnimOneHanded row gets a Dual entry; without Dual none
        self.assertEqual(rep["first_person_stances"]["Dual"]["entries"], 1)
        self.assertEqual(rep2["first_person_stances"], {})
        fp = [e for e in subgraph.parse(race) if e["paths"][:1] == [SP.stance_folder("Dual", first_person=True)]]
        self.assertEqual(len(fp), 1)
        self.assertEqual(fp[0]["actor_keywords"], [PLAYER, sfplugin.new_form_id(3)])

    def test_first_person_dual_entries(self):
        table = TABLE + (
            "Weapon\t1st\t\tAnimOneHanded, AnimSword\t1stPerson_Melee.agx\tfp/sword, fp/onehanded\n"
            "Weapon\t1st\tAnimZeroG\tAnimOneHanded\t1stPerson_Melee_ZeroG_Wrapping.agx\tfp/onehanded\n"   # unknown kw
            "Weapon\t1st\t\tAnimUnarmed\t1stPerson_Melee.agx\tfp/unarmed\n")                         # not one-handed
        rows = SP.parse_table(table)
        ids = {"animonehanded": MELEE1H, "animsword": 0x000A0020, "animarchetypeplayer": PLAYER}
        kws = {"High": 0x01000800, "Dual": 0x01000803}
        ents, unres = SP.first_person_stance_entries(rows, ids, kws)
        # only Dual, only the 1st-person one-handed rows with known keywords (also the AnimArchetypePlayer one)
        self.assertEqual(unres, {"AnimZeroG"})
        self.assertEqual([e["paths"] for e in ents],
                         [[SP.stance_folder("Dual", first_person=True), "x"],
                          [SP.stance_folder("Dual", first_person=True), "fp/sword", "fp/onehanded"]])
        self.assertEqual(SP.stance_folder("Dual", first_person=True),
                         "actors\\human\\_1stperson\\animations\\melee\\s2s_stances\\dual")
        self.assertEqual(ents[1]["actor_keywords"], [0x01000803])
        self.assertEqual(ents[1]["target_keywords"], [MELEE1H, 0x000A0020])
        self.assertEqual({e["flags"] for e in ents}, {SP.WEAPON_FIRST_PERSON})
        self.assertEqual(SP.first_person_stance_entries(rows, ids, {"High": 1})[0], [])

    def test_build_with_a_table_whose_keywords_are_missing_stops(self):
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            starfield_esm(esm)
            with self.assertRaises(SystemExit):
                SP.build(esm, table_text=TABLE)


@unittest.skipIf(PK is None, "numpy not installed")
class StancePackPlanTests(unittest.TestCase):
    def test_unroll(self):
        self.assertEqual(PK.unroll({1: 2, 2: 3, 3: 4, 4: 5, 5: 2}, 7), [1, 2, 3, 4, 5, 2, 3])
        self.assertEqual(PK.unroll({1: 2, 2: 1}, 3), [1, 2, 1])

    def test_plan_on_synthetic_folders(self):
        with tempfile.TemporaryDirectory() as d:
            anims = os.path.join(d, "anims")
            folder = "melee/onehanded/player/sword"
            fdir = os.path.join(anims, *"meshes/actors/human/animations".split("/"), *folder.split("/"))
            os.makedirs(fdir)
            for stem in ["meleeattack_a", "meleeattack_b", "meleeattack_c", "meleeattackpower_a",
                         "meleeattacksprint"] + PK.animslots.HOSTS[:2]:
                open(os.path.join(fdir, stem + ".afx"), "w").close()
            sets = {}
            for name, n in (("Neutral", 3), ("High", 5)):
                m = os.path.join(d, name)
                os.makedirs(m)
                for k in range(1, n + 1):
                    open(os.path.join(m, f"mco_attack{k}.hkx"), "wb").close()  # unreadable: in-order chain
                open(os.path.join(m, "mco_powerattack1.hkx"), "wb").close()
                sets[name] = m
            p, n, tags, pslots = PK.plan(sets, [folder], anims)
            self.assertEqual(n, 5)                                   # the longest chain, if the slots hold it
            self.assertEqual(len(tags), 5)
            self.assertEqual(p["High"]["sequence"], [1, 2, 3, 4, 5])
            self.assertIsNone(p["High"]["wrap"])
            self.assertEqual(p["Neutral"]["sequence"], [1, 2, 3, 1, 2])   # a shorter chain repeats around the ring
            self.assertEqual(len(p["High"]["replace"]), 5 + 1)           # 5 attacks + the power attack
            self.assertEqual(pslots, {})                                 # no host left for power slots
            self.assertTrue(all("::" in r for r in p["High"]["replace"]))

    def test_power_slots_follow_the_attack_before(self):
        """BFCO / MCO: the power attack depends on the normal attack before it; each ring slot gets a power state
        on the hosts left after the normal slots, filled per stance (here the routing is unreadable: power 1)."""
        with tempfile.TemporaryDirectory() as d:
            anims = os.path.join(d, "anims")
            folder = "melee/onehanded/player/sword"
            fdir = os.path.join(anims, *"meshes/actors/human/animations".split("/"), *folder.split("/"))
            os.makedirs(fdir)
            for stem in ["meleeattack_a", "meleeattack_b", "meleeattack_c", "meleeattackpower_a"] + PK.animslots.HOSTS:
                open(os.path.join(fdir, stem + ".afx"), "w").close()
            m = os.path.join(d, "High")
            os.makedirs(m)
            for k in range(1, 5):
                open(os.path.join(m, f"mco_attack{k}.hkx"), "wb").close()
            for k in (1, 2):
                open(os.path.join(m, f"mco_powerattack{k}.hkx"), "wb").close()
            p, n, tags, pslots = PK.plan({"High": m}, [folder], anims)
            self.assertEqual(n, 4)
            self.assertEqual(len(pslots), 4)                             # 1 host for slot 4, 4 left for powers
            self.assertEqual(pslots[1], ("sneak_meleeattackpower_a", "MeleeAttack_E", folder))
            self.assertEqual(p["High"]["powers"], {1: 1, 2: 1, 3: 1, 4: 1})
            power_specs = [r for r in p["High"]["replace"] if "mco_powerattack1.hkx" in r and "::tag:" in r]
            self.assertEqual(len(power_specs), 4)
            r = PK.power_routing(n, pslots)
            self.assertEqual(r["attack_power"], {1: 1, 2: 2, 3: 3, 4: 4})
            self.assertEqual(r["power_attack"], {1: 2, 2: 3, 3: 4, 4: 1})
            self.assertEqual(r["power_power"], {1: 2, 2: 3, 3: 4, 4: 1})
            self.assertTrue(r["inner_only"])
            self.assertEqual(r["event"], "MeleeAttackPowerStart")
            self.assertEqual(r["cancel_event"], "ActionInterrupt")
            r6 = PK.power_routing(6, {j: pslots[j] for j in (1, 2, 3, 4)})   # slots 5, 6 without a host
            self.assertEqual(r6["tags"][5], "MeleeAttackPower_A")
            self.assertEqual((r6["attack_power"][5], r6["attack_power"][6]), (5, 5))
            self.assertEqual(r6["power_attack"][5], 1)                     # after the vanilla one: slot 1
            self.assertIsNone(PK.power_routing(n, {}))

    def test_stance_clips_go_flat_into_the_stance_folder(self):
        """The stance entries list s2s_stances/<stance> first; a subfolder below it is not searched (owner's run)."""
        with tempfile.TemporaryDirectory() as d:
            folder = "melee/onehanded/player/sword"
            src = os.path.join(d, "tmp", *PK.bfco_pack.ANIMS.split("/"), *folder.split("/"))
            os.makedirs(src)
            for fn in ("MeleeAttack_A.af", "MeleeAttack_A.afx", "notes.txt"):
                open(os.path.join(src, fn), "w").close()
            self.assertEqual(PK._move_into_stance(os.path.join(d, "tmp"), folder, os.path.join(d, "out"), "High"), 2)
            dst = os.path.join(d, "out", "meshes", *SP.stance_folder("High").split("\\"))
            self.assertEqual(sorted(os.listdir(dst)), ["MeleeAttack_A.af", "MeleeAttack_A.afx"])

    def test_weapon_type_pack_folders_and_fixed_ring(self):
        """A type pack moves every stance (Neutral too) into the type's folders and keeps the installed graph's ring:
        the tags and power hosts depend on the ring size alone."""
        self.assertEqual(PK.dest_folder("Neutral", "Greatsword"), SP.type_folder("Greatsword"))
        self.assertEqual(PK.dest_folder("High", "Greatsword"), SP.type_folder("Greatsword", "High"))
        self.assertEqual(PK.dest_folder("High"), SP.stance_folder("High"))
        with tempfile.TemporaryDirectory() as d:
            anims = os.path.join(d, "anims")
            folders = ["melee/onehanded/player/sword", "melee/onehanded/player"]
            for f in folders:
                fdir = os.path.join(anims, *"meshes/actors/human/animations".split("/"), *f.split("/"))
                os.makedirs(fdir, exist_ok=True)
                for stem in ["meleeattack_a", "meleeattack_b", "meleeattack_c", "meleeattackpower_a"] + \
                        PK.animslots.HOSTS[:4]:
                    open(os.path.join(fdir, stem + ".afx"), "w").close()
            m = os.path.join(d, "Neutral")
            os.makedirs(m)
            for k in range(1, 4):
                open(os.path.join(m, f"mco_attack{k}.hkx"), "wb").close()
            free, n_free, _t, _p = PK.plan({"Neutral": m}, folders, anims)
            p, n, tags, _ps = PK.plan({"Neutral": m}, folders, anims, exact=5, neutral_vanilla=False)
            self.assertEqual((n_free, n), (3, 5))
            self.assertEqual(p["Neutral"]["sequence"], [1, 2, 3, 1, 2])        # the short chain round the ring
            self.assertEqual(p["Neutral"]["folders"][0], folders[0])
            self.assertTrue(all(folders[0] in r for r in p["Neutral"]["replace"]))   # one folder only
            self.assertGreater(len(free["Neutral"]["replace"]), 3)              # the plain pack fills both
            p6, n6, tags6, _ = PK.plan({"Neutral": m}, folders, anims, exact=5)
            self.assertEqual(tags6, tags)                                        # same ring, same tags
            with self.assertRaises(SystemExit):
                PK.plan({"Neutral": m}, folders, anims, exact=40)
            src = os.path.join(d, "tmp", *PK.bfco_pack.ANIMS.split("/"), *folders[0].split("/"))
            os.makedirs(src)
            open(os.path.join(src, "MeleeAttack_A.af"), "w").close()
            self.assertEqual(PK._move_into_stance(os.path.join(d, "tmp"), folders[0], os.path.join(d, "out"), "Neutral",
                                                  "Greatsword"), 1)
            self.assertTrue(os.path.isfile(os.path.join(d, "out", "meshes", *SP.type_folder("Greatsword").split("\\"),
                                                        "MeleeAttack_A.af")))


class FurnitureAnimEntriesTests(unittest.TestCase):
    """2026-11-13: Skyrim's own furniture animations: a keyword per set and copies of the furniture entries with it."""

    def test_furniture_set_keyword_and_entries(self):
        CHAIR, BENCH, FEMALE, OTHER = 0x000A0021, 0x000A0022, 0x000A0023, 0x000A0024
        hdr = lambda t: struct.pack("<4sIII", t, 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)  # noqa: E731
        furn = lambda target, paths, flags: subgraph.build({                                     # noqa: E731
            "actor_keywords": [], "target_keywords": target, "graph": "AnimTextData\\Tables\\Graphs\\F.agx",
            "paths": paths, "flags": flags})
        race = [(b"EDID", b"HumanRace\0")]
        race += entry([PLAYER], [MELEE1H], "Player_Melee.agx", ["actors\\human\\animations\\melee\\onehanded"])
        race += furn([CHAIR], ["actors\\human\\animations\\furniture\\chair"], "02 00 00 00")
        race += furn([CHAIR], ["actors\\human\\_1stperson\\animations\\furniture\\chair"], "02 00 01 00")   # 1st
        race += furn([BENCH], ["actors\\human\\animations\\furniture\\bench"], "02 00 00 00")
        race += furn([OTHER], ["actors\\human\\animations\\furniture\\bed"], "02 00 00 00")
        recs = [(b"KYWD", hdr(b"KYWD"), [(b"EDID", z_(n))], f)
                for n, f in (("AnimFurnChair", CHAIR), ("AnimFurnBench", BENCH), ("Female", FEMALE),
                             ("AnimFurnBed", OTHER))]
        recs.append((b"RACE", hdr(b"RACE"), race, 0x00003CDB))
        recs.append((b"ANIO", hdr(b"ANIO"), [(b"EDID", z_("AnimObjectBroom")), (b"MODL", z_("AnimObjects\\broom.nif")),
                                             (b"FLLD", b"\x01\0\0\0")], 0x00190D68))
        table = ("Role\tPerspective\tActor Keyword\tTarget Keyword\tBehavior\tPaths\n"
                 "Furniture\t3rd\tFemale\tAnimFurnChair\tF.agx\tactors\\human\\animations\\furniture\\chair\\female\n"
                 "Furniture\t3rd\tAnimArchetypePirate\tAnimFurnBench\tF.agx\tx\n"            # unknown keyword: skipped
                 "Furniture\t1st\t\tAnimFurnChair\tF.agx\ty\n"                                  # first person
                 "Furniture\t3rd\t\tAnimFurnBed\tF.agx\tz\n")                                   # other furniture
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            with open(esm, "wb") as fh:
                fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}, masters=()))
            data, rep = SP.build(esm, stances=SP.STANCES, table_text=None, weapon_types=())
            out = os.path.join(d, SP.PLUGIN)
            with open(out, "wb") as fh:
                fh.write(data)
            kw = {sfplugin.edid(s): fid for _t, _h, s, fid in sfplugin.records(out, [b"KYWD"])}
            sit = kw["S2S_AnimFurnSkyrimSit"]
            self.assertEqual(sit, sfplugin.new_form_id(SP.FURN_INDEX))         # fixed, after stances and types
            ents = subgraph.parse(sfplugin.records(out, [b"RACE"])[0][2])
            mine = [e for e in ents if sit in e["target_keywords"]]
            self.assertEqual([(e["target_keywords"], e["paths"][0]) for e in mine],
                             [([CHAIR, sit], SP.FURNITURE_SETS[0][2]), ([BENCH, sit], SP.FURNITURE_SETS[0][2])])
            self.assertEqual(mine[0]["paths"][1:], ["actors\\human\\animations\\furniture\\chair"])
            self.assertEqual(ents.index(mine[0]), 0)                             # first: one keyword more
            self.assertEqual(rep["furniture"]["Sit"]["entries"], 2)
            # Skyrim's broom (2026-11-15): a copy of the vanilla ANIO with our model, at its fixed FormID
            anio = {sfplugin.edid(s_): (fid, dict(s_)) for _t, _h, s_, fid in sfplugin.records(out, [b"ANIO"])}
            fid, subs = anio["S2S_AnimObjectBroomSkyrim"]
            self.assertEqual(fid, sfplugin.new_form_id(SP.PROP_INDEX))
            self.assertEqual(bytes(subs[b"MODL"]).rstrip(b"\0").decode(), SP.PROP_OBJECTS[0][2])
            self.assertEqual(bytes(subs[b"FLLD"]), b"\x01\0\0\0")
            # with the generated table: its third-person chair / bench rows too (unknown keywords skipped)
            _d, rep2 = SP.build(esm, stances=SP.STANCES, table_text=table, weapon_types=())
            self.assertEqual(rep2["furniture"]["Sit"]["entries"], 3)
            self.assertEqual(rep2["furniture"]["Sit"]["unresolved_keywords"], ["AnimArchetypePirate"])


class SpellWeaponTests(unittest.TestCase):
    """2026-12-10 (owner: "can we get spells as their own weapon"): a keyword per hand, entries for the player's
    AnimUnarmed rows with it, and a spell WEAP copied from a sword without its model."""

    IDS = {"animarchetypeplayer": 0x0A0031, "animunarmed": 0x0A0032, "female": 0x0A0033, "animsword": 0x0A0034,
           "animonehanded": 0x0A0035, "weapontypemelee1h": 0x0A0036, "weapontypeunarmed": 0x0A0037,
           "objecttypeweapon": 0x0A0038}

    def _build(self, hands):
        ids = self.IDS
        hdr = lambda t: struct.pack("<4sIII", t, 0, 0, 0) + bytes(4) + struct.pack("<HH", 555, 0)  # noqa: E731
        recs = [(b"KYWD", hdr(b"KYWD"), [(b"EDID", z_(n))], f) for n, f in
                (("AnimArchetypePlayer", ids["animarchetypeplayer"]), ("AnimUnarmed", ids["animunarmed"]),
                 ("Female", ids["female"]), ("AnimSword", ids["animsword"]), ("AnimOneHanded", ids["animonehanded"]),
                 ("WeaponTypeMelee1H", ids["weapontypemelee1h"]), ("WeaponTypeUnarmed", ids["weapontypeunarmed"]),
                 ("ObjectTypeWeapon", ids["objecttypeweapon"]))]
        race = [(b"EDID", b"HumanRace\0")]
        race += entry([PLAYER], [MELEE1H], "Player_Melee.agx", ["onehanded"])
        recs.append((b"RACE", hdr(b"RACE"), race, 0x00003CDB))
        sword_kws = [ids["animonehanded"], ids["animsword"], ids["objecttypeweapon"], ids["weapontypemelee1h"]]
        sword = [(b"EDID", z_("Cutlass")), (b"FULL", struct.pack("<I", 7)),
                 (b"ETYP", struct.pack("<I", 0x013F45)), (b"MODL", z_("c.nif")),
                 (b"KSIZ", struct.pack("<I", 4)), (b"KWDA", struct.pack("<4I", *sword_kws)), (b"DESC", b"\0" * 4),
                 (b"APPR", b"\0" * 4), (b"OBTE", struct.pack("<I", 1)), (b"OBTF", b""), (b"FULL", b"\1\0\0\0"),
                 (b"OBTS", b"\0" * 8), (b"WFLG", b"\0" * 12), (b"MOD4", z_("c.nif"))]
        recs.append((b"WEAP", hdr(b"WEAP"), sword, 0x0026D8A5))
        for slot, fid in (("RightHand", 0x013F42), ("LeftHand", 0x013F43)):
            recs.append((b"EQUP", hdr(b"EQUP"), [(b"EDID", z_(slot))], fid))
        flare = [(b"EDID", z_("ArtifactPowerSolarFlare_Spell")), (b"FULL", struct.pack("<I", 9)),
                 (b"ETYP", struct.pack("<I", 0x013F43)), (b"SPIT", b"\0" * 27), (b"EFID", struct.pack("<I", 0x2C5A81))]
        recs.append((b"SPEL", hdr(b"SPEL"), flare, SP.MAGIC_TEST_SPELL))
        table = ("Role\tPerspective\tActor Keyword\tTarget Keyword\tBehavior\tPaths\n"
                 "Weapon\t3rd\tAnimArchetypePlayer\tAnimUnarmed\tPlayer_Melee.agx\tu/player,u\n"
                 "Weapon\t3rd\tAnimArchetypePlayer,Female\tAnimUnarmed\tPlayer_Melee.agx\tu/player/female,u\n"
                 "Weapon\t3rd\tAnimArchetypePirate\tAnimUnarmed\tPlayer_Melee.agx\tx\n"      # not the player: no
                 "Weapon\t3rd\tAnimArchetypePlayer\tAnimOneHanded\tPlayer_Melee.agx\ts\n"   # not unarmed: no
                 # first person (2026-12-10): the arms' rows name no actor archetype
                 "Weapon\t1st\t\tAnimUnarmed\t1stPerson_Melee.agx\tfp/u,fp/c\n"
                 "Weapon\t1st\tAnimZeroG\tAnimUnarmed\t1stPerson_Melee_ZeroG_Wrapping.agx\tfp/u\n"  # AnimZeroG unknown
                 "Weapon\t1st\t\tAnimOneHanded,AnimUnarmed\t1stPerson_Melee.agx\tfp/x\n")   # not unarmed alone: no
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Starfield.esm")
            with open(esm, "wb") as fh:
                fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}, masters=()))
            data, rep = SP.build(esm, stances=SP.STANCES, table_text=table, weapon_types=(), furniture_sets=(),
                                 prop_objects=(), magic_hands=hands)
            out = os.path.join(d, SP.PLUGIN)
            with open(out, "wb") as fh:
                fh.write(data)
        return data, rep

    def test_keyword_entries_and_weapon(self):
        ids = self.IDS
        data, rep = self._build(("Right",))
        kws = {sfplugin.edid(s_): fid for _t, _h, s_, fid in self._records(data, [b"KYWD"])}
        right = kws["S2S_AnimMagicRight"]
        self.assertEqual(right, sfplugin.new_form_id(SP.MAGIC_INDEX))                     # fixed FormIDs
        ents = subgraph.parse(self._records(data, [b"RACE"])[0][2])
        mine = [e for e in ents if right in e["target_keywords"]]
        self.assertEqual([e["paths"] for e in mine], [[SP.magic_folder("Right", first_person=True), "fp/u", "fp/c"],
                                                      [SP.magic_folder("Right"), "u/player", "u"],
                                                      [SP.magic_folder("Right"), "u/player/female", "u"]])
        self.assertEqual([e["flags"] for e in mine], ["01 00 01 00", "01 00 00 00", "01 00 00 00"])
        self.assertEqual(SP.magic_folder("Right", first_person=True),
                         "actors\\human\\_1stperson\\animations\\melee\\s2s_magic\\right")
        self.assertEqual((mine[0]["actor_keywords"], mine[0]["graph"]), ([], "1stPerson_Melee.agx"))
        self.assertEqual(mine[0]["target_keywords"], [ids["animunarmed"], right])
        self.assertEqual(ents.index(mine[0]), 0)                                         # first: one keyword more
        self.assertEqual(rep["magic"]["Right"]["entries"], 3)
        self.assertEqual(rep["magic"]["Right"]["unresolved_keywords"], ["AnimZeroG"])
        weap = self._records(data, [b"WEAP"])
        self.assertEqual(len(weap), 1)
        _t, _h, subs, fid = weap[0]
        self.assertEqual(fid, sfplugin.new_form_id(SP.MAGIC_INDEX + len(SP.MAGIC_WEAPON_NAMES)))
        sigs = [s_ for s_, _d in subs]
        for gone in (b"MODL", b"MOD4", b"DESC", b"APPR", b"OBTE", b"OBTF", b"OBTS"):
            self.assertNotIn(gone, sigs)
        self.assertEqual(sigs.count(b"FULL"), 1)                     # the templates' own names went with them
        self.assertEqual(dict(subs)[b"FULL"], z_("Spell (right hand)"))
        self.assertEqual(sfplugin.keywords(subs), [ids["objecttypeweapon"], ids["animunarmed"],
                                                   ids["weapontypeunarmed"], right])
        self.assertEqual(struct.unpack("<I", dict(subs)[b"KSIZ"])[0], 4)
        self.assertIn(b"WFLG", sigs)
        spel = self._records(data, [b"SPEL"])                        # the right-hand test spell
        self.assertEqual(len(spel), 1)
        _t, _h, ssubs, sfid = spel[0]
        self.assertEqual(sfid, sfplugin.new_form_id(SP.MAGIC_INDEX + 2 * len(SP.MAGIC_WEAPON_NAMES)))
        self.assertEqual(sfplugin.edid(ssubs), "S2S_TestSpellRight")
        self.assertEqual(struct.unpack("<I", dict(ssubs)[b"ETYP"])[0], 0x013F42)
        self.assertEqual(dict(ssubs)[b"EFID"], struct.pack("<I", 0x2C5A81))    # the vanilla effect kept
        self.assertEqual(rep["magic"]["Right"]["test_spell"]["slot"], "RightHand")

    def test_left_hand_weapon_in_its_own_slot(self):
        """2026-12-10 (owner: the left hand the way the left-handed weapons were added): the left spell weapon is a
        LeftHand record with its own keyword and folders; the right one keeps the template's slot."""
        data, rep = self._build(("Right", "Left"))
        kws = {sfplugin.edid(s_): fid for _t, _h, s_, fid in self._records(data, [b"KYWD"])}
        left = kws["S2S_AnimMagicLeft"]
        self.assertEqual(left, sfplugin.new_form_id(SP.MAGIC_INDEX + 1))
        weaps = {sfplugin.edid(s_): (s_, fid) for _t, _h, s_, fid in self._records(data, [b"WEAP"])}
        lsubs, lfid = weaps["S2S_SpellWeaponLeft"]
        self.assertEqual(lfid, sfplugin.new_form_id(SP.MAGIC_INDEX + len(SP.MAGIC_WEAPON_NAMES) + 1))
        self.assertEqual(struct.unpack("<I", dict(lsubs)[b"ETYP"])[0], 0x013F43)          # LeftHand
        self.assertEqual(dict(lsubs)[b"FULL"], z_("Spell (left hand)"))
        self.assertEqual(sfplugin.keywords(lsubs)[-1], left)
        rsubs, _rfid = weaps["S2S_SpellWeaponRight"]
        self.assertEqual(struct.unpack("<I", dict(rsubs)[b"ETYP"])[0], 0x013F45)          # the template's BothHands
        self.assertEqual([s_ for s_, _d in lsubs].index(b"ETYP"), [s_ for s_, _d in rsubs].index(b"ETYP"))
        ents = subgraph.parse(self._records(data, [b"RACE"])[0][2])
        self.assertEqual([e["paths"][0] for e in ents if left in e["target_keywords"]],
                         [SP.magic_folder("Left", first_person=True), SP.magic_folder("Left"), SP.magic_folder("Left")])
        self.assertEqual(rep["magic"]["Left"]["weapon_slot"], "LeftHand")
        self.assertEqual(rep["magic"]["Right"]["weapon_slot"], "the template's")

    @staticmethod
    def _records(data, sigs):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.esm")
            with open(p, "wb") as fh:
                fh.write(data)
            return sfplugin.records(p, sigs)


if __name__ == "__main__":
    unittest.main()
