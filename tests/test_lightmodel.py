"""fo4sf.lightmodel, the Skyrim lighting fields it reads (XCLL directional ambient / rotation / fade, LGTM DALC, REFR
XLIG) and scripts/interior/light_audit.py, on synthetic data (2026-11-21, owner: "its inconsistently lit")."""
import math
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "interior"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fo4sf import lightmodel as LM, skyriminterior  # noqa: E402
from test_fo4land import grup, rec  # noqa: E402
import light_audit  # noqa: E402

UP = (0.0, 0.0, 1.0)


def light(radius=700.0, color=(255, 255, 255), fade=1.0, **kw):
    return {"radius": radius, "color": list(color), "fade": fade, **kw}


class RoomRaysTest(unittest.TestCase):
    """2026-12-14 (Bleak Falls: 22 minutes of rays): the indexed ray test gives gearfit.ray_hits' numbers exactly."""

    def test_same_hits_as_every_triangle(self):
        import numpy as np
        from fo4sf import gearfit
        rng = np.random.default_rng(7)
        mid = rng.uniform(-20, 20, (3000, 1, 3))
        pts = (mid + rng.normal(0, 0.8, (3000, 3, 3))).reshape(-1, 3)
        floor = np.array([[-20, -20, -5], [20, -20, -5], [20, 20, -5], [-20, 20, -5]], float)    # flat and large
        tris = np.vstack([np.arange(9000).reshape(-1, 3), [[9000, 9001, 9002], [9000, 9002, 9003]]])
        pts = np.vstack([pts, floor])
        o = rng.uniform(-22, 22, (300, 3))
        d = rng.normal(0, 1, (300, 3))
        d[:60], d[60:120] = [0, 0, -1], [1, 0, 0]
        o[0], d[0] = (0, 0, 0), (0, 0, -1)                         # onto the floor's shared edge
        o[1], d[1] = (5, 5, 900), (0, 0, 1)                        # away from everything
        d /= np.linalg.norm(d, axis=1)[:, None]
        want = gearfit.ray_hits(o, d, pts, tris)
        got = LM.ray_hits(o, d, pts, tris)
        np.testing.assert_array_equal(got, want)
        self.assertGreater(int(np.isfinite(want).sum()), 100)
        self.assertEqual(got[1], math.inf)

    def test_another_room_and_an_empty_one(self):
        import numpy as np
        a = np.array([[0, 0, 0], [4, 0, 0], [0, 4, 0]], float)
        t = np.array([[0, 1, 2]])
        o, d = np.array([[1.0, 1.0, 3.0]]), np.array([[0.0, 0.0, -1.0]])
        self.assertEqual(LM.ray_hits(o, d, a, t)[0], 3.0)
        self.assertEqual(LM.ray_hits(o, d, a + [0, 0, 1.0], t)[0], 2.0)
        self.assertEqual(LM.ray_hits(o, d, a, np.zeros((0, 3), int))[0], math.inf)


class SkyrimPointTest(unittest.TestCase):
    def test_quadratic_window_no_inverse_square(self):
        L = light(radius=700.0, color=(255, 128, 0), fade=1.5)
        half = LM.skyrim_point(L, (0, 0, 350), (0, 0, 0), UP)          # d = r / 2: 1 - 1/4
        self.assertAlmostEqual(half[0], 1.5 * 0.75, places=6)
        self.assertAlmostEqual(half[1], 128 / 255 * 1.5 * 0.75, places=6)
        near = LM.skyrim_point(L, (0, 0, 70), (0, 0, 0), UP)[0]       # d = r / 10
        self.assertAlmostEqual(near / half[0], 0.99 / 0.75, places=6)   # gentle: not 25x as inverse square would be
        self.assertEqual(LM.skyrim_point(L, (0, 0, 700), (0, 0, 0), UP), (0.0, 0.0, 0.0))

    def test_facing_fade_offset_and_off_by_default(self):
        self.assertEqual(LM.skyrim_point(light(), (0, 0, -100), (0, 0, 0), UP), (0.0, 0.0, 0.0))   # light below
        side = LM.skyrim_point(light(), (100, 0, 100), (0, 0, 0), UP)[0]
        top = LM.skyrim_point(light(), (0, 0, 141.42), (0, 0, 0), UP)[0]
        self.assertAlmostEqual(side / top, 2 ** -0.5, places=3)
        self.assertAlmostEqual(LM.skyrim_point(light(fade=1.0, ref_fade_delta=0.5), (0, 0, 350), (0, 0, 0))[0],
                               1.5 * 0.75, places=6)
        self.assertEqual(LM.skyrim_point(light(off_by_default=True), (0, 0, 10), (0, 0, 0)), (0.0, 0.0, 0.0))


class AmbientTest(unittest.TestCase):
    def amb6(self, **over):
        d = {a: [60, 60, 60] for a in LM.AXES}
        d.update(over)
        return d

    def test_uniform_six_colours_are_the_ambient(self):
        a = LM.skyrim_ambient({"directional_ambient": self.amb6()}, UP)
        self.assertAlmostEqual(a[0], 60 / 255, places=6)

    def test_bright_ceiling_lights_upward_faces_more(self):
        lit = {"directional_ambient": self.amb6(**{"z+": [120, 120, 120], "z-": [0, 0, 0]})}
        up = LM.skyrim_ambient(lit, UP)[0]
        down = LM.skyrim_ambient(lit, (0, 0, -1))[0]
        self.assertGreater(up, down)
        self.assertAlmostEqual(up, (60 * 4 + 120) / 6 / 255 + 60 / 255, places=6)

    def test_single_ambient_when_no_six(self):
        self.assertAlmostEqual(LM.skyrim_ambient({"ambient": [51, 51, 51]})[0], 0.2, places=6)

    def test_directional_from_rotation(self):
        overhead = {"directional": [255, 255, 255], "directional_fade": 1.0, "directional_rotation": [0, 90]}
        self.assertAlmostEqual(LM.skyrim_directional(overhead, UP)[0], 1.0, places=6)
        level = dict(overhead, directional_rotation=[0, 0])
        self.assertAlmostEqual(LM.skyrim_directional(level, UP)[0], 0.0, places=6)

    def test_parts_add_up(self):
        lt = {"ambient": [51, 51, 51], "directional": [0, 0, 0]}
        r = LM.skyrim_light_at(lt, [(light(), (0, 0, 350))], (0, 0, 0))
        self.assertAlmostEqual(r["total"][0], 0.2 + 0.75, places=6)


class StarfieldMeasuredTest(unittest.TestCase):
    """The calibration cell (owner 2026-11-21, three screenshots), relative to 2 m, normalised: 1 m 1.9 - 2.25,
    1.5 m 1.39 - 1.43, 3 m 0.45 - 0.64, 4 m 0.27 - 0.33, 6 m 0.107 - 0.114 (radius 8 m)."""

    def test_fits_the_measurements(self):
        rel = {d: LM.starfield_falloff(d, 8.0, 4, True) / LM.starfield_falloff(2.0, 8.0, 4, True) for d in (1.0, 1.5, 3.0, 4.0, 6.0)}
        for d, lo, hi in ((1.0, 1.9, 2.25), (1.5, 1.38, 1.46), (3.0, 0.45, 0.64), (4.0, 0.27, 0.33), (6.0, 0.10, 0.12)):
            self.assertTrue(lo <= rel[d] <= hi, (d, rel[d]))

    def test_point_light(self):
        a = LM.starfield_point(4000, 8.0, (0, 0, 70), (0, 0, 0))
        self.assertAlmostEqual(a, 4000 * LM.starfield_falloff(1.0, 8.0) / (4 * math.pi), places=6)
        self.assertEqual(LM.starfield_point(4000, 8.0, (0, 0, 8 * 70), (0, 0, 0)), 0.0)


class DistanceFitTest(unittest.TestCase):
    def test_close_objects_get_fewer_lumens(self):
        L = {"radius": 512.0}
        near = [(70.0 * 1.5, 0, 0)] * 5                       # a small room: objects 1.5 m away
        far = [(70.0 * 4.0, 0, 0)] * 5                        # the hall: 4 m
        f_near, d_near = LM.distance_fit(L, (0, 0, 0), near)
        f_far, _ = LM.distance_fit(L, (0, 0, 0), far)
        self.assertAlmostEqual(f_far, 1.0, places=6)
        self.assertAlmostEqual(d_near, 1.5)
        self.assertLess(f_near, 0.5)
        self.assertGreater(f_near, 0.3)
        self.assertEqual(LM.distance_fit(L, (0, 0, 0), [(70.0 * 20, 0, 0)]), (1.0, None))   # nothing in reach
        self.assertEqual(LM.distance_fit(L, (0, 0, 0), [(1.0, 0, 0)])[0], LM.distance_fit(L, (0, 0, 0), [(21.0, 0, 0)])[0])

    def test_plugin_cell_and_pluginspike(self):
        refs = [{"type": "Light", "pos": [0, 0, 0], "light": light(radius=512.0), "formkey": "L", "base_editor_id": "L",
                 "model": ""},
                {"type": "Static", "pos": [105, 0, -10], "model": "a.nif", "formkey": "A", "base_editor_id": "A"}]
        cell = skyriminterior.plugin_cell({"cell": "Room", "refs": refs, "lighting": {"ambient": [0, 0, 0]}}, [])
        L = next(r for r in cell["refs"] if r["type"] == "Light")["light"]
        self.assertLess(L["fit_scale"], 0.5)
        self.assertAlmostEqual(L["fit_distance_m"], 1.5, places=2)
        self.assertNotIn("fit_scale", refs[0]["light"])                  # the export is not changed
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('if (Setting(cell, "LIGHT_DISTANCE_FIT", "1") != "0") lm *= F("fit_scale", 1f);', cs)


XCLL_ROT = (45, 60)


def xcll_full(ambient=(30, 30, 30), inherits=0):
    d = bytes(ambient) + b"\0" + bytes([200, 150, 100, 0]) + bytes(4) + struct.pack("<2f", 0.0, 1.0)
    d += struct.pack("<ii", *XCLL_ROT) + struct.pack("<3f", 0.8, 0.0, 1.0)
    d += b"".join(bytes([10 * (i + 1)] * 3) + b"\0" for i in range(6)) + bytes(4) + struct.pack("<f", 1.0)
    d += bytes(4) + struct.pack("<3fI", 0.0, 1500.0, 3000.0, inherits)
    assert len(d) == 92
    return (b"XCLL", d)


LIGH_B, WALL_B, CELL_A, CELL_B, TPL, IMGS = 0x110, 0x100, 0x2000, 0x2100, 0x5000, 0x6000


def plugin():
    tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.71, 0, 0x800))])
    stat = grup(b"STAT", 0, [rec(b"STAT", WALL_B, [(b"EDID", b"Wall\0"), (b"MODL", b"Wall.nif\0")])])
    tdata = struct.pack("<iI4BI6fIf", -1, 512, 255, 160, 80, 0, 0, 1.0, 90.0, 0.0, 0.2, 0.3, 0.1, 0, 0.0)
    ligh = grup(b"LIGH", 0, [rec(b"LIGH", LIGH_B, [(b"EDID", b"Candle\0"), (b"DATA", tdata),
                                                   (b"FNAM", struct.pack("<f", 1.0))])])
    tdat = bytes([5, 6, 7, 0]) + bytes([1, 2, 3, 0]) + bytes(12) + struct.pack("<ii", 10, 20) + struct.pack("<f", 0.5)
    dalc = b"".join(bytes([100 + i] * 3) + b"\0" for i in range(6))
    hnam = struct.pack("<9f", 0.5, 0.0, 0.0, 0.3, 0.0, 6.0, 1.0, 1.0, 0.75)
    imgs = grup(b"IMGS", 0, [rec(b"IMGS", IMGS, [(b"EDID", b"InnIS\0"), (b"HNAM", hnam),
                                                (b"CNAM", struct.pack("<3f", 0.9, 1.2, 1.1)),
                                                (b"TNAM", struct.pack("<4f", 0.1, 1.0, 0.8, 0.6))])])
    lgtm = grup(b"LGTM", 0, [rec(b"LGTM", TPL, [(b"EDID", b"Tpl\0"), (b"DATA", tdat + bytes(40)), (b"DALC", dalc)])])

    def refr(fid, base, pos, extra=()):
        return rec(b"REFR", fid, [(b"NAME", struct.pack("<I", base)), (b"DATA", struct.pack("<6f", *pos, 0, 0, 0)),
                                  *extra])

    def cell(fid, edid, children, extra):
        c = rec(b"CELL", fid, [(b"EDID", edid.encode() + b"\0"), (b"DATA", b"\x01\x00"), *extra])
        return [c, grup(fid, 6, [grup(fid, 9, children)])]
    a = cell(CELL_A, "OwnLight", [refr(0x2001, WALL_B, (0, 0, 0)),
                                  refr(0x2002, LIGH_B, (0, 0, 100), [(b"XLIG", struct.pack("<4f", 0, 0.4, 0, 0))])],
             [xcll_full(), (b"XCIM", struct.pack("<I", IMGS))])
    b = cell(CELL_B, "TemplateLight", [refr(0x2101, WALL_B, (0, 0, 0))],
             [xcll_full(inherits=0x1 | 0x20), (b"LTMP", struct.pack("<I", TPL))])
    cells = grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, a + b)])])
    return tes4 + stat + ligh + imgs + lgtm + cells


class SkyrimFieldsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.esm = os.path.join(self.tmp.name, "Skyrim.esm")
        with open(self.esm, "wb") as f:
            f.write(plugin())

    def tearDown(self):
        self.tmp.cleanup()

    def test_xcll_directional_ambient_rotation_fade(self):
        lt = skyriminterior.export_interior(self.esm, "OwnLight")["lighting"]
        self.assertEqual(lt["directional_rotation"], list(XCLL_ROT))
        self.assertAlmostEqual(lt["directional_fade"], 0.8, places=5)
        self.assertEqual(lt["directional_ambient"]["x+"], [10, 10, 10])
        self.assertEqual(lt["directional_ambient"]["z-"], [60, 60, 60])

    def test_inherited_from_template_dalc(self):
        lt = skyriminterior.export_interior(self.esm, "TemplateLight")["lighting"]
        self.assertEqual(lt["ambient"], [5, 6, 7])
        self.assertEqual(lt["directional_ambient"]["x+"], [100, 100, 100])
        self.assertEqual(lt["directional_rotation"], [10, 20])
        self.assertEqual(lt["directional"], [200, 150, 100])                # not inherited (0x2 not set)
        self.assertAlmostEqual(lt["directional_fade"], 0.8, places=5)       # nor this (0x40)
        self.assertIn("directional_ambient", lt["from_template"])

    def test_xlig_fade_offset_recorded(self):
        exp = skyriminterior.export_interior(self.esm, "OwnLight")
        L = next(r["light"] for r in exp["refs"] if r["type"] == "Light")
        self.assertAlmostEqual(L["ref_fade_delta"], 0.4, places=5)

    def test_audit_runs_on_the_plugin(self):
        out = os.path.join(self.tmp.name, "audit.json")
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            light_audit.main(["--skyrim", self.esm, "--cell", "OwnLight", "--cell", "TemplateLight", "--out", out])
        self.assertIn("OwnLight", buf.getvalue())
        import json
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual([c["cell"] for c in data["cells"]], ["OwnLight", "TemplateLight"])
        own = data["cells"][0]
        self.assertEqual((own["skyrim"]["lights"], own["ours"]["placed"]), (1, 1))
        self.assertGreater(own["skyrim_light"]["share_points"], 0)
        ims = own["skyrim"]["image_space_data"]
        self.assertEqual(ims["editor_id"], "InnIS")
        self.assertEqual((ims["hdr"]["white"], ims["hdr"]["eye_adapt_strength"]), (6.0, 0.75))
        self.assertEqual(ims["cinematic"], {"saturation": 0.9, "brightness": 1.2, "contrast": 1.1})
        self.assertIsNone(data["cells"][1]["skyrim"]["image_space_data"])
        # the matched rule (2026-11-29, PluginSpike LIGHT_RULE "match"): the light (7.3 m, fade 1 + its reference's XLIG
        # offset 0.4) lands on the wall 1.3 m below it
        dm = LM.distance_fit({"radius": 512.0}, (0, 0, 100), [(0, 0, 10)])[1]
        match = LM.match_scale({"radius": 512.0, "fade": 1.0, "ref_fade_delta": 0.4}, dm)
        self.assertEqual(own["per_light"][0]["ours_lm"], round(8000 * own["adaptation"]["light_scale"] * match))
        self.assertAlmostEqual(own["per_light"][0]["skyrim_brightness"], 1.4 * (0.2126 + 0.7152 * 160 / 255
                                                                                + 0.0722 * 80 / 255), places=2)


class AdaptationTest(unittest.TestCase):
    """2026-11-21: our image space's exposure is fixed (LGT_NoLut, EXPOSURE_MODE_FIXED), Skyrim adapts per room: each
    room's lights carry Skyrim's adaptation, (ADAPT_REF / its mean light)^strength."""

    def test_scale(self):
        self.assertAlmostEqual(LM.adaptation_scale(LM.ADAPT_REF), 1.0)
        self.assertAlmostEqual(LM.adaptation_scale(0.22), LM.ADAPT_REF / 0.22)          # the inn: up 1.3 stops
        self.assertAlmostEqual(LM.adaptation_scale(1.0), LM.ADAPT_REF)                   # Sven's: down
        self.assertEqual(LM.adaptation_scale(1e-6), LM.ADAPT_LIMITS[1])
        self.assertEqual(LM.adaptation_scale(None), 1.0)

    def test_room_mean_and_plugin_cell(self):
        refs = [{"type": "Light", "pos": [0, 0, 300], "light": light(radius=700.0), "formkey": "L",
                 "base_editor_id": "L", "model": ""},
                {"type": "Static", "pos": [0, 0, 0], "model": "a.nif", "formkey": "A", "base_editor_id": "A"},
                {"type": "Static", "pos": [0, 0, 0], "model": "a.nif", "formkey": "B", "base_editor_id": "B",
                 "disabled": 1},
                {"type": "Static", "pos": [0, 0, 0], "model": "", "formkey": "M", "base_editor_id": "COCMarkerHeading"}]
        self.assertEqual(len(LM.sample_points(refs)), 1)
        lt = {"ambient": [0, 0, 0]}
        want = LM.srgb_to_linear(1 - (290 / 700) ** 2)
        self.assertAlmostEqual(LM.room_mean_linear(lt, refs), want, places=6)
        export = {"cell": "Room", "refs": refs, "lighting": lt}
        cell = skyriminterior.plugin_cell(export, [])
        self.assertAlmostEqual(cell["skyrim_mean_light"], round(want, 4))
        self.assertAlmostEqual(cell["light_scale"], round(LM.adaptation_scale(want), 4))

    def test_pluginspike_applies_the_scale(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('root.TryGetProperty("light_scale", out var lsc)', cs)
        self.assertIn('Setting(src4, "LIGHT_ADAPT", "1") != "0"', cs)
        self.assertIn("Math.Clamp(power * Math.Max(fade, 1f) * area, 1.0, maxScale) * cellLightScale", cs)
        self.assertIn(":{cellLightScale:0.###}:{maxScale:0.#}", cs)      # a base per room scale: no sharing across
        self.assertIn('Setting(cell, "LIGHT_MAX_SCALE", "256")', cs)


class PlacedLightsTest(unittest.TestCase):
    def ref(self, pos, radius=512.0, fade=1.0, fk="A"):
        return {"type": "Light", "pos": list(pos), "formkey": fk, "base_editor_id": "L" + fk,
                "light": light(radius=radius, fade=fade)}

    def test_merge_and_lumens_follow_pluginspike(self):
        s = dict(light_audit.DEFAULTS)
        refs = [self.ref((0, 0, 0), fk="A"), self.ref((50, 0, 0), fk="B"),            # 0.7 m away: merged
                self.ref((700, 0, 0), radius=4 * 560.0, fk="C"), self.ref((1400, 0, 0), radius=140.0, fk="D")]
        placed, merged = light_audit.placed_lights(refs, s)
        self.assertEqual([r["formkey"] for r, _r, _l in placed], ["A", "C", "D"])
        self.assertEqual([(m["formkey"], i["formkey"]) for m, i in merged], [("B", "A")])
        lm = {r["formkey"]: (rad, lumens) for r, rad, lumens in placed}
        self.assertEqual(lm["A"], (512 / 70, 8000.0))                   # power 2 x template 4000
        self.assertEqual(lm["C"], (32.0, 128000.0))                     # (32 / 8)^2 x 2 = 32, under the cap 256
        self.assertEqual(lm["D"][1], 8000.0)                            # a 2 m candle light: never below 2x
        old, _m = light_audit.placed_lights(refs, dict(s, **light_audit.BEFORE), room_scale=3.0)
        self.assertEqual({r["formkey"]: l for r, _r, l in old}["C"], 64000.0)   # the old cap 16, no room scale
        scaled, _m = light_audit.placed_lights(refs, s, room_scale=2.5)
        self.assertEqual({r["formkey"]: l for r, _r, l in scaled}["A"], 20000.0)

    def test_room_far_from_lights_reads_darker_than_skyrim(self):
        # one big Skyrim light (radius 20 m), an object under it (4 m) and one 15 m away. Skyrim's gamma-space light,
        # linearised (^2.2), drops from 0.90 to 0.014 (x63); Starfield's measured falloff (with its (1 - (d/R)^4)
        # window) about as much here: the spread between the two objects was under a tenth of a stop; with the build's
        # (1 - (d/R)^2) window (2026-11-29, LIGHT_RADIUS_EXPONENT 2) the far object read 0.4 stops darker; flat lights
        # (no distance attenuation, window exponent 1) are flatter than Skyrim's seen curve: the far object 1.8 brighter;
        # with the shader's window (1 - (d/R)^2)^2 for flag-64 lights (2026-12-02) 1.5
        exp = {"cell": "Hall", "lighting": {"ambient": [0, 0, 0]},
               "refs": [{"type": "Light", "pos": [0, 0, 300], "formkey": "L", "base_editor_id": "Fill",
                         "light": light(radius=1400.0)},
                        {"type": "Static", "pos": [0, 0, 0], "model": "a.nif", "formkey": "N", "base_editor_id": "A"},
                        {"type": "Static", "pos": [1000, 0, 0], "model": "a.nif", "formkey": "F",
                         "base_editor_id": "B"}]}
        c = light_audit.audit_cell(exp, dict(light_audit.DEFAULTS))
        self.assertEqual(c["points"], 2)
        self.assertAlmostEqual(c["ours_vs_skyrim"]["spread_stops"], 1.47, delta=0.15)


if __name__ == "__main__":
    unittest.main()


class AmbientCubeTest(unittest.TestCase):
    """2026-11-21: dark corners 5 - 6 stops under Skyrim; Skyrim's ambient becomes the cell's environment cube."""

    def test_colour(self):
        lt = {"directional_ambient": {a: [60, 60, 60] for a in LM.AXES}}
        r = LM.ambient_env(lt, room_scale=2.0, scale=10.0)
        self.assertAlmostEqual(r[0], round(LM.srgb_to_linear(60 / 255) * 2.0 * 10.0, 5))
        self.assertEqual(LM.ambient_env({"ambient": [0, 0, 0]}), (0.0, 0.0, 0.0))

    def test_cube_dds_and_cell_json(self):
        import numpy as np
        import make_skyrim_interior as MSI
        with tempfile.TemporaryDirectory() as work:
            cell = {"cell": "Inn", "light_scale": 2.5, "skyrim_lighting": {"ambient": [45, 48, 48]}}
            path = MSI.write_ambient_cube(work, cell, scale=38.0)
            self.assertTrue(path.endswith(os.path.join("textures", "skyrim", "interiorambient", "Inn.dds")))
            self.assertEqual(cell["env_map"], "Data\\textures\\skyrim\\interiorambient\\Inn.dds")
            with open(path, "rb") as fh:
                d = fh.read()
            self.assertEqual(d[:4], b"DDS ")
            mips = struct.unpack_from("<I", d, 28)[0]
            caps2 = struct.unpack_from("<I", d, 4 + 108)[0]
            dxgi, dim, misc, arr = struct.unpack_from("<4I", d, 128)
            self.assertEqual((mips, caps2 & 0xFE00, dxgi, dim, misc, arr), (3, 0xFE00, 10, 3, 0x4, 1))
            body = np.frombuffer(d[148:], dtype=np.float16).reshape(-1, 4)
            self.assertEqual(len(body), 6 * (16 + 4 + 1))                  # six faces, 4x4, 2x2, 1x1
            want = LM.srgb_to_linear(45 / 255) * 2.5 * 38.0
            self.assertAlmostEqual(float(body[0, 0]), want, delta=want * 0.01)
            self.assertTrue(np.all(body[:, 3] == 1.0))
            self.assertIsNone(MSI.write_ambient_cube(work, {"cell": "X"}))

    def test_pluginspike_uses_the_cube(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('root.TryGetProperty("env_map", out var envMap)', cs)
        self.assertIn('Setting(src4, "ENV_AMBIENT", "1") != "0"', cs)
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertIn('"--ambient-scale"', ps)
