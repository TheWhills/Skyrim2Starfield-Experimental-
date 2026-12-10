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
