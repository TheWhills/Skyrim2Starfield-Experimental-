"""fo4sf.creature_profile on synthetic data and the repo's own profiles: loading and checking profiles (unique names
and form slots), clip candidates (the profile's first, then the template's; creature suffixes win), and the Skyrim
side resolved from a RACE record (the race's own skin addon, behaviours in "Behaviors Wolf")."""
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import creature_profile as CP  # noqa: E402

PROFILES = os.path.join(ROOT, "scripts", "npc", "creatures")
u = lambda v: struct.pack("<I", v)  # noqa: E731
z = lambda s: s.encode("latin-1") + b"\0"  # noqa: E731


class BreathTests(unittest.TestCase):
    def test_breath_spec(self):
        d = {"tag": "FireSingle_Mouth1", "like": "QuadrupedA/FireSingle_Mouth1", "inhale": "i", "exhale": "e",
             "base": "b", "slot": "001F680A", "weapon": "297F6", "ammo": "297F4", "stream_s": 2.4, "melee": False}
        b = CP.breath_spec(d, "dragon")
        self.assertEqual((b["slot"], b["weapon"], b["ammo"]), (0x1F680A, 0x297F6, 0x297F4))
        self.assertEqual((b["like"], b["every_s"], b["melee"], b["fire_event"]),
                         ("quadrupeda/firesingle_mouth1", 0.3, False, "Voice_SpellFire_Event"))
        self.assertEqual(CP.breath_spec({}), {})
        for bad in ({**d, "slot": "zz"}, {**d, "like": "x"}, {**d, "colour": 1}, {k: v for k, v in d.items() if k != "ammo"},
                    {**d, "every_s": 0}, {**d, "stream_s": True}):
            with self.assertRaises(ValueError):
                CP.breath_spec(bad, "dragon")

    def test_dragon_breath(self):
        # the shipped dragon profile: its breath tag is listed for the animation tables after its own clips
        p = CP.load(os.path.join(os.path.dirname(__file__), "..", "scripts", "npc", "creatures", "dragon.json"))
        self.assertEqual(p.table_tags()[-1], "FireSingle_Mouth1")
        self.assertFalse(p.breath["melee"])


class ProfileTests(unittest.TestCase):
    def test_repo_profiles(self):
        ps = CP.load_dir(PROFILES)
        self.assertIn("chicken", ps)
        self.assertIn("wolf", ps)
        ch = ps["chicken"]
        self.assertEqual(ch.form_objects(), [0, 1, 2, 3])                   # the chicken's FormIDs never move
        self.assertEqual(ch.edid_prefix, "S2S_Chicken")
        self.assertEqual(ch.own_prefix(), ("meshes/actors/critter/", "meshes/actors/s2s/chicken/"))
        self.assertEqual(ch.plugin_folder, "Actors\\S2S\\Chicken")
        self.assertEqual(ch.clip_plan_entries()[0], ("idle", ["MT_Idle"]))
        self.assertEqual(ps["wolf"].own_prefix(), ("meshes/actors/quadrupeda/", "meshes/actors/s2s/wolf/"))
        for p in ps.values():
            self.assertIn(p.template, CP.TEMPLATES)
        self.assertEqual(ch.ai, {})                                          # the chicken keeps the trilobite's AI
        self.assertIsNone(ch.factions)
        self.assertEqual(ps["wolf"].ai["aggression"], 1)
        self.assertEqual(ps["wolf"].factions, ["PredatorAFaction", "PlayerEnemyFaction"])
        with self.assertRaisesRegex(ValueError, "ai fields"):
            CP.from_dict({"name": "x", "template": "critter", "form_slot": 9, "ai": {"rage": 3}})
        with self.assertRaisesRegex(ValueError, "ai fields"):
            CP.from_dict({"name": "x", "template": "critter", "form_slot": 9, "ai": {"aggression": 300}})
        # every QuadrupedA attack has a clip candidate (none left to the idle)
        q = dict(CP.TEMPLATE_CLIPS["quadrupeda"])
        for d in ("meleeattack_claw01", "meleeattack_tail02", "meleeattack_left180", "meleeattackpower_head01"):
            self.assertTrue(q[d][-1].startswith("Attack"), d)

    def test_dragon_on_the_flying_template(self):
        # dragon-flight gate 2: the dragon rides FlyerA's vanilla graph (gate 1: own wrapper content never drew the
        # pose); its descriptors are FlyerA's flat names (a furniture/... descriptor would collide with Idle)
        t = CP.TEMPLATES["flyera"]
        self.assertEqual((t.race, t.root_node, t.npc), ("FlyerARace", "FlyerA_mrRigRoot", 0x229011))
        self.assertEqual(t.graph_chain, ("Creature_Root", "Creature_Flying"))
        self.assertEqual(t.wrapper, "")
        d = CP.load_dir(PROFILES)["dragon"]
        self.assertEqual(d.template, "flyera")
        self.assertEqual(d.own_prefix(), ("meshes/actors/flyera/", "meshes/actors/s2s/dragon/"))
        plan = dict(d.clip_plan_entries())
        self.assertEqual(plan["idle"], ["MTIdle_Hover"])
        self.assertEqual(plan["soarforward"], ["MTForward_Glide"])
        self.assertEqual((plan["pitchup"], plan["pitchdown"]), (["MTAscend_Climb"], ["MTDescend_Dive"]))
        self.assertFalse([k for k in plan if "/" in k])
        self.assertFalse(d.template_clips)
        # step 3: Skyrim's flight blends behind the dragon's own rig input, under tags of our own
        own = {t: (like, sky) for t, like, sky in d.own_clips}
        self.assertEqual(own["S2S_FlapBankLeft"], ("runforward", "MTBankLeft"))
        self.assertEqual(own["S2S_DiveBankRight"], ("soarforward", "MTDescend_DiveBankRight"))
        self.assertEqual(d.rig_graph["graph"], t.graph_chain[1])
        sets = d.rig_graph["flight"]
        self.assertEqual(sorted(sets), ["RunForward", "SoarForward"])
        self.assertEqual(sets["RunForward"][1], ["S2S_FlapBankRight", "RunForward", "S2S_FlapBankLeft"])  # level
        self.assertEqual([s[1] for s in sets["RunForward"]], ["S2S_Dive", "RunForward", "S2S_Climb"])  # centres
        self.assertEqual(sets["RunForward"][0], sets["SoarForward"][0])         # both dive the same way
        played = {x for v in sets.values() for s in v for x in s}
        hover = d.rig_graph["blends"]["Idle"]                                   # 3b: Skyrim's hover turns
        self.assertEqual(hover["tags"], ["S2S_HoverTurnLeft", "Idle", "S2S_HoverTurnRight"])
        self.assertEqual(own["S2S_HoverTurnRight"], ("idle", "MTFlightHoverTurnRight90"))
        self.assertEqual(own["TurnInPlace_Left30"], ("mantaa/turninplace_left30", "MTFlightHoverTurnLeft90"))  # 3c
        self.assertEqual(d.combat_style, {"template": "cs_CCT_Flyer_Flanking_Balanced",
                                          "skyrim": "csDragonCharGenNoLand"})
        self.assertEqual(d.own_turns, {"TurnInPlace_Left30": 30, "TurnInPlace_Left180": 180,
                                       "TurnInPlace_Right30": -30, "TurnInPlace_Right180": -180})
        played |= set(hover["tags"])
        self.assertEqual(played - set(own), {"RunForward", "SoarForward", "Idle"})  # the rest: mapped descriptors
        # every own clip is played by our graph, but the six turns, which vanilla Creature_IdleTurning plays (3c)
        self.assertEqual(set(own) - played, {f"TurnInPlace_{s}{a}" for s in ("Left", "Right") for a in (30, 90, 180)})

    def test_own_clips_and_rig_graph_checked(self):
        base = {"name": "x", "template": "flyera", "form_slot": 9, "clips": [["runforward", "MTFastForward_Flap"]]}
        flight = {"RunForward": [["A", "RunForward", "A"]] * 3}
        p = CP.from_dict(dict(base, own_clips=[["A", "RunForward", "MTBankLeft"]],
                              rig_graph={"graph": "Creature_Flying", "bank_blend": [1], "pitch_blend": [2],
                                         "flight": flight}))
        self.assertEqual(p.own_clips, [("A", "runforward", "MTBankLeft")])     # the descriptor lower case
        self.assertEqual(CP.from_dict(base).rig_graph, {})
        with self.assertRaisesRegex(ValueError, "not \\[tag, vanilla descriptor"):
            CP.from_dict(dict(base, own_clips=[["A", "runforward"]]))
        with self.assertRaisesRegex(ValueError, "given twice"):
            CP.from_dict(dict(base, own_clips=[["A", "runforward", "X"], ["a", "soarforward", "Y"]]))
        # a wild animal's kind: one of WILD, none by default
        self.assertEqual((CP.from_dict(base).wild, CP.from_dict(dict(base, wild="prey")).wild), ("", "prey"))
        with self.assertRaisesRegex(ValueError, "wild 'fish' is none of"):
            CP.from_dict(dict(base, wild="fish"))
        # a combat style of its own: both names or nothing
        cs = {"template": "cs_Flyer", "skyrim": "csDragon"}
        self.assertEqual(CP.from_dict(dict(base, combat_style=cs)).combat_style, cs)
        self.assertEqual(CP.from_dict(dict(base, combat_style=cs)).style_object(), 0x409)
        self.assertEqual(CP.from_dict(base).combat_style, {})
        for bad in ({"skyrim": "csDragon"}, dict(cs, more="x"), dict(cs, skyrim="")):
            with self.assertRaisesRegex(ValueError, "combat_style is not"):
                CP.from_dict(dict(base, combat_style=bad))
        # another creature's descriptor, and turn angles for own clips only
        q = CP.from_dict(dict(base, own_clips=[["T30", "MantaA/turninplace_left30", "X"]], own_turns={"T30": 30}))
        self.assertEqual(q.own_clips, [("T30", "mantaa/turninplace_left30", "X")])
        self.assertEqual(q.own_turns, {"T30": 30.0})
        self.assertEqual(CP.from_dict(base).own_turns, {})
        with self.assertRaisesRegex(ValueError, "not <stem> or <folder>/<stem>"):
            CP.from_dict(dict(base, own_clips=[["T", "a/b/c", "X"]]))
        with self.assertRaisesRegex(ValueError, "own_turns B is not an own clip"):
            CP.from_dict(dict(base, own_clips=[["T", "idle", "X"]], own_turns={"B": 30}))
        for bad in (0, 400, True, "30"):
            with self.assertRaisesRegex(ValueError, "is not degrees"):
                CP.from_dict(dict(base, own_clips=[["T", "idle", "X"]], own_turns={"T": bad}))
        with self.assertRaisesRegex(ValueError, "lacks \\['bank_blend', 'pitch_blend'\\]"):
            CP.from_dict(dict(base, own_clips=[["A", "runforward", "X"]],
                              rig_graph={"graph": "Creature_Flying", "flight": flight}))
        with self.assertRaisesRegex(ValueError, "plays \\['A'\\]"):
            CP.from_dict(dict(base, rig_graph={"graph": "G", "bank_blend": [1], "pitch_blend": [2],
                                                 "flight": flight}))
        self.assertEqual(CP.from_dict(dict(base, rig_graph={"graph": "G"})).rig_graph, {"graph": "G"})
        blends = {"Idle": {"blend": [20, 8], "tags": ["A", "runforward"]}}
        self.assertEqual(CP.from_dict(dict(base, own_clips=[["A", "idle", "X"]],
                                           rig_graph={"graph": "G", "blends": blends})).rig_graph["blends"], blends)
        with self.assertRaisesRegex(ValueError, "plays \\['B'\\]"):
            CP.from_dict(dict(base, rig_graph={"graph": "G", "blends": {"Idle": {"blend": [1], "tags": ["B"]}}}))
        with self.assertRaisesRegex(ValueError, "blend Idle is not"):
            CP.from_dict(dict(base, rig_graph={"graph": "G", "blends": {"Idle": {"tags": ["A"]}}}))

    def test_load_dir_refuses_shared_slot(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("a", "b"):
                with open(os.path.join(d, name + ".json"), "w") as fh:
                    json.dump({"name": name, "template": "critter", "form_slot": 3}, fh)
            with self.assertRaisesRegex(ValueError, "form_slot 3"):
                CP.load_dir(d)
        with self.assertRaisesRegex(ValueError, "unknown template"):
            CP.from_dict({"name": "x", "template": "dragon", "form_slot": 9})
        with self.assertRaisesRegex(ValueError, "clip entry"):
            CP.from_dict({"name": "x", "template": "critter", "form_slot": 9, "clips": [["idle"]]})

    def test_clip_candidates(self):
        p = CP.from_dict({"name": "wolf", "template": "quadrupeda", "form_slot": 1, "skyrim": {"suffixes": "_Wolf"},
                          "clips": [["walkforward", ["Trot"]], ["relaxed_idle_flavor01", "Spice"]]})
        entries = dict(p.clip_plan_entries())
        self.assertEqual(entries["walkforward"], ["Trot"])                   # the profile's own wins
        self.assertEqual(entries["relaxed_idle_flavor01"], ["Spice"])
        self.assertEqual(entries["runforward"], ["RunForward"])               # the template's fills the rest
        self.assertEqual(sum(d == "walkforward" for d, _c in p.clip_plan_entries()), 1)
        idx = CP.clip_index(["meshes\\a\\animations\\MT_Idle.hkx", "meshes\\a\\animations\\mt_idle_wolf.hkx",
                             "meshes\\a\\animations\\RunForward.hkx", "meshes\\a\\skeleton.txt"])
        self.assertEqual(sorted(idx), ["mt_idle", "mt_idle_wolf", "runforward"])
        self.assertEqual(CP.pick_clip(idx, ["MT_Idle"], ["_Wolf"]), "meshes\\a\\animations\\mt_idle_wolf.hkx")
        self.assertEqual(CP.pick_clip(idx, ["MT_Idle"]), "meshes\\a\\animations\\MT_Idle.hkx")
        self.assertIsNone(CP.pick_clip(idx, ["Howl"], ["_Wolf"]))
        A = "meshes/actors/quadrupeda/animations/"
        p2 = CP.from_dict({"name": "w", "template": "quadrupeda", "form_slot": 1, "template_clips": False,
                           "skyrim": {"suffixes": "_Wolf"},
                           "clips": [["idle", "MT_Idle"], ["runforward", "RunForward"], ["warn", "Howl"],
                                     ["nope", "MT_Idle"]]})
        plan, missing = CP.plan_clips(p2, idx, {A + "idle.afx", A + "runforward.afx", A + "warn.afx"}, A)
        self.assertEqual(plan, [(A + "idle.afx", "meshes\\a\\animations\\mt_idle_wolf.hkx"),
                                (A + "runforward.afx", "meshes\\a\\animations\\RunForward.hkx")])
        self.assertEqual(missing, ["Skyrim Howl.hkx", f"Starfield {A}nope.afx"])

    def test_character_parts(self):
        parts = CP.character_parts(["Character Assets Wolf\\skeleton.HKX", "Behaviors Wolf\\WolfBehavior.hkx",
                                    "Behaviors\\DogBehavior.hkx", "Animations\\RunForward.hkx",
                                    "Animations\\RunForward.hkx", "not a path"])
        self.assertEqual(parts["rig"], ["Character Assets Wolf\\skeleton.HKX"])
        self.assertEqual(parts["behaviors"], ["Behaviors Wolf\\WolfBehavior.hkx", "Behaviors\\DogBehavior.hkx"])
        self.assertEqual(parts["animations"], ["Animations\\RunForward.hkx"])

    def test_height_and_lie_height(self):
        base = {"name": "w", "template": "quadrupeda", "form_slot": 1, "skyrim": {"race": "WolfRace"}}
        p = CP.from_dict(base)
        self.assertEqual((p.height, p.death_lie_m, p.generated, p.turns), (1.0, None, False, {}))
        p = CP.from_dict(dict(base, height=1.2, death_lie_m="auto", generated=True, turns={"TurnInPlace_Left30": 30}))
        self.assertEqual((p.height, p.death_lie_m, p.generated, p.turns),
                         (1.2, "auto", True, {"turninplace_left30": 30.0}))
        self.assertEqual(CP.from_dict(dict(base, death_lie_m=0.25)).death_lie_m, 0.25)
        self.assertFalse(CP.from_dict(base).own_bounds)                        # the hand-made ones keep their sizes
        self.assertTrue(CP.from_dict(dict(base, generated=True)).own_bounds)
        self.assertTrue(CP.from_dict(dict(base, own_bounds=True)).own_bounds)
        for bad in ({"height": 0}, {"height": -1}, {"death_lie_m": "low"}):
            with self.assertRaises(ValueError):
                CP.from_dict(dict(base, **bad))

    def test_resolve_skyrim(self):
        race = [(b"EDID", z("WolfRace")), (b"ANAM", z("Actors\\Canine\\Character Assets Wolf\\skeleton.nif")),
                (b"MODL", z("Actors\\Character\\UpperBodyHumanMale.egt")),
                (b"MODL", z("Actors\\Canine\\WolfProject.hkx")), (b"WNAM", u(0x10))]
        armo = {0x10: [(b"EDID", z("SkinWolf")), (b"MODL", u(0x20)), (b"MODL", u(0x21))]}
        arma = {0x20: [(b"RNAM", u(0x99)), (b"MOD2", z("Actors\\Cow\\cow.nif"))],               # another race's
                0x21: [(b"RNAM", u(0x98)), (b"MODL", u(0x1320A)),                                # ours, as an extra race
                       (b"MOD2", z("Actors\\Canine\\Character Assets Wolf\\wolf.nif"))]}
        strings = {"meshes\\actors\\canine\\wolfproject.hkx": ["Characters Wolf\\Wolf.hkx"],
                   "meshes\\actors\\canine\\characters wolf\\wolf.hkx": [
                       "Character Assets Wolf\\skeleton.HKX", "Behaviors Wolf\\WolfBehavior.hkx",
                       "Animations\\RunForward.hkx"]}
        have = lambda p: p in ("meshes\\actors\\cow\\cow.nif", "meshes\\actors\\canine\\character assets wolf\\wolf.nif")  # noqa: E731
        r = CP.resolve_skyrim(race, armo, arma, strings.get, have, 0x1320A)
        self.assertEqual(r["skeleton_nif"], "meshes\\actors\\canine\\character assets wolf\\skeleton.nif")
        self.assertEqual((r["project"], r["folder"]), ("wolfproject", "meshes\\actors\\canine\\"))
        self.assertEqual(r["skeleton"], "meshes\\actors\\canine\\character assets wolf\\skeleton.hkx")
        self.assertEqual(r["behaviors"], ["meshes\\actors\\canine\\behaviors wolf\\wolfbehavior.hkx"])
        self.assertEqual(r["clips"], ["meshes\\actors\\canine\\animations\\runforward.hkx"])
        self.assertEqual(r["model"], "meshes\\actors\\canine\\character assets wolf\\wolf.nif")   # not the cow
        self.assertEqual(CP.resolve_skyrim(race, armo, arma, strings.get, have)["model"],
                         "meshes\\actors\\cow\\cow.nif")                     # without the race: the first that exists
        # a project whose file is not named ...Project.hkx (Spriggan.hkx): any .hkx outside the character folder
        other = [(s, z("Actors\\Canine\\Wolf.hkx")) if d == z("Actors\\Canine\\WolfProject.hkx") else (s, d)
                 for s, d in race]
        other.insert(0, (b"MODL", z("Actors\\Character\\DefaultMale.hkx")))
        files = dict(strings, **{"meshes\\actors\\canine\\wolf.hkx": strings["meshes\\actors\\canine\\wolfproject.hkx"]})
        self.assertEqual(CP.resolve_skyrim(other, armo, arma, files.get, have, 0x1320A)["project"], "wolf")
        p = CP.from_dict({"name": "w", "template": "quadrupeda", "form_slot": 1,
                          "skyrim": {"race": "WolfRace", "model": "meshes\\mine.nif", "com": ""}})
        filled = CP.fill_skyrim(p, r)
        self.assertEqual(filled["model"], "meshes\\mine.nif")                 # the profile's own wins
        self.assertEqual(filled["project"], "wolfproject")


if __name__ == "__main__":
    unittest.main()
