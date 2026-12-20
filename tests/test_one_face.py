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

    def test_npc_age_uses_complexion_and_race(self):
        self.assertEqual(one_face_plugin.npc_age("MaleUniqueKodlakWhitemane", "NordRace",
                                                 "SkinHeadMaleNordComplexion_Age50"), ("ol", True))
        self.assertEqual(one_face_plugin.npc_age("FemaleYoungEager", "NordRace", None), ("yo", False))
        self.assertEqual(one_face_plugin.npc_age("MaleBrute", "NordRace", "SkinHeadMaleNordComplexion_Age40"),
                         ("md", True))
        self.assertEqual(one_face_plugin.npc_age("FemaleCommoner", "ElderRace", None), ("ol", True))

    def test_makeup_templates_are_not_candidates(self):
        import struct
        def npc(fid, layers):
            subs = [(b"EDID", b"N%d\0" % fid), (b"RNAM", struct.pack("<I", 7)), (b"ACBS", struct.pack("<I", 1)),
                    (b"FMSI", b"\0" * 4)]
            for t_, q in layers:
                subs += [(b"TNAM", t_.encode() + b"\0"), (b"QNAM", q.encode() + b"\0")]
            return (b"NPC_", None, subs, fid)
        plain = npc(1, [("Dermaesthetic", "European_Female_md1_Sk1"), ("Accents1", "Accents_CrowsFeet")])
        made_up = npc(2, [("Dermaesthetic", "European_Female_md1_Sk1"), ("Eyeshadow1", "EyeShadow_Upper_03")])
        got = one_face_plugin.skin_candidates([plain, made_up], 7, True, {1: {}, 2: {}})
        self.assertEqual([r[3] for r in got], [1])

    def test_cheek_colour_and_pick_by_colour(self):
        img = np.zeros((100, 100, 4), np.uint8)
        img[..., :3] = (200, 150, 120)
        img[38, 30, :3] = (0, 0, 0)                      # one dark pixel: the median ignores it
        self.assertEqual(one_face_plugin.cheek_colour(img), [200.0, 150.0, 120.0])
        def npc(fid, q):
            return (b"NPC_", None, [(b"EDID", b"T%d\0" % fid), (b"TNAM", b"Dermaesthetic\0"), (b"QNAM", q.encode() + b"\0")], fid)
        # named dark but pale, named pale but dark: the measured colour decides
        a_, b_ = npc(1, "African_Male_md1_Sk8"), npc(2, "African_Male_md1_Sk7")
        col = {1: [200, 160, 130], 2: [110, 80, 60]}.get
        lab = one_face_plugin.srgb_to_lab([112, 82, 62])
        got = one_face_plugin.pick_skin_template([a_, b_], "african", "md", False, lab, col)
        self.assertEqual(got[3], 2)
        # age: a young NPC does not get an old face for a slightly nearer colour
        y_, o_ = npc(3, "European_Female_yo1_Sk1"), npc(4, "European_Female_ol1_Sk1")
        col2 = {3: [220, 160, 125], 4: [224, 161, 125]}.get
        lab2 = one_face_plugin.srgb_to_lab([225, 161, 125])
        self.assertEqual(one_face_plugin.pick_skin_template([y_, o_], "european", "yo", False, lab2, col2)[3], 3)

    def test_skin_tone_bug_list_only(self):
        import types, tempfile, struct
        from fo4sf import skintone
        tmp = tempfile.mkdtemp()
        folder = os.path.join(tmp, "textures", "actors", "character", "facecustomization", "Src.esm")
        os.makedirs(folder)
        def tex(fid, rgb):
            img = np.zeros((8, 8, 4), np.uint8); img[..., :3] = rgb; img[..., 3] = 255
            with open(os.path.join(folder, f"{fid:08x}_color.dds"), "wb") as fh:
                fh.write(skintone.raw_dds(img))
        names = {"NordA": (1, (225, 160, 125), "N"), "NordB": (2, (222, 158, 122), "N"),
                 "VignarGrayMane": (3, (120, 85, 60), "E"), "NordDark": (6, (110, 80, 58), "N"),
                 "Adrianne": (4, (170, 115, 80), "I"), "ImpB": (5, (226, 160, 125), "I")}
        src, sky = {}, {}
        for n, (fid, rgb, race) in names.items():
            tex(fid, rgb)
            src[f"s2sface_{n}".lower()] = (b"NPC_", None, [], fid)
            sky[n.lower()] = {"race": race, "female": False}
        a = types.SimpleNamespace(source_plugin=os.path.join(tmp, "Src.esm"), npc_fit=[f"{n}|x" for n in names])
        races = {"N": "NordRace", "E": "ElderRace", "I": "ImperialRace"}
        got = one_face_plugin.skin_targets(a, sky, races, src)
        self.assertIn("median", got["vignargraymane"][1])
        self.assertEqual(got["norddark"][1], "converted face")         # Nords can be dark: only the listed bug moves
        self.assertEqual(got["adrianne"][1], "converted face")

    def test_darker_brows_for_light_hair(self):
        got = one_face_plugin.darker_brow({b"HCOL": b"Grey\0", b"BCOL": b"SaltAndPepper\0"})
        self.assertEqual(got[b"BCOL"], b"BlackBrown\0")
        dark = {b"HCOL": b"Black\0", b"BCOL": b"Black\0"}
        self.assertEqual(one_face_plugin.darker_brow(dark), dark)

    def test_race_cap_keeps_own_difference(self):
        got = one_face.race_capped({"eye": 23.0, "nose": 10.5}, {"eye": 17.0, "nose": 10.0}, {"eye": 21.0, "nose": 10.2},
                                   {"eye": 2.0, "nose": 1.0}, 1.0)
        self.assertAlmostEqual(got["eye"], 21.0)     # race part 4 cut to 2, own part 2 kept
        self.assertAlmostEqual(got["nose"], 10.5)    # within the cap: unchanged

    def test_range_map_keeps_order_inside_reach(self):
        pop = np.linspace(18.0, 26.0, 101)                       # eye depths, mostly deeper than reachable
        a, b = one_face.range_map(pop, 14.0, 20.0, keep=1.0)
        mapped = a + b * pop
        self.assertTrue(np.all(np.diff(mapped) > 0))           # order and relative distance kept
        lo, hi = np.percentile(mapped, [5, 95])
        self.assertGreaterEqual(lo, 14.0 - 1e-9)
        self.assertLessEqual(hi, 20.0 + 1e-9)
        self.assertEqual(one_face.range_map(np.linspace(15, 17, 11), 14.0, 20.0), (0.0, 1.0))   # inside: untouched

    def test_keep_top_blends_per_region(self):
        x = np.array([0.3, 0.3, 0.25, 0.15, 0.9, 0.1, 0.5])      # 4 eye blends, 2 nose blends, then a slider column
        upper = np.ones(7)
        one_face.keep_top_blends(x, upper, ["Eyes", "Eyes", "Eyes", "Eyes", "Nose", "Nose"], 2)
        self.assertEqual(list(upper[:6]), [1, 1, 0, 0, 1, 1])
        self.assertEqual(list(x[:4]), [0.3, 0.3, 0.0, 0.0])
        self.assertEqual(x[6], 0.5)                              # sliders untouched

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
