"""fo4sf.gearfit: Skyrim gear carried onto Starfield's skeleton and body (synthetic skeletons and surfaces)."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import gearfit as G  # noqa: E402

PELV, SPN0, SPN1, SPN2 = "NPC Pelvis [Pelv]", "NPC Spine [Spn0]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]"
NECK, HEAD = "NPC Neck [Neck]", "NPC Head [Head]"
THG, CLF, FT, TOE = "NPC L Thigh [LThg]", "NPC L Calf [LClf]", "NPC L Foot [Lft ]", "NPC L Toe0 [LToe]"
SKIRT = "SkirtFBone01"


def at(p):
    m = np.eye(4)
    m[:3, 3] = p
    return m


SKY = {PELV: [0, 0, 1.0], SPN0: [0, 0, 1.1], SPN1: [0, 0, 1.25], SPN2: [0, 0, 1.4], NECK: [0, 0, 1.55],
       HEAD: [0, 0, 1.65], THG: [0.1, 0, 0.95], CLF: [0.1, 0, 0.5], FT: [0.1, 0, 0.08], TOE: [0.1, 0.12, 0.0],
       SKIRT: [0.05, 0.1, 0.8]}
# Starfield: 5 % smaller, 2 cm forward, the neck 4 cm lower relative to the chest, the left calf 20 % longer
SF = {"C_Hips": [0, 0.02, 0.95], "C_Spine": [0, 0.02, 1.045], "C_Spine1": [0, 0.02, 1.19], "C_Spine2": [0, 0.02, 1.26],
      "C_Chest": [0, 0.02, 1.33], "C_Neck": [0, 0.02, 1.43], "C_Head": [0, 0.02, 1.53],
      "L_Thigh": [0.095, 0.02, 0.9], "L_Calf": [0.095, 0.02, 0.4725], "L_Foot": [0.095, 0.02, -0.0265],
      "L_Toe": [0.095, 0.134, -0.1025]}
JOINTS = {b: at(p) for b, p in SKY.items() if b != SKIRT}
JOINTS_ALL = {b: at(p) for b, p in SKY.items()}
WORLD = {b: at(p) for b, p in SF.items()}


class MathTests(unittest.TestCase):
    def test_similarity(self):
        src = np.random.default_rng(1).normal(size=(10, 3))
        r = G.rot_between([1, 0, 0], [0, 1, 0])
        dst = 0.9 * src @ r.T + [1, 2, 3]
        m = G.similarity(src, dst)
        self.assertTrue(np.allclose(src @ m[:3, :3].T + m[:3, 3], dst))

    def test_rot_between(self):
        for a, b in (([1, 0, 0], [0, 0, 1]), ([0, 0, 1], [0, 0, -1]), ([1, 1, 0], [1, 1, 0])):
            r = G.rot_between(a, b)
            self.assertTrue(np.allclose(r @ (np.array(a) / np.linalg.norm(a)), np.array(b) / np.linalg.norm(b)))
            self.assertAlmostEqual(np.linalg.det(r), 1.0)


class BoneTests(unittest.TestCase):
    def setUp(self):
        self.t, self.rep = G.bone_transforms(JOINTS_ALL, WORLD)

    def apply(self, b, p):
        m = self.t[b]
        return m[:3, :3] @ np.array(p, float) + m[:3, 3]

    def test_joints_land_on_starfield_joints(self):
        for sky, sf in ((CLF, "L_Calf"), (FT, "L_Foot")):
            self.assertTrue(np.allclose(self.apply(sky, SKY[sky]), SF[sf], atol=1e-9), sky)
        # the torso moves as one piece by the overall fit: near its joints, not exactly on them
        self.assertLess(np.linalg.norm(self.apply(PELV, SKY[PELV]) - SF["C_Hips"]), 0.05)
        self.assertTrue(np.allclose(self.t[PELV], self.t[SPN2]))
        self.assertTrue(np.allclose(self.t[NECK][:3, :3], self.t[SPN2][:3, :3]))   # the neck moves with the torso,
        self.assertTrue(np.allclose(self.t[NECK][:2, 3], self.t[SPN2][:2, 3]))     # forward / sideways too,
        self.assertAlmostEqual(self.apply(NECK, SKY[NECK])[2], SF["C_Neck"][2])      # at its joint's height
        self.assertLessEqual(self.rep["bones"][NECK]["neck_height_ratio"], 1.0)

    def test_child_joint_reached_along_the_bone(self):
        # the calf's own transform carries the Skyrim foot joint onto Starfield's foot (length stretched)
        self.assertTrue(np.allclose(self.apply(CLF, SKY[FT]), SF["L_Foot"], atol=1e-6))
        sky_len = np.linalg.norm(np.subtract(SKY[FT], SKY[CLF])) * self.rep["global_scale"]
        sf_len = np.linalg.norm(np.subtract(SF["L_Foot"], SF["L_Calf"]))
        self.assertAlmostEqual(self.rep["bones"][CLF]["stretch"], sf_len / sky_len, places=3)

    def test_neck_and_spine_split(self):
        self.assertEqual(self.rep["bones"][SPN1]["to"], "C_Spine1")
        self.assertTrue(self.rep["bones"][PELV]["torso"])                    # torso: no turn, no stretch
        self.assertTrue(np.allclose(self.t[PELV][:3, :3], self.t[SPN0][:3, :3]))
        self.assertTrue(self.rep["bones"][HEAD]["torso"])                     # the head moves with the torso

    def test_unmapped_bone_follows_nearest(self):
        self.assertIn("follows", self.rep["bones"][SKIRT])
        f = G.follow_map(JOINTS_ALL, self.t)
        self.assertIn(f[SKIRT], (PELV, THG))

    def test_blend_and_weights(self):
        bones = [CLF, FT, SKIRT, SPN1]
        pts = np.array([SKY[CLF], SKY[FT], SKY[SKIRT]], float)
        w = [[(0, 1.0)], [(0, 0.5), (1, 0.5)], [(2, 1.0)]]
        out, _n = G.blend(pts, np.tile([0.0, 1, 0], (3, 1)), bones, w, self.t)
        self.assertTrue(np.allclose(out[0], SF["L_Calf"], atol=1e-6))
        self.assertTrue(np.allclose(out[1], SF["L_Foot"], atol=1e-6))
        sw = G.sf_weights(bones, [[(0, 0.6), (2, 0.4)], [(3, 1.0)]], set(WORLD) | {"C_Spine2"},
                          G.follow_map(JOINTS_ALL, self.t))
        self.assertEqual(sw[1], [("C_Spine1", 0.5), ("C_Spine2", 0.5)])          # SPLIT shares the weight
        nw = G.sf_weights([NECK], [[(0, 1.0)]], {"C_Neck", "C_Neck_Twist"}, {})
        self.assertEqual(nw[0], [("C_Neck_Twist", 1.0)])                        # the neck turns with the head
        self.assertAlmostEqual(sum(w for _b, w in sw[0]), 1.0)
        self.assertIn("L_Calf", dict(sw[0]))


class AxialFitTests(unittest.TestCase):
    def test_arm_pose_does_not_tilt_the_torso(self):
        sky = {b: at(SKY[b]) for b in (PELV, SPN0, SPN1, SPN2, NECK, HEAD, THG, CLF, FT)}
        world = {f: at(SKY[s_]) for s_, f in ((PELV, "C_Hips"), (SPN0, "C_Spine"), (SPN1, "C_Spine1"),
                                              (SPN2, "C_Chest"), (NECK, "C_Neck"), (HEAD, "C_Head"),
                                              (THG, "L_Thigh"), (CLF, "L_Calf"), (FT, "L_Foot"))}
        arm = ["NPC L UpperArm [LUar]", "NPC L Forearm [LLar]", "NPC L Hand [LHnd]"]
        for k, b in enumerate(arm):                      # Skyrim arm out at 45 deg, Starfield's straight down
            sky[b] = at([0.2 + 0.2 * k, 0, 1.4 - 0.2 * k])
        for k, f in enumerate(["L_Biceps", "L_Forearm", "L_Wrist"]):
            world[f] = at([0.2, 0, 1.4 - 0.28 * k])
        t, rep = G.bone_transforms(sky, world)
        self.assertNotIn("NPC L UpperArm [LUar]", rep["fit_joints"])
        self.assertTrue(np.allclose(t[PELV][:3, :3], np.eye(3), atol=1e-9))
        self.assertGreater(rep["bones"]["NPC L UpperArm [LUar]"]["turn_deg"], 40)


class SurfaceTests(unittest.TestCase):
    def cylinder(self, r, n=24, rows=12):
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        z = np.linspace(0, 1, rows)
        pts = np.array([[r * np.cos(t), r * np.sin(t), h] for h in z for t in a])
        nrm = np.array([[np.cos(t), np.sin(t), 0.0] for _h in z for t in a])
        return pts, nrm

    def test_offsets_and_push(self):
        sky, _ = self.cylinder(0.10)
        sf, sfn = self.cylinder(0.13)
        off, rep = G.body_offsets(sky, sf, sfn)
        self.assertGreater(rep["matched"], 0)
        self.assertAlmostEqual(float(np.median(np.linalg.norm(off, axis=1))), 0.03, places=2)
        gear = np.array([[0.11, 0.0, 0.5], [0.3, 0, 0.5]])
        out, n = G.push_out(gear, sf, sfn, gap=0.004)
        self.assertEqual(n, 1)
        self.assertGreater(out[0, 0], 0.13)
        self.assertTrue(np.allclose(out[1], gear[1]))

    def test_offsets_need_agreeing_normals_and_are_capped(self):
        sky, sky_n = self.cylinder(0.10)
        sf, sfn = self.cylinder(0.17)                    # 7 cm wider: capped at 4 cm
        off, _ = G.body_offsets(sky, sf, sfn, smooth=0, sky_nrm=sky_n)
        self.assertAlmostEqual(float(np.linalg.norm(off, axis=1).max()), G.CAP, places=6)
        off, rep = G.body_offsets(sky, sf, sfn, smooth=0, sky_nrm=-sky_n)   # facing the other way: no match
        self.assertEqual(rep["matched"], 0)
        self.assertEqual(float(np.abs(off).max()), 0.0)

    def test_triangle_push_reaches_between_vertices(self):
        # a coarse tube (8 sides): a point 1 cm inside the flat middle of a face, far from every vertex
        a = np.linspace(0, 2 * np.pi, 8, endpoint=False)
        z = np.array([0.0, 1.0])
        pts = np.array([[0.1 * np.cos(t), 0.1 * np.sin(t), h] for h in z for t in a])
        nrm = np.array([[np.cos(t), np.sin(t), 0.0] for _h in z for t in a])
        tris = []
        for j in range(8):
            a0, a1 = j, (j + 1) % 8
            tris += [(a0, a1, a0 + 8), (a1, a1 + 8, a0 + 8)]
        mid = (pts[0] + pts[1]) / 2 * 0.9 + [0, 0, 0.5]          # inside, under the middle of face 0
        out, n = G.push_out(np.array([mid]), pts, nrm, gap=0.004, tris=np.array(tris))
        self.assertEqual(n, 1)
        face_n = (pts[0] + pts[1]) / 2
        face_n = face_n / np.linalg.norm(face_n)
        depth = float((out[0] - (pts[0] + pts[1]) / 2 * np.array([1, 1, 0])) @ face_n)
        self.assertAlmostEqual(depth, 0.004, places=4)

    def test_cover_pushes_flat_faces_over_a_round_leg(self):
        # an 8-sided tube (corners at r = 0.1) round a leg of radius 0.095: the corners are outside, the middle of each
        # face (0.0924 from the axis) cuts into the leg
        a = np.linspace(0, 2 * np.pi, 8, endpoint=False)
        gear = np.array([[0.1 * np.cos(t), 0.1 * np.sin(t), h] for h in (0.0, 1.0) for t in a])
        gn = gear * [1, 1, 0]
        gn /= np.linalg.norm(gn, axis=1, keepdims=True)
        tris = []
        for j in range(8):
            a0, a1 = j, (j + 1) % 8
            tris += [(a0, a1, a0 + 8), (a1, a1 + 8, a0 + 8)]
        leg, leg_n = self.cylinder(0.095, n=64, rows=11)
        out, moved = G.cover(gear, gn, tris, leg, leg_n, gap=0.004)
        self.assertEqual(moved, 16)
        mid = (out[0] + out[1]) / 2
        self.assertGreater(np.linalg.norm(mid[:2]), 0.095)                 # faces now clear the leg
        self.assertLess(np.linalg.norm(out[0][:2]), 0.1 + G.COVER_MAX + 1e-9)
        # an inner layer (normals toward the leg) is left alone
        out2, moved2 = G.cover(gear, -gn, tris, leg, leg_n, gap=0.004)
        self.assertEqual(moved2, 0)

    def test_keep_gap_pulls_back_to_skyrims_gap(self):
        a = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        z = np.linspace(0, 1, 6)
        sf = np.array([[0.1 * np.cos(t), 0.1 * np.sin(t), h] for h in z for t in a])
        sfn = np.array([[np.cos(t), np.sin(t), 0.0] for _h in z for t in a])
        tris = []
        for i in range(5):
            for j in range(32):
                a0, a1 = i * 32 + j, i * 32 + (j + 1) % 32
                tris += [(a0, a1, a0 + 32), (a1, a1 + 32, a0 + 32)]
        gear = np.array([[0.14, 0.0, 0.5], [0.12, 0.0, 0.5], [0.3, 0.0, 0.5]])
        sky_gap = np.array([0.01, 0.02, 0.2])              # 1 cm on Skyrim's body, 2 cm, a loose part far away
        out, n = G.keep_gap(gear, sky_gap, sf, np.array(tris), sfn)
        self.assertEqual(n, 1)
        self.assertAlmostEqual(np.linalg.norm(out[0][:2]), 0.11, delta=0.002)    # back to a 1 cm gap
        self.assertTrue(np.allclose(out[1], gear[1]))       # already at its 2 cm
        self.assertTrue(np.allclose(out[2], gear[2]))       # loose: untouched

    def test_outward(self):
        pts, nrm = self.cylinder(0.1)
        self.assertTrue(np.allclose(G.outward(pts, -nrm), nrm))


class FitTests(unittest.TestCase):
    def tube(self, r, z0, z1, n=16, rows=8):
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        pts = np.array([[r * np.cos(t), r * np.sin(t), h] for h in np.linspace(z0, z1, rows) for t in a])
        nrm = np.array([[np.cos(t), np.sin(t), 0.0] for _h in range(rows) for t in a])
        tris = []
        for i in range(rows - 1):
            for j in range(n):
                a0, a1 = i * n + j, i * n + (j + 1) % n
                tris += [(a0, a1, a0 + n), (a1, a1 + n, a0 + n)]
        return pts, nrm, tris

    def test_gear_on_a_wider_body(self):
        bones = [SPN0, SPN1]
        joints = {b: at(SKY[b]) for b in (PELV, SPN0, SPN1, SPN2, NECK, HEAD, THG, CLF, FT)}
        bp, bn, bt = self.tube(0.10, 1.05, 1.35)
        gp, gn, gt = self.tube(0.11, 1.10, 1.30)
        w = [[(0, 0.5), (1, 0.5)]] * len(bp)
        body = G.SkyShape(b"Body", bp, bn, [(0.0, 0.0)] * len(bp), bt, bones, w, joints)
        gear = G.SkyShape(b"Cuirass", gp, gn, [(0.0, 0.0)] * len(gp), gt, bones, [[(0, 0.5), (1, 0.5)]] * len(gp))
        skin = G.SkyShape(b"Skin", bp[:48].copy(), bn[:48], [(0.0, 0.0)] * 48, bt[:10], bones, w[:48])
        # Starfield: the same skeleton (no turn), a body 3 cm wider
        world = {f: at(SKY[s]) for s, f in ((PELV, "C_Hips"), (SPN0, "C_Spine"), (SPN1, "C_Spine1"),
                                            (SPN2, "C_Chest"), (NECK, "C_Neck"), (HEAD, "C_Head"),
                                            (THG, "L_Thigh"), (CLF, "L_Calf"), (FT, "L_Foot"))}
        world["C_Spine2"] = at([0, 0, 1.32])
        sp, _sn, st = self.tube(0.13, 1.0, 1.4, rows=12)
        res = G.fit([gear, skin], [body], world, sp, np.array(st))
        g = res.shapes[0]
        radius = np.linalg.norm(np.asarray(g.positions)[:, :2], axis=1)
        self.assertGreater(radius.min(), 0.13)                    # outside the Starfield body
        self.assertLess(radius.max(), 0.16)                       # moved with the body, not blown up
        self.assertFalse(res.report["shapes"]["Cuirass"]["skin_piece"])
        self.assertTrue(res.report["shapes"]["Skin"]["skin_piece"])
        self.assertEqual(sorted({b for vw in g.weights for b, _ in vw}), ["C_Spine", "C_Spine1", "C_Spine2"])
        self.assertEqual(res.report["shapes"]["Cuirass"]["far_outside"], 0)
        g = res.report["shapes"]["Cuirass"]["gaps_mm"]["all"]
        self.assertAlmostEqual(g["skyrim"], 10.0, delta=1.0)                # 1 cm off the Skyrim body
        self.assertLess(g["starfield"], 15.0)                                  # kept close on Starfield's
        self.assertEqual(res.report["shapes"]["Cuirass"]["not_finite"], 0)

        # weight_src: gear near it takes its weights (the whole head: a collar turns with the head)
        res2 = G.fit([gear], [body], world, sp, np.array(st),
                     weight_src=(sp, np.array(st), [[("C_Head", 1.0)]] * len(sp)))
        self.assertEqual({b for vw in res2.shapes[0].weights for b, _ in vw}, {"C_Head"})
        # Skyrim's surface detail kept: a ripple round the cuirass survives the push out onto the wider body
        gp, gn, gt = self.tube(0.11, 1.10, 1.30, n=48, rows=12)
        a_ = np.arctan2(gp[:, 1], gp[:, 0])
        rip = gp.copy()
        rip[:, :2] *= (1 + 0.06 * np.cos(4 * a_))[:, None]
        rg = G.SkyShape(b"Ripple", rip, gn, [(0.0, 0.0)] * len(rip), gt, bones, [[(0, 0.5), (1, 0.5)]] * len(rip))
        r6 = np.linalg.norm(np.asarray(G.fit([rg], [body], world, sp, np.array(st)).shapes[0].positions)[:, :2], axis=1)
        mid = (gp[:, 2] > 1.15) & (gp[:, 2] < 1.25)
        amp = np.corrcoef(r6[mid], np.cos(4 * a_[mid]))[0, 1]
        self.assertGreater(amp, 0.5)
        # gear inside Skyrim's body but away from any drawn skin shows in Skyrim (the naked body is not drawn):
        # it is pushed out of Starfield's, not kept hidden
        ip, _in, it = self.tube(0.095, 1.25, 1.30)
        inner = G.SkyShape(b"Lining", ip, _in, [(0.0, 0.0)] * len(ip), it, bones, [[(0, 0.5), (1, 0.5)]] * len(ip))
        res5 = G.fit([inner], [body], world, sp, np.array(st))
        r5 = np.linalg.norm(np.asarray(res5.shapes[0].positions)[:, :2], axis=1)
        self.assertGreater(r5.min(), 0.13)
        # clavicles known: gear above them keeps its own weights, body weights below
        j2 = dict(joints, **{"NPC L Clavicle [LClv]": at([0.05, 0, 1.20]), "NPC R Clavicle [RClv]": at([-0.05, 0, 1.20])})
        body2 = G.SkyShape(b"Body", bp, bn, [(0.0, 0.0)] * len(bp), bt, bones, w, j2)
        w2 = dict(world, L_Clavicle=at([0.05, 0, 1.20]), R_Clavicle=at([-0.05, 0, 1.20]))
        res4 = G.fit([gear], [body2], w2, sp, np.array(st), sf_body_weights=[[("C_Chest", 1.0)]] * len(sp))
        g4 = res4.shapes[0]
        hi = np.asarray(gear.points)[:, 2] > 1.23
        lo = np.asarray(gear.points)[:, 2] < 1.20
        # gear lying on the skin keeps the skin's weights above the clavicles too (it must move with the skin)
        self.assertTrue(all("C_Chest" in dict(g4.weights[i]) for i in np.nonzero(hi)[0]))
        self.assertTrue(any("C_Chest" in dict(g4.weights[i]) for i in np.nonzero(lo)[0]))
        # gear standing off the skin (a cowl) keeps its own weights above them
        lp, ln_, lt = self.tube(0.16, 1.10, 1.30)
        loose = G.SkyShape(b"Cowl", lp, ln_, [(0.0, 0.0)] * len(lp), lt, bones, [[(0, 0.5), (1, 0.5)]] * len(lp))
        g5 = G.fit([loose], [body2], w2, sp, np.array(st), sf_body_weights=[[("C_Chest", 1.0)]] * len(sp)).shapes[0]
        d5 = np.linalg.norm(np.asarray(g5.positions)[:, :2], axis=1) - 0.13
        far = hi & (d5 > G.SKIN_HUG[1])
        self.assertTrue(far.any(), np.round(d5, 3))
        self.assertTrue(all("C_Chest" not in dict(g5.weights[i]) for i in np.nonzero(far)[0]))
        # round_bust: the front of the chest below the clavicles is not pulled in onto Starfield's body
        # (a Skyrim body wider than Starfield's: the cloth, 2.5 cm off it, is pulled in onto Starfield's)
        wp, wn, wt = self.tube(0.15, 1.05, 1.35)
        wide = G.SkyShape(b"Body", wp, wn, [(0.0, 0.0)] * len(wp), wt, bones, [[(0, 0.5), (1, 0.5)]] * len(wp), j2)
        lp, ln2, lt2 = self.tube(0.175, 1.10, 1.30)
        cloth = G.SkyShape(b"Bodice", lp, ln2, [(0.0, 0.0)] * len(lp), lt2, bones, [[(0, 0.5), (1, 0.5)]] * len(lp))
        r_in = np.linalg.norm(np.asarray(G.fit([cloth], [wide], w2, sp, np.array(st)).shapes[0].positions)[:, :2], axis=1)
        r_out = np.linalg.norm(np.asarray(G.fit([cloth], [wide], w2, sp, np.array(st), round_bust=True)
                                          .shapes[0].positions)[:, :2], axis=1)
        front = (lp[:, 1] > 0.14) & (lp[:, 2] < 1.15)
        back = (lp[:, 1] < -0.14) & (lp[:, 2] < 1.15)
        self.assertGreaterEqual(r_out[front].mean(), r_in[front].mean() - 1e-3)   # never drawn in further
        self.assertAlmostEqual(r_out[back].mean(), r_in[back].mean(), places=2)  # the back about as without it
        # conform: the whole cloth bent by the body's change, out of the body, Skyrim's ripple kept
        rc = np.asarray(G.fit([rg], [body], world, sp, np.array(st), conform=True).shapes[0].positions)
        r7 = np.linalg.norm(rc[:, :2], axis=1)
        self.assertGreater(r7[mid].min(), 0.13 * np.cos(np.pi / 16) + G.FACE_GAP - 1e-3)   # (the body tube is faceted)
        self.assertGreater(np.corrcoef(r7[mid], np.cos(4 * a_[mid]))[0, 1], 0.5)
        # heads given: chin_clearance is not part of the fit any more (it dropped the cowl's back)
        top = gp[:, 2].max()
        cap = lambda z: (np.array([[-1, -1, z], [1, -1, z], [0, 1, z]]), [(0, 1, 2)])   # noqa: E731
        res3 = G.fit([gear], [body], world, sp, np.array(st), heads=(cap(top + 0.02), cap(top + 0.005)))
        self.assertEqual(res3.report["shapes"]["Cuirass"]["chin_lowered"], 0)


class ChinTests(unittest.TestCase):
    def test_gap_above(self):
        mp = np.array([[-1, -1, 1.0], [1, -1, 1.0], [0, 1, 1.0]])
        g = G.gap_above(np.array([[0, 0, 0.5], [5, 5, 0.5], [0, 0, 1.5]]), mp, [(0, 1, 2)])
        self.assertAlmostEqual(g[0], 0.5)
        self.assertTrue(np.isinf(g[1]) and np.isinf(g[2]))

    def test_chin_clearance_lowers_to_skyrims_gap(self):
        sky_head = (np.array([[-1, -1, 1.0], [1, -1, 1.0], [0, 1, 1.0]]), [(0, 1, 2)])
        sf_head = (np.array([[-1, -1, 0.97], [1, -1, 0.97], [0, 1, 0.97]]), [(0, 1, 2)])   # chin 3 cm lower
        sky = np.array([[0, 0, 0.95], [0.1, 0, 0.95], [3, 3, 0.95]])     # 5 cm under the Skyrim chin; one far
        pts = sky.copy()
        out, n, drop = G.chin_clearance(sky, pts, [(0, 1, 2)], sky_head, sf_head)
        self.assertEqual(n, 2)
        self.assertAlmostEqual(drop, 0.03)
        self.assertAlmostEqual(out[0, 2], 0.92)                        # 5 cm under the Starfield chin again
        self.assertLess(out[2, 2], 0.95)                               # its neighbour follows a little
        self.assertTrue(np.allclose(out[:, :2], pts[:, :2]))            # only down
        same, n0, _d = G.chin_clearance(sky, pts, [(0, 1, 2)], sky_head, sky_head)
        self.assertEqual(n0, 0)


class NeckWrapTests(unittest.TestCase):
    @staticmethod
    def tube(r, z0, z1, n=24, rows=6):
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        pts = np.array([[r * np.cos(t), r * np.sin(t), h] for h in np.linspace(z0, z1, rows) for t in a])
        tris = []
        for i in range(rows - 1):
            for j in range(n):
                a0, a1 = i * n + j, i * n + (j + 1) % n
                tris += [(a0, a1, a0 + n), (a1, a1 + n, a0 + n)]
        return pts, np.array(tris)

    def test_ray_hits(self):
        p, t = self.tube(0.05, 1.3, 1.6)
        d = G.ray_hits(np.array([[0, 0, 1.45], [0, 0, 2.0]]), np.array([[1.0, 0, 0], [1.0, 0, 0]]), p, t)
        self.assertAlmostEqual(d[0], 0.05, delta=0.002)
        self.assertTrue(np.isinf(d[1]))

    def test_collar_follows_the_thinner_neck(self):
        sky_neck = self.tube(0.06, 1.3, 1.6)
        sf_neck = self.tube(0.05, 1.3, 1.6)                       # Starfield's neck 1 cm thinner
        collar, ct = self.tube(0.07, 1.4, 1.5, rows=3)          # 1 cm off Skyrim's neck
        loose = collar * [1.3, 1.3, 1.0]                          # where the fit left it: standing off
        out, n, mx = G.neck_wrap(collar, loose, ct, sky_neck, sf_neck, np.zeros(3), np.zeros(3), 1.2, 1.2)
        r = np.linalg.norm(out[:, :2], axis=1)
        self.assertEqual(n, len(collar))
        self.assertTrue(np.allclose(r, 0.06, atol=0.003))          # 1 cm off the Starfield neck again
        self.assertTrue(np.allclose(out[:, 2], loose[:, 2]))        # horizontal only
        # necks given and the Skyrim ray meets something else first (the shoulders): left alone
        shoulders = self.tube(0.065, 1.3, 1.6)
        out3, n3, _m = G.neck_wrap(collar, loose, ct, shoulders, sf_neck, np.zeros(3), np.zeros(3), 1.2, 1.2,
                                   necks=(sky_neck, sf_neck))
        self.assertEqual(n3, 0)
        out4, n4, _m = G.neck_wrap(collar, loose, ct, sky_neck, sf_neck, np.zeros(3), np.zeros(3), 1.2, 1.2,
                                   necks=(sky_neck, sf_neck))
        self.assertEqual(n4, len(collar))
        far = collar * [1.8, 1.8, 1.0]                             # Skyrim's own gap too big: left alone
        out2, n2, _m = G.neck_wrap(far, far, ct, sky_neck, sf_neck, np.zeros(3), np.zeros(3), 1.2, 1.2)
        self.assertEqual(n2, 0)


class BuryTests(unittest.TestCase):
    def test_hidden_rim_stays_inside(self):
        neck = NeckWrapTests.tube(0.05, 1.3, 1.6, n=32, rows=8)
        nrm = neck[0].copy()
        nrm[:, 2] = 0
        nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
        rim, rt = NeckWrapTests.tube(0.07, 1.40, 1.50, rows=3)    # a collar: bottom row outside, top row pushed out
        sky_gap = np.repeat([0.02, 0.0, -0.02], 24)               # in Skyrim the top row was 2 cm inside the neck
        mask = sky_gap < -G.BURY
        out, n = G.bury(rim, sky_gap, mask, rt, neck[0], neck[1], nrm)
        r = np.linalg.norm(out[:, :2], axis=1)
        self.assertEqual(n, 24)
        self.assertTrue(np.allclose(r[mask], 0.03, atol=0.002))   # 2 cm inside the 5 cm neck
        self.assertTrue((r[~mask] >= 0.05 + G.GAP - 1e-3).all())  # the rest still outside


class DrapeTests(unittest.TestCase):
    @staticmethod
    def plane(z, half=0.3, n=7):
        g = np.linspace(-half, half, n)
        pts = np.array([[x, y, z] for y in g for x in g])
        tris = []
        for j in range(n - 1):
            for i in range(n - 1):
                a = j * n + i
                tris += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
        return pts, np.array(tris)

    def test_surface_below(self):
        p, t = self.plane(1.0)
        h, nz = G.surface_below(np.array([[0.05, 0.02, 1.2], [0.0, 0.0, 0.9], [2.0, 0, 1.2]]), p, t)
        self.assertAlmostEqual(h[0], 1.0)
        self.assertAlmostEqual(nz[0], 1.0)
        self.assertTrue(np.isnan(h[1]) and np.isnan(h[2]))

    def test_cowl_follows_lower_shoulders(self):
        sky_sh = self.plane(1.40)                                 # Skyrim shoulders
        sf_sh = self.plane(1.36)                                  # Starfield's 4 cm lower
        sky = np.array([[0.10, 0.0, 1.43], [-0.12, 0.02, 1.44], [0.10, 0.0, 1.60]])   # 3-4 cm up; one far above
        fitted = sky * [0.8, 0.8, 1.0]                            # where the fit left it: pulled in, same height
        out, n, _mx = G.drape(sky, fitted, [], sky_sh, sf_sh, np.zeros(3), np.zeros(3), 1.35)
        self.assertEqual(n, 2)
        self.assertTrue(np.allclose(out[:2], sky[:2] - [0, 0, 0.04], atol=0.004))   # same spot, 4 cm lower
        self.assertTrue(np.allclose(out[2], fitted[2]))                              # too far above: kept


class ShoulderDropTests(unittest.TestCase):
    def test_field_and_drop(self):
        sky = DrapeTests.plane(1.40)
        sf = DrapeTests.plane(1.36)                               # Starfield's shoulders 4 cm lower
        field = G.shoulder_drop_field(sky[0], sky[1], sf[0], sf[1], np.zeros(2), 2.0)
        self.assertTrue(np.allclose(field, -0.04, atol=1e-6))
        pts = np.array([[0.05, 0.0, 1.50], [0.30, 0.0, 1.50], [0.05, 0.0, 1.20]])   # near the neck; far out; low
        out = G.shoulder_drop(pts, field, np.zeros(2), 1.40)
        self.assertAlmostEqual(out[0, 2], 1.46)
        self.assertAlmostEqual(out[1, 2], 1.50)
        self.assertAlmostEqual(out[2, 2], 1.20)
        self.assertIsNone(G.shoulder_drop_field(sky[0], sky[1], sf[0], sf[1], np.array([5.0, 5.0]), 2.0))


class CollarHeightTests(unittest.TestCase):
    def test_field_brings_the_top_down_to_skyrims(self):
        a = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ring = lambda z: np.column_stack([0.07 * np.sin(a), 0.07 * np.cos(a), np.full(32, z)])  # noqa: E731
        sky = np.concatenate([ring(1.55), ring(1.50)])               # Skyrim top 25 cm under a 1.80 crown
        ours = np.concatenate([ring(1.59), ring(1.50)])              # ours 4 cm higher under the same crown
        vis = np.ones(64, bool)
        f = G.collar_height_field(sky, vis, np.zeros(2), 1.80, ours, vis, np.zeros(2), 1.80)
        self.assertTrue(np.allclose(f, -0.04, atol=1e-6))
        low = np.concatenate([ring(1.53), ring(1.50)])               # already lower: never raised
        self.assertTrue(np.allclose(G.collar_height_field(sky, vis, np.zeros(2), 1.80, low, vis, np.zeros(2), 1.80), 0))
        hidden = np.zeros(64, bool)
        self.assertIsNone(G.collar_height_field(sky, hidden, np.zeros(2), 1.80, ours, hidden, np.zeros(2), 1.80))


class SkirtTests(unittest.TestCase):
    def test_skirt_bones_share_hips_and_thighs(self):
        self.assertEqual(dict(G.skirt_shares("SkirtFBone02")), {"C_Hips": 0.5, "L_Thigh": 0.25, "R_Thigh": 0.25})
        self.assertEqual(dict(G.skirt_shares("SkirtLBone01")), {"C_Hips": 0.6, "L_Thigh": 0.4})
        self.assertEqual(G.skirt_shares("NPC L Thigh [LThg]"), [])
        w = G.sf_weights(["SkirtRBone03", THG], [[(0, 1.0)], [(0, 0.3), (1, 0.7)]], {"C_Hips", "R_Thigh", "L_Thigh"},
                         {})
        self.assertEqual(dict(w[0]), {"C_Hips": 0.6, "R_Thigh": 0.4})
        self.assertEqual(G.skirt_weighted(["SkirtRBone03", THG], [[(0, 1.0)], [(0, 0.3), (1, 0.7)]]).tolist(),
                         [True, False])


class SkirtGradientTests(unittest.TestCase):
    def test_hips_at_top_thighs_below_split_by_side(self):
        j = {PELV: at([0, 0, 1.0]), "NPC L Thigh [LThg]": at([0.1, 0, 0.95]), "NPC R Thigh [RThg]": at([-0.1, 0, 0.95]),
             "NPC L Calf [LClf]": at([0.1, 0, 0.5]), "NPC R Calf [RClf]": at([-0.1, 0, 0.5])}
        w = G.skirt_gradient(np.array([[0, 0, 1.0], [0.15, 0, 0.5], [0, 0.1, 0.75]]), j)
        self.assertAlmostEqual(dict(w[0])["C_Hips"], 1 - G.SKIRT_THIGH[0])
        self.assertAlmostEqual(dict(w[0])["L_Thigh"], G.SKIRT_THIGH[0] / 2)
        self.assertEqual(sorted(dict(w[1])), ["C_Hips", "L_Thigh"])            # left side, at the knee
        self.assertAlmostEqual(dict(w[1])["L_Thigh"], G.SKIRT_THIGH[1])
        self.assertAlmostEqual(dict(w[2])["L_Thigh"], dict(w[2])["R_Thigh"])   # front centre: both thighs
        self.assertIsNone(G.skirt_gradient(np.zeros((1, 3)), {}))


class HangSkirtTests(unittest.TestCase):
    def test_hull_radius(self):
        sq = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1], [0, 0]], float)
        h = G._hull(sq)
        self.assertEqual(len(h), 4)
        r = G._hull_radius(h, np.array([0.0, np.pi / 2, np.pi / 4]))
        self.assertTrue(np.allclose(r, [1.0, 1.0, np.sqrt(2)]))

    def test_flared_skirt_hangs_at_its_length(self):
        body, _t = NeckWrapTests.tube(0.15, 0.4, 1.0, n=32, rows=13)     # hips / legs: a 15 cm tube
        a = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        ring = lambda r, z: np.column_stack([r * np.sin(a), r * np.cos(a), np.full(16, z)])   # noqa: E731
        sky = np.concatenate([ring(0.17, 0.95), ring(0.22, 0.85), ring(0.27, 0.75)])   # flared like an A
        out, n = G.hang_skirt(sky.copy(), np.ones(48, bool), body, np.zeros(3), sky_pts=sky, sky_axis=np.zeros(3))
        r = np.hypot(out[:, 0], out[:, 1])
        self.assertEqual(n, 32)                                      # the top ring stays
        exp_hem = 0.15 + G.HANG_GAP + G.HANG_KEEP * 0.12        # outline + gap + kept share of the 12 cm flare
        self.assertTrue(np.allclose(r[32:], exp_hem, atol=0.005))
        self.assertTrue((r[16:32] < 0.22).all() and (r[16:32] > 0.15).all())   # in from the flare, off the legs
        L = np.hypot(0.27 - 0.17, 0.20)
        self.assertTrue(np.allclose(out[32:, 2], 0.95 - np.sqrt(L ** 2 - (exp_hem - 0.17) ** 2), atol=0.01))
        self.assertLess(out[32, 2], 0.75)                                    # longer than the flared hem


class WrapParamsTests(unittest.TestCase):
    def test_head_joint_stands_in_for_the_neck(self):
        tri = (np.eye(3), np.array([[0, 1, 2]]))
        j = {"NPC L Clavicle [LClv]": at([0.05, 0, 1.4]), "NPC Head [Head]": at([0, 0.01, 1.6])}
        w = {"L_Clavicle": at([0.05, 0, 1.38]), "C_Head": at([0, 0.02, 1.58])}
        r = G.wrap_params((tri, tri), np.eye(3), [[0, 1, 2]], np.eye(3), [[0, 1, 2]], j, w)
        self.assertIsNotNone(r)
        self.assertTrue(np.allclose(r[2], [0, 0.01, 1.6]) and np.allclose(r[3], [0, 0.02, 1.58]))


class StretchTests(unittest.TestCase):
    def test_edge_stretch(self):
        sky = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        now = sky * [2.0, 1.0, 1.0]
        st = sorted(G.edge_stretch(sky, now, [(0, 1, 2)]).round(3).tolist())
        self.assertEqual(st, [1.0, round(np.sqrt(5) / np.sqrt(2), 3), 2.0])
        self.assertEqual(len(G.edge_stretch(sky, now, [(0, 1, 2)], mask=[True, True, False])), 0)


class TransplantTests(unittest.TestCase):
    def test_neck_rim_centre(self):
        body, t = NeckWrapTests.tube(0.06, 1.3, 1.5)               # an open tube: rims at 1.3 and 1.5
        c = G.neck_rim_centre(body, t, window=0.05)
        self.assertTrue(np.allclose(c, [0, 0, 1.5], atol=1e-9))

    def test_collar_copied_whole_near_the_opening(self):
        sky = np.array([[0.05, 0, 1.5], [0.30, 0, 1.3]])
        fitted = np.array([[0.04, 0, 1.47], [0.31, 0, 1.25]])
        out, w = G.collar_transplant(sky, fitted, (np.array([0, 0, 1.5]), np.array([0, 0.01, 1.45])))
        self.assertTrue(np.allclose(out[0], [0.05, 0.01, 1.45]))        # copied: same offset from the opening
        self.assertTrue(np.allclose(out[1], fitted[1]))                  # far: the fit's
        self.assertEqual(w.tolist(), [1.0, 0.0])


class FaceLiftTests(unittest.TestCase):
    def test_face_dipping_into_a_bump_is_lifted(self):
        body = np.array([[-1, -1, 0], [1, -1, 0], [0, 1, 0], [0, 0, 0.02]], float)      # a 2 cm bump in the middle
        bt = [(0, 1, 3), (1, 2, 3), (2, 0, 3)]
        bn = np.tile([0, 0, 1.0], (4, 1))
        gear = np.array([[-0.05, -0.05, 0.022], [0.05, -0.05, 0.022], [0.0, 0.05, 0.022]])   # corners just over it
        gear[:, :2] *= 6                                                     # a big face over the bump's top
        gear[:, 2] = [0.016, 0.016, 0.016]                                  # corners 2 mm out, centre 4 mm in
        out, n = G.push_faces_out(gear, [(0, 1, 2)], body, bt, bn)
        c = out.mean(0)
        _cp, dep, _d = G.closest_on_mesh(c[None], body, np.array(bt), bn)
        self.assertGreater(n, 0)
        self.assertGreaterEqual(dep[0], G.FACE_GAP - 1e-4)


class FinalRelaxTests(unittest.TestCase):
    def test_spike_smoothed_and_kept_outside(self):
        body = DrapeTests.plane(0.0, half=0.5, n=11)
        bn = np.tile([0, 0, 1.0], (len(body[0]), 1))
        sky, st = DrapeTests.plane(0.02, half=0.3, n=7)
        noisy = sky.copy()
        noisy[24, 2] += 0.02                                   # one vertex pushed up 2 cm by some step
        out = G.final_relax(sky, noisy, st, body[0], body[1], bn, np.ones(len(sky), bool))
        self.assertLess(out[24, 2] - 0.02, 0.01)               # the spike is spread out
        self.assertTrue((out[:, 2] >= G.GAP - 1e-6).all())     # still outside the body


class KeepHiddenTests(unittest.TestCase):
    def test_hidden_panel_put_back_inside(self):
        body = DrapeTests.plane(0.0, half=0.5, n=11)
        bn = np.tile([0, 0, 1.0], (len(body[0]), 1))
        pts = np.array([[0, 0, 0.004], [0.1, 0, 0.004], [0.2, 0, -0.05]])
        out, n = G.keep_hidden(pts, np.array([-0.01, 0.002, -0.08]), body[0], body[1], bn)
        self.assertEqual(n, 1)
        self.assertAlmostEqual(out[0, 2], -0.01, places=4)      # back to its Skyrim depth
        self.assertAlmostEqual(out[1, 2], 0.004)                 # visible in Skyrim: untouched
        self.assertAlmostEqual(out[2, 2], -0.05)                 # already deep enough: untouched


class VisibilityTests(unittest.TestCase):
    def test_seen_from_outside(self):
        box, bt = NeckWrapTests.tube(0.10, 1.0, 1.2, n=24, rows=5)          # an open tube (a sleeve)
        q = np.array([[0.0, 0.0, 1.1],          # inside the tube, middle: hidden from the side views
                      [0.13, 0.0, 1.1]])        # outside it: seen
        seen = G.seen_from_outside(q, box, bt, views=[(az, 0) for az in range(0, 360, 45)])
        self.assertEqual(seen.tolist(), [False, True])
        top = G.seen_from_outside(q, box, bt, views=[(0, 89)])                # down the open end
        self.assertTrue(top[0])


class SeamTests(unittest.TestCase):
    def test_seam_copies_smoothed_together(self):
        pts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 0, 0], [1, 1, 0]], float)   # vertex 3 copies 1
        tris = [(0, 1, 2), (3, 4, 2)]
        st, canon = G.seam_tris(pts, tris)
        self.assertEqual(canon.tolist(), [0, 1, 2, 1, 4])
        self.assertEqual(st.tolist(), [[0, 1, 2], [1, 4, 2]])
        moved = pts.copy()
        moved[4, 2] = 1.0
        out = G.with_seams(G.smooth_moves(pts, G.with_seams(moved, canon), st, rounds=2), canon)
        self.assertTrue(np.allclose(out[1], out[3]))                      # both sides of the seam alike


class MorphTests(unittest.TestCase):
    def test_morph_path(self):
        self.assertEqual(G.morph_path("S2S\\Ralof_outfit.nif", "StormCloak"),
                         "meshes/morphs/s2s/ralof_outfit/chargen/stormcloak/morph.dat")
        self.assertEqual(G.morph_path("meshes/clothes/naked/naked_m.nif", "Naked_M_Swimsuit:0"),
                         "meshes/morphs/clothes/naked/naked_m/chargen/naked_m_swimsuit/morph.dat")

    def test_morph_deltas_follow_the_body(self):
        from fo4sf import sfmorph
        body = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
        m = sfmorph.parse(sfmorph.build(3, ["Overweight", "Thin"],
                                        {"Overweight": {0: (0.05, 0, 0), 1: (0.05, 0, 0), 2: (0.05, 0, 0)},
                                         "Thin": {1: (0, 0.02, 0)}}))
        d, extra = G.morph_deltas(np.array([[0.01, 0, 0], [0.99, 0.0, 0.0]]), body, m, k=1)
        self.assertAlmostEqual(d["Overweight"][0][0], 0.05, places=3)
        self.assertNotIn(0, d["Thin"])
        self.assertAlmostEqual(d["Thin"][1][1], 0.02, places=3)
        self.assertEqual(extra["Thin"][1], sfmorph.NEUTRAL_EXTRA)        # the body's words (no change)


class EnvelopeTests(unittest.TestCase):
    def test_box_fit_and_region(self):
        src = np.array([[0, 0, 0], [0.1, 0.25, 0.08]], float)
        dst = np.array([[0.01, -0.02, -0.01], [0.11, 0.28, 0.07]], float)
        m = G.box_fit(src, dst)
        out = src @ m[:3, :3].T + m[:3, 3]
        self.assertTrue(np.allclose(out, dst, atol=1e-9))
        big = G.box_fit(src, src * 3)                               # clamped
        self.assertAlmostEqual(big[0, 0], G.ENVELOPE_SCALE[1])
        pts = np.arange(9, dtype=float).reshape(3, 3)
        r = G.region(pts, ["A", "B"], [[(0, 1.0)], [(0, 0.4), (1, 0.6)], [(1, 1.0)]], {"A"})
        self.assertEqual(len(r), 1)

    def test_feet_reported_in_fit(self):
        bones = [FT, TOE]
        joints = {b: at(SKY[b]) for b in (PELV, SPN0, SPN1, SPN2, NECK, HEAD, THG, CLF, FT, TOE)}
        rng = np.random.default_rng(3)
        foot = rng.uniform([0.05, -0.05, 0.0], [0.15, 0.2, 0.08], size=(40, 3))
        body = G.SkyShape(b"Body", foot, np.tile([0, 0, 1.0], (40, 1)), [(0, 0)] * 40, [(0, 1, 2)], bones,
                          [[(0, 1.0)]] * 40, joints)
        world = {f: at(SKY[s_]) for s_, f in ((PELV, "C_Hips"), (SPN0, "C_Spine"), (SPN1, "C_Spine1"),
                                              (SPN2, "C_Chest"), (NECK, "C_Neck"), (HEAD, "C_Head"),
                                              (THG, "L_Thigh"), (CLF, "L_Calf"), (FT, "L_Foot"), (TOE, "L_Toe"))}
        sf_foot = foot * [1.0, 1.2, 1.0]                            # Starfield's foot 20 % longer
        res = G.fit([], [body], world, sf_foot, np.array([[0, 1, 2]]), sf_body_weights=[[("L_Foot", 1.0)]] * 40,
                    size_feet=True)
        self.assertAlmostEqual(res.report["feet"]["L"]["scale"][1], 1.2, places=1)


class NearWeightTests(unittest.TestCase):
    def test_body_weights_near(self):
        body = np.array([[0, 0, 0], [1, 0, 0]], float)
        nrm = np.array([[0, 0, 1.0], [0, 0, 1.0]])
        bw = [[("L_Foot", 1.0)], [("L_Calf", 1.0)]]
        pts = np.array([[0, 0, 0.01], [0, 0, 0.0375], [1, 0, 0.2]])
        own = [[("L_Calf", 1.0)]] * 3
        out, n = G.body_weights_near(pts, own, body, nrm, bw, {"L_Foot", "L_Calf"})
        self.assertEqual(out[0], [("L_Foot", 1.0)])                   # on the body: the body's weights
        self.assertAlmostEqual(dict(out[1])["L_Foot"], 0.5)          # half way: blended
        self.assertEqual(out[2], [("L_Calf", 1.0)])                   # far: its own
        self.assertEqual(n, 2)


class WeldTests(unittest.TestCase):
    def test_weld_seam_copies(self):
        orig = np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0]], float)
        moved = np.array([[0, 0, 0.01], [0, 0, 0.03], [1, 0, 0.5]], float)
        out, n = G.weld(orig, moved)
        self.assertEqual(n, 2)
        self.assertTrue(np.allclose(out[0], [0, 0, 0.02]) and np.allclose(out[1], [0, 0, 0.02]))
        self.assertTrue(np.allclose(out[2], moved[2]))


class NeckAndFoldTests(unittest.TestCase):
    def test_neck_squash(self):
        params = (0.5, 1.4, np.array([0.0, 0.0]))
        pts = np.array([[0.0, 0.0, 1.6], [0.3, 0.0, 1.6], [0.0, 0.0, 1.3]])
        out = G.neck_squash(pts, params)
        self.assertAlmostEqual(out[0, 2], 1.5)                    # on the neck: halved above the clavicles
        self.assertAlmostEqual(out[1, 2], 1.6)                    # out at the shoulder: untouched
        self.assertAlmostEqual(out[2, 2], 1.3)                    # below the clavicles: untouched
        joints = {"NPC L Clavicle [LClv]": np.eye(4), "NPC Head [Head]": np.eye(4)}
        joints["NPC Head [Head]"][2, 3] = 0.4
        world = {"L_Clavicle": np.eye(4), "C_Head": np.eye(4), "C_Neck": np.eye(4)}
        world["C_Head"][2, 3] = 0.3
        r, base, _axis = G.neck_squash_params(joints, {"NPC Spine2 [Spn2]": np.eye(4)}, world)
        self.assertAlmostEqual(r, 0.75)

    def test_smooth_moves(self):
        base = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], float)
        pts = base.copy()
        pts[0, 2] = 0.04                                          # one vertex pushed alone
        out = G.smooth_moves(base, pts, [(0, 1, 2), (1, 3, 2)], rounds=1)
        self.assertLess(out[0, 2], 0.04)
        self.assertGreater(out[3, 2], -1e-12)
        self.assertAlmostEqual(out[:, 2].sum(), 0.04 / 3 + 0.04 / 4 * 2, places=6)


class BindTests(unittest.TestCase):
    def test_frame_and_binds(self):
        frame = at([0, 0, 1.632])
        binds = {}
        for b in ("C_Hips", "L_Calf"):
            m = np.linalg.inv(WORLD[b]) @ frame
            binds[b] = ((0, 0, 0, 0.1), tuple(m[:3, :3].reshape(9)), tuple(m[:3, 3]), 1.0)
        f = G.mesh_frame(binds, WORLD)
        self.assertTrue(np.allclose(f, frame))
        out = G.skeleton_binds(["L_Foot"], WORLD, f)
        rot, trans = np.array(out["L_Foot"][1]).reshape(3, 3), np.array(out["L_Foot"][2])
        # a mesh point at the foot joint lands at the bone origin
        p_mesh = np.linalg.inv(frame)[:3, :3] @ SF["L_Foot"] + np.linalg.inv(frame)[:3, 3]
        self.assertTrue(np.allclose(rot @ p_mesh + trans, 0, atol=1e-9))



class KeepTuckedTests(unittest.TestCase):
    def test_hidden_tab_drawn_in_to_its_skyrim_gap_visible_left(self):
        import numpy as np
        from fo4sf import gearfit as G
        g = np.linspace(-0.3, 0.3, 7)
        body = np.array([[x, y, 0.0] for y in g for x in g])
        bt = []
        for j in range(6):
            for i in range(6):
                a = j * 7 + i
                bt += [(a, a + 1, a + 7), (a + 1, a + 8, a + 7)]
        bn = np.tile([0.0, 0.0, 1.0], (len(body), 1))
        pts = np.array([[0, 0, 0.04], [0.05, 0, 0.04], [0, 0.05, 0.001]])
        sky_gap = np.array([0.0015, 0.0015, 0.0015])
        tucked = np.array([True, False, True])
        out, n = G.keep_tucked(pts, sky_gap, tucked, body, bt, bn)
        self.assertEqual(n, 1)
        self.assertAlmostEqual(out[0, 2], G.TUCK_MIN, places=4)      # under gear left at GAP
        self.assertAlmostEqual(out[1, 2], 0.04)                          # seen in Skyrim: untouched
        self.assertAlmostEqual(out[2, 2], 0.001)                         # never pushed out


class SeenFromOutsideTests(unittest.TestCase):
    def test_a_lid_far_above_the_query_still_hides_it(self):
        import numpy as np
        from fo4sf import gearfit as G
        # a closed box 0.6 m tall; the query point sits low inside it; its lid is far above the query
        c = np.array([[x, y, z] for z in (0.0, 0.6) for y in (-0.1, 0.1) for x in (-0.1, 0.1)])
        quads = [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)]
        tris = [t for a, b, cc, d in quads for t in ((a, b, cc), (a, cc, d))]
        self.assertFalse(G.seen_from_outside(np.array([[0.0, 0.0, 0.05]]), c, tris)[0])


class SmoothFinalTests(unittest.TestCase):
    def test_ripples_from_the_fit_smoothed_and_kept_outside(self):
        import numpy as np
        from fo4sf import gearfit as G
        n = 25
        g = np.linspace(-0.12, 0.12, n)
        grid = np.array([[x, y, 0.0] for y in g for x in g])
        tris = []
        for j in range(n - 1):
            for i in range(n - 1):
                a = j * n + i
                tris += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
        body = grid.copy()
        bn = np.tile([0.0, 0.0, 1.0], (len(body), 1))
        base = grid + [0, 0, 0.006]
        pts = base.copy()
        pts[:, 2] += 0.004 * np.sign(np.sin(grid[:, 0] * 160))       # the fit's moves: a 4 mm ripple every 2 cm
        out, _n = G.smooth_final(base, pts, tris, body, tris, bn)
        inner = (np.abs(grid[:, 0]) < 0.08) & (np.abs(grid[:, 1]) < 0.08)
        self.assertLess(np.ptp(out[inner, 2]), 0.25 * np.ptp(pts[inner, 2]))
        self.assertTrue((out[:, 2] >= G.GAP * G.SMOOTH_FLOOR - 1e-6).all())
        pinned = np.zeros(len(pts), bool)
        pinned[0] = True
        out2, _n = G.smooth_final(base, pts, tris, body, tris, bn, fixed=pinned)
        self.assertTrue(np.allclose(out2[0], pts[0]))


class LiftToTests(unittest.TestCase):
    def test_masked_points_lifted_to_their_own_gap_outward_only(self):
        import numpy as np
        from fo4sf import gearfit as G
        g = np.linspace(-0.3, 0.3, 7)
        body = np.array([[x, y, 0.0] for y in g for x in g])
        bt = []
        for j in range(6):
            for i in range(6):
                a = j * 7 + i
                bt += [(a, a + 1, a + 7), (a + 1, a + 8, a + 7)]
        bn = np.tile([0.0, 0.0, 1.0], (len(body), 1))
        pts = np.array([[0, 0, 0.003], [0.05, 0, 0.003], [0, 0.05, 0.02], [0.05, 0.05, -0.004]])
        out, n = G.lift_to(pts, np.full(4, 0.008), np.array([True, False, True, True]), body, bt, bn)
        self.assertEqual(n, 1)
        self.assertAlmostEqual(out[0, 2], 0.008)
        self.assertAlmostEqual(out[1, 2], 0.003)     # not masked
        self.assertAlmostEqual(out[2, 2], 0.02)      # already farther out
        self.assertAlmostEqual(out[3, 2], -0.004)    # inside: left


class ArmWeightsTests(unittest.TestCase):
    def test_sleeve_by_the_armpit_takes_the_arms_skin_weights(self):
        import numpy as np
        from fo4sf import gearfit as G
        body = np.array([[0.0, 0.0, 0.0], [0.03, 0.0, 0.0]])          # a chest vertex nearer, an arm vertex farther
        nrm = np.array([[0.0, 1.0, 0.0], [0.0, 1.0, 0.0]])
        bw = [[("C_Chest", 1.0)], [("L_Arm", 1.0)]]
        pts = np.array([[0.005, 0.01, 0.0], [0.005, 0.01, 0.0]])
        own = [[("L_Arm", 0.7), ("L_Clavicle", 0.3)], [("C_Spine2", 1.0)]]
        out, n = G.body_weights_near(pts, own, body, nrm, bw, {"C_Chest", "L_Arm", "L_Clavicle", "C_Spine2"},
                                     limb=True)
        self.assertGreater(dict(out[0]).get("L_Arm", 0), 0.75)       # sleeve: mostly the arm's skin
        self.assertEqual(dict(out[1]), {"C_Chest": 1.0})     # bodice: the chest's skin
        # an armhole rim Skyrim weights half to the arm: half the arm's skin, half the chest's
        out2, _n = G.body_weights_near(pts[:1], [[("L_Arm", 0.5), ("C_Spine2", 0.5)]], body, nrm, bw,
                                       {"C_Chest", "L_Arm", "C_Spine2"}, limb=True)
        self.assertAlmostEqual(dict(out2[0]).get("L_Arm", 0), 0.5, places=1)


class SmoothPoseTests(unittest.TestCase):
    def test_weight_dents_smoothed_the_skeletons_move_kept(self):
        import numpy as np
        from fo4sf import gearfit as G
        n = 21
        g = np.linspace(-0.1, 0.1, n)
        rest = np.array([[x, y, 0.0] for y in g for x in g])
        tris = []
        for j in range(n - 1):
            for i in range(n - 1):
                a = j * n + i
                tris += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
        move = rest * 0.05 + [0.0, 0.02, 0.03]                                  # the skeletons' (smooth) move
        dent = np.where((np.arange(len(rest)) % 2)[:, None] == 1, [0.0, 0.0, 0.01], 0.0)   # weights' dents
        out = G.smooth_pose(rest, rest + move + dent, tris)
        inner = (np.abs(rest[:, 0]) < 0.06) & (np.abs(rest[:, 1]) < 0.06)
        err = out - (rest + move)
        self.assertLess(np.ptp(err[inner, 2]), 0.002)                          # the dents gone
        self.assertLess(np.abs(err[inner] - err[inner].mean(0)).max(), 0.002)  # the smooth move kept
        self.assertTrue(np.allclose(G.smooth_pose(rest, rest + move, tris, rounds=0), rest + move))


class ArmTopGapTests(unittest.TestCase):
    def test_top_of_the_upper_arm_gets_the_arm_gap_fading_to_gap(self):
        import numpy as np
        from fo4sf import gearfit as G

        def at_(p):
            m = np.eye(4)
            m[:3, 3] = p
            return m
        world = {"L_Biceps": at_([0.15, 0, 1.40]), "L_Forearm": at_([0.35, 0, 1.20])}
        pts = np.array([[0.18, 0.04, 1.37], [0.30, 0.04, 1.25], [0.18, 0.04, 1.37]])
        target, mask = G.arm_top_gap(pts, np.array([0.9, 0.9, 0.1]), world)
        self.assertTrue(mask[0] and not mask[2])                      # a sleeve near the shoulder; not the bodice
        self.assertAlmostEqual(target[0], G.ARM_GAP)
        self.assertFalse(mask[1] and target[1] > G.GAP)               # down the arm: the normal gap


class EndShareTests(unittest.TestCase):
    def test_share_on_foot_and_hand_bones(self):
        from fo4sf import gearfit as G
        bones = ["NPC L Calf [LClf]", "NPC L Foot [Lft ]", "NPC L Toe0 [LToe]", "NPC R Hand [RHnd]"]
        sh = G.end_share(bones, [[(0, 1.0)], [(0, 0.5), (1, 0.5)], [(2, 1.0)], [(3, 0.2), (0, 0.8)]])
        self.assertEqual([round(x, 2) for x in sh], [0.0, 0.5, 1.0, 0.2])


class SkinThroughTests(unittest.TestCase):
    def test_a_bump_through_the_gear_pushes_it_out(self):
        import numpy as np
        from fo4sf import gearfit as G
        n = 15
        g = np.linspace(-0.05, 0.05, n)
        gear = np.array([[x, y, 0.004] for y in g for x in g])
        tris = []
        for j in range(n - 1):
            for i in range(n - 1):
                a = j * n + i
                tris += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
        body = np.array([[0.0, 0.0, 0.010], [0.04, 0.04, 0.0]])        # a toe tip 6 mm through the gear's middle
        bn = np.tile([0.0, 0.0, 1.0], (2, 1))
        out, moved = G.skin_through(gear, tris, np.ones(len(gear), bool), body, bn, rounds=8)
        A, B, C = G.with_normals(out, tris)
        _c, d, _x = G.closest_on_mesh(body[:1], A, B, C)
        self.assertLess(d[0], 0.0)                                       # under the gear now
        self.assertGreater(moved, 0)
        self.assertLess(np.abs(out[:, 2] - 0.004).max(), 0.03)          # a local bump, not a jump


class CollarSpreadTests(unittest.TestCase):
    def test_one_direction_not_dragged_far_below_the_rest(self):
        import numpy as np
        from fo4sf import gearfit as G
        a = np.linspace(0, 2 * np.pi, 64, endpoint=False)
        ring = lambda z: np.column_stack([0.1 * np.sin(a), 0.1 * np.cos(a), z])     # noqa: E731
        sky = ring(np.full(64, 1.4))                              # 20 cm below a 1.6 m crown all round
        ours = ring(np.where(a < np.pi / 4, 1.55, 1.42))          # one sector 13 cm too high, the rest 2 cm
        f = G.collar_height_field(sky, np.ones(64, bool), (0, 0), 1.6, ours, np.ones(64, bool), (0, 0), 1.6)
        self.assertGreaterEqual(f.min(), np.median(f) - G.COLLAR_SPREAD - 0.01)


class RingRestoreTests(unittest.TestCase):
    def test_a_pinched_opening_gets_its_round_shape_back(self):
        import numpy as np
        from fo4sf import gearfit as G
        # an annulus (the armhole's rim area) round (0, 0, 0)
        a = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        rings = [0.05, 0.06, 0.07, 0.09]
        base = np.array([[r * np.cos(t), r * np.sin(t), 0.0] for r in rings for t in a])
        tris = []
        for j in range(len(rings) - 1):
            for i in range(32):
                p0, p1, q0, q1 = j * 32 + i, j * 32 + (i + 1) % 32, (j + 1) * 32 + i, (j + 1) * 32 + (i + 1) % 32
                tris += [(p0, p1, q0), (p1, q1, q0)]
        pinched = base.copy()
        pinched[:32, 1] *= np.where(base[:32, 1] < 0, 0.4, 1.0)            # the rim squeezed at the bottom
        out, n = G.ring_restore(base, pinched, tris, [(0.0, 0.0, 0.0)])
        r = np.linalg.norm(out[:32] - out[:32].mean(0), axis=1)
        self.assertGreater(n, 0)
        self.assertLess(np.ptp(r), 0.25 * np.ptp(np.linalg.norm(pinched[:32] - pinched[:32].mean(0), axis=1)))
        out2, n2 = G.ring_restore(base, pinched, tris, [(0.0, 0.0, 0.0)], arm=np.ones(len(base)))
        self.assertEqual(n2, 0)                                           # a sleeve's edge: left alone


class SmoothShareNearTests(unittest.TestCase):
    def test_share_blends_across_separate_parts(self):
        import numpy as np
        from fo4sf import gearfit as G
        pts = np.array([[0.0, 0, 0], [0.005, 0, 0], [0.5, 0, 0]])         # two parts touching, one far away
        out = G.smooth_share_near(np.array([0.0, 1.0, 1.0]), pts)
        self.assertLess(abs(out[0] - out[1]), 0.1)                          # no jump across the join
        self.assertGreater(out[0], 0.3)
        self.assertAlmostEqual(out[2], 1.0)


class JoinKeepTests(unittest.TestCase):
    def test_own_weights_kept_at_the_sleeve_tunic_join(self):
        import numpy as np
        from fo4sf import gearfit as G
        pts = np.array([[0.0, 0, 0], [0.01, 0, 0], [0.05, 0, 0], [0.2, 0, 0]])
        k = G.join_keep(np.array([0.0, 1.0, 1.0, 1.0]), pts)    # tunic | sleeve touching it | sleeve | far down
        self.assertEqual(k[0], 1.0)
        self.assertEqual(k[1], 1.0)
        self.assertTrue(0 < k[2] < 1)
        self.assertEqual(k[3], 0.0)
        self.assertEqual(dict(G.blend_weights([("A", 1.0)], [("B", 1.0)], 0.25)), {"A": 0.25, "B": 0.75})


class PartLinkTests(unittest.TestCase):
    def test_separate_parts_smoothed_together(self):
        import numpy as np
        from fo4sf import gearfit as G
        # two strips side by side, 5 mm apart, not joined by any triangle
        a = np.array([[x, 0.0, 0.0] for x in np.linspace(0, 0.1, 6)] + [[x, 0.01, 0.0] for x in np.linspace(0, 0.1, 6)])
        b = a + [0, 0.015, 0]
        pts = np.concatenate([a, b])
        tris = []
        for off in (0, 12):
            for i in range(5):
                tris += [(off + i, off + i + 1, off + 6 + i), (off + i + 1, off + 7 + i, off + 6 + i)]
        st, canon = G.seam_tris(pts, tris)
        moved = pts.copy()
        moved[12:, 2] += 0.02                                   # the second part moved, the first not
        sm = G.with_seams(G.smooth_moves(pts, moved, st, rounds=20), canon)
        self.assertLess(abs(sm[6:12, 2].mean() - sm[12:18, 2].mean()), 0.005)   # the facing rows move together
        st0, _c = G.seam_tris(pts, tris, join=False)
        self.assertEqual(len(st0), len(tris))


class JoinWeightsTests(unittest.TestCase):
    def test_both_sides_of_a_join_share_weights(self):
        import numpy as np
        from fo4sf import gearfit as G
        a = np.array([[x, 0.0, 0.0] for x in np.linspace(0, 0.1, 6)] + [[x, 0.01, 0.0] for x in np.linspace(0, 0.1, 6)])
        pts = np.concatenate([a, a + [0, 0.015, 0]])
        tris = []
        for off in (0, 12):
            for i in range(5):
                tris += [(off + i, off + i + 1, off + 6 + i), (off + i + 1, off + 7 + i, off + 6 + i)]
        w = [[("C_Chest", 1.0)]] * 12 + [[("L_Biceps", 1.0)]] * 12
        out = G.join_weights(pts, tris, w)
        for i in range(6, 12):                       # the torso part's edge row and the sleeve's facing row
            self.assertAlmostEqual(dict(out[i]).get("L_Biceps", 0), dict(out[i + 6]).get("L_Biceps", 0), places=6)
        # one ring away it fades back towards its own weights
        self.assertGreater(dict(out[23]).get("L_Biceps", 0), dict(out[17]).get("L_Biceps", 0))
        self.assertGreater(dict(out[0]).get("C_Chest", 0), dict(out[6]).get("C_Chest", 0))


def _ref_closest_on_mesh(points, verts, tris, vnrm, k=6):
    """The per-point version (before 2026-11-12), the reference the vectorised one must match."""
    tris = np.asarray(tris, int).reshape(-1, 3)
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    fn[np.einsum("ij,ij->i", fn, vnrm[tris].sum(1)) < 0] *= -1
    vt = [[] for _ in range(len(verts))]
    for t, tri in enumerate(tris):
        for v in tri:
            vt[v].append(t)
    vv = (verts * verts).sum(1)
    bp, bd, bs, bn = np.zeros_like(points), np.full(len(points), np.inf), np.zeros(len(points)), np.zeros_like(points)
    d2 = (points * points).sum(1)[:, None] + vv[None, :] - 2.0 * points @ verts.T
    near = np.argpartition(d2, k - 1, axis=1)[:, :k]
    for j in range(len(points)):
        cand = np.unique([t for v in near[j] for t in vt[v]])
        if not len(cand):
            continue
        cp = G._closest_on_triangles(points[j], a[cand], b[cand], c[cand])
        dist = np.linalg.norm(cp - points[j], axis=1)
        i = int(np.argmin(dist))
        bp[j], bd[j], bs[j], bn[j] = cp[i], dist[i], float((points[j] - cp[i]) @ fn[cand[i]]), fn[cand[i]]
    return bp, bs, bd, bn


class SpeedEquivalenceTests(unittest.TestCase):
    """2026-11-12 (owner: outfit conversion took hours): the vectorised closest-point search and visibility
    rasteriser give the same numbers as the per-point / per-face versions they replace."""

    def test_closest_on_mesh_matches_per_point(self):
        rng = np.random.default_rng(7)
        v = rng.normal(size=(400, 3))
        t = rng.integers(0, 400, size=(700, 3))
        t[:5] = t[0]                                         # repeated triangles: equal distances, lowest id wins
        n = rng.normal(size=(400, 3))
        q = np.concatenate([rng.normal(size=(300, 3)), v[:20]])           # some exactly on vertices
        new = G.closest_on_mesh(q, v, t, n, with_normals=True)
        ref = _ref_closest_on_mesh(q, v, t, n)
        for x, y in zip(new, ref):
            self.assertTrue(np.array_equal(x, y))
        p, s, d = G.closest_on_mesh(np.zeros((0, 3)), v, t, n)
        self.assertEqual((len(p), len(s), len(d)), (0, 0, 0))

    def test_raster_matches_per_face(self):
        rng = np.random.default_rng(3)
        n = 60
        X, Y, Z = rng.uniform(-5, 65, 300), rng.uniform(-5, 65, 300), rng.normal(size=300)
        faces = rng.integers(0, 300, size=(400, 3))
        faces[:3] = [[0, 1, 1], [2, 2, 2], [3, 4, 5]]                     # degenerate ones skipped
        zb = np.full((n, n), -np.inf)
        G._raster_max(zb, X, Y, Z, faces, n, most=5000)                    # small batches
        ref = np.full((n, n), -np.inf)
        for f in faces:
            x, y = X[f], Y[f]
            x0, x1 = max(0, int(np.floor(x.min()))), min(n - 1, int(np.ceil(x.max())))
            y0, y1 = max(0, int(np.floor(y.min()))), min(n - 1, int(np.ceil(y.max())))
            if x0 > x1 or y0 > y1:
                continue
            den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(den) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
            w1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
            w2 = 1 - w0 - w1
            m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            z = w0 * Z[f[0]] + w1 * Z[f[1]] + w2 * Z[f[2]]
            sub = ref[y0:y1 + 1, x0:x1 + 1]
            np.maximum(sub, np.where(m, z, -np.inf), out=sub)
        self.assertTrue(np.array_equal(zb, ref))



    # 2026-11-30 (owner: "why the outfit converter takes so long"): the per-vertex loops below were replaced by
    # whole-mesh numpy and per-mesh caches; each must give the same numbers, to the bit, as the code it replaced

    def _mesh(self, rng, n=900, parts=True):
        p = rng.uniform(0, 0.12, size=(n, 3))
        p[: n // 10] = p[n // 10: 2 * (n // 10)]                      # UV-seam copies: same position
        t = rng.integers(0, n, size=(n, 3))
        if parts:                                                     # many separate small parts
            t[:, 1] = np.minimum(t[:, 0] + rng.integers(0, 3, size=n), n - 1)
            t[:, 2] = np.minimum(t[:, 1] + rng.integers(0, 3, size=n), n - 1)
        return p, t

    def test_smooth_moves_matches_per_vertex(self):
        rng = np.random.default_rng(11)
        p, t = self._mesh(rng, parts=False)
        base = p + rng.normal(scale=0.004, size=p.shape)
        nb = G._neighbours_raw(len(p), t)
        d = p - base
        for _ in range(5):
            d = np.array([(d[v] + d[nb[v]].sum(0)) / (1 + len(nb[v])) if len(nb[v]) else d[v] for v in range(len(d))])
        self.assertTrue(np.array_equal(G.smooth_moves(base, p, t, rounds=5), base + d))

    def test_part_links_matches_full_matrix(self):
        def ref(p, st, reach=G.PART_JOIN):
            n = len(p)
            par = list(range(n))

            def find(x):
                while par[x] != x:
                    par[x] = par[par[x]]
                    x = par[x]
                return x
            for x, y, z in st:
                for u, v in ((x, y), (y, z)):
                    ru, rv = find(u), find(v)
                    if ru != rv:
                        par[ru] = rv
            used = np.unique(st)
            comp = np.array([find(i) for i in range(n)])
            q, cu = p[used], comp[used]
            d2 = ((q[:, None, :] - q[None]) ** 2).sum(-1)
            d2[cu[:, None] == cu[None, :]] = np.inf
            j = d2.argmin(1)
            ok = d2[np.arange(len(j)), j] < reach ** 2
            return np.array([(used[i], used[j[i]]) for i in np.nonzero(ok)[0]], int).reshape(-1, 2)
        rng = np.random.default_rng(12)
        for k in range(6):
            p, t = self._mesh(rng)
            if k % 2:
                p = np.round(p, 3)                                     # equal distances: lowest index wins
            st, canon = G.seam_tris(p, t, join=False)
            links = G.part_links(p, st, canon)
            self.assertGreater(len(links), 0)
            self.assertTrue(np.array_equal(links, ref(p, st)))

    def test_seam_tris_cached_by_content(self):
        rng = np.random.default_rng(13)
        p, t = self._mesh(rng)
        a = G.seam_tris(p, t)
        self.assertIs(G.seam_tris(p.copy(), t.copy())[0], a[0])         # same mesh: the cached answer
        q = p.copy()
        q[0] += 0.05
        self.assertIsNot(G.seam_tris(q, t)[0], a[0])                     # a moved vertex: a new key
        with self.assertRaises(ValueError):                             # shared, so read-only
            a[0][0, 0] = 1

    def test_final_relax_spread_matches_per_vertex(self):
        rng = np.random.default_rng(14)

        def tube(r, n, rows):
            a = np.linspace(0, 2 * np.pi, n, endpoint=False)
            pts = np.array([[r * np.cos(x), r * np.sin(x), h] for h in np.linspace(0, 1, rows) for x in a])
            tris = [(i * n + j, i * n + (j + 1) % n, i * n + j + n) for i in range(rows - 1) for j in range(n)]
            tris += [(i * n + (j + 1) % n, i * n + (j + 1) % n + n, i * n + j + n) for i in range(rows - 1)
                     for j in range(n)]
            return pts, np.array(tris)
        bp, bt = tube(0.10, 60, 50)
        bn = G.with_normals(bp, bt)[2]
        gp, gt = tube(0.104, 40, 30)

        def ref(sky, p, t, outside, rounds=G.FINAL_ROUNDS, gap=G.GAP):
            out = G.smooth_moves(sky, p, t, rounds=rounds)
            nb = G._neighbours_raw(len(out), t)
            for _ in range(4):
                pushed, _n = G.push_out(out, bp, bn, gap, tris=bt)
                lift = np.where(outside[:, None], pushed - out, 0.0)
                if not (np.linalg.norm(lift, axis=1) > 1e-5).any():
                    break
                mag = np.linalg.norm(lift, axis=1)
                spread = lift.copy()
                for _r in range(2):
                    nxt = spread.copy()
                    for v in range(len(out)):
                        if len(nb[v]):
                            m = np.linalg.norm(spread[nb[v]], axis=1)
                            j = int(np.argmax(m))
                            if m[j] * 0.6 > np.linalg.norm(nxt[v]):
                                nxt[v] = spread[nb[v][j]] * 0.6
                    spread = nxt
                spread = np.where((mag > 1e-5)[:, None], lift, spread)
                out = out + spread
            pushed, _n = G.push_out(out, bp, bn, gap, tris=bt)
            return np.where(outside[:, None], pushed, out)
        for _k in range(3):
            sky = gp + rng.normal(scale=0.003, size=gp.shape)
            pts = gp * (1 + rng.normal(scale=0.03, size=(len(gp), 1)))
            outside = rng.random(len(gp)) > 0.2
            new = G.final_relax(sky, pts, gt, bp, bt, bn, outside)
            self.assertTrue(np.array_equal(new, ref(sky, pts, gt, outside)))
            self.assertGreater(np.abs(new - G.smooth_moves(sky, pts, gt, rounds=G.FINAL_ROUNDS)).max(), 1e-4)

    def test_nearest_surface_tree_matches_full_matrix(self):
        from fo4sf import skyrimhair as H
        if H._kd_tree(np.zeros((2, 3))) is None:
            self.skipTest("scipy not installed: only the full-matrix path runs")
        rng = np.random.default_rng(15)
        hp = rng.uniform(0, 0.3, size=(3000, 3))
        hp[:300] = hp[300:600]                                         # copies at one position, other normals
        hn = rng.normal(size=hp.shape)
        q = np.concatenate([rng.uniform(-0.05, 0.35, size=(2000, 3)), hp[:50]])
        old_min = H.KD_MIN
        try:
            H.KD_MIN = 10 ** 18
            ref = H.nearest_surface(q, hp, hn)
            H.KD_MIN = 0
            new = H.nearest_surface(q, hp, hn)
        finally:
            H.KD_MIN = old_min
        self.assertTrue(np.array_equal(ref[2], new[2]))                # the same vertex, lowest index among copies
        self.assertTrue(np.allclose(ref[0], new[0], rtol=0, atol=1e-12))
        # distances: the same formula, its rounding differs by ~1e-15 m^2 (BLAS vs einsum dot); exactly on a vertex
        # that is the square root of rounding noise either way (~1e-8 m)
        self.assertTrue(np.allclose(ref[1], new[1], rtol=0, atol=1e-7))


class StrapTargetTests(unittest.TestCase):
    def test_strap_target(self):
        """The strap lift: STRAP_GAP down to STRAP_RAMP[0] under the clavicles, fading to GAP by STRAP_RAMP[1]
        (2026-11-19: 8 mm, (2, 6) cm again after the 12 mm try)."""
        self.assertAlmostEqual(G.STRAP_GAP, 0.008)
        t, band = G.strap_target([-0.02, 0.0, 0.02, 0.04, 0.06, 0.08])
        self.assertTrue(np.allclose(t[:3], G.STRAP_GAP))
        self.assertAlmostEqual(t[3], (G.STRAP_GAP + G.GAP) / 2)
        self.assertTrue(np.allclose(t[4:], G.GAP))
        self.assertEqual(band.tolist(), [True, True, True, True, False, False])


class BodyBindsTests(unittest.TestCase):
    def test_gear_takes_the_body_binds(self):
        """2026-11-19 (Hilde's / Gerdur's shoulders): with body_binds the gear gets the game body's own bind for every
        bone the body has (as the skin piece), the skeleton's for the rest; the sphere is in that bone's space."""
        from fo4sf.skyrimhair import HairShape
        world = {"C_Chest": np.eye(4), "L_Biceps": np.eye(4), "L_Extra": np.eye(4)}
        world["L_Biceps"][:3, 3] = (0.2, 0.0, 1.4)
        world["L_Extra"][:3, 3] = (0.3, 0.0, 1.3)
        frame = np.eye(4)
        rot = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
        body = {"L_Biceps": ((0, 0, 0, 0), rot, (-0.222, 0.0, -1.38), 1.0)}           # 22 mm off the skeleton's
        sh = HairShape(b"g", np.array([[0.25, 0.0, 1.4], [0.3, 0.0, 1.3]]), np.zeros((2, 3)), None, [(0, 0)] * 2,
                       [(0, 1, 1)], [[("L_Biceps", 1.0)], [("L_Extra", 1.0)]], -1, -1, -1)
        plain = G.skeleton_binds(["L_Biceps", "L_Extra"], world, frame, [sh])
        got = G.skeleton_binds(["L_Biceps", "L_Extra"], world, frame, [sh], body_binds=body)
        self.assertEqual(got["L_Biceps"][1:], (rot, (-0.222, 0.0, -1.38), 1.0))
        self.assertNotEqual(plain["L_Biceps"][2], got["L_Biceps"][2])
        self.assertEqual(got["L_Extra"], plain["L_Extra"])                              # not on the body: skeleton's
        self.assertTrue(np.allclose(got["L_Biceps"][0][:3], (0.028, 0.0, 0.02)))        # the vertex in that bone space

if __name__ == "__main__":
    unittest.main()
