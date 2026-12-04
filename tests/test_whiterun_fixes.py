"""Owner's Whiterun test 2026-11-26 (synthetic): land the city's cells hide (XCLC), references Skyrim starts disabled
through their enable parent, and models whose root node carries a transform Skyrim ignores."""
import json
import math
import os
import struct
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts", "terrain"))

from fo4sf import btd, nif as nifmod, skyrimland, skyrimnif, skyrimrefs  # noqa: E402
import make_skyrim_overlay as MSO  # noqa: E402

SP = 100.0 / 128                                    # BTD sample spacing, m


class HiddenLandTests(unittest.TestCase):
    def test_quadrant_order(self):
        self.assertEqual(skyrimland.hidden_quadrants({(5, -2): 0x1}), {(10, -4)})          # SW
        self.assertEqual(skyrimland.hidden_quadrants({(5, -2): 0x8}), {(11, -3)})          # NE
        self.assertEqual(skyrimland.hidden_quadrants({(0, 0): 0x6}), {(1, 0), (0, 1)})     # SE, NW

    def test_mask_keeps_the_edges_of_visible_quadrants(self):
        # samples every 64 units (one per 64 / 70 m); quadrants (0, 0) and (1, 0) hidden, everything else visible
        m = skyrimland.hidden_sample_mask((80, 80), 0.0, 0.0, 64 / 70.0, {(0, 0), (1, 0)})
        self.assertFalse(m[0, 0] or m[0, 5] or m[5, 0])          # x = 0 / y = 0: the edge with visible quadrants
        self.assertTrue(m[5, 5] and m[31, 31])                   # inside quadrant (0, 0)
        self.assertTrue(m[5, 32])                                # x = 2048: between two hidden quadrants
        self.assertFalse(m[32, 5])                               # y = 2048: next to visible (0, 1)
        self.assertFalse(m[5, 64] or m[40, 40])                  # x = 4096 edge; quadrant (1, 1) visible
        self.assertEqual(int(m.sum()), 31 * 63)

    def test_terrain_from_lowers_hidden_quadrants(self):
        rng = np.random.default_rng(5)
        n = 6
        t = btd.Btd(6, -100.0, 900.0, [0x10861], rng.integers(20000, 40000, (n * 128, n * 128), dtype=np.uint16),
                    np.zeros((n * 128, n * 128), np.uint16), np.zeros((n * 2, n * 2, 8), np.uint8))
        with tempfile.TemporaryDirectory() as d:
            src, out = os.path.join(d, "skyrim_all"), os.path.join(d, "city")
            for root in (src, out):
                os.makedirs(os.path.join(root, "Data", "Terrain"))
            with open(os.path.join(src, "Data", "Terrain", "T.btd"), "wb") as fh:
                fh.write(btd.write(t))
            with open(os.path.join(src, "overlays_params.json"), "w") as fh:
                json.dump({"overlays": [{"world": "SKY_Tamriel", "cells_cw": {"x": [-3, 2], "y": [-3, 2]},
                                         "origin_cw_m": [0.0, 0.0], "height_offset_m": 385.0,
                                         "btd_file": "Data/Terrain/T.btd"}]}, fh)
            with open(os.path.join(out, "Data", "Terrain", "C.btd"), "wb") as fh:
                fh.write(btd.write(btd.crop(t, 0, 0, 2, 2)))
            prm = {"overlays": [{"world": "SKY_City", "cells_cw": {"x": [0, 1], "y": [-1, 0]},
                                 "origin_cw_m": [100.0, -100.0], "height_offset_m": 385.0,
                                 "btd_file": "Data/Terrain/C.btd"}]}

            class Land:
                land_hide = {(0, 0): 0x1}                        # Skyrim cell (0, 0), SW quadrant: units 0..2048
            rep = MSO.crop_from(prm, out, src, land=Land(), hidden_depth=15.0)
            cut = btd.read(open(os.path.join(out, "Data", "Terrain", "C.btd"), "rb").read())
        before = btd.crop(t, 3, 2, 2, 2).heights_m()
        diff = before - cut.heights_m()
        # city sample (r, c) at shared metres (c * SP, -100 + r * SP); the quadrant is x, y in (0, 29.26) m
        inside = [(int(100 / SP) + k, k) for k in (2, 10, 30)]
        for r, c in inside:
            self.assertAlmostEqual(diff[r, c], 15.0, delta=0.05)
        self.assertEqual(diff[int(100 / SP) + 10, 0], 0.0)        # x = 0: the edge, kept
        self.assertEqual(diff[int(100 / SP) + 10, 40], 0.0)       # x = 31 m: outside
        self.assertEqual(diff[10, 10], 0.0)                       # y < 0: outside
        self.assertEqual(rep["hidden_land"]["quadrants"], 1)
        self.assertEqual(rep["hidden_land"]["samples"], int((np.abs(diff) > 1).sum()))


class EnableParentTests(unittest.TestCase):
    def test_children_of_a_disabled_parent(self):
        refs = [{"formkey": "A", "disabled": 0x800, "enable_parent": None},           # siege marker, off
                {"formkey": "B", "disabled": 0, "enable_parent": {"reference": "A", "flags": 0}},
                {"formkey": "C", "disabled": 0, "enable_parent": {"reference": "A", "flags": 1}},   # opposite: on
                {"formkey": "D", "disabled": 0, "enable_parent": {"reference": "B", "flags": 0}},   # chain: off
                {"formkey": "E", "disabled": 0, "enable_parent": {"reference": "Z", "flags": 0}},   # unknown parent
                {"formkey": "F", "disabled": 0, "enable_parent": None},
                {"formkey": "G", "disabled": 0, "enable_parent": {"reference": "F", "flags": 1}},   # opposite of on
                {"formkey": "H", "disabled": 0x800, "enable_parent": {"reference": "F", "flags": 0}}]
        self.assertEqual(skyrimrefs.disabled_by_parent(refs), {"B": "A", "D": "B", "G": "F"})

    def test_select_leaves_them_out_and_keeps_the_count(self):
        import contextlib
        import io
        from unittest import mock
        import make_skyrim_objects as so

        def ref(fk, ep=None, disabled=0):
            return {"formkey": fk, "type": "Static", "base_editor_id": "Rock" + fk, "model": f"Rocks\\{fk}.nif",
                    "pos": [100.0, 100.0, 0.0], "rot": [0, 0, 0], "scale": 1.0, "disabled": disabled,
                    "record_flags": disabled, "persistent": False, "exterior_cell": [0, 0], "enable_parent": ep}
        exp = {"schema_version": 2, "refs": [ref("A", disabled=0x800), ref("B", {"reference": "A", "flags": 0}),
                                             ref("C", {"reference": "A", "flags": 1}), ref("D")],
               "deferred_refs": []}
        with tempfile.TemporaryDirectory() as work, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(so, "terrain_overlay",
                                  return_value=({}, {"cell_min": -9, "cell_max": 8, "origin_cw_m": [0, 0]})):
            with open(os.path.join(work, "export.json"), "w") as fh:
                json.dump(exp, fh)
            so.main(["select", "--work", work, "--terrain", work])
            with open(os.path.join(work, "selection.json")) as fh:
                rep = json.load(fh)
            with open(os.path.join(work, "selected.json")) as fh:
                kept = [r["formkey"] for r in json.load(fh)["refs"]]
        self.assertEqual(rep["refs"], 4)                         # the stage step's accounting: every exported one
        self.assertEqual(rep["skip_reasons"].get("disabled_by_parent"), 1)
        self.assertNotIn("B", kept)
        self.assertIn("C", kept)
        self.assertEqual(rep["to_convert"] + rep["skipped"], 4)

    def test_loop_is_left_alone(self):
        refs = [{"formkey": "A", "disabled": 0, "enable_parent": {"reference": "B", "flags": 0}},
                {"formkey": "B", "disabled": 0, "enable_parent": {"reference": "A", "flags": 1}}]
        self.assertEqual(skyrimrefs.disabled_by_parent(refs), {})


def node(children=(), rot=(1, 0, 0, 0, 1, 0, 0, 0, 1), tr=(0, 0, 0), scale=1.0):
    return (struct.pack("<iIiI", -1, 0, -1, 0) + struct.pack("<3f9ff", *tr, *rot, scale) + struct.pack("<i", -1)
            + struct.pack("<I", len(children)) + struct.pack(f"<{len(children)}i", *children) + struct.pack("<I", 0))


class FakeNif:
    def __init__(self, blocks, types):
        self.blocks, self.types = blocks, types

    def type_of(self, i):
        return self.types[i]


class RootTransformTests(unittest.TestCase):
    def test_root_turn_cleared_child_kept(self):
        quarter = (0, 1, 0, -1, 0, 0, 0, 0, 1)                   # WRCastleBridge01's BSFadeNode
        n = FakeNif([node([1], rot=quarter, tr=(5, 0, 0)), node([], rot=quarter)], ["BSFadeNode", "NiNode"])
        out = skyrimnif.clear_root_transform(n)
        self.assertEqual([i for i, _ in out], [0])
        self.assertEqual(out[0][1][1], tuple(float(v) for v in quarter))
        world = nifmod.world_transforms(n)
        t, r, s = world(1)
        self.assertEqual((t, r, s), ((0.0, 0.0, 0.0), tuple(float(v) for v in quarter), 1.0))
        self.assertEqual(len(n.blocks[0]), len(node([1])))
        self.assertEqual(skyrimnif.clear_root_transform(n), [])  # identity now: nothing to do


def shape(positions, triangles, translation=(0, 0, 0)):
    return nifmod.Fo4Shape(name=b"WATER", translation=translation, rotation=(1, 0, 0, 0, 1, 0, 0, 0, 1), scale=1.0,
                           shader_ref=0, alpha_ref=-1, skin_ref=-1, positions=positions, uvs=[], normals=[], tangents=[],
                           colors=[], triangles=triangles, skinned=False)


class WaterTests(unittest.TestCase):
    def test_squares_stay_inside_the_footprint(self):
        from fo4sf import skyrimconvert as sc
        # an L: 1024 x 512 plus 512 x 512 on top of its left half, at z 100 (+ the shape's own 16)
        pts = [(0, 0, 100), (1024, 0, 100), (1024, 512, 100), (512, 512, 100), (512, 1024, 100), (0, 1024, 100)]
        tris = [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)]
        w = sc.water_squares(shape(pts, tris, translation=(0, 0, 16)))
        self.assertEqual(w["z"], 116.0)
        self.assertGreater(w["covered"] / (1024 * 512 + 512 * 512), 0.97)   # the inner corner falls between grid lines
        for cx, cy, side in w["squares"]:
            for x in (cx - side / 2, cx + side / 2):
                for y in (cy - side / 2, cy + side / 2):
                    inside_l = (0 <= x <= 1024 and 0 <= y <= 512) or (0 <= x <= 512 and 0 <= y <= 1024)
                    self.assertTrue(inside_l, (cx, cy, side))
        self.assertGreater(max(sq[2] for sq in w["squares"]), 480.0)       # the largest square: most of 512

    def test_pieces_follow_the_reference(self):
        import make_skyrim_objects as so
        bases = [{"key": "pool", "edid": "SKY_Pool"}]
        items = {"pool": {"water": [{"z": 70.0, "squares": [[140.0, 0.0, 1120.0]]},
                                    {"sloped": True, "material": "Materials\\W.mat"}]}}
        placed = [{"src": "A", "base": 0, "pos": [10.0, 20.0, 5.0], "rot": [0.0, 0.0, math.pi / 2], "scale": 2.0,
                   "disabled": False},
                  {"src": "B", "base": 0, "pos": [0.0, 0.0, 0.0], "rot": [0.5, 0.0, 0.0], "scale": 1.0,
                   "disabled": False}]
        objects = {"bases": [{"edid": "SKY_Pool", "model": "m.nif"}], "refs": []}
        rep = so.model_water(objects, bases, placed, items, -9, 8, overlap=1.0)
        self.assertEqual((rep["pieces"], rep["refs"], rep["tilted"], rep["sloped"]), (1, 1, 1, 2))
        self.assertEqual(objects["bases"][1]["vanilla"], "039FD6")
        r = objects["refs"][0]
        # (140, 0, 70) units x scale 2 = (4, 0, 2) m, turned a quarter clockwise (Bethesda z): +x -> -y
        self.assertAlmostEqual(r["pos"][0], 10.0, places=4)
        self.assertAlmostEqual(r["pos"][1], 16.0, places=4)
        self.assertAlmostEqual(r["pos"][2], 7.0, places=4)
        self.assertAlmostEqual(r["scale"], 1120 * 2 / 70 / 16, places=4)   # 32 m of water from a 16 m piece
        self.assertEqual(r["rot"][:2], [0.0, 0.0])

    def test_water_models_ride_on_their_references(self):
        import make_skyrim_objects as so
        bases = [{"key": "pool", "edid": "SKY_Pool", "source": "pool.nif"}, {"key": "rock", "edid": "SKY_Rock"}]
        items = {"pool": {"water_model": {"model": "skyrim\\pool_water.nif", "bounds": [[-1, -1, 0], [1, 1, 0]]}},
                 "rock": {}}
        placed = [{"src": "A", "base": 0, "cell": [1, 2], "pos": [10.0, 20.0, 5.0], "rot": [0.0, 0.0, 1.0],
                   "scale": 2.0, "disabled": False},
                  {"src": "B", "base": 0, "cell": [3, 4], "pos": [1.0, 2.0, 3.0], "rot": [0.0, 0.0, 0.0],
                   "scale": 1.0, "disabled": True},
                  {"src": "C", "base": 1, "cell": [0, 0], "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0],
                   "scale": 1.0, "disabled": False},
                  {"src": "A#spin", "spin_of": "A", "base": 0, "cell": [1, 2], "pos": [0, 0, 0], "rot": [0, 0, 0],
                   "scale": 1.0}]
        objects = {"bases": [{"edid": "SKY_Pool"}, {"edid": "SKY_Rock"}], "refs": []}
        rep = so.model_water_exact(objects, bases, placed, items, water_type="0560D0")
        self.assertEqual((rep["bases"], rep["refs"]), (1, 2))
        wb = objects["bases"][2]
        # the fountain's shallow water by default (owner: the lake piece's splash too strong in shallow water)
        self.assertEqual((wb["edid"], wb["model"], wb["water_template"], wb["water_type"]),
                         ("SKY_Pool_Water", "skyrim\\pool_water.nif", "03084F", "0560D0"))
        again = {"bases": [{"edid": "SKY_Pool"}, {"edid": "SKY_Rock"}], "refs": []}
        so.model_water_exact(again, bases, placed, items, template="039FD6")
        self.assertEqual(again["bases"][2]["water_template"], "039FD6")
        self.assertNotIn("water_type", again["bases"][2])
        a, b = objects["refs"]
        self.assertEqual((a["base"], a["pos"], a["rot"], a["scale"], a["cell"]),
                         (2, [10.0, 20.0, 5.0], [0.0, 0.0, 1.0], 2.0, [1, 2]))
        self.assertTrue(b["disabled"])

    def test_water_material_is_vanillas(self):
        from fo4sf import sfnif, skyrimconvert as sc
        # vanilla Water\Water16m.nif: NiIntegerExtraData "MaterialID" 0xA456F487 next to WaterPlaceholder.mat
        self.assertEqual(sfnif.material_id(sc.WATER_MATERIAL), 0xA456F487)

    def test_water_volume_is_a_box_under_the_surface(self):
        from fo4sf import sfcollision, skyrimconvert as sc
        from test_collision import fake_template
        # a 1024 x 512 unit surface at z 70 units (1 m), offset by its shape translation
        s = shape([(0, 0, 70), (1024, 0, 70), (1024, 512, 70), (0, 512, 70)], [(0, 1, 2), (0, 2, 3)],
                  translation=(-512.0, 0.0, 0.0))
        c, h = sfcollision.read_box(sc.water_volume([s], fake_template(), depth_m=1.5))
        for got, want in zip(c + h, (0.0, 256 / 70, 1.0 - 0.75, 512 / 70, 256 / 70, 0.75)):
            self.assertAlmostEqual(got, want, places=4)
        self.assertIsNone(sc.water_volume([], fake_template()))

    def test_water_type_per_model(self):
        import make_skyrim_objects as so
        spec = so.WATER_TYPE_PROBE
        self.assertEqual(so.water_type_for(spec, "skyrim\\...\\wrwaterpool01_water.nif"), "0560CF")
        self.assertEqual(so.water_type_for(spec, "skyrim\\...\\WRTreeCircleWater01_water.nif"), "062BE5")
        self.assertEqual(so.water_type_for(spec, "skyrim\\clutter\\horsetrough01_water.nif"), "0560D0")
        self.assertEqual(so.water_type_for("", "x"), "")
        self.assertEqual(so.water_type_for("0560CF", "x"), "0560CF")
        # owner 2026-11-27: the upper pool's WaterOceanDark everywhere, the Gildergreen ring kept
        city = so.WATER_TYPE_NAMED["city"]
        self.assertEqual(so.water_type_for(city, r"skyrim\...\wrwaterpool01_water.nif"), "0560D0")
        self.assertEqual(so.water_type_for(city, r"skyrim\...\water1024_water.nif"), "0560D0")
        self.assertEqual(so.water_type_for(city, r"skyrim\...\WRTreeCircleWater01_water.nif"), "062BE5")
        self.assertIs(so.WATER_TYPE_NAMED["probe"], so.WATER_TYPE_PROBE)

    def test_water_effect_soft_edge_only_where_skyrim_is_soft(self):
        from fo4sf import skyrimconvert as sc
        self.assertEqual(sc.water_effect_soft_depth({"flags1": 0xA0000038}), 0.0)   # the streams' foam: none
        self.assertIsNone(sc.water_effect_soft_depth({"flags1": 0xC0000078}))       # the rocks' foam: template's
        calls = []

        class Conv(sc.SkyrimConverter):
            def __init__(self):
                pass

            def flame_material(self, source, **kw):
                calls.append(kw)
                return "m"
        info = {"source": r"textures\effects\FXWhiteWater01.dds", "flags1": 0xA0000038, "controllers": [],
                "vertex_alpha": True}
        import unittest.mock as um
        with um.patch.object(sc.skyrimfire, "effect_shader", return_value=info):
            self.assertEqual(Conv().skyrim_water_effect_material(None, 0), "m")
        self.assertEqual(calls[0]["soft_depth"], 0.0)

    def test_water_effects(self):
        import re
        from fo4sf import exterior, skyrimconvert as sc
        for tex in ("textures\\effects\\FXWhiteWater01.dds", "textures\\effects\\FXfluidTile01.dds"):
            self.assertTrue(re.search(sc.WATER_EFFECT, tex, re.I), tex)
        for tex in ("textures\\effects\\FXFogHeavy.dds", "textures\\effects\\FXFireAtlas02.dds"):
            self.assertFalse(re.search(sc.WATER_EFFECT, tex, re.I), tex)
        fall = {"type": "MovableStatic", "model": "Effects\\FXWaterfallThin256x128.nif"}
        fog = {"type": "MovableStatic", "model": "Effects\\FXFogHeavy01.nif"}
        self.assertEqual(exterior.classify(fall, ("MovableStatic",))[1], "effect")
        self.assertEqual(exterior.classify(fall, ("MovableStatic",), water=True)[0], "convert")
        self.assertEqual(exterior.classify(fog, ("MovableStatic",), water=True)[1], "effect")

    def test_water_planes_are_selected_for_skyrim_only(self):
        from fo4sf import exterior
        r = {"type": "Activator", "model": "Water\\Water1024.nif"}
        self.assertEqual(exterior.classify(r, ("Activator",))[1], "water")
        self.assertEqual(exterior.classify(r, ("Activator",), water=True)[0], "convert")


def float_data(keys):
    return struct.pack("<II", len(keys), 2) + b"".join(struct.pack("<ffff", t, v, 0, 0) for t, v in keys)


def shader_float_controller(nxt, target, interp, var, stop):
    # NiTimeController (next, flags, frequency, phase, start, stop, target) + interpolator + controlled variable
    return struct.pack("<iHffffi", nxt, 104, 1.0, 0.0, 0.0, stop, target) + struct.pack("<iI", interp, var)


class SequenceScrollTests(unittest.TestCase):
    def test_scroll_from_a_controller_sequence(self):
        from fo4sf import skyrimfire
        # WRRapidRocks01's foam: the shader's V Offset controller holds a blend interpolator; the keys (0 -> -1 over
        # 5.333 s) are on the NiControllerSequence's interpolator for that controller
        blocks = [
            shader_float_controller(-1, 6, 1, 8, 5.333),              # 0: V Offset, blend interpolator
            b"\0" * 10,                                                # 1: NiBlendFloatInterpolator
            struct.pack("<fi", -3.4e38, 3),                            # 2: NiFloatInterpolator -> 3
            float_data([(0.0, 0.0), (5.333, -1.0)]),                   # 3: NiFloatData
            struct.pack("<iII", 0, 1, 0) + struct.pack("<iiB5i", 2, 0, 0, 0, 0, 0, 0, -1)
            + struct.pack("<fiIfffii", 1.0, -1, 0, 1.0, 0.0, 5.333, -1, -1) + struct.pack("<H", 0),  # 4: sequence
        ]
        n = FakeNif(blocks, ["BSEffectShaderPropertyFloatController", "NiBlendFloatInterpolator",
                             "NiFloatInterpolator", "NiFloatData", "NiControllerSequence"])
        self.assertEqual(skyrimfire.sequence_interpolators(n), {0: 2})
        ctrls = skyrimfire.controllers(n, 0)
        self.assertEqual((ctrls[0]["variable"], ctrls[0]["interpolator"]), ("V Offset", "NiFloatInterpolator"))
        self.assertEqual(skyrimfire.uv_scroll(ctrls), ("V", -1.0, 5.333))

    def test_no_sequence_no_scroll(self):
        from fo4sf import skyrimfire
        n = FakeNif([shader_float_controller(-1, 6, 1, 8, 5.333), b"\0" * 10],
                    ["BSEffectShaderPropertyFloatController", "NiBlendFloatInterpolator"])
        self.assertIsNone(skyrimfire.uv_scroll(skyrimfire.controllers(n, 0)))


class SlopedWaterTests(unittest.TestCase):
    def test_sloped_water_is_the_wind_falls_lit_sheet(self):
        from fo4sf import skyrimconvert as sc
        calls = []

        class Conv:
            def skyrim_material(self, *args):
                calls.append(args)
                return "materials\\skyrim\\effects\\fxwatertile01_x.mat"
        self.assertEqual(sc.SkyrimConverter.sloped_water_material(Conv()),
                         "materials\\skyrim\\effects\\fxwatertile01_x.mat")
        # WRTerWind01Waterfall01.nif "WATER": FXwaterTile01 + FXwaterTile02_n, alpha blend (no test), threshold 55
        self.assertEqual(calls, [("textures\\effects\\FXwaterTile01.dds", "textures\\effects\\FXwaterTile02_n.dds",
                                  False, True, 55)])
        self.assertEqual(sc.WATER_DEPTH_M, 1.0)                  # as the fountain's 1 m water

    def test_sloped_water_flows_tinted_and_alpha_blended(self):
        from fo4sf import skyrimconvert as sc
        calls = []

        class Conv(sc.SkyrimConverter):
            def __init__(self):
                pass

            def flame_material(self, source, **kw):
                calls.append((source, kw))
                return "materials\\skyrim\\effects\\fxwatertile01_x.mat"

        class Src:
            def type_of(self, i):
                return "BSLightingShaderProperty"
        sheet = nifmod.Fo4Shape(**{f.name: None for f in __import__("dataclasses").fields(nifmod.Fo4Shape)})
        sheet = __import__("dataclasses").replace(sheet, shader_ref=-1)
        self.assertEqual(Conv().sloped_flow_material(Src(), sheet, [sheet]), "materials\\skyrim\\effects\\fxwatertile01_x.mat")
        source, kw = calls[0]
        self.assertEqual(source, "textures\\effects\\FXwaterTile01.dds")
        # the Wind District fall's own vertex tint on this texture; alpha-blended so it can darken; no foam: no scroll
        self.assertEqual(sc.SLOPED_WATER_FALL_TINT, (70 / 255, 102 / 255, 110 / 255))
        # owner: "slightly more white than blue": half way to white
        self.assertEqual(kw["tint"], (0.6373, 0.7, 0.7157))
        self.assertEqual((kw["blend"], kw["kind"], kw["soft_depth"], kw["vertex_color"], kw["scroll"]),
                         ("AlphaBlend", "water", 0.0, True, None))

    def test_sloped_sheet_vertex_alpha_raised_to_the_falls_level(self):
        from fo4sf import skyrimconvert as sc
        import dataclasses
        names = [f.name for f in dataclasses.fields(nifmod.Fo4Shape)]
        s = nifmod.Fo4Shape(**{n: None for n in names})
        s = dataclasses.replace(s, colors=[(255, 255, 255, 0), (255, 255, 255, 20), (200, 210, 220, 50),
                                           (255, 255, 255, 100)])
        out = sc.sloped_sheet_alpha(s)
        # the stairs stream's mean 20 / max 50 -> about the Wind District fall's mean 79; RGB kept, clamped at 255
        self.assertEqual(out.colors, [(255, 255, 255, 0), (255, 255, 255, 80), (200, 210, 220, 200),
                                      (255, 255, 255, 255)])
        bare = dataclasses.replace(s, colors=[])
        self.assertIs(sc.sloped_sheet_alpha(bare), bare)        # no vertex colours: unchanged
        # a sheet stream's foam raised to the stairs' foam mean (138), never lowered
        foam = dataclasses.replace(s, colors=[(200, 200, 200, 0), (200, 200, 200, 69), (200, 200, 200, 129)])
        self.assertEqual([c[3] for c in sc.raise_alpha_mean(foam).colors], [0, 144, 255])   # mean 66: x 138 / 66
        # the flow layer scrolls with its foam at the same ground speed: one sheet V unit spans 1000 units of ground, one
        # foam unit 500; the foam moves 500 units in 4 s, so the sheet's loop takes 8 s (period x g_foam / g_sheet)
        pts = [(0.0, y, 0.0) for y in (0.0, 100.0)] + [(10.0, y, 0.0) for y in (0.0, 100.0)]
        base = dataclasses.replace(s, positions=pts, rotation=(1, 0, 0, 0, 1, 0, 0, 0, 1), scale=1.0)
        sheet = dataclasses.replace(base, uvs=[(0.0, p[1] * 0.001) for p in pts])
        foam_uv = dataclasses.replace(base, uvs=[(0.0, p[1] * 0.002) for p in pts])
        self.assertEqual(sc.sheet_scroll(sheet, foam_uv, ("V", -1.0, 4.0)), ("V", -1.0, 8.0))
        against = dataclasses.replace(base, uvs=[(0.0, -p[1] * 0.002) for p in pts])
        self.assertEqual(sc.sheet_scroll(sheet, against, ("V", -1.0, 4.0)), ("V", 1.0, 8.0))
        self.assertEqual(sc.sheet_scroll(sheet, None, ("V", -1.0, 4.0)), ("V", -1.0, 4.0))
        # sheet and foam lifted 5 cm straight up in the model (3.5 Skyrim units), through the shape's own transform
        up = sc.lift_shape(base)
        self.assertEqual([p[2] for p in up.positions], [3.5] * 4)
        tilted = dataclasses.replace(base, rotation=(1, 0, 0, 0, 0, -1, 0, 1, 0), scale=0.5)   # local y is world z
        moved = sc.lift_shape(tilted)
        world_z = [0.5 * (0 * p[0] + 1 * p[1] + 0 * p[2]) for p in moved.positions]
        world_z0 = [0.5 * p[1] for p in tilted.positions]
        self.assertEqual([round(a - b, 6) for a, b in zip(world_z, world_z0)], [3.5] * 4)
        strong = dataclasses.replace(s, colors=[(1, 2, 3, 140), (1, 2, 3, 150)])
        self.assertIs(sc.raise_alpha_mean(strong), strong)
        self.assertIs(sc.raise_alpha_mean(bare), bare)


class InteriorLookTests(unittest.TestCase):
    """Whiterun's interiors (owner 2026-11-29): rugs flickering, lights looking like spotlights."""

    def test_decal_layers_are_found_and_lifted_along_their_normals(self):
        import dataclasses
        from fo4sf import skyrimconvert as sc

        def shader(flags1, n_extra=0):
            return struct.pack("<iiI", 0, 0, n_extra) + bytes(4 * n_extra) + struct.pack("<iI", -1, flags1)
        n = FakeNif([shader(0x8E400308), shader(0x82400300), shader(0x08000000, 2), b""],
                    ["BSLightingShaderProperty"] * 3 + ["BSEffectShaderProperty"])
        self.assertEqual([skyrimnif.decal(n, i) for i in (0, 1, 2, 3, -1)], [True, False, True, False, False])
        # a rug's pattern (normal up) 5 mm up; a wall trim (normal +x) 5 mm out; the shape's scale undone
        pts = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 10.0, 0.0)]
        rug = nifmod.Fo4Shape(b"rug", (0, 0, 0), (1, 0, 0, 0, 1, 0, 0, 0, 1), 0.5, 0, -1, -1, pts, [], [(0, 0, 2.0)] * 3,
                              [], [], [(0, 1, 2)], False)
        self.assertEqual([round(p[2], 6) for p in sc.lift_along_normals(rug).positions], [0.7] * 3)   # 0.35 units / 0.5
        wall = dataclasses.replace(rug, scale=1.0, normals=[(1.0, 0.0, 0.0)] * 3)
        self.assertEqual([round(p[0] - q[0], 6) for p, q in zip(sc.lift_along_normals(wall).positions, pts)], [0.35] * 3)
        bare = dataclasses.replace(rug, normals=[])
        self.assertIs(sc.lift_along_normals(bare), bare)

    def test_matched_lumens_keep_the_reference_and_dim_small_lights(self):
        from unittest import mock
        from fo4sf import lightmodel as LM
        # the rule as built until the flat lights (distance attenuation on, window exponent 2)
        patches = mock.patch.multiple(LM, SF_DISTANCE_ATTENUATION=True, SF_RADIUS_EXPONENT=2.0)
        patches.start()
        self.addCleanup(patches.stop)
        self.assertAlmostEqual(LM.match_scale({"radius": 560, "fade": 1.0}, 4.0), 1.0, places=6)   # 8 m, 4 m away
        small = LM.match_scale({"radius": 203, "fade": 1.5}, 1.5)      # Whiterun's median light: 2.9 m, fade 1.5
        self.assertAlmostEqual(small, 0.482, places=3)                 # the rule before gave it 3x (fade x the 2x fit)
        self.assertLess(LM.match_scale({"radius": 203, "fade": 0.5}, 1.5), small / 8)   # fade under 1 now counts
        self.assertAlmostEqual(LM.match_scale({"radius": 203, "fade": 1.0, "ref_fade_delta": 0.5}, 1.5), small,
                               places=6)                               # the reference's XLIG fade offset adds
        self.assertAlmostEqual(LM.match_scale({"radius": 203, "fade": 1.5}, None),        # no objects: half the radius
                               LM.match_scale({"radius": 203, "fade": 1.5}, 203 / 70 / 2), places=6)
        self.assertGreater(LM.match_scale({"radius": 1120, "fade": 1.0}, 8.0), 3)       # a big light still gets more
        self.assertEqual(LM.match_scale({"radius": 70, "fade": 0.05}, 0.9), LM.MATCH_LIMITS[0])
        # Skyrim's seen light: gamma 2.2 of fade x the quadratic window up to 1, linear above (fade 3 near the light),
        # nothing at or past the radius
        self.assertAlmostEqual(LM.skyrim_seen(4.0, 8.0), 0.75 ** 2.2, places=9)
        self.assertAlmostEqual(LM.skyrim_seen(4.0, 8.0, 3.0), 2.25, places=9)
        self.assertEqual(LM.skyrim_seen(8.0, 8.0), 0.0)
        # Whiterun's fade-3 fill lights stay near the old rule's lumens (11 m, objects 5.1 m away: 6.8x, was about 7.4x);
        # the Underforge's XLIG offset +12.26 is held at fade 3
        self.assertAlmostEqual(LM.match_scale({"radius": 770, "fade": 3.0}, 5.1), 6.62, places=2)
        self.assertEqual(LM.match_scale({"radius": 259, "fade": 1.0, "ref_fade_delta": 12.26}, 2.02),
                         LM.match_scale({"radius": 259, "fade": 3.0}, 2.02))
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('Setting(cell, "LIGHT_RULE", "match") == "match" && F("match_scale", -1f) > 0f', cs)

    def test_flat_lights_keep_the_reference_illuminance_and_light_the_corners(self):
        from fo4sf import lightmodel as LM
        self.assertFalse(LM.SF_DISTANCE_ATTENUATION)
        # no inverse square: the light right at the source is no brighter than its window; the window is the shape,
        # the shader's saturate(1 - (d/R)^(2e))^2 (e 1: (1 - (d/R)^2)^2), over SF_FLAT_D2 1 (measured: 11x at 3 m)
        self.assertEqual(LM.SF_FLAT_D2, 1.0)
        self.assertAlmostEqual(LM.starfield_falloff(0.1, 4.0), (1 - (0.1 / 4) ** 2) ** 2, places=9)
        self.assertAlmostEqual(LM.starfield_falloff(2.0, 4.0), 0.5625, places=9)
        self.assertEqual(LM.starfield_falloff(4.0, 4.0), 0.0)
        self.assertAlmostEqual(LM.sf_window(4.0, 8.0, 4), (1 - 0.5 ** 8) ** 2, places=9)
        # the calibrated path with the inverse square is unchanged
        self.assertAlmostEqual(LM.starfield_falloff(4.0, 8.0, 4, True), (1 - 0.5 ** 4) / (16 + 1.8), places=9)
        # the reference light (8 m, fade 1) gets the lumens that give its measured illuminance at 4 m
        want = LM.starfield_falloff(4.0, 8.0, attenuation=True) / LM.starfield_falloff(4.0, 8.0)
        self.assertAlmostEqual(LM.match_scale({"radius": 560, "fade": 1.0}, 4.0), want, places=6)
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8-sig") as fh:
            cs = fh.read()
        # flag 64, not Mutagen's DisableDistanceAttenuation (128: measured, no change on an omni)
        self.assertIn("const Light.Flag NoDistanceAttenuation = (Light.Flag)64;", cs)
        self.assertIn('if (distAtt == "off") nl.Flags |= NoDistanceAttenuation;', cs)
        self.assertNotIn("Light.Flag.DisableDistanceAttenuation", cs)

    def test_a_light_that_fills_the_room_becomes_ambient_and_a_smaller_light(self):
        from fo4sf import lightmodel as LM
        # a hearth light (11 m, fade 2) at the origin; twenty objects 0.5 .. 10 m away along x
        pts = [(70.0 * (0.5 * k), 0.0, 0.0) for k in range(1, 21)]
        hearth = {"radius": 770, "fade": 2.0, "color": [255, 255, 255]}
        sp = LM.fill_split(hearth, (0.0, 0.0, 0.0), pts)
        self.assertEqual(sp["cover"], 1.0)
        far = sp["far_m"]
        self.assertEqual(far, 9.5)                                     # the 90 % distance of the objects inside
        # Skyrim's light splits exactly: even part + the smaller light (radius far, fade 2 (far / r)^2), 3 m away
        r, d = 11.0, 3.0
        even = 2.0 * (1 - (far / r) ** 2)
        rest = sp["fade"] * (1 - (d / far) ** 2)
        self.assertAlmostEqual(even + rest, 2.0 * (1 - (d / r) ** 2), places=3)
        self.assertAlmostEqual(sp["radius"], far * 70, places=2)
        # the ambient: the even part x the mean N.L, gamma 2.2 under 1
        self.assertAlmostEqual(sp["ambient"][0], (even * LM.FILL_NDL) ** 2.2, places=4)
        self.assertLess(sp["match_m"], far / 2)                       # its lumens matched near the hearth
        # not fills: a small light, a light that reaches few objects, a light that is off by default
        self.assertIsNone(LM.fill_split(dict(hearth, radius=350), (0.0, 0.0, 0.0), pts))
        self.assertIsNone(LM.fill_split(hearth, (70.0 * 20, 0.0, 0.0), pts))
        self.assertIsNone(LM.fill_split(dict(hearth, off_by_default=True), (0.0, 0.0, 0.0), pts))
        self.assertIsNone(LM.fill_split(hearth, (0.0, 0.0, 0.0), pts[:LM.FILL_MIN_POINTS - 1]))   # too few objects
        # the cube: the cell's ambient plus the fills' at FILL_ENV_SCALE
        self.assertEqual(LM.fill_env([0.1, 0.2, 0.0]), (7.5, 15.0, 0.0))

    def test_plugin_cell_moves_the_fill_into_the_cube(self):
        from fo4sf import skyriminterior
        sys.path.insert(0, os.path.join(REPO, "scripts", "interior"))
        import make_skyrim_interior as MSI
        objs = [{"formkey": f"{k:06X}:Skyrim.esm", "type": "Static", "base_editor_id": "Chair", "model": "chair.nif",
                 "pos": [70.0 * (0.5 * k), 0.0, 0.0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0}
                for k in range(1, 21)]
        light = {"formkey": "000100:Skyrim.esm", "type": "Light", "base_editor_id": "WRFireLightShadow01", "model": "",
                 "pos": [0.0, 0.0, 0.0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0,
                 "light": {"radius": 770, "fade": 2.0, "color": [216, 170, 101]}}
        switched = dict(light, formkey="000101:Skyrim.esm", disabled=1)
        lighting = {"ambient": [57, 53, 49], "directional_ambient": None}
        export = {"cell": "House", "refs": objs + [light, switched], "lighting": lighting, "navmeshes": []}
        cell = skyriminterior.plugin_cell(export, objs)
        lit = {r["formkey"]: r["light"] for r in cell["refs"] if r["type"] == "Light"}
        self.assertEqual(lit["000100:Skyrim.esm"]["skyrim_radius"], 770)
        self.assertLess(lit["000100:Skyrim.esm"]["radius"], 770)
        self.assertIn("match_scale", lit["000100:Skyrim.esm"])
        self.assertNotIn("fill", lit["000101:Skyrim.esm"])             # a switched light keeps its point light
        self.assertEqual(cell["fill_ambient"], lit["000100:Skyrim.esm"]["fill"]["ambient"])
        self.assertEqual(light["light"]["radius"], 770)                 # the export is not changed
        with tempfile.TemporaryDirectory() as work:
            MSI.write_ambient_cube(work, cell)
        from fo4sf import lightmodel as LM
        base = LM.ambient_env(lighting, cell["light_scale"])
        self.assertEqual(cell["env_ambient"], [round(a + b, 5) for a, b in zip(base, cell["env_fill"])])
        self.assertGreater(cell["env_fill"][0], 0.0)


    def test_lights_against_a_surface_move_into_the_room(self):
        from fo4sf import lightmodel as LM, skyriminterior
        # a 6 m x 6 m x 4 m box room (metres), walls facing in
        c = [(x, y, z) for x in (0.0, 6.0) for y in (0.0, 6.0) for z in (0.0, 4.0)]
        idx = {v: i for i, v in enumerate(c)}
        def quad(a, b, cc, d):
            return [(idx[a], idx[b], idx[cc]), (idx[a], idx[cc], idx[d])]
        tris = []
        for x in (0.0, 6.0):
            tris += quad((x, 0, 0), (x, 6, 0), (x, 6, 4), (x, 0, 4))
        for y in (0.0, 6.0):
            tris += quad((0, y, 0), (6, y, 0), (6, y, 4), (0, y, 4))
        for z in (0.0, 4.0):
            tris += quad((0, 0, z), (6, 0, z), (6, 6, z), (0, 6, z))
        pts, tris = np.asarray(c, float), np.asarray(tris, int)
        near_wall = [0.03 * 70, 3 * 70, 2 * 70]                   # 3 cm from the x = 0 wall
        new, moved, before, after = LM.clear_of_surfaces(near_wall, 3.5, pts, tris)
        self.assertAlmostEqual(before, 0.03, places=2)
        self.assertGreaterEqual(after, min(LM.CLEAR_MAX_M, LM.CLEAR_FRAC * 3.5) - 0.01)
        self.assertGreater(new[0] / 70, 1.0)                     # moved off the wall, into the room
        self.assertAlmostEqual(new[1] / 70, 3.0, places=1)
        # a light in the middle, a candle by the wall: unchanged
        self.assertEqual(LM.clear_of_surfaces([210, 210, 140], 3.5, pts, tris)[1], 0.0)
        self.assertEqual(LM.clear_of_surfaces(near_wall, 1.8, pts, tris)[1], 0.0)
        # plugin_cell moves it before fitting its lumens, keeps Skyrim's position; the export is not changed
        light = {"formkey": "000100:Skyrim.esm", "type": "Light", "base_editor_id": "WRWindowFill", "model": "",
                 "pos": list(near_wall), "rot": [0, 0, 0], "scale": 1.0, "disabled": 0,
                 "light": {"radius": 245, "fade": 1.5, "color": [205, 218, 217]}}
        export = {"cell": "Room", "refs": [light], "lighting": {"ambient": [57, 53, 49]}, "navmeshes": []}
        cell = skyriminterior.plugin_cell(export, [], geometry=(pts, tris))
        L = cell["refs"][0]
        self.assertEqual(L["light"]["skyrim_pos"], near_wall)
        self.assertGreater(L["pos"][0], 70)
        self.assertIn("match_scale", L["light"])
        self.assertEqual(light["pos"], near_wall)
        with open(os.path.join(REPO, "scripts", "interior", "make_skyrim_interior.py"), encoding="utf-8-sig") as fh:
            msi = fh.read()
        self.assertIn('"LIGHT_COLOUR_GEL_MIRED": "30"', msi)
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8-sig") as fh:
            self.assertIn("ColourGel(cr, cg, cb, gelMired)", fh.read())

    def test_shadow_lights_become_aimed_shadow_spotlights(self):
        # 2026-11-30 (owner: "Yes, try shadows"): Skyrim's Omni Shadow lights (flag 0x1000) as Starfield shadow
        # spotlights, aimed away from the nearer of floor and ceiling
        from fo4sf import lightmodel as LM, skyriminterior
        c = [(x, y, z) for x in (0.0, 6.0) for y in (0.0, 6.0) for z in (0.0, 4.0)]
        idx = {v: i for i, v in enumerate(c)}
        tris = []
        for z in (0.0, 4.0):                                       # floor and ceiling of a 6 x 6 x 4 m room
            a, b, cc, d = (0, 0, z), (6, 0, z), (6, 6, z), (0, 6, z)
            tris += [(idx[a], idx[b], idx[cc]), (idx[a], idx[cc], idx[d])]
        pts, tris = np.asarray(c, float), np.asarray(tris, int)
        chandelier = {"flags": 0x3009, "radius": 400}              # flicker + omni shadow + portal-strict
        hearth = {"flags": 0x1009, "radius": 500}
        candle = {"flags": 0x2009, "radius": 200}                  # no shadow
        self.assertEqual(LM.shadow_aim([210, 210, 3.6 * 70], chandelier, pts, tris)["aim"], "down")
        low = LM.shadow_aim([210, 210, 0.5 * 70], hearth, pts, tris)
        self.assertEqual(low["aim"], "up")
        self.assertAlmostEqual(low["floor_m"], 0.5, places=2)
        self.assertAlmostEqual(low["ceiling_m"], 3.5, places=2)
        self.assertEqual(LM.shadow_aim([210, 210, 2.0 * 70], hearth, pts, tris)["aim"], "down")   # 2 m up: hangs
        self.assertIsNone(LM.shadow_aim([210, 210, 2.0 * 70], candle, pts, tris))
        refs = [{"formkey": f"00010{i}:Skyrim.esm", "type": "Light", "base_editor_id": n, "model": "",
                 "pos": [210, 210, h * 70], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0,
                 "light": dict(L, fade=1.0, color=[216, 170, 101])}
                for i, (n, L, h) in enumerate((("Chandelier", chandelier, 3.6), ("Hearth", hearth, 0.5),
                                               ("Candle", candle, 1.0)))]
        export = {"cell": "Room", "refs": refs, "lighting": {"ambient": [57, 53, 49]}, "navmeshes": []}
        cell = skyriminterior.plugin_cell(export, [], geometry=(pts, tris))
        aims = {r["base_editor_id"]: r["light"].get("shadow_spot") for r in cell["refs"]}
        self.assertEqual(aims, {"Chandelier": "down", "Hearth": "up", "Candle": None})
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8-sig") as fh:
            ps = fh.read()
        for s in ('SetProp(nl, "Type", "ShadowSpotlight")', '"SHADOW_LIGHTS", "spot"', 'spot == "down" ? 1.5 * Math.PI : 0.5 * Math.PI'):
            self.assertIn(s, ps)

    def test_starfield_rig_lights_a_room_like_the_lodge(self):
        # 2026-12-01 (owner: "Yes, Dragonsreach first"): a room lit by Starfield kit lights solved to Skyrim's light on
        # its floor and walls (lightmodel.starfield_rig), not by its converted Skyrim lights
        from fo4sf import exterior as EX, lightmodel as LM, skyriminterior
        W, D, H = 9.0, 6.0, 4.0                                        # a closed 9 x 6 x 4 m box
        c = [(x, y, z) for x in (0.0, W) for y in (0.0, D) for z in (0.0, H)]
        idx = {v: i for i, v in enumerate(c)}

        def quad(a, b, cc, d):
            return [(idx[a], idx[b], idx[cc]), (idx[a], idx[cc], idx[d])]
        tris = (quad((0, 0, 0), (W, 0, 0), (W, D, 0), (0, D, 0)) + quad((0, 0, H), (W, 0, H), (W, D, H), (0, D, H))
                + quad((0, 0, 0), (W, 0, 0), (W, 0, H), (0, 0, H)) + quad((0, D, 0), (W, D, 0), (W, D, H), (0, D, H))
                + quad((0, 0, 0), (0, D, 0), (0, D, H), (0, 0, H)) + quad((W, 0, 0), (W, D, 0), (W, D, H), (W, 0, H)))
        pts, tris = np.asarray(c, float), np.asarray(tris, int)
        statics = [{"formkey": f"00020{i}:Skyrim.esm", "type": "Static", "base_editor_id": "Table", "model": "t.nif",
                    "pos": [x * 70, y * 70, 0.0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0}
                   for i, (x, y) in enumerate(((1, 1), (4.5, 3), (8, 5), (1, 5), (8, 1)))]
        hearth = {"formkey": "000300:Skyrim.esm", "type": "Light", "base_editor_id": "Hearth", "model": "",
                  "pos": [1.5 * 70, 3 * 70, 0.5 * 70], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0,
                  "light": {"flags": 0x1009, "radius": 7 * 70, "fade": 1.5, "color": [216, 170, 101]}}
        lighting = {"ambient": [91, 80, 64]}
        rig = LM.starfield_rig(statics + [hearth], lighting, pts, tris)
        kinds = [r["kind"] for r in rig["lights"]]
        self.assertGreaterEqual(kinds.count("down"), 3)                # 5 columns; the hearth's own glow lights one
        self.assertGreaterEqual(kinds.count("wash"), 1)                # a wall the downlights reach too little
        self.assertEqual(kinds.count("glow"), 1)                       # the hearth itself
        self.assertGreaterEqual(kinds.count("bounce"), 1)              # v2: the ceiling lit from below
        # v2: x RIG_GAIN (3 stops over v1, the audited rooms' lumens per m2): the same room at gain 1 has 1/8 the light
        g0 = LM.RIG_GAIN
        try:
            LM.RIG_GAIN = 1.0
            dim = LM.starfield_rig(statics + [hearth], lighting, pts, tris)
        finally:
            LM.RIG_GAIN = g0
        total = sum(r["lumens"] for r in rig["lights"])
        self.assertGreater(total, 4 * sum(r["lumens"] for r in dim["lights"]))
        near = sum(r["lumens"] for r in rig["lights"] if r["pos"][0] < W / 2 * 70)
        far = sum(r["lumens"] for r in rig["lights"] if r["pos"][0] > W / 2 * 70)
        self.assertGreater(near, far)                                  # the hearth's half: Skyrim's warm end
        for r in rig["lights"]:
            self.assertEqual(r["template"], LM.RIG_TEMPLATES[r["kind"]])
            self.assertTrue(LM.RIG_MIN_LM <= r["lumens"] <= LM.RIG_MAX_LM)
            axis = EX.ref_matrix(r["rot"])
            if r["kind"] == "down":                                    # hung under the ceiling, shining down (+X)
                self.assertAlmostEqual(r["pos"][2], (H - LM.RIG_HANG_M) * 70, delta=1)
                self.assertAlmostEqual(axis[6], -1.0, places=3)
            if r["kind"] == "wash":                                    # shining at a wall (sideways and down)
                self.assertLess(axis[6], 0.0)
                self.assertGreater(abs(axis[0]) + abs(axis[3]), 0.5)
            if r["kind"] == "bounce":                                  # v2: half the 4 m storey up, shining up
                self.assertAlmostEqual(r["pos"][2], H / 2 * 70, delta=1)
                self.assertAlmostEqual(axis[6], 1.0, places=3)
                self.assertLessEqual(r["lumens"], LM.RIG_BOUNCE_MAX_LM)
            self.assertGreater(r["color"][0], r["color"][2])          # warm: red over blue
        for d in ((0, 0, -1), (0.6, -0.6, -0.5), (-1, 0, 0)):          # aim_rotation turns local +X onto d
            m = EX.ref_matrix(LM.aim_rotation(d))
            n = math.sqrt(sum(v * v for v in d))
            for k in range(3):
                self.assertAlmostEqual(m[3 * k], d[k] / n, places=6)
        # plugin_cell: only for a rig room, from the lights as exported
        export = {"cell": "Room", "refs": statics + [hearth], "lighting": lighting, "navmeshes": []}
        self.assertNotIn("sf_rig", skyriminterior.plugin_cell(export, [], geometry=(pts, tris)))
        cell = skyriminterior.plugin_cell(export, [], geometry=(pts, tris), light_rig=True, rig_light_scale=1.0)
        self.assertEqual(len(cell["sf_rig"]["lights"]), len(rig["lights"]))
        sys.path.insert(0, os.path.join(REPO, "scripts", "interior"))
        import make_skyrim_interior as MSI
        self.assertEqual(MSI.RIG_LIGHTING["ENV_AMBIENT"], "0")
        # 2026-12-01 (owner: "Try Dragonsreach"): Dragonsreach off the rig, onto the light lab's fill lights
        self.assertNotIn("WhiterunDragonsreach", MSI.STARFIELD_RIG_CELLS)
        # 2026-12-03 (owner: "not handcrafted per cell"; "Yes, make it automatic"): one fill for every interior, any name
        import types
        self.assertFalse(hasattr(MSI, "FILL_LIGHT_CELLS"))
        self.assertEqual({k: v for k, v in MSI.FILL.items() if k != "lighting"},
                         {"gain": 0.7, "ambient": 15.0, "tone": 1.39, "fill_without_daylight": "low"})
        self.assertEqual(MSI.FILL["lighting"]["SHADOW_LIGHTS"], "hang")      # 2026-12-03: low hearths stay point lights
        no_args = types.SimpleNamespace()
        for name in ("WhiterunDragonsreach", "WhiterunBanneredMare", "WhiterunBreezehome", "RiverwoodSleepingGiantInn",
                     "SomeCaveNobodyListed01"):
            self.assertIs(MSI.fill_for(name, no_args), MSI.FILL)
        self.assertIsNone(MSI.fill_for("WhiterunBreezehome", types.SimpleNamespace(no_fill=True)))
        self.assertEqual(MSI.FILL_OFF_CELLS, {})
        self.assertIn("--no-fill", open(os.path.join(REPO, "scripts", "interior", "make_skyrim_interior.py"),
                                        encoding="utf-8").read())
        fill = skyriminterior.plugin_cell(export, [], geometry=(pts, tris), light_rig=True, rig_light_scale=0.7 / 8,
                                          rig_fill=True)
        self.assertEqual({L["kind"] for L in fill["sf_rig"]["lights"]}, {"fill"})
        # 2026-12-03 (window lights in small rooms): the fill solved without the window lights
        no_day = skyriminterior.plugin_cell(export, [], geometry=(pts, tris), light_rig=True, rig_light_scale=0.7 / 8,
                                            rig_fill=True, rig_fill_without_daylight=True)
        self.assertEqual({L["kind"] for L in no_day["sf_rig"]["lights"]}, {"fill"})
        import tempfile
        with tempfile.TemporaryDirectory() as work:                    # stale rig settings dropped, fill ones set
            os.makedirs(os.path.join(work, "convert"))
            with open(os.path.join(work, "convert", "lighting.json"), "w", encoding="utf-8") as fh:
                json.dump({"WhiterunDragonsreach": dict(MSI.RIG_LIGHTING)}, fh)
            a = types.SimpleNamespace(lighting_template=None, light_merge_m=None)
            e = MSI.write_lighting(work, "WhiterunDragonsreach", a)
        self.assertEqual((e["LIGHT_RIG"], e["LIGHT_RADIUS_EXPONENT"]), ("add", "1"))
        self.assertEqual((e["DAYLIGHT_POWER"], e["DAYLIGHT_COOL_MIRED"], e["HEARTH_POWER"], e["SHADOW_LIGHTS"]),
                         ("1", "40", "1", "hang"))
        self.assertNotIn("ENV_AMBIENT", e)
        self.assertNotEqual(e.get("CELL_AMBIENT"), "template")
        with tempfile.TemporaryDirectory() as work:                    # --no-fill on a rebuild: the fill settings go
            a = types.SimpleNamespace(lighting_template=None, light_merge_m=None)
            MSI.write_lighting(work, "WhiterunBreezehome", a)
            e = MSI.write_lighting(work, "WhiterunBreezehome", types.SimpleNamespace(lighting_template=None,
                                                                                    light_merge_m=None, no_fill=True))
        for k in ("LIGHT_RIG", "DAYLIGHT_POWER", "DAYLIGHT_COOL_MIRED", "HEARTH_POWER", "SHADOW_LIGHTS"):
            self.assertNotIn(k, e)
        self.assertEqual(e["LIGHT_RADIUS_EXPONENT"], "1")              # the interior default, not a fill setting
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8-sig") as fh:
            ps = fh.read()
        for s in ('FormKey RigLight(string cell, JsonElement s)', 'var rigMode = Setting(src4, "LIGHT_RIG", "skyrim");',
                  'if (rigLights is JsonElement && rigMode == "starfield") continue;', '"RIG_POWER", "1"'):
            self.assertIn(s, ps)


class EmberTests(unittest.TestCase):
    def test_coal_beds_glow_three_stops_over_not_eight(self):
        # 2026-12-01 (owner's Dragonsreach screenshot): the hearths' coal beds read as white slabs at the hearth's 8 stops
        import re
        from fo4sf import skyrimfire as SF
        for tex in ("textures/effects/FXembers01.dds", r"Textures\Effects\FXwoodBurning.dds"):
            self.assertTrue(re.search(SF.EMBERS_RE, tex, re.I))
            self.assertTrue(SF.is_fire_effect({"source": tex}))
        self.assertFalse(re.search(SF.EMBERS_RE, "textures/effects/fxfireatlas01.dds", re.I))
        self.assertEqual(SF.EMITTANCE["embers"]["ExposureOffset"], "3")
        self.assertEqual(SF.EMITTANCE["hearth"]["ExposureOffset"], "8")
        self.assertIn("embers", SF.EMITTANCE_SCALE)
        with open(os.path.join(REPO, "src", "fo4sf", "skyrimflames.py"), encoding="utf-8") as fh:
            self.assertIn('kind="embers" if re.search(skyrimfire.EMBERS_RE, info["source"], re.I) else "hearth"', fh.read())


class SoundTests(unittest.TestCase):
    def test_skyrim_sound_markers_become_vanilla_ones(self):
        from fo4sf import skyrimsound

        def ref(fk, edid, pos=(0.0, 0.0, 0.0), disabled=0, t="SoundMarker", rot=(0.0, 0.0, 0.0)):
            return {"formkey": fk, "type": t, "base_editor_id": edid, "pos": list(pos), "rot": list(rot),
                    "disabled": disabled}
        refs = [ref("A", "AMBWaterfallSmallLP", (700.0, -1400.0, 70.0), rot=(0.0, 0.0, 1.0)),
                ref("B", "AMBWaterfallSmallLP", (7000.0, 0.0, 0.0)),        # 100 m east: outside cells -1..0
                ref("C", "AMBTavernExteriorLP"),                             # not mapped: stays skipped
                ref("D", "AMBSewerGrateLP"),
                ref("E", "AMBSewerGrateLP", disabled=1),                     # initially disabled
                ref("F", "AMBSewerGrateLP"),                                 # disabled through its enable parent
                ref("G", "AMBSewerGrateLP", t="Static")]
        objects = {"bases": [{"edid": "SKY_Rock"}], "refs": []}
        rep = skyrimsound.place(objects, refs, -1, 0, "SKY_", disabled={"F"})
        self.assertEqual(rep["placed"], {"AMBWaterfallSmallLP": 1, "AMBSewerGrateLP": 1})
        self.assertEqual((rep["outside"], rep["disabled"]), (1, 2))
        self.assertEqual(rep["placed_src"], {"A", "D"})
        self.assertEqual([b.get("vanilla") for b in objects["bases"]], [None, "234F7D", "1E2870"])
        a = objects["refs"][0]
        self.assertEqual((a["base"], a["pos"], a["cell"], a["rot"]), (1, [10.0, -20.0, 1.0], [0, -1], [0.0, 0.0, 1.0]))
        self.assertEqual(len({b["edid"] for b in objects["bases"]}), 3)

    def test_close_sound_markers_are_thinned_larger_first(self):
        from fo4sf import skyrimsound

        def ref(fk, edid, x):
            return {"formkey": fk, "type": "SoundMarker", "base_editor_id": edid, "pos": [x * 70.0, 0.0, 0.0],
                    "rot": [0.0, 0.0, 0.0], "disabled": 0}
        # a stream marker every 5 m, a waterfall among them, and one stream 30 m on
        refs = [ref("S0", "AMBWaterStreamSmallWhiterunLP", 0.0), ref("S1", "AMBWaterStreamSmallWhiterunLP", 5.0),
                ref("W", "AMBWaterfallSmallLP", 10.0), ref("S2", "AMBWaterStreamSmallWhiterunLP", 15.0),
                ref("S3", "AMBWaterStreamSmallWhiterunLP", 40.0)]
        objects = {"bases": [], "refs": []}
        rep = skyrimsound.place(objects, refs, -4, 4, "SKY_")
        self.assertEqual(rep["placed_src"], {"W", "S3"})
        self.assertEqual(rep["thinned"], 3)
        rep = skyrimsound.place({"bases": [], "refs": []}, refs, -4, 4, "SKY_", spacing=0)
        self.assertEqual(len(rep["placed_src"]), 5)


if __name__ == "__main__":
    unittest.main()
