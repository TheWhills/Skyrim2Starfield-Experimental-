"""fo4sf.looksmenu and face_fit.feature_sliders (2026-12-07, owner: "Can we match the sliders, specially each shape
blend to what they do and apply them when needed ... Use my document as a map for that")."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))

from fo4sf import facefit, looksmenu  # noqa: E402

Z = lambda t: t.encode() + b"\0"                                     # noqa: E731


def race_subs():
    subs = [(b"EDID", Z("HumanRace")), (b"MNAM", b""), (b"ANAM", Z("skeleton.nif")), (b"FNAM", b""),
            (b"MNAM", b""), (b"MPGN", Z("Eyes"))]
    subs += [(b"MPGM", Z(f"male_x{i}_Eyes")) for i in range(1, 10)]
    subs += [(b"MPGN", Z("Mouth")), (b"MPGM", Z("male_x1_Mouth")), (b"FNAM", b""), (b"MPGN", Z("Eyes")),
             (b"MPGM", Z("female_y1_Eyes")), (b"MPGM", Z("female_y2_Eyes"))]
    return subs


class MenuTests(unittest.TestCase):
    def test_sections_per_sex_in_order(self):
        m = looksmenu.menu_blends(race_subs())
        self.assertEqual(m["male"]["Eyes"], [f"male_x{i}_Eyes" for i in range(1, 10)])
        self.assertEqual(m["male"]["Mouth"], ["male_x1_Mouth"])
        self.assertEqual(m["female"], {"Eyes": ["female_y1_Eyes", "female_y2_Eyes"]})

    def test_owners_preset_numbers(self):
        """2 = blend 1 at 100 % ... 7 = blend 6, 8 = none, 9 = blend 7 ... 11 = blend 9."""
        self.assertEqual([looksmenu.preset_of(k) for k in range(1, 10)], [2, 3, 4, 5, 6, 7, 9, 10, 11])
        self.assertNotIn(looksmenu.NO_BLEND_PRESET, [looksmenu.preset_of(k) for k in range(1, 10)])
        with self.assertRaises(ValueError):
            looksmenu.preset_of(10)

    def test_label(self):
        m = looksmenu.menu_blends(race_subs())
        self.assertEqual(looksmenu.label("male_x7_Eyes", m, False), "Eyes shape blend 7 (preset 9)")
        self.assertEqual(looksmenu.label("female_y2_Eyes", m, True), "Eyes shape blend 2 (preset 3)")
        self.assertIsNone(looksmenu.label("male_x7_Eyes", m, True))


def slider_head():
    """A strip of 40 points; bone "eye" carries the first 20 fully, bone "lip" the rest."""
    v = np.stack([np.linspace(-0.02, 0.02, 40), np.zeros(40), np.zeros(40)], 1)
    w = np.zeros((40, 2))
    w[:20, 0] = 1.0
    w[20:, 1] = 1.0
    return facefit.Head(v, ["eye", "lip"], w, np.zeros((2, 3)), np.stack([np.eye(3)] * 2))


def slider(sid, region, name, bone, up):
    mx = np.zeros(9)
    mx[2] = up                                       # position z, file units (pos_unit 0.01 m)
    return facefit.Slider(sid, name, region, False, False, {bone: (-mx, mx)})


class MapTests(unittest.TestCase):
    def test_rows(self):
        import looks_map as M
        self.assertEqual(M.deltas({"a": 2.5, "b": 1.0}, {"a": 1.0, "b": 1.0, "c": 3.0}), {"a": 1.5, "b": 0.0})
        self.assertEqual(M.shown({"a": 0.1, "b": -2.0, "c": 0.5}), "b -2.0, c +0.5")
        self.assertEqual(M.shown({"a": 0.1}), "(under 0.3 everywhere)")

    def test_feature_sliders_off_by_default(self):
        import face_fit as S
        a = S.arg_parser().parse_args(["--skyrim-data", "s", "--starfield", "f", "--out", "o"])
        self.assertFalse(a.feature_sliders)


class FeatureSliderTests(unittest.TestCase):
    def test_kept_where_needed(self):
        import face_fit as S
        head = slider_head()
        sliders = [slider(31, "Eyes", "down - up", "eye", 0.2), slider(24, "Mouth", "down - up", "lip", 0.2),
                   slider(25, "Mouth", "Left - Right", "lip", 0.2), slider(76, "Mouth", "scale down - up", "lip", 0.2)]
        eyes_idx = np.arange(20)
        lips_idx = np.arange(20, 40)
        feats = {"eyes": (eyes_idx, head.vertices[eyes_idx] + [0, 0, 0.001], np.ones(20)),          # 1 mm low
                 "mouth": (lips_idx, head.vertices[lips_idx] + [0, 0, 0.0001], np.ones(20))}       # 0.1 mm
        D = np.zeros((1, 40, 3))
        D[0, :20, 2] = 0.0005
        dials, blends, rep = S.feature_sliders(head, sliders, head.vertices, feats,
                                               (["male_x1_Eyes"], D, ["Eyes"]),
                                               looksmenu.menu_blends(race_subs()), False, 1e-6)
        self.assertTrue(rep["Eyes"]["applied"])
        self.assertFalse(rep["Mouth"]["applied"])                  # 0.1 mm off: not needed
        self.assertIn("31", dials)
        self.assertNotIn("24", dials)                              # mouth: not needed, and down - up never fitted
        self.assertNotIn("25", dials)                              # no left - right sliders
        self.assertNotIn("Mouth: down - up", rep["Mouth"]["sliders"])
        self.assertLess(rep["Eyes"]["rms_after_mm"], 0.05)
        self.assertTrue(set(blends) <= {"male_x1_Eyes"})
        for k in rep["Eyes"]["shape_blends"]:
            self.assertTrue(k.startswith("Eyes shape blend 1 (preset 2)"))


if __name__ == "__main__":
    unittest.main()
