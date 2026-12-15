"""fo4sf.af_writer: key reduction and descriptors (pure), and an optional CALUMI round trip when CALUMI_LIB points at
a CALUMI build (scripts/armor/build_calumi_linux.sh, or the Windows DLL); skipped otherwise."""
import math
import os
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import af_writer as AF  # noqa: E402


def qa(axis, deg):
    a = math.radians(deg) / 2
    ax = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.r_[ax * math.sin(a), math.cos(a)]


class AfWriterTests(unittest.TestCase):
    def test_keys_needed_linear_and_corner(self):
        lin = np.linspace(0, 1, 11)[:, None]
        self.assertEqual(AF._keys_needed(lin, 1e-6), [0, 10])
        corner = np.r_[np.linspace(0, 1, 6), np.linspace(0.8, 0, 5)][:, None]
        keys = AF._keys_needed(corner, 1e-6)
        self.assertIn(5, keys)
        self.assertEqual((keys[0], keys[-1]), (0, 10))

    def test_descriptor(self):
        r = ET.fromstring(AF.descriptor("IdleBook", "idlebook.af"))
        self.assertEqual((r.find("tag").text, r.find("filename").text, r.find("is_state").text),
                         ("IdleBook", "idlebook.af", "0"))

    def test_events_mapped_into_descriptor(self):
        mapped, rest = AF.map_events([{"time": 0.3, "text": "preHitFrame"}, {"time": 0.5, "text": "HitFrame"},
                                      {"time": 0.0, "text": "SoundPlay.WPNBowNockSD"}], 30.0)
        self.assertEqual(mapped, [(9, "PreHitFrame", ""), (15, "HitFrame", "")])
        self.assertEqual([r["text"] for r in rest], ["SoundPlay.WPNBowNockSD"])
        draw, _ = AF.map_events([{"time": 0.57, "text": "weaponDraw"}, {"time": 1.0, "text": "weaponSheathe"}], 30.0)
        self.assertEqual(draw, [(17, "WeaponDraw", ""), (30, "WeaponSheathe", "")])
        from fo4sf import agx
        d = agx.read_descriptor(AF.descriptor("MeleeAttack_A", "a.af", False, mapped, [("bDontAllowBlock", 0, 30)], 6))
        self.assertEqual((d["events"], d["variables"], d["rampout"]),
                         ([(9, "PreHitFrame", ""), (15, "HitFrame", "")], [("bDontAllowBlock", 0, 30)], 6))

    def test_refuses_output_inside_repo(self):
        with self.assertRaises(ValueError):
            AF.write("nolib", os.path.join(ROOT, "tmp_af"), "x", ["Root"], [-1], [[0, 0, 0]], [[0, 0, 0, 1]],
                     np.zeros((1, 1, 3)), np.tile([0, 0, 0, 1.0], (1, 1, 1)))

    def test_keys_are_relative_to_rest(self):
        rest_q = np.array([qa((0, 0, 1), 90), [0, 0, 0, 1.0]])
        rest_t = np.array([[0, 0, 1.0], [0.5, 0, 0]])
        key_q = np.array([[qa((1, 0, 0), 30), qa((0, 1, 0), -20)]])
        key_t = np.array([[[0, 0.1, -0.4], [0, 0, 0]]])
        loc_t, loc_q = AF.from_rest_relative(rest_t, rest_q, key_t, key_q)
        self.assertTrue(np.allclose(loc_t[0, 0], [0, 0.1, 0.6]))
        back_q, back_t = AF.rest_relative(rest_t, rest_q, loc_t, loc_q)
        self.assertTrue(np.allclose(back_q, key_q) and np.allclose(back_t, key_t))
        rest_only, _ = AF.rest_relative(rest_t, rest_q, rest_t[None], rest_q[None])   # rest pose -> identity keys
        self.assertTrue(np.allclose(np.abs(rest_only[..., 3]), 1))

    def test_af_frames_and_loop_sync(self):
        # the .af header's frame count (u16 at 44 after format word 5 at 40); with it, a loop's mid-cycle sync mark
        # stays mid-cycle (FlyerA's Idle: 27 frames, SyncRightFoot 13 -> 15 of our 31; without it, 30 = our last)
        head = bytearray(48)
        struct.pack_into("<HH", head, 40, 5, 75)
        struct.pack_into("<HH", head, 44, 27, 2)
        self.assertEqual(AF.af_frames(bytes(head)), 27)
        self.assertIsNone(AF.af_frames(b"\0" * 48))
        self.assertIsNone(AF.af_frames(None))
        idle = (b"<root>\r\n\t<is_state>1</is_state>\r\n\t<tag>Idle</tag>\r\n\t<filename>Idle.af</filename>\r\n\t<events>\r\n"
                b"\t\t<event><frame>0</frame><name>SyncLeftFoot</name><payload></payload></event>\r\n"
                b"\t\t<event><frame>13</frame><name>SyncRightFoot</name><payload></payload></event>\r\n"
                b"\t</events>\r\n</root>")
        guessed, _ = AF.retime_descriptor(idle, 30, "Idle.af")
        known, rep = AF.retime_descriptor(idle, 30, "Idle.af", old_last=26)
        frames = lambda x: [int(e.findtext("frame")) for e in ET.fromstring(x).iter("event")]  # noqa: E731
        self.assertEqual(frames(guessed), [0, 30])           # the old fault: mid-cycle mark on the last frame
        self.assertEqual(frames(known), [0, 15])
        self.assertFalse(rep["old_last_estimated"])

    def test_retime_keeps_every_hit_of_a_dual_attack(self):
        vanilla = (b"<root>\r\n\t<tag>MeleeAttack_A</tag>\r\n\t<filename>MeleeAttack_A.af</filename>\r\n\t<events>\r\n"
                   b"\t\t<event><frame>13</frame><name>WeaponSwing</name><payload></payload></event>\r\n"
                   b"\t\t<event><frame>15</frame><name>HitFrame</name><payload></payload></event>\r\n"
                   b"\t\t<event><frame>20</frame><name>AttackStateNextAttack</name><payload></payload></event>\r\n"
                   b"\t</events>\r\n</root>\r\n")
        own = [(27, "WeaponSwing", ""), (28, "WeaponSwing", ""), (31, "HitFrame", ""), (33, "HitFrame", "")]
        out, rep = AF.retime_descriptor(vanilla, 60, "A.af", old_last=40, own_events=own)
        names = [(e.findtext("name"), int(e.findtext("frame"))) for e in ET.fromstring(out).iter("event")]
        self.assertEqual([n for n in names if n[0] == "HitFrame"], [("HitFrame", 31), ("HitFrame", 33)])
        self.assertEqual([n for n in names if n[0] == "WeaponSwing"], [("WeaponSwing", 27), ("WeaponSwing", 28)])
        self.assertEqual(names[:4], [("WeaponSwing", 27), ("WeaponSwing", 28), ("HitFrame", 31), ("HitFrame", 33)])
        self.assertEqual(names[4][0], "AttackStateNextAttack")                # copies right after the original
        self.assertEqual(rep["events_added"], ["WeaponSwing x1", "HitFrame x1"])
        self.assertIn(b"\r\n", out)
        mapped, _ = AF.map_events([{"time": 0.5, "text": "weaponLeftSwing"}], 30)
        self.assertEqual(mapped, [(15, "WeaponSwing", "")])

    def test_retime_vanilla_descriptor(self):
        vanilla = (b"<root>\r\n\t<is_state>0</is_state>\r\n\t<tag>MeleeAttack01</tag>\r\n\t<filename>MeleeAttack01.af"
                   b"</filename>\r\n\t<rampout>9</rampout>\r\n\t<events>\r\n"
                   b"\t\t<event><frame>10</frame><name>HitFrame</name><payload></payload></event>\r\n"
                   b"\t\t<event><frame>4</frame><name>CameraShake</name><payload>0.8,0.1</payload></event>\r\n"
                   b"\t</events>\r\n\t<variables>\r\n\t\t<variable><name>bNoHeadTrack</name><start>0</start>"
                   b"<end>30</end></variable>\r\n\t</variables>\r\n</root>\r\n")
        out, rep = AF.retime_descriptor(vanilla, 60, "MeleeAttack01.af", own_events=[(42, "HitFrame", "")])
        self.assertEqual((rep["old_last"], rep["old_last_estimated"], rep["scale"]), (30, True, 2.0))
        self.assertEqual(rep["events_from_clip"], ["HitFrame"])
        root = ET.fromstring(out)
        frames = {e.findtext("name"): int(e.findtext("frame")) for e in root.iter("event")}
        self.assertEqual(frames, {"HitFrame": 42, "CameraShake": 17})         # ours / anchored on our hit (4 * 42 / 10)
        v = root.find("variables/variable")
        self.assertEqual((v.findtext("start"), v.findtext("end")), ("0", "60"))
        self.assertEqual((root.findtext("tag"), root.findtext("rampout")), ("MeleeAttack01", "9"))   # kept
        self.assertIn(b"\r\n", out)
        self.assertNotIn(b"\r\r", out)
        self.assertIn(b"<payload></payload>", out)                # as shipped: no self-closing empty elements
        out2, rep2 = AF.retime_descriptor(vanilla, 15, "X.af", old_last=60)    # known vanilla length: shorter clip
        self.assertEqual(ET.fromstring(out2).find("variables/variable").findtext("end"), "8")
        self.assertEqual(ET.fromstring(out2).findtext("filename"), "X.af")
        self.assertEqual(ET.fromstring(out2).findtext("rampout"), "2")             # blend-out scaled with it (9 / 4)
        slide = b"<root><filename>S.af</filename><rampout>29</rampout></root>"
        out3, _ = AF.retime_descriptor(slide, 26, "S.af", old_last=50)
        self.assertEqual(ET.fromstring(out3).findtext("rampout"), "15")             # 29 * 26 / 50
        out4, _ = AF.retime_descriptor(slide, 10, "S.af", old_last=10)
        self.assertEqual(ET.fromstring(out4).findtext("rampout"), "10")             # never past the last frame

    def test_retime_anchored_on_the_hit(self):
        vanilla = (b"<root><filename>A.af</filename><events>"
                   b"<event><frame>10</frame><name>PreHitFrame</name><payload></payload></event>"
                   b"<event><frame>15</frame><name>HitFrame</name><payload></payload></event>"
                   b"<event><frame>15</frame><name>CameraShake</name><payload>0.85</payload></event>"
                   b"<event><frame>35</frame><name>AttackStateNextAttack</name><payload></payload></event>"
                   b"</events><variables><variable><name>bFreeMovement</name><start>40</start><end>55</end>"
                   b"</variable></variables></root>")
        out, rep = AF.retime_descriptor(vanilla, 38, "A.af", old_last=55, hit_frame=13)
        self.assertEqual(rep["hit_anchor"], (15, 13))
        root = ET.fromstring(out)
        fr = [(e.findtext("name"), int(e.findtext("frame"))) for e in root.iter("event")]
        # before the hit: 13/15 of the vanilla frame; after: the rest mapped onto 13..38
        self.assertEqual(fr, [("PreHitFrame", 9), ("HitFrame", 13), ("CameraShake", 13),
                              ("AttackStateNextAttack", 26)])            # 13 + 20 * 25 / 40
        v = root.find("variables/variable")
        self.assertEqual((v.findtext("start"), v.findtext("end")), ("29", "38"))                          # 13 + 25 * 25 / 40
        _o, plain = AF.retime_descriptor(vanilla.replace(b"HitFrame</name>", b"Other</name>"), 38, "A.af",
                                         old_last=55, hit_frame=13)
        self.assertIsNone(plain["hit_anchor"])                     # no vanilla HitFrame: plain scaling
        _o, own = AF.retime_descriptor(vanilla, 38, "A.af", old_last=55, own_events=[(20, "HitFrame", "")],
                                       hit_frame=13)
        self.assertEqual(own["hit_anchor"], (15, 20))               # the clip's own HitFrame wins

    @unittest.skipUnless(os.environ.get("CALUMI_LIB"), "set CALUMI_LIB to a CALUMI build to run the round trip")
    def test_omitted_bones_get_no_track(self):
        q = np.tile([0, 0, 0, 1.0], (3, 3, 1))
        t = np.zeros((3, 3, 3))
        q[:, 2] = qa((0, 0, 1), 40)                                         # would tilt the "camera"
        with tempfile.TemporaryDirectory() as d:
            w = AF.write(os.environ["CALUMI_LIB"], d, "omit", ["Root", "Bone", "Camera"], [-1, 0, 0],
                         np.zeros((3, 3)), [[0, 0, 0, 1.0]] * 3, t, q, omit=("Camera", "Absent"))
            rb = AF.read_back(os.environ["CALUMI_LIB"], w["af"], w["rig"])
        self.assertEqual(w["omitted"], ["Camera"])
        self.assertNotIn("Camera", rb["bones"])
        self.assertIn("Bone", rb["bones"])

    @unittest.skipUnless(os.environ.get("CALUMI_LIB"), "set CALUMI_LIB to a CALUMI build to run the round trip")
    def test_round_trip_large_rotations(self):
        angles = [0, 60, 120, 150, 179, -170]
        q = np.zeros((len(angles), 3, 4))
        t = np.zeros((len(angles), 3, 3))
        q[:, 0] = [0, 0, 0, 1]
        q[:, 2] = [0, 0, 0, 1]
        for f, a in enumerate(angles):
            q[f, 1] = qa((1, 0, 0), a)
        t[:, 1] = [0, 0, 1]
        with tempfile.TemporaryDirectory() as d:
            w = AF.write(os.environ["CALUMI_LIB"], d, "probe", ["Root", "Bone", ""], [-1, 0, 1],
                         [[0, 0, 0], [0, 0, 1], [0, 0, 0]], [[0, 0, 0, 1]] * 3, t, q, tolerance=0.0)
            self.assertEqual((w["bones"], w["dropped_unnamed"]), (2, 1))   # the unnamed leaf is dropped
            rb = AF.read_back(os.environ["CALUMI_LIB"], w["af"], w["rig"])
            rig = AF.load_rig(os.environ["CALUMI_LIB"], w["rig"])           # the rig as the converter reads it
        self.assertEqual((rig["names"], rig["parents"]), (["Root", "Bone"], [-1, 0]))
        self.assertTrue(np.allclose(rig["t"][1], [0, 0, 1], atol=1e-5))
        self.assertTrue(np.allclose(np.abs(rig["q"][1]), [0, 0, 0, 1], atol=1e-5))
        for f, v in rb["rotations"]["Bone"]:
            v = np.array(v)
            self.assertLess(min(np.max(np.abs(v - q[f, 1])), np.max(np.abs(v + q[f, 1]))), 1e-3, (f, v))


class SoundEventTests(unittest.TestCase):
    def test_sound_events(self):
        """2026-11-20: Skyrim's SoundPlay.<name> -> a SoundPlay event with the name as payload (a Wwise event name,
        as Starfield's WPNGrenadeThrow); other annotations ignored."""
        ann = [{"time": 1.0, "text": "SoundPlay.NPCHumanBlacksmithHammer"}, {"time": 0.5, "text": "weaponSwing"},
               {"time": 0.2, "text": "soundplay.NPCHumanBlacksmithForgeTake "}, {"time": 0.3, "text": "SoundPlay."},
               {"time": 0.4, "text": "SoundStop.X"}]
        self.assertEqual(AF.sound_events(ann, 30.0), [(6, "SoundPlay", "NPCHumanBlacksmithForgeTake"),
                                                      (30, "SoundPlay", "NPCHumanBlacksmithHammer")])
        # 2026-11-20: written as <audios><audio><frame/><foley/> (the welder template's working sound), in order
        afx = AF.descriptor("Idle", "a.af", events=[(10, "AnimObjDraw", "x")])
        for f, _n, p in AF.sound_events(ann, 30.0)[::-1]:
            afx = AF.add_audio(afx, f, p)
        root = ET.fromstring(afx)
        got = [(int(a.findtext("frame")), a.findtext("foley")) for a in root.iter("audio")]
        self.assertEqual(got, [(6, "NPCHumanBlacksmithForgeTake"), (30, "NPCHumanBlacksmithHammer")])
        self.assertEqual([e.findtext("name") for e in root.iter("event")], ["AnimObjDraw"])
        welder = b"<root><tag>E</tag><audios><audio><frame>139</frame><foley>ITM_Microscope_Up</foley></audio>" \
                 b"</audios></root>"
        self.assertEqual(list(ET.fromstring(AF.drop_audios(welder)).iter("audio")), [])
        # the shipped order: events, audios, variables (an Idle with only variables gets both before them)
        idle = b"<root><is_state>1</is_state><tag>Idle</tag><variables><variable><name>v</name></variable>" \
               b"</variables></root>"
        out = AF.add_audio(AF.add_event(idle, 7, "AnimObjDraw", "x"), 7, "S")
        self.assertEqual([k.tag for k in ET.fromstring(out)], ["is_state", "tag", "events", "audios", "variables"])


class PluginEventTests(unittest.TestCase):
    ANN = [{"time": 0.5, "text": "PIE.@SGVI|MCO_nextattack|2"}, {"time": 0.2, "text": "MCO_WinOpen"},
           {"time": 0.3, "text": "HitFrame.$ES_Strikefly"}, {"time": 0.1, "text": "SoundPlay.WPNSwing"},
           {"time": 0.4, "text": "TKDR_IframeDuration"}, {"time": 0.6, "text": "animmotion 0 10 0"},
           {"time": 0.7, "text": "Collision_AttackStart"}, {"time": 0.8, "text": "weaponSwing"}]

    def test_skyrim_split(self):
        ev = AF.plugin_events(self.ANN, 30.0)
        self.assertEqual(ev, [(6, "MCO_WinOpen", ""), (9, "HitFrame", "$ES_Strikefly"),
                              (12, "TKDR_IframeDuration", ""), (15, "PIE", "@SGVI|MCO_nextattack|2"),
                              (21, "Collision_AttackStart", "")])

    def test_host(self):
        ev = AF.plugin_events(self.ANN, 30.0, host="S2S")
        self.assertEqual([n for _f, n, _p in ev], ["S2S"] * 5)
        self.assertIn((15, "S2S", "PIE.@SGVI|MCO_nextattack|2"), ev)

    def test_events_land_in_the_descriptor(self):
        afx = AF.descriptor("Attack", "a.af", events=[(3, "HitFrame", "")])
        for frame, name, payload in AF.plugin_events(self.ANN, 30.0):
            afx = AF.add_event(afx, frame, name, payload)
        root = ET.fromstring(afx)
        got = [(int(e.findtext("frame")), e.findtext("name"), e.findtext("payload") or "") for e in root.iter("event")]
        self.assertEqual(got[0], (3, "HitFrame", ""))
        self.assertIn((15, "PIE", "@SGVI|MCO_nextattack|2"), got)
        self.assertEqual([f for f, _n, _p in got], sorted(f for f, _n, _p in got))


class GroundFlagTests(unittest.TestCase):
    """Zero-g hosts reused for standing attacks (owner 2026-10-23: no root motion on them)."""
    ZG = (b"<root>\r\n\t<is_state>0</is_state>\r\n\t<tag>MeleeAttack03</tag>\r\n\t<filename>ZeroG_X.af</filename>\r\n"
          b"\t<rampout>9</rampout>\r\n\t<flags>\r\n\t\t<flag>Motion Driven</flag>\r\n\t</flags>\r\n"
          b"\t<events>\r\n\t</events>\r\n</root>")

    def flags(self, afx):
        import xml.etree.ElementTree as ET
        return [f.text for f in ET.fromstring(afx.decode()).iter("flag")]

    def test_zero_g_flag_swapped(self):
        from fo4sf import af_writer
        out = af_writer.ground_flags(self.ZG)
        self.assertEqual(self.flags(out), ["Allow Rotation"])
        self.assertIn(b"\r\n", out)
        self.assertIn(b"<tag>MeleeAttack03</tag>", out)

    def test_no_flags_and_kept_flags(self):
        from fo4sf import af_writer
        none = self.ZG.replace(b"\t\t<flag>Motion Driven</flag>\r\n", b"")
        self.assertEqual(self.flags(af_writer.ground_flags(none)), ["Allow Rotation"])
        missing = self.ZG.replace(b"\t<flags>\r\n\t\t<flag>Motion Driven</flag>\r\n\t</flags>\r\n", b"")
        out = af_writer.ground_flags(missing)
        self.assertEqual(self.flags(out), ["Allow Rotation"])
        self.assertLess(out.index(b"<rampout>"), out.index(b"<flags>"))
        power = self.ZG.replace(b"Motion Driven", b"Disable Foot IK")
        self.assertEqual(self.flags(af_writer.ground_flags(power)), ["Disable Foot IK", "Allow Rotation"])
        standing = self.ZG.replace(b"Motion Driven", b"Allow Rotation")
        self.assertEqual(self.flags(af_writer.ground_flags(standing)), ["Allow Rotation"])


class CopyPackageTests(unittest.TestCase):
    def test_copy_rig_package(self):
        calls = []

        class FakeL:
            p, b, error = object(), object(), "err"

            def fn(self, name, args, result):
                def f(*a):
                    calls.append((name, a))
                    return {"SFBGSRigPackage_BoneIsMappedC": lambda: a[1] in (b"Root", b"COM"),
                            "SFBGSRigPackage_GetBoneKeyC": lambda: {b"Root": 0, b"COM": 9}[a[1]],
                            "SFBGSRigPackage_AddBoneNameToMapC": lambda: True,
                            "SFBGSRigPackage_IsMannequinC": lambda: False,
                            "SFBGSRigPackage_GetHighPrecisionValueC": lambda: 2.5,
                            "SFBGSRigPackage_GetLowPrecisionValueC": lambda: 0.5}.get(name, lambda: True)()
                return f

            def require(self, ok, what=""):
                if not ok:
                    raise AF.CalumiError(what)
                return ok
        keys = AF.copy_rig_package(FakeL(), "SRC", "DST", ["Root", "COM", "Spine"])
        self.assertEqual(keys, {"Root": 0, "COM": 9})
        added = [a for n, a in calls if n == "SFBGSRigPackage_AddBoneNameToMapC"]
        self.assertEqual([(a[0], a[1], a[2]) for a in added], [("DST", 0, b"Root"), ("DST", 9, b"COM")])
        self.assertIn(("SFBGSRigPackage_SetPrecisionToCustomC", ("DST", 0.5, 2.5)), calls)
        self.assertIn(("SFBGSRigPackage_SetMannequinC", ("DST", False)), calls)


class DescriptorEditTests(unittest.TestCase):
    def test_breath_descriptor(self):
        # the vanilla ranged clip's descriptor as the breath's: its WeaponFire and sounds gone, Additive, our fires
        v = (b"<root>\n\t<is_state>0</is_state>\n\t<tag>FireSingle_Mouth1</tag>\n\t<filename>FireSingle_Mouth1.af</filename>"
             b"\n\t<events>\n\t\t<event><frame>25</frame><name>WeaponFire</name><payload>5</payload></event>\n\t</events>"
             b"\n\t<audios>\n\t\t<audio><frame>25</frame><foley>NPC_QuadA_Swing</foley></audio>\n\t</audios>\n</root>")
        out = AF.add_flags(AF.drop_events(AF.drop_audios(v), "WeaponFire"), ["Additive"])
        out = AF.add_event(AF.add_event(out, 41, "WeaponFire", "5"), 50, "WeaponFire", "5")
        root = ET.fromstring(out.decode("utf-8-sig"))
        self.assertEqual([c.tag for c in root], ["is_state", "tag", "filename", "flags", "events"])
        self.assertEqual([f.text for f in root.iter("flag")], ["Additive"])
        self.assertEqual([(e.findtext("frame"), e.findtext("payload")) for e in root.iter("event")], [("41", "5"), ("50", "5")])
        self.assertEqual(AF.add_flags(out, ["Additive"]).count(b"<flag>Additive</flag>"), 1)
        kept = AF.drop_events(v, "Other")
        self.assertIn(b"WeaponFire", kept)


if __name__ == "__main__":
    unittest.main()
