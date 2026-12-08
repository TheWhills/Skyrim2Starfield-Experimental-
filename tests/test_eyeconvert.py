"""fo4sf.eyeconvert and face_fit's Skyrim eyes (2026-11-30, owner: elf eyes - red / black eyes, big irises - converted
from Skyrim's own eye textures)."""
import os
import struct
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
from fo4sf import eyeconvert as E, skintone  # noqa: E402


def skyrim_eye(iris_r=42, sclera=(200, 30, 20), iris=(180, 0, 60), w=256):
    """A Skyrim-style eye texture: black upper half; lower half sclera, an iris disc and a pupil at (0.5, 0.75)."""
    img = np.zeros((w, w, 3), np.uint8)
    img[w // 2:] = sclera
    Y, X = np.mgrid[0:w, 0:w]
    R = np.hypot(X - w / 2, Y - 0.75 * w)
    img[R < iris_r] = iris
    img[R < iris_r * 0.3] = (5, 5, 5)
    return img


def starfield_iris(w=256, sclera=(123, 111, 100), iris=(60, 90, 120)):
    img = np.zeros((w, w, 3), np.uint8)
    Y, X = np.mgrid[0:w, 0:w]
    R = np.hypot(X - w / 2, Y - w / 2)
    img[R < 0.45 * w] = sclera
    img[R < E.SF_IRIS_FRAC * w] = iris
    img[R < E.SF_IRIS_FRAC * w * 0.35] = (5, 5, 5)
    return img


class GeometryTests(unittest.TestCase):
    def test_skyrim_geometry(self):
        g = E.sky_geometry(skyrim_eye(iris_r=42))
        self.assertAlmostEqual(g["cx"], 128, delta=1.5)
        self.assertAlmostEqual(g["cy"], 192, delta=1.5)
        self.assertAlmostEqual(g["iris"], 42, delta=2)
        self.assertEqual([round(v * 255) for v in g["sclera"]], [200, 30, 20])

    def test_starfield_geometry(self):
        g = E.sf_geometry(starfield_iris(w=256))
        self.assertEqual((g["cx"], g["cy"]), (128, 128))
        self.assertAlmostEqual(g["iris"], 31.0, places=1)                 # 124 / 1024 of the width
        self.assertEqual([round(v * 255) for v in g["sclera"]], [123, 111, 100])

    def test_gain_takes_skyrim_eye_white_to_starfields(self):
        g = E.colour_gain(skyrim_eye(sclera=(200, 190, 180)), starfield_iris(sclera=(100, 95, 90)))
        np.testing.assert_allclose(g, [0.5, 0.5, 0.5], atol=0.01)


class ConvertTests(unittest.TestCase):
    def test_colours_and_iris_size_carry_over(self):
        tpl = starfield_iris(w=256)
        for iris_r, want in ((42, 1.0), (51, 51 / 42)):
            rgb, rep = E.convert(skyrim_eye(iris_r=iris_r), tpl, size=256)
            self.assertAlmostEqual(rep["iris_vs_human"], want, delta=0.06)
            self.assertEqual(rgb.shape, (256, 256, 3))
            iris_px = rep["starfield_iris_px"]
            # the iris colour inside, the Skyrim (red) sclera outside the iris, the pupil dark in the middle
            mid = rgb[128, 128 + int(iris_px * 0.7)]
            out = rgb[128, 128 + int(iris_px * 1.5)]
            self.assertGreater(int(mid[2]), int(mid[1]) + 20)              # iris (180, 0, 60): blue over green
            self.assertGreater(int(out[0]), 3 * int(out[1]) + 10)          # sclera (200, 30, 20): red
            self.assertLess(int(rgb[128, 128].max()), 40)
        self.assertGreater(E.convert(skyrim_eye(iris_r=51), tpl, size=256)[1]["starfield_iris_px"],
                           E.convert(skyrim_eye(iris_r=42), tpl, size=256)[1]["starfield_iris_px"])  # big irises stay big

    def test_gain_applies(self):
        tpl = starfield_iris(w=256)
        a, _ = E.convert(skyrim_eye(), tpl, size=128)
        b, _ = E.convert(skyrim_eye(), tpl, gain=[0.5, 0.5, 0.5], size=128)
        self.assertLess(b.astype(int).sum(), 0.6 * a.astype(int).sum())

    def test_decode_and_encode_raw(self):
        rgb = skyrim_eye(w=64)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x", "eye_color.dds")
            self.assertEqual(E.encode(rgb, path, ""), "R8G8B8A8_UNORM_SRGB")      # no texconv: uncompressed
            with open(path, "rb") as fh:
                back = E.decode_raw(fh.read())
        np.testing.assert_array_equal(back, rgb)


class FaceFitEyeTests(unittest.TestCase):
    def test_eye_label_and_part(self):
        import face_fit as F
        self.assertEqual(F.eye_label(r"Actors\Character\Eyes\EyeDarkElfDeepRed.dds"), "S2S_EyeDarkElfDeepRed")
        # a mod's eyes elsewhere keep their folder: RS Children's eyebrown is not vanilla EyeBrown (name and file)
        self.assertEqual(F.eye_label(r"Actors\character\ranaline\eyes\eyebrown.dds"), "S2S_ranaline_eyebrown")
        self.assertNotEqual(F.eye_label(r"Actors\character\ranaline\eyes\eyebrown.dds").lower(),
                            F.eye_label(r"Actors\Character\Eyes\EyeBrown.dds").lower())
        real = {"hdpt": {1: {"edid": "FemaleEyesDarkElfDeepRed", "type": 2, "texture_set": 9},
                         2: {"edid": "HairFemale", "type": 3},
                         3: {"edid": "FemaleEyesDarkElfRed", "type": 2, "texture_set": 8}},
                "races": {0x77: ({}, {False: [], True: [3]})}}
        self.assertEqual(F.skyrim_eyes_part({"head_parts": [2, 1], "race": 0x77, "female": True}, real)["edid"],
                         "FemaleEyesDarkElfDeepRed")                         # its own eyes
        self.assertEqual(F.skyrim_eyes_part({"head_parts": [2], "race": 0x77, "female": True}, real)["edid"],
                         "FemaleEyesDarkElfRed")                             # its race's default
        self.assertIsNone(F.skyrim_eyes_part({"head_parts": [], "race": 0x77, "female": False}, real))

    def test_eye_entries_append_to_the_colour_list(self):
        import child_hair
        z = lambda t: t.encode() + b"\0"                                     # noqa: E731
        subs = [(b"EDID", z("SimpleGroup_EyeColor")), (b"MNAM", b"\x01\0\0\0"), (b"TNAM", z("EyeColor")),
                (b"ITMC", struct.pack("<I", 2)),
                (b"LNAM", z("Dead")), (b"VNAM", z("textures/a.dds")), (b"NNAM", b"\0" * 4),
                (b"LNAM", z("Grey")), (b"VNAM", z("textures/b.dds")), (b"NNAM", b"\0" * 4)]
        out = child_hair.with_appended_entry(subs, "S2S_EyeDarkElfDeepRed", "textures/s2s/eyes/x_color.dds", 2)
        self.assertEqual(struct.unpack("<I", dict(out)[b"ITMC"])[0], 3)
        self.assertEqual([d for s, d in out if s == b"LNAM"][-1], z("S2S_EyeDarkElfDeepRed"))
        self.assertEqual(F_groups(), (0x0377DC, 0x2DAA57))


def F_groups():
    import face_fit as F
    return F.EYE_GROUPS



class BlindEyeTests(unittest.TestCase):
    def test_given_layout_and_no_iris_detail(self):
        """2026-12-07: Skyrim's EyeBlind.dds (milky iris, no pupil) is converted with a human eye's layout and without
        the template's iris detail (its pupil)."""
        tpl = starfield_iris(w=256)
        blind = skyrim_eye(iris=(150, 160, 170))
        Y, X = np.mgrid[0:256, 0:256]
        blind[np.hypot(X - 128, Y - 192) < 13] = (150, 160, 170)              # no pupil: the middle is milky
        blind[128:140] = 0                                                      # and a dark band that misleads
        human = E.sky_geometry(skyrim_eye())
        rgb, _ = E.convert(blind, tpl, size=256, geometry=human, iris_detail=False)
        self.assertGreater(int(rgb[128, 128].min()), 100)                      # no dark pupil in the middle
        withd, _ = E.convert(blind, tpl, size=256, geometry=human)
        self.assertLess(int(withd[128, 128].max()), int(rgb[128, 128].min()))  # the template's pupil, by default


class SingleEyeTests(unittest.TestCase):
    def test_one_eye_parts(self):
        """face_fit.single_eyes: Skjor's eyes part (EyeBrown on EyesMaleRight.nif) names a Misc-type extra part with
        EyeBlind.dds on EyesMaleLeft.nif (Skyrim.esm, 2026-12-07)."""
        import face_fit as F
        hdpt = {0x9F08F: {"edid": "MaleEyesHumanBrownBlindRight", "type": 2, "texture_set": 0xE7AF2,
                          "model": r"Actors\Character\Character Assets\FaceParts\EyesMaleRight.nif",
                          "extra_parts": [0x9F08E]},
                0x9F08E: {"edid": "MaleEyesHumanLeftBlindSingle", "type": 0, "texture_set": 0x24277,
                          "model": r"Actors\Character\Character Assets\FaceParts\EyesMaleLeft.nif", "extra_parts": []},
                0x1: {"edid": "SomeScar", "type": 0, "texture_set": 0x5, "model": r"x\Scar.nif", "extra_parts": []}}
        txst = {0xE7AF2: r"Actors\Character\Eyes\EyeBrown.dds", 0x24277: r"Actors\Character\Eyes\EyeBlind.dds",
                0x5: r"x\scar.dds"}
        self.assertEqual(F.single_eyes(hdpt[0x9F08F], hdpt, txst),
                         [("left", r"Actors\Character\Eyes\EyeBlind.dds", "MaleEyesHumanLeftBlindSingle")])
        hdpt[0x9F08F]["extra_parts"] = [0x1]                                    # not an eye: nothing
        self.assertEqual(F.single_eyes(hdpt[0x9F08F], hdpt, txst), [])
        self.assertEqual(F.single_eyes(None, hdpt, txst), [])

if __name__ == "__main__":
    unittest.main()
