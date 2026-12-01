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
    rig:<g>     the Starfield rig (lightmodel.starfield_rig) at gain g (lightmodel.RIG_GAIN is the build's: 8 = rig v2)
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
SPOT_BACK_M = 3.0             # the hearth spot: this far from the fire, toward the room
MIN_CLEAR_M = 2.2


def tag_of(spec: str) -> str:
    """'rig:4' -> 'rig4', 'old' -> 'old' (the cell is Lab_<tag>: coc FO4Port_Lab_<tag>)."""
    return re.sub(r"[^A-Za-z0-9]+", "", spec.replace(".", "p"))


def parse_variants(text: str) -> list:
    """'old,rig:2,rig:4' -> [{"spec", "tag", "kind", "gain"}]."""
    out = []
    for part in (p.strip() for p in text.split(",")):
        if not part:
            continue
        kind, _, val = part.partition(":")
        if kind == "old" and not val:
            out.append({"spec": part, "tag": tag_of(part), "kind": "old", "gain": None})
        elif kind == "rig" and val:
            out.append({"spec": part, "tag": tag_of(part), "kind": "rig", "gain": float(val)})
        else:
            raise ValueError(f"--variants: {part!r}: want old or rig:<gain>")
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
        for k in RIG_LIGHTING:
            out.pop(k, None)
    return out


def storeys(points_m, tris, xy):
    """Per (x, y) point: [(floor z, ceiling z)] with MIN_CLEAR_M or more open between, from rays cast down through
    the collision (as lightmodel.starfield_rig finds its storeys)."""
    import numpy as np
    from fo4sf import gearfit
    pts = np.asarray(points_m, float)
    top = float(pts[:, 2].max()) + 1.0
    o = np.array([[x, y, top] for x, y in xy], float)
    down = np.tile([0.0, 0.0, -1.0], (len(o), 1))
    hits = [[] for _ in xy]
    alive = np.arange(len(o))
    for _ in range(12):
        if not len(alive):
            break
        t = gearfit.ray_hits(o[alive], down[alive], pts, tris)
        keep = []
        for a, tt in zip(alive, t):
            if np.isfinite(tt):
                z = o[a, 2] - tt
                hits[a].append(z)
                o[a, 2] = z - 0.02
                keep.append(a)
        alive = np.array(keep, int)
    return [[(b, a) for a, b in zip(hs, hs[1:]) if a - b >= MIN_CLEAR_M] for hs in hits]


def heading_deg(frm, to) -> float:
    """Starfield's setangle z for looking from frm to to (x, y): 0 = +Y (north), clockwise (90 = +X)."""
    return round(math.degrees(math.atan2(to[0] - frm[0], to[1] - frm[1])) % 360.0, 1)


def camera_spots(refs, points_m, tris, grid_m: float = 1.0) -> list:
    """Fixed camera spots (metres, Starfield's units) for one room, the same in every variant and in Skyrim:
      entrance  the COC marker, looking at the middle of its storey's lights;
      hearth    SPOT_BACK_M from the room's biggest light (by radius) toward the room, looking at it;
      across    the open floor point of the entrance's storey farthest from it, looking back at the lights;
      upstairs  a storey 2 m or more over the entrance's: its open point nearest its lights' middle, looking at them.
    Each: {"name", "x", "y", "z" (the floor), "heading"} (z: the player's feet; the eye is about EYE_M over it)."""
    import numpy as np
    arrival = next((r for r in refs if r.get("base_editor_id") == "COCMarkerHeading"), None)
    lights = [r for r in refs if r.get("type") == "Light" and isinstance(r.get("light"), dict) and not r.get("disabled")]
    pts = np.asarray([r["pos"] for r in refs], float) / UNITS_PER_M
    lo, hi = pts[:, :2].min(0), pts[:, :2].max(0)
    xs = np.arange(lo[0] + grid_m / 2, hi[0], grid_m)
    ys = np.arange(lo[1] + grid_m / 2, hi[1], grid_m)
    xy = [(float(x), float(y)) for x in xs for y in ys]
    floors = [(x, y, f, c) for (x, y), st in zip(xy, storeys(points_m, tris, xy)) for f, c in st]
    if not floors:
        return []
    a = (np.asarray(arrival["pos"], float) / UNITS_PER_M) if arrival else np.array(floors[0][:3])
    on = [f for f in floors if abs(f[2] - a[2]) < 1.0] or floors
    az = min(on, key=lambda f: (f[0] - a[0]) ** 2 + (f[1] - a[1]) ** 2)[2]
    lp = np.asarray([r["pos"] for r in lights], float) / UNITS_PER_M if lights else np.zeros((0, 3))

    def middle(z0, z1):
        sel = lp[(lp[:, 2] >= z0) & (lp[:, 2] < z1)] if len(lp) else lp
        return sel[:, :2].mean(0) if len(sel) else np.array([np.mean([f[0] for f in on]), np.mean([f[1] for f in on])])

    out = []
    m0 = middle(az - 0.5, az + 4.0)
    out.append({"name": "entrance", "x": round(float(a[0]), 2), "y": round(float(a[1]), 2), "z": round(az, 2),
                "heading": heading_deg(a, m0)})
    if lights:
        big = max(lights, key=lambda r: float(r["light"].get("radius") or 0))
        h = np.asarray(big["pos"], float) / UNITS_PER_M
        cands = [f for f in on if abs(math.hypot(f[0] - h[0], f[1] - h[1]) - SPOT_BACK_M) < 0.75]
        if cands:
            s = min(cands, key=lambda f: math.hypot(f[0] - m0[0], f[1] - m0[1]))
            out.append({"name": "hearth", "x": round(s[0], 2), "y": round(s[1], 2), "z": round(s[2], 2),
                        "heading": heading_deg(s, h)})
    far = max(on, key=lambda f: (f[0] - a[0]) ** 2 + (f[1] - a[1]) ** 2)
    out.append({"name": "across", "x": round(far[0], 2), "y": round(far[1], 2), "z": round(far[2], 2),
                "heading": heading_deg(far, m0)})
    up = [f for f in floors if f[2] >= az + 2.0]
    if up:
        uz = min(f[2] for f in up)
        up = [f for f in up if abs(f[2] - uz) < 1.0]
        m1 = middle(uz - 0.5, uz + 4.0)
        s = min(up, key=lambda f: math.hypot(f[0] - m1[0], f[1] - m1[1]) if math.hypot(f[0] - m1[0], f[1] - m1[1]) > 1.5
                else 1e9)
        out.append({"name": "upstairs", "x": round(s[0], 2), "y": round(s[1], 2), "z": round(s[2], 2),
                    "heading": heading_deg(s, m1)})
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
    if any(v["kind"] == "rig" for v in variants) or a.spots:
        from fo4sf import bsa
        geometry = skyriminterior.collision_geometry(export["refs"], bsa.SkyrimArchives(a.skyrim_data), {})
        if geometry is None:
            sys.exit(f"{a.cell}: no collision geometry (the rig and the camera spots need it)")
    paths, report = [], []
    for v in variants:
        rig = None
        if v["kind"] == "rig":
            rig = lightmodel.starfield_rig(export["refs"], export.get("lighting") or {}, *geometry,
                                           light_scale=v["gain"] / lightmodel.RIG_GAIN)
        out = variant_cell(cell, v, rig)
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
    spots = camera_spots(export["refs"], *geometry) if geometry is not None else []
    save(os.path.join(work, "lab_spots.json"), {"cell": a.cell, "variants": report, "spots": spots})
    for s in spots:
        print(f"  spot {s['name']}: {s['x']:.2f} {s['y']:.2f} {s['z']:.2f} heading {s['heading']:g}")
    print(f"light lab: {len(paths)} cells of {a.cell} -> {os.path.join(work, 'cells.txt')}, "
          f"spots -> {os.path.join(work, 'lab_spots.json')}")


# ---- measure ------------------------------------------------------------------------------------------------------
BLOCKS = (16, 9)
CLIP = 250
BLACK = 0.002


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
            "spottiness": round(float(np.log2(blocks + 1e-4).std()), 3), "warmth": round(rb, 3) if rb else None}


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
                   f"  black {st['black']:.1%}  spottiness {st['spottiness']:.2f}  warmth {st['warmth']}"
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
