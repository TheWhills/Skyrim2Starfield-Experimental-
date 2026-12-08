"""scripts/npc/eye_sclera.py (2026-11-30, owner: "in skyrim the entire eye is red, like even the white part")."""
import os
import struct
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import eye_sclera as E  # noqa: E402

Z = lambda t: t.encode() + b"\0"                                     # noqa: E731


class ScleraTests(unittest.TestCase):
    def test_coloured_or_not(self):
        human = (0.78, 0.74, 0.70)
        self.assertFalse(E.coloured(E.sclera_ratio((0.80, 0.75, 0.70), human)))       # a human white
        red = E.sclera_ratio((0.78, 0.12, 0.08), human)                              # Skyrim's DeepRed white
        self.assertTrue(E.coloured(red))

    def test_recoloured_keeps_shading(self):
        rgb = np.full((4, 4, 3), 200, np.uint8)
        rgb[0, 0] = (120, 120, 120)                                                   # a vein / shadow
        out = E.recoloured_sclera(rgb, (1.0, 0.2, 0.15))
        self.assertGreater(int(out[1, 1, 0]), 3 * int(out[1, 1, 1]))                  # red now
        self.assertLess(int(out[0, 0, 0]), int(out[1, 1, 0]))                         # the darker spot stays darker

    def test_material_and_part(self):
        tpl = {"Objects": [{"ID": "res:00000001:AAAA:BBBB", "Components": [{"Data": {"FileName":
               "Data\\Textures\\Actors\\human\\faces\\Eyes\\ScleraBlank_sk1_color.dds"}}]},
                           {"Components": [{"Data": {"FileName":
                            "Data\\Textures\\Actors\\human\\faces\\Eyes\\Iris_Brown_color.dds"}}]}]}
        m = E.eye_material(tpl, "S2S_EyeDarkElfDeepRed", "left", "textures/s2s/eyes/s2s_eyedarkelfdeepred_sclera_color.dds")
        self.assertEqual(m["Objects"][0]["Components"][0]["Data"]["FileName"],
                         "Data\\Textures\\s2s\\eyes\\s2s_eyedarkelfdeepred_sclera_color.dds")
        self.assertEqual(m["Objects"][1]["Components"][0]["Data"]["FileName"],
                         "Data\\Textures\\Actors\\human\\faces\\Eyes\\Iris_Brown_color.dds")   # the iris stays
        self.assertNotEqual(m["Objects"][0]["ID"], "res:00000001:AAAA:BBBB")
        self.assertEqual(E.side_of("S2S\\Races\\Dunmer\\Parts\\Human_Female_LeftEye_F.nif"), "left")
        rec = (b"HDPT", b"", [(b"EDID", Z("S2S_DunmerRace_Human_Female_LeftEye_F")), (b"FULL", Z("Left Eye")),
                              (b"MODL", Z("S2S\\Races\\Dunmer\\Parts\\Human_Female_LeftEye_F.nif")),
                              (b"PNAM", struct.pack("<I", 12)), (b"RNAM", struct.pack("<I", 0x01000B34))], 0x01000B79)
        subs = dict(E.hdpt_copy(rec, "S2S_EyeDarkElfDeepRed", "S2S\\Eyes\\x\\a.nif", 4, drop_full=False))
        self.assertEqual(subs[b"EDID"], Z("S2S_Eye_S2S_EyeDarkElfDeepRed_S2S_DunmerRace_Human_Female_LeftEye_F"))
        self.assertEqual(subs[b"MODL"], Z("S2S\\Eyes\\x\\a.nif"))
        self.assertEqual(subs[b"RNAM"], struct.pack("<I", 0x04000B34))       # the race plugin's list, its master index
        self.assertEqual(subs[b"PNAM"], struct.pack("<I", 12))
        self.assertNotIn(b"FULL", dict(E.hdpt_copy(rec, "x", "m.nif", 4, drop_full=True)))


class RightEyeTests(unittest.TestCase):
    def test_right_eye_takes_its_own_sclera(self):
        """2026-11-30, owner: "only one eye is right" - right_eye.mat's sclera set inherits left_eye.mat's (Parent),
        so a copy that only swaps named textures keeps vanilla's white on the right eye."""
        left = {"Objects": [{"ID": "res:00000010:AAAA:BBBB", "Components": [{"Type": "BSMaterial::MRTextureFile",
                "Index": 0, "Data": {"FileName": r"Data\Textures\Actors\human\faces\Eyes\ScleraBlank_sk1_color.dds"}}]}]}
        right = {"Objects": [{"ID": "res:00000020:AAAA:BBBB", "Parent": "res:00000010:AAAA:BBBB", "Components": []},
                             {"ID": "res:00000021:AAAA:BBBB", "Components": [{"Type": "BSMaterial::MRTextureFile",
                              "Index": 3, "Data": {"FileName": r"Data\Textures\x\right_eye_rough.dds"}}]}]}
        sets = E.sclera_sets(left)
        self.assertEqual(sets, {"res:00000010:AAAA:BBBB"})
        m = E.eye_material(right, "S2S_EyeDarkElf", "right", "textures/s2s/eyes/s2s_eyedarkelf_sclera_color.dds", sets)
        own = m["Objects"][0]
        self.assertEqual(own["Parent"], "res:00000010:AAAA:BBBB")
        self.assertEqual(own["Components"], [{"Data": {"FileName": r"Data\Textures\s2s\eyes\s2s_eyedarkelf_sclera_color.dds"},
                                              "Index": 0, "Type": "BSMaterial::MRTextureFile", "Version": 1}])
        with self.assertRaises(ValueError):          # nothing to swap and nothing inherited: an error, as before
            E.eye_material(right, "x", "right", "textures/a.dds")



class IrisMaterialTests(unittest.TestCase):
    def test_iris_fixed_sclera_kept(self):
        """2026-12-07 (owner on Skjor: "we'd need to convert the one eye first for his look"): the blind eye's material
        names its own iris; the sclera stays vanilla's; the right eye's inherited iris set gets the texture too."""
        iris = r"Data\Textures\Actors\human\faces\Eyes\Iris_Brown_color.dds"
        sclera = r"Data\Textures\Actors\human\faces\Eyes\ScleraBlank_sk1_color.dds"
        left = {"Objects": [{"ID": "res:00000001:AAAA:BBBB", "Components": [{"Type": "BSMaterial::MRTextureFile",
                "Index": 0, "Data": {"FileName": iris}}]},
                            {"ID": "res:00000002:AAAA:BBBB", "Components": [{"Type": "BSMaterial::MRTextureFile",
                             "Index": 0, "Data": {"FileName": sclera}}]}]}
        self.assertEqual(E.iris_sets(left), {"res:00000001:AAAA:BBBB"})
        m = E.eye_iris_material(left, "S2S_EyeBlind_Single", "left", "textures/s2s/eyes/s2s_eyeblind_single_color.dds")
        names = [o["Components"][0]["Data"]["FileName"] for o in m["Objects"]]
        self.assertEqual(names, [r"Data\Textures\s2s\eyes\s2s_eyeblind_single_color.dds", sclera])
        right = {"Objects": [{"ID": "res:00000020:AAAA:BBBB", "Parent": "res:00000001:AAAA:BBBB", "Components": []}]}
        r = E.eye_iris_material(right, "S2S_EyeBlind_Single", "right", "textures/s2s/eyes/b.dds", E.iris_sets(left))
        self.assertEqual(r["Objects"][0]["Components"][0]["Data"]["FileName"], r"Data\Textures\s2s\eyes\b.dds")


    def test_fixed_eye_has_no_iris_to_swap(self):
        """2026-12-07 (owner on the S2S Skjor Test: "he has both eyes"): the game's eye colour swapped the blind iris,
        so the blind eye's material is one layer showing its texture, with the vanilla iris set's normal and roughness,
        and inherits nothing from the eye material."""
        left = {"Objects": [{"ID": "res:00000001:AAAA:BBBB", "Components": [
            {"Type": "BSMaterial::MRTextureFile", "Index": 0, "Data": {"FileName": r"Data\Textures\E\Iris_Brown_color.dds"}},
            {"Type": "BSMaterial::MRTextureFile", "Index": 1, "Data": {"FileName": r"Data\Textures\E\left_eye_normal.dds"}},
            {"Type": "BSMaterial::MRTextureFile", "Index": 3, "Data": {"FileName": r"Data\Textures\E\left_eye_rough.dds"}}]}]}
        m = E.eye_fixed_material(left, "S2S_EyeBlind_Single", "left", "textures/s2s/eyes/s2s_eyeblind_single_color.dds")
        files = {c["Index"]: c["Data"]["FileName"] for o in m["Objects"] for c in o["Components"]
                 if c["Type"] == "BSMaterial::MRTextureFile"}
        self.assertEqual(files, {0: r"Data\Textures\s2s\eyes\s2s_eyeblind_single_color.dds",
                                 1: r"Data\Textures\E\left_eye_normal.dds", 3: r"Data\Textures\E\left_eye_rough.dds"})
        self.assertEqual(sum(1 for o in m["Objects"] for c in o["Components"] if c["Type"] == "BSMaterial::LayerID"), 1)
        self.assertNotIn("res:00000001:AAAA:BBBB", str(m))          # nothing inherited from the eye material
        self.assertNotIn("Iris_Brown", str(m))
        r = E.eye_fixed_material({"Objects": []}, "S2S_EyeBlind_Single", "right", "textures/s2s/eyes/b.dds")
        rfiles = {c["Index"]: c["Data"]["FileName"] for o in r["Objects"] for c in o["Components"]
                  if c["Type"] == "BSMaterial::MRTextureFile"}
        self.assertEqual(rfiles[0], r"Data\Textures\s2s\eyes\b.dds")
        self.assertEqual(rfiles[1], r"Data\Textures\Actors\human\faces\Eyes\left_eye_normal.dds")   # no template

if __name__ == "__main__":
    unittest.main()
