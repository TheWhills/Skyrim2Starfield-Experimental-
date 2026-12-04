"""scripts/npc/glove_tones.py (2026-11-30, owner: Jenassa / Irileth grey-faced with pink hands in their bracers:
"Skyrim hides the hands in gloves like we're doing and just has the actual skin color on glove copies")."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import glove_tones as G  # noqa: E402
from fo4sf import nif as nifmod, sfnif  # noqa: E402

Z = lambda t: t.encode() + b"\0"                                     # noqa: E731
U = lambda v: struct.pack("<I", v)                                    # noqa: E731

TEMPLATE = {"Objects": [{"ID": "res:00000001:AAAA:BBBB", "Components": [
    {"Type": "BSMaterial::MRTextureFile", "Data": {"FileName":
     "Data\\Textures\\Actors\\human\\Hands\\DefaultHandsF_sk3_color.DDS"}}]},
    {"ID": "res:00000002:AAAA:BBBB", "Parent": "res:00000001:AAAA:BBBB", "Components": []}]}


def hand_nif():
    sh = sfnif.SkinnedShape(name=b"S2S_HandSkin", mesh_path=b"0123456789abcdefghij\\0123456789abcdefghij",
                            indices_size=3, num_verts=3, material_path="Materials\\Actors\\Human\\Hands\\defaulthandsf.mat",
                            bones=[b"R_Hand"], binds=[((0, 0, 0, 1), (1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0), 1.0)])
    return nifmod.serialize(sfnif.build_skinned_nif(b"S2S", [sh]))


def items():
    # the items plugin: own records 01xxxxxx (one master)
    arma_hand = (b"ARMA", b"", [(b"EDID", Z("S2S_ArmorHideGauntlets_S2S_HandSkin_AA")), (b"RNAM", U(0x347D)),
                                (b"MOD2", Z("S2S\\Items\\ArmorHideGauntlets_M\\S2S_HandSkin.nif")),
                                (b"MOD3", Z("S2S\\Items\\ArmorHideGauntlets_F\\S2S_HandSkin.nif")),
                                (b"NAM4", U(0x01000960)), (b"NAM6", U(0x01000961))], 0x010008A1)
    arma_glove = (b"ARMA", b"", [(b"EDID", Z("S2S_ArmorHideGauntlets_gloves_AA"))], 0x01000845)
    armo = (b"ARMO", b"", [(b"EDID", Z("S2S_ArmorHideGauntlets")), (b"INDX", b"\0\0"), (b"MODL", U(0x01000845)),
                           (b"INDX", b"\0\0"), (b"MODL", U(0x010008A1)), (b"KWDA", U(0x001F0A14))], 0x01000848)
    shirt = (b"ARMO", b"", [(b"EDID", Z("S2S_Shirt")), (b"MODL", U(0x01000900))], 0x01000901)
    otft = (b"OTFT", b"", [(b"EDID", Z("S2S_HirelingJenassaOutfit")), (b"INAM", U(0x01000848) + U(0x01000901))],
            0x01000950)
    return [arma_hand, arma_glove, armo, shirt, otft]


TEXTURES = {True: [f"textures/actors/human/hands/defaulthandsf_sk{k}_color.dds" for k in range(9)]
            + ["pad"] * 36 + ["textures/s2s/faces/tones/hirelingjenassa_hands_color.dds"],
            False: [f"textures/actors/human/hands/defaulthandsm_sk{k}_color.dds" for k in range(9)]}


class GloveToneTests(unittest.TestCase):
    def test_hands_textures_last_version_wins(self):
        def grp(fid, paths):
            subs = [(b"EDID", Z("g"))]
            for p in paths:
                subs += [(b"LNAM", Z("x")), (b"VNAM", Z(p)), (b"NNAM", b"\0" * 4)]
            return (b"AVMD", b"", subs, fid)
        got = G.hands_textures([grp(0x016404, ["a", "b"]), grp(0x016405, ["m"]), grp(0x016404, ["a", "b", "c"])])
        self.assertEqual(got, {True: ["a", "b", "c"], False: ["m"]})

    def test_material_copy(self):
        mat = G.tone_material(TEMPLATE, True, "textures/s2s/faces/tones/hirelingjenassa_hands_color.dds")
        tex = mat["Objects"][0]["Components"][0]["Data"]["FileName"]
        self.assertEqual(tex, "Data\\Textures\\s2s\\faces\\tones\\hirelingjenassa_hands_color.dds")
        self.assertNotEqual(mat["Objects"][0]["ID"], TEMPLATE["Objects"][0]["ID"])          # a material of its own
        self.assertEqual(mat["Objects"][1]["Parent"], TEMPLATE["Objects"][1]["Parent"])      # vanilla parents kept
        self.assertEqual(G.material_path(True, "textures/a/defaulthandsf_sk0_color.dds"),
                         "Materials\\S2S\\Hands\\handsf_defaulthandsf_sk0.mat")

    def test_model_on_the_new_material(self):
        data = G.with_material(hand_nif(), "Materials\\S2S\\Hands\\handsf_x.mat")
        shapes = sfnif.skinned_shapes_of(nifmod.parse(data))
        self.assertEqual(shapes[0].material_path, "Materials\\S2S\\Hands\\handsf_x.mat")
        n = nifmod.parse(data)
        ids = [struct.unpack_from("<I", n.blocks[i], 4)[0] for i in range(len(n.blocks))
               if n.type_of(i) == "NiIntegerExtraData"]
        self.assertEqual(ids, [sfnif.material_id("Materials\\S2S\\Hands\\handsf_x.mat")])

    def test_plan_and_build(self):
        recs = items()
        wearers = [{"edid": "HirelingJenassa", "female": True, "ston": 45, "outfit": 0x01000950},
                   {"edid": "Uthgerd", "female": True, "ston": 45, "outfit": 0x01000950},       # shares the copy
                   {"edid": "Ysolda", "female": True, "ston": 3, "outfit": 0x01000950},         # vanilla tone
                   {"edid": "Nazeem", "female": False, "ston": 6, "outfit": 0x01000999}]        # no gloves
        p = G.plan(recs, wearers, TEXTURES, items_index=4)
        self.assertEqual(list(p["outfits"]), [(0x01000950, 45)])
        self.assertIn("Ysolda", p["skipped"])
        n = [0x06000100]

        def new_fid():
            n[0] += 1
            return n[0]
        reads = []

        def read_model(path):
            reads.append(path)
            return hand_nif()
        tpl = {True: TEMPLATE, False: TEMPLATE}
        got = G.build(recs, p["outfits"], TEXTURES, 4, new_fid, read_model, tpl)
        sigs = [r[0] for r in got["records"]]
        self.assertEqual(sigs, [b"ARMA", b"ARMO", b"OTFT"])
        arma, armo, otft = got["records"]
        a = dict(arma[2])
        self.assertEqual(a[b"MOD3"], Z("S2S\\Items\\ArmorHideGauntlets_F\\S2S_HandSkin_sk45.nif"))
        self.assertNotIn(b"_sk45", a[b"MOD2"])                   # tone 45 has no male hands entry: male model kept
        self.assertEqual(a[b"NAM4"], U(0x04000960))              # its morphs: the items plugin's, at its master index
        self.assertEqual(a[b"RNAM"], U(0x347D))
        modl = [struct.unpack("<I", d)[0] for s, d in armo[2] if s == b"MODL"]
        self.assertEqual(modl, [0x04000845, arma[3]])            # the glove kept, the hand piece swapped
        self.assertEqual(dict(armo[2])[b"KWDA"], U(0x001F0A14))
        inam = dict(otft[2])[b"INAM"]
        self.assertEqual(struct.unpack("<2I", inam), (armo[3], 0x04000901))
        self.assertEqual(got["outfit_for"], {(0x01000950, 45): otft[3]})
        self.assertIn("meshes/s2s/items/armorhidegauntlets_f/s2s_handskin_sk45.nif", got["files"])
        self.assertIn("materials/s2s/hands/handsf_hirelingjenassa_hands.mat", got["files"])
        self.assertEqual(reads, ["meshes/S2S/Items/ArmorHideGauntlets_F/S2S_HandSkin.nif"])


if __name__ == "__main__":
    unittest.main()
