"""Checks a fitted outfit in a pose other than the bind pose: skin coming out through the gear.

2026-12-14 (owner, in game): seated NPCs (Torvar, Aela) show their thigh skin through the converted armour, a patchwork
of skin and cloth above the knees and on the thighs; standing they do not. Every fit is made and checked in the bind
pose only. This poses the Starfield skeleton seated (thighs raised forward, knees bent), skins the gear and the skin
under it with their own weights (linear blend skinning, as the game: supported), and reports the skin under the gear at
rest that ends up in front of it.
"""
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

SIT_HIP = 90.0       # degrees: each thigh turned forward about its joint (seated)
SIT_KNEE = 90.0      # degrees: each calf turned back about the knee
UNDER_REACH = 0.03   # m: skin this close under the gear at rest is checked ...
THROUGH_REACH = 0.03  # m: ... and counts as through when posed in front of the gear and still this close to it
THROUGH_MIN = 0.0005  # m: in front by more than this (not a tie on the surface)
ON_TOP = 0.5         # the gear's posed normal z above this: the top of the seated thigh, in plain view
LEG_PARTS = {"thigh": ("Thigh",), "calf": ("Calf", "Knee", "Leg", "Foot", "Toe", "Ankle")}


def _rot(axis: np.ndarray, deg: float) -> np.ndarray:
    a = np.asarray(axis, float)
    a = a / (np.linalg.norm(a) or 1.0)
    t = np.radians(deg)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * k + (1 - np.cos(t)) * (k @ k)


def _about(point: np.ndarray, r: np.ndarray) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = point - r @ point
    return m


def _under(bone: str, root: str, parents: Dict[str, str]) -> bool:
    b, seen = bone, set()
    while b and b not in seen:
        if b == root:
            return True
        seen.add(b)
        b = parents.get(b)
    return False


def _forward(world: Dict[str, np.ndarray], side: str) -> np.ndarray:
    """The way the feet point (foot -> toe, level), else +y."""
    f, t = world.get(f"{side}_Foot"), world.get(f"{side}_Toe")
    if f is not None and t is not None:
        d = np.asarray(t, float)[:3, 3] - np.asarray(f, float)[:3, 3]
        d[2] = 0.0
        if np.linalg.norm(d) > 1e-4:
            return d / np.linalg.norm(d)
    return np.array([0.0, 1.0, 0.0])


def leg_pose(world: Dict[str, np.ndarray], parents: Dict[str, str], hip: float = SIT_HIP,
             knee: float = SIT_KNEE) -> Dict[str, np.ndarray]:
    """{bone: skinning matrix (posed world @ inverse rest world)} with each thigh turned `hip` degrees forward about
    its joint and each calf `knee` degrees back about the knee; the bones under them follow (by the parents, and by
    name for side bones such as L_Thigh_Twist that may hang elsewhere). Other bones: identity."""
    out = {b: np.eye(4) for b in world}
    for side in ("L", "R"):
        thigh, calf = f"{side}_Thigh", f"{side}_Calf"
        if thigh not in world:
            continue
        fwd = _forward(world, side)
        axis = np.cross([0.0, 0.0, -1.0], fwd)
        m_hip = _about(np.asarray(world[thigh], float)[:3, 3], _rot(axis, hip))
        m_knee = np.eye(4)
        if calf in world:
            kp = (m_hip @ np.asarray(world[calf], float))[:3, 3]
            m_knee = _about(kp, _rot(axis, -knee))
        for b in world:
            named = b.startswith(side + "_")
            low = calf in world and (_under(b, calf, parents) or
                                     (named and any(k in b for k in LEG_PARTS["calf"])))
            up = _under(b, thigh, parents) or (named and any(k in b for k in LEG_PARTS["thigh"]))
            if low:
                out[b] = m_knee @ m_hip
            elif up:
                out[b] = m_hip
    return out


def skin(points: np.ndarray, weights: Sequence, mats: Dict[str, np.ndarray]) -> np.ndarray:
    """Linear blend skinning of points (skeleton space) by [(bone, weight)] per point; unknown bones stay put."""
    p = np.asarray(points, float)
    out = np.zeros_like(p)
    for i, vw in enumerate(weights):
        tot = sum(x for _b, x in vw)
        if tot <= 0:
            out[i] = p[i]
            continue
        m = sum(x * mats.get(b, np.eye(4)) for b, x in vw) / tot
        out[i] = m[:3, :3] @ p[i] + m[:3, 3]
    return out


def _mesh(shapes) -> Tuple[np.ndarray, np.ndarray, List]:
    pts, tris, w, base = [], [], [], 0
    for s in shapes:
        p = np.asarray(s.positions, float)
        t = np.asarray(s.triangles, int).reshape(-1, 3)
        if not len(p) or not len(t):
            continue
        pts.append(p)
        tris.append(t + base)
        w += list(s.weights)
        base += len(p)
    if not pts:
        return np.zeros((0, 3)), np.zeros((0, 3), int), []
    return np.concatenate(pts), np.concatenate(tris), w


def through(skin_pts: np.ndarray, skin_w: Sequence, gear_shapes, world: Dict[str, np.ndarray],
            parents: Dict[str, str], hip: float = SIT_HIP, knee: float = SIT_KNEE, under_reach: float = UNDER_REACH,
            through_reach: float = THROUGH_REACH) -> Dict:
    """Skin points under the gear at rest (behind its outward surface, within under_reach) that the pose brings in
    front of it (within through_reach): {"pose", "checked", "through", "on_top" (of those, where the gear faces up:
    the seated thigh's top, in plain view; the back of a bent knee is hidden), "deepest_mm", "where": {skin's main
    bone: count}}."""
    from .gearfit import closest_on_mesh, with_normals
    from .skyrimhair import _vertex_face_normals
    rep = {"pose": f"seated: thighs {hip:g} deg forward, knees {knee:g} deg", "checked": 0, "through": 0,
           "on_top": 0, "deepest_mm": 0.0, "where": {}}
    sp = np.asarray(skin_pts, float)
    gp, gt, gw = _mesh(gear_shapes)
    if not len(sp) or not len(gt):
        return rep
    lo, hi = gp.min(0) - under_reach, gp.max(0) + under_reach
    cand = np.nonzero(((sp >= lo) & (sp <= hi)).all(1))[0]
    if not len(cand):
        return rep
    _g, gtri, gn = with_normals(gp, gt)
    _c, depth, dist = closest_on_mesh(sp[cand], gp, gtri, gn)
    under = cand[(depth < 0) & (dist < under_reach)]
    rep["checked"] = int(len(under))
    if not len(under):
        return rep
    mats = leg_pose(world, parents, hip, knee)
    pg = skin(gp, gw, mats)
    ps = skin(sp[under], [skin_w[i] for i in under], mats)
    # the posed gear's normals the same way round as at rest (with_normals decides by the whole mesh's shape, which
    # the pose changes)
    raw = _vertex_face_normals(gp, gtri)
    sign = -1.0 if np.einsum("ij,ij->", raw, gn) < 0 else 1.0
    gn2 = _vertex_face_normals(pg, gtri) * sign
    gn2 /= np.maximum(np.linalg.norm(gn2, axis=1, keepdims=True), 1e-12)
    _c2, d2, dist2, fn2 = closest_on_mesh(ps, pg, gtri, gn2, with_normals=True)
    hit = (d2 > THROUGH_MIN) & (dist2 < through_reach)
    rep["through"] = int(hit.sum())
    rep["on_top"] = int((hit & (fn2[:, 2] > ON_TOP)).sum())
    if hit.any():
        rep["deepest_mm"] = round(float(d2[hit].max()) * 1000, 1)
        where: Dict[str, int] = {}
        for i in under[hit]:
            b = max(skin_w[i], key=lambda bx: bx[1])[0] if skin_w[i] else "?"
            where[b] = where.get(b, 0) + 1
        rep["where"] = dict(sorted(where.items(), key=lambda kv: -kv[1]))
    return rep


def summary(rep: Optional[Dict]) -> str:
    if rep and rep.get("error"):
        return f"sitting check failed: {rep['error']}"
    if not rep or not rep.get("checked"):
        return "sitting check: no skin under the gear"
    where = ", ".join(f"{b} {n}" for b, n in list(rep["where"].items())[:4])
    return (f"sitting check ({rep['pose']}): skin through the gear at {rep['through']} of {rep['checked']} skin "
            f"vertices under it" + (f", {rep['on_top']} on top of the thighs (deepest {rep['deepest_mm']} mm; {where})"
                                    if rep["through"] else ""))
