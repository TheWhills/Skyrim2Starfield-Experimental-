"""fo4sf.looksmenu and scripts/npc/looks_map.py (2026-12-07, owner: "Can we match the sliders, specially each shape
blend to what they do and apply them when needed ... Use my document as a map for that")."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))

from fo4sf import looksmenu  # noqa: E402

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


class MapTests(unittest.TestCase):
    def test_rows(self):
        import looks_map as M
        self.assertEqual(M.deltas({"a": 2.5, "b": 1.0}, {"a": 1.0, "b": 1.0, "c": 3.0}), {"a": 1.5, "b": 0.0})
        self.assertEqual(M.shown({"a": 0.1, "b": -2.0, "c": 0.5}), "b -2.0, c +0.5")
        self.assertEqual(M.shown({"a": 0.1}), "(under 0.3 everywhere)")

    def test_feature_fit_off_by_default(self):
        import face_fit as S
        a = S.arg_parser().parse_args(["--skyrim-data", "s", "--starfield", "f", "--out", "o"])
        self.assertFalse(a.feature_fit)
        self.assertTrue(S.arg_parser().parse_args(["--skyrim-data", "s", "--starfield", "f", "--out", "o",
                                                   "--feature-fit"]).feature_fit)


if __name__ == "__main__":
    unittest.main()
