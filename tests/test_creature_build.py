"""scripts/npc/creature_build.py helpers on synthetic data: finding the chicken's clips, the clip plan against the
critter's descriptors, a model's material, and the bind-vs-rig check."""
import os
import re
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import creature_build as B  # noqa: E402
from fo4sf import creature, creature_profile as CP, gearfit, nif, retarget, sfnif  # noqa: E402

CHICKEN = CP.load(os.path.join(B.PROFILES, "chicken.json"))


class BuildTests(unittest.TestCase):
    def test_build_ragdoll(self):
        from unittest import mock
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_creature_ragdoll as TR
        from fo4sf import creature_ragdoll
        U = retarget.SKYRIM_M_PER_UNIT
        Rp = TR.rot_x(60)
        q = retarget.mat_to_quat(Rp)
        sk = retarget.Rig(["NPC Root [Root]", "Pelvis", "Neck0"], [-1, 0, 1],
                          [(0, 0, 0), (0, 0, 0.3 / U), (0, 0.1 / U, 0.1 / U)],          # as the Skyrim NIF's nodes
                          [(0, 0, 0, 1), tuple(q), (0, 0, 0, 1)])
        cr = creature.creature_rig(sk, "Pelvis")
        rep = {"notes": []}
        with mock.patch.object(creature_ragdoll, "template_from_body", lambda _b: b"tpl"), \
                mock.patch.object(creature_ragdoll, "build_ragdoll", lambda _t, rb, kg: kg == 2.0 and b"blob"):
            out = B.build_ragdoll(TR.skyrim_ragdoll_nif(), b"body", cr, rep, "Pelvis", 2.0)
        self.assertEqual(out, (b"blob", ["COM", "Neck0"]))
        self.assertEqual([(r["bone"], r["skyrim"], r["parent"]) for r in rep["ragdoll"]],
                         [("COM", "Pelvis", None), ("Neck0", "Neck0", "COM")])
        self.assertLess(max(r["offset_mm"] for r in rep["ragdoll"]), 0.01)       # the NIF and the rig agree
        self.assertAlmostEqual(sum(r["mass"] for r in rep["ragdoll"]), 2.0, 2)   # a chicken's weight
        rep2 = {"notes": []}
        self.assertIsNone(B.build_ragdoll(None, b"body", cr, rep2, "Pelvis"))  # no skeleton NIF: a body without one
        self.assertTrue(rep2["notes"][0].startswith("no ragdoll"))

    def test_plan_deaths(self):
        A = B.CRITTER["anims"]
        sf = {A + "death_left01.afx", A + "death_right01.afx", A + "idle.afx"}
        D = CHICKEN.deaths
        self.assertEqual(B.plan_deaths([(A + "idle.afx", "i")], sf, D, A),
                         [(A + "death_left01.afx", "death:-1"), (A + "death_right01.afx", "death:1")])
        self.assertEqual(B.plan_deaths([(A + "death_left01.afx", "x")], sf, D, A), [(A + "death_right01.afx", "death:1")])

    def test_own_paths_and_fill(self):
        mine = B.own_paths(CHICKEN)
        self.assertEqual(mine["rig"], "meshes/actors/s2s/chicken/characterassets/skeleton.rig")
        self.assertEqual(mine["anims"], "meshes/actors/s2s/chicken/animations/")
        self.assertEqual(mine["npc"], B.CRITTER["npc"])
        A = B.CRITTER["anims"]
        plan = [(A + "idle.afx", "idle.hkx"), (A + "walkforward.afx", "walk.hkx")]
        sf = {A + "idle.afx", A + "walkforward.afx", A + "warn.afx", A + "furniture/sit.afx", A + "warn.af"}
        self.assertEqual(B.plan_fill(plan, sf, A), [(A + "warn.afx", "idle.hkx")])
        self.assertEqual(B.plan_fill([(A + "walkforward.afx", "w")], sf, A), [])       # no idle: nothing to fill with
        wolf = B.own_paths(CP.load(os.path.join(B.PROFILES, "wolf.json")))
        self.assertEqual(wolf["model"], "meshes/actors/s2s/wolf/mesh/quadrupeda_akilaapex/quadrupeda_akilaapex.nif")

    def test_plan_mirrors(self):
        A = B.CRITTER["anims"]
        plan = [(A + "turninplace_left90.afx", "l90.hkx"), (A + "idle.afx", "idle.hkx"),
                (A + "turninplace_left180.afx", "l180.hkx")]
        sf = {A + "turninplace_right90.afx"}
        out, missing = B.plan_mirrors(plan, sf, CHICKEN.mirrored, A)
        self.assertEqual(out, [(A + "turninplace_right90.afx", "l90.hkx")])
        self.assertEqual(missing, ["Starfield " + A + "turninplace_right180.afx"])
        # a creature with its own right turn keeps it (the wolf has TurnCannedR90)
        own = plan + [(A + "turninplace_right90.afx", "r90.hkx")]
        self.assertEqual(B.plan_mirrors(own, sf, CHICKEN.mirrored, A)[0], [])

    def test_plan(self):
        sky = {"meshes\\actors\\ambient\\chicken\\animations\\mt_idle.hkx",
               "meshes\\actors\\ambient\\chicken\\animations\\walkforward.hkx"}
        sf = {"meshes/actors/critter/animations/idle.afx", "meshes/actors/critter/animations/walkforward.afx",
              "meshes/actors/critter/animations/runforward.afx"}
        p = CP.from_dict({"name": "c", "template": "critter", "form_slot": 0,
                          "clips": [["idle", "MT_Idle"], ["walkforward", "WalkForward"], ["runforward", "RunForward"],
                                    ["warn", "AggroWarning1"]]})
        plan, missing = CP.plan_clips(p, CP.clip_index(sorted(sky)), sf, B.CRITTER["anims"])
        self.assertEqual(plan, [("meshes/actors/critter/animations/idle.afx",
                                 "meshes\\actors\\ambient\\chicken\\animations\\mt_idle.hkx"),
                                ("meshes/actors/critter/animations/walkforward.afx",
                                 "meshes\\actors\\ambient\\chicken\\animations\\walkforward.hkx")])
        self.assertEqual(missing, ["Skyrim RunForward.hkx", "Starfield meshes/actors/critter/animations/warn.afx"])

    def test_material_of(self):
        n = sfnif.build_skinned_nif(b"T", [sfnif.SkinnedShape(b"B", b"a\\b", 3, 3, "materials\\critter\\trilobite.mat",
                                                               [b"COM"], [((0, 0, 0, 1), (1, 0, 0, 0, 1, 0, 0, 0, 1),
                                                                           (0, 0, 0), 1.0)])])
        self.assertEqual(B.material_of(nif.serialize(n)), "materials\\critter\\trilobite.mat")

    def test_bind_vs_rig(self):
        U = retarget.SKYRIM_M_PER_UNIT
        sk = retarget.Rig(["NPC Root [Root]", "Pelvis", "HEAD"], [-1, 0, 1], [(0, 0, 0), (0, 0, 10), (0, 2, 3)],
                          [(0, 0, 0, 1)] * 3)
        cr = creature.creature_rig(sk, "Pelvis")
        pel, head = np.eye(4), np.eye(4)
        pel[2, 3] = 10 * U
        head[:3, 3] = (0, 2 * U, 13 * U + 0.01)                  # 1 cm off the rig
        sh = gearfit.SkyShape(b"c", np.zeros((1, 3)), np.zeros((1, 3)), [], [], ["Pelvis", "HEAD"], [[(0, 1.0)]],
                              {"Pelvis": pel, "HEAD": head})
        r = B.bind_vs_rig(sh, cr, "Pelvis")
        self.assertEqual(r["COM"], (0.0, 0.0))
        # a pitched Pelvis (levelled out of COM) still reads 0 deg against its own bind
        S = np.sqrt(0.5)
        sk2 = retarget.Rig(["NPC Root [Root]", "Pelvis"], [-1, 0], [(0, 0, 0), (0, 0, 10)], [(0, 0, 0, 1), (S, 0, 0, S)])
        cr2 = creature.creature_rig(sk2, "Pelvis")
        pel2 = np.eye(4)
        pel2[:3, :3] = np.array(creature.quat_to_rot9((S, 0, 0, S))).reshape(3, 3)
        pel2[2, 3] = 10 * U
        sh2 = gearfit.SkyShape(b"c", np.zeros((1, 3)), np.zeros((1, 3)), [], [], ["Pelvis"], [[(0, 1.0)]], {"Pelvis": pel2})
        self.assertEqual(B.bind_vs_rig(sh2, cr2, "Pelvis")["COM"], (0.0, 0.0))
        self.assertAlmostEqual(r["HEAD"][0], 0.01, places=4)

    def test_glow_shapes_left_out(self):
        src = type("N", (), {"type_of": lambda _s, i: ["BSLightingShaderProperty", "BSEffectShaderProperty"][i]})()
        mk = lambda name, ref: type("S", (), {"name": name, "shader_ref": ref})()  # noqa: E731
        body, eye = mk(b"Body", 0), mk(b"Eye", 1)
        self.assertEqual(B.solid_shapes(src, [body, eye]), ([body], ["Eye"]))
        self.assertEqual(B.solid_shapes(src, [eye]), ([eye], []))              # a ghost: all it has
        self.assertEqual(B.solid_shapes(src, [body, mk(b"Plain", -1)])[1], [])

    def test_root_motion(self):
        from fo4sf import rootmotion
        U = retarget.SKYRIM_M_PER_UNIT
        walk = {"duration": 1.0, "translations": [(1.0, 0.0, 0.496 / U, 0.0)], "rotations": [(1.0, 0, 0, 0, 1)]}
        t, q = B.root_motion(walk, 31, rootmotion)
        np.testing.assert_allclose(t[-1], (0, 0.496, 0), atol=1e-6)
        np.testing.assert_allclose(t[15], (0, 0.496 / 2, 0), atol=1e-3)      # one key at the end: steady speed
        s = np.sqrt(0.5)
        turn = {"duration": 0.833, "translations": [(0.833, 0, 0, 0)], "rotations": [(0.833, 0, 0, s, s)]}
        t, q = B.root_motion(turn, 26, rootmotion)
        self.assertAlmostEqual(rootmotion.yaw_degrees(q[-1]), 90.0, places=3)
        self.assertEqual(B.root_motion(None, 10, rootmotion), (None, None))
        # a flyer's clip keeps its turn and loses its travel: the movement type moves it
        both = dict(walk, rotations=turn["rotations"])
        t, q = B.root_motion(both, 31, rootmotion, in_place=True)
        self.assertFalse(np.any(t))
        self.assertAlmostEqual(rootmotion.yaw_degrees(q[-1]), 90.0, places=3)
        self.assertEqual([k for k, x in CP.TEMPLATES.items() if x.in_place], ["flyera"])

    def test_one_shot_clips(self):
        # an in_place flyer keeps the travel of the clips Skyrim only plays once (the dragon's landing approach),
        # not of its loops (glide); a file played both ways counts as a loop
        gen = lambda anim, mode: {"class": "hkbClipGenerator", "name": anim, "animation": anim, "mode": mode}
        graphs = {"dragonbehavior": {"nodes": {
            1: gen("Animations\\mtLand45Approach.hkx", 0), 2: gen("Animations\\mtForward_Glide.hkx", 1),
            3: gen("Animations/mtTakeOffVertical.HKX", 4), 4: gen("Animations\\Both.hkx", 0),
            5: gen("Animations\\Both.hkx", 3), 6: {"class": "hkbStateMachine", "name": "x"}}}}
        self.assertEqual(B.one_shot_clips(graphs), {"mtland45approach", "mttakeoffvertical"})
        self.assertEqual(B.one_shot_clips({}), set())


class MainTests(unittest.TestCase):
    def test_main_with_fake_games(self):
        import struct
        import tempfile
        from unittest import mock
        import sf_anim_survey as SAS
        from fo4sf import af_writer, bsa, skyrimhkx, skyrimskin
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        import test_creature as TC
        import test_skyrim_armor as A
        U = retarget.SKYRIM_M_PER_UNIT
        sky_files = {CHICKEN.skyrim["skeleton"]: b"hkx", CHICKEN.skyrim["model"]: A.skinned_nif_bytes(),
                     "meshes\\actors\\ambient\\chicken\\animations\\mt_idle.hkx": b"clip"}

        class Sky:
            def __init__(self, *_a, **_k):
                self.archives = [type("Ar", (), {"names": list(sky_files)})()]

            def _read(self, n):
                return sky_files.get(n)
        # Starfield: the critter shell (test_creature's), the trilobite model, one descriptor
        f = nif.NifFile(endian=1, user_version=12, bs_version=173, author=b"\x00", unknown_int=0,
                        export_script=b"\x00", sf_data=b"\x7a\x00")
        ident = struct.pack("<9ff", 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)
        for name, kids in ((b"Critter_mrRigRoot", [1, 3]), (b"Root", [2]), (b"COM", []), (b"CharacterController", [])):
            f.add_block("NiNode", struct.pack("<iIiI", f.string_index(name), 0, -1, 0xE) + struct.pack("<3f", 0, 0, 0)
                        + ident + struct.pack("<iI", -1, len(kids)) + struct.pack(f"<{len(kids)}i", *kids))
        f.footer = struct.pack("<II", 1, 0)
        trilo = sfnif.build_skinned_nif(b"T", [sfnif.SkinnedShape(b"B", b"a\\b", 3, 3, "materials\\critter\\t.mat",
                                                                   [b"COM"], [((0, 0, 0, 1), (1, 0, 0, 0, 1, 0, 0, 0, 1),
                                                                               (0, 0, 0), 1.0)])])
        sf_files = {B.CRITTER["skeleton"]: nif.serialize(f), B.CRITTER["model"]: nif.serialize(trilo),
                    B.CRITTER["rig"]: b"vanilla rig",
                    B.CRITTER["anims"] + "idle.afx": b"<root><is_state>1</is_state><tag>Idle</tag>"
                                                     b"<filename>Idle.af</filename></root>",
                    B.CRITTER["anims"] + "death_right01.afx": b"<root><tag>Death</tag>"
                                                              b"<filename>Death_Right01.af</filename></root>"}
        # a flyer-shaped graph with a rig switch (test_flight_graph's, plus test_graph_fork's switch), for rig_graph
        import test_flight_graph as TF
        import test_graph_fork as TG
        from fo4sf import graph_fork as G
        flying = TF.GRAPH.replace(b"</root>", G.node_of(TG.FLYING, "NT_RIG_SWITCH").encode() + b"</root>")
        sf_files[G.key_of("Creature_Flying")] = flying
        # another creature's descriptor for an own clip ("<folder>/<stem>"): MantaA's turn, with a sound of its own
        sf_files["meshes/actors/mantaa/animations/turninplace_left90.afx"] = (
            b"<root><is_state>0</is_state><tag>TurnInPlace_Left90</tag><filename>TurnInPlace_Left90.af</filename>"
            b"<flags><flag>Turn Animation</flag></flags><events><event><frame>0</frame><name>SetOrientBegin</name>"
            b"<payload></payload></event></events><audios><audio><frame>1</frame><foley>NPC_MantaA_Move_Long</foley>"
            b"</audio></audios></root>")

        class Ba2:
            names = list(sf_files)

            def read(self, i):
                return sf_files[self.names[i]]
        desc = {"skeletons": [{"name": "NPC Root [Root]", "bones": ["NPC Root [Root]", "Pelvis", "HEAD"],
                               "parents": [-1, 0, 1], "reference_pose": [{"t": (0, 0, 0), "q": (0, 0, 0, 1)},
                                                                         {"t": (0, 0, 10), "q": (0, 0, 0, 1)},
                                                                         {"t": (0, 2, 3), "q": (0, 0, 0, 1)}]}]}
        pel, head = np.eye(4), np.eye(4)
        pel[2, 3] = 10 * U
        head[:3, 3] = (0, 2 * U, 13 * U)
        shape = gearfit.SkyShape(b"chicken", np.array([[0, 0, 0.1], [0.1, 0, 0.1], [0, 0.1, 0.2]]),
                                 np.array([[0, 0, 1]] * 3, float), [(0, 0), (1, 0), (0, 1)], [(0, 1, 2)],
                                 ["Pelvis", "HEAD"], [[(0, 1.0)], [(1, 1.0)], [(1, 1.0)]], {"Pelvis": pel, "HEAD": head})
        clip = {"fps": 30.0, "duration": 1 / 15, "frames": 3, "bones": ["Pelvis"],
                "tracks": [[((0, 0, 10), (0, 0, 0, 1), (1,))] * 3], "annotations": []}
        calls, likes = [], {}

        def fake_write(lib, out_dir, name, bones, parents, rest_t, rest_q, clip_t, clip_q, rig_path=None, **kw):
            calls.append((name, bones, rig_path, kw.get("file_name"), kw.get("package_like")))
            likes[kw["file_name"]] = kw.get("like_afx")
            os.makedirs(out_dir, exist_ok=True)
            for ext in (".af", ".afx"):
                open(os.path.join(out_dir, kw["file_name"] + ext), "wb").write(b"x")
            rig = rig_path or os.path.join(out_dir, "skeleton.rig")
            open(rig, "wb").write(b"rig")
            return {"rig": rig, "frames": len(clip_q), "keys": 1}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(bsa, "SkyrimArchives", Sky), \
                mock.patch.object(SAS, "archives", lambda _d: [("Starfield - Animations.ba2", Ba2())]), \
                mock.patch.object(skyrimhkx, "describe", lambda _b: desc), \
                mock.patch.object(skyrimhkx, "decode_clip", lambda _b, _n=None: clip), \
                mock.patch.object(skyrimskin, "skinned_shapes", lambda _n: [type("S", (), {"tangents": [], "alpha_ref": -1, "shader_ref": -1})()]), \
                mock.patch.object(gearfit, "from_skyrim", lambda _s: shape), \
                mock.patch.object(af_writer, "write", fake_write), \
                mock.patch.object(B, "gearfit_find_texconv", lambda _g: ""):
            out = os.path.join(d, "S2S Chicken Test")
            self.assertEqual(B.main(["--skyrim-data", d, "--starfield-data", d, "--calumi", "x.dll", "--out", out]), 0)
            import json
            with open(os.path.join(out, "creature_build.json")) as fh:
                rep = json.load(fh)
            for rel in (B.CRITTER["skeleton"], B.CRITTER["rig"], B.CRITTER["model"], B.CRITTER["anims"] + "Idle.af",
                        B.CRITTER["anims"] + "Idle.afx"):
                self.assertTrue(os.path.isfile(os.path.join(out, *rel.split("/"))), rel)
            self.assertFalse(os.path.isdir(os.path.join(out, "_work")))
            # --own-race: our folder, every critter descriptor filled, S2SCreatures.esm
            sys.path.insert(0, os.path.join(ROOT, "tests"))
            import test_creature_race as TR
            from fo4sf import sfplugin
            own = os.path.join(d, "S2S Chicken Race")
            # the chicken is `wild` (tame): its NPC needs the places set_wild fills, Starfield.esm the records it names
            npc = TR.NPC[:2] + ([s for s in TR.NPC[2] if s[0] not in (b"PRPS", b"AIDT", b"CNAM", b"EDCT")] + [
                (b"PRPS", b""), (b"AIDT", bytes(7)), (b"CNAM", bytes(4)), (b"EDCT", b"\0")],) + TR.NPC[3:]
            wild = [(t, b"", [(b"EDID", sfplugin.zs(n))], 0x900 + k) for k, (t, n) in enumerate((
                (b"FLST", CP.WILD_COMBAT), (b"FLST", CP.WILD_DEFAULT), (b"CLAS", CP.WILD_CLASS),
                (b"KYWD", CP.WILD["tame"].keyword)))]
            with mock.patch.object(sfplugin, "records", lambda _p, types: [
                    r for r in [TR.RACE, TR.SKIN, TR.ADDON, npc] + wild if r[0] in types]), \
                    mock.patch.object(sfplugin, "header_info", lambda _p: {"hedr_version": 0.96, "form_version": 555}):
                self.assertEqual(B.main(["--skyrim-data", d, "--starfield-data", d, "--calumi", "x.dll", "--out", own,
                                         "--own-race"]), 0)
                # a clip under a tag of our own, and a branch behind the flyer graph's rig switch playing it
                import dataclasses
                flyer = dataclasses.replace(CHICKEN, own_clips=[("S2S_Hop", "idle", "MT_Idle"), (
                    "TurnInPlace_Left90", "mantaa/turninplace_left90", "MT_Idle")], rig_graph={
                    "graph": "Creature_Flying", "bank_blend": [0, 1], "pitch_blend": [0, 2],
                    "flight": {"RunForward": [["S2S_Hop", "S2S_Hop", "S2S_Hop"]] * 3}})
                rig_out = os.path.join(d, "S2S Chicken Rig")
                with mock.patch.object(CP, "load_dir", lambda _d: {"chicken": flyer}):
                    self.assertEqual(B.main(["--skyrim-data", d, "--starfield-data", d, "--calumi", "x.dll",
                                             "--out", rig_out, "--own-race"]), 0)
                with open(os.path.join(rig_out, "creature_build.json")) as fh:
                    rrep = json.load(fh)
                self.assertEqual(rrep["table_clips"], {"folder": "actors\\s2s\\chicken\\animations",
                                                       "clips": ["S2S_Hop", "TurnInPlace_Left90"]})
                manta = likes["TurnInPlace_Left90"]                 # MantaA's descriptor: retagged, its sound dropped
                self.assertIn(b"<tag>TurnInPlace_Left90</tag>", manta)
                self.assertIn(b"SetOrientBegin", manta)
                self.assertIn(b"Turn Animation", manta)
                self.assertNotIn(b"NPC_MantaA_Move_Long", manta)
                self.assertNotIn(b"NPC_MantaA", likes["S2S_Hop"] or b"")
                self.assertEqual(rrep["own_clips"][0]["skyrim"],
                                 "meshes\\actors\\ambient\\chicken\\animations\\mt_idle.hkx")
                for ext in (".af", ".afx"):
                    rel = B.own_paths(CHICKEN)["anims"] + "S2S_Hop" + ext
                    self.assertTrue(os.path.isfile(os.path.join(rig_out, *rel.split("/"))), rel)
                self.assertIn(b"<tag>S2S_Hop</tag>", likes["S2S_Hop"])     # the idle's descriptor, retagged
                self.assertIn(b"<filename>S2S_Hop.af</filename>", likes["S2S_Hop"])
                gdir = os.path.join(rig_out, *G.GRAPH_DIR.strip("/").split("/"))
                with open(os.path.join(gdir, "creature_flying.agx"), "rb") as fh:
                    parent = fh.read().decode()
                self.assertIn("<name>Actors\\S2S\\Chicken\\Animations</name>", parent)
                self.assertIn("<value>S2S_Chicken_Flying</value>", parent)
                with open(os.path.join(gdir, "s2s_chicken_flying.agx"), "rb") as fh:
                    child = fh.read().decode()
                self.assertIn("Graphs\\S2S_Chicken_Flying.agx</Name>", child)
                self.assertEqual(child.count("<value>S2S_Hop</value>"), 9)
                self.assertEqual(rrep["graphs"]["flight_trees"], {"RunForward": 1})
                self.assertEqual(rrep["graphs"]["rig_input"], "Actors\\S2S\\Chicken\\Animations")
            with open(os.path.join(own, "creature_build.json")) as fh:
                orep = json.load(fh)
            mine = B.own_paths(CHICKEN)
            for rel in (mine["skeleton"], mine["rig"], mine["model"], mine["anims"] + "Idle.af",
                        mine["anims"] + "Death_Right01.af"):
                self.assertTrue(rel.startswith("meshes/actors/s2s/chicken/"), rel)
                self.assertTrue(os.path.isfile(os.path.join(own, *rel.split("/"))), rel)
            self.assertFalse(os.path.isdir(os.path.join(own, "meshes", "actors", "critter")))
            self.assertEqual(orep["clips_idle_filled"], [])                     # deaths get a fall-over instead
            death = next(c for c in orep["clips"] if c["descriptor"].endswith("death_right01.afx"))
            self.assertEqual(death["skyrim"], "death:1")
            self.assertTrue(os.path.isfile(os.path.join(own, B.PLUGIN)))
            self.assertIn("S2S_ChickenRace", orep["plugin"]["form_ids"])
        # the rig is made first (no rig_path), then every clip is written against it (first run: calls 0-1)
        self.assertEqual([c[2] is None for c in calls[:2]], [True, False])
        self.assertTrue(calls[1][2].endswith("skeleton.rig"))
        self.assertEqual(calls[1][:2], ("Idle", ["Root", "COM", "HEAD"]))
        self.assertTrue(calls[0][4].endswith("critter_vanilla.rig"))          # the rig takes the critter's package
        self.assertIsNone(calls[1][4])
        self.assertEqual(rep["bind_vs_rig_m_deg"], {"COM": [0.0, 0.0], "HEAD": [0.0, 0.0]})
        self.assertEqual(rep["rig"]["com_rest_m"], [0.0, 0.0, round(10 * U, 4)])
        self.assertTrue(any("template's (critter) own" in n for n in rep["notes"]))
        self.assertIn("Starfield meshes/actors/critter/animations/walkforward.afx", rep["clips_missing"])
        self.assertEqual(rep["skyrim_shader"]["double_sided"], False)
        self.assertTrue(any("rig fields not set" in n for n in rep["notes"]))  # the fake rig is not CALUMI's layout
        self.assertNotIn("back_faces_added", rep["skyrim_shader"])

    def test_main_list_and_refusals(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(B.main(["--list"]), 0)
        self.assertIn("creature chicken (slot 0)", buf.getvalue())
        self.assertIn("template quadrupeda", buf.getvalue())
        base = ["--skyrim-data", "s", "--starfield-data", "f", "--calumi", "c", "--out", "o"]
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):                     # no vanilla QuadrupedA NPC to show it in place
                B.main(base + ["--creature", "wolf"])
            with self.assertRaises(SystemExit):                     # several in place would overwrite each other
                B.main(base + ["--creature", "chicken", "--creature", "wolf"])
            with self.assertRaises(SystemExit):
                B.main(base + ["--creature", "dragon"])

    def test_combat_events(self):
        anns = [{"time": 0.033, "text": "NPCWolfAttackA"}, {"time": 0.2, "text": "weaponSwing"},
                {"time": 0.267, "text": "preHitFrame"}, {"time": 0.433, "text": "HitFrame"},
                {"time": 0.5, "text": "FootFront"}]
        self.assertEqual([a["text"] for a in B.combat_events(anns)], ["weaponSwing", "preHitFrame", "HitFrame"])
        self.assertEqual(B.combat_events(None), [])

    def test_skyrim_graph_clip_events(self):
        # a clip of a translated Skyrim graph keeps the annotations naming a graph event and the graph's triggers
        anns = [{"time": 0.1, "text": "FlapThrustBegin"}, {"time": 0.2, "text": "SoundPlay.Wing"},
                {"time": 0.3, "text": "HitFrame"}]
        self.assertEqual([a["text"] for a in B.combat_events(anns, ("flapthrustbegin",))], ["FlapThrustBegin", "HitFrame"])
        self.assertEqual(B.graph_clip_events(["Flap", "2_KillActor", "2_SoundPlay.X", "SoundPlay.Y", "", "BeginLand"]),
                         ["BeginLand", "Flap"])
        trig = [{"time": -0.167, "text": "AllowFlapExit_Begin", "relative_to_end": True},
                {"time": 0.0, "text": "FeatherEnd", "relative_to_end": False},
                {"time": 5.0, "text": "Late", "relative_to_end": False}]
        self.assertEqual(B.clip_trigger_events(trig, 1.0), [{"time": 0.833, "text": "AllowFlapExit_Begin"},
                                                            {"time": 0.0, "text": "FeatherEnd"},
                                                            {"time": 1.0, "text": "Late"}])

    def test_guess_com(self):
        sk = retarget.Rig(["NPC Root [Root]", "Canine_COM", "Spine", "Leg", "Camera"], [-1, 0, 1, 1, 0],
                          [(0, 0, 0)] * 5, [(0, 0, 0, 1)] * 5)
        self.assertEqual(B.guess_com(sk), "Canine_COM")

    def test_own_graphs_wrap_ref(self):
        """--own-graph chickenc=wrap-ref on a synthetic critter chain: the wrapper merges a plain ref to our renamed
        copy first and the wrapped vanilla graph after it; its tolink lists both, so the CK indexes the copy."""
        from fo4sf import graph_fork as G
        name = "<Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\{}.agx</Name>\r\n"
        row = ("\t\t<row>\r\n\t\t\t<prop> <type>2</type> <value>{}</value> </prop>\r\n\t\t\t<prop> <type>{}</type> "
               "<value>{}</value> </prop>\r\n\t\t</row>\r\n")

        def node(kind, body, links=()):
            ins = "".join(f"\t<input> <name>Input{i}</name> <id>{i}</id> <idx>{i - 1}</idx>\r\n\r\n\t\t<link>\r\n"
                          f"\t\t\t<node>{n}</node> <output>0</output> <hidden>False</hidden>\r\n\t\t</link>\r\n"
                          " </input>\r\n" for i, n in enumerate(links, 1))
            out = f"\t<output> <name>Out</name> <id>{len(links) + 1}</id> <idx>0</idx>\r\n </output>\r\n" if links else ""
            return f"<node>\r\n\t<node_type>{kind}</node_type>\r\n\t<guid>g-{kind}</guid>\r\n{ins}{out}{body}</node>\r\n"

        def graph(stem, *nodes):
            return ("<root>\r\n" + name.format(stem) + "".join(nodes) + "</root>\r\n").encode()

        def ref(target, wrapped="False"):
            return node("NT_GRAPH_REF", row.format("Graph Ref", 2, target) + row.format("Wrapped Graph", 3, wrapped))

        files = {
            "Critter_Root": graph("Critter_Root", node("NT_SWAP_GRAPH", row.format("", 2, "Critter_NonStrafing.agx"))),
            "Critter_NonStrafing": graph("Critter_NonStrafing", ref("Critter_NonStrafing_Pathing"),
                                         node("NT_ANIMATION_NODE", row.format("TagName", 2, "Idle"))),
            "Critter_NonStrafing_Pathing": graph("Critter_NonStrafing_Pathing",
                                                 ref("Critter_NonStrafing_IdleLocomotion")),
            "Critter_NonStrafing_IdleLocomotion": graph(
                "Critter_NonStrafing_IdleLocomotion", node("NT_ANIMATION_NODE", row.format("TagName", 2, "WalkForward")),
                node("NT_ANIMATION_NODE", row.format("TagName", 2, "RunForward"))),
            "Critter_Wrapping_FloaterA": graph(
                "Critter_Wrapping_FloaterA", ref("Critter_Strafing", "True"), node("NT_ASSIGN_VARIABLE", ""),
                node("NT_ASSIGN_VARIABLE", ""), node("NT_MERGE_NODE", "", (1, 2, 3))),
        }
        by_key = {G.key_of(k): v for k, v in files.items()}
        written, rep = {}, {}
        prof = CP.load(os.path.join(B.PROFILES, "chickenc.json"))
        B.own_graphs(prof, by_key.__getitem__, written.__setitem__, rep, ("WalkForward", "RunForward"), "wrap-ref")
        self.assertEqual(written[G.tolink_key("S2S_ChickenC_Wrapping")],
                         b"Critter_NonStrafing.agx\nS2S_ChickenC_Critter_NonStrafing.agx\n")
        w = written[G.key_of("S2S_ChickenC_Wrapping")].decode()
        spans = G.top_nodes(w)
        merge = w[spans[-1][0]:spans[-1][1]]
        self.assertEqual(re.findall(r"<node>(\d+)</node>", merge), ["4", "2", "3", "1"])
        self.assertIn("<value>S2S_ChickenC_Critter_NonStrafing</value>", w[spans[3][0]:spans[3][1]])
        self.assertIn("<value>Critter_NonStrafing</value>", w[spans[0][0]:spans[0][1]])     # wrapped: vanilla
        self.assertEqual(rep["graphs"]["tags_swapped"], {"S2S_ChickenC_Critter_NonStrafing_IdleLocomotion": 2})
        # wrap-own: the same, but the wrapped ref stays out of the merge (our copy alone makes the pose)
        written, rep = {}, {}
        B.own_graphs(prof, by_key.__getitem__, written.__setitem__, rep, None, "wrap-own")
        w = written[G.key_of("S2S_ChickenC_Wrapping")].decode()
        spans = G.top_nodes(w)
        self.assertEqual(re.findall(r"<node>(\d+)</node>", w[spans[-1][0]:spans[-1][1]]), ["4", "2", "3"])
        self.assertIn("Wrapped Graph", w[spans[0][0]:spans[0][1]])                          # the slot's ref stays
        self.assertEqual(written[G.tolink_key("S2S_ChickenC_Wrapping")],
                         b"Critter_NonStrafing.agx\nS2S_ChickenC_Critter_NonStrafing.agx\n")
        self.assertEqual(rep["graphs"]["output"], "graph ref S2S_ChickenC_Critter_NonStrafing only")
        # wrap-switch: wrapped ref (1), assigns (2, 3), our ref (4), event switch (5: ours default, wrapped on an
        # event), merge (6) with the switch as Input1
        written, rep = {}, {}
        B.own_graphs(prof, by_key.__getitem__, written.__setitem__, rep, None, "wrap-switch")
        w = written[G.key_of("S2S_ChickenC_Wrapping")].decode()
        spans = G.top_nodes(w)
        kinds = [w[s:e].split("<node_type>")[1].split("<")[0] for s, e in spans]
        self.assertEqual(kinds, ["NT_GRAPH_REF", "NT_ASSIGN_VARIABLE", "NT_ASSIGN_VARIABLE", "NT_GRAPH_REF",
                                 "NT_SWITCH_NODE", "NT_MERGE_NODE"])
        sw = w[spans[4][0]:spans[4][1]]
        self.assertEqual(re.findall(r"<node>(\d+)</node>", sw), ["4", "1"])
        self.assertEqual(re.findall(r"<input> <name>(\w+)</name>", sw), ["S2SOwn", "S2SVanilla"])
        self.assertIn("<value>Event</value> <listindex>0</listindex>", sw)
        self.assertIn("<value>Do Nothing</value> <listindex>0</listindex>", sw)              # tags left alone
        rows = re.findall(r"<row>(.*?)</row>", sw.split("<property_sheet>")[2], re.S)
        self.assertEqual([re.findall(r"<value>([^<]*)</value>", r) for r in rows],
                         [["S2SOwn", "True", "False", "0", "", "S2S_OwnGraphStart"],
                          ["S2SVanilla", "False", "False", "1", "", "S2S_VanillaGraphStart"]])
        self.assertEqual(re.findall(r"<node>(\d+)</node>", w[spans[5][0]:spans[5][1]]), ["5", "2", "3"])
        new = [re.search(r"<guid>([^<]*)</guid>", w[s:e]).group(1) for s, e in spans[3:5]]  # our ref, the switch
        self.assertEqual(len(set(new)), 2)
        self.assertFalse(any(g.startswith("g-") for g in new))                                # guids of their own
        # embed-switch: no copies; node 4 an embedded blend tree holding one animation node (Death_Left01) in a
        # graph of its own; the switch and merge as wrap-switch; top_nodes does not see the inner node
        written, rep = {}, {}
        B.own_graphs(prof, by_key.__getitem__, written.__setitem__, rep, None, "embed-switch")
        self.assertEqual(sorted(written), [G.key_of("S2S_ChickenC_Wrapping"), G.tolink_key("S2S_ChickenC_Wrapping")])
        self.assertEqual(written[G.tolink_key("S2S_ChickenC_Wrapping")], b"Critter_NonStrafing.agx\n")
        w = written[G.key_of("S2S_ChickenC_Wrapping")].decode()
        spans = G.top_nodes(w)
        kinds = [w[s:e].split("<node_type>")[1].split("<")[0] for s, e in spans]
        self.assertEqual(kinds, ["NT_GRAPH_REF", "NT_ASSIGN_VARIABLE", "NT_ASSIGN_VARIABLE", "NT_BLEND_TREE_EMBEDDED",
                                 "NT_SWITCH_NODE", "NT_MERGE_NODE"])
        tree = w[spans[3][0]:spans[3][1]]
        self.assertEqual(tree.count("<graph>"), 1)
        self.assertIn("<value>S2S_ChickenC_Own</value>", tree)
        inner = tree.split("<graph>")[1]
        self.assertIn("<node_type>NT_ANIMATION_NODE</node_type>", inner)
        self.assertIn("<value>Death_Left01</value>", inner)
        self.assertNotIn("g-NT_ANIMATION_NODE", inner)                                      # a guid of its own
        self.assertEqual(re.findall(r"<node>(\d+)</node>", w[spans[4][0]:spans[4][1]]), ["4", "1"])
        # embed-merge: the wrapped ref keeps Input1, the blend tree is merged last (the revolver wrapper's order)
        written, rep = {}, {}
        B.own_graphs(prof, by_key.__getitem__, written.__setitem__, rep, None, "embed-merge")
        w = written[G.key_of("S2S_ChickenC_Wrapping")].decode()
        spans = G.top_nodes(w)
        self.assertEqual([w[s:e].split("<node_type>")[1].split("<")[0] for s, e in spans][3:],
                         ["NT_BLEND_TREE_EMBEDDED", "NT_MERGE_NODE"])
        self.assertEqual(re.findall(r"<node>(\d+)</node>", w[spans[4][0]:spans[4][1]]), ["1", "2", "3", "4"])
        self.assertIn("<value>Death_Left01</value>", w)                                     # the default clip
        # embed_tag picks the embedded tree's clip (--embed-tag; the wolf's snarl), the default one gone
        written, rep = {}, {}
        B.own_graphs(prof, by_key.__getitem__, written.__setitem__, rep, None, "embed-merge", "Threat_Intimidate01")
        w = written[G.key_of("S2S_ChickenC_Wrapping")].decode()
        inner = w.split("<graph>")[1]
        self.assertIn("<value>Threat_Intimidate01</value>", inner)
        self.assertNotIn("Death_Left01", w)
        self.assertIn("Threat_Intimidate01", rep["graphs"]["output"])

    def test_quadrupeda_template_wraps(self):
        """QuadrupedA names its graph chain and a vanilla wrapper on the same root, so --own-graph works for the wolf
        (Creature_Root -> Creature_NonStrafing, wrapper Creature_Wrapping_SwimmerA)."""
        t = CP.TEMPLATES["quadrupeda"]
        self.assertEqual(t.graph_chain[:2], ("Creature_Root", "Creature_NonStrafing"))
        self.assertEqual(t.wrapper, "Creature_Wrapping_SwimmerA")


class ReuseTests(unittest.TestCase):
    """creature_build --reuse: the creatures not rebuilt come from an earlier build's reports, and that build's event
    fragment stays registered."""
    def test_reused_reports(self):
        import json
        import tempfile
        from types import SimpleNamespace as N
        with tempfile.TemporaryDirectory() as d:
            for name, rep in (("wolf", {"graph_paths": ["a"]}), ("bear", {"bound_m": [1, 2, 3]})):
                with open(os.path.join(d, f"creature_build.{name}.json"), "w") as fh:
                    json.dump(rep, fh)
            got = B.reused_reports(d, [N(name="wolf"), N(name="bear"), N(name="troll")])
            self.assertEqual(got, {"wolf": {"graph_paths": ["a"]}, "bear": {"bound_m": [1, 2, 3]}})   # troll: none

    def test_keep_events_from(self):
        import tempfile
        import creature_tables as T
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as mod:
            path = os.path.join(old, *T.EVENT_FRAGMENT.split("/"))
            os.makedirs(os.path.dirname(path))
            with open(path, "wb") as fh:
                fh.write(T.event_fragment(["FlightCruising"]))
            with open(os.path.join(mod, T.PLUGIN), "wb") as fh:
                fh.write(b"")
            from unittest import mock
            with mock.patch.object(T, "race_sets", lambda _p: {}), mock.patch.object(T, "shipped_sets", lambda _i: {}):
                T.write(mod, [], None, {}, {}, {}, keep_events_from=old)
            with open(os.path.join(mod, *T.EVENT_FRAGMENT.split("/")), "rb") as fh:
                self.assertIn(b"<name0>FlightCruising</name0>", fh.read())


class FlightEventTests(unittest.TestCase):
    def test_with_flight_event(self):
        afx = (b"<animation><tag>Idle</tag><filename>Idle.af</filename><events><event><frame>5</frame>"
               b"<name>FootLeft</name><payload></payload></event></events></animation>")
        rep = {}
        out = B.with_flight_event(afx, "meshes\\actors\\dragon\\animations\\MTIdle_Hover.hkx",
                                  {"mtidle_hover": "FlightHovering"}, rep)
        names = re.findall(rb"<frame>(\d+)</frame><name>(\w+)</name>", out)
        self.assertEqual(names, [(b"0", b"FlightHovering"), (b"5", b"FootLeft")])
        self.assertEqual(rep, {"flight_events": {"mtidle_hover": "FlightHovering"}})
        self.assertEqual(B.with_flight_event(afx, "a\\MTIdle.hkx", {"mtidle_hover": "FlightHovering"}, {}), afx)
        # a clip the translated Skyrim graph plays: its state sends the event, a frame-0 copy would repeat it (run 59)
        rep = {}
        self.assertEqual(B.with_flight_event(afx, "a\\MTLand45Approach.hkx", {"mtland45approach": "FlightLanding"}, rep,
                                             graph_plays=True), afx)
        self.assertEqual(rep, {"flight_events_from_graph": {"mtland45approach": "FlightLanding"}})
        # flight_event_of names those clips for the offsets table (creature_tables timed; run 62 lost them there)
        self.assertEqual(B.flight_event_of("a\\MTLand45Approach.hkx", {"mtland45approach": "FlightLanding"}),
                         "FlightLanding")
        self.assertIsNone(B.flight_event_of("a\\MTIdle.hkx", {"mtland45approach": "FlightLanding"}))


class BreathTests(unittest.TestCase):
    def test_fire_frames(self):
        # Skyrim's breath: the cast 0.333 s into the exhale, after a 31-frame inhale; a 2.4 s flame fired every 0.3 s
        self.assertEqual(B.fire_frames(31, 0.333, 2.4, 0.3, 122), [41, 50, 59, 68, 77, 86, 95, 104, 113])
        self.assertEqual(B.fire_frames(31, 0.333, 0.0, 0.3, 122), [41])
        self.assertEqual(B.fire_frames(31, 0.333, 2.4, 0.3, 100), [41, 50, 59, 68, 77, 86, 95])
        with self.assertRaises(ValueError):
            B.fire_frames(31, 2.0, 0, 0.3, 50)

    def test_breath_layer(self):
        qi = np.zeros((3, 2, 4))
        qi[..., 3] = 1
        qe = np.zeros((10, 2, 4))
        qe[..., 2] = 1                                                  # 180 degrees about z
        out = B.breath_layer(qi, qe, blend=4)
        self.assertEqual(out.shape, (13, 2, 4))
        np.testing.assert_allclose(out[:3], qi)
        np.testing.assert_allclose(out[7:], qe[4:])
        np.testing.assert_allclose(np.linalg.norm(out, axis=-1), 1)
        self.assertTrue(all(abs(out[3 + k, 0, 3]) > abs(out[4 + k, 0, 3]) for k in range(3)))   # eases toward qe


class CombatStyleTests(unittest.TestCase):
    def test_combat_styles(self):
        # the Starfield template by EditorID, Skyrim's flight section by EditorID, the creature's own object index
        import dataclasses
        from unittest import mock
        from fo4sf import sfplugin
        rec = lambda name, csfl: (b"CSTY", b"", [(b"EDID", sfplugin.zs(name))] + (  # noqa: E731
            [(b"CSFL", csfl)] if csfl else []), 1)
        files = {"Starfield.esm": [rec("cs_Flyer", b"s" * 32)],
                 "Skyrim.esm": [rec("csDragon", b"d" * 32), rec("csPlain", None)]}
        want = dataclasses.replace(CHICKEN, combat_style={"template": "CS_flyer", "skyrim": "csDragon"})
        with mock.patch.object(sfplugin, "records", lambda p, _t: files[os.path.basename(p)]):
            got = B.combat_styles([CHICKEN, dataclasses.replace(want, name="dragon")], "sf", "sky")
            self.assertEqual(got, {"dragon": (files["Starfield.esm"][0], b"d" * 32, want.style_object())})
            for side, name, msg in (("skyrim", "csNone", "no combat style csNone"), ("skyrim", "csPlain", "no flight")):
                with self.assertRaisesRegex(ValueError, msg):
                    B.combat_styles([dataclasses.replace(want, combat_style=dict(want.combat_style, **{side: name}))],
                                    "sf", "sky")
        self.assertEqual(B.combat_styles([CHICKEN], "nowhere", "nowhere"), {})      # none asked: no file read

    def test_wild_fields(self):
        # each kind's records by EditorID from Starfield.esm; a creature with its own combat style keeps it
        import dataclasses
        from unittest import mock
        from fo4sf import sfplugin
        rec = lambda t, name, fid, *more: (t, b"", [(b"EDID", sfplugin.zs(name)), *more], fid)  # noqa: E731
        flee = CP.WILD["prey"].reaction
        esm = [rec(b"FLST", CP.WILD_COMBAT, 1), rec(b"FLST", CP.WILD_DEFAULT, 2), rec(b"CLAS", CP.WILD_CLASS, 3),
               rec(b"KYWD", "ActorTypePrey", 4), rec(b"KYWD", "ActorTypePredator", 5),
               rec(b"CSTY", "cs_CCT_Flanking_Offensive", 6), rec(b"NPC_", flee, 7, (b"RDSA", b"r" * 160))]
        hare = dataclasses.replace(CHICKEN, name="hare", wild="prey")
        wolf = dataclasses.replace(CHICKEN, name="wolf", wild="predator")
        dragon = dataclasses.replace(wolf, name="dragon", combat_style={"template": "a", "skyrim": "b"})
        with mock.patch.object(sfplugin, "records", lambda _p, _t: esm):
            got = B.wild_fields([dataclasses.replace(CHICKEN, wild=""), hare, wolf, dragon], "sf")
            self.assertEqual(sorted(got), ["dragon", "hare", "wolf"])
            self.assertEqual(got["hare"], {"combat": 1, "default": 2, "class": 3, "keyword": 4, "style": None,
                                           "reaction": b"r" * 160})
            self.assertEqual((got["wolf"]["style"], got["wolf"]["reaction"], got["dragon"]["style"]), (6, None, None))
        with mock.patch.object(sfplugin, "records", lambda _p, _t: esm[:-1]):
            with self.assertRaisesRegex(ValueError, "no reaction radii"):
                B.wild_fields([hare], "sf")



class SkyrimGraphTests(unittest.TestCase):
    """creature_build.skyrim_graph on the synthetic behaviour file of test_skyrimbehavior (machine Locomotion, states
    Idle / Walk, clips IdleClip / WalkClip)."""
    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        from test_skyrimbehavior import graph
        data = graph()

        class Sky:
            def _read(self, path):
                return data
        self.sky = Sky()
        self.folder = "meshes\\actors\\beast\\"
        self.names = {self.folder + "behaviors\\beastbehavior.hkx"}
        self.vars = b"<root><table><entry><name0>Speed</name0><name1>Float</name1></entry></table></root>"

    def profile(self, **graph_spec):
        spec = dict({"hkx": "Behaviors/BeastBehavior.hkx", "machine": "Locomotion"}, **graph_spec)
        return CP.from_dict({"name": "beast", "template": "flyera", "form_slot": 0,
                             "rig_graph": {"graph": "Creature_Flying", "name": "S2S_Beast_Flying",
                                           "skyrim_graph": spec}})

    def test_clips_graphs_and_left_out(self):
        clips = {"idleclip": "meshes\\actors\\beast\\animations\\idle.hkx",
                 "idle": "meshes\\actors\\beast\\animations\\idle.hkx"}
        sg = B.skyrim_graph(self.profile(starts={"Locomotion": "Walk"}), self.sky, self.names, self.folder, clips,
                            set(), set(), variables_xtbl=self.vars)
        self.assertEqual(sg["main"], self.profile().edid_prefix + "_Locomotion")
        self.assertEqual(list(sg["graphs"]), [sg["main"]])
        self.assertEqual(sg["graphs"][sg["main"]]["nodes"][0]["tag"], "WalkClip")    # started where asked
        self.assertEqual(sg["clips"], [("IdleClip", "idle_flavor01", "idle")])        # one-shot: like_once
        self.assertEqual(sg["report"]["left_out"], {"WalkClip": "Skyrim has no Animations\\Walk.hkx"})
        self.assertEqual(sg["events"], ["moveStart"])
        self.assertEqual(sg["report"]["variables_held"], {})                     # Speed: Starfield has it

    def test_errors(self):
        with self.assertRaisesRegex(ValueError, "already a descriptor"):
            B.skyrim_graph(self.profile(), self.sky, self.names, self.folder, {"idle": "x"}, set(), {"idleclip"},
                           variables_xtbl=self.vars)
        with self.assertRaisesRegex(ValueError, "no state machine Nope"):
            B.skyrim_graph(self.profile(machine="Nope"), self.sky, self.names, self.folder, {}, set(), set(),
                           variables_xtbl=self.vars)
        with self.assertRaisesRegex(ValueError, "Skyrim has no"):
            B.skyrim_graph(self.profile(), self.sky, set(), self.folder, {}, set(), set(), variables_xtbl=self.vars)
        with self.assertRaisesRegex(ValueError, "anim_variables.xtbl not found"):
            B.skyrim_graph(self.profile(), self.sky, self.names, self.folder, {}, set(), set())

class SkyrimAttacksDefaultTests(unittest.TestCase):
    def test_off_unless_asked(self):
        """The Skyrim-range attack records stop a flyer's combat flight (runs 72 / 73): only with --skyrim-attacks."""
        import inspect
        self.assertIs(inspect.signature(B.plugin_entries).parameters["skyrim_attacks"].default, False)
        src = inspect.getsource(B.plugin_entries)
        self.assertIn("if skyrim_attacks else {}", src)
        main = inspect.getsource(B.main)
        self.assertIn("--skyrim-attacks", main)
        self.assertIn("a.skyrim_attacks,", main)

    def test_shouts_off_unless_asked(self):
        """The breath as a cast spell (creature_spells) is new and unproven in game: only with --skyrim-shouts."""
        import inspect
        self.assertIs(inspect.signature(B.plugin_entries).parameters["skyrim_shouts"].default, False)
        self.assertIn("if skyrim_shouts else {}", inspect.getsource(B.plugin_entries))
        main = inspect.getsource(B.main)
        self.assertIn("--skyrim-shouts", main)
        self.assertIn("a.skyrim_shouts, a.breath_weapon)", main)
        self.assertIs(inspect.signature(B.plugin_entries).parameters["breath_weapon"].default, False)


class BreathWeaponTests(unittest.TestCase):
    """drop_breath_weapons: a creature whose breath is Skyrim's shout carries no breath weapon (Skyrim's dragon carries
    nothing; run 84: the AI fired the weapon copy on the ground and never bit)."""

    @staticmethod
    def rec(fid, edid):
        return (b"WEAP", b"", [(b"EDID", edid.encode() + b"\0")], fid)

    def test_shout_creature_loses_its_breath_weapon(self):
        ranged = {"dragon": {"slot": 1, "items": [(0x17000D1A, 1), (0x17000D19, 1)], "melee": True},
                  "spider": {"slot": 1, "items": [(0x0100AAAA, 1)], "melee": True}}
        attacks = {"dragon": {"records": [self.rec(0x17000D18, "S2S_Dragon_Proj"), self.rec(0x17000D19, "S2S_Dragon_Ammo"),
                                          self.rec(0x17000D1A, "S2S_Dragon_Weapon"), self.rec(0x17000D1B, "S2S_Dragon_Unarmed")],
                              "items": [(0x17000D1A, 1), (0x17000D19, 1)], "unarmed": 0x17000D1B,
                              "changes": {"S2S_Dragon_Proj": ["p"], "S2S_Dragon_Ammo": ["a"], "S2S_Dragon_Weapon": ["w"],
                                          "S2S_Dragon_Unarmed": ["u"]}}}
        shouts = {"dragon": {"records": []}}
        done = B.drop_breath_weapons(ranged, attacks, shouts, {"dragon": (0x17000D1A, 0x17000D19)})
        self.assertEqual(done, ["dragon"])
        self.assertEqual(ranged["dragon"]["items"], [])
        self.assertEqual((ranged["dragon"]["slot"], ranged["dragon"]["melee"]), (1, True))   # the rest stays
        self.assertEqual(ranged["spider"]["items"], [(0x0100AAAA, 1)])                       # no shout: untouched
        self.assertEqual([r[3] for r in attacks["dragon"]["records"]], [0x17000D18, 0x17000D1B])  # projectile, bite
        self.assertEqual(sorted(attacks["dragon"]["changes"]), ["S2S_Dragon_Proj", "S2S_Dragon_Unarmed"])
        self.assertEqual(attacks["dragon"]["unarmed"], 0x17000D1B)
        self.assertEqual(B.drop_breath_weapons(ranged, attacks, shouts, {"dragon": (0x17000D1A, 0x17000D19)}), [])

    def test_without_attack_records_only_the_inventory_changes(self):
        ranged = {"dragon": {"items": [(0x0003CC1E, 1)]}}
        self.assertEqual(B.drop_breath_weapons(ranged, {}, {"dragon": {}}, {}), ["dragon"])
        self.assertEqual(ranged["dragon"]["items"], [])


if __name__ == "__main__":
    unittest.main()
