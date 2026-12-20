"""scripts/npc/one_face.py and one_face_plugin.py: the population maths and the record edits (synthetic data)."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
for p in (os.path.join(REPO, "src"), os.path.join(REPO, "scripts", "armor"), os.path.join(REPO, "scripts", "npc")):
    if p not in sys.path:
        sys.path.insert(0, p)

import one_face  # noqa: E402
import one_face_plugin  # noqa: E402


class PopulationTest(unittest.TestCase):
    def test_pca_keeps_the_spread(self):
        rng = np.random.default_rng(1)
        X = rng.normal(size=(200, 3)) * [5.0, 1.0, 0.01]
        mu, U, sd = one_face.pca(X, keep=0.99)
        self.assertEqual(U.shape[1], 2)
        self.assertAlmostEqual(sd[0], 5.0, delta=0.6)

    def test_recolour_matches_spread(self):
        # the same directions, Starfield twice as spread: a face one spread out stays one spread out
        rng = np.random.default_rng(2)
        sky = rng.normal(size=(400, 4)) * [3.0, 1.0, 0.5, 0.2]
        sf = rng.normal(size=(400, 4)) * [6.0, 2.0, 1.0, 0.4]
        ms, mf = one_face.pca(sky, keep=0.999), one_face.pca(sf, keep=0.999)
        d = np.array([3.0, 0, 0, 0])
        t, z = one_face.recolour(d, ms, mf)
        self.assertAlmostEqual(abs(z[0]), 1.0, delta=0.15)
        self.assertAlmostEqual(abs(t[0]), 6.0, delta=0.9)

    def test_ancestry_share(self):
        b = {"male_eu_md2_Nose": 0.6, "male_af_yo1_Eyes": 0.2, "male_eu_ol1_Jaw": 0.2}
        self.assertAlmostEqual(one_face.ancestry_share(b), 0.8)
        self.assertEqual(one_face.ancestry_share({}), 0.0)


class RecordTest(unittest.TestCase):
    def test_colours_in_vanilla_order_after_ston(self):
        subs = [(b"EDID", b"x\0"), (b"STON", b"\0"), (b"HCOL", b"Old\0"), (b"ECOL", b"Blue\0"), (b"PRON", b"\0")]
        out = one_face_plugin.with_colours(subs, {b"HCOL": b"Platinum\0", b"FHCL": b"Platinum\0",
                                                  b"BCOL": b"DirtyBlonde\0"})
        self.assertEqual([s for s, _d in out], [b"EDID", b"STON", b"HCOL", b"FHCL", b"BCOL", b"ECOL", b"PRON"])
        self.assertEqual(dict(out)[b"HCOL"], b"Platinum\0")
        self.assertEqual(dict(out)[b"ECOL"], b"Blue\0")              # kept from the template

    def test_skin_of_template_replaces_layer_block_and_tone(self):
        own = [(b"EDID", b"a\0"), (b"EDCT", b"\x01"), (b"MNAM", b""), (b"TNAM", b"Dermaesthetic\0"),
               (b"INTV", b"\0\0\0@"), (b"STON", b"\x02"), (b"HCOL", b"Platinum\0")]
        tpl = [(b"EDID", b"t\0"), (b"EDCT", b"\x02"), (b"MNAM", b""), (b"TNAM", b"Dermaesthetic\0"), (b"MNAM", b""),
               (b"TNAM", b"Accents\0"), (b"STON", b"\x00")]
        out = one_face_plugin.with_skin_of(own, tpl)
        self.assertEqual([s for s, _d in out], [b"EDID", b"EDCT", b"MNAM", b"TNAM", b"MNAM", b"TNAM", b"STON", b"HCOL"])
        self.assertEqual(dict(out)[b"STON"], b"\x00")
        self.assertEqual(dict(out)[b"EDCT"], b"\x02")
        self.assertEqual(dict(out)[b"HCOL"], b"Platinum\0")

    def test_parts_swapped_by_type(self):
        import struct
        subs = [(b"EDID", b"a\0"), (b"PNAM", struct.pack("<I", 10)), (b"PNAM", struct.pack("<I", 11)),
                (b"PNAM", struct.pack("<I", 12)), (b"STON", b"\0")]
        types = {10: 1, 11: 3, 12: 3}                    # a face, then two hair parts
        out, parts = one_face_plugin.with_parts(subs, {3: 99, 4: 77}, types.get)
        pn = [struct.unpack("<I", d)[0] for s, d in out if s == b"PNAM"]
        self.assertEqual(pn, [10, 99, 77])               # one hair kept (swapped), a beard added
        self.assertEqual([s for s, _d in out][-1], b"STON")

    def test_part_type_removed_with_none(self):
        import struct
        subs = [(b"PNAM", struct.pack("<I", 10)), (b"PNAM", struct.pack("<I", 20))]
        out, _parts = one_face_plugin.with_parts(subs, {4: None}, {10: 1, 20: 4}.get)
        self.assertEqual([struct.unpack("<I", d)[0] for _s, d in out], [10])

    def test_brow_type_is_eyebrows_not_eyes(self):
        # Starfield head part types: 2 eyes, 6 eyebrows; the brow swap must leave the eyes part alone
        import struct
        self.assertEqual(one_face_plugin.BROW, 6)
        subs = [(b"PNAM", struct.pack("<I", 1)), (b"PNAM", struct.pack("<I", 2))]
        out, _parts = one_face_plugin.with_parts(subs, {one_face_plugin.BROW: 9}, {1: 2, 2: 6}.get)
        self.assertEqual([struct.unpack("<I", d)[0] for _s, d in out], [1, 9])

    def test_fit_skips_whole_face_and_sideways_dials(self):
        self.assertFalse(one_face.fit_slider("female_eu_yo1"))
        self.assertFalse(one_face.fit_slider("male_af_md1"))
        self.assertFalse(one_face.fit_slider("Left - Right"))
        self.assertTrue(one_face.fit_slider("narrow - wide"))
        self.assertTrue(one_face.fit_slider("Narrow"))

    def test_derma_and_voice_age(self):
        subs = [(b"TNAM", b"Accents\0"), (b"QNAM", b"Freckles\0"), (b"TNAM", b"Dermaesthetic\0"),
                (b"QNAM", b"European_Female_md1_Sk3\0")]
        self.assertEqual(one_face_plugin.derma(subs), ("european", True, "md", 3))
        self.assertIsNone(one_face_plugin.derma([(b"TNAM", b"Accents\0")]))
        self.assertEqual(one_face_plugin.voice_age("MaleOldGrumpy"), "ol")
        self.assertEqual(one_face_plugin.voice_age("FemaleYoungEager"), "yo")
        self.assertEqual(one_face_plugin.voice_age("FemaleEvenToned"), "md")

    def test_colours_without_ston_go_before_pron(self):
        out = one_face_plugin.with_colours([(b"EDID", b"x\0"), (b"PRON", b"\0")], {b"HCOL": b"Grey\0"})
        self.assertEqual([s for s, _d in out], [b"EDID", b"HCOL", b"PRON"])


if __name__ == "__main__":
    unittest.main()
