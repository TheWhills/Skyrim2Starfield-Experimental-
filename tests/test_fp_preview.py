"""fp_preview: the out-of-game first-person preview (owner 2026-12-11: "Do we have a way to render what it will look
like out of game, like an animation tool?"). Synthetic rigs only."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
from fo4sf import retarget as R  # noqa: E402
import fp_preview as P  # noqa: E402

I = [0.0, 0.0, 0.0, 1.0]


def zq(deg):
    a = np.radians(deg) / 2
    return [0.0, 0.0, np.sin(a), np.cos(a)]


class DenseTrack(unittest.TestCase):
    def test_holds_before_and_after_and_interpolates_between_keys(self):
        t = P.dense_track([(2, (0.0, 0.0, 0.0)), (4, (2.0, 0.0, 0.0))], 6, (9.0, 9.0, 9.0), rotation=False)
        np.testing.assert_allclose(t[:, 0], [0, 0, 0, 1, 2, 2])

    def test_no_keys_is_the_rest_value(self):
        np.testing.assert_allclose(P.dense_track([], 3, I, rotation=True), [I] * 3)

    def test_rotation_slerps_the_short_way(self):
        q = P.dense_track([(0, tuple(zq(0))), (2, tuple(-np.array(zq(90))))], 3, I, rotation=True)
        mid = R.qrot(q[1], np.array([1.0, 0.0, 0.0]))
        np.testing.assert_allclose(mid, [np.cos(np.radians(45)), np.sin(np.radians(45)), 0], atol=1e-6)


class PoseAndView(unittest.TestCase):
    def rig(self):
        # Root > Camera (rest turned so its rest axes are the world's), Root > R_Wrist 0.5 ahead, 0.2 right, 0.1 down
        return R.Rig(["Root", "Camera", "WEAPON"], [-1, 0, 0],
                     [[0, 0, 0], [0, 0, 1.6], [0.2, 0.5, 1.5]], [I, I, I])

    def test_bones_match_ignoring_case_and_unkeyed_bones_keep_rest(self):
        sf = self.rig()
        rb = {"frames": 2, "bones": ["Weapon"], "rotations": {"Weapon": [(0, tuple(zq(90)))]},
              "translations": {"Weapon": [(0, (0.0, 1.0, 1.6)), (1, (0.0, 2.0, 1.6))]}}
        lt, lq = P.pose_from_readback(rb, sf)
        np.testing.assert_allclose(lt[:, 2], [[0, 1, 1.6], [0, 2, 1.6]])
        np.testing.assert_allclose(lq[1, 2], zq(90), atol=1e-9)
        np.testing.assert_allclose(lt[:, 1], [[0, 0, 1.6]] * 2)

    def test_camera_space_and_projection(self):
        sf = self.rig()
        lt = np.repeat(sf.t[None], 1, axis=0)
        lq = np.repeat(sf.q[None], 1, axis=0)
        wt, wq = sf.fk(lt, lq)
        pc, _ = P.camera_space(sf, wt, wq)
        np.testing.assert_allclose(pc[0, 2], [0.2, 0.5, -0.1], atol=1e-9)    # right, ahead, below the camera
        px, depth, f = P.project(pc[0, 2], 400, 200, hfov_deg=90.0)
        self.assertAlmostEqual(f, 200.0)
        np.testing.assert_allclose(px, [200 + 200 * 0.4, 100 + 200 * 0.2], atol=1e-6)   # right of and below centre

    def test_render_draws_the_weapon_on_its_side_of_the_screen(self):
        sf = R.Rig(["Root", "Camera", "WEAPON"], [-1, 0, 0], [[0, 0, 0], [0, 0, 1.6], [0.2, 0.6, 1.5]], [I, I, I])
        wt, wq = sf.fk(sf.t[None], sf.q[None])
        pc, to_cam = P.camera_space(sf, wt, wq)
        im = np.asarray(P.render(P.shapes(sf, pc[0], to_cam, wq, 0), 160, 90)).astype(int)
        blue = (abs(im[..., 0] - 150) < 30) & (abs(im[..., 2] - 235) < 30) & (im[..., 1] > 180)
        cols = np.nonzero(blue.any(axis=0))[0]
        self.assertTrue(len(cols) > 0)
        self.assertGreater(cols.mean(), 80)                                        # the right half


if __name__ == "__main__":
    unittest.main()
