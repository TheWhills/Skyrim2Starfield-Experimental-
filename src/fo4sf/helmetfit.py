"""Skyrim head gear (helmets, hoods, circlets) worn on Starfield's head the way its hats are.

2026-11-08 (owner, the iron helmet through the outfit fit): the body fit's neck steps took the helmet for a collar and
its untextured eye-shadow shape showed as a band over the eyes; "helmets are a separate step, worn the way Starfield's
hats are". 2026-12-04 (owner: "try our hand at helmets"): this is that step. A helmet is converted like the vanilla
Skyrim hairs and the KS wigs' head-bone copies (fo4sf.skyrimhair), whose way onto the head is verified in game:

  1. placed by the measured Skyrim-head -> Starfield-head fit of the wearer's sex (per-axis scale and shift relative to
     the head bones, hair_pack.measure_fit), its skin weights moved to the Starfield bones they map to (C_Head, ...);
  2. pushed out of Starfield's head by `gap` where the two skulls' shapes differ (skyrimhair.push_out: one smooth
     field, so the shell bends as a whole instead of denting where single vertices were inside);
  3. written with its <model>_facebones.nif twin (the file actors with face bones draw), as the wigs;
  4. worn on Starfield's hat slot, hiding the hair under helmets, hoods and masks (Skyrim slots 30 / 31 / 41).

This module holds the pure steps (which items are head gear, the biped bits, the fit and its clearance report);
scripts/armor/helmet_pack.py reads the games' files and writes the plugin.
"""
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

from . import skyrimhair

HEAD_SLOTS = {30, 31, 41, 42, 43}    # Skyrim biped slots: 30 head, 31 hair, 41 long hair, 42 circlet, 43 ears
BODY_SLOT = 32
HIDE_HAIR_SLOTS = {31, 41}           # a Skyrim item on these hides the hair under it

# Starfield biped bits of a head item (xEdit wbDefinitionsSF1: 0 Hide Hair, 1 Morph Hair, 4 Hat). The vanilla Akila
# hat's addon carries 0x12 = Morph Hair + Hat (read 2026-11-02 from the owner's Starfield.esm); the KS wigs on Hide Hair
# + Hat hid the actor's own hair (2026-11-02).
HIDE_HAIR_BIT, MORPH_HAIR_BIT, HAT_BIT = 0, 1, 4    # Morph Hair: not used (see hair_mode)

GAP = 0.003          # m: the least clearance push_out leaves between the helmet and Starfield's head
REACH = 0.03         # m: helmet points further than this from the head are not judged (skyrimhair.judged)


def is_head_gear(slots: Iterable[int]) -> bool:
    """A Skyrim item worn on the head only: on a head slot and not on the body slot (a robe with a hood is body gear,
    fitted with the outfit)."""
    s = set(slots or ())
    return bool(s & HEAD_SLOTS) and BODY_SLOT not in s


def hair_mode(slots: Iterable[int]) -> str:
    """What the actor's own hair does under the item: "hide" (on the Skyrim hair slots 31 / 41 or the head slot 30:
    helmets, hoods, masks) or "keep" (circlets, ears: the hair shows whole). 2026-12-06 (owner, in game): the dragon
    priest mask (slot 30 only) on Morph Hair + Hat showed the hair; Starfield's squashed hat hair is no use under a
    mask, so slot 30 hides it as well."""
    s = set(slots or ())
    if s & (HIDE_HAIR_SLOTS | {30}):
        return "hide"
    return "keep"


def head_bits(slots: Iterable[int]) -> int:
    """The Starfield BO64 slot bits of a converted head item: Hat, plus Hide Hair by hair_mode."""
    bits = 1 << HAT_BIT
    if hair_mode(slots) == "hide":
        bits |= 1 << HIDE_HAIR_BIT
    return bits


# The eyeballs are head parts of their own, not in the head mesh push_out clears (2026-12-06, owner: the Whiterun
# guard helmet's visor clipped the eyes). Each is modelled as a ball behind its lid opening: the lids lie on the ball
# (fo4sf.childshape's EYEBALL_R, the same model the child faces keep the lids on), its front EYE_FRONT ahead of the
# opening's centre (the cap's bulge over a ~10 mm high opening is ~1 mm; 2 mm for safety). Supported, not measured.
EYEBALL_R = 0.012
EYE_FRONT = 0.002
EYE_STEP = 0.001           # m: spacing of the sampled eyeball points


def eye_guard(head_pts: np.ndarray, head_tris) -> Tuple[np.ndarray, np.ndarray, Dict]:
    """(points, outward normals, report) of the front halves of the two eyeballs of a Starfield head (model space,
    +Y forward, the head mesh unwelded as stored: its eye openings are open loops, childshape.starfield_eyes_mouth).
    Empty arrays when the openings are not found."""
    from . import childshape
    tris = np.asarray(head_tris, int).reshape(-1, 3)
    eyes = childshape.starfield_eyes_mouth(head_pts, tris)[0] if len(tris) else None
    if eyes is None:
        return np.zeros((0, 3)), np.zeros((0, 3)), {"eyes": "openings not found: eyes not guarded"}
    n_el = max(4, int(np.pi / 2 * EYEBALL_R / EYE_STEP))
    dirs = []
    for i in range(n_el + 1):                       # the front hemisphere (+Y), rings round the forward axis
        a = (np.pi / 2) * i / n_el
        ring = max(1, int(2 * np.pi * EYEBALL_R * np.sin(a) / EYE_STEP))
        for j in range(ring):
            b = 2 * np.pi * j / ring
            dirs.append((np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)))
    d = np.array(dirs)
    pts, nrm, centres = [], [], []
    for c in np.asarray(eyes, float):
        centre = c + np.array([0.0, EYE_FRONT - EYEBALL_R, 0.0])
        pts.append(centre + EYEBALL_R * d)
        nrm.append(d)
        centres.append([round(float(x), 4) for x in centre])
    return np.concatenate(pts), np.concatenate(nrm), {"eyes": "guarded", "eyeball_centres": centres,
                                                      "eyeball_radius_mm": 1000 * EYEBALL_R,
                                                      "points": int(sum(len(x) for x in pts))}


def clearance(points: np.ndarray, head_pts: np.ndarray, head_nrm: np.ndarray, reach: float = REACH,
              neck_cut: bool = True) -> Dict:
    """How the points sit over the head surface (points and the head in the same space, metres): the judged points
    (within `reach`, above the neck cut: skyrimhair.judged), how many are inside the head, the deepest one, and the
    1st / 5th / 50th percentile of the signed distance in mm. neck_cut False: every point within reach (a surface with no
    neck, the eyeballs)."""
    pts = np.asarray(points, float).reshape(-1, 3)
    if not len(pts):
        return {"judged": 0}
    depth, dist, _idx = skyrimhair.nearest_surface(pts, head_pts, head_nrm)
    ok = skyrimhair.judged(pts, head_pts, dist, reach) if neck_cut else dist < reach
    d = depth[ok]
    if not len(d):
        return {"judged": 0}
    pct = np.percentile(d, [1, 5, 50])
    return {"judged": int(ok.sum()), "inside": int((d < 0).sum()),
            "deepest_mm": round(1000 * float(min(0.0, d.min())), 1),
            "p1_mm": round(1000 * float(pct[0]), 1), "p5_mm": round(1000 * float(pct[1]), 1),
            "median_mm": round(1000 * float(pct[2]), 1)}


def _points(hair: skyrimhair.Hair) -> np.ndarray:
    pts = [np.asarray(sh.positions, float).reshape(-1, 3) for sh in hair.shapes]
    return np.concatenate(pts) if pts else np.zeros((0, 3))


# 2026-12-06 (owner's close-up of the Whiterun guard helmet): skin at the outer corners of the eye slits came through the
# visor although every helmet vertex was clear of the head (3 inside -> 0): the visor's triangles are large, and the
# face bulges through their middles. push_out only tests the helmet's vertices; skin_through tests the other way: a
# ray from each head (and eyeball) point inward along its normal finds helmet faces lying under the gap.
THROUGH_DEPTH = 0.015      # m: how deep under the skin a helmet face still counts as coming through (deeper: inside)
THROUGH_NEAR = 0.03        # m: head points this close to a helmet vertex are tested
THROUGH_ROUNDS = 4         # push rounds at most (each corner moves along its own head normal, so a face may need two)
THROUGH_MARGIN = 0.0005    # m: added to each round's need, so the rounds end clear rather than at the gap exactly


def _flat(hair: skyrimhair.Hair):
    """(points (V, 3), triangles (T, 3) indexing them) of all the helmet's shapes."""
    pts, tris, base = [], [], 0
    for sh in hair.shapes:
        p = np.asarray(sh.positions, float).reshape(-1, 3)
        t = np.asarray(sh.triangles, int).reshape(-1, 3)
        pts.append(p)
        tris.append(t + base)
        base += len(p)
    return (np.concatenate(pts) if pts else np.zeros((0, 3)),
            np.concatenate(tris) if tris else np.zeros((0, 3), int))


def ray_hits(origins: np.ndarray, dirs: np.ndarray, length: float, v0: np.ndarray, v1: np.ndarray, v2: np.ndarray,
             chunk: int = 64) -> Tuple[np.ndarray, np.ndarray]:
    """(t of the nearest hit, its triangle index; inf / -1 for none) of each ray o + t d, 0 < t <= length, against the
    triangles (v0, v1, v2) (Moller-Trumbore, both sides)."""
    o, d = np.asarray(origins, float), np.asarray(dirs, float)
    e1, e2 = v1 - v0, v2 - v0
    best_t, best_i = np.full(len(o), np.inf), np.full(len(o), -1)
    if not len(v0):
        return best_t, best_i
    for c in range(0, len(o), chunk):
        oc, dc = o[c:c + chunk, None, :], d[c:c + chunk, None, :]
        pv = np.cross(dc, e2[None])
        det = (e1[None] * pv).sum(-1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        tv = oc - v0[None]
        u = (tv * pv).sum(-1) * inv
        qv = np.cross(tv, e1[None])
        v = (dc * qv).sum(-1) * inv
        t = (e2[None] * qv).sum(-1) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-7) & (t <= length)
        t = np.where(hit, t, np.inf)
        j = np.argmin(t, axis=1)
        best_t[c:c + chunk] = t[np.arange(len(j)), j]
        best_i[c:c + chunk] = np.where(np.isfinite(best_t[c:c + chunk]), j, -1)
    return best_t, best_i


RAY_CELL = 0.02            # m: ray_hits_grid's cell (more than half the longest ray: rays meet only nearby faces)


def ray_hits_grid(origins: np.ndarray, dirs: np.ndarray, length: float, v0: np.ndarray, v1: np.ndarray,
                  v2: np.ndarray, cell: float = RAY_CELL) -> Tuple[np.ndarray, np.ndarray]:
    """ray_hits for short rays (length <= 2 cell), each tested only against the faces whose bounding box touches the
    27 cells round its midpoint's cell. The same answer (a face the segment meets lies in those cells); 2026-12-06:
    22 s -> 1-2 s on a 12.8k-point head under an 8k-face helmet."""
    o, d = np.asarray(origins, float), np.asarray(dirs, float)
    best_t, best_i = np.full(len(o), np.inf), np.full(len(o), -1)
    if not len(o) or not len(v0):
        return best_t, best_i
    if length > 2 * cell:
        return ray_hits(o, d, length, v0, v1, v2)
    lo = np.floor(np.minimum(np.minimum(v0, v1), v2) / cell).astype(np.int64)
    hi = np.floor(np.maximum(np.maximum(v0, v1), v2) / cell).astype(np.int64)
    cells: Dict[tuple, list] = {}
    for f in range(len(v0)):
        for x in range(lo[f, 0], hi[f, 0] + 1):
            for y in range(lo[f, 1], hi[f, 1] + 1):
                for z in range(lo[f, 2], hi[f, 2] + 1):
                    cells.setdefault((x, y, z), []).append(f)
    mid = np.floor((o + d * (length / 2)) / cell).astype(np.int64)
    keys, inv = np.unique(mid, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    for g, key in enumerate(keys):
        rays = np.nonzero(inv == g)[0]
        faces = [f for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                 for f in cells.get((int(key[0]) + dx, int(key[1]) + dy, int(key[2]) + dz), ())]
        if not faces:
            continue
        faces = np.unique(np.array(faces))
        t, k = ray_hits(o[rays], d[rays], length, v0[faces], v1[faces], v2[faces])
        best_t[rays] = t
        best_i[rays] = np.where(k >= 0, faces[np.maximum(k, 0)], -1)
    return best_t, best_i


def skin_through(hair: skyrimhair.Hair, head_pts: np.ndarray, head_nrm: np.ndarray, gap: float = GAP,
                 depth: float = THROUGH_DEPTH) -> Tuple[np.ndarray, Dict]:
    """(need per helmet vertex in m, report): the head points whose inward ray (from `gap` above the skin, along -normal,
    down to `depth` under it) meets a helmet face; that face's corners need to move out by the ray's length to clear
    the skin by `gap`. Only faces with a corner within THROUGH_NEAR of the head, only head points within THROUGH_NEAR
    plus their longest edge of a helmet vertex."""
    pts, tris = _flat(hair)
    need = np.zeros(len(pts))
    hp, hn = np.asarray(head_pts, float), np.asarray(head_nrm, float)
    if not len(pts) or not len(tris) or not len(hp):
        return need, {"head_points_through": 0}
    _dep, d_helm, _i = skyrimhair.nearest_surface(pts, hp, hn)
    near_v = d_helm < THROUGH_NEAR
    tri = tris[near_v[tris].any(1)]
    if not len(tri):
        return need, {"head_points_through": 0}
    # a point under the middle of a large face is far from its corners: the reach grows by the longest edge
    edge = max(float(np.linalg.norm(pts[tri[:, a]] - pts[tri[:, b]], axis=1).max()) for a, b in ((0, 1), (1, 2), (2, 0)))
    _dep2, d_head, _j = skyrimhair.nearest_surface(hp, pts, np.zeros_like(pts))
    q = np.nonzero(d_head < THROUGH_NEAR + edge)[0]
    if not len(tri) or not len(q):
        return need, {"head_points_through": 0}
    t, k = ray_hits_grid(hp[q] + gap * hn[q], -hn[q], gap + depth, pts[tri[:, 0]], pts[tri[:, 1]], pts[tri[:, 2]])
    got = np.isfinite(t)
    for tt, kk in zip(t[got], k[got]):
        c = tri[kk]
        need[c] = np.maximum(need[c], tt)
    return need, {"head_points_through": int(got.sum()),
                  "deepest_mm": round(1000 * float((t[got] - gap).max()), 1) if got.any() else 0.0}


def _push_need(hair: skyrimhair.Hair, need: np.ndarray, head_pts: np.ndarray, head_nrm: np.ndarray,
               blend: float) -> skyrimhair.Hair:
    """The helmet with each vertex moved out along its nearest head normal by `need`, eased off to nothing over `blend`
    around the moved ones (skyrimhair.push_out's smooth field: one move for the whole shell)."""
    pts, _t = _flat(hair)
    src = need > 0
    amount = need.copy()
    if src.any() and blend > 0:
        q, qn = pts[src], need[src]
        qq = (q * q).sum(1)
        for c in range(0, len(pts), 256):
            p = pts[c:c + 256]
            d = np.sqrt(np.maximum((p * p).sum(1)[:, None] + qq[None, :] - 2.0 * p @ q.T, 0.0))
            ease = 1.0 - skyrimhair._smooth(d / blend)
            amount[c:c + 256] = np.maximum(amount[c:c + 256], (ease * qn[None, :]).max(axis=1))
    _dep, _dist, idx = skyrimhair.nearest_surface(pts, head_pts, head_nrm)
    move = amount[:, None] * np.asarray(head_nrm, float)[idx]
    shapes, start = [], 0
    for sh in hair.shapes:
        n = len(sh.positions)
        shapes.append(skyrimhair.HairShape(sh.name, np.asarray(sh.positions, float) + move[start:start + n],
                                           sh.normals, sh.tangents, sh.uvs, sh.triangles, sh.weights, sh.shader_ref,
                                           sh.alpha_ref, sh.block))
        start += n
    return skyrimhair.Hair(shapes, hair.bones, hair.host_of_root, hair.report)


def fit(hair: skyrimhair.Hair, head_pts: np.ndarray, head_nrm: np.ndarray, gap: float = GAP,
        blend: float = skyrimhair.PUSH_BLEND, eyes=None) -> Tuple[skyrimhair.Hair, Dict]:
    """The placed helmet pushed out of Starfield's head to `gap` (skyrimhair.push_out), then out until no head point
    comes through between its vertices (skin_through), with the clearance before and after. head_pts / head_nrm:
    Starfield's head of the wearer's sex in the helmet's space (vertices, outward normals). eyes: (points, normals)
    of eye_guard, cleared like the head (a visor in front of the eyes)."""
    pts, nrm = np.asarray(head_pts, float), np.asarray(head_nrm, float)
    rep = {"gap_mm": round(1000 * gap, 1)}
    if eyes is not None and len(eyes[0]):
        rep["eyes_before"] = clearance(_points(hair), eyes[0], eyes[1], neck_cut=False)
        pts, nrm = np.concatenate([pts, eyes[0]]), np.concatenate([nrm, eyes[1]])
    rep["before"] = clearance(_points(hair), pts, nrm)
    _n, rep["through_before"] = skin_through(hair, pts, nrm, gap)
    out, rep["push"] = skyrimhair.push_out(hair, pts, nrm, gap=gap, blend=blend)
    rounds = []
    for _ in range(THROUGH_ROUNDS):
        need, r = skin_through(out, pts, nrm, gap)
        rounds.append(r)
        if not need.any():
            break
        out = _push_need(out, np.where(need > 0, need + THROUGH_MARGIN, 0.0), pts, nrm, blend)
    else:
        rounds.append(skin_through(out, pts, nrm, gap)[1])
    rep["through_rounds"] = rounds
    rep["through_after"] = rounds[-1]
    rep["after"] = clearance(_points(out), pts, nrm)
    if eyes is not None and len(eyes[0]):
        rep["eyes_after"] = clearance(_points(out), eyes[0], eyes[1], neck_cut=False)
    return out, rep


def keep_shapes(hair: skyrimhair.Hair, materials: List[Optional[str]], back_faces: List[bool],
                names: Optional[List[str]] = None) -> Tuple[skyrimhair.Hair, List[str], List[bool], List[str]]:
    """Only the shapes with a converted material: (hair, materials, back faces, dropped shape names). A shape with no
    texture falls back to the neutral material (None here); on the iron helmet that was its eye-shadow shape, drawn
    as a band over the eyes in game (2026-11-08), so it is left out rather than drawn plain."""
    keep = [i for i, m in enumerate(materials) if m is not None]
    dropped = [(names[i] if names else (hair.shapes[i].name or b"").decode("latin-1"))
               for i in range(len(materials)) if materials[i] is None]
    kept = skyrimhair.Hair([hair.shapes[i] for i in keep], hair.bones, hair.host_of_root, hair.report)
    return kept, [materials[i] for i in keep], [bool(back_faces[i]) for i in keep], dropped
