"""scripts/npc/adult_paint.py (2026-11-30, owner: Irileth's face "kindve green", Skyrim's ash-grey): an own-head elf
gets a tone of its own - its Skyrim face colour on the race tone of its slot, painted - appended to the race plugin's
adult tone groups at one STON."""
import os
import struct
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
import adult_paint as P  # noqa: E402
from fo4sf import skintone  # noqa: E402

Z = lambda t: t.encode() + b"\0"                                     # noqa: E731


def group(fid, edid, n):
    subs = [(b"EDID", Z(edid)), (b"ITMC", struct.pack("<I", n))]
    for k in range(n):
        subs += [(b"LNAM", Z(f"{edid}_sk{k}")), (b"VNAM", Z(f"textures/x/{edid}_{k}.dds")), (b"NNAM", b"\0" * 4)]
    return (b"AVMD", b"", subs, fid)


def solid(rgb, size=8):
    img = np.full((size, size, 4), 255, np.uint8)
    img[..., :3] = rgb
    return img


class AdultPaintTests(unittest.TestCase):
    def test_group_kinds(self):
        self.assertEqual(P.group_kind("SimpleGroup_FaceSkinTones_female_eu_md1"), ("face", True))
        self.assertEqual(P.group_kind("SimpleGroup_FaceSkinTones_male_default"), ("face", False))
        self.assertEqual(P.group_kind("SimpleGroup_Female_Naked_Body_Skin_Tones"), ("body", True))
        self.assertEqual(P.group_kind("SimpleGroup_Naked_Body_Skin_Tones"), ("body", False))
        self.assertEqual(P.group_kind("SimpleGroup_Male_Hands"), ("hands", False))
        self.assertIsNone(P.group_kind("SimpleGroup_FaceSkinTones_Child_Female"))
        self.assertIsNone(P.group_kind("SimpleGroup_EyeColor"))

    def test_skyrim_face_colour(self):
        """head texture x tint x 2 in gamma space: a neutral tint (128) leaves the head colour."""
        head = solid((150, 140, 130), 16)
        self.assertEqual(P.skyrim_face_colour(head, solid((128, 128, 128), 4)), (151, 141, 131))
        blue = P.skyrim_face_colour(head, solid((110, 140, 170), 4))
        self.assertGreater(blue[2], blue[0])

    def test_paint_tones(self):
        groups = [group(0x163F5, "SimpleGroup_Female_Naked_Body_Skin_Tones", 45),
                  group(0x163F4, "SimpleGroup_Naked_Body_Skin_Tones", 45),
                  group(0x16404, "SimpleGroup_Female_Hands", 45),
                  group(0x8AE08, "SimpleGroup_FaceSkinTones_female_default", 45),
                  group(0x5405E, "SimpleGroup_FaceSkinTones_male_default", 45),
                  group(0x377DC, "SimpleGroup_EyeColor", 12)]
        tex = [f"textures/s2s/races/dunmer/{k}/{s}_sk6_color.dds" for k in ("face", "body", "hands")
               for s in ("female", "male")]
        greenish = solid((87, 105, 99))
        painted = []

        def paint(edid, rgba):
            painted.append(edid)
            out = rgba.copy()
            out[0, 0, :3] = (200, 50, 50)               # a painted feature
            return out
        npcs = [{"edid": "Irileth", "female": True, "slot": 6, "tone_textures": tex, "colour": (179, 194, 201)},
                {"edid": "Athis", "female": False, "slot": 6, "tone_textures": tex, "colour": (186, 190, 192)}]
        got = P.paint_tones(groups, npcs, lambda rel: greenish, paint)
        self.assertEqual(got["stons"], {"Irileth": 45, "Athis": 46})
        self.assertEqual(painted, ["Irileth", "Athis"])
        face = got["textures"]["s2s/faces/tones/irileth_face_color.dds"][1]
        m = skintone.median_colour(face)
        self.assertGreater(m[2], m[1])                  # blue-grey now, not green (G was highest)
        y = lambda c: float(skintone.srgb_to_linear(np.array(c, np.float32)) @ skintone.LUMA)   # noqa: E731
        self.assertAlmostEqual(y(m), y((87, 105, 99)), delta=0.01)          # the tone's brightness kept
        self.assertEqual(tuple(face[0, 0, :3]), (200, 50, 50))
        recs = {r[3]: r[2] for r in got["records"]}
        self.assertNotIn(0x377DC, recs)                 # only tone groups
        for fid, subs in recs.items():
            self.assertEqual(sum(1 for s, _d in subs if s == b"VNAM"), 47)   # both STONs valid in every group
            self.assertEqual(struct.unpack("<I", dict(subs)[b"ITMC"])[0], 47)
        fem_face = [bytes(d) for s, d in recs[0x8AE08] if s == b"VNAM"]
        self.assertEqual(fem_face[45], Z("textures/s2s/faces/tones/irileth_face_color.dds"))
        male_body = [bytes(d) for s, d in recs[0x163F4] if s == b"VNAM"]
        self.assertEqual(male_body[46], Z("textures/s2s/faces/tones/athis_body_color.dds"))

    def test_hands_skin_matches_the_face_skin_despite_the_background(self):
        """2026-11-30 (owner: Jenassa's hands blue against her face): a hands texture is mostly grey background; its
        skin must come out the face's skin colour, not shifted by the background's median."""
        groups = [group(0x16404, "SimpleGroup_Female_Hands", 45),
                  group(0x8AE08, "SimpleGroup_FaceSkinTones_female_default", 45),
                  group(0x163F5, "SimpleGroup_Female_Naked_Body_Skin_Tones", 45)]
        tex = [f"textures/s2s/races/dunmer/{k}/female_sk6_color.dds" for k in ("face", "body", "hands")]
        face = solid((88, 107, 99), 32)
        hands = solid((128, 128, 128), 32)               # grey background ...
        hands[8:24, 8:24, :3] = (82, 101, 106)          # ... around the skin
        got = P.paint_tones(groups, [{"edid": "Jenassa", "female": True, "slot": 6, "tone_textures": tex,
                                      "colour": (180, 195, 201)}],
                            lambda rel: hands if "/hands/" in rel else face)
        f = got["textures"]["s2s/faces/tones/jenassa_face_color.dds"][1][16, 16, :3]
        h = got["textures"]["s2s/faces/tones/jenassa_hands_color.dds"][1][16, 16, :3]       # the hand's skin
        self.assertTrue(all(abs(a - b) <= 2 for a, b in zip(f, h)), (f, h))

    def test_skin_uvs_and_measured_matching(self):
        """skin_uvs: the forearms (|x| > 0.22 m), the upper face, every hand vertex; with uvs given, the body / hands
        skin as sampled there takes the face's skin colour as sampled on the face."""
        pts = np.array([[0.5, 0, 1.4], [0.1, 0, 1.2], [-0.4, 0, 1.4]], float)
        uv = np.array([[0.1, 0.1], [0.5, 0.5], [0.9, 0.9]])
        tris = np.array([[0, 1, 2]])
        got = P.skin_uvs({"body": (pts, tris, uv), "hands": (pts, tris, uv)})
        np.testing.assert_array_equal(got["body"], uv[[0, 2]])
        self.assertEqual(len(got["hands"]), 3)
        groups = [group(0x16404, "SimpleGroup_Female_Hands", 45),
                  group(0x8AE08, "SimpleGroup_FaceSkinTones_female_default", 45)]
        tex = [f"textures/s2s/races/dunmer/{k}/female_sk6_color.dds" for k in ("face", "body", "hands")]
        hands = solid((128, 128, 128), 32)
        hands[:16, :16, :3] = (60, 90, 120)                      # the skin, where uv 0.1 lands
        uvs = {"face": np.array([[0.5, 0.5]]), "body": np.array([[0.1, 0.1]]), "hands": np.array([[0.1, 0.1]])}
        out = P.paint_tones(groups, [{"edid": "X", "female": True, "slot": 6, "tone_textures": tex, "uvs": uvs,
                                      "colour": (150, 150, 150)}],
                            lambda rel: hands if "/face/" not in rel else solid((90, 100, 110), 32))
        f = tuple(out["textures"]["s2s/faces/tones/x_face_color.dds"][1][16, 16, :3])
        h = tuple(out["textures"]["s2s/faces/tones/x_hands_color.dds"][1][3, 3, :3])
        self.assertTrue(all(abs(int(a) - int(b)) <= 2 for a, b in zip(f, h)), (f, h))

    def test_missing_slot_texture_leaves_the_npc_out(self):
        groups = [group(0x8AE08, "SimpleGroup_FaceSkinTones_female_default", 45)]
        got = P.paint_tones(groups, [{"edid": "X", "female": True, "slot": 3, "tone_textures": [],
                                      "colour": (1, 2, 3)}], lambda rel: solid((1, 1, 1)))
        self.assertEqual(got["stons"], {})
        self.assertTrue(got["report"]["X"].startswith("none"))
        self.assertEqual(got["records"], [])


if __name__ == "__main__":
    unittest.main()
