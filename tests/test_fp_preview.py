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


class Mirror(unittest.TestCase):
    def rig(self):
        # a symmetric body: Root > C_Chest > R_/L_Clavicle > R_/L_Wrist, weapons on the chest; the left side's rest is
        # the right side's reflected and turned 180 deg about its z (as in Starfield's 1st-person skeleton), so the
        # left wrist's +x offset in its turned clavicle lands at the right wrist's place reflected
        flip = [0.0, 0.0, 1.0, 0.0]
        rq = zq(30)
        lq = R.qmul(np.array(rq) * [1, -1, -1, 1], flip)
        names = ["Root", "C_Chest", "R_Clavicle", "R_Wrist", "L_Clavicle", "L_Wrist", "WEAPON", "WeaponLeft"]
        parents = [-1, 0, 1, 2, 1, 4, 1, 1]
        t = [[0, 0, 0], [0, 0, 1.4], [0.2, 0, 0], [0.3, 0, 0], [-0.2, 0, 0], [0.3, 0, 0], [0.4, 0.3, 0], [-0.4, 0.3, 0]]
        q = [I, I, rq, I, list(lq), I, I, list(R.qmul(np.array(I) * [1, -1, -1, 1], flip))]
        return R.Rig(names, parents, t, q)

    def test_the_left_wrist_does_what_the_right_did_reflected_and_round_trips(self):
        sf = self.rig()
        lt = np.repeat(sf.t[None], 2, axis=0)
        lq = np.repeat(sf.q[None], 2, axis=0)
        lq[1, sf.index["R_Clavicle"]] = R.qmul(sf.q[sf.index["R_Clavicle"]], zq(40))      # the right arm swings
        mt, mq = P.mirror_pose(sf, lt, lq)
        w0 = sf.fk(lt, lq)[0]
        w1 = sf.fk(mt, mq)[0]
        r, l = sf.index["R_Wrist"], sf.index["L_Wrist"]
        np.testing.assert_allclose(w1[1, l], w0[1, r] * [-1, 1, 1], atol=1e-9)
        np.testing.assert_allclose(w1[1, r], w0[1, l] * [-1, 1, 1], atol=1e-9)        # the still arm stays still
        bt, bq = P.mirror_pose(sf, mt, mq)
        np.testing.assert_allclose(sf.fk(bt, bq)[0], w0, atol=1e-9)

    def test_hold_side_keeps_the_right_arm_and_weapon_at_the_held_first_frame(self):
        sf = self.rig()
        lt = np.repeat(sf.t[None], 3, axis=0)
        lq = np.repeat(sf.q[None], 3, axis=0)
        lq[:, sf.index["R_Clavicle"]] = [zq(10 * f) for f in range(3)]
        ht, hq = lt.copy(), lq.copy()
        hq[:, sf.index["R_Clavicle"]] = zq(77)
        out_t, out_q = P.hold_side(sf, lt, lq, ht, hq, "R")
        np.testing.assert_allclose(out_q[:, sf.index["R_Clavicle"]], [zq(77)] * 3)
        np.testing.assert_allclose(out_q[:, sf.index["L_Clavicle"]], lq[:, sf.index["L_Clavicle"]])

    def test_mirror_names(self):
        self.assertEqual([P.mirror_name(n) for n in ("R_Wrist", "L_Index1", "WEAPON", "WeaponLeft", "C_Chest")],
                         ["L_Wrist", "R_Index1", "WeaponLeft", "WEAPON", "C_Chest"])


class LeaveFrame(unittest.TestCase):
    """The held arm leaves the view when the clip's own arm on that side does (owner 2026-12-11)."""

    def rig(self):
        # Root > Camera (world axes), Root > L_Clavicle > L_Wrist 0.5 ahead, 0.2 left and below: in view; the weapon
        # in the left wrist, a finger on it
        names = ["Root", "Camera", "L_Clavicle", "L_Wrist", "L_Index1", "WeaponLeft"]
        t = [[0, 0, 0], [0, 0, 1.6], [-0.2, 0, 1.4], [0, 0.5, 0], [0.03, 0.02, 0], [0.0, 0.0, 0.05]]
        return R.Rig(names, [-1, 0, 0, 2, 3, 3], t, [I] * 6)

    def xq(self, deg):
        a = np.radians(deg) / 2
        return [np.sin(a), 0.0, 0.0, np.cos(a)]

    def test_the_arm_holds_goes_out_to_the_farthest_pose_and_comes_back_with_the_weapon_in_the_fist(self):
        sf = self.rig()
        F = 16
        lt = np.repeat(sf.t[None], F, axis=0)
        lq = np.repeat(sf.q[None], F, axis=0)
        c, w, wl, fi = (sf.index[n] for n in ("L_Clavicle", "L_Wrist", "WeaponLeft", "L_Index1"))
        swing = [0, 0, 0, 0, 0, 0, -30, -70, -110, -90, -70, -30, 0, 0, 0, 0]    # the clip's arm drops out and back
        lq[:, c] = [self.xq(d) for d in swing]
        lq[:, fi] = self.xq(50)                                                  # the clip opens the finger
        ht, hq = lt[:1].copy(), lq[:1].copy()
        hq[0, fi] = self.xq(-20)                                                 # the held fist
        hq[0, wl] = self.xq(15)                                                  # the held grip
        out_clip = ~P.on_screen(sf, lt, lq, "L_Wrist")
        self.assertTrue(out_clip[7:11].all() and not out_clip[:6].any())
        ot, oq = P.leave_frame(sf, lt, lq, ht, hq, "L", ramp=2)
        np.testing.assert_allclose(oq[0, c], I, atol=1e-9)                       # held before ...
        np.testing.assert_allclose(oq[F - 1, c], I, atol=1e-9)                   # ... and after
        out = ~P.on_screen(sf, ot, oq, "L_Wrist")
        self.assertTrue(out[out_clip].all())                                     # out whenever the clip's arm is
        k = int(np.argmax(out_clip)) + 1                                         # the farthest-out frame, -110 deg
        for f in np.nonzero(out_clip)[0]:
            np.testing.assert_allclose(oq[f, c], self.xq(swing[8]), atol=1e-9)
        np.testing.assert_allclose(oq[:, fi], [self.xq(-20)] * F, atol=1e-9)     # the fist stays closed
        wt, wq = sf.fk(ot, oq)
        grip = [R.qmul(R.qinv(wq[f, w]), wq[f, wl]) for f in range(F)]
        np.testing.assert_allclose(np.abs(np.sum(np.array(grip) * self.xq(15), axis=1)), 1.0, atol=1e-6)
        self.assertGreater(k, 0)

    def test_skyrim_timing_leaves_before_the_strike_and_is_back_before_the_other_hand(self):
        sf = self.rig()
        F = 30
        lt = np.repeat(sf.t[None], F, axis=0)
        lq = np.repeat(sf.q[None], F, axis=0)
        c = sf.index["L_Clavicle"]
        swing = [0] * 14 + [-40, -110, -110, -110, -110, -110, -110, -110, -110, -110, -40] + [0] * 5
        lq[:, c] = [self.xq(d) for d in swing]                                   # the clip's arm: out 15-23
        own = ~P.on_screen(sf, lt, lq, "L_Wrist")
        ot, oq = P.leave_frame(sf, lt, lq, lt[:1], lq[:1], "L", ramp=2, strike=10, back=24)
        out = ~P.on_screen(sf, ot, oq, "L_Wrist")
        self.assertTrue(out[8:21].all())                                         # out 2 frames before the strike
        self.assertFalse(out[:6].any())
        self.assertFalse(out[23:].any())                                         # back in view before frame 24
        self.assertTrue(own[15:24].all() and not own[8:14].any())                # where the clip's own arm was not
        ot2, oq2 = P.leave_frame(sf, lt, lq, lt[:1], lq[:1], "L", ramp=2)
        out2 = ~P.on_screen(sf, ot2, oq2, "L_Wrist")
        self.assertFalse(out2[8:11].any())                                       # without: only with the clip's arm

    def test_hide_turn_takes_the_blade_out_of_view_too(self):
        sf = self.rig()
        c, w, wl = sf.index["L_Clavicle"], sf.index["L_Wrist"], sf.index["WeaponLeft"]
        t1 = sf.t[None].copy()
        q1 = sf.q[None].copy()
        q1[0, c] = self.xq(-60)                          # the wrist below the view ...
        fq = sf.q[None].copy()
        fq[0, wl] = self.xq(60)                          # ... the blade held pointing up, its tip in the view
        e = P.hide_turn(sf, t1, q1, t1, fq, "L", blade=0.7)
        self.assertGreater(abs(e[3]), np.cos(np.radians(120) / 2))   # a turn, at most 120 deg
        self.assertLess(abs(e[3]), 1.0 - 1e-9)
        q2 = q1.copy()
        q2[0, w] = R.qmul(q2[0, w], e)
        tt, qq = P.free_arm(sf, t1, q2, t1, fq, "L")
        wt, wq = sf.fk(tt, qq)
        pc, tc = P.camera_space(sf, wt, wq)
        tip = pc[0, wl] + R.qrot(R.qinv(tc[0]), R.qrot(wq[0, wl], np.array([0, 0, 1.0]))) * 0.7
        px, d, _f = P.project(tip, 1920, 1080)
        self.assertTrue(d <= 0 or not (0 <= px[0] <= 1920 and 0 <= px[1] <= 1080))
        np.testing.assert_allclose(P.hide_turn(sf, t1, q1, t1, sf.q[None], "L", blade=0.01), [0, 0, 0, 1])

    def test_strike_and_back_frames(self):
        sf = self.rig()
        lt = np.repeat(sf.t[None], 12, axis=0)
        lq = np.repeat(sf.q[None], 12, axis=0)
        lq[:, sf.index["L_Clavicle"]] = [self.xq(d) for d in [0, -1, -2, -3, -4, -60, -110, -110, -110, -60, 0, 0]]
        self.assertEqual(P.strike_frame(sf, lt, lq, "L"), 5)
        self.assertEqual(P.back_frame(sf, lt, lq, "L", 5), 10)
        self.assertIsNone(P.strike_frame(sf, lt[:, :], np.repeat(sf.q[None], 12, axis=0), "L"))

    def test_an_arm_that_stays_in_view_is_held(self):
        sf = self.rig()
        lt = np.repeat(sf.t[None], 4, axis=0)
        lq = np.repeat(sf.q[None], 4, axis=0)
        lq[:, sf.index["L_Clavicle"]] = [self.xq(4 * f) for f in range(4)]    # rises a little, stays in view
        ot, oq = P.leave_frame(sf, lt, lq, lt[:1], lq[:1], "L")
        np.testing.assert_allclose(oq[:, sf.index["L_Clavicle"]], [I] * 4, atol=1e-9)


class MirrorAttack(unittest.TestCase):
    def test_asymmetry_is_zero_for_a_mirrored_rig_and_catches_a_lopsided_one(self):
        import fp_mirror_pack as M
        rig = Mirror().rig()
        self.assertLess(M.asymmetry(rig), 1e-9)
        t = rig.t.copy()
        t[rig.index["L_Clavicle"]] = [-0.25, 0, 0]
        self.assertAlmostEqual(M.asymmetry(R.Rig(rig.names, rig.parents, t, rig.q)), 0.05, places=6)

    def test_hit_reaction_is_set_in_the_descriptor(self):
        import fp_mirror_pack as M
        afx = b"<payload>HitReactionTransferVariable=1</payload>"
        self.assertEqual(M.hit_reaction(afx, 2), b"<payload>HitReactionTransferVariable=2</payload>")

    def test_the_rig_spelling_of_the_right_weapon_mirrors_too(self):
        rig = Mirror().rig()
        names = ["Weapon" if n == "WEAPON" else n for n in rig.names]
        rig2 = R.Rig(names, rig.parents, rig.t, rig.q)
        lt = np.repeat(rig2.t[None], 1, axis=0)
        lq = np.repeat(rig2.q[None], 1, axis=0)
        mt, mq = P.mirror_pose(rig2, lt, lq)
        w = rig2.fk(mt, mq)[0]
        np.testing.assert_allclose(w[0, rig2.index["Weapon"]], rig2.fk(lt, lq)[0][0, rig2.index["WeaponLeft"]] * [-1, 1, 1],
                                   atol=1e-9)


if __name__ == "__main__":
    unittest.main()
