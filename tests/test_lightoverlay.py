"""fo4sf.lightoverlay (a lighting mod's interiors, e.g. Lux, laid over a vanilla Skyrim interior export) and the
spotlight cone it gives fo4sf.lightmodel, on synthetic data (2026-12-02, owner: "It should become Skyrims Lux but let's
make it reversible")."""
import json
import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "interior"))
from fo4sf import lightmodel as LM, lightoverlay as LO  # noqa: E402
import make_skyrim_interior as MSI  # noqa: E402

CANDLE = {"radius": 256.0, "color": [254, 234, 152], "flags": 0x1008, "fade": 1.0, "flicker": True,
          "off_by_default": False}


def vanilla_export():
    def light(fk, pos, radius):
        return {"formkey": fk, "type": "Light", "base_editor_id": "WRCandle", "base_formkey": "0B9BE6:Skyrim.esm",
                "model": "", "pos": pos, "rot": [0, 0, 0], "scale": 1.0, "disabled": 0, "record_flags": 0,
                "persistent": False, "enable_parent": None, "light": dict(CANDLE, radius=radius)}
    return {"cell": "TestInn", "lighting": {"ambient": [57, 53, 49], "template": "000AAA:Skyrim.esm"},
            "refs": [light("000101:Skyrim.esm", [0, 0, 100], 300.0), light("000102:Skyrim.esm", [500, 0, 100], 300.0),
                     light("000103:Skyrim.esm", [900, 0, 100], 300.0),
                     {"formkey": "000200:Skyrim.esm", "type": "Static", "model": "a.nif", "pos": [0, 0, 0],
                      "rot": [0, 0, 0], "base_editor_id": "Table"}]}


def overlay_light(fk, placed_by, last_by, pos, **kw):
    o = {"formkey": fk, "placed_by": placed_by, "last_by": last_by, "base_editor_id": "WRCandle",
         "base_formkey": "0B9BE6:Skyrim.esm", "base_by": "Skyrim.esm", "radius": 256, "color": [254, 234, 152],
         "flags": 0x1008, "fade": 1.0, "fov": 90, "falloff_exponent": 1, "flicker_period": 1, "flicker_intensity": 0.2,
         "flicker_movement": 0.2, "model": "", "xrds": 44.0, "xlig_fade": 0.0, "xlig_fov": 0.0, "record_flags": 0,
         "deleted": False, "enable_parent": None, "pos": pos, "rot": [0, 0, 0], "scale": 1}
    o.update(kw)
    return o


def overlay_cell():
    return {"formkey": "000900:Skyrim.esm", "winner": "Lux.esp",
            "xcll": {"ambient": [180, 180, 180], "directional": [10, 10, 10], "inherits": 0x1 | 0x2 | 0x20},
            "template": {"editor_id": "Lux_LTHouseDarkLowSouth", "formkey": "206F01:Lux.esp", "ambient": [10, 10, 10],
                         "directional": [20, 20, 20], "directional_rotation": [80, 315], "directional_fade": 1},
            "image_space": "0924B3:Lux.esp", "unresolved": 0, "other_refs_added": {"Static Lux_Shadow": 3},
            "lights": [
                # untouched vanilla light
                overlay_light("000101:Skyrim.esm", "Skyrim.esm", "Skyrim.esm", [0, 0, 100]),
                # Lux's disable: initially disabled, parent the player opposite, z -30000
                overlay_light("000102:Skyrim.esm", "Skyrim.esm", "Lux.esp", [500, 0, -30000], record_flags=0x800,
                              enable_parent={"reference": "000014:Skyrim.esm", "flags": 1}),
                # moved by Lux
                overlay_light("000103:Skyrim.esm", "Skyrim.esm", "Lux.esp", [950, 0, 120]),
                # Lux's own shadow spot, 8 m up, pointing down
                overlay_light("001000:Lux.esp", "Lux.esp", "Lux.esp", [0, 0, 1143], base_editor_id="Lux_FarmSpot",
                              base_formkey="00A000:Lux - Resources.esp", base_by="Lux - Resources.esp", radius=1500,
                              color=[255, 216, 176], flags=0x400, fade=0.8, fov=90, xrds=0.0, xlig_fov=10.0,
                              rot=[0.0, -math.pi / 2, 0.0]),
                # Lux's own flame
                overlay_light("001001:Lux.esp", "Lux.esp", "Lux.esp", [300, 0, 100], base_editor_id="Lux_Flame",
                              base_formkey="00A001:Lux - Resources.esp", base_by="Lux - Resources.esp", radius=256,
                              color=[255, 143, 43], flags=0x8, xrds=None)]}


class TestApply(unittest.TestCase):
    def setUp(self):
        self.exp = vanilla_export()
        self.out = LO.apply(self.exp, overlay_cell(), ["Skyrim.esm", "Lux - Resources.esp", "Lux.esp"],
                            base_lights={0x0B9BE6: CANDLE})
        self.by = {r["formkey"]: r for r in self.out["refs"]}

    def test_no_overlay_is_vanilla(self):
        self.assertIs(LO.apply(self.exp, None), self.exp)

    def test_export_not_changed(self):
        self.assertEqual(self.exp, vanilla_export())

    def test_untouched_light_kept_as_is(self):
        self.assertEqual(self.by["000101:Skyrim.esm"], self.exp["refs"][0])

    def test_disabled_by_mod_removed(self):
        self.assertNotIn("000102:Skyrim.esm", self.by)
        self.assertEqual(self.out["lighting_overlay"]["removed"], ["000102:Skyrim.esm"])

    def test_moved_light_takes_mod_place_and_xrds(self):
        r = self.by["000103:Skyrim.esm"]
        self.assertEqual(r["pos"], [950, 0, 120])
        self.assertEqual(r["light"]["radius"], 256.0 + 44.0)            # the base's radius + the reference's XRDS
        self.assertEqual(r["lighting_overlay"], "Lux.esp")

    def test_mod_lights_added(self):
        self.assertEqual(self.out["lighting_overlay"]["added"], 2)
        flame = self.by["001001:Lux.esp"]
        self.assertEqual(flame["type"], "Light")
        self.assertEqual(flame["light"]["color"], [255, 143, 43])
        self.assertTrue(flame["light"]["flicker"])
        self.assertNotIn("spot", flame["light"])

    def test_shadow_spot_aim_and_cone(self):
        L = self.by["001000:Lux.esp"]["light"]
        s = L["spot"]
        self.assertEqual(s["fov"], 100.0)                              # base FOV + the reference's XLIG FOV offset
        for got, want in zip(s["dir"], (0.0, 0.0, -1.0)):              # rotation (0, -90, 0) degrees: straight down
            self.assertAlmostEqual(got, want, places=3)
        self.assertEqual(s["rot_deg"], [0.0, 270.0, 0.0])
        self.assertAlmostEqual(s["cone_fraction"], (1 - math.cos(math.radians(50))) / 2, places=4)
        self.assertEqual(self.out["lighting_overlay"]["added_spots"], 1)

    def test_cell_takes_template_through_inherits(self):
        lt = self.out["lighting"]
        self.assertEqual(lt["ambient"], [10, 10, 10])                  # inherited (0x1): the template's, not XCLL's 180
        self.assertEqual(lt["directional"], [20, 20, 20])
        self.assertEqual(lt["directional_rotation"], [80, 315])
        self.assertEqual(lt["template"], "206F01:Lux.esp")
        self.assertEqual(lt["image_space"], "0924B3:Lux.esp")

    def test_other_refs_counted(self):
        self.assertEqual(self.out["lighting_overlay"]["other_refs_not_converted"], 3)


class TestSpotCone(unittest.TestCase):
    def spot(self):
        return {"radius": 1500.0, "color": [255, 255, 255], "fade": 1.0,
                "spot": {"fov": 90.0, "dir": [0.0, 0.0, -1.0]}}

    def test_outside_cone_dark(self):
        pos = (0.0, 0.0, 1000.0)
        below = LM.skyrim_point(self.spot(), pos, (0.0, 0.0, 0.0))
        aside = LM.skyrim_point(self.spot(), pos, (1200.0, 0.0, 900.0), n=(-1.0, 0.0, 0.0))
        self.assertGreater(sum(below), 0.0)
        self.assertEqual(aside, (0.0, 0.0, 0.0))

    def test_omni_unchanged(self):
        omni = {"radius": 1500.0, "color": [255, 255, 255], "fade": 1.0}
        self.assertTrue(LM.in_spot(omni, (0, 0, 0), (5, 5, 5)))

    def test_spot_is_not_a_fill_or_shadow_aim(self):
        pts = [(x * 100.0, y * 100.0, 0.0) for x in range(-5, 6) for y in range(-5, 6)]
        self.assertIsNone(LM.fill_split(self.spot(), (0.0, 0.0, 600.0), pts))
        self.assertIsNone(LM.shadow_aim((0, 0, 600), dict(self.spot(), flags=0x1000), [], []))
        self.assertIsNone(LM.light_role({"light": dict(self.spot(), color=[200, 210, 220]), "base_editor_id": "x"}))

    def test_vanilla_shadow_spotlight_is_a_cone_not_a_room_fill(self):
        # 2026-12-04, Sven's FarmSpotlight01 (flag 0x400, 45 degrees, 80 m, fade 1 + 2): as a light over the whole room
        # it became a near-white ambient; with its spot data it is a cone and no fill
        light = {"radius": 5620.0, "color": [247, 244, 242], "fade": 1.0, "ref_fade_delta": 2.0, "flags": 0x401,
                 "fov": 45.0}
        pts = [(x * 100.0, y * 100.0, 0.0) for x in range(-5, 6) for y in range(-5, 6)]
        self.assertIsNotNone(LM.fill_split(light, (0.0, 0.0, 200.0), pts))      # the bug: without "spot"
        sp = LO.spot_data(light, [0.0, 0.0, 0.0], 5.0)
        self.assertEqual(sp["fov"], 50.0)
        self.assertEqual(sp["rot_deg"], [0.0, 0.0, 0.0])
        self.assertAlmostEqual(sp["cone_fraction"], LO.cone_fraction(50.0), places=4)
        self.assertIsNone(LM.fill_split(dict(light, spot=sp), (0.0, 0.0, 200.0), pts))
        self.assertIsNone(LO.spot_data(dict(light, flags=0x1), [0.0, 0.0, 0.0]))   # a point light stays one

    def test_export_marks_vanilla_shadow_spotlights(self):
        src = open(os.path.join(ROOT, "src", "fo4sf", "skyriminterior.py"), encoding="utf-8").read()
        self.assertIn('lightoverlay.spot_data(light, r["rot"]', src)


class TestConverterSwitch(unittest.TestCase):
    def test_overlay_load_and_cell_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ov.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"schema": 1, "plugins": ["Skyrim.esm", "Lux.esp"], "cells": {"TestInn": overlay_cell()},
                           "image_spaces": {"0924B3:Lux.esp": {"editor_id": "Lux_ISHouses"}}}, f)
            ov = LO.load(p)
        self.assertIsNotNone(LO.cell(ov, "testinn"))
        self.assertIsNone(LO.cell(ov, "OtherCell"))
        self.assertIsNone(LO.cell(None, "TestInn"))

    def test_no_flag_no_overlay(self):
        class A:
            lighting_overlay = ""
        self.assertIsNone(MSI.load_overlay(A()))
        exps = [vanilla_export()]
        self.assertIs(MSI.overlaid(exps, None, {}), exps)

    def test_grading_does_not_read_a_mod_formid_as_skyrims(self):
        exps = [{"lighting": {"image_space": "0924B3:Lux.esp"}}]
        skyrim = {0x0924B3: {"editor_id": "NotThisOne"}}
        self.assertEqual(MSI.skyrim_grading(exps, skyrim), {})
        got = MSI.skyrim_grading(exps, skyrim, {"0924B3:Lux.esp": {"editor_id": "Lux_ISHouses"}})
        self.assertEqual(got["editor_id"], "Lux_ISHouses")


if __name__ == "__main__":
    unittest.main()
