"""Light lab (2026-12-01, owner: "Do we need to create a small contained room, and try to light it and compare to a small
lit room in Skyrim so we can stop rerunning large stuff for lighting"): one small Skyrim room, built alone into its own
plugin (S2SLightLab.esm) several times over, each copy lit another way, so one short build compares several lightings
side by side, from the same camera spots, measured against Skyrim's own screenshots of the room.

    make     --work <lab work> --skyrim-data <Skyrim Data> [--cell WhiterunBreezehome] [--variants old,rig:2,rig:4,rig:8]
             after make_skyrim_interior.py batch --cells <cell> (no --exterior) and the model conversion: one cell per
             variant, FO4Port_Lab_<tag> (cells/Lab_<tag>.json, cells.txt = only those, convert/lighting.json), and the
             camera spots (lab_spots.json) the screenshots are taken from
    measure  --shots <folder> [--out <report.json>]   <variant>_<spot>.png and skyrim_<spot>.png -> per variant and
             spot: linear luminance p10 / 50 / 90, clipped and black shares, spottiness, warmth; each against Skyrim's

Variants (--variants, comma separated):
    old         the converted Skyrim lights with the cell's own settings (what the Whiterun build gives the room)
    old:power=P:ambient=A:radius=R   the same with LIGHT_POWER P (the lights' lumens x, Whiterun: 2), the ambient cube
                at scale A (Whiterun: 75) and LIGHT_RADIUS_SCALE R (their reach x, Whiterun: 1); any may be left out
    rig:<g>     the Starfield rig (lightmodel.starfield_rig) at gain g (lightmodel.RIG_GAIN is the build's: 8 = rig v2)
    fill:<g>[:power=P:ambient=A:edge=E]   the converted lights as old, plus the rig's fill omnis (starfield_rig
                fill=True) at gain g
    day=D:cool=C:hearth=H (old or fill)   the window lights' lumens x D and C mired cooler, the hearth light's x H
The lab's cells have no doors anywhere (no --exterior), no NPCs, no navmesh beyond the room's own. tools/owner/light_lab.ps1
runs it all."""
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
DEFAULT_CELL = "WhiterunBreezehome"
DEFAULT_VARIANTS = "old,rig:2,rig:4,rig:8"
RIG_LIGHTING = {"LIGHT_RIG": "starfield", "ENV_AMBIENT": "0", "CELL_AMBIENT": "template"}
EYE_M = 1.6
FLAT_M = 0.15
CLEAR_M = 1.0                 # a spot this far or more from anything at eye height, every way


# old:<key>=<value>: power = lighting.json LIGHT_POWER (the converted lights' lumens x), ambient = the ambient cube's
# scale, radius = LIGHT_RADIUS_SCALE (their reach x), edge = LIGHT_RADIUS_EXPONENT (the radius window's exponent:
# 1 since 2026-11-29, 4 = Starfield's own; measured 2026-12-01: 1 cuts the far part of each light)
# 2026-12-01 (Dragonsreach's windows and fire pit): day = DAYLIGHT_POWER (the window lights' lumens x), cool =
# DAYLIGHT_COOL_MIRED (their colour that many mired bluer, no warming gel), hearth = HEARTH_POWER (lightmodel.light_role)
# 2026-12-01 (Skyrim's pillar shadows): nofill = no fill light within that many metres of a shadow light (fill only,
# lightmodel.starfield_rig shadow_clear_m), spot = SHADOW_SPOT_LUMENS (the shadow spots' lumens x, default 0.37),
# fov = SHADOW_SPOT_FOV (their cone, default 150)
OLD_PARAMS = {"power": "LIGHT_POWER", "ambient": None, "radius": "LIGHT_RADIUS_SCALE", "edge": "LIGHT_RADIUS_EXPONENT",
              "day": "DAYLIGHT_POWER", "cool": "DAYLIGHT_COOL_MIRED", "hearth": "HEARTH_POWER", "nofill": None,
              "spot": "SHADOW_SPOT_LUMENS", "fov": "SHADOW_SPOT_FOV", "throw": "SHADOW_SPOT_RADIUS_SCALE",
              # an interior sun (PluginSpike SUN_*; 2026-12-01 probe): level 0 - 255, rotation XY / Z degrees, shadows 0/1
              "sun": "SUN_LEVEL", "xy": "SUN_XY", "z": "SUN_Z", "shade": "SUN_SHADOWS",
              # falloff exponent override, contact shadows 0/1, shadow spots as Rectangle area lights (metres)
              "ex": "LIGHT_FALLOFF_EXPONENT", "contact": "CONTACT_SHADOWS", "area": "SHADOW_SPOT_AREA_M",
              # 2026-12-01 (owner: "Build it"): window lights as tilted shadow spots (PluginSpike WINDOW_SPOTS):
              # win 1 = add, 2 = replace; wlm = their lumens x; wfov = their cone
              "win": None, "wlm": "WINDOW_SPOT_LUMENS", "wfov": "WINDOW_SPOT_FOV", "wrad": "WINDOW_SPOT_RADIUS_M",
              # 2026-12-02 (the Skyrim twin): the fill solve's tone exponent (lightmodel.TONE_EXP 1.39; default 2.2)
              "tone": None,
              # 2026-12-02 (window lights in small rooms): noday=1 solves the fill without Skyrim's window lights
              # (lightmodel.starfield_rig fill_without_daylight); noday=2 without any omni light ("omni"); noday=3 without
              # the window lights and the low shadow lights ("low", 2026-12-03)
              "noday": None,
              # 2026-12-03 (owner: "Investigate warmth"): shadows=1 keeps Skyrim's shadow lights as point lights
              # (PluginSpike SHADOW_LIGHTS omni; default spot: a low hearth becomes a spot aimed at the ceiling + a 2.5 m
              # glow); shadows=2 only the low ones (SHADOW_LIGHTS hang)
              "shadows": None}
WINDOW_MODES = {1: "add", 2: "replace"}
SHADOW_MODES = {1: "omni", 2: "hang"}      # shadows=2: only hanging shadow lights become spots, low ones stay point lights
FILL_LIGHTING = {"LIGHT_RIG": "add"}       # fill: the rig's fill lights beside the converted lights


def tag_of(spec: str) -> str:
    """'rig:4' -> 'rig4', 'old' -> 'old', 'old:power=4:ambient=45' -> 'oldp4a45' (the cell is Lab_<tag>)."""
    kind, *params = spec.split(":")
    tag = kind + "".join((k[0] + v) if v else k for k, _, v in (p.partition("=") for p in params))         if kind in ("old", "fill") else spec
    return re.sub(r"[^A-Za-z0-9]+", "", tag.replace(".", "p"))


def parse_variants(text: str) -> list:
    """'old,old:power=4:ambient=45,rig:2' -> [{"spec", "tag", "kind", "gain", "params"}]."""
    out = []
    for part in (p.strip() for p in text.split(",")):
        if not part:
            continue
        kind, _, val = part.partition(":")
        if kind in ("old", "fill"):
            params, gain = {}, None
            kvs = val.split(":") if val else []
            if kind == "fill":
                if not kvs or "=" in kvs[0]:
                    raise ValueError(f"--variants: {part!r}: fill:<gain>[:power=P][:ambient=A][:edge=E]")
                gain = float(kvs.pop(0))
            for kv in kvs:
                k, eq, v = kv.partition("=")
                if not eq or k not in OLD_PARAMS:
                    raise ValueError(f"--variants: {part!r}: old takes {', '.join(OLD_PARAMS)} (old:power=4:ambient=45)")
                params[k] = float(v)
            out.append({"spec": part, "tag": tag_of(part), "kind": kind, "gain": gain, "params": params})
        elif kind == "rig" and val:
            out.append({"spec": part, "tag": tag_of(part), "kind": "rig", "gain": float(val), "params": {}})
        else:
            raise ValueError(f"--variants: {part!r}: want old[:power=P][:ambient=A][:radius=R][:edge=E], "
                             "fill:<gain>[:...the same] or rig:<gain>")
    if len({v["tag"] for v in out}) != len(out):
        raise ValueError("--variants: two variants with the same name")
    return out


def variant_cell(cell: dict, v: dict, rig=None) -> dict:
    """A copy of the batch's cell JSON as the variant's own cell (Lab_<tag>): no Skyrim cell formkey (the variants are
    all copies of one Skyrim cell), the rig for a rig variant, none for "old"."""
    out = {k: val for k, val in cell.items() if k != "sf_rig"}
    out["cell"] = "Lab_" + v["tag"]
    out["cell_formkey"] = None
    out["lab_variant"] = v["spec"]
    if rig is not None:
        out["sf_rig"] = rig
    return out


def variant_lighting(base: dict, v: dict) -> dict:
    out = dict(base)
    if v["kind"] == "rig":
        out.update(RIG_LIGHTING)
    else:
        for k in RIG_LIGHTING:                 # the rig's own values only (Dragonsreach keeps CELL_AMBIENT skyrim)
            if out.get(k) == RIG_LIGHTING[k]:
                out.pop(k)
        for k, val in (v.get("params") or {}).items():
            if OLD_PARAMS.get(k):
                out[OLD_PARAMS[k]] = f"{val:g}"
            elif k == "win":
                out["WINDOW_SPOTS"] = WINDOW_MODES.get(int(val), "off")
            elif k == "shadows":
                out["SHADOW_LIGHTS"] = SHADOW_MODES.get(int(val), "spot")
        if v["kind"] == "fill":
            out.update(FILL_LIGHTING)
    return out


def heading_deg(frm, to) -> float:
    """Starfield's setangle z for looking from frm to to (x, y): 0 = +Y (north), clockwise (90 = +X)."""
    return round(math.degrees(math.atan2(to[0] - frm[0], to[1] - frm[1])) % 360.0, 1)


def navmesh_points(export) -> list:
    """(x, y, z) metres: the centre of every flat navmesh triangle of the cell (walkable floor only: no tabletops or
    beams; no stairs: a triangle rising FLAT_M or more is left out)."""
    out = []
    for n in export.get("navmeshes") or []:
        g = n.get("geometry") or {}
        vs = g.get("vertices") or []
        for t in g.get("triangles") or []:
            try:
                p = [vs[k] for k in t["v"]]
            except (IndexError, KeyError, TypeError):
                continue
            zs = [v[2] / UNITS_PER_M for v in p]
            if max(zs) - min(zs) < FLAT_M:
                out.append(tuple(sum(v[a] for v in p) / 3 / UNITS_PER_M for a in range(3)))
    return out


def sightlines(points, points_m, tris, n_dirs: int = 16, cap_m: float = 20.0):
    """Per point (feet), the open distance at eye height (EYE_M) in n_dirs headings (0 = north, clockwise)."""
    import numpy as np
    from fo4sf import gearfit
    hs = [2 * math.pi * k / n_dirs for k in range(n_dirs)]
    o = np.array([(x, y, z + EYE_M) for x, y, z in points for _ in hs], float)
    d = np.array([(math.sin(h), math.cos(h), 0.0) for _ in points for h in hs], float)
    t = gearfit.ray_hits(o, d, np.asarray(points_m, float), tris) if len(o) else np.zeros(0)
    return np.minimum(np.nan_to_num(t, posinf=cap_m), cap_m).reshape(len(points), n_dirs)


def _best_view(row, n_dirs):
    """(heading degrees, score): the heading whose fan (it and its neighbours either side) is most open."""
    fan = [row[k] + 0.5 * (row[(k - 1) % n_dirs] + row[(k + 1) % n_dirs]) for k in range(n_dirs)]
    k = max(range(n_dirs), key=lambda q: fan[q])
    return round(360.0 * k / n_dirs, 1), fan[k]


def camera_spots(export, points_m, tris, n_dirs: int = 16) -> list:
    """Fixed camera spots (metres, Starfield's units) for one room, the same in every variant and in Skyrim, on its
    navmesh (walkable floor), CLEAR_M or more from anything at eye height, each looking along its most open
    sightline:
      entrance  Skyrim's arrival point (the door's teleport destination);
      room      on the arrival's storey, 3 m or more from the entrance, the point nearest its lights' middle;
      back      on that storey, 4 m or more from both, looking another way (90 degrees or more from room's view);
      upstairs  on a storey 2 m or more over the arrival's, its most open view.
    Each: {"name", "x", "y", "z" (the floor), "heading"} (z: the player's feet)."""
    pts = navmesh_points(export)
    arr = (export.get("arrival") or {}).get("pos")
    if not pts:
        return []
    a = tuple(v / UNITS_PER_M for v in arr) if arr else pts[0]
    cand = [a] + pts
    view = sightlines(cand, points_m, tris, n_dirs)
    best = [_best_view(row, n_dirs) for row in view]
    out = [{"name": "entrance", "x": round(a[0], 2), "y": round(a[1], 2), "z": round(a[2], 2), "heading": best[0][0]}]
    clear = [float(row.min()) >= CLEAR_M for row in view]      # not up against a wall or a post (the eye's own room)
    same = [i for i in range(1, len(cand)) if abs(cand[i][2] - a[2]) < 1.0 and clear[i]]

    def far(i, others, m):
        return all(math.hypot(cand[i][0] - o["x"], cand[i][1] - o["y"]) >= m for o in others)

    def pick(name, idx):
        if idx:
            i = max(idx, key=lambda q: best[q][1])
            out.append({"name": name, "x": round(cand[i][0], 2), "y": round(cand[i][1], 2), "z": round(cand[i][2], 2),
                        "heading": best[i][0]})

    # room: the clear point nearest the middle of the storey's lights (a doorway's vestibule can look open to the
    # collision when a wall has none: the Drunken Huntsman's front door, 2026-12-01)
    lp = [tuple(v / UNITS_PER_M for v in r["pos"]) for r in export.get("refs") or []
          if r.get("type") == "Light" and not r.get("disabled") and abs(r["pos"][2] / UNITS_PER_M - a[2]) < 4.0]
    idx = [i for i in same if far(i, out, 3.0)]
    if lp and idx:
        mx, my = sum(p[0] for p in lp) / len(lp), sum(p[1] for p in lp) / len(lp)
        i = min(idx, key=lambda q: math.hypot(cand[q][0] - mx, cand[q][1] - my))
        out.append({"name": "room", "x": round(cand[i][0], 2), "y": round(cand[i][1], 2), "z": round(cand[i][2], 2),
                    "heading": best[i][0]})
    else:
        pick("room", idx)
    if len(out) > 1:
        h0 = out[1]["heading"]
        pick("back", [i for i in same if far(i, out, 4.0)
                      and abs((best[i][0] - h0 + 180) % 360 - 180) >= 90])
    up = [i for i in range(1, len(cand)) if cand[i][2] >= a[2] + 2.0 and clear[i]]
    if up:
        uz = min(cand[i][2] for i in up)
        pick("upstairs", [i for i in up if cand[i][2] < uz + 1.0])
    return out


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)


def cmd_make(a):
    from fo4sf import lightmodel, skyriminterior
    work = a.work
    variants = parse_variants(a.variants)
    export = load(os.path.join(work, "exports", a.cell + ".json"))
    cell = load(os.path.join(work, "cells", a.cell + ".json"))
    lj = os.path.join(work, "convert", "lighting.json")
    cfg = load(lj) if os.path.exists(lj) else {}
    base = {k: v for k, v in cfg.get(a.cell, {}).items()}
    geometry = None
    if any(v["kind"] in ("rig", "fill") for v in variants) or a.spots:
        from fo4sf import bsa
        geometry = skyriminterior.collision_geometry(export["refs"], bsa.SkyrimArchives(a.skyrim_data), {})
        if geometry is None:
            sys.exit(f"{a.cell}: no collision geometry (the rig and the camera spots need it)")
    paths, report = [], []
    for v in variants:
        rig = None
        if v["kind"] in ("rig", "fill"):
            rig = lightmodel.starfield_rig(export["refs"], export.get("lighting") or {}, *geometry,
                                           light_scale=v["gain"] / lightmodel.RIG_GAIN, fill=v["kind"] == "fill",
                                           shadow_clear_m=(v.get("params") or {}).get("nofill", 0.0),
                                           tone_exp=(v.get("params") or {}).get("tone"),
                                           fill_without_daylight={0: False, 1: True, 2: "omni", 3: "low"}[
                                               int((v.get("params") or {}).get("noday") or 0)])
        out = variant_cell(cell, v, rig)
        if "ambient" in (v.get("params") or {}):         # its own ambient cube (Lab_<tag>.dds) at this scale
            import make_skyrim_interior as MSI
            MSI.write_ambient_cube(work, out, v["params"]["ambient"])
        path = os.path.join(work, "cells", out["cell"] + ".json")
        save(path, out)
        paths.append(path)
        cfg[out["cell"]] = variant_lighting(base, v)
        kinds = {}
        for L in (rig or {}).get("lights", []):
            kinds[L["kind"]] = kinds.get(L["kind"], 0) + 1
        lm = sum(L["lumens"] for L in (rig or {}).get("lights", []))
        report.append({"variant": v["spec"], "cell": "FO4Port_" + out["cell"], "rig_lights": kinds,
                       "rig_lumens": round(lm), "fit": (rig or {}).get("fit")})
        print(f"  FO4Port_{out['cell']}: {v['spec']}" + (f", rig {sum(kinds.values())} lights {kinds}, {lm:,.0f} lm, "
                                                        f"fit {rig['fit']}" if rig else ", the converted Skyrim lights"))
    save(lj, cfg)
    with open(os.path.join(work, "cells.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(paths) + "\n")
    spots = camera_spots(export, *geometry) if geometry is not None else []
    save(os.path.join(work, "lab_spots.json"), {"cell": a.cell, "variants": report, "spots": spots})
    for s in spots:
        print(f"  spot {s['name']}: {s['x']:.2f} {s['y']:.2f} {s['z']:.2f} heading {s['heading']:g}")
    print(f"light lab: {len(paths)} cells of {a.cell} -> {os.path.join(work, 'cells.txt')}, "
          f"spots -> {os.path.join(work, 'lab_spots.json')}")


# ---- measure ------------------------------------------------------------------------------------------------------
BLOCKS = (16, 9)
CLIP = 250
BLACK = 0.002
FLOOR_BAND = (0.61, 0.94)


def srgb_to_linear(v):
    import numpy as np
    v = np.asarray(v, float) / 255.0
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def image_stats(rgb, crop: float = 0.06) -> dict:
    """rgb: H x W x 3 uint8 (a screenshot, sRGB). The middle (crop off each edge: HUD, letterbox) as linear luminance:
    p10 / p50 / p90; clipped = share of pixels with a channel at CLIP or over; black = share under BLACK; spottiness =
    the spread (std, in stops) of the BLOCKS grid's mean luminances: pools of light and dark gaps raise it; warmth =
    the mid-tones' red / blue."""
    import numpy as np
    a = np.asarray(rgb)[..., :3]
    h, w = a.shape[:2]
    # floor_range (2026-12-01, Skyrim's pillar shadows): the floor band's (FLOOR_BAND of the height, the camera level)
    # p90 over p10 in stops: light pools and shadows on the floor raise it (same textures in both games)
    fl = srgb_to_linear(a[int(h * FLOOR_BAND[0]): int(h * FLOOR_BAND[1]), int(w * crop): w - int(w * crop)]) \
        @ np.array([0.2126, 0.7152, 0.0722])
    floor_range = float(np.log2((np.percentile(fl, 90) + 1e-5) / (np.percentile(fl, 10) + 1e-5))) if fl.size else None
    a = a[int(h * crop): h - int(h * crop), int(w * crop): w - int(w * crop)]
    lin = srgb_to_linear(a)
    lum = lin @ np.array([0.2126, 0.7152, 0.0722])
    p10, p50, p90 = (float(np.percentile(lum, q)) for q in (10, 50, 90))
    bh, bw = lum.shape[0] // BLOCKS[1], lum.shape[1] // BLOCKS[0]
    blocks = lum[:bh * BLOCKS[1], :bw * BLOCKS[0]].reshape(BLOCKS[1], bh, BLOCKS[0], bw).mean((1, 3))
    mid = (lum > np.percentile(lum, 25)) & (lum < np.percentile(lum, 75))
    rb = float(lin[..., 0][mid].mean() / max(lin[..., 2][mid].mean(), 1e-6)) if mid.any() else None
    return {"p10": round(p10, 5), "p50": round(p50, 5), "p90": round(p90, 5),
            "clipped": round(float((a.max(-1) >= CLIP).mean()), 4), "black": round(float((lum < BLACK).mean()), 4),
            "spottiness": round(float(np.log2(blocks + 1e-4).std()), 3), "warmth": round(rb, 3) if rb else None,
            "floor_range": round(floor_range, 2) if floor_range is not None else None}


def compare(st: dict, ref: dict) -> dict:
    """A variant's stats against Skyrim's: median in stops (+ = brighter), spottiness and clipping over Skyrim's."""
    return {"stops": round(math.log2(max(st["p50"], 1e-6) / max(ref["p50"], 1e-6)), 2),
            "spottiness_over": round(st["spottiness"] - ref["spottiness"], 3),
            "clipped_over": round(st["clipped"] - ref["clipped"], 4),
            "warmth_ratio": round(st["warmth"] / ref["warmth"], 3) if st.get("warmth") and ref.get("warmth") else None}


def cmd_measure(a):
    import numpy as np
    from PIL import Image
    shots = {}
    for fn in sorted(os.listdir(a.shots)):
        m = re.fullmatch(r"(.+)_([A-Za-z]+)\.png", fn)
        if m:
            shots.setdefault(m.group(1), {})[m.group(2)] = image_stats(np.asarray(Image.open(os.path.join(a.shots, fn)).convert("RGB")))
    ref = shots.get("skyrim", {})
    rep = {"shots": shots, "against_skyrim": {}}
    for var, spots in sorted(shots.items()):
        for spot, st in sorted(spots.items()):
            line = f"{var:>8} {spot:<9} p10/50/90 {st['p10']:.4f} {st['p50']:.4f} {st['p90']:.4f}  clipped {st['clipped']:.1%}" \
                   f"  black {st['black']:.1%}  spottiness {st['spottiness']:.2f}  warmth {st['warmth']}" \
                   f"  floor {st.get('floor_range')}"
            if var != "skyrim" and spot in ref:
                c = compare(st, ref[spot])
                rep["against_skyrim"].setdefault(var, {})[spot] = c
                line += f"  | vs Skyrim: {c['stops']:+.2f} stops, spottiness {c['spottiness_over']:+.2f}, clipped {c['clipped_over']:+.1%}"
            print(line)
    if a.out:
        save(a.out, rep)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--work", required=True)
    m.add_argument("--skyrim-data", required=True, help="Skyrim SE's Data folder (the collision for the rig and spots)")
    m.add_argument("--cell", default=DEFAULT_CELL)
    m.add_argument("--variants", default=DEFAULT_VARIANTS)
    m.add_argument("--no-spots", dest="spots", action="store_false")
    m.set_defaults(func=cmd_make)
    s = sub.add_parser("measure")
    s.add_argument("--shots", required=True)
    s.add_argument("--out", default="")
    s.set_defaults(func=cmd_measure)
    a = ap.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
