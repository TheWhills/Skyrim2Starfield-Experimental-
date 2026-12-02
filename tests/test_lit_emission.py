"""Skyrim lit shapes that glow (Own_Emit with a colour) -> Starfield ColorEmissive materials, on synthetic data:
skyrimnif.emissive, skyrimconvert.emission_params / emissive_pixels, convert_material.build_emissive_mat and the
converter's skyrim_material / _threshold_material. Layout as vanilla's ColorEmissive children (ModelA_Indutrial_crates.mat,
read from ContentResources.zip 2026-11-29; docs/interior/lit-emission.md)."""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

from fo4sf import convert_material as cm  # noqa: E402
from fo4sf import skyrimconvert, skyrimnif, textures  # noqa: E402


class FakeNif:
    def __init__(self, blocks):
        self.blocks = [b for _t, b in blocks]
        self.types = [t for t, _b in blocks]

    def type_of(self, i):
        return self.types[i]


def lit_shader(shader_type, flags1, colour, mult, texset=1):
    """BSLightingShaderProperty (SSE): type, name, extra data (none), controller, flags 1 / 2, UV offset + scale,
    texture set, emissive colour + multiple."""
    return (struct.pack("<IiIi", shader_type, -1, 0, -1) + struct.pack("<II", flags1, 0x8021)
            + struct.pack("<4f", 0, 0, 1, 1) + struct.pack("<i", texset) + struct.pack("<4f", *colour, mult))


def texture_set(paths):
    out = struct.pack("<I", len(paths))
    for p in paths:
        b = p.encode() + b"\0"
        out += struct.pack("<I", len(b)) + b
    return out


TEX = ["textures\\wr\\WRWindows01.dds", "textures\\wr\\WRWindows01_n.dds", "textures\\wr\\WRWindows01_g.dds"]


def nif_with(shader_type, flags1, colour, mult):
    return FakeNif([("BSLightingShaderProperty", lit_shader(shader_type, flags1, colour, mult)),
                    ("BSShaderTextureSet", texture_set(TEX))])


class EmissiveReadTests(unittest.TestCase):
    def test_own_emit_needs_a_colour(self):
        self.assertIsNone(skyrimnif.emissive(nif_with(0, 0x82400300, (0, 0, 0), 1.0), 0))   # Skyrim's usual case
        self.assertIsNone(skyrimnif.emissive(nif_with(0, 0x82000300, (1, 1, 1), 1.0), 0))   # colour, no Own_Emit
        self.assertIsNone(skyrimnif.emissive(nif_with(0, 0x82400300, (1, 1, 1), 0.0), 0))   # multiple 0
        self.assertIsNone(skyrimnif.emissive(FakeNif([("BSEffectShaderProperty", b"\0" * 64)]), 0))

    def test_glow_map_only_for_the_glow_shader(self):
        env = skyrimnif.emissive(nif_with(1, 0xA2400380, (0.882, 1.0, 1.0), 1.5), 0)   # WRIntWallStr01WinB's glass
        self.assertEqual(env["color"], (0.882, 1.0, 1.0))
        self.assertEqual(env["multiple"], 1.5)
        self.assertEqual(env["glow_map"], "")
        glow = skyrimnif.emissive(nif_with(2, 0xA2400300, (0.882, 1.0, 1.0), 2.0), 0)  # WRIntWallStr01WinA's glass
        self.assertEqual(glow["glow_map"], TEX[2])


class EmissionParamTests(unittest.TestCase):
    def test_window_and_candle(self):
        tint, em = skyrimconvert.emission_params({"color": (0.882, 1.0, 1.0), "multiple": 1.5}, scale=20.0)
        self.assertEqual(tint, (0.882, 1.0, 1.0))           # every channel over 1: linear, as Skyrim's seen light
        self.assertAlmostEqual(em, 30.0 * skyrimconvert.EMIT_GAIN, places=3)
        tint, em = skyrimconvert.emission_params({"color": (1.0, 0.804, 0.463), "multiple": 1.14}, scale=20.0)
        self.assertEqual(tint[0], 1.0)
        self.assertAlmostEqual(tint[1], (0.804 * 1.14) ** 2.2 / 1.14, places=3)
        self.assertAlmostEqual(tint[2], (0.463 * 1.14) ** 2.2 / 1.14, places=3)
        self.assertAlmostEqual(em, 22.8 * skyrimconvert.EMIT_GAIN, places=3)

    def test_default_scale_is_the_light_model_s(self):
        from fo4sf import lightmodel
        _t, em = skyrimconvert.emission_params({"color": (1.0, 1.0, 1.0), "multiple": 2.0})
        self.assertAlmostEqual(em, 2.0 * lightmodel.physical_env_scale() * skyrimconvert.EMIT_GAIN, places=2)
        # 2026-12-01: x30 put Dragonsreach's window glass at Skyrim's (light lab: sRGB p90 197 vs 203; x1: 93)
        self.assertEqual(skyrimconvert.EMIT_GAIN, 30.0)

    def test_pixels(self):
        d = np.zeros((2, 2, 4), np.uint8)
        d[:, :, :3] = 200
        d[:, :, 3] = 7
        out = skyrimconvert.emissive_pixels(d)
        self.assertTrue((out[:, :, :3] == 200).all() and (out[:, :, 3] == 255).all())
        g = np.full((1, 1, 4), 255, np.uint8)
        g[0, 0, :3] = (255, 128, 0)
        out = skyrimconvert.emissive_pixels(d, g, albedo_tint=(1.0, 1.0, 0.5))
        self.assertEqual(tuple(out[1, 1, :3]), (200, 100, 0))


def shader_model():
    """The objects of ColorEmissive.mat that matter here (IDs as in the game's file)."""
    o = lambda i, cls: {"ID": i, "Parent": "Data\\Materials\\Layered\\Root\\" + cls, "Components": []}  # noqa: E731
    return {"Objects": [{"Parent": "Data\\Materials\\Layered\\Root\\LayeredMaterials.mat", "Components": []},
                        o("res:639F862C:0005D2BB:A77E9E1F", "Blenders.mat"), o("res:68CD95B1:0005AE81:A06346EA", "Layers.mat"),
                        o("res:68CD95F1:0005AE81:A06346EA", "UVStreams.mat"),
                        o("res:68CD9616:0005AE81:A06346EA", "Materials.mat"),
                        o("res:68CD9647:0005AE81:A06346EA", "TextureSets.mat")]}


FILES = {"Albedo": "Data\\Textures\\s\\a_color.dds", "Normal": "Data\\Textures\\s\\a_normal.dds",
         "Roughness": "Data\\Textures\\s\\a_rough.dds", "Emissive": "Data\\Textures\\s\\a_emissive.dds"}


class EmissiveMaterialTests(unittest.TestCase):
    def test_layout(self):
        mat = cm.build_emissive_mat(shader_model(), "FO4Port_a", FILES, (0.882, 1.0, 1.0), 30.0)
        objs = mat["Objects"]
        self.assertEqual(objs[0]["Parent"], cm.EMISSIVE_SHADER_MODEL)
        self.assertEqual([o["Parent"] for o in objs[1:]], ["res:68CD95B1:0005AE81:A06346EA",
                                                           "res:68CD9616:0005AE81:A06346EA",
                                                           "res:68CD9647:0005AE81:A06346EA",
                                                           "res:68CD95F1:0005AE81:A06346EA",
                                                           "res:639F862C:0005D2BB:A77E9E1F"])
        root = {c["Type"]: c["Data"] for c in objs[0]["Components"]}
        emit = root["BSMaterial::EmissiveSettingsComponent"]
        self.assertEqual(emit["Enabled"], "true")
        s = emit["Settings"]["Data"]
        self.assertEqual((s["LuminousEmittance"], s["AdaptiveEmittance"], s["EmissiveClipThreshold"]),
                         ("30", "false", "0"))
        self.assertEqual(s["EmissiveTint"]["Data"]["Value"]["Data"], {"w": "1", "x": "0.882", "y": "1", "z": "1"})
        self.assertNotIn("BSMaterial::AlphaSettingsComponent", root)
        ts = objs[3]["Components"]
        slots = {c["Index"]: c["Data"]["FileName"] for c in ts if c["Type"] == "BSMaterial::MRTextureFile"}
        self.assertEqual(slots, {0: FILES["Albedo"], 1: FILES["Normal"], 3: FILES["Roughness"], 7: FILES["Emissive"]})
        repl = {c["Index"]: c["Data"]["Enabled"] for c in ts if c["Type"] == "BSMaterial::TextureReplacement"}
        self.assertEqual(repl, {7: "false", 4: "true"})          # the model's white emissive off, metalness 0
        ids = {o.get("ID") for o in objs}
        for o in objs:
            for e in o.get("Edges", []):
                self.assertIn(e["To"], ids | {"<this>"})
            for c in o["Components"]:
                if c["Type"] in ("BSMaterial::LayerID", "BSMaterial::MaterialID", "BSMaterial::TextureSetID",
                                 "BSMaterial::UVStreamID", "BSMaterial::BlenderID"):
                    self.assertIn(c["Data"]["ID"], ids)
        self.assertEqual(cm.mat_texture_files(mat), {"alpha_threshold": None, 0: FILES["Albedo"], 1: FILES["Normal"],
                                                     3: FILES["Roughness"], 7: FILES["Emissive"]})

    def test_cutout_and_errors(self):
        mat = cm.build_emissive_mat(shader_model(), "c", FILES, (1, 1, 1), 5.0, opacity="Data\\o.dds",
                                    alpha_threshold=227 / 255.0)
        got = cm.mat_texture_files(mat)
        self.assertEqual(got[2], "Data\\o.dds")
        self.assertAlmostEqual(got["alpha_threshold"], 0.89, places=3)
        with self.assertRaises(ValueError):
            cm.build_emissive_mat(shader_model(), "x", dict(FILES, Emissive=""), (1, 1, 1), 1.0)
        with self.assertRaises(ValueError):
            cm.build_emissive_mat({"Objects": []}, "x", FILES, (1, 1, 1), 1.0)


def fake_texconv(exe, src, out_dir, fmt, extra=()):           # texconv writes <out_dir>/<same name>
    dst = os.path.join(out_dir, os.path.basename(src))
    if os.path.abspath(dst) != os.path.abspath(src):
        shutil.copy2(src, dst)


class ConverterTests(unittest.TestCase):
    def converter(self, staging):
        conv = skyrimconvert.SkyrimConverter.__new__(skyrimconvert.SkyrimConverter)
        conv._materials, conv.stats, conv.material_errors = {}, {"materials_ok": 0, "materials_fallback": 0}, {}
        conv.staging, conv.prefix, conv.texconv, conv.texture_caps = staging, "skyrim", "texconv.exe", {}
        conv.template_mat = None
        conv._emissive_model = shader_model()
        conv.src = mock.Mock()
        conv.src.texture = lambda p: b"DDS " + p.encode()

        def fake_set(stem, diffuse, normal, spec, alpha_test=False, alpha_ref=128, **kw):  # what pipeline writes
            tex = f"Data\\Textures\\skyrim\\{stem}".replace("/", "\\")
            comps = [{"Data": {"FileName": tex + f"_{k}.dds"}, "Index": i, "Type": "BSMaterial::MRTextureFile"}
                     for i, k in ((0, "color"), (1, "normal"), (3, "rough"))]
            if alpha_test:
                comps.append({"Data": {"FileName": tex + "_opacity.dds"}, "Index": 2,
                              "Type": "BSMaterial::MRTextureFile"})
                comps.append({"Data": {"AlphaTestThreshold": f"{alpha_ref / 255:.3f}", "HasOpacity": "true"},
                              "Index": 0, "Type": "BSMaterial::AlphaSettingsComponent"})
                op = os.path.join(staging, "textures", "skyrim", *(stem + "_opacity.dds").split("/"))
                os.makedirs(os.path.dirname(op), exist_ok=True)
                with open(op, "wb") as f:
                    f.write(b"x")
            rel = f"materials/skyrim/{stem}.mat"
            p = os.path.join(staging, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(json.dumps({"Objects": [{"Components": comps}]}))
            return rel.replace("/", "\\")
        conv._convert_texture_set = fake_set
        rgba = np.full((4, 4, 4), 128, np.uint8)
        conv._texels = lambda data, tmp, name: rgba
        return conv

    def test_names_and_files(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(textures, "texconv", fake_texconv):
            conv = self.converter(d)
            plain = conv.skyrim_material(TEX[0], TEX[1], False, False, 128)
            ident = "|".join([TEX[0].replace("\\", "/").lower(), TEX[1].replace("\\", "/").lower(), "opaque", "128"])
            self.assertEqual(plain, "materials\\skyrim\\wr\\wrwindows01_"
                             + hashlib.sha1(ident.encode()).hexdigest()[:8] + ".mat")   # name as before
            emit = {"color": (0.882, 1.0, 1.0), "multiple": 1.5, "glow_map": ""}
            lit = conv.skyrim_material(TEX[0], TEX[1], False, False, 128, emissive=emit)
            self.assertNotEqual(lit, plain)
            glow = conv.skyrim_material(TEX[0], TEX[1], False, False, 128, emissive=dict(emit, glow_map=TEX[2]))
            self.assertNotIn(glow, (plain, lit))
            with open(os.path.join(d, *lit.split("\\"))) as f:
                mat = json.load(f)
            self.assertEqual(mat["Objects"][0]["Parent"], cm.EMISSIVE_SHADER_MODEL)
            slots = cm.mat_texture_files(mat)
            stem = lit[len("materials\\skyrim\\"):-4]
            self.assertEqual(slots[7], "Data\\textures\\skyrim\\" + stem.replace("/", "\\") + "_emissive.dds")
            self.assertTrue(os.path.isfile(os.path.join(d, "textures", "skyrim", *(stem + "_emissive.dds").split("/"))))
            self.assertEqual(conv.stats["emissive_materials"], 2)
            brighter = conv.skyrim_material(TEX[0], TEX[1], False, False, 128, emissive=dict(emit, multiple=2.0))
            self.assertNotEqual(brighter, lit)
            self.assertEqual(conv.emissive_of[brighter]["file"], conv.emissive_of[lit]["file"])   # one texture
            self.assertNotEqual(conv.emissive_of[glow]["file"], conv.emissive_of[lit]["file"])
            self.assertGreater(conv.emissive_of[brighter]["emittance"], conv.emissive_of[lit]["emittance"])
            self.assertIn(lit, conv.emissive_of)
            with open(os.path.join(d, *plain.split("\\"))) as f:
                self.assertNotIn("Parent", f.read())                 # the plain one untouched
            # decals stay plain
            dec = conv.skyrim_material(TEX[0], TEX[1], False, True, 128, emissive=emit)
            self.assertNotIn(dec, conv.emissive_of)
            self.assertEqual(conv.stats["emissive_decals_skipped"], 1)

    def test_threshold_variant_keeps_the_glow(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(textures, "texconv", fake_texconv):
            conv = self.converter(d)
            emit = {"color": (1.0, 0.804, 0.463), "multiple": 1.14, "glow_map": ""}
            wax = conv.skyrim_material("textures\\clutter\\Candles01.dds", "textures\\clutter\\Candles01_n.dds",
                                       True, False, 227, emissive=emit)
            va = conv._threshold_material(wax, 100)
            with open(os.path.join(d, *va.split("\\"))) as f:
                mat = json.load(f)
            self.assertEqual(mat["Objects"][0]["Parent"], cm.EMISSIVE_SHADER_MODEL)
            got = cm.mat_texture_files(mat)
            self.assertAlmostEqual(got["alpha_threshold"], 100 / 255.0, places=3)
            self.assertEqual(got[7], conv.emissive_of[wax]["file"])

    def test_failure_keeps_the_plain_material(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(textures, "texconv", fake_texconv):
            conv = self.converter(d)
            conv.src.texture = lambda p: None if p.endswith("_g.dds") else b"DDS"
            m = conv.skyrim_material(TEX[0], TEX[1], False, False, 128,
                                     emissive={"color": (1, 1, 1), "multiple": 2.0, "glow_map": TEX[2]})
            self.assertIsNotNone(m)
            self.assertEqual(conv.stats["emissive_failed"], 1)
            self.assertNotIn(m, conv.emissive_of)


if __name__ == "__main__":
    unittest.main()
