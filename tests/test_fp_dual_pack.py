"""scripts/armor/fp_dual_pack.py on synthetic names and folders (no game files)."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
import fp_dual_pack as P  # noqa: E402
import stance_plugin as SP  # noqa: E402


class FpDualPackTests(unittest.TestCase):
    def test_specs_name_the_vanilla_first_person_clips(self):
        specs, missing = P.replace_specs()
        self.assertEqual(missing, [])
        self.assertEqual(len(specs), len(P.DUAL_FP))
        self.assertIn("meshes\\actors\\character\\_1stperson\\animations\\dw1hm1hm_attackright.hkx::"
                      "meshes\\actors\\human\\_1stperson\\animations\\melee\\onehanded\\meleeattack_b.afx", specs)
        # every vanilla slot once
        vanilla = [v for v, _c in P.DUAL_FP]
        self.assertEqual(len(vanilla), len(set(vanilla)))

    def test_missing_skyrim_clips_keep_vanilla(self):
        have = [f"{P.SKY_FP}\\DW1HM1HMIdle.hkx".lower(), f"{P.SKY_FP}/1hm_attackright.hkx"]
        specs, missing = P.replace_specs(have)
        self.assertEqual([s.split("::")[1].rsplit("\\", 1)[1] for s in specs],
                         ["idle.afx", "meleeattack_a.afx", "relaxed_idle.afx"] +
                         [f"idle_flavor{n:02d}.afx" for n in range(1, 8)])
        self.assertIn("1hm_equip", missing)
        self.assertIn("dw1hm1hm_powerattack", missing)

    def test_clips_move_flat_into_the_dual_first_person_folder(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out:
            src = os.path.join(tmp, *P.VANILLA_FP.split("\\"))
            os.makedirs(src)
            for fn in ("idle.af", "idle.afx", "idle.events.json"):
                open(os.path.join(src, fn), "w").close()
            moved = P.move_into_stance(tmp, out)
            dst = os.path.join(out, "meshes", *SP.stance_folder("Dual", first_person=True).split("\\"))
            self.assertEqual(moved, ["idle.af", "idle.afx"])
            self.assertEqual(sorted(os.listdir(dst)), ["idle.af", "idle.afx"])
        self.assertEqual(P.dest_folder(), "meshes\\actors\\human\\_1stperson\\animations\\melee\\s2s_stances\\dual")


if __name__ == "__main__":
    unittest.main()
