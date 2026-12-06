"""Light falloff calibration cell (2026-11-21; docs/interior/lighting-model.md): measures how a Starfield light's
brightness falls with distance, so the converter can match Skyrim's (1 - (d / r)^2) curve in rooms of any size.

    make     --work <batch work>   adds the cell FO4Port_S2SLightCalib to the batch (cells/S2SLightCalib.json,
                                   cells.txt, convert/lighting.json, light_calib_layout.json); riverwood_doors -LightCalib
    analyze  --work <batch work> --shot <screenshot.png>   reads the tiles off a screenshot from straight above

The cell: a 6 x 5 grid of identical floor tiles (one converted Skyrim floor model, scaled to about TILE_M), 10 m apart
in an empty black cell, each under its own light straight above it (N.L = 1), the lights' radius RADIUS_M so no light
reaches a neighbouring tile. Rows of test tiles: one light of TEST_LM lumens at heights TEST_HEIGHTS_M, falloff
exponent 1 (what the converter uses) and 2 (Starfield's vanilla). The other tiles are a ladder: lights at
LADDER_HEIGHT_M whose lumens step by half stops. A test tile is as bright on screen as the ladder tile whose light it
equals, whatever the tone curve and exposure do (both are the same everywhere in one frame, and monotonic), so
falloff(d) / falloff(LADDER_HEIGHT_M) = that ladder tile's lumens / TEST_LM. Result (owner 2026-11-21):
lightmodel.STARFIELD_FALLOFF. Rows 4 and 5 (2026-11-21): the same test lights as spheres (AREA_RADII_M). Fixed exposure (LGT_NoLut), no
environment light, no adaptation in this cell."""
import argparse
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

UNITS_PER_M = 70.0
CELL = "S2SLightCalib"
COLS, ROWS = 6, 6
SPACING_M = 10.0
RADIUS_M = 8.0
TILE_M = 1.6
STAND_M = 60.0                                          # the arrival tile, south of the grid, out of view from above
TEST_LM = 4000.0
TEST_HEIGHTS_M = (1.0, 1.5, 2.0, 3.0, 4.0, 6.0)
LADDER_HEIGHT_M = 2.0
LADDER_STEPS = list(range(-11, 7))                      # lumens TEST_LM x 2^(k / 2): 2^-5.5 .. 2^3
# 2026-11-21 (owner: walls and tables right at a light far too bright): the falloff exponent had no effect, so its row
# became area-light rows: the same test lights as spheres of these radii (Light FLAD, Type Sphere; supported hypothesis:
# metres, like the light's Radius) to measure how much a light's size flattens the curve near it
AREA_RADII_M = (0.5, 1.5)
FLOOR_RX = re.compile(r"floor", re.I)
SKIP_RX = re.compile(r"candle|rug|trapdoor|door|stair|clutter", re.I)
CALIB_LIGHTING = {"IMAGE_SPACE": "1C6C37", "ADAPT_IS": "0", "ENV_AMBIENT": "0", "CELL_AMBIENT": "template",
                  "LIGHT_ADAPT": "0", "LIGHT_MERGE_M": "0.05", "LIGHT_FLICKER": "subtle", "LIGHT_FALLOFF": "skyrim",
                  "LIGHT_TEMPERATURE": "keep", "OMNI_LIGHT": "3197A6", "LIGHTING_TEMPLATE": "006658"}


def layout():
    """[(role, value, falloff exponent, light height m, lumens)] in grid order: row by row from the far row (y max),
    column by column from x min. Rows 0 - 2: the ladder (18); row 3: test, a point light (exponent 1); rows 4, 5: test,
    sphere lights of AREA_RADII_M (role test_a<radius>)."""
    spots = [("ladder", k, 1.0, LADDER_HEIGHT_M, TEST_LM * 2 ** (k / 2)) for k in LADDER_STEPS]
    spots += [("test_e1", d, 1.0, d, TEST_LM) for d in TEST_HEIGHTS_M]
    for r in AREA_RADII_M:
        spots += [(f"test_a{r:g}", d, 1.0, d, TEST_LM) for d in TEST_HEIGHTS_M]
    assert len(spots) == COLS * ROWS
    return spots


def area_radius(role) -> float:
    """The sphere radius (m) of a test_a<radius> role, 0 for any other."""
    return float(role[6:]) if role.startswith("test_a") else 0.0


def spot_xy(i):
    r, c = divmod(i, COLS)
    return ((c - (COLS - 1) / 2) * SPACING_M, ((ROWS - 1) / 2 - r) * SPACING_M)


def pick_floor(manifest):
    """(Skyrim model path relative to meshes\\, source) of a converted floor model: the first whose source names a
    floor and nothing in SKIP_RX, shortest path first (generic pieces)."""
    cands = []
    for it in manifest.get("items", []):
        src = it["source"].replace("/", "\\")
        base = src.rsplit("\\", 1)[-1]
        if FLOOR_RX.search(base) and not SKIP_RX.search(base):
            cands.append(src)
    if not cands:
        return None
    src = sorted(cands, key=lambda s: (len(s), s.lower()))[0]
    rel = re.sub(r"^meshes\\", "", src, flags=re.I)
    return rel, src


def tile_center_m(work, manifest, src):
    """(x, y) of the converted model's geometry centre from its origin (m, unscaled), (0, 0) if unreadable. 2026-12-01:
    the lab batch's floor (WRIntCastleFloorCapCor02, a corner piece) sits off its origin, so a light over the origin
    missed the tile for a narrow spot (study rounds 1 - 4)."""
    try:
        import make_items
        item = next(i for i in manifest["items"] if i["source"].replace("/", "\\") == src)
        path = os.path.join(work, "convert", "meshes", *item["model"].split("\\"))
        with open(path, "rb") as fh:
            b = make_items.geometry_bounds(fh.read())
        return (0.0, 0.0) if b is None else ((b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2)
    except (OSError, StopIteration, ImportError, ValueError):
        return (0.0, 0.0)


def tile_size_m(work, manifest, src):
    """The converted model's horizontal size (m) from its NIF's geometry boxes, None if unreadable."""
    try:
        import make_items
        item = next(i for i in manifest["items"] if i["source"].replace("/", "\\") == src)
        path = os.path.join(work, "convert", "meshes", *item["model"].split("\\"))
        with open(path, "rb") as fh:
            b = make_items.geometry_bounds(fh.read())
        return None if b is None else max(b[1][0] - b[0][0], b[1][1] - b[0][1])
    except (OSError, StopIteration, ImportError, ValueError):
        return None


# 2026-12-01 (owner: "is there a way to get lights that behave like skyrim into starfield?" - "Yes, measure it"): the
# same cell with the flat-light settings the converted lights use (lighting-model.md "Flat lights":
# DisableDistanceAttenuation and RadiusFalloffExponent 1), never measured until then: make --flat
FLAT_CELL = "S2SLightCalibFlat"
FLAT_LIGHTING = {"LIGHT_DISTANCE_ATTENUATION": "off", "LIGHT_RADIUS_EXPONENT": "1"}


# 2026-12-01 (owner: "Run the study", after the Lodge audit showed 494 of its 498 placed lights tuned per placement):
# FO4Port_S2SLightStudy, the same ladder (rows 0 - 2) with Starfield's spotlights and per-placement overrides on the test
# rows (make --study / analyze --study). Each test tile reads as its light's brightness on the tile relative to the
# ladder's 4000 lm omni at 2 m, x TEST_LM / its own lumens (narrow spots get fewer lumens to stay on the ladder).
# Spotlight rotation: "down" = (0, 270, 0) degrees is the converter's (supported); row 5 tries four conventions for a
# spot 3 m south of its tile, 3 m up, aimed at it (45 degrees down, towards +y): the lit one names the convention.
STUDY_CELL = "S2SLightStudy"
SPOT_DOWN = [0.0, 270.0, 0.0]
# every study light x STUDY_GAIN (ratios unchanged): at x1 the castle floor tile the lab's batch picks read black below
# the ladder's +0.5 stop (first shot, 2026-12-01)
STUDY_GAIN = 16.0


def study_layout():
    """[{role, note, height_m, offset_m (south of the tile), lumens, spot {type, fov, rot_deg} | None, ref {..} | None}]
    in grid order; rows 0 - 2 the ladder of layout()."""
    out = [{"role": "ladder", "value": k, "note": f"ladder {k / 2:+g} stops", "height_m": LADDER_HEIGHT_M,
            "offset_m": 0.0, "lumens": TEST_LM * 2 ** (k / 2), "spot": None, "ref": None} for k in LADDER_STEPS]

    def t(note, lm=TEST_LM, h=2.0, off=0.0, spot=None, ref=None):
        out.append({"role": "test", "value": len(out), "note": note, "height_m": h, "offset_m": off, "lumens": lm,
                    "spot": spot, "ref": ref})
    ss = lambda fov, rot=SPOT_DOWN, typ="ShadowSpotlight": {"type": typ, "fov": fov, "rot_deg": list(rot)}
    # row 3: spotlight brightness against the omni, all straight above at 2 m
    t("omni (= ladder 0)")
    t("shadow spot FOV 150 down", spot=ss(150))
    t("shadow spot FOV 120 down", spot=ss(120))
    t("shadow spot FOV 60 down, 500 lm", lm=500, spot=ss(60))
    t("non-shadow spot FOV 150 down", spot=ss(150, typ="NonShadowSpotlight"))
    t("omni, ref fade +1", ref={"fade": 1.0})
    # row 4: per-placement overrides
    t("omni, ref fade +0.54", ref={"fade": 0.54})
    t("omni, ref fade -0.5", ref={"fade": -0.5})
    t("omni, ref radius -4", ref={"radius": -4.0})
    t("omni, ref end cap 2.2", ref={"end_cap": 2.2})
    t("shadow spot FOV 150, ref fov -116, 125 lm", lm=125, spot=ss(150), ref={"fov": -116.0})
    t("shadow spot FOV 150, ref fade +1", spot=ss(150), ref={"fade": 1.0})
    # row 5: aiming (3 m south, 3 m up, 45 degrees down towards +y) and the omni there for comparison
    for name, rot in (("A (0, 315, 90)", (0, 315, 90)), ("B (0, 315, 270)", (0, 315, 270)),
                      ("C (0, 45, 90)", (0, 45, 90)), ("D (0, 45, 270)", (0, 45, 270))):
        t(f"shadow spot FOV 60 aimed {name}", h=3.0, off=3.0, spot=ss(60, rot))
    t("omni 3 m south, 3 m up", h=3.0, off=3.0)
    t("omni 1.5 m south, 3 m up", h=3.0, off=1.5)
    assert len(out) == COLS * ROWS
    return out


def study2_layout():
    """Round 2 (2026-12-01, after round 1: ref fade +1 no change, +0.54 x0.57, -0.5 dark; narrow spots off their
    tiles): rows 3 - 4 more per-placement values, row 5 big tiles (STUDY_BIG_TILE x) under a FOV 60 spot 3 m straight
    above with six rotations, to see where each cone lands."""
    out = [s for s in study_layout() if s["role"] == "ladder"]

    def t(note, lm=TEST_LM, h=2.0, spot=None, ref=None, big=False):
        out.append({"role": "test", "value": len(out), "note": note, "height_m": h, "offset_m": 0.0, "lumens": lm,
                    "spot": spot, "ref": ref, **({"tile_scale": STUDY_BIG_TILE} if big else {})})
    ss = lambda fov, rot=SPOT_DOWN: {"type": "ShadowSpotlight", "fov": fov, "rot_deg": list(rot)}
    for f in (0.0, 0.25, 0.75, 1.6, 2.0, 0.54):
        t(f"omni, ref fade {f:+g}" + (" (all fields 0)" if f == 0 else ""), ref={"fade": f})
    t("omni, ref radius +2", ref={"radius": 2.0})
    t("omni, ref radius 4 (as is)", ref={"radius": 4.0})
    t("omni, ref end cap 6", ref={"end_cap": 6.0})
    t("shadow spot FOV 150, ref fov -30", spot=ss(150), ref={"fov": -30.0})
    t("shadow spot FOV 150, ref fov +20", spot=ss(150), ref={"fov": 20.0})
    t("shadow spot FOV 90 down", spot=ss(90))
    for rot in ((0, 270, 0), (0, 90, 0), (90, 0, 0), (270, 0, 0), (0, 0, 0), (0, 300, 0)):
        t(f"big tile, spot FOV 60 3 m up, rot {rot}", h=3.0, spot=ss(60, rot), big=True)
    assert len(out) == COLS * ROWS
    return out


STUDY_BIG_TILE = 3.0
VANILLA_SPOT = "12C555"       # LGT_Interior_Spot_SS_Warm_004_4k: ShadowSpotlight, FOV 150, 4000 lm, 8 m


def study5_layout():
    """Round 5 (2026-12-01, lights now over the tiles' middle): spot brightness below the ladder's clip (fewer lumens),
    the radius / end-cap overrides 6 m away (where they should bite), and the X rotation's sign for aiming."""
    out = [s for s in study_layout() if s["role"] == "ladder"]

    def t(note, lm=TEST_LM, h=2.0, spot=None, ref=None, big=False):
        out.append({"role": "test", "value": len(out), "note": note, "height_m": h, "offset_m": 0.0, "lumens": lm,
                    "spot": spot, "ref": ref, **({"tile_scale": STUDY_BIG_TILE} if big else {})})
    sp = lambda fov, rot=SPOT_DOWN: {"type": "NonShadowSpotlight", "fov": fov, "rot_deg": list(rot)}
    t("non-shadow spot FOV 150 down, 1000 lm", lm=1000, spot=sp(150))
    t("non-shadow spot FOV 120 down, 1000 lm", lm=1000, spot=sp(120))
    t("non-shadow spot FOV 90 down, 1000 lm", lm=1000, spot=sp(90))
    t("non-shadow spot FOV 60 down, 500 lm", lm=500, spot=sp(60))
    t("non-shadow spot FOV 30 down, 250 lm", lm=250, spot=sp(30))
    t("omni, ref fade 1.4", ref={"fade": 1.4})
    t("omni 6 m up", h=6.0)
    t("omni 6 m up, ref fade 1 radius -4", h=6.0, ref={"fade": 1.0, "radius": -4.0})
    t("omni 6 m up, ref fade 1 radius +4", h=6.0, ref={"fade": 1.0, "radius": 4.0})
    t("omni 6 m up, ref fade 1 end cap 4", h=6.0, ref={"fade": 1.0, "end_cap": 4.0})
    t("non-shadow spot FOV 150 6 m up, 1000 lm", lm=1000, h=6.0, spot=sp(150))
    t("non-shadow spot FOV 150, ref fade 1 fov +20, 1000 lm", lm=1000, spot=sp(150), ref={"fade": 1.0, "fov": 20.0})
    for rot in ((30, 300, 0), (330, 300, 0), (0, 300, 90), (0, 300, 270), (30, 270, 0), (0, 240, 0)):
        t(f"big tile, non-shadow spot FOV 60 3 m up, rot {rot}", lm=1000, h=3.0, spot=sp(60, rot), big=True)
    assert len(out) == COLS * ROWS
    return out


def study4_layout():
    """Round 4 (2026-12-01): narrow spots light nothing straight below (round 3, every rotation, vanilla base too):
    shadowing or aim? Non-shadow narrow spots, shadow spots with a shadow depth bias (vanilla placements: 0.15 - 0.3),
    and the aim rotations again on big tiles with non-shadow spots."""
    out = [s for s in study_layout() if s["role"] == "ladder"]

    def t(note, lm=TEST_LM, h=2.0, spot=None, ref=None, big=False):
        out.append({"role": "test", "value": len(out), "note": note, "height_m": h, "offset_m": 0.0, "lumens": lm,
                    "spot": spot, "ref": ref, **({"tile_scale": STUDY_BIG_TILE} if big else {})})
    sp = lambda fov, typ="ShadowSpotlight", rot=SPOT_DOWN: {"type": typ, "fov": fov, "rot_deg": list(rot)}
    t("non-shadow spot FOV 90 down", spot=sp(90, "NonShadowSpotlight"))
    t("non-shadow spot FOV 60 down, 1000 lm", lm=1000, spot=sp(60, "NonShadowSpotlight"))
    t("non-shadow spot FOV 30 down, 250 lm", lm=250, spot=sp(30, "NonShadowSpotlight"))
    t("shadow spot FOV 90, ref fade 1 bias 0.25", spot=sp(90), ref={"fade": 1.0, "bias": 0.25})
    t("shadow spot FOV 60, ref fade 1 bias 0.25, 1000 lm", lm=1000, spot=sp(60), ref={"fade": 1.0, "bias": 0.25})
    t("shadow spot FOV 150, ref fade 1 bias 0.25", spot=sp(150), ref={"fade": 1.0, "bias": 0.25})
    t("shadow spot FOV 60 6 m up, 4000 lm", h=6.0, spot=sp(60))
    t("non-shadow spot FOV 60 6 m up, 4000 lm", h=6.0, spot=sp(60, "NonShadowSpotlight"))
    t("shadow spot FOV 150 (round 1: 3.1)", spot=sp(150))
    t("non-shadow spot FOV 150 (round 1: 3.1)", spot=sp(150, "NonShadowSpotlight"))
    t("non-shadow spot FOV 120 down", spot=sp(120, "NonShadowSpotlight"))
    t("omni (= ladder 0)")
    for rot in ((0, 270, 0), (0, 300, 0), (0, 315, 90), (0, 315, 270), (0, 315, 0), (0, 315, 180)):
        t(f"big tile, non-shadow spot FOV 60 3 m up, rot {rot}", lm=1000, h=3.0, spot=sp(60, "NonShadowSpotlight", rot),
          big=True)
    assert len(out) == COLS * ROWS
    return out


def study3_layout():
    """Round 3 (2026-12-01): round 2's per-placement tests again with fade 1 (an override with fade 0 turns the light
    off: rounds 1 - 2's radius / end cap / fov tiles were off for that), and spots built on a vanilla spotlight
    (VANILLA_SPOT) instead of the omni turned into one (narrow omni-based spots lit nothing straight below)."""
    out = [s for s in study_layout() if s["role"] == "ladder"]

    def t(note, lm=TEST_LM, h=2.0, spot=None, ref=None, big=False):
        out.append({"role": "test", "value": len(out), "note": note, "height_m": h, "offset_m": 0.0, "lumens": lm,
                    "spot": spot, "ref": ref, **({"tile_scale": STUDY_BIG_TILE} if big else {})})
    vs = lambda fov, rot=SPOT_DOWN: {"type": "ShadowSpotlight", "fov": fov, "rot_deg": list(rot), "template": VANILLA_SPOT}
    t("omni, ref fade 1, radius +2", ref={"fade": 1.0, "radius": 2.0})
    t("omni, ref fade 1, radius 4", ref={"fade": 1.0, "radius": 4.0})
    t("omni, ref fade 1, radius -4", ref={"fade": 1.0, "radius": -4.0})
    t("omni, ref fade 1, end cap 6", ref={"fade": 1.0, "end_cap": 6.0})
    t("omni, ref fade 1, end cap 2.2", ref={"fade": 1.0, "end_cap": 2.2})
    t("vanilla spot FOV 150, ref fade 1, fov -30", spot=vs(150), ref={"fade": 1.0, "fov": -30.0})
    t("vanilla spot FOV 150 down", spot=vs(150))
    t("vanilla spot FOV 120 down", spot=vs(120))
    t("vanilla spot FOV 90 down", spot=vs(90))
    t("vanilla spot FOV 60 down, 1000 lm", lm=1000, spot=vs(60))
    t("vanilla spot FOV 60 rot (0, 90, 0), 1000 lm", lm=1000, spot=vs(60, (0, 90, 0)))
    t("omni-based spot FOV 60 down, 1000 lm", lm=1000,
      spot={"type": "ShadowSpotlight", "fov": 60, "rot_deg": list(SPOT_DOWN)})
    for rot in ((0, 270, 0), (0, 300, 0), (0, 315, 0), (0, 315, 90), (0, 315, 180), (0, 315, 270)):
        t(f"big tile, vanilla spot FOV 60 3 m up, rot {rot}", lm=1000, h=3.0, spot=vs(60, rot), big=True)
    assert len(out) == COLS * ROWS
    return out


def study_cell_json(model_rel, scale, spots=None, center=(0.0, 0.0)):
    """center: the tile model's geometry centre from its origin (m, unscaled; tile_center_m): each light hangs over it."""
    spots = spots or study_layout()
    cell = cell_json(model_rel, scale, STUDY_CELL)
    cell["refs"] = [r for r in cell["refs"] if not r["formkey"].startswith("CALIB:light")]
    for i, s in enumerate(spots):
        x, y = spot_xy(i)
        k = scale * (s.get("tile_scale") or 1.0)                # the tile's visible middle, not its origin
        x, y = x + center[0] * k, y + center[1] * k
        if s.get("tile_scale"):
            for r in cell["refs"]:
                if r["formkey"] == f"CALIB:tile{i:02d}":
                    r["scale"] = round(r["scale"] * s["tile_scale"], 3)
        light = {"radius": RADIUS_M * UNITS_PER_M, "color": [255, 255, 255], "fade": 1.0, "flicker": False,
                 "falloff_exponent": 1.0, "calib_lumens": round(s["lumens"] * STUDY_GAIN, 1)}
        if s["spot"]:
            light["study_spot"] = s["spot"]
        if s["ref"]:
            light["ref"] = s["ref"]
        cell["refs"].append({"formkey": f"CALIB:light{i:02d}", "type": "Light", "base_editor_id": "S2SStudyLight",
                             "model": "", "pos": [x * UNITS_PER_M, (y - s["offset_m"]) * UNITS_PER_M,
                                                  s["height_m"] * UNITS_PER_M],
                             "rot": [0.0, 0.0, 0.0], "scale": 1.0, "disabled": 0, "light": light})
    return cell


# ---- spread (2026-12-01, owner on the study's 1.6 m tiles: "Are those tiles big enough to see light fade and spread
# tho" - "Yes") ----------------------------------------------------------------------------------------------------
# FO4Port_S2SLightSpread: one light per pad, each pad a continuous 22 m floor (3 x 3 WRIntCastleFloorWoodMid01Quad,
# 7.31 m, centred), PAD_SPACING apart in a row along x; south of each pad its own ladder (LADDER_N tiles of
# WRIntCastleFloorWoodMid01 x0.5 under 1.5 m omnis of 2 m reach, lumens doubling) so each shot reads light, not
# pixels (the tone curve is the same everywhere in one frame). Shots: calib_shot.ps1 -X <pad x> per pad (make prints
# the commands); analyze --spread --shots <dir>: brightness profiles out from under each light.
SPREAD_CELL = "S2SLightSpread"
PAD_MODEL_RX = re.compile(r"WRIntCastleFloorWoodMid01Quad\.nif$", re.I)
LADDER_MODEL_RX = re.compile(r"WRIntCastleFloorWoodMid01\.nif$", re.I)
PAD_TILE_M = 7.31
PAD_SPACING_M = 40.0
LADDER_Y_M = -14.0
LADDER_N = 10
LADDER_STEP_M = 2.5
LADDER_LIGHT = {"h": 1.5, "r": 2.0, "lm0": 24.0}          # lumens lm0 x 2^k, k = 0 .. LADDER_N - 1
SPREAD_GAIN = 16.0
SPREAD_PADS = [
    {"note": "omni 3 m up, R 12", "h": 3.0, "r": 12.0},
    {"note": "shadow spot FOV 150 down, 3 m up, R 12", "h": 3.0, "r": 12.0,
     "spot": {"type": "ShadowSpotlight", "fov": 150, "rot_deg": [0, 270, 0]}},
    {"note": "shadow spot FOV 150 down, 6 m up, R 12", "h": 6.0, "r": 12.0,
     "spot": {"type": "ShadowSpotlight", "fov": 150, "rot_deg": [0, 270, 0]}},
    {"note": "shadow spot FOV 90 tilted 45 east, 3 m up, R 12", "h": 3.0, "r": 12.0, "x_off": -6.0,
     "spot": {"type": "ShadowSpotlight", "fov": 90, "rot_deg": [0, 315, 0]}},
    {"note": "the same, ref fade 0.5", "h": 3.0, "r": 12.0, "x_off": -6.0,
     "spot": {"type": "ShadowSpotlight", "fov": 90, "rot_deg": [0, 315, 0]}, "ref": {"fade": 0.5}},
    {"note": "omni 3 m up, R 8 (the template's)", "h": 3.0, "r": 8.0},
]
# 2026-12-02 (owner: "Yes" - test whether a light can drop the inverse square): TiledDeferredLight computes
# saturate(1 - (k d^2)^e)^2 x (bit ? 1 : 1 / (d^2 + 1)) with a per-light bit (docs/interior/lighting-model.md "What
# Starfield's shaders say"). LIGH flag 128 alone on omnis did not set it (2026-12-01). Vanilla carries 128 only on
# spotlights ("DirectSpot" / sun stand-ins), always with the unnamed bit 1: 129, 193 (+ DisableSpecular 64), 705
# (+ UsePbrValue 512). One candidate per pad ("light_flags", ORed into the light base by PluginSpike), the 150 degree
# down spot's own control beside them: `make --spread --pads flags`, shots flags_pad<i>.png.
_DOWN150 = {"type": "ShadowSpotlight", "fov": 150, "rot_deg": [0, 270, 0]}
SPREAD_FLAG_PADS = [
    {"note": "omni 3 m up, R 12, flags 129 (1 + 128)", "h": 3.0, "r": 12.0, "flags": 129},
    {"note": "shadow spot FOV 150 down, 3 m up, R 12 (control)", "h": 3.0, "r": 12.0, "spot": _DOWN150},
    {"note": "the same, flags 128", "h": 3.0, "r": 12.0, "spot": _DOWN150, "flags": 128},
    {"note": "the same, flags 1", "h": 3.0, "r": 12.0, "spot": _DOWN150, "flags": 1},
    {"note": "the same, flags 129 (1 + 128)", "h": 3.0, "r": 12.0, "spot": _DOWN150, "flags": 129},
    {"note": "non-shadow spot FOV 150 down, 3 m up, R 12, flags 193 (vanilla's direct spots)", "h": 3.0, "r": 12.0,
     "spot": {"type": "NonShadowSpotlight", "fov": 150, "rot_deg": [0, 270, 0]}, "flags": 193},
    {"note": "omni 3 m up, R 12, flags 1", "h": 3.0, "r": 12.0, "flags": 1},
]
# Round 2 (2026-12-02, after round 1: 128 cut the shadow spot's pool to a ~3.3 m disc at the same centre light; the
# non-shadow spot with 193 ran off the ladder, a flat bright disc): non-shadow spots at 1/16 of the lumens, 128 vs 64
# vs both, hung at 3 and 6 m (a beam without inverse square keeps its centre light when hung higher), cone 150 vs 90
_NS = {"type": "NonShadowSpotlight", "fov": 150, "rot_deg": [0, 270, 0]}
SPREAD_FLAG2_PADS = [
    {"note": "non-shadow spot FOV 150 down, 3 m up, 1/16 lm (control)", "h": 3.0, "r": 12.0, "spot": _NS, "lm": 1 / 16},
    {"note": "the same, flags 128", "h": 3.0, "r": 12.0, "spot": _NS, "lm": 1 / 16, "flags": 128},
    {"note": "the same, flags 193", "h": 3.0, "r": 12.0, "spot": _NS, "lm": 1 / 16, "flags": 193},
    {"note": "the same, flags 64", "h": 3.0, "r": 12.0, "spot": _NS, "lm": 1 / 16, "flags": 64},
    {"note": "non-shadow spot FOV 150, 6 m up, 1/16 lm, flags 128", "h": 6.0, "r": 12.0, "spot": _NS, "lm": 1 / 16,
     "flags": 128},
    {"note": "shadow spot FOV 150 down, 6 m up, flags 128", "h": 6.0, "r": 12.0, "spot": _DOWN150, "flags": 128},
    {"note": "non-shadow spot FOV 90 down, 3 m up, 1/16 lm, flags 128", "h": 3.0, "r": 12.0,
     "spot": dict(_NS, fov=90), "lm": 1 / 16, "flags": 128},
]
# Round 3 (2026-12-02, after round 2: flag 64 - Mutagen's "DisableSpecular" - removed the non-shadow spot's inverse
# square, 128 only cut its pool to a disc): 64 on the light types the conversion uses, omni and shadow spot, at 1/16 lm;
# hung 3 and 6 m (no inverse square: the centre stays), radius 12 and 6 (the window alone shapes the light)
SPREAD_FLAG3_PADS = [
    {"note": "omni 3 m up, R 12, 1/16 lm (control)", "h": 3.0, "r": 12.0, "lm": 1 / 16},
    {"note": "omni 3 m up, R 12, 1/16 lm, flags 64", "h": 3.0, "r": 12.0, "lm": 1 / 16, "flags": 64},
    {"note": "omni 6 m up, R 12, 1/16 lm, flags 64", "h": 6.0, "r": 12.0, "lm": 1 / 16, "flags": 64},
    {"note": "omni 3 m up, R 6, 1/16 lm, flags 64", "h": 3.0, "r": 6.0, "lm": 1 / 16, "flags": 64},
    {"note": "shadow spot FOV 150 down, 3 m up, R 12, 1/16 lm, flags 64", "h": 3.0, "r": 12.0, "spot": _DOWN150,
     "lm": 1 / 16, "flags": 64},
]
# Colour (2026-12-03, owner: "Investigate warmth"): the Skyrim twin's light colours (TWIN_PADS) on the same wood floor in
# Starfield, each light flag 64 as the build's, under the build's light settings, Skyrim's twin ambient (its env cube and
# cell ambient through the converter) and the warming gel: is a hearth-coloured light as orange on the floor as in
# Skyrim (twin_pad1)? Pad 3 has no light: the room's own base.
SPREAD_COLOUR_PADS = [
    {"note": "white omni 3 m up, R 12, flags 64", "h": 3.0, "r": 12.0, "lm": 1 / 16, "flags": 64, "color": [255, 255, 255]},
    {"note": "hearth-coloured omni (216, 170, 101), R 12, flags 64", "h": 3.0, "r": 12.0, "lm": 1 / 16, "flags": 64,
     "color": [216, 170, 101]},
    {"note": "window-coloured omni (205, 218, 217), R 12, flags 64", "h": 3.0, "r": 12.0, "lm": 1 / 16, "flags": 64,
     "color": [205, 218, 217]},
    {"note": "no light: the room's base alone", "h": 3.0, "r": 12.0, "color": None},
]
PAD_SETS = {"shape": (SPREAD_PADS, "spread_pad", "light_spread_result.json"),
            "colour": (SPREAD_COLOUR_PADS, "colour_pad", "light_spread_colour_result.json"),
            "flags3": (SPREAD_FLAG3_PADS, "flags3_pad", "light_spread_flags3_result.json"),
            "flags": (SPREAD_FLAG_PADS, "flags_pad", "light_spread_flags_result.json"),
            "flags2": (SPREAD_FLAG2_PADS, "flags2_pad", "light_spread_flags2_result.json")}


def pad_x(i, n=None):
    n = len(SPREAD_PADS) if n is None else n
    return (i - (n - 1) / 2) * PAD_SPACING_M


def spread_cell_json(pad_rel, ladder_rel, pads=None):
    pads = SPREAD_PADS if pads is None else pads
    refs = [{"formkey": "SPREAD:arrival", "type": "Static", "base_editor_id": "COCMarkerHeading", "model": "",
             "pos": [0.0, -STAND_M * UNITS_PER_M, 20.0], "rot": [0.0, 0.0, 0.0], "scale": 1.0, "disabled": 0},
            {"formkey": "SPREAD:stand", "type": "Static", "base_editor_id": "S2SCalibStand", "model": ladder_rel,
             "pos": [0.0, -STAND_M * UNITS_PER_M, 0.0], "rot": [0.0, 0.0, 0.0], "scale": 0.5, "disabled": 0}]

    def light(fk, x, y, h, r, lm, spot=None, ref=None, flags=0, color=None):
        L = {"radius": r * UNITS_PER_M, "color": list(color or [255, 255, 255]), "fade": 1.0, "flicker": False,
             "falloff_exponent": 1.0, "calib_lumens": round(lm * SPREAD_GAIN, 1)}
        if flags:
            L["light_flags"] = int(flags)
        if spot:
            L["study_spot"] = spot
        if ref:
            L["ref"] = ref
        return {"formkey": fk, "type": "Light", "base_editor_id": "S2SSpreadLight", "model": "",
                "pos": [x * UNITS_PER_M, y * UNITS_PER_M, h * UNITS_PER_M], "rot": [0.0, 0.0, 0.0], "scale": 1.0,
                "disabled": 0, "light": L}
    for i, p in enumerate(pads):
        cx = pad_x(i, len(pads))
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                refs.append({"formkey": f"SPREAD:pad{i}_{a + 1}{b + 1}", "type": "Static", "base_editor_id": "S2SPad",
                             "model": pad_rel, "pos": [(cx + a * PAD_TILE_M) * UNITS_PER_M, b * PAD_TILE_M * UNITS_PER_M,
                                                       0.0], "rot": [0.0, 0.0, 0.0], "scale": 1.0, "disabled": 0})
        if not ("color" in p and p["color"] is None):            # a colour pad without a light: the room's base
            refs.append(light(f"SPREAD:light{i}", cx + p.get("x_off", 0.0), 0.0, p["h"], p["r"],
                              TEST_LM * p.get("lm", 1.0), p.get("spot"), p.get("ref"), p.get("flags", 0), p.get("color")))
        for k in range(LADDER_N):
            x = cx + (k - (LADDER_N - 1) / 2) * LADDER_STEP_M
            refs.append({"formkey": f"SPREAD:lad{i}_{k}", "type": "Static", "base_editor_id": "S2SLadder",
                         "model": ladder_rel, "pos": [x * UNITS_PER_M, LADDER_Y_M * UNITS_PER_M, 0.0],
                         "rot": [0.0, 0.0, 0.0], "scale": 0.5, "disabled": 0})
            refs.append(light(f"SPREAD:ladlight{i}_{k}", x, LADDER_Y_M, LADDER_LIGHT["h"], LADDER_LIGHT["r"],
                              LADDER_LIGHT["lm0"] * 2 ** k))
    return {"schema_version": 2, "cell": SPREAD_CELL, "cell_formkey": None, "refs": refs}


def model_rel_matching(manifest, rx):
    for it in manifest.get("items", []):
        src = it["source"].replace("/", "\\")
        if rx.search(src):
            return re.sub(r"^meshes\\", "", src, flags=re.I)
    return None


def _models(h, r):
    """Brightness on the floor r m across from under a light h m up, relative to straight under it: Starfield's
    measured point light (N.L x (1 - (d / R)^4) / (d^2 + 1.8)) and Skyrim's (N.L x (1 - (d / R)^2), gamma space,
    linearised ^2.2) for the same R."""
    def sf(rr, R):
        d = math.hypot(h, rr)
        return (h / d) * max(0.0, 1 - (d / R) ** 4) / (d * d + 1.8)

    def sk(rr, R):
        d = math.hypot(h, rr)
        return ((h / d) * max(0.0, 1 - (d / R) ** 2)) ** 2.2
    return sf, sk


def spread_profiles(img_lum, blobs_pad, ladder_vals, pad, pad_box):
    """Radial (or, tilted spot, along x) brightness profile from a pad's shot: pixels -> light through the ladder
    (log2 lumens, piecewise linear), binned by distance from the light's floor point. pad_box: (y0, x0, y1, x1)
    pixels of the 3 x 3 pad (22 m square)."""
    import numpy as np
    lad = sorted(zip(ladder_vals, range(LADDER_N)))

    def light_of(v):
        for (v0, k0), (v1, k1) in zip(lad, lad[1:]):
            if v0 <= v <= v1 and v1 > v0:
                return 2 ** (k0 + (k1 - k0) * (v - v0) / (v1 - v0))
        return None
    y0, x0, y1, x1 = (int(v) for v in pad_box)
    side = 3 * PAD_TILE_M
    v = img_lum[y0:y1, x0:x1]
    ys, xs = np.mgrid[y0:y1, x0:x1]
    # the camera is a little off vertical: the pad shows as a trapezoid, so x is metres across each row's own edges
    # (blobs_pad: the pad's mask over the same box), y metres down the box
    if blobs_pad is not None:
        mk = blobs_pad
        left = np.array([np.argmax(r) if r.any() else 0 for r in mk], float)
        right = np.array([len(r) - np.argmax(r[::-1]) if r.any() else len(r) for r in mk], float)
        width = np.maximum(right - left, 1.0)
        dx = ((xs - x0) - left[:, None]) / width[:, None] * side - side / 2 - pad.get("x_off", 0.0)
    else:
        dx = (xs - x0) / (x1 - x0) * side - side / 2 - pad.get("x_off", 0.0)
    dy = (ys - y0) / (y1 - y0) * side - side / 2
    out = []
    tilted = "x_off" in pad
    for r in np.arange(0.0, 10.5, 0.5):
        if tilted:                                              # along x through the floor point, 1 m wide band
            m = (np.abs(dy) < 0.5) & (np.abs(dx - r) < 0.25)
        else:
            rr = np.hypot(dx, dy)
            m = (rr >= max(0.0, r - 0.25)) & (rr < r + 0.25)
        if m.sum() < 20:
            break
        val = float(np.median(v[m]))
        out.append((float(r), light_of(val)))
    return out


# ---- the Skyrim twin (2026-12-01, owner: "What tests can we run to definitely figure out the rest of the lighting
# unknowns" - "Yes build it") ----------------------------------------------------------------------------------------
# S2SLightTwin.esp (dotnet/SkyLightTwin from make --twin's spec): the spread cell's layout in Skyrim - the same pads
# (vanilla WRIntCastleFloorWoodMid01Quad 0D06CF) and ladder tiles (WRIntCastleFloorWoodMid01 08780F x0.5), the same
# positions (metres x 70 = Skyrim units), Skyrim lights copied from WRInteriorLightBounce01 (074ED6: steady, no
# shadow) with their radius / colour / fade set. The ladder steps the fade (Skyrim's light is colour x fade):
# TWIN_LADDER_FADE0 x 2^k. Dragonsreach's lighting template (06175D) and image space (036ED2), so the ambient and the
# tone curve are the room's; pad 5 has no light (its ambient alone). Pad 3: Skyrim's shadow omni and a pillar 3 m east.
TWIN_CELL = "S2SLightTwin"
TWIN_PLUGIN = "S2SLightTwin.esp"
TWIN_PAD_BASE, TWIN_LADDER_BASE, TWIN_PILLAR_BASE = "0D06CF", "08780F", "087837"
TWIN_LIGHT_TEMPLATE, TWIN_LIGHTING_TEMPLATE, TWIN_IMAGE_SPACE = "074ED6", "06175D", "036ED2"
TWIN_LADDER_FADE0 = 0.0625
# Dragonsreach's own XCLL values (its export's "lighting": template 06175D), fog off: through the template the pads
# were hazed out from 18 m up (2026-12-01)
TWIN_CELL_LIGHTING = {"ambient": [91, 80, 64], "directional": [64, 73, 74],
                      "directional_ambient": {"x+": [100, 80, 67], "x-": [81, 80, 61], "y+": [91, 83, 64],
                                              "y-": [91, 76, 64], "z+": [43, 38, 29], "z-": [138, 121, 99]}}
TWIN_PADS = [
    {"note": "white omni 3 m up, R 12", "h": 3.0, "r": 12.0, "color": [255, 255, 255]},
    {"note": "hearth-coloured omni (216, 170, 101), R 12", "h": 3.0, "r": 12.0, "color": [216, 170, 101]},
    {"note": "window-coloured omni (205, 218, 217), R 12", "h": 3.0, "r": 12.0, "color": [205, 218, 217]},
    {"note": "white shadow omni 3 m up, R 12, a pillar 3 m east", "h": 3.0, "r": 12.0, "color": [255, 255, 255],
     "shadow": True, "pillar_east_m": 3.0},
    {"note": "white omni 3 m up, R 8", "h": 3.0, "r": 8.0, "color": [255, 255, 255]},
    {"note": "no light: the room's ambient alone", "h": 3.0, "r": 12.0, "color": None},
]


def twin_spec():
    """The Skyrim twin's spec for dotnet/SkyLightTwin: positions in Skyrim units."""
    U = UNITS_PER_M
    statics = [{"base": "000032", "pos": [0.0, -STAND_M * U, 20.0], "rot_deg": [0, 0, 0]}]   # COCMarkerHeading
    lights = []
    for i, p in enumerate(TWIN_PADS):
        cx = pad_x(i)
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                statics.append({"base": TWIN_PAD_BASE, "pos": [(cx + a * PAD_TILE_M) * U, b * PAD_TILE_M * U, 0.0]})
        if p["color"]:
            lights.append({"pos": [cx * U, 0.0, p["h"] * U], "radius": p["r"] * U, "color": p["color"], "fade": 1.0,
                           "shadow": bool(p.get("shadow"))})
        if p.get("pillar_east_m"):
            statics.append({"base": TWIN_PILLAR_BASE, "pos": [(cx + p["pillar_east_m"]) * U, 0.0, 0.0]})
        for k in range(LADDER_N):
            x = cx + (k - (LADDER_N - 1) / 2) * LADDER_STEP_M
            statics.append({"base": TWIN_LADDER_BASE, "pos": [x * U, LADDER_Y_M * U, 0.0], "scale": 0.5})
            lights.append({"pos": [x * U, LADDER_Y_M * U, LADDER_LIGHT["h"] * U], "radius": LADDER_LIGHT["r"] * U,
                           "color": [255, 255, 255], "fade": TWIN_LADDER_FADE0 * 2 ** k})
    return {"cell": TWIN_CELL, "light_template": TWIN_LIGHT_TEMPLATE, "lighting_template": TWIN_LIGHTING_TEMPLATE,
            "image_space": TWIN_IMAGE_SPACE, "cell_lighting": TWIN_CELL_LIGHTING, "statics": statics, "lights": lights}


def cmd_twin_make(a):
    spec = twin_spec()
    out = os.path.join(a.work, "light_twin_spec.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(spec, fh, indent=1)
    print(f"Skyrim twin spec -> {out}: {len(spec['statics'])} statics, {len(spec['lights'])} lights; build with "
          f"dotnet run --project dotnet\\SkyLightTwin -- {out} <work>\\{TWIN_PLUGIN} <Skyrim Data>\\Skyrim.esm")
    for i, p in enumerate(TWIN_PADS):
        print(f"  pad {i} ({p['note']}): x {pad_x(i):g} m = {pad_x(i) * UNITS_PER_M:g} units")


def _blobs(rgb, step=4):
    """Connected regions that differ from the frame's median colour (the void), on a 1/step grid: [(y0, x0, y1, x1,
    n)] in full-size pixels, largest first."""
    import numpy as np
    small = rgb[::step, ::step]
    bg = np.median(small.reshape(-1, 3), 0)
    mask = np.abs(small - bg).max(2) > 0.03
    h, w = mask.shape
    seen = np.zeros((h, w), bool)
    out = []
    for y_, x_ in zip(*np.nonzero(mask)):
        if seen[y_, x_]:
            continue
        stack, pts = [(int(y_), int(x_))], []
        seen[y_, x_] = True
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        a = np.array(pts)
        out.append((a[:, 0].min() * step, a[:, 1].min() * step, (a[:, 0].max() + 1) * step, (a[:, 1].max() + 1) * step,
                    len(pts)))
    return sorted(out, key=lambda b: -b[4])


def colour_room(work, cell):
    """The colour pads' room as the build lights an interior: Skyrim's twin lighting (TWIN_CELL_LIGHTING) as the
    cell's ambient and env cube at the fill's ambient scale, the build's light settings (INTERIOR_LIGHTING + the fill's
    daylight / hearth / exponent; no fill lights here), exact lumens. Returns the lighting.json entry."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import make_skyrim_interior as MSI
    cell["skyrim_lighting"] = dict(TWIN_CELL_LIGHTING)
    MSI.write_ambient_cube(work, cell, MSI.FILL["ambient"])
    entry = {**MSI.INTERIOR_LIGHTING, "LIGHT_RADIUS_EXPONENT": MSI.FILL_LIGHTING["LIGHT_RADIUS_EXPONENT"],
             **MSI.FILL["lighting"], "LIGHT_MERGE_M": "0.05", "LIGHT_ADAPT": "0"}
    return entry


def cmd_spread_make(a):
    work = a.work
    with open(os.path.join(work, "convert", "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    pad_rel, lad_rel = model_rel_matching(manifest, PAD_MODEL_RX), model_rel_matching(manifest, LADDER_MODEL_RX)
    if not (pad_rel and lad_rel):
        sys.exit("WRIntCastleFloorWoodMid01(Quad) not converted in this batch (Dragonsreach's lab batch has them)")
    pads, prefix, _ = PAD_SETS[getattr(a, "pads", "shape")]
    cell = spread_cell_json(pad_rel, lad_rel, pads)
    path = os.path.join(work, "cells", SPREAD_CELL + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(cell, fh, indent=1)
    txt = os.path.join(work, "cells.txt")
    lines = []
    if os.path.exists(txt):
        with open(txt, encoding="utf-8") as fh:
            lines = [ln.strip() for ln in fh if ln.strip() and not ln.strip().endswith(SPREAD_CELL + ".json")]
    with open(txt, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines + [path]) + "\n")
    lj = os.path.join(work, "convert", "lighting.json")
    cfg = {}
    if os.path.exists(lj):
        with open(lj, encoding="utf-8") as fh:
            cfg = json.load(fh)
    cfg[SPREAD_CELL] = dict(CALIB_LIGHTING)
    if getattr(a, "pads", "shape") == "colour":
        cfg[SPREAD_CELL] = colour_room(work, cell)
        with open(path, "w", encoding="utf-8") as fh:              # with its env cube (write_ambient_cube)
            json.dump(cell, fh, indent=1)
    with open(lj, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=1)
    print(f"spread cell FO4Port_{SPREAD_CELL}: {len(pads)} pads -> {path}")
    for i, p in enumerate(pads):
        print(f"  pad {i} ({p['note']}): calib_shot.ps1 -Cell FO4Port_{SPREAD_CELL} -X {pad_x(i, len(pads)):g} -Height 34 "
              f"-Y -8 -Out <dir>\\{prefix}{i}.png")


def cmd_spread_analyze(a, pads=None, prefix="spread_pad", out_name="light_spread_result.json"):
    pads = pads or SPREAD_PADS
    import numpy as np
    from PIL import Image
    res = {}
    for i, p in enumerate(pads):
        shot = os.path.join(a.shots, f"{prefix}{i}.png")
        if not os.path.exists(shot):
            continue
        img = np.asarray(Image.open(shot).convert("RGB")).astype(float) / 255
        lin = np.where(img <= 0.04045, img / 12.92, ((img + 0.055) / 1.055) ** 2.4)
        lum = lin @ np.array([0.2126, 0.7152, 0.0722])
        blobs = _blobs(img)
        h, w = lum.shape
        pad = min((b for b in blobs[:6]), key=lambda b: abs((b[1] + b[3]) / 2 - w / 2) - b[4] * 1e-6)
        tile_px = (pad[3] - pad[1]) / (3 * PAD_TILE_M) * 1.83
        lad = [b for b in blobs if b[0] > pad[2] and (b[3] - b[1]) > tile_px * 0.5 and (b[2] - b[0]) < tile_px * 2
               and abs((b[1] + b[3]) / 2 - (pad[1] + pad[3]) / 2) < (pad[3] - pad[1])]
        lad = sorted(lad, key=lambda b: b[1])
        # Skyrim's bloom joins the brightest tiles into one blob (2026-12-02): split a blob wider than one tile step
        # into equal parts at the step of the single tiles
        singles = [b for b in lad if (b[3] - b[1]) < tile_px * 1.6]
        if len(singles) >= 2 and len(lad) < LADDER_N:
            cs = sorted((b[1] + b[3]) / 2 for b in singles)
            step = float(np.median(np.diff(cs)))
            split = []
            for b in lad:
                n = max(1, int(round((b[3] - b[1]) / step))) if (b[3] - b[1]) >= tile_px * 1.6 else 1
                w_ = (b[3] - b[1]) / n
                split += [(b[0], int(b[1] + j * w_), b[2], int(b[1] + (j + 1) * w_), b[4] // n) for j in range(n)]
            lad = split
        lad = sorted(sorted(lad, key=lambda b: b[0])[:LADDER_N], key=lambda b: b[1])
        if len(lad) != LADDER_N:
            print(f"pad {i}: found {len(lad)} ladder tiles, expected {LADDER_N}: skipped")
            continue
        vals = []
        for y0, x0, y1, x1, _ in lad:
            cy, cx, ry, rx = (y0 + y1) / 2, (x0 + x1) / 2, (y1 - y0) * 0.2, (x1 - x0) * 0.2
            vals.append(float(np.median(lum[int(cy - ry):int(cy + ry), int(cx - rx):int(cx + rx)])))
        bg = np.median(img[::4, ::4].reshape(-1, 3), 0)
        mk = np.abs(img[pad[0]:pad[2], pad[1]:pad[3]] - bg).max(2) > 0.03
        prof = spread_profiles(lum, mk, vals, p, pad[:4])
        sf, sk = _models(p["h"], 0)
        base = next((v for _, v in prof if v), None)
        rows = []
        for r, v in prof:
            rows.append({"r": r, "light": v, "rel": round(v / base, 4) if v and base else None,
                         "sf_model": round(sf(r, p["r"]) / sf(0, p["r"]), 4),
                         "skyrim_R": round(sk(r, p["r"]) / sk(0, p["r"]), 4)})
        res[i] = {"note": p["note"], "ladder_monotonic": vals == sorted(vals), "profile": rows}
        print(f"pad {i}: {p['note']}  (ladder {'ok' if vals == sorted(vals) else 'NOT monotonic'})")
        print("     r m   light/at 0   Starfield model   Skyrim (same R)")
        for row in rows:
            print(f"   {row['r']:5.1f}   {row['rel'] if row['rel'] is not None else 'off ladder':>10}   "
                  f"{row['sf_model']:>10}   {row['skyrim_R']:>10}")
    out = os.path.join(a.work, out_name)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print(f"written: {out}")


def layout_path(work, cell=CELL):
    return os.path.join(work, "light_calib_layout.json" if cell == CELL else f"light_calib_layout_{cell}.json")


def cell_json(model_rel, scale, cell=CELL):
    refs = [{"formkey": "CALIB:arrival", "type": "Static", "base_editor_id": "COCMarkerHeading", "model": "",
             "pos": [0.0, -STAND_M * UNITS_PER_M, 20.0], "rot": [0.0, 0.0, 0.0], "scale": 1.0,
             "disabled": 0},
            {"formkey": "CALIB:stand", "type": "Static", "base_editor_id": "S2SCalibStand", "model": model_rel,
             "pos": [0.0, -STAND_M * UNITS_PER_M, 0.0], "rot": [0.0, 0.0, 0.0], "scale": scale,
             "disabled": 0}]
    for i, (role, val, fexp, h, lm) in enumerate(layout()):
        x, y = spot_xy(i)
        refs.append({"formkey": f"CALIB:tile{i:02d}", "type": "Static", "base_editor_id": "S2SCalibTile",
                     "model": model_rel, "pos": [x * UNITS_PER_M, y * UNITS_PER_M, 0.0], "rot": [0.0, 0.0, 0.0],
                     "scale": scale, "disabled": 0})
        refs.append({"formkey": f"CALIB:light{i:02d}", "type": "Light", "base_editor_id": "S2SCalibLight",
                     "model": "", "pos": [x * UNITS_PER_M, y * UNITS_PER_M, h * UNITS_PER_M],
                     "rot": [0.0, 0.0, 0.0], "scale": 1.0, "disabled": 0,
                     "light": {"radius": RADIUS_M * UNITS_PER_M, "color": [255, 255, 255], "fade": 1.0,
                               "flicker": False, "falloff_exponent": fexp, "calib_lumens": round(lm, 1),
                               **({"area_radius_m": area_radius(role)} if area_radius(role) else {})}})
    return {"schema_version": 2, "cell": cell, "cell_formkey": None, "refs": refs}


def cmd_make(a):
    work = a.work
    with open(os.path.join(work, "convert", "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    pick = pick_floor(manifest)
    if pick is None:
        sys.exit("no converted floor model in the manifest (convert the batch first)")
    model_rel, src = pick
    size = tile_size_m(work, manifest, src)
    scale = round(min(1.0, TILE_M / size), 3) if size else 0.3
    study = getattr(a, "study", False)
    name = STUDY_CELL if study else FLAT_CELL if getattr(a, "flat", False) else CELL
    spots = ({2: study2_layout, 3: study3_layout, 4: study4_layout, 5: study5_layout}.get(getattr(a, "round", 1) or 1, study_layout)()) if study else None
    cell = (study_cell_json(model_rel, scale, spots, tile_center_m(work, manifest, src)) if study
            else cell_json(model_rel, scale, name))
    path = os.path.join(work, "cells", name + ".json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(cell, fh, indent=1)
    txt = os.path.join(work, "cells.txt")
    lines = []
    if os.path.exists(txt):
        with open(txt, encoding="utf-8") as fh:
            lines = [ln.strip() for ln in fh]
    lines = [ln for ln in lines if ln and not ln.endswith(os.sep + name + ".json")
             and not ln.endswith("/" + name + ".json")] + [path]
    with open(txt, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    lj = os.path.join(work, "convert", "lighting.json")
    cfg = {}
    if os.path.exists(lj):
        with open(lj, encoding="utf-8") as fh:
            cfg = json.load(fh)
    cfg[name] = dict(CALIB_LIGHTING, **(FLAT_LIGHTING if name == FLAT_CELL else {}))
    with open(lj, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=1)
    with open(layout_path(work, name), "w", encoding="utf-8") as fh:
        json.dump({"model": model_rel, "scale": scale, "tile_m": size, "cols": COLS, "rows": ROWS,
                   "spots": spots if study else
                   [dict(zip(("role", "value", "falloff_exponent", "height_m", "lumens"), s)) for s in layout()]},
                  fh, indent=1)
    print(f"light calibration cell FO4Port_{name}: {COLS * ROWS} tiles of {model_rel} x{scale} "
          f"({size or 0:.2f} m model), {SPACING_M:g} m apart -> {path}")


# ---- analyze ------------------------------------------------------------------------------------------------------
def find_tiles(rgb, n):
    """The tiles of a screenshot (H x W x 3, 0..1): [(cy, cx, ys, xs)] in grid order (row 0 = the far row, north).
    The cell's void renders flat grey (owner 2026-11-21): a tile is any blob that differs from the image's median colour;
    the n (+1: the arrival tile) largest are kept. With the arrival tile in view it marks south, so a view looking back
    the other way is turned round; without it, north is up."""
    import numpy as np
    bg = np.median(rgb.reshape(-1, 3), 0)
    mask = np.abs(rgb - bg).max(2) > 0.03
    for _ in range(4):                                    # close gaps in pale tiles (4-neighbour dilation)
        m = mask.copy()
        m[1:] |= mask[:-1]
        m[:-1] |= mask[1:]
        m[:, 1:] |= mask[:, :-1]
        m[:, :-1] |= mask[:, 1:]
        mask = m
    h, w = mask.shape
    seen = np.zeros((h, w), bool)
    blobs = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        stack, ys, xs = [(int(y0), int(x0))], [], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            ys.append(y)
            xs.append(x)
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    stack.append((yy, xx))
        ys, xs = np.array(ys), np.array(xs)
        blobs.append(((ys.min() + ys.max()) / 2.0, (xs.min() + xs.max()) / 2.0, ys, xs))
    blobs = sorted(blobs, key=lambda b: -len(b[2]))[:n + 1]
    flip = False
    if len(blobs) == n + 1:
        # the arrival tile is 4 grid steps south of the grid: the blob farthest from its nearest neighbour
        def nn(b):
            return min(math.hypot(b[0] - o[0], b[1] - o[1]) for o in blobs if o is not b)
        gaps = sorted(nn(b) for b in blobs)
        stand = max(blobs, key=nn)
        if nn(stand) > 2.0 * gaps[len(gaps) // 2]:
            cy = float(np.median([b[0] for b in blobs if b is not stand]))
            blobs = [b for b in blobs if b is not stand]
            flip = stand[0] < cy                          # the arrival tile (south) at the top: looking back north->south
        else:
            blobs = blobs[:n]
    if len(blobs) < n:
        return blobs
    blobs = blobs[:n]
    sgn = -1 if flip else 1
    blobs.sort(key=lambda b: sgn * b[0])
    rows = [sorted(blobs[i:i + COLS], key=lambda b: sgn * b[1]) for i in range(0, n, COLS)]
    return [b for r in rows for b in r]


def tile_value(lum, blob):
    """Median luminance of the middle 40 % of a blob's box (inside the tile whatever its outline)."""
    import numpy as np
    cy, cx, ys, xs = blob
    ry, rx = max(1, (ys.max() - ys.min()) * 0.2), max(1, (xs.max() - xs.min()) * 0.2)
    return float(np.median(lum[int(cy - ry):int(cy + ry) + 1, int(cx - rx):int(cx + rx) + 1]))


def h1(d, r=RADIUS_M):
    """The first hypothesis (windowed inverse square), kept for the printout."""
    return max(0.0, 1 - (d / r) ** 4) ** 2 / (d * d)


def skyrim(d, r=RADIUS_M):
    return max(0.0, 1 - (d / r) ** 2)


def analyze(values, spots):
    """{"ladder": [(log2 lumens ratio, value)], "tests": [{role, d, measured, h1, skyrim}]}: each test tile's value
    read off the ladder (piecewise linear in log2 lumens), as falloff(d) / falloff(LADDER_HEIGHT_M)."""
    lad = sorted(((math.log2(s[4] / TEST_LM), v) for s, v in zip(spots, values) if s[0] == "ladder"),
                 key=lambda t: t[1])
    out = {"ladder": lad, "tests": []}
    for s, v in zip(spots, values):
        if not s[0].startswith("test"):
            continue
        m = None
        for (l0, v0), (l1, v1) in zip(lad, lad[1:]):
            if v0 <= v <= v1 and v1 > v0:
                m = 2 ** (l0 + (l1 - l0) * (v - v0) / (v1 - v0))
                break
        d = s[1]
        out["tests"].append({"role": s[0], "d": d, "value": round(v, 5),
                             "measured": None if m is None else round(m, 4),
                             "h1": round(h1(d) / h1(LADDER_HEIGHT_M), 4),
                             "skyrim": round(skyrim(d) / skyrim(LADDER_HEIGHT_M), 4)})
    return out


def sf_point(h, off, r=RADIUS_M):
    """A Starfield point light's light on the floor, measured falloff (lighting-model.md): N.L x (1 - (d / r)^4) /
    (d^2 + 1.8), for a light h up and off across from the point."""
    d = math.hypot(h, off)
    return (h / d) * max(0.0, 1 - (d / r) ** 4) / (d * d + 1.8) if d < r else 0.0


def study_results(values, spots):
    """[{note, measured (x the ladder's 4000 lm omni at 2 m, per TEST_LM), omni_model}] for the study's test tiles."""
    lad = sorted(((math.log2(s["lumens"] / TEST_LM), v) for s, v in zip(spots, values) if s["role"] == "ladder"),
                 key=lambda t: t[1])
    out = []
    for s, v in zip(spots, values):
        if s["role"] != "test":
            continue
        m = None
        for (l0, v0), (l1, v1) in zip(lad, lad[1:]):
            if v0 <= v <= v1 and v1 > v0:
                m = 2 ** (l0 + (l1 - l0) * (v - v0) / (v1 - v0))
                break
        if m is None and lad:
            m = "above" if v > lad[-1][1] else "below"
        out.append({"note": s["note"], "value": round(v, 5),
                    "measured": round(m * TEST_LM / s["lumens"], 3) if isinstance(m, float) else m,
                    "omni_model": round(sf_point(s["height_m"], s["offset_m"]) / sf_point(LADDER_HEIGHT_M, 0.0), 3)})
    return out


def cmd_analyze(a):
    import numpy as np
    from PIL import Image
    img = np.asarray(Image.open(a.shot).convert("RGB")).astype(float) / 255
    lin = np.where(img <= 0.04045, img / 12.92, ((img + 0.055) / 1.055) ** 2.4)
    lum = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
    if getattr(a, "study", False):
        with open(layout_path(a.work, STUDY_CELL), encoding="utf-8") as fh:
            spots = json.load(fh)["spots"]
        blobs = find_tiles(img, len(spots))
        if len(blobs) != len(spots):
            sys.exit(f"found {len(blobs)} tiles, expected {len(spots)}: look straight down with the whole grid in view")
        res = study_results([tile_value(lum, b) for b in blobs], spots)
        print("light on the tile, x a 4000 lm omni 2 m above (per 4000 lm)   | a point light there by the measured falloff")
        for r in res:
            print(f"  {r['note']:48} {r['measured'] if r['measured'] is not None else '?':>8}   | {r['omni_model']}")
        out = os.path.join(a.work, "light_study_result.json")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
        print(f"written: {out}")
        return
    with open(layout_path(a.work, FLAT_CELL if getattr(a, "flat", False) else CELL), encoding="utf-8") as fh:
        spots = [tuple(s[k] for k in ("role", "value", "falloff_exponent", "height_m", "lumens"))
                 for s in json.load(fh)["spots"]]
    blobs = find_tiles(img, len(spots))
    if len(blobs) != len(spots):
        sys.exit(f"found {len(blobs)} tiles, expected {len(spots)}: look straight down with the whole grid in view")
    res = analyze([tile_value(lum, b) for b in blobs], spots)
    print("falloff relative to the ladder height (2 m): measured / H1 inverse square / Skyrim")
    for t in res["tests"]:
        print(f"  {t['role']:9} {t['d']:4.1f} m  {t['measured'] if t['measured'] is not None else 'off ladder':>10}"
              f"  {t['h1']:8.3f}  {t['skyrim']:8.3f}")
    out = os.path.join(a.work, "light_calib_result" + ("_flat" if getattr(a, "flat", False) else "") + ".json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    print(f"written: {out}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("make", "analyze"))
    ap.add_argument("--work", required=True)
    ap.add_argument("--shot", help="analyze: the screenshot")
    ap.add_argument("--flat", action="store_true", help="the flat-light copy (FO4Port_S2SLightCalibFlat, FLAT_LIGHTING)")
    ap.add_argument("--round", type=int, default=1, help="--study: the round (1: study_layout, 2, 3)")
    ap.add_argument("--study", action="store_true",
                    help="the light study (FO4Port_S2SLightStudy: spotlights, aiming, per-placement overrides)")
    ap.add_argument("--spread", action="store_true", help="the spread cell (FO4Port_S2SLightSpread): make / analyze")
    ap.add_argument("--shots", help="analyze --spread: the folder with spread_pad<i>.png (--twin: twin_pad<i>.png)")
    ap.add_argument("--twin", action="store_true", help="the Skyrim twin (S2SLightTwin.esp): make the spec / analyze")
    ap.add_argument("--pads", choices=sorted(PAD_SETS), default="shape",
                    help="--spread: shape (the 2026-12-01 pads) or flags (LIGH flag candidates for no inverse square)")
    a = ap.parse_args(argv)
    if a.twin:
        return cmd_twin_make(a) if a.cmd == "make" else cmd_spread_analyze(a, TWIN_PADS, "twin_pad", "light_twin_result.json")
    if a.spread:
        return cmd_spread_make(a) if a.cmd == "make" else cmd_spread_analyze(a, *PAD_SETS[a.pads])
    return cmd_make(a) if a.cmd == "make" else cmd_analyze(a)


if __name__ == "__main__":
    sys.exit(main())
