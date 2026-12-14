"""Outfit fit benchmark on synthetic, real-size meshes (no game files): gearfit.fit + gear_fit.morph_files, timed.

2026-11-30 (owner: "why the outfit converter takes so long ... what the majority of time is spent doing"). Sizes as
the owner's fits: Starfield body ~20k vertices, Skyrim body ~8k, heads ~4k, a dress ~5k and two boots 2.4k each,
three slider keys. Use the same command before and after a speed change (docs/ai/optimization.md); --save writes the
fitted positions, weights and morph files, so two runs can be compared for an unchanged result.

    python scripts/armor/fit_bench.py                      # times
    python scripts/armor/fit_bench.py --profile fit.prof   # cProfile of the run
    python scripts/armor/fit_bench.py --save after.pkl --compare before.pkl
"""
import argparse
import os
import pickle
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)
from fo4sf import gearfit as G  # noqa: E402
from fo4sf import sfmorph  # noqa: E402


def at(p) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = p
    return m


def tube(c0, c1, r, n, rows, rfun=None):
    """(points, normals, triangles) of an open tube from c0 to c1: n points round, rows along, radius r or rfun(0..1)."""
    c0, c1 = np.asarray(c0, float), np.asarray(c1, float)
    ax = c1 - c0
    length = np.linalg.norm(ax)
    ax /= length
    u = np.cross(ax, [0, 1, 0] if abs(ax[1]) < 0.9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(ax, u)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    pts, nrm = [], []
    for h in np.linspace(0, 1, rows):
        rr = r if rfun is None else rfun(h)
        for t in a:
            d = np.cos(t) * u + np.sin(t) * v
            pts.append(c0 + ax * length * h + rr * d)
            nrm.append(d)
    tris = []
    for i in range(rows - 1):
        for j in range(n):
            a0, a1 = i * n + j, i * n + (j + 1) % n
            tris += [(a0, a1, a0 + n), (a1, a1 + n, a0 + n)]
    return np.array(pts), np.array(nrm), tris


def merge(parts):
    """Several (points, normals, triangles) as one."""
    pts, nrm, tris, base = [], [], [], 0
    for p, n, t in parts:
        pts.append(p)
        nrm.append(n)
        tris += [(a + base, b + base, c + base) for a, b, c in t]
        base += len(p)
    return np.concatenate(pts), np.concatenate(nrm), tris


SKYJ = {"NPC Pelvis [Pelv]": [0, 0, 1.0], "NPC Spine [Spn0]": [0, 0, 1.1], "NPC Spine1 [Spn1]": [0, 0, 1.25],
        "NPC Spine2 [Spn2]": [0, 0, 1.38], "NPC Neck [Neck]": [0, 0, 1.52], "NPC Head [Head]": [0, 0, 1.62]}
SFJ = {"C_Hips": [0, 0.01, 0.97], "C_Spine": [0, 0.01, 1.06], "C_Spine1": [0, 0.01, 1.2], "C_Spine2": [0, 0.01, 1.28],
       "C_Chest": [0, 0.01, 1.36], "C_Neck": [0, 0.01, 1.48], "C_Head": [0, 0.01, 1.58]}
for _s, _x in (("L", 1), ("R", -1)):
    SKYJ.update({f"NPC {_s} Thigh [{_s}Thg]": [0.1 * _x, 0, 0.95], f"NPC {_s} Calf [{_s}Clf]": [0.1 * _x, 0, 0.5],
                 f"NPC {_s} Foot [{_s}ft ]": [0.1 * _x, 0, 0.08], f"NPC {_s} Toe0 [{_s}Toe]": [0.1 * _x, 0.12, 0.0],
                 f"NPC {_s} Clavicle [{_s}Clv]": [0.05 * _x, 0, 1.42],
                 f"NPC {_s} UpperArm [{_s}Uar]": [0.18 * _x, 0, 1.4],
                 f"NPC {_s} Forearm [{_s}Lar]": [0.45 * _x, 0, 1.35], f"NPC {_s} Hand [{_s}Hnd]": [0.7 * _x, 0, 1.3]})
    SFJ.update({f"{_s}_Thigh": [0.095 * _x, 0.01, 0.92], f"{_s}_Calf": [0.095 * _x, 0.01, 0.48],
                f"{_s}_Foot": [0.095 * _x, 0.01, 0.07], f"{_s}_Toe": [0.095 * _x, 0.13, 0.0],
                f"{_s}_Clavicle": [0.05 * _x, 0.01, 1.39], f"{_s}_UpperArm": [0.17 * _x, 0.01, 1.37],
                f"{_s}_Biceps": [0.3 * _x, 0.01, 1.36],
                f"{_s}_Forearm": [0.43 * _x, 0.01, 1.32], f"{_s}_Hand": [0.68 * _x, 0.01, 1.28]})
BONES = list(SKYJ)
SKY_JOINTS = {b: at(p) for b, p in SKYJ.items()}
WORLD = {b: at(p) for b, p in SFJ.items()}


def humanoid(k, r_scale=1.0, joints=SKYJ, off=(0, 0, 0)):
    """A body as tubes (torso, neck, arms, legs); about 2.2 k^2 vertices."""
    o = np.asarray(off, float)

    def j(b):
        return np.asarray(joints[b], float) + o
    parts = [tube(j("NPC Pelvis [Pelv]") + [0, 0, -0.12], j("NPC Neck [Neck]") - [0, 0, 0.06], 0.14 * r_scale,
                  int(1.0 * k), int(0.8 * k)),
             tube(j("NPC Neck [Neck]") - [0, 0, 0.08], j("NPC Head [Head]"), 0.055 * r_scale, int(0.5 * k),
                  int(0.2 * k))]
    for s in "LR":
        parts.append(tube(j(f"NPC {s} UpperArm [{s}Uar]"), j(f"NPC {s} Hand [{s}Hnd]"), 0.045 * r_scale,
                          int(0.4 * k), int(0.6 * k)))
        parts.append(tube(j(f"NPC {s} Thigh [{s}Thg]"), j(f"NPC {s} Foot [{s}ft ]"), 0.07 * r_scale,
                          int(0.5 * k), int(0.8 * k)))
    return merge(parts)


def weights_for(pts, joints, names):
    """Per point its two nearest joints, inverse-distance weighted: [(bone index, weight)]."""
    jp = np.array([joints[b] for b in names])
    out = []
    d = np.linalg.norm(pts[:, None, :] - jp[None], axis=2)
    for row in d:
        i = np.argsort(row)[:2]
        w = 1 / np.maximum(row[i], 1e-3)
        w /= w.sum()
        out.append([(int(i[0]), float(w[0])), (int(i[1]), float(w[1]))])
    return out


def build(sky_k: int = 60, sf_k: int = 96, gear_scale: float = 1.0):
    """(gear shapes, [Skyrim body], Starfield body points, its triangles, its weights, Skyrim head, Starfield head)."""
    rng = np.random.default_rng(1)

    def g(n):                                                          # gear resolution
        return max(6, int(round(n * gear_scale)))
    sp, sn, st = humanoid(sky_k)                                       # Skyrim body
    sky_body = G.SkyShape(b"Body", sp, sn, [(0.0, 0.0)] * len(sp), st, BONES, weights_for(sp, SKYJ, BONES),
                          SKY_JOINTS)
    # Starfield body: other proportions, denser
    sfp, _n, sft = humanoid(sf_k, 1.05, {**SKYJ}, off=(0, 0.01, -0.03))
    sfp = sfp + rng.normal(scale=0.001, size=sfp.shape)
    sf_names = sorted(WORLD)
    sf_w = [[(sf_names[i], w) for i, w in vw] for vw in weights_for(sfp, SFJ, sf_names)]

    def j(b):
        return np.asarray(SKYJ[b], float)
    # gear: a dress (skirt flaring out, a ripple) with sleeves, and two boots
    dress = merge([tube(j("NPC Pelvis [Pelv]") + [0, 0, -0.45], j("NPC Neck [Neck]") - [0, 0, 0.07], 0.15, g(64), g(62),
                        rfun=lambda h: 0.15 + 0.06 * max(0, 0.45 - h) + 0.01 * np.sin(h * 40)),
                   tube(j("NPC L UpperArm [LUar]"), j("NPC L Forearm [LLar]") + [0.05, 0, 0], 0.055, g(24), g(24)),
                   tube(j("NPC R UpperArm [RUar]"), j("NPC R Forearm [RLar]") - [0.05, 0, 0], 0.055, g(24), g(24))])
    gear = [G.SkyShape(b"Dress", dress[0], dress[1], [(0.0, 0.0)] * len(dress[0]), dress[2], BONES,
                       weights_for(dress[0], SKYJ, BONES))]
    for s in "LR":
        bp_, bn_, bt_ = tube(j(f"NPC {s} Calf [{s}Clf]") + [0, 0, -0.1], j(f"NPC {s} Foot [{s}ft ]") - [0, 0, 0.06],
                             0.08, g(48), g(50))
        gear.append(G.SkyShape(f"Boot{s}".encode(), bp_, bn_, [(0.0, 0.0)] * len(bp_), bt_, BONES,
                               weights_for(bp_, SKYJ, BONES)))

    def head(c, r, n):                                                 # head and neck, rounded at the crown
        p, _nn, t = tube(np.asarray(c) - [0, 0, 0.28], np.asarray(c) + [0, 0, 0.0], r, n, n,
                         rfun=lambda h: r * (0.5 + 0.5 * np.sin(np.pi * min(1, 0.3 + h))))
        return p, t
    sky_head = head(j("NPC Head [Head]") + [0, 0, 0.22], 0.09, 60)
    sf_head = head(np.asarray(SFJ["C_Head"]) + [0, 0, 0.21], 0.09, 64)
    return gear, [sky_body], sfp, np.array(sft), sf_w, sky_head, sf_head


class Morph:
    """A body-slider morph (sfmorph.parse's fields) with a random delta on every body vertex."""

    def __init__(self, n, rng):
        self.keys = ["Overweight", "Thin", "Strong"]
        self.deltas = {k: {i: tuple(rng.normal(scale=0.01, size=3)) for i in range(n)} for k in self.keys}
        self.extra = {k: {i: sfmorph.NEUTRAL_EXTRA for i in range(n)} for k in self.keys}


def run(gear, sky_body, sfp, sft, sf_w, sky_head, sf_head) -> dict:
    """{"fit_s", "morph_s", "pts", "w", "files"} of one fit and its slider morphs."""
    import gear_fit
    t0 = time.time()
    res = G.fit(gear, sky_body, WORLD, sfp, sft, sf_body_weights=sf_w, heads=(sky_head, sf_head),
                weight_src=(np.concatenate([sfp, sf_head[0]]), np.concatenate([sft, np.array(sf_head[1]) + len(sfp)]),
                            sf_w + [[("C_Head", 1.0)]] * len(sf_head[0])), head_weights_all=False)
    t1 = time.time()
    files = gear_fit.morph_files(res.shapes, "meshes/x.nif", sfp, Morph(len(sfp), np.random.default_rng(2)),
                                 stats={}, hand_pts=sfp[:500], head_pts=sf_head[0], body_tris=sft)
    t2 = time.time()
    return {"fit_s": t1 - t0, "morph_s": t2 - t1, "pts": [np.asarray(s.positions) for s in res.shapes],
            "w": [s.weights for s in res.shapes], "files": files}


def compare(a: dict, b: dict) -> list:
    """Lines: per shape, positions / weights identical or how far apart; the morph files identical or not."""
    out = []
    for i, (p, q) in enumerate(zip(a["pts"], b["pts"])):
        out.append(f"shape {i}: positions " + ("identical" if np.array_equal(p, q) else
                                                f"max diff {np.abs(p - q).max():.3g} m"))
    for i, (p, q) in enumerate(zip(a["w"], b["w"])):
        if p == q:
            out.append(f"shape {i}: weights identical")
        else:
            bones = sum(1 for x, y in zip(p, q) if [n for n, _ in x] != [n for n, _ in y])
            wd = max((abs(u - v) for x, y in zip(p, q) for (_n, u), (_m, v) in zip(x, y)), default=0.0)
            out.append(f"shape {i}: weights: {bones} vertices on other bones, max weight diff {wd:.3g}")
    same = a["files"] == b["files"]
    out.append(f"morph files: {len(a['files'])} " + ("identical" if same else "DIFFER"))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default="", help="write a cProfile of the run here")
    ap.add_argument("--save", default="", help="write the result here (pickle) for --compare")
    ap.add_argument("--compare", default="", help="a result saved before: report whether this run's matches it")
    ap.add_argument("--sky-k", type=int, default=60, help="Skyrim body density (60: ~8k vertices)")
    ap.add_argument("--sf-k", type=int, default=96, help="Starfield body density (96: ~20k vertices)")
    ap.add_argument("--gear-scale", type=float, default=1.0, help="gear resolution (1: ~10k vertices)")
    a = ap.parse_args(argv)
    note = G.scipy_note()
    if note:
        print(note)
    data = build(a.sky_k, a.sf_k, a.gear_scale)
    gear, sky_body, sfp = data[0], data[1], data[2]
    print("sizes: Starfield body", len(sfp), "Skyrim body", len(sky_body[0].points), "gear",
          [len(g.points) for g in gear], "heads", len(data[5][0]), len(data[6][0]))
    if a.profile:
        import cProfile
        pr = cProfile.Profile()
        pr.enable()
        r = run(*data)
        pr.disable()
        pr.dump_stats(a.profile)
    else:
        r = run(*data)
    print(f"fit {r['fit_s']:.1f} s, morph_files {r['morph_s']:.1f} s, total {r['fit_s'] + r['morph_s']:.1f} s")
    if a.save:
        with open(a.save, "wb") as fh:
            pickle.dump({k: r[k] for k in ("pts", "w", "files")}, fh)
    if a.compare:
        with open(a.compare, "rb") as fh:
            for line in compare(pickle.load(fh), r):
                print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
