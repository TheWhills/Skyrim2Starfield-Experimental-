"""fo4sf.featurefit and scripts/npc/feature_calibrate.py (2026-12-07, owner: "Whatever you think makes npcs look the
most similar to if they were in starfield and different from eachother"): synthetic maps and heads."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))

from fo4sf import featurefit as F  # noqa: E402


def sex_map():
    """Eyebrows down - up lowers the brow 3 mm at -1 and raises it 1 mm at +1; Eyes blends 1 and 2 narrow the eyes,
    blend 2 twice as much; a Neck slider (never fitted) and a left - right one (never fitted)."""
    return {"sliders": {
        "67 Eyebrows: down - up +1": {"id": 67, "section": "Eyebrows", "name": "down - up", "value": 1.0,
                                       "change": {"brow_height": 1.0}},
        "67 Eyebrows: down - up -1": {"id": 67, "section": "Eyebrows", "name": "down - up", "value": -1.0,
                                       "change": {"brow_height": -3.0}},
        "58 Neck: thin - thick +1": {"id": 58, "section": "Neck", "name": "thin - thick", "value": 1.0,
                                      "change": {"brow_height": -5.0}},
        "30 Eyes: left - right +1": {"id": 30, "section": "Eyes", "name": "Left - Right", "value": 1.0,
                                      "change": {"eye_width": -5.0}}},
        "blends": {"male_a_Eyes": {"section": "Eyes", "blend": 1, "change": {"eye_width": -1.0}},
                   "male_b_Eyes": {"section": "Eyes", "blend": 2, "change": {"eye_width": -2.0}},
                   "male_eu_yo1_Nose": {"section": "Nose", "blend": 5, "change": {"nose_width": 1.0}},
                   "male_af_yo1_Nose": {"section": "Nose", "blend": 7, "change": {"nose_width": 2.0}}}}


def linear_measure(base):
    """features of a head that answers exactly as sex_map says"""
    cols = F.Columns(sex_map(), list(F.TRUST))

    def measure(dials, blends):
        x = cols.x_of(dials, blends)
        r = cols.J @ x
        return {f: base[f] + float(r[i]) for i, f in enumerate(cols.features) if f in base}
    return measure


class SolveTests(unittest.TestCase):
    def test_capped_simplex(self):
        np.testing.assert_allclose(F.capped_simplex([0.2, -0.1, 0.3]), [0.2, 0.0, 0.3])
        w = F.capped_simplex([0.9, 0.8, 0.1])
        self.assertAlmostEqual(w.sum(), 1.0)
        self.assertTrue((w >= 0).all())
        np.testing.assert_allclose(w, [0.55, 0.45, 0.0])

    def test_columns_skip_neck_and_left_right(self):
        cols = F.Columns(sex_map(), ["brow_height", "eye_width"])
        self.assertEqual(sorted(k for k, kind in zip(cols.keys, cols.kinds) if kind == "slider"),
                         [(67, -1.0), (67, 1.0)])
        self.assertEqual(cols.blend_sets, {"Eyes": [2, 3], "Nose": [4, 5]})
        self.assertEqual(cols.values(np.array([0.0, 0.5, 0.3, 0.0, 0.0, 0.0])), ({67: -0.5}, {"male_a_Eyes": 0.3}))
        np.testing.assert_allclose(cols.x_of({67: -0.5}, {"male_a_Eyes": 0.3}), [0.0, 0.5, 0.3, 0.0, 0.0, 0.0])

    def test_blends_of_the_races_own_ethnicity(self):
        cols = F.Columns(sex_map(), ["nose_width"], "eu")
        self.assertEqual([k for k, kind in zip(cols.keys, cols.kinds) if kind == "blend"], ["male_eu_yo1_Nose"])
        self.assertEqual(F.blend_ethnicity("RedguardRace"), "af")
        self.assertEqual(F.blend_ethnicity("RedguardRaceVampire"), "af")
        self.assertEqual(F.blend_ethnicity("NordRace"), "eu")
        self.assertEqual(F.blend_ethnicity("DarkElfRace"), "eu")
        base = {f: 10.0 for f in F.TRUST}
        _d, blends, _r = F.fit(sex_map(), dict(base, nose_width=11.5), linear_measure(base), ethnicity="eu")
        self.assertTrue(set(blends) <= {"male_eu_yo1_Nose"})

    def test_brow_lowered_and_blends_share_100_percent(self):
        cols = F.Columns(sex_map(), ["brow_height", "eye_width"])
        x = F.solve(cols, {"brow_height": -1.5, "eye_width": -4.0}, weights={"brow_height": 1, "eye_width": 1},
                    l1=0.0, l2=0.0)
        dials, blends = cols.values(x)
        self.assertAlmostEqual(dials[67], -0.5, places=2)              # -1.5 mm: half of -1
        self.assertLessEqual(sum(blends.values()), 1.0 + 1e-6)          # the section's blends: at most 100 %
        self.assertAlmostEqual(blends.get("male_b_Eyes", 0), 1.0, places=2)   # -2 mm is the most they give

    def test_small_gaps_left_alone(self):
        cols = F.Columns(sex_map(), ["brow_height", "eye_width"])
        x = F.solve(cols, {"brow_height": -0.1, "eye_width": 0.0}, weights={"brow_height": 1, "eye_width": 1})
        self.assertEqual(cols.values(x), ({}, {}))


class FitTests(unittest.TestCase):
    def test_fit_closes_the_gap(self):
        base = {f: 10.0 for f in F.TRUST}
        target = dict(base, brow_height=8.5, eye_width=9.0)
        dials, blends, rep = F.fit(sex_map(), target, linear_measure(base))
        self.assertTrue(rep["applied"])
        self.assertLess(rep["rms_after"], rep["rms_before"])
        self.assertLess(dials[67], 0)
        self.assertTrue(blends)

    def test_nothing_when_nothing_to_do(self):
        base = {f: 10.0 for f in F.TRUST}
        dials, blends, rep = F.fit(sex_map(), dict(base), linear_measure(base))
        self.assertEqual((dials, blends), ({}, {}))
        self.assertFalse(rep["applied"])


class TargetTests(unittest.TestCase):
    def rows(self):
        rows = [{"race": "NordRace", "female": False, "f": {"brow_height": 10.0 + d}} for d in (-1, 0, 1)] * 4
        rows += [{"race": "NordRaceVampire", "female": False, "f": {"brow_height": 10.0}}]
        rows += [{"race": "OrcRace", "female": False, "f": {"brow_height": 20.0}}] * 2
        rows += [{"race": "KhajiitRace", "female": False, "f": {"brow_height": 50.0}}] * 12
        return rows

    def test_population_by_race(self):
        st = F.population_stats(self.rows())["male"]
        self.assertEqual(st["NordRace"]["brow_height"][2], 13)          # vampires with their race
        self.assertAlmostEqual(st["NordRace"]["brow_height"][0], 10.0)
        self.assertEqual(st["all"]["brow_height"][2], 15)               # not the Khajiit
        self.assertEqual(st["KhajiitRace"]["brow_height"][:2], [50.0, 0.0])
        self.assertEqual(F.population_stats(self.rows())["female"]["all"], {})

    def test_difference_from_race_average(self):
        st = F.population_stats(self.rows())["male"]
        t, why = F.target_of({"brow_height": 9.0}, st, "NordRace", {"brow_height": 11.0}, {"brow_height": 0.5})
        self.assertEqual(why["compared_with"], "NordRace")
        self.assertAlmostEqual(why["difference"]["brow_height"], -1.0)
        self.assertAlmostEqual(t["brow_height"], 11.0 + 0.5 - 1.0)

    def test_small_race_against_all_and_clipped(self):
        st = F.population_stats(self.rows())["male"]
        t, why = F.target_of({"brow_height": 100.0}, st, "OrcRace", {"brow_height": 11.0})
        self.assertEqual(why["compared_with"], "all")                   # 2 orcs: under MIN_FACES
        mean, sd, _n = st["all"]["brow_height"]
        self.assertAlmostEqual(why["difference"]["brow_height"], F.CLIP_SD * sd, places=2)

    def test_weights_by_spread(self):
        w = F.spreads_weights({"brow_height": [10.0, 2.0, 50], "jaw_width": [100.0, 10.0, 50]})
        self.assertAlmostEqual(w["brow_height"], 0.5)
        self.assertAlmostEqual(w["jaw_width"], F.TRUST["jaw_width"] / 10.0)


class CalibrateTests(unittest.TestCase):
    def test_offset_and_carried(self):
        import feature_calibrate as C
        dev = [-2.0, -1.0, 0.0, 1.0, 2.0]
        samples = [{"female": False, "dev": {"brow_height": d}, "moved": {"brow_height": 1.5 + 0.25 * d}}
                   for d in dev]
        cal = C.calibrate(samples)
        self.assertEqual(cal["male"]["brow_height"], {"offset": 1.5, "carried": 0.25, "faces": 5})
        self.assertEqual(cal["female"], {})
        self.assertEqual(C.line([1.0], [2.0]), (2.0, 0.0))


if __name__ == "__main__":
    unittest.main()
