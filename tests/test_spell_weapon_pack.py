"""The spell weapon's clip pack (scripts/magic/spell_weapon_pack.py): Skyrim clip per Starfield unarmed tag and the
hkx_to_af --replace values from a synthetic archive listing (no game files)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "magic"))
import spell_weapon_pack as P  # noqa: E402

B = "\\"


class SpellWeaponPackTests(unittest.TestCase):
    def test_clip_map(self):
        m = dict(P.clip_map("Right"))
        self.assertEqual(m["equip"], "mrh_equip")
        self.assertEqual({m[k] for k in ("unequip", "ready_unequip")}, {"mrh_unequip"})
        self.assertEqual((m["ready_idle"], m["ready_idle_taunt01"]), ("mrh_idle", "mrh_idle"))
        self.assertFalse([s for s in m if s.startswith("relaxed")])               # the sheathed clips stay vanilla
        self.assertEqual(m["ready_walkforward"], "mag_walkforward")
        self.assertEqual(m["ready_jogbackwardleft"], "mag_runbackwardleft")        # jog: Skyrim's run
        self.assertEqual(m["ready_runright"], "mag_runright")
        self.assertEqual(m["sprint"], "magic_sprintforward")
        self.assertEqual(dict(P.clip_map("Left"))["ready_idle"], "mlh_idle")
        stems = [s for s, _k in P.clip_map()]
        self.assertEqual(len(stems), len(set(stems)))                              # one clip per tag

    def test_clip_map_first_person(self):
        """1st-person unarmed tags have no mood prefix, four directions and no jog (Starfield - Animations.ba2)."""
        m = dict(P.clip_map("Right", first_person=True))
        self.assertEqual((m["equip"], m["unequip"], m["idle"], m["idle_flavor07"]),
                         ("mrh_equip", "mrh_unequip", "mrh_idle", "mrh_idle"))
        self.assertEqual((m["walkleft"], m["runbackward"], m["sprint"]),
                         ("mag_walkleft", "mag_runbackward", "magic_sprintforward"))
        self.assertFalse([s for s in m if s.startswith(("ready_", "relaxed")) or "jog" in s])
        self.assertEqual(len(m), 3 + 7 + 8 + 1)
        self.assertEqual(dict(P.clip_map("Left", first_person=True))["idle"], "mlh_idle")

    def test_first_person_args(self):
        args = P.cast_args("Right", first_person=True)
        self.assertEqual(args[3], "meshes" + B + "actors" + B + "character" + B + "_1stperson" + B + "animations" + B
                         + "mrh_release.hkx::" + P.cast_pack.FP_VANILLA_AFX + "::S2S_MRh_Release")
        unarmed, common = P.VANILLA_FOLDERS_FP[0], P.VANILLA_FOLDERS_FP[2]
        names = {f"{unarmed}{B}idle.afx", f"{common}{B}equip.afx", f"{P.VANILLA_FOLDERS[0]}{B}walkleft.afx"}
        reps, missing = P.replace_args([("idle", "mrh_idle"), ("equip", "mrh_equip"), ("walkleft", "mag_walkleft")],
                                       names, "x", first_person=True)
        self.assertEqual(reps, [f"{P.SKY_ANIMS_FP}{B}mrh_idle.hkx::{unarmed}{B}idle.afx",
                                f"{P.SKY_ANIMS_FP}{B}mrh_equip.hkx::{common}{B}equip.afx"])
        self.assertEqual(missing, ["walkleft"])                     # a 3rd-person descriptor is never used

    def test_cast_args_skyrim_clips_under_our_tags(self):
        args = P.cast_args("Right")
        self.assertEqual(len(args), 5)
        self.assertIn("mrh_release.hkx::" + P.cast_pack.VANILLA_AFX + "::S2S_MRh_Release", args[3])
        self.assertTrue(all(a.startswith(P.SKY_ANIMS) for a in args))

    def test_cast_descriptors_fire_event_on_release_only(self):
        import tempfile
        afx = (b"<root><is_state>0</is_state><tag>CastTarget</tag><filename>CastTarget.af</filename>"
               b"<rampout>7</rampout></root>")
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            rows = []
            for st in P.cast_pack.STATES:
                t = P.cast_pack.tag("Right", st)
                for ext, blob in ((".af", b"af"), (".afx", afx)):
                    with open(os.path.join(src, t + ext), "wb") as fh:
                        fh.write(blob)
                rows.append({"af": "C:" + B + "w" + B + t + ".af", "frames": 20})
            done = P.cast_descriptors(src, dst, rows, "Right")
            self.assertEqual(len(done), 5)
            rel = open(os.path.join(dst, "S2S_MRh_Release.afx"), "rb").read()
            idle = open(os.path.join(dst, "S2S_MRh_Idle.afx"), "rb").read()
            self.assertIn(b"SpellFireRightHand", rel)
            self.assertNotIn(b"SpellFireRightHand", idle)
            self.assertNotIn(b"bRightHandCasting", idle)

    def test_fragment_lists_the_spell_weapon_copies(self):
        files = P.cast_pack.fragment_files(("Right",), [P.stance_plugin.magic_folder("Right")])
        clips = files["meshes/animtextdata/fragments/S2SMagic/animations.txt"].decode().split("\r\n")
        folder = "Meshes" + B + P.stance_plugin.magic_folder("Right") + B
        self.assertIn(folder + "S2S_MRh_Release.afx", clips)
        self.assertIn("Meshes" + B + "actors" + B + "human" + B + "animations" + B + "melee" + B + "unarmed" + B
                      + "player" + B + "S2S_MRh_Release.af", clips)                   # cast_pack's own stay
        self.assertEqual(len([c for c in clips if c]), 20)                         # 5 states x 2 files x 2 folders

    def test_replace_args_player_folder_first(self):
        player, unarmed = P.VANILLA_FOLDERS
        names = {f"{player}{B}equip.afx", f"{unarmed}{B}equip.afx",               # both: the player's
                 f"{unarmed}{B}unequip.afx".upper(),                               # case-blind
                 f"{player}/ready_idle.afx".replace(B, "/")}                       # slashes
        pairs = [("equip", "mrh_equip"), ("unequip", "mrh_unequip"), ("ready_idle", "mrh_idle"),
                 ("ready_jogforwardleft", "mag_runforwardleft")]
        args, missing = P.replace_args(pairs, names, "x")
        self.assertEqual(args, [f"{P.SKY_ANIMS}{B}mrh_equip.hkx::{player}{B}equip.afx",
                                f"{P.SKY_ANIMS}{B}mrh_unequip.hkx::{unarmed}{B}unequip.afx",
                                f"{P.SKY_ANIMS}{B}mrh_idle.hkx::{player}{B}ready_idle.afx"])
        self.assertEqual(missing, ["ready_jogforwardleft"])


if __name__ == "__main__":
    unittest.main()
