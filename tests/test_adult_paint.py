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

    def test_missing_slot_texture_leaves_the_npc_out(self):
        groups = [group(0x8AE08, "SimpleGroup_FaceSkinTones_female_default", 45)]
        got = P.paint_tones(groups, [{"edid": "X", "female": True, "slot": 3, "tone_textures": [],
                                      "colour": (1, 2, 3)}], lambda rel: solid((1, 1, 1)))
        self.assertEqual(got["stons"], {})
        self.assertTrue(got["report"]["X"].startswith("none"))
        self.assertEqual(got["records"], [])


if __name__ == "__main__":
    unittest.main()
