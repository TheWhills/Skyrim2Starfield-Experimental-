"""fo4sf.browmatch, scripts/npc/brow_match.py and face_fit's brows (2026-12-08, owner: "they're all getting the same
eyebrows" and brows "too light" on blonde and grey hair): synthetic meshes, maps and records."""
import os
import struct
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))

from fo4sf import browmatch as B  # noqa: E402


def band(x0, x1, z0, z1):
    """A coverage map with an opaque band on both sides (metres, x0..x1 from the middle, z0..z1 above the eyes)."""
    H, W = B.grid_shape()
    c = np.zeros((H, W))
    xs = B.X0 + (np.arange(W) + 0.5) * B.STEP
    zs = B.Z0 + (np.arange(H) + 0.5) * B.STEP
    zz, xx = np.meshgrid(zs, xs, indexing="ij")
    c[(np.abs(xx) >= x0) & (np.abs(xx) <= x1) & (zz >= z0) & (zz <= z1)] = 1.0
    return c[::-1]


class CoverageTests(unittest.TestCase):
    def test_a_quad_shows_its_texture_where_it_is(self):
        # a quad x 0.01..0.03, z 0.01..0.02 (front view), u across, the texture's left half opaque
        pts = np.array([[0.01, 0, 0.01], [0.03, 0, 0.01], [0.03, 0, 0.02], [0.01, 0, 0.02]])
        uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
        tris = np.array([[0, 1, 2], [0, 2, 3]])
        plane = np.zeros((8, 8), np.uint8)
        plane[:, :4] = 255
        cov = B.coverage(pts, uv, tris, plane)
        c = cov[::-1]
        ix = lambda x: int((x - B.X0) / B.STEP)        # noqa: E731
        iz = lambda z: int((z - B.Z0) / B.STEP)        # noqa: E731
        self.assertEqual(c[iz(0.015), ix(0.015)], 1.0)            # left half of the quad: opaque
        self.assertEqual(c[iz(0.015), ix(0.025)], 0.0)            # right half: clear
        self.assertEqual(c[iz(0.03), ix(0.015)], 0.0)             # above it: nothing

    def test_bc4_decodes_as_its_alpha(self):
        # one 4x4 BC4 block, both endpoints 200: every texel 200
        head = bytearray(148)
        head[:4] = b"DDS "
        struct.pack_into("<II", head, 12, 4, 4)
        struct.pack_into("<I", head, 28, 1)
        head[84:88] = b"DX10"
        struct.pack_into("<I", head, 128, 80)
        img = B.decode(bytes(head) + bytes([200, 200, 0, 0, 0, 0, 0, 0]))
        self.assertEqual(img.shape, (4, 4, 4))
        self.assertTrue((img[..., 3] == 200).all())


class DescriptorTests(unittest.TestCase):
    def test_a_band_measures_as_drawn(self):
        d = B.descriptors(band(0.012, 0.052, 0.014, 0.020))
        self.assertAlmostEqual(d["thick"], 6.0, delta=0.5)
        self.assertAlmostEqual(d["length"], 40.0, delta=1.0)
        self.assertAlmostEqual(d["inner"], 12.0, delta=1.0)
        self.assertAlmostEqual(d["height"], 17.0, delta=0.5)
        self.assertAlmostEqual(d["arch"], 0.0, delta=0.3)
        self.assertAlmostEqual(d["density"], 1.0, delta=0.05)

    def test_empty_is_none(self):
        self.assertIsNone(B.descriptors(np.zeros(B.grid_shape())))


def measures(thick, inner=10.0):
    return {"thick": thick, "mass": thick * 40, "density": 0.7, "arch": 2.0, "slope": 0.0, "length": 40.0,
            "inner": inner, "height": 15.0, "inner_thick": thick, "outer_thick": thick}


class MatchTests(unittest.TestCase):
    def test_each_goes_to_its_place_in_the_other_games_spread(self):
        # Skyrim's brows all thicker than Starfield's: matched by rank within each game, not by size
        sky = {"thin": measures(6.0), "mid": measures(8.0), "bushy": measures(10.0)}
        sf = {"ThinFlat": measures(3.0), "Simple": measures(5.0), "Fluffy": measures(7.0)}
        got = B.match(sky, sf)
        self.assertEqual({k: v[0] for k, v in got.items()}, {"thin": "ThinFlat", "mid": "Simple", "bushy": "Fluffy"})

    def test_skipped_styles_are_never_chosen(self):
        sky = {"a": measures(6.0), "b": measures(8.0), "c": measures(10.0)}
        sf = {"ThinFlat": measures(3.0), "Sliced": measures(5.0), "Fluffy": measures(7.0)}
        got = B.match(sky, sf, skip=("Sliced",))
        self.assertNotIn("Sliced", {v[0] for v in got.values()})

    def test_the_pool_sets_the_spread(self):
        # an outlier (an Argonian brow) left out of the pool does not squeeze the humans together
        sky = {"thin": measures(6.0), "bushy": measures(10.0), "beast": measures(40.0)}
        sf = {"ThinFlat": measures(3.0), "Fluffy": measures(7.0)}
        pooled = B.match(sky, sf, skyrim_pool=["thin", "bushy"])
        self.assertEqual(pooled["thin"][0], "ThinFlat")
        self.assertEqual(pooled["bushy"][0], "Fluffy")


PAL = {"platinum": [162.9, 131.7, 97.3], "blonde": [124.2, 100.3, 74.7], "dirtyblonde": [86.0, 69.6, 52.3],
       "grey": [123.6, 117.3, 109.8], "saltandpepper": [76.2, 66.0, 58.9], "blackbrown": [65.2, 48.4, 36.8],
       "amber": [59.6, 40.1, 28.7], "black": [32.1, 26.9, 23.7], "jet": [29.6, 24.4, 21.0],
       "violet": [85.8, 61.4, 79.4]}          # Starfield's eyebrows_standardmale_<colour>_color.dds (2026-12-08)


class ColourTests(unittest.TestCase):
    def test_ratio_is_brow_over_hair_lightness(self):
        self.assertAlmostEqual(B.brow_ratio([72, 66, 60], [113, 97, 86]), B.luma([72, 66, 60]) / B.luma([113, 97, 86]))
        self.assertEqual(B.brow_ratio([200, 200, 200], [100, 100, 100]), 1.0)          # never lighter than the hair

    def test_light_hair_gets_a_darker_brow(self):
        for hair, want in (("Blonde", "DirtyBlonde"), ("Platinum", "Blonde"), ("Grey", "SaltAndPepper")):
            name, rep = B.brow_colour_name(hair, PAL, 0.694)
            self.assertEqual(name, want, hair)
            self.assertEqual(rep["ratio"], 0.694)

    def test_dark_hair_keeps_its_name_for_a_small_step(self):
        # BlackBrown x 0.694 lands a little nearer Amber: too small a step, the brow stays BlackBrown
        self.assertEqual(B.brow_colour_name("BlackBrown", PAL, 0.694)[0], "BlackBrown")
        self.assertEqual(B.brow_colour_name("Black", PAL, 0.694)[0], "Black")

    def test_unknown_hair_name(self):
        self.assertIsNone(B.brow_colour_name("Teal", PAL, 0.694)[0])

    def test_bright_colours_are_left_out(self):
        name, _d = B.nearest_colour([85.8, 61.4, 79.4], {"violet": [85.8, 61.4, 79.4], "brown": [70.8, 54.2, 41.3]})
        self.assertEqual(name, "Brown")

    def test_opaque_rgb_reads_where_the_alpha_is(self):
        img = np.zeros((4, 4, 4), np.uint8)
        img[:2, :, :3] = 100
        img[:2, :, 3] = 255
        self.assertEqual(B.opaque_rgb(img), [100.0, 100.0, 100.0])
        alpha = np.zeros((2, 2), np.uint8)
        alpha[1, :] = 255                                 # another size: scaled onto the image
        self.assertEqual(B.opaque_rgb(img, alpha), [0.0, 0.0, 0.0])


BROW_MAP = {"skyrim": {
    "BrowsMaleHumanoid05": {"female": False, "starfield": "Human_Male_Eyebrow_Fluffy", "form_id": "003A5144",
                            "distance": 3.3, "texture_rgb": [72.0, 66.0, 60.0]},
    "BrowsMaleHumanoid12NoBrow": {"female": False, "starfield": None, "form_id": None, "no_brow": True}},
    "colours": {"male": {"from": "eyebrows_standardmale", "rgb": PAL}},
    "skyrim_hair_texture_rgb": [112.9, 96.9, 85.7]}


class BrowMapTests(unittest.TestCase):
    def test_brow_for(self):
        import brow_match as M
        fid, rep = M.brow_for(BROW_MAP, "BrowsMaleHumanoid05", False)
        self.assertEqual(fid, 0x3A5144)
        self.assertEqual(rep["starfield"], "Human_Male_Eyebrow_Fluffy")
        fid, rep = M.brow_for(BROW_MAP, "BrowsMaleHumanoid12NoBrow", False)
        self.assertIsNone(fid)
        self.assertTrue(rep["no_brow"])
        self.assertIsNone(M.brow_for(BROW_MAP, "BrowsMaleHumanoid05", True)[0])     # the other sex: kept
        self.assertIsNone(M.brow_for(BROW_MAP, "SomeModBrow", False)[0])

    def test_brow_colour_from_the_map(self):
        import brow_match as M
        name, rep = M.brow_colour(BROW_MAP, "BrowsMaleHumanoid05", False, "Grey")
        self.assertEqual(name, "SaltAndPepper")
        self.assertLess(rep["ratio"], 0.8)
        self.assertIsNone(M.brow_colour(BROW_MAP, "BrowsMaleHumanoid05", False, None)[0])
        self.assertIsNone(M.brow_colour(dict(BROW_MAP, skyrim_hair_texture_rgb=None), "BrowsMaleHumanoid05", False,
                                        "Grey")[0])

    def test_human_pool_takes_the_human_model_once_per_texture(self):
        import brow_match as M
        m = measures(5.0)
        sky_b = {"BrowsMaleHumanoid01": {"female": False, "model": "MaleBrows.nif", "texture": "b1", "measures": m},
                 "BrowsMaleHumanoid02": {"female": False, "model": "MaleBrows.nif", "texture": "b2", "measures": m},
                 "BrowsMaleOrc01": {"female": False, "model": "MaleBrows.nif", "texture": "b1", "measures": m},
                 "BrowsMaleArgonian01": {"female": False, "model": "ArgonianBrow01.nif", "texture": "a",
                                         "measures": m}}
        self.assertEqual(M.human_pool(sky_b, False), ["BrowsMaleHumanoid01", "BrowsMaleHumanoid02"])


class FaceFitBrowTests(unittest.TestCase):
    def test_skyrim_brow_own_else_race_default(self):
        import face_fit as S
        real = {"hdpt": {1: {"type": 6, "edid": "BrowsMaleHumanoid05"}, 2: {"type": 3, "edid": "Hair"},
                         3: {"type": 6, "edid": "BrowsMaleHumanoid01"}},
                "races": {0x13746: ({}, {False: [2, 3], True: []})}}
        self.assertEqual(S.skyrim_brow({"head_parts": [2, 1], "race": 0x13746}, real), "BrowsMaleHumanoid05")
        self.assertEqual(S.skyrim_brow({"head_parts": [2], "race": 0x13746}, real), "BrowsMaleHumanoid01")
        self.assertIsNone(S.skyrim_brow({"head_parts": [], "race": 0x13746, "female": True}, real))

    def test_face_colors_writes_the_brow_colour(self):
        import face_fit as S
        real = {"races": {}, "hdpt": {}, "derma": []}
        subs, info = S.face_colors([(b"EDID", b"x\0")], {"race": 0, "head_parts": []}, real, "Blonde", "Amber")
        self.assertEqual(dict(subs)[b"BCOL"], b"Amber\0")
        self.assertEqual(info["brow_color"], "Amber")
        subs, _i = S.face_colors([(b"EDID", b"x\0")], {"race": 0, "head_parts": []}, real, "Blonde")
        self.assertEqual(dict(subs)[b"BCOL"], b"Blonde\0")


if __name__ == "__main__":
    unittest.main()
