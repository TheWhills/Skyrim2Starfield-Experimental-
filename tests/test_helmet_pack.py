"""fo4sf.helmetfit and scripts/armor/helmet_pack.py (Skyrim head gear as Starfield head apparel), synthetic data."""
import os
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fo4sf import helmetfit, nif, sfnif, sfplugin, skyrimhair  # noqa: E402
import helmet_pack as HP  # noqa: E402
from test_smpcloth import hair_nif_bytes, sf_world  # noqa: E402


def sphere(centre, r, n=40, top_only=False):
    """Points and outward normals on a sphere (a stand-in head)."""
    pts = []
    for i in range(n):
        el = np.pi * (i + 0.5) / n - np.pi / 2
        if top_only and el < 0:
            continue
        for j in range(2 * n):
            az = np.pi * j / n
            pts.append((np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)))
    nrm = np.array(pts)
    return np.asarray(centre, float) + r * nrm, nrm


def shell(points, name=b"Helmet"):
    pts = np.asarray(points, float)
    sh = skyrimhair.HairShape(name, pts, np.zeros((0, 3)), np.zeros((0, 3)), [(0.0, 0.0)] * len(pts), [],
                              [[("C_Head", 1.0)] for _ in pts], -1, -1, -1)
    return skyrimhair.Hair([sh], [], {}, {})


class SlotTests(unittest.TestCase):
    def test_head_gear(self):
        self.assertTrue(helmetfit.is_head_gear([30, 31]))
        self.assertTrue(helmetfit.is_head_gear([42]))
        self.assertFalse(helmetfit.is_head_gear([32, 30, 31]))     # a robe with its hood: body gear
        self.assertFalse(helmetfit.is_head_gear([33]))

    def test_hair_and_bits(self):
        self.assertEqual(helmetfit.hair_mode([30, 31]), "hide")
        self.assertEqual(helmetfit.hair_mode([31]), "hide")
        self.assertEqual(helmetfit.hair_mode([30, 42]), "hide")       # dragon priest masks (owner: hair showed)
        self.assertEqual(helmetfit.hair_mode([42]), "keep")
        self.assertEqual(helmetfit.head_bits([30, 31, 43]), 0x11)  # Hat + Hide Hair
        self.assertEqual(helmetfit.head_bits([30]), 0x11)
        self.assertEqual(helmetfit.head_bits([42]), 0x10)          # Hat only: the hair shows under a circlet


class FitTests(unittest.TestCase):
    def setUp(self):
        self.head_pts, self.head_nrm = sphere((0, 0, 1.6), 0.1)

    def test_sunk_shell_pushed_out(self):
        pts, _n = sphere((0, 0, 1.6), 0.097, n=20, top_only=True)     # 3 mm inside the head
        out, rep = helmetfit.fit(shell(pts), self.head_pts, self.head_nrm, gap=0.003)
        self.assertGreater(rep["before"]["inside"], 0)
        self.assertEqual(rep["after"]["inside"], 0)
        r = np.linalg.norm(out.shapes[0].positions - (0, 0, 1.6), axis=1)
        self.assertGreater(r.min(), 0.1 + 0.003 - 0.001)              # gap kept (the head is sampled, not smooth)
        self.assertLess(r.max(), 0.1 + 0.003 + 0.002)                  # and no more than needed

    def test_clear_shell_untouched(self):
        pts, _n = sphere((0, 0, 1.6), 0.115, n=20, top_only=True)     # 15 mm off the head
        out, rep = helmetfit.fit(shell(pts), self.head_pts, self.head_nrm, gap=0.003)
        np.testing.assert_allclose(out.shapes[0].positions, pts)
        self.assertEqual(rep["push"]["vertices_moved"], 0)
        self.assertAlmostEqual(rep["after"]["median_mm"], 15.0, delta=0.5)

    @staticmethod
    def cap(radius, c=(0, 0, 1.6), n=8, rings=(10, 40, 70), name=b"Cap", facing=0):
        """A coarse cap of radius `radius` round c: n segments x len(rings) bands of large flat faces, closed on top.
        facing: +1 normals away from c (an outer plate), -1 towards it (a lining), 0 none."""
        c = np.asarray(c, float)
        pts = [c + (0, 0, radius)]
        for el in np.radians(rings):
            pts += [c + radius * np.array([np.cos(el) * np.cos(a), np.cos(el) * np.sin(a), np.sin(el)])
                    for a in np.linspace(0, 2 * np.pi, n, endpoint=False)]
        tris = []
        for r in range(len(rings) - 1):
            for j in range(n):
                a, b = 1 + n * r + j, 1 + n * r + (j + 1) % n
                tris += [(a, b, b + n), (a, b + n, a + n)]
        top = 1 + n * (len(rings) - 1)
        tris += [(0, top + j, top + (j + 1) % n) for j in range(n)]
        pts = np.array(pts)
        nrm = (facing * (pts - c) / radius) if facing else np.zeros((0, 3))
        return skyrimhair.HairShape(name, pts, nrm, np.zeros((0, 3)), [(0.0, 0.0)] * len(pts), tris,
                                    [[("C_Head", 1.0)] for _ in pts], -1, -1, -1), tris

    def test_skin_through_large_faces(self):
        """Corners 4 mm clear of the head, the head bulging through the middles of the faces (the nose through the
        guard visor, 2026-12-06): those faces move out until no skin shows through."""
        sh, tris = self.cap(0.104)
        out, rep = helmetfit.fit(skyrimhair.Hair([sh], [], {}, {}), self.head_pts, self.head_nrm, gap=0.003)
        self.assertEqual(rep["before"]["inside"], 0)                     # every corner clear...
        self.assertGreater(rep["faces"]["before"], 0)                    # ...the faces not
        self.assertEqual(rep["faces"]["after"], 0)
        pos, tri = np.asarray(out.shapes[0].positions), np.array(tris)
        t, _k = helmetfit.ray_hits(self.head_pts, self.head_nrm, 0.05, pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]])
        self.assertGreater(float(t[np.isfinite(t)].min()), helmetfit.FACE_GAP - 0.0005)   # every face over the skin

    def test_outer_plate_through_is_moved(self):
        sh, _t = self.cap(0.104, facing=1)
        out, rep = helmetfit.fit(skyrimhair.Hair([sh], [], {}, {}), self.head_pts, self.head_nrm, gap=0.003)
        self.assertGreater(rep["faces"]["before"], 0)
        self.assertEqual(rep["faces"]["after"], 0)

    def test_lining_under_the_skin_does_not_count(self):
        """The iron helmet (owner's run 2026-12-06: 169 points "through" on a helmet that looked right, plates moved
        27 mm): faces drawn facing the head are a lining, seen from inside only; skin in front of them is not through."""
        sh, _t = self.cap(0.104, facing=-1)
        out, rep = helmetfit.fit(skyrimhair.Hair([sh], [], {}, {}), self.head_pts, self.head_nrm, gap=0.003)
        self.assertEqual(rep["faces"]["before"], 0)
        self.assertGreater(rep["faces"]["rounds"][0]["lining_under_skin"], 0)
        self.assertEqual(rep["faces"]["moved_vertices"], 0)

    def test_total_move_capped(self):
        start = np.zeros((3, 3))
        h = skyrimhair.Hair([skyrimhair.HairShape(b"P", np.array([[0, 0, 0.005], [0, 0, 0.03], [0.02, 0, 0]]),
                                                  np.zeros((0, 3)), np.zeros((0, 3)), [(0.0, 0.0)] * 3, [(0, 1, 2)],
                                                  [[("C_Head", 1.0)]] * 3, -1, -1, -1)], [], {}, {})
        out = np.asarray(helmetfit._cap_move(h, start, 0.012).shapes[0].positions)
        np.testing.assert_allclose(out, [[0, 0, 0.005], [0, 0, 0.012], [0.012, 0, 0]])

    def test_where_the_skin_is(self):
        p = np.array([[0, 0.1, 1.65], [0, 0.1, 1.6], [0, 0.1, 1.55], [0.1, 0, 1.6], [0, -0.1, 1.6], [0, 0, 1.7]])
        n = np.array([[0, 1, 0], [0, 1, 0], [0, 1, 0], [1, 0, 0], [0, -1, 0], [0, 0, 1.0]])
        self.assertEqual(helmetfit._where(p, n, 1.6), {"forehead": 1, "eyes": 1, "nose/cheeks/mouth": 1, "sides": 1,
                                                        "back": 1, "top": 1})

    def test_face_plates_get_room_for_the_face_sliders(self):
        """Owner, male character: the nose still through Krosis and the guard visor after the default face read clear.
        A plate 3.3 mm off the whole head: clear at the 2 mm gap; with 5 mm face room only the face (front, brow down)
        counts, never the sides, top or back."""
        plate, _t = self.cap(0.1035, n=48, rings=tuple(range(-40, 90, 5)), facing=1)
        h = skyrimhair.Hair([plate], [], {}, {})
        _need, plain = helmetfit.face_through(h, self.head_pts, self.head_nrm)
        self.assertEqual(plain["skin_through"], 0)
        _need, room = helmetfit.face_through(h, self.head_pts, self.head_nrm, eye_z=1.6, face_gap=0.005)
        self.assertGreater(room["skin_through"], 0)
        self.assertLessEqual(set(room["where"]), {"forehead", "eyes", "nose/cheeks/mouth"})
        self.assertGreater(room["where"].get("nose/cheeks/mouth", 0), 0)
        self.assertGreater(room["where"].get("forehead", 0), 0)          # up to the hairline (Krosis' brow, male)

    def test_hidden_parts_under_a_covering_shell_do_not_count(self):
        """eeee340's fault (owner: "that ruined all of them"): parts Skyrim keeps inside the head under a shell that
        covers the skin are not skin coming through."""
        shell_, _t = self.cap(0.106, n=24, rings=(10, 20, 30, 40, 50, 60, 70, 80), name=b"Shell")
        liner, _t = self.cap(0.095, n=24, rings=(10, 20, 30, 40, 50, 60, 70, 80), name=b"Liner")
        need, rep = helmetfit.face_through(skyrimhair.Hair([shell_, liner], [], {}, {}), self.head_pts, self.head_nrm)
        self.assertEqual(rep["skin_through"], 0)
        self.assertGreater(rep["covered_with_parts_under"], 0)
        self.assertFalse(need.any())

    def test_clear_helmet_not_moved(self):
        sh, _t = self.cap(0.108, n=24, rings=(10, 20, 30, 40, 50, 60, 70, 80))
        out, rep = helmetfit.fit(skyrimhair.Hair([sh], [], {}, {}), self.head_pts, self.head_nrm, gap=0.003)
        self.assertEqual(rep["faces"]["moved_vertices"], 0)
        np.testing.assert_allclose(out.shapes[0].positions, sh.positions)

    def test_grid_rays_match_all_faces(self):
        rng = np.random.default_rng(3)
        v0 = rng.uniform(-0.05, 0.05, (300, 3))
        v1, v2 = v0 + rng.uniform(-0.03, 0.03, (300, 3)), v0 + rng.uniform(-0.03, 0.03, (300, 3))
        o = rng.uniform(-0.05, 0.05, (500, 3))
        d = rng.normal(size=(500, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        for length in (0.018, 0.04):
            a = helmetfit.ray_hits(o, d, length, v0, v1, v2)
            b = helmetfit.ray_hits_grid(o, d, length, v0, v1, v2)
            self.assertGreater(int(np.isfinite(a[0]).sum()), 20)
            np.testing.assert_array_equal(a[0], b[0])
            np.testing.assert_array_equal(a[1], b[1])

    def test_ray_through_a_shared_edge_hits(self):
        # rays aimed exactly at the edge two faces share (a faceted shell over a head grid does this): without slack
        # round-off put 572 of these 2450 just outside both faces, and bare skin was reported under a clear shell
        rng = np.random.default_rng(5)
        for _ in range(50):
            a, c, b, e = rng.uniform(-0.1, 0.1, (4, 3))
            v0, v1, v2 = np.array([a, a]), np.array([b, c]), np.array([c, e])
            d = np.cross(b - a, c - a)
            d /= np.linalg.norm(d)
            p = a + np.linspace(0.02, 0.98, 49)[:, None] * (c - a)
            t, _ = helmetfit.ray_hits(p + 0.01 * d, np.tile(-d, (len(p), 1)), 0.02, v0, v1, v2)
            self.assertTrue(np.isfinite(t).all())

    def test_untextured_shape_left_out(self):
        h = skyrimhair.Hair(shell([(0, 0, 1.7)], b"Iron").shapes + shell([(0, 0, 1.7)], b"Shades").shapes,
                            [], {}, {})
        kept, mats, backs, dropped = helmetfit.keep_shapes(h, ["materials\\iron.mat", None], [True, False])
        self.assertEqual([s.name for s in kept.shapes], [b"Iron"])
        self.assertEqual((mats, backs, dropped), (["materials\\iron.mat"], [True], ["Shades"]))


def template_records():
    arma = (b"ARMA", bytes(24), [(b"EDID", b"Hat_AA\0"), (b"BO64", struct.pack("<Q", 0x12) + b"\x05\x00"),
                                 (b"MOD2", b"Clothes\\hat_m.nif\0"), (b"FLLD", b"\x01"),
                                 (b"MOD3", b"Clothes\\hat_f.nif\0"), (b"FLLD", b"\x02")], 0x100)
    armo = (b"ARMO", bytes(24), [(b"EDID", b"Hat\0"), (b"FULL", b"Hat\0"), (b"BO64", struct.pack("<Q", 0x12)),
                                 (b"INDX", struct.pack("<H", 0)), (b"MODL", struct.pack("<I", 0x100)),
                                 (b"KSIZ", struct.pack("<I", 1)), (b"KWDA", struct.pack("<I", 0x77))], 0x200)
    return armo, arma


def face_with_eyes(hole_x=0.032, z=0.0):
    """A synthetic head: a front grid (y = 0.1, 4 mm cells) with two 4 x 4-cell eye openings at x = +-hole_x and a
    back grid (y = -0.1) so the openings count as front loops; unwelded faces as Starfield's head mesh."""
    n, step = 40, 0.004
    pts, tris = [], []
    for y, holes in ((0.1, True), (-0.1, False)):
        base = len(pts)
        pts += [(-0.08 + i * step, y, z - 0.08 + k * step) for k in range(n + 1) for i in range(n + 1)]
        for k in range(n):
            for i in range(n):
                x = -0.08 + (i + 0.5) * step
                zz = -0.08 + (k + 0.5) * step
                if holes and any(abs(x - hx) < 2 * step and abs(zz) < 2 * step for hx in (-hole_x, hole_x)):
                    continue
                a = base + k * (n + 1) + i
                tris += [(a, a + 1, a + n + 2), (a, a + n + 2, a + n + 1)]
    return np.array(pts), tris


class EyeTests(unittest.TestCase):
    def test_eyeballs_behind_the_openings(self):
        pts, tris = face_with_eyes()
        ep, en, rep = helmetfit.eye_guard(pts, tris)
        self.assertEqual(rep["eyes"], "guarded")
        c = np.array(rep["eyeball_centres"])
        np.testing.assert_allclose(np.sort(c[:, 0]), [-0.032, 0.032], atol=1e-6)
        self.assertAlmostEqual(float(ep[:, 1].max()), 0.1 + helmetfit.EYE_FRONT, places=6)   # front just ahead
        np.testing.assert_allclose(np.linalg.norm(en, axis=1), 1.0)
        self.assertTrue((en[:, 1] >= -1e-9).all())                                           # front halves only

    def test_no_openings(self):
        pts, tris = face_with_eyes()
        ep, _en, rep = helmetfit.eye_guard(pts[: len(pts) // 2], [])
        self.assertEqual(len(ep), 0)
        self.assertIn("not found", rep["eyes"])

    def test_visor_pushed_off_the_eyes(self):
        pts, tris = face_with_eyes()
        ep, en, _rep = helmetfit.eye_guard(pts, tris)
        head_pts = np.array([p for p in pts if p[1] > 0])                   # the face's skin, facing +Y
        head_nrm = np.tile([0.0, 1.0, 0.0], (len(head_pts), 1))
        visor = np.array([(x, 0.1 + 0.0035, z) for x in np.linspace(-0.05, 0.05, 21)
                          for z in np.linspace(-0.01, 0.01, 5)])            # 3.5 mm off the skin: clear of it
        _out, plain = helmetfit.fit(shell(visor), head_pts, head_nrm, gap=0.003)
        self.assertEqual(plain["push"]["vertices_moved"], 0)                # the skin alone: nothing to do
        out, rep = helmetfit.fit(shell(visor), head_pts, head_nrm, gap=0.003, eyes=(ep, en))
        self.assertLess(rep["eyes_before"]["p1_mm"], 3.0)                    # the eyes stand closer than the gap
        self.assertGreater(rep["push"]["vertices_moved"], 0)
        self.assertGreaterEqual(rep["eyes_after"]["p1_mm"], 3.0 - 0.6)      # cleared (eyeball sampled at 1 mm)


class RecordTests(unittest.TestCase):
    def test_records_per_sex_and_hair(self):
        armo, arma = template_records()
        aa, ao = HP.helmet_records(armo, arma, 0, "S2S_Helmet_ArmorIronHelmet", "Iron Helmet (Skyrim)",
                                   "s2s\\helmets\\iron_m.nif", "s2s\\helmets\\iron_f.nif", [30, 31])
        a = dict(aa[2])
        self.assertEqual((a[b"MOD2"], a[b"MOD3"]), (b"s2s\\helmets\\iron_m.nif\0", b"s2s\\helmets\\iron_f.nif\0"))
        self.assertEqual(a[b"BO64"], struct.pack("<Q", 0x11) + b"\x05\x00")     # tail bytes kept
        o = dict(ao[2])
        self.assertEqual(o[b"BO64"], struct.pack("<Q", 0x11))
        self.assertEqual(o[b"MODL"], struct.pack("<I", aa[3]))                  # the ARMO wears the new addon
        self.assertEqual(o[b"KWDA"], struct.pack("<I", 0x77))                   # head apparel keyword kept
        self.assertEqual((sfplugin.edid(ao[2]), o[b"FULL"]), ("S2S_Helmet_ArmorIronHelmet", b"Iron Helmet (Skyrim)\0"))

    def test_one_sex_and_missing_female_model(self):
        armo, arma = template_records()
        male_only = (arma[0], arma[1], arma[2][:4], arma[3])          # MOD2 and its FLLD only
        aa, _ao = HP.helmet_records(armo, male_only, 0, "S2S_Helmet_X", "X", "m.nif", "f.nif", [42])
        self.assertEqual([s for s, _d in aa[2]], [b"EDID", b"BO64", b"MOD2", b"FLLD", b"MOD3"])
        self.assertEqual(dict(aa[2])[b"MOD3"], b"f.nif\0")
        aa, _ao = HP.helmet_records(armo, arma, 0, "S2S_Helmet_X", "X", "", "f.nif", [42])
        self.assertEqual((dict(aa[2])[b"MOD2"], dict(aa[2])[b"MOD3"]), (b"f.nif\0", b"f.nif\0"))   # the other sex's
        self.assertEqual(struct.unpack_from("<Q", dict(aa[2])[b"BO64"])[0], 0x10)

    def test_sex_model_and_head_items(self):
        _armo, arma = template_records()
        self.assertEqual(HP.sex_model(arma, True), "Clothes\\hat_f.nif")
        self.assertEqual(HP.sex_model(arma, False), "Clothes\\hat_m.nif")
        inv = {"armo": {1: {"edid": "ArmorIronHelmet", "slots": [30, 31], "addons": [9], "non_playable": False},
                        2: {"edid": "ArmorIronCuirass", "slots": [32], "addons": [9], "non_playable": False},
                        3: {"edid": "DummyHelmet", "slots": [30], "addons": [9], "non_playable": True},
                        4: {"edid": "ClothesCirclet01", "slots": [42], "addons": [9], "non_playable": False,
                            "full": "Silver Circlet"}}}
        self.assertEqual(HP.head_items(inv), [("ArmorIronHelmet", [30, 31], None),
                                              ("ClothesCirclet01", [42], "Silver Circlet")])


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


class FakeConv:
    neutral = "materials\\neutral.mat"

    def __init__(self):
        self.material_errors = {}

    def _shape_material(self, n, s):
        return "materials\\s2s\\helmet.mat"


class BuildTests(unittest.TestCase):
    def test_build_one_writes_model_and_face_bone_twin(self):
        w = sf_world()
        head = w["C_Head"][:3, 3]
        hp, hn = sphere(head + (0, 0, 0.03), 0.06)       # a head the synthetic model's top sits inside
        ctx = types.SimpleNamespace(head_scale=skyrimhair.HEAD_SCALE, head_offset=list(skyrimhair.HEAD_OFFSET),
                                    head_surface=(hp, hn))
        face_world = np.eye(4)
        face_world[:3, 3] = head + (0, 0, 0.1)
        fb = ("faceBone_C_HeadTop", face_world, {"faceBone_C_HeadTop": face_world}, b"", None)
        with tempfile.TemporaryDirectory() as tmp:
            row = HP.build_one(hair_nif_bytes(), FakeConv(), w, ctx, fb, tmp, "s2s/helmets/x_f", 0.003)
            self.assertTrue(row["ok"], row)
            self.assertEqual(row["model"], "s2s\\helmets\\x_f.nif")
            self.assertEqual(row["bones"], ["C_Head"])
            self.assertIn("after", row["fit"])
            main, face = (nif.parse(read(os.path.join(tmp, "meshes", "s2s", "helmets", f)))
                          for f in ("x_f.nif", "x_f_facebones.nif"))
            self.assertEqual(sfnif.parse_skin(main)["bones"], [b"C_Head"])
            self.assertEqual(sfnif.parse_skin(face)["bones"], [b"faceBone_C_HeadTop"])

    def test_untextured_model_not_written(self):
        conv = FakeConv()
        conv._shape_material = lambda n, s: conv.neutral
        ctx = types.SimpleNamespace(head_scale=skyrimhair.HEAD_SCALE, head_offset=list(skyrimhair.HEAD_OFFSET),
                                    head_surface=None)
        with tempfile.TemporaryDirectory() as tmp:
            row = HP.build_one(hair_nif_bytes(), conv, sf_world(), ctx, None, tmp, "s2s/helmets/x_m", 0.003)
            self.assertFalse(row["ok"])
            self.assertEqual(row["left_out_no_texture"], ["KSSMP_Test"])
            self.assertFalse(os.path.exists(os.path.join(tmp, "meshes")))


class TextureSwapTests(unittest.TestCase):
    """2026-12-07: Whiterun's guard helmet is the Stormcloak helmet with the hold's texture set swapped in by its addon
    (MO2S / MO3S); the head gear path must take the swap as the body fit does."""
    SWAP = [{"name": "KSSMP_Test", "index": 0, "textures": ["textures\\armor\\whiterun\\helm.dds", "", ""]}]

    def test_build_one_converts_the_swapped_set(self):
        seen = []
        conv = FakeConv()
        conv._shape_material = lambda n, s: (seen.append(dict(conv._alt_by_block)), "materials\\s2s\\helmet.mat")[1]
        ctx = types.SimpleNamespace(head_scale=skyrimhair.HEAD_SCALE, head_offset=list(skyrimhair.HEAD_OFFSET),
                                    head_surface=None)
        with tempfile.TemporaryDirectory() as tmp:
            row = HP.build_one(hair_nif_bytes(), conv, sf_world(), ctx, None, tmp, "s2s/helmets/x_m", 0.003,
                               alt=self.SWAP)
        self.assertTrue(row["ok"], row)
        self.assertEqual([list(d.values()) for d in seen], [[self.SWAP[0]["textures"]]])
        self.assertEqual(row["texture_swaps"], [{"shape": "KSSMP_Test", "diffuse": self.SWAP[0]["textures"][0]}])
        self.assertEqual(conv._alt_by_block, {})              # not left on the shared converter for the next item

    def test_no_swap_converts_its_own_set(self):
        seen = []
        conv = FakeConv()
        conv._shape_material = lambda n, s: (seen.append(dict(getattr(conv, "_alt_by_block", {}))), "m.mat")[1]
        ctx = types.SimpleNamespace(head_scale=skyrimhair.HEAD_SCALE, head_offset=list(skyrimhair.HEAD_OFFSET),
                                    head_surface=None)
        with tempfile.TemporaryDirectory() as tmp:
            row = HP.build_one(hair_nif_bytes(), conv, sf_world(), ctx, None, tmp, "s2s/helmets/x_m", 0.003)
        self.assertEqual(seen, [{}])
        self.assertNotIn("texture_swaps", row)

    def test_alts_read_the_swapped_sets_once(self):
        hg = HP.HeadGear.__new__(HP.HeadGear)
        hg.source, hg._texture_sets = "Skyrim.esm", {}
        mesh = {"mesh": "meshes\\armor\\stormcloaks\\helmm_1.nif", "alt": [["Helmet", 136670, 0]]}
        sets = {136670: ["textures\\armor\\whiterun\\helm.dds", "textures\\armor\\whiterun\\helm_n.dds"]}
        with mock.patch("gear_fit.texture_sets", side_effect=lambda src, fids: {f: sets[f] for f in fids}) as ts:
            self.assertEqual(hg.alts(mesh), [{"name": "Helmet", "index": 0, "textures": sets[136670]}])
            self.assertEqual(hg.alts(mesh), [{"name": "Helmet", "index": 0, "textures": sets[136670]}])
            self.assertEqual(hg.alts({"mesh": "x.nif"}), [])
        self.assertEqual(ts.call_count, 1)

    def test_hood_addon_carries_its_swap(self):
        m = {"edid": "HoodAA", "slots": [31], "male": "armor\\hood_0.nif", "female": "",
             "male_alt": [["Hood", 7, 0]], "female_alt": []}
        for female in (False, True):
            row = HP.addon_meshes(m, female)[0]
            self.assertEqual(row["mesh"], "meshes\\armor\\hood_1.nif")
            self.assertEqual(row["alt"], [["Hood", 7, 0]])


class ArgsTests(unittest.TestCase):
    def test_list(self):
        inv = {"armo": {1: {"edid": "ArmorIronHelmet", "slots": [30, 31], "addons": [9], "non_playable": False}},
               "arma": {}}
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "Skyrim.esm"), "wb").close()
            with mock.patch.object(HP.skyrimarmor, "read_armor", return_value=inv), \
                    mock.patch("builtins.print") as pr:
                self.assertEqual(HP.main(["--skyrim-data", tmp, "--list"]), 0)
            self.assertIn("ArmorIronHelmet", pr.call_args_list[0][0][0])
            with mock.patch.object(HP.skyrimarmor, "read_armor", return_value=inv):
                with self.assertRaises(SystemExit):              # building needs --starfield and the rest
                    HP.main(["--skyrim-data", tmp, "--armor", "ArmorIronHelmet"])


if __name__ == "__main__":
    unittest.main()
