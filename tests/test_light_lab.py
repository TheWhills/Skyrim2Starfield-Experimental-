"""Light lab (scripts/interior/light_lab.py; 2026-12-01, owner: "create a small contained room, and try to light it and
compare to a small lit room in Skyrim so we can stop rerunning large stuff for lighting")."""
import math
import os
import sys
import unittest

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "interior"))

import light_lab as LL  # noqa: E402


def box(W, D, H):
    c = [(x, y, z) for x in (0.0, W) for y in (0.0, D) for z in (0.0, H)]
    idx = {v: i for i, v in enumerate(c)}

    def quad(a, b, cc, d):
        return [(idx[a], idx[b], idx[cc]), (idx[a], idx[cc], idx[d])]
    tris = (quad((0, 0, 0), (W, 0, 0), (W, D, 0), (0, D, 0)) + quad((0, 0, H), (W, 0, H), (W, D, H), (0, D, H))
            + quad((0, 0, 0), (W, 0, 0), (W, 0, H), (0, 0, H)) + quad((0, D, 0), (W, D, 0), (W, D, H), (0, D, H))
            + quad((0, 0, 0), (0, D, 0), (0, D, H), (0, 0, H)) + quad((W, 0, 0), (W, D, 0), (W, D, H), (W, 0, H)))
    return np.asarray(c, float), np.asarray(tris, int)


class LightLabTests(unittest.TestCase):
    def test_variants_are_named_cells(self):
        vs = LL.parse_variants("old, rig:2,rig:4.5")
        self.assertEqual([v["tag"] for v in vs], ["old", "rig2", "rig4p5"])
        self.assertEqual([v["gain"] for v in vs], [None, 2.0, 4.5])
        tuned = LL.parse_variants("old:power=4:ambient=45")[0]                # round 2: the old lights' level
        self.assertEqual((tuned["tag"], tuned["params"]), ("oldp4a45", {"power": 4.0, "ambient": 45.0}))
        self.assertEqual(LL.variant_lighting({"LIGHT_POWER": "2", "LIGHT_RIG": "starfield"}, tuned),
                         {"LIGHT_POWER": "4"})
        for bad in ("rig", "old:1", "old:warmth=2", "warm", "rig:2,rig:2"):
            with self.assertRaises(ValueError):
                LL.parse_variants(bad)
        cell = {"cell": "WhiterunBreezehome", "cell_formkey": "0165A8:Skyrim.esm", "refs": [], "sf_rig": {"lights": [1]}}
        old = LL.variant_cell(cell, vs[0])
        self.assertEqual((old["cell"], old["cell_formkey"]), ("Lab_old", None))
        self.assertNotIn("sf_rig", old)                       # the converted Skyrim lights
        rig = LL.variant_cell(cell, vs[1], rig={"lights": []})
        self.assertEqual((rig["cell"], rig["sf_rig"]), ("Lab_rig2", {"lights": []}))
        self.assertEqual(cell["cell"], "WhiterunBreezehome")  # the batch's own cell untouched
        base = {"IMAGE_SPACE": "1C6C37", "LIGHT_RIG": "starfield", "ENV_AMBIENT": "0"}
        self.assertEqual(LL.variant_lighting(base, vs[0]), {"IMAGE_SPACE": "1C6C37"})
        self.assertEqual(LL.variant_lighting({"IMAGE_SPACE": "1C6C37"}, vs[1])["LIGHT_RIG"], "starfield")

    def test_camera_spots_in_a_room(self):
        # spots on the navmesh (walkable floor), clear of walls, looking along open sightlines; Skyrim's arrival first
        W, D, H = 10.0, 8.0, 3.5
        pts, tris = box(W, D, H)
        verts, tri = [], []
        for x in range(10):                                            # a 1 m grid of flat floor triangles
            for y in range(8):
                k = len(verts)
                verts += [[x * 70, y * 70, 0.0, 0], [(x + 1) * 70, y * 70, 0.0, 0], [x * 70, (y + 1) * 70, 0.0, 0]]
                tri.append({"v": [k, k + 1, k + 2]})
        k = len(verts)                                                 # a stair triangle (rises 1 m): never a spot
        verts += [[100, 100, 0.0, 0], [200, 100, 70.0, 0], [100, 200, 0.0, 0]]
        tri.append({"v": [k, k + 1, k + 2]})
        export = {"arrival": {"pos": [5 * 70, 1.5 * 70, 0.0]},
                  "navmeshes": [{"geometry": {"vertices": verts, "triangles": tri}}],
                  "refs": [{"type": "Light", "pos": [5 * 70, 6 * 70, 1.5 * 70], "light": {"radius": 6 * 70}},
                           {"type": "Light", "pos": [3 * 70, 6 * 70, 1.5 * 70], "light": {"radius": 2 * 70}}]}
        self.assertEqual(len(LL.navmesh_points(export)), 80)           # the stair triangle left out
        spots = {s["name"]: s for s in LL.camera_spots(export, pts, tris)}
        self.assertEqual(set(spots), {"entrance", "room", "back"})     # one storey: no upstairs
        self.assertEqual((spots["entrance"]["x"], spots["entrance"]["y"]), (5.0, 1.5))
        r = spots["room"]
        self.assertGreaterEqual(math.hypot(r["x"] - 5, r["y"] - 1.5), 3.0)
        self.assertLess(math.hypot(r["x"] - 4, r["y"] - 6), 1.5)       # near the lights' middle
        for s in spots.values():                                       # CLEAR_M from every wall
            self.assertTrue(LL.CLEAR_M <= s["x"] <= W - LL.CLEAR_M and LL.CLEAR_M <= s["y"] <= D - LL.CLEAR_M)
        self.assertEqual(LL.heading_deg((0, 0), (0, 1)), 0.0)            # north
        self.assertEqual(LL.heading_deg((0, 0), (1, 0)), 90.0)           # east

    def test_measure_flags_pools_and_clipping(self):
        flat = np.full((90, 160, 3), 120, np.uint8)
        pools = flat.copy() // 6
        for cx in (30, 80, 130):                                        # three bright pools on a dark wall
            pools[20:70, cx - 12:cx + 12] = 255
        f, p = LL.image_stats(flat), LL.image_stats(pools)
        self.assertAlmostEqual(f["spottiness"], 0.0, places=3)
        self.assertEqual(f["clipped"], 0.0)
        self.assertGreater(p["spottiness"], 1.0)
        self.assertGreater(p["clipped"], 0.1)
        self.assertAlmostEqual(f["p50"], float(LL.srgb_to_linear(120)), places=4)
        c = LL.compare(p, f)
        self.assertLess(c["stops"], 0)                                   # the pooled image's median is darker
        self.assertGreater(c["spottiness_over"], 1.0)
        brighter = LL.compare({**f, "p50": f["p50"] * 4}, f)
        self.assertAlmostEqual(brighter["stops"], 2.0, places=2)

    def test_fill_lights_beside_the_converted_ones(self):
        # round 4 (2026-12-01): soft omnis per 3 m column, hung 3 m up, no glows (the converted lights stay: LIGHT_RIG add)
        from fo4sf import lightmodel as LM
        W, D, H = 9.0, 6.0, 4.0
        pts, tris = box(W, D, H)
        refs = [{"type": "Static", "pos": [x * 70, y * 70, 0.0]} for x, y in ((1, 1), (4.5, 3), (8, 5), (1, 5), (8, 1))]
        refs.append({"type": "Light", "pos": [1.5 * 70, 3 * 70, 0.5 * 70],
                     "light": {"radius": 7 * 70, "fade": 1.5, "color": [216, 170, 101]}})
        rig = LM.starfield_rig(refs, {"ambient": [91, 80, 64]}, pts, tris, fill=True)
        self.assertTrue(rig["lights"])
        for L in rig["lights"]:
            self.assertEqual((L["kind"], L["template"], L["fov"]), ("fill", LM.RIG_TEMPLATES["fill"], None))
            self.assertAlmostEqual(L["pos"][2], LM.RIG_FILL_HEIGHT_M * 70, delta=1)
            self.assertEqual(L["radius_m"], LM.RIG_FILL_R_M)
        v = LL.parse_variants("fill:4:ambient=30:edge=4")[0]
        self.assertEqual((v["tag"], v["kind"], v["gain"]), ("fill4a30e4", "fill", 4.0))
        self.assertEqual(LL.variant_lighting({"LIGHT_POWER": "2"}, v),
                         {"LIGHT_POWER": "2", "LIGHT_RADIUS_EXPONENT": "4", "LIGHT_RIG": "add"})
        with self.assertRaises(ValueError):
            LL.parse_variants("fill:ambient=30")                         # fill needs its gain first

    def test_window_daylight_and_hearth_roles(self):
        # 2026-12-01 (owner: "Yes do that now"): Dragonsreach's window light and fire pit glow, tuned apart
        from fo4sf import lightmodel as LM

        def ref(name, color, radius_m, flicker=False):
            return {"base_editor_id": name, "light": {"color": color, "radius": radius_m * 70, "flicker": flicker}}
        self.assertEqual(LM.light_role(ref("WRWindowFill", [205, 218, 217], 6.9)), "daylight")
        self.assertEqual(LM.light_role(ref("WRUderforgeOmniBrightShadow", [255, 255, 255], 9.4)), "daylight")
        self.assertEqual(LM.light_role(ref("WRFireLightNS", [216, 170, 101], 13.5, True)), "hearth")
        self.assertIsNone(LM.light_role(ref("WRLightFire01", [209, 185, 126], 2.8, True)))       # a small fire
        self.assertIsNone(LM.light_role(ref("WRCandleFlickerNS", [254, 234, 152], 2.7, True)))
        self.assertIsNone(LM.light_role(ref("WRInteriorLightBounce01", [214, 203, 171], 11.4)))  # warm fill
        self.assertIsNone(LM.light_role(ref("SomeBlueFlicker", [200, 200, 255], 4.0, True)))     # a flickering one
        v = LL.parse_variants("fill:0.7:ambient=15:edge=4:day=3:cool=40:hearth=4")[0]
        self.assertEqual(v["tag"], "fill0p7a15e4d3c40h4")
        lit = LL.variant_lighting({}, v)
        self.assertEqual({k: lit[k] for k in ("DAYLIGHT_POWER", "DAYLIGHT_COOL_MIRED", "HEARTH_POWER")},
                         {"DAYLIGHT_POWER": "3", "DAYLIGHT_COOL_MIRED": "40", "HEARTH_POWER": "4"})
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        for s in ('"DAYLIGHT_COOL_MIRED"', '"DAYLIGHT_POWER"', '"HEARTH_POWER"', "lmScale * roleLm"):
            self.assertIn(s, cs)

    def test_fill_without_daylight_leaves_the_window_to_its_light(self):
        # 2026-12-02 (window lights in small rooms): the fill is solved without Skyrim's window lights, which stay
        from fo4sf import lightmodel as LM
        W, D, H = 15.0, 6.0, 4.0
        pts, tris = box(W, D, H)
        refs = [{"type": "Static", "pos": [x * 70, y * 70, 0.0]} for x in (1, 4, 7, 10, 13) for y in (1, 5)]
        refs.append({"type": "Light", "base_editor_id": "WRWindowFill", "pos": [0.3 * 70, 3 * 70, 2.5 * 70],
                     "light": {"radius": 4 * 70, "fade": 1.5, "color": [205, 218, 217]}})
        refs.append({"type": "Light", "base_editor_id": "WRCandle", "pos": [12 * 70, 3 * 70, 1 * 70],
                     "light": {"radius": 4 * 70, "fade": 1.0, "color": [254, 234, 152], "flicker": True}})
        amb = {"ambient": [40, 36, 32]}
        near = lambda Ls, x: sum(L["lumens"] for L in Ls if math.hypot(L["pos"][0] / 70 - x, L["pos"][1] / 70 - 3) < 4)
        old = LM.starfield_rig(refs, amb, pts, tris, fill=True, tone_exp=LM.TONE_EXP)["lights"]
        new = LM.starfield_rig(refs, amb, pts, tris, fill=True, tone_exp=LM.TONE_EXP, fill_without_daylight=True)["lights"]
        self.assertLess(near(new, 0.3), 0.5 * near(old, 0.3))               # the window's fill light mostly gone
        self.assertAlmostEqual(near(new, 12), near(old, 12), delta=0.25 * near(old, 12))   # the candle's end alike
        self.assertEqual(LM.starfield_rig(refs, amb, pts, tris, fill=False, fill_without_daylight=True)["lights"],
                         LM.starfield_rig(refs, amb, pts, tris, fill=False)["lights"])      # the full rig: unchanged
        no_omni = LM.starfield_rig(refs, amb, pts, tris, fill=True, tone_exp=LM.TONE_EXP,
                                   fill_without_daylight="omni")["lights"]
        self.assertLess(near(no_omni, 12), 0.5 * near(old, 12))             # the candle's fill left to the candle too
        # "low" (2026-12-03): a low shadow light (a hearth, kept a point light by SHADOW_LIGHTS hang) leaves the target
        # too; the candle stays in it
        hearth = {"type": "Light", "base_editor_id": "WRFireLightShadow01", "pos": [6.5 * 70, 3 * 70, 1.0 * 70],
                  "light": {"radius": 4 * 70, "fade": 1.5, "color": [216, 170, 101], "flags": LM.SKYRIM_OMNI_SHADOW}}
        day = LM.starfield_rig(refs + [hearth], amb, pts, tris, fill=True, tone_exp=LM.TONE_EXP,
                               fill_without_daylight=True)["lights"]
        low = LM.starfield_rig(refs + [hearth], amb, pts, tris, fill=True, tone_exp=LM.TONE_EXP,
                               fill_without_daylight="low")["lights"]
        self.assertLess(near(low, 6.5), 0.5 * near(day, 6.5))              # the hearth's fill left to the hearth
        self.assertAlmostEqual(near(low, 12), near(day, 12), delta=0.25 * near(day, 12))   # the candle's kept
        self.assertEqual(LL.parse_variants("fill:0.7:noday=3")[0]["params"]["noday"], 3.0)
        v = LL.parse_variants("fill:0.7:tone=1.39:noday=1")[0]
        self.assertEqual(v["params"]["noday"], 1.0)
        self.assertNotIn("noday", " ".join(LL.variant_lighting({}, v)))      # a rig setting, not a lighting.json one

    def test_shadow_light_floor_left_to_its_shadow_spot(self):
        # 2026-12-01 (owner on Skyrim's pillar shadows: "Do that now"): no fill light near a shadow-casting light
        from fo4sf import lightmodel as LM
        W, D, H = 15.0, 6.0, 4.0
        pts, tris = box(W, D, H)
        refs = [{"type": "Static", "pos": [x * 70, y * 70, 0.0]} for x in (1, 4, 7, 10, 13) for y in (1, 5)]
        refs.append({"type": "Light", "pos": [1.5 * 70, 3 * 70, 3 * 70],
                     "light": {"radius": 9 * 70, "fade": 1.0, "color": [255, 255, 255], "flags": LM.SKYRIM_OMNI_SHADOW}})
        all_ = LM.starfield_rig(refs, {"ambient": [91, 80, 64]}, pts, tris, fill=True)["lights"]
        clear = LM.starfield_rig(refs, {"ambient": [91, 80, 64]}, pts, tris, fill=True, shadow_clear_m=4.0)["lights"]
        near = lambda Ls: [L for L in Ls if math.hypot(L["pos"][0] / 70 - 1.5, L["pos"][1] / 70 - 3) < 4.0]
        self.assertTrue(near(all_))
        self.assertEqual(near(clear), [])
        self.assertTrue(clear)                                           # the rest of the room keeps its fills
        v = LL.parse_variants("fill:1:nofill=4:spot=3:throw=2")[0]
        self.assertEqual((v["tag"], v["params"]["nofill"]), ("fill1n4s3t2", 4.0))
        self.assertEqual({k: LL.variant_lighting({}, v)[k] for k in ("SHADOW_SPOT_LUMENS", "SHADOW_SPOT_RADIUS_SCALE")},
                         {"SHADOW_SPOT_LUMENS": "3", "SHADOW_SPOT_RADIUS_SCALE": "2"})
        self.assertNotIn("nofill", " ".join(LL.variant_lighting({}, v)))  # a rig setting, not a lighting.json one
        # the floor band's range: pools and shadows raise it
        flat = np.full((90, 160, 3), 120, np.uint8)
        pooled = flat.copy()
        pooled[60:85, 20:60] = 250
        pooled[60:85, 100:140] = 15
        self.assertLess(LL.image_stats(flat)["floor_range"], 0.01)
        self.assertGreater(LL.image_stats(pooled)["floor_range"], 3.0)
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('"SHADOW_SPOT_RADIUS_SCALE", "1"', cs)
        # the 2026-12-01 probe's knobs (owner: "probe starfields shaders and lights and shadow system"), all off by default
        for s in ('Setting(src4, "SUN_LEVEL", "")', 'Cell.Flag.SunlightShadows', 'Setting(cell, "LIGHT_FALLOFF_EXPONENT", "")',
                  'Setting(cell, "CONTACT_SHADOWS", "0") == "1"', 'Setting(cell, "SHADOW_SPOT_AREA_M", "0")',
                  'AreaLight.TypeOption.Rectangle', 'IContactShadowComponentGetter'):
            self.assertIn(s, cs)
        probe = LL.variant_lighting({}, LL.parse_variants("fill:1:sun=200:xy=90:z=45:ex=0.5:contact=1:area=2")[0])
        self.assertEqual({k: probe[k] for k in ("SUN_LEVEL", "SUN_XY", "SUN_Z", "LIGHT_FALLOFF_EXPONENT", "CONTACT_SHADOWS",
                                                "SHADOW_SPOT_AREA_M")},
                         {"SUN_LEVEL": "200", "SUN_XY": "90", "SUN_Z": "45", "LIGHT_FALLOFF_EXPONENT": "0.5",
                          "CONTACT_SHADOWS": "1", "SHADOW_SPOT_AREA_M": "2"})

    def test_light_study_cell(self):
        # 2026-12-01 (owner: "Run the study"): spotlights, aiming and per-placement overrides on the calibration ladder;
        # each light over its tile's visible middle (the lab's corner-piece floor sits 3.4 m off its origin, unscaled)
        import light_calib as LC
        for lay in (LC.study_layout, LC.study2_layout, LC.study3_layout, LC.study4_layout, LC.study5_layout):
            spots = lay()
            self.assertEqual(len(spots), LC.COLS * LC.ROWS)
            self.assertEqual(sum(s["role"] == "ladder" for s in spots), len(LC.LADDER_STEPS))
        cell = LC.study_cell_json("m.nif", 0.5, LC.study5_layout(), center=(0.25, 3.4))
        lights = [r for r in cell["refs"] if r["type"] == "Light"]
        tiles = {r["formkey"]: r for r in cell["refs"] if r["formkey"].startswith("CALIB:tile")}
        self.assertEqual(len(lights), 36)
        for i, L in enumerate(lights):
            t, s = tiles[f"CALIB:tile{i:02d}"], LC.study5_layout()[i]
            k = 0.5 * (s.get("tile_scale") or 1.0)
            self.assertAlmostEqual(L["pos"][0] - t["pos"][0], 0.25 * k * 70, places=3)
            self.assertAlmostEqual(L["pos"][1] - t["pos"][1], 3.4 * k * 70, places=3)
            self.assertAlmostEqual(L["light"]["calib_lumens"], round(s["lumens"] * LC.STUDY_GAIN, 1))
        big = [s for s in LC.study5_layout() if s.get("tile_scale")]
        self.assertEqual(len(big), 6)
        aimed = next(L for L in lights if (L["light"].get("study_spot") or {}).get("rot_deg") == [30, 300, 0])
        self.assertEqual(aimed["light"]["study_spot"]["type"], "NonShadowSpotlight")
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        for s in ('spot.StartsWith("study:")', "Fade1PlusMinus = R(\"fade\")", "ShadowDepthBias = R(\"bias\")",
                  'obj.Radius = rr.GetSingle()'):
            self.assertIn(s, cs)

    def test_window_light_aims_away_from_its_wall(self):
        # 2026-12-01 (owner: "Build it"): a window light's tilted shadow spot, the Lodge's window light
        from fo4sf import lightmodel as LM
        pts, tris = box(10.0, 8.0, 5.0)
        near_west = LM.window_aim([1.0 * 70, 4.0 * 70, 3.0 * 70], pts, tris)
        self.assertEqual(near_west["dir"], [1.0, 0.0])                   # away from the west wall: east
        self.assertEqual(near_west["rot_deg"], [0.0, 315.0, 0.0])        # Y 315: 45 degrees east of straight down
        near_north = LM.window_aim([5.0 * 70, 7.5 * 70, 3.0 * 70], pts, tris)
        self.assertEqual(near_north["dir"], [0.0, -1.0])                 # south
        self.assertEqual(near_north["rot_deg"], [45.0, 270.0, 0.0])      # X 45: south (light study)
        self.assertIsNone(LM.window_aim([5.0 * 70, 4.0 * 70, 3.0 * 70], pts, tris))   # mid-room: no window light
        v = LL.parse_variants("fill:1:win=2:wlm=3:wfov=90")[0]
        lit = LL.variant_lighting({}, v)
        self.assertEqual((lit["WINDOW_SPOTS"], lit["WINDOW_SPOT_LUMENS"], lit["WINDOW_SPOT_FOV"]), ("replace", "3", "90"))
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        for s in ('Setting(src4, "WINDOW_SPOTS", "off")', '"window_aim"', 'if (winMode == "replace")'):
            self.assertIn(s, cs)

    def test_light_spread_cell(self):
        # 2026-12-01 (owner: "Are those tiles big enough to see light fade and spread tho" - "Yes"): one light per 22 m
        # pad, each pad with its own ladder; the profile read through the ladder and binned out from the light
        import light_calib as LC
        cell = LC.spread_cell_json("pad.nif", "lad.nif")
        n = len(LC.SPREAD_PADS)
        self.assertEqual(sum(r["base_editor_id"] == "S2SPad" for r in cell["refs"]), 9 * n)
        self.assertEqual(sum(r["base_editor_id"] == "S2SLadder" for r in cell["refs"]), LC.LADDER_N * n)
        self.assertEqual(sum(r["type"] == "Light" for r in cell["refs"]), (LC.LADDER_N + 1) * n)
        ladder = sorted(r["light"]["calib_lumens"] for r in cell["refs"] if r["formkey"].startswith("SPREAD:ladlight0_"))
        self.assertAlmostEqual(ladder[1] / ladder[0], 2.0)
        sf, sk = LC._models(3.0, 0)
        self.assertAlmostEqual(sf(0, 12) / sf(0, 12), 1.0)
        self.assertLess(sk(6, 12) / sk(0, 12), sf(6, 12) / sf(0, 12))   # Skyrim's tail drops faster past 6 m
        # a synthetic pad lit as 1 / (1 + r^2), read back through a ladder of known values
        side = 3 * LC.PAD_TILE_M
        px = 200
        yy, xx = np.mgrid[0:px, 0:px]
        r = np.hypot((xx + 0.5) / px * side - side / 2, (yy + 0.5) / px * side - side / 2)
        light = 64.0 / (1 + r ** 2)
        vals = [2 ** k for k in range(LC.LADDER_N)]                      # pixel value = light (a linear "tone curve")
        prof = LC.spread_profiles(light, None, vals, {"h": 3.0, "r": 12.0}, (0, 0, px, px))
        got = dict(prof)
        self.assertAlmostEqual(got[0.0] / 64.0, 1.0, delta=0.15)
        self.assertAlmostEqual(got[3.0] / (64.0 / 10), 1.0, delta=0.15)

    def test_spread_flag_pads(self):
        # 2026-12-02 (owner: "Yes" - can a light drop the inverse square): one LIGH flag candidate per pad, the pads
        # centred on x 0, the flags carried to PluginSpike as "light_flags" and ORed into the light's base
        import light_calib as LC
        pads = LC.SPREAD_FLAG_PADS
        cell = LC.spread_cell_json("pad.nif", "lad.nif", pads)
        lights = {r["formkey"]: r for r in cell["refs"] if r["type"] == "Light"}
        self.assertEqual(len(lights), (LC.LADDER_N + 1) * len(pads))
        self.assertEqual([lights[f"SPREAD:light{i}"]["light"].get("light_flags", 0) for i in range(len(pads))],
                         [p.get("flags", 0) for p in pads])
        self.assertNotIn("light_flags", lights["SPREAD:ladlight0_0"]["light"])   # the ladders stay plain
        xs = [lights[f"SPREAD:light{i}"]["pos"][0] for i in range(len(pads))]
        self.assertAlmostEqual(xs[0], -xs[-1])
        self.assertEqual(LC.PAD_SETS["flags"][1], "flags_pad")
        c2 = LC.spread_cell_json("pad.nif", "lad.nif", LC.SPREAD_FLAG2_PADS)
        l2 = {r["formkey"]: r["light"] for r in c2["refs"] if r["type"] == "Light"}
        self.assertAlmostEqual(l2["SPREAD:light0"]["calib_lumens"], round(LC.TEST_LM / 16 * LC.SPREAD_GAIN, 1))
        self.assertEqual(l2["SPREAD:light5"]["calib_lumens"], round(LC.TEST_LM * LC.SPREAD_GAIN, 1))
        self.assertEqual(LC.pad_x(0), -LC.pad_x(len(LC.SPREAD_PADS) - 1))      # the shape set as before
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            self.assertIn("nl.Flags |= (Light.Flag)extraFlags", fh.read())

    def test_colour_pads_and_shadow_switch(self):
        # 2026-12-03 (owner: "Investigate warmth"): the Skyrim twin's light colours on the spread room's floor, one pad
        # with no light; the room lit as the build lights an interior (env cube from Skyrim's ambient, the gel)
        import json, tempfile
        import light_calib as LC
        pads = LC.SPREAD_COLOUR_PADS
        cell = LC.spread_cell_json("pad.nif", "lad.nif", pads)
        lights = {r["formkey"]: r["light"] for r in cell["refs"] if r["type"] == "Light"}
        self.assertEqual([lights[f"SPREAD:light{i}"]["color"] for i in range(3)],
                         [[255, 255, 255], [216, 170, 101], [205, 218, 217]])
        self.assertNotIn("SPREAD:light3", lights)                               # the base pad: no light
        self.assertEqual(len(lights), 3 + LC.LADDER_N * len(pads))
        self.assertEqual(lights["SPREAD:ladlight0_0"]["color"], [255, 255, 255])
        with tempfile.TemporaryDirectory() as work:
            entry = LC.colour_room(work, cell)
            self.assertEqual(cell["skyrim_lighting"]["ambient"], LC.TWIN_CELL_LIGHTING["ambient"])
            self.assertTrue(os.path.exists(os.path.join(work, "convert", *cell["env_map"].split("\\")[1:])))
        self.assertEqual((entry["LIGHT_COLOUR_GEL_MIRED"], entry["CELL_AMBIENT"], entry["LIGHT_ADAPT"]), ("30", "skyrim", "0"))
        # shadows=1: Skyrim's shadow lights stay point lights (PluginSpike SHADOW_LIGHTS omni)
        v = LL.parse_variants("fill:0.7:noday=2:shadows=1,fill:0.7:shadows=0")
        self.assertEqual(LL.variant_lighting({}, v[0])["SHADOW_LIGHTS"], "omni")
        self.assertEqual(LL.variant_lighting({}, v[1])["SHADOW_LIGHTS"], "spot")
        self.assertEqual(v[0]["tag"], "fill0p7n2s1")
        # shadows=2 (2026-12-03): only hanging shadow lights become spots (SHADOW_LIGHTS hang, PluginSpike)
        v2 = LL.parse_variants("fill:0.7:noday=2:shadows=2")
        self.assertEqual(LL.variant_lighting({}, v2[0])["SHADOW_LIGHTS"], "hang")
        with open(os.path.join(REPO, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as f:
            cs = f.read()
        self.assertIn('(shadowMode == "spot" || ss.GetString() == "down")', cs)

    def test_fill_target_tone_exponent(self):
        # 2026-12-02 (the Skyrim twin): the fills solved to Skyrim's display light ^ TONE_EXP, not ^ 2.2
        from fo4sf import lightmodel as LM
        self.assertAlmostEqual(LM.TONE_EXP, 1.39)
        W, D, H = 9.0, 6.0, 4.0
        pts, tris = box(W, D, H)
        refs = [{"type": "Static", "pos": [x * 70, y * 70, 0.0]} for x, y in ((1, 1), (4.5, 3), (8, 5), (1, 5), (8, 1))]
        refs.append({"type": "Light", "pos": [1.5 * 70, 3 * 70, 0.5 * 70],
                     "light": {"radius": 7 * 70, "fade": 1.5, "color": [216, 170, 101]}})
        old = LM.starfield_rig(refs, {"ambient": [91, 80, 64]}, pts, tris, fill=True)
        new = LM.starfield_rig(refs, {"ambient": [91, 80, 64]}, pts, tris, fill=True, tone_exp=LM.TONE_EXP)
        lm = lambda r: sum(L["lumens"] for L in r["lights"])
        self.assertGreater(lm(new), lm(old))                             # x^1.39 > x^2.2 below 1: more light wanted
        v = LL.parse_variants("fill:0.7:tone=1.39")[0]
        self.assertEqual((v["tag"], v["params"]["tone"]), ("fill0p7t1p39", 1.39))

    def test_skyrim_twin_spec(self):
        # 2026-12-02 (owner: "Yes build it"): the spread cell's layout in Skyrim (dotnet/SkyLightTwin builds the esp)
        import light_calib as LC
        spec = LC.twin_spec()
        U = LC.UNITS_PER_M
        pads = [s for s in spec["statics"] if s["base"] == LC.TWIN_PAD_BASE]
        self.assertEqual(len(pads), 9 * len(LC.TWIN_PADS))
        self.assertEqual(sum(s["base"] == LC.TWIN_PILLAR_BASE for s in spec["statics"]), 1)
        lit = [p for p in LC.TWIN_PADS if p["color"]]
        self.assertEqual(len(spec["lights"]), len(lit) + LC.LADDER_N * len(LC.TWIN_PADS))
        first = spec["lights"][0]                                      # pad 0's light, as the Starfield pad's
        self.assertEqual(first["pos"], [LC.pad_x(0) * U, 0.0, 3.0 * U])
        self.assertEqual((first["radius"], first["fade"], first["shadow"]), (12.0 * U, 1.0, False))
        fades = sorted(L["fade"] for L in spec["lights"][1:1 + LC.LADDER_N])
        self.assertAlmostEqual(fades[1] / fades[0], 2.0)
        self.assertEqual(spec["cell_lighting"]["ambient"], [91, 80, 64])
        with open(os.path.join(REPO, "dotnet", "SkyLightTwin", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        for s in ("Light.Flag.ShadowOmnidirectional", "FogFar = 1_000_000f", "Inherits = 0", "tpl.Duplicate"):
            self.assertIn(s, cs)

    def test_flat_calibration_cell(self):
        # 2026-12-01 (owner: "Yes, measure it"): the calibration cell again with the converted lights' flat settings
        import light_calib as LC
        self.assertEqual(LC.FLAT_LIGHTING, {"LIGHT_DISTANCE_ATTENUATION": "off", "LIGHT_RADIUS_EXPONENT": "1"})
        self.assertTrue(LC.layout_path("W", LC.FLAT_CELL).endswith("light_calib_layout_S2SLightCalibFlat.json"))
        self.assertTrue(LC.layout_path("W").endswith("light_calib_layout.json"))
        self.assertEqual(LC.cell_json("m.nif", 0.5, LC.FLAT_CELL)["cell"], "S2SLightCalibFlat")
        with open(os.path.join(REPO, "tools", "owner", "light_lab.ps1"), encoding="utf-8") as fh:
            self.assertIn("light_calib.py make --work $Work --flat", fh.read())
        with open(os.path.join(REPO, "scripts", "game", "calib_shot.ps1"), encoding="utf-8") as fh:
            self.assertIn("type:tcl", fh.read())

    def test_owner_script_runs_the_lab(self):
        with open(os.path.join(REPO, "tools", "owner", "light_lab.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        with open(os.path.join(REPO, "scripts", "game", "lab_shots.ps1"), encoding="utf-8") as fh:
            shots = fh.read()
        self.assertIn("hold:f,1200", shots)                              # the flashlight check
        self.assertIn("move:0,-60", shots)                               # small mouse steps level the camera
        for s in ("scripts\\interior\\light_lab.py make", "--cells $Cell", "$env:PLUGIN_NAME = $Plugin",
                  'S2SLightLab.esm', "Get-Process Starfield", "[switch]$LightsOnly"):
            self.assertIn(s, ps)
        self.assertNotIn("--exterior", ps)                              # the lab's room has no doors to the outside


if __name__ == "__main__":
    unittest.main()
