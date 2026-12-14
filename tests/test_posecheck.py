"""fo4sf.posecheck: skin coming out through the gear in a seated pose (owner 2026-12-14: Torvar's and Aela's thighs)."""
import os
import sys
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from fo4sf import posecheck as P  # noqa: E402


def joint(x, y, z):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


WORLD = {"C_Hips": joint(0.0, 0, 1.0), "L_Thigh": joint(0.1, 0, 0.95), "L_Calf": joint(0.1, 0, 0.5),
         "L_Foot": joint(0.1, 0, 0.08), "L_Toe": joint(0.1, 0.12, 0.02), "L_Thigh_Twist": joint(0.1, 0, 0.8)}
PARENTS = {"L_Thigh": "C_Hips", "L_Calf": "L_Thigh", "L_Foot": "L_Calf", "L_Toe": "L_Foot",
           "L_Thigh_Twist": "C_Hips"}                     # a twist bone hung off the hips: follows by its name


def leg_weights(z):
    """The leg's skin: hips at the top, thigh, calf below the knee (blended over 10 cm each)."""
    calf = float(np.clip((0.55 - z) / 0.1, 0, 1))
    hips = float(np.clip((z - 0.85) / 0.1, 0, 1))
    w = [("L_Calf", calf), ("L_Thigh", (1 - calf) * (1 - hips)), ("C_Hips", (1 - calf) * hips)]
    return [(b, x) for b, x in w if x > 0]


def tube(r, z0, z1, weights, seg=24, step=0.01):
    zs = np.arange(z1, z0 - 1e-9, -step)
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    pts = np.array([(0.1 + r * np.cos(t), r * np.sin(t), z) for z in zs for t in a])
    tris = []
    for i in range(len(zs) - 1):
        for j in range(seg):
            p, q = i * seg + j, i * seg + (j + 1) % seg
            tris += [(p, p + seg, q), (q, p + seg, q + seg)]
    return types.SimpleNamespace(positions=pts, triangles=tris, weights=[weights(p[2]) for p in pts])


class PoseTests(unittest.TestCase):
    def test_leg_pose(self):
        m = P.leg_pose(WORLD, PARENTS)
        knee = (m["L_Calf"] @ WORLD["L_Calf"])[:3, 3]
        self.assertAlmostEqual(knee[2], 0.95, 6)                 # thigh level, forward (the way the toes point)
        self.assertAlmostEqual(knee[1], 0.45, 6)
        foot = (m["L_Foot"] @ WORLD["L_Foot"])[:3, 3]
        self.assertAlmostEqual(foot[1], 0.45, 6)                 # shin straight down under the knee
        self.assertAlmostEqual(foot[2], 0.95 - 0.42, 6)
        self.assertTrue(np.allclose(m["L_Thigh_Twist"], m["L_Thigh"]))
        self.assertTrue(np.allclose(m["C_Hips"], np.eye(4)))


class ThroughTests(unittest.TestCase):
    skin = tube(0.06, 0.15, 0.9, leg_weights)

    def check(self, gear):
        return P.through(self.skin.positions, self.skin.weights, [gear], WORLD, PARENTS)

    def test_gear_on_the_skin_weights_stays_over_it(self):
        rep = self.check(tube(0.064, 0.6, 0.88, leg_weights))       # 4 mm over the thigh, the skin's weights
        self.assertGreater(rep["checked"], 100)
        self.assertEqual(rep["through"], 0)

    def test_bent_knee_back_is_not_on_top(self):
        rep = self.check(tube(0.064, 0.4, 0.7, leg_weights, step=0.005))     # over the knee, the skin's weights
        self.assertGreater(rep["through"], 0)                     # the inside of the bend folds (as in game)
        self.assertLess(rep["on_top"], rep["through"] / 4)        # mostly not on the thigh's top

    def test_gear_partly_on_the_hips_lets_the_thigh_through(self):
        skirt = tube(0.064, 0.6, 0.88, lambda z: [("L_Thigh", 0.6), ("C_Hips", 0.4)])   # a skirt's kind of share
        rep = self.check(skirt)
        self.assertGreater(rep["through"], 50)
        self.assertEqual(next(iter(rep["where"])), "L_Thigh")
        self.assertGreater(rep["deepest_mm"], 4)
        self.assertGreater(rep["on_top"], 10)                     # the raised thigh's top, in view
        self.assertIn("skin through the gear at", P.summary(rep))

    def test_no_gear_over_the_skin(self):
        far = tube(0.064, 0.6, 0.88, leg_weights)
        far.positions = far.positions + [1.0, 0, 0]
        self.assertEqual(self.check(far)["checked"], 0)
        self.assertEqual(P.summary(self.check(far)), "sitting check: no skin under the gear")


if __name__ == "__main__":
    unittest.main()


class GearFitWiringTests(unittest.TestCase):
    """gear_fit.sit_check: what the fit checks against (report only)."""

    def test_against_skin_piece_body_or_nothing(self):
        from unittest import mock
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts",
                                        "armor"))
        import gear_fit
        from fo4sf import skyrimhair
        skin = ThroughTests.skin
        skirt = tube(0.064, 0.6, 0.88, lambda z: [("L_Thigh", 0.6), ("C_Hips", 0.4)])
        skirt.name = b"Skirt"
        piece = types.SimpleNamespace(name=gear_fit.SKIN_SHAPE, positions=skin.positions, weights=skin.weights)
        with mock.patch.object(gear_fit.nifmod, "parse", return_value=None), \
                mock.patch.object(skyrimhair, "node_worlds", return_value=(WORLD, PARENTS)):
            on_skin = gear_fit.sit_check([skirt, piece], piece, None, None, WORLD, b"")
            on_body = gear_fit.sit_check([skirt], None, skin.positions, skin.weights, WORLD, b"", [])
            hidden = gear_fit.sit_check([skirt], None, skin.positions, skin.weights, WORLD, b"", None)
        self.assertEqual(on_skin["against"], "skin piece")
        self.assertGreater(on_skin["through"], 50)
        self.assertEqual((on_body["against"], on_body["through"]), ("body", on_skin["through"]))
        self.assertIsNone(hidden)                         # body armour without a skin piece hides the body
        with mock.patch.object(P, "through", side_effect=ValueError("x")):
            broken = gear_fit.sit_check([skirt], piece, None, None, WORLD, b"")
        self.assertIn("sitting check failed", P.summary(broken))
