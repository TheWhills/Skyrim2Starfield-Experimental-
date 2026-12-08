"""fo4sf.facefeatures (2026-12-07, owner: "we still dont have a good way to match up shape blends, with sliders, with
face shape"): the same landmarks and features on a Skyrim and a Starfield head."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from fo4sf import facefeatures as FF  # noqa: E402


def ring(cx, cz, w, h, tilt_deg=0.0, n=12, y=0.09):
    """An eye's lid ring: an ellipse w x h (m) round (cx, cz), turned so its outer end (away from x = 0) is up."""
    a = np.linspace(-np.pi, np.pi, n, endpoint=False)
    x, z = w / 2 * np.cos(a), h / 2 * np.sin(a)
    t = np.radians(tilt_deg) * (np.sign(cx) or 1.0)
    return np.stack([cx + x * np.cos(t) - z * np.sin(t), np.full(n, y), cz + x * np.sin(t) + z * np.cos(t)], 1)


class LandmarkTests(unittest.TestCase):
    def test_normalise_to_the_eye_spacing(self):
        v = FF.normalise([[1.0, 0, 0], [3.0, 0, 0]], [[1.0, 0, 0], [3.0, 0, 0]])
        self.assertTrue(np.allclose(v, [[-FF.REF_EYE_SPACING / 2, 0, 0], [FF.REF_EYE_SPACING / 2, 0, 0]]))

    def test_ring_points(self):
        r = ring(-0.03, 0.0, 0.024, 0.010)
        p = FF.ring_points(r, np.arange(len(r)))
        self.assertAlmostEqual(p["outer"][0], -0.042)
        self.assertAlmostEqual(p["inner"][0], -0.018)
        self.assertAlmostEqual(p["top"][2], 0.005)
        self.assertTrue(np.allclose(p["centre"][[0, 2]], [-0.03, 0.0]))

    def test_skyrim_lid_ring_touches_the_eye(self):
        """Skyrim's heads have no eye holes: the lid ring is the head points on its eyes shape."""
        eye = np.vstack([ring(-0.03, 0, 0.026, 0.012, n=40, y=0.088), ring(0.03, 0, 0.026, 0.012, n=40, y=0.088)])
        head = np.vstack([ring(-0.03, 0, 0.026, 0.012, n=8, y=0.088),            # on the eye: the lid ring
                          ring(-0.03, 0, 0.040, 0.030, n=8, y=0.092),            # the lid skin around it
                          ring(0.03, 0, 0.026, 0.012, n=8, y=0.088)])
        left, right = FF.skyrim_lid_rings(head, eye)
        self.assertEqual(sorted(left.tolist()), list(range(8)))
        self.assertEqual(sorted(right.tolist()), list(range(16, 24)))


class FeatureTests(unittest.TestCase):
    def test_eye_features(self):
        L, R = ring(-0.03, 0.0, 0.024, 0.010, 5.0), ring(0.03, 0.0, 0.024, 0.010, 5.0)
        lm = {}
        for name, r in (("L", L), ("R", R)):
            for k, p in FF.ring_points(r, np.arange(len(r))).items():
                lm[f"eye{name}_{k}"] = p
            lm["brow" + name] = lm[f"eye{name}_top"] + [0, 0.015, 0.008]
        lm["mouthL"], lm["mouthR"] = np.array([-0.022, 0.09, -0.07]), np.array([0.022, 0.09, -0.07])
        f = FF.features(np.vstack([L, R]), lm)
        self.assertAlmostEqual(f["eye_tilt_deg"], 5.0, delta=0.5)
        self.assertAlmostEqual(f["eye_width"], 24.0, delta=0.5)
        self.assertAlmostEqual(f["eye_depth"], 15.0, delta=0.1)
        self.assertAlmostEqual(f["brow_height"], 8.0, delta=0.1)
        self.assertAlmostEqual(f["mouth_width"], 44.0)
        self.assertNotIn("nose_width", f)                 # no nose tip: left out, not guessed
        self.assertTrue(set(f) <= set(FF.FEATURES))


class SkyrimFeatureTests(unittest.TestCase):
    def test_no_eyes_says_so(self):
        from unittest import mock
        from fo4sf import childshape
        with mock.patch.object(childshape, "_facegen_head_and_eyes", return_value=None):
            with self.assertRaisesRegex(ValueError, "no head and eyes"):
                FF.skyrim_features(b"")


if __name__ == "__main__":
    unittest.main()
