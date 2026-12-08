"""Named face features measured the same way on a Skyrim and a Starfield head (2026-12-07).

Owner, after the S2S Skjor Test: "it just seems like we still dont have a good way to match up shape blends, with
sliders, with face shape", and on the looks menu's nine blends per section: "when you set one up it lowers the
others". The fits so far matched surfaces point by point; a face is recognised by its features (Skjor's deep-set,
hooded eyes under a heavy brow), which a surface fit can leave unchanged or move the wrong way. So both heads get
the same landmarks and the same features from them, in millimetres at Starfield's scale:

- the frame: +Y forward, +Z up, X across (Starfield model space; a Skyrim FaceGen head in its skin -> model frame);
  each head scaled about its eyes' midpoint so its eye spacing (the lid rings' centres) is REF_EYE_SPACING;
- eyes: each eye's lid ring (where the lids meet the eyeball: Starfield's eye-opening edge loops, Skyrim's head
  points touching its eyes shape - Skyrim's heads have no eye holes); its inner / outer corner, top and bottom;
- brow: per eye the frontmost point above the lid ring; nasion, nose tip, chin, menton on the midline;
- mouth: the lip line's corners (childshape.mouth_corners: Skyrim's mouths are open) and the upper lip's middle.

features() turns those into numbers (eye width, opening, tilt, depth under the brow, nose width and length, mouth
width, chin, jaw and cheekbone width ...). FEATURES lists them with what they mean.
"""
from typing import Dict, Optional, Sequence

import numpy as np

REF_EYE_SPACING = 0.0634      # m between the eye centres every head is scaled to (Starfield's male head's lid rings)
LID_TOUCH = 0.01              # of an eye's width: Skyrim head points this close to its eyes shape are the lid ring
MIDLINE = 0.06                # of the eye spacing: |x| within this is the midline
BROW_REACH = 0.22             # of the eye spacing: how far above the upper lid the brow is looked for
CHEEK_BACK = 0.55             # of the eye spacing behind the eyes: the cheekbones' width is measured in front of it
NASION_REACH = 0.15           # of the eye spacing: how far above the eyes' middle the nasion is looked for

FEATURES = {
    "eye_width": "corner to corner, mean of both eyes",
    "eye_opening": "lid ring's top to bottom, mean of both eyes",
    "eye_tilt_deg": "outer corner above the inner one (degrees, mean)",
    "eye_inner_gap": "between the inner corners",
    "eye_depth": "how far the brow stands in front of the upper lid (deep-set eyes: more)",
    "brow_height": "brow above the upper lid (hooded eyes: less)",
    "eye_level": "eye centres above the nose tip",
    "nose_width": "nose width 12 mm behind its tip",
    "nose_projection": "nose tip in front of the inner eye corners",
    "mouth_width": "corner to corner",
    "mouth_level": "mouth corners below the nose tip",
    "upper_lip_projection": "upper lip's middle in front of the mouth corners",
    "chin_projection": "chin in front of the upper lip (negative: behind)",
    "chin_height": "mouth corners above the menton",
    "jaw_width": "face width 25-35 % of the eye spacing below the mouth",
    "cheekbone_width": "face width just below the eyes, front of the face (not the ears)",
}


def normalise(v, eye_centres) -> np.ndarray:
    """v moved and scaled so the eye centres' midpoint is the origin and they are REF_EYE_SPACING apart."""
    e = np.asarray(eye_centres, float)
    mid = e.mean(0)
    s = REF_EYE_SPACING / max(float(np.linalg.norm(e[1] - e[0])), 1e-12)
    return (np.asarray(v, float) - mid) * s


def ring_points(v, ring) -> Dict[str, np.ndarray]:
    """{"inner", "outer", "top", "bottom", "centre"} of one eye's lid ring points (indices into v)."""
    p = np.asarray(v, float)[np.asarray(ring, int)]
    side = np.sign(p[:, 0].mean()) or 1.0
    out = {"inner": p[np.argmin(side * p[:, 0])], "outer": p[np.argmax(side * p[:, 0])],
           "top": p[np.argmax(p[:, 2])], "bottom": p[np.argmin(p[:, 2])]}
    lo, hi = p.min(0), p.max(0)
    out["centre"] = np.array([(lo[0] + hi[0]) / 2, p[:, 1].mean(), (lo[2] + hi[2]) / 2])
    return out


def skyrim_lid_rings(head_v, eye_v) -> Sequence[np.ndarray]:
    """[left (x < 0), right] indices of a Skyrim head's points touching its eyes shape (eye_v, same frame): within
    LID_TOUCH of that eye's width and in front of its middle."""
    head_v, eye_v = np.asarray(head_v, float), np.asarray(eye_v, float)
    rings = []
    for side in (-1.0, 1.0):
        e = eye_v[side * eye_v[:, 0] > 0]
        width = float(np.ptp(e[:, 0]))
        c = (e.min(0) + e.max(0)) / 2
        cand = np.where((side * head_v[:, 0] > 0) & (head_v[:, 1] >= c[1] - 0.3 * np.ptp(e[:, 1])))[0]
        d = np.array([float(np.min(np.linalg.norm(e - head_v[i], axis=1))) for i in cand])
        rings.append(cand[d < LID_TOUCH * width])
    return rings


def _midline(v):
    return np.abs(v[:, 0]) < MIDLINE * REF_EYE_SPACING


def landmarks(v, rings, mouth_pts) -> Dict[str, np.ndarray]:
    """Named points of a normalised head v (normalise) given its lid rings ([left, right] indices) and its lip line
    / mouth opening points (mouth_pts, normalised too)."""
    from .childshape import mouth_corners
    v = np.asarray(v, float)
    S = REF_EYE_SPACING
    lm: Dict[str, np.ndarray] = {}
    for name, ring in zip(("L", "R"), rings):
        r = ring_points(v, ring)
        for k, p in r.items():
            lm[f"eye{name}_{k}"] = p
        # brow: frontmost point within BROW_REACH above the ring's top, across the eye's width (higher up, the
        # forehead stands as far forward: 0.35 of the eye spacing found it on Skjor's Skyrim forehead)
        x0, x1 = sorted((r["inner"][0], r["outer"][0]))
        band = v[(v[:, 0] > x0) & (v[:, 0] < x1) & (v[:, 2] > r["top"][2]) & (v[:, 2] < r["top"][2] + BROW_REACH * S)]
        lm[f"brow{name}"] = band[np.argmax(band[:, 1])] if len(band) else r["top"]
    ez = (lm["eyeL_centre"][2] + lm["eyeR_centre"][2]) / 2
    mid = v[_midline(v) & (v[:, 1] > np.median(v[:, 1]))]
    ml, mr = mouth_corners(np.asarray(mouth_pts, float))
    lm["mouthL"], lm["mouthR"] = ml, mr
    mz = (ml[2] + mr[2]) / 2

    def pick(lo, hi, fn):
        b = mid[(mid[:, 2] > lo) & (mid[:, 2] < hi)]
        return b[fn(b[:, 1])] if len(b) else None
    # nasion: the deepest midline point from just below the eyes' middle to NASION_REACH above it (no higher: the
    # forehead slopes back further; up to the brows, a flat bridge put it at the brows on Skjor's own head)
    lm["nasion"] = pick(ez - 0.05 * S, ez + NASION_REACH * S, np.argmin)
    lm["nose_tip"] = pick(mz + 0.05 * S, ez - 0.1 * S, np.argmax)
    lm["upper_lip"] = pick(mz, mz + 0.25 * S, np.argmax)
    lm["chin"] = pick(mz - 1.1 * S, mz - 0.3 * S, np.argmax)
    if lm["chin"] is not None:
        below = mid[(mid[:, 2] < lm["chin"][2]) & (mid[:, 1] > lm["chin"][1] - 0.3 * S)]
        lm["menton"] = below[np.argmin(below[:, 2])] if len(below) else lm["chin"]
    ey = lm["eyeL_centre"][1]
    for name, lo, hi, back in (("jaw", mz - 0.35 * S, mz - 0.25 * S, 1.2),
                               ("cheekbone", ez - 0.45 * S, ez - 0.30 * S, CHEEK_BACK)):
        b = v[(v[:, 1] > ey - back * S) & (v[:, 2] > lo) & (v[:, 2] < hi)]
        if len(b):
            lm[name + "L"], lm[name + "R"] = b[np.argmin(b[:, 0])], b[np.argmax(b[:, 0])]
    return {k: p for k, p in lm.items() if p is not None}


def _tilt(inner, outer) -> float:
    side = np.sign(outer[0] - inner[0]) or 1.0
    return float(np.degrees(np.arctan2(outer[2] - inner[2], side * (outer[0] - inner[0]))))


def features(v, lm) -> Dict[str, float]:
    """FEATURES of a normalised head v and its landmarks, in mm (eye_tilt_deg in degrees)."""
    from .childshape import nose_widths, NOSE_DEPTHS
    mm = 1000.0
    f: Dict[str, Optional[float]] = {}
    L, R = "eyeL_", "eyeR_"
    f["eye_width"] = np.mean([np.linalg.norm((lm[e + "outer"] - lm[e + "inner"])[[0, 2]]) for e in (L, R)]) * mm
    f["eye_opening"] = np.mean([lm[e + "top"][2] - lm[e + "bottom"][2] for e in (L, R)]) * mm
    f["eye_tilt_deg"] = np.mean([_tilt(lm[e + "inner"], lm[e + "outer"]) for e in (L, R)])
    f["eye_inner_gap"] = abs(lm[R + "inner"][0] - lm[L + "inner"][0]) * mm
    f["eye_depth"] = np.mean([lm["brow" + s][1] - lm[f"eye{s}_top"][1] for s in "LR"]) * mm
    f["brow_height"] = np.mean([lm["brow" + s][2] - lm[f"eye{s}_top"][2] for s in "LR"]) * mm
    ez = (lm[L + "centre"][2] + lm[R + "centre"][2]) / 2
    tip = lm.get("nose_tip")
    if tip is not None:
        f["eye_level"] = (ez - tip[2]) * mm
        w = nose_widths(v, tip)
        f["nose_width"] = float(w[list(NOSE_DEPTHS).index(0.012)]) * mm if len(w) else None
    if tip is not None:        # from the inner eye corners: the nasion is too flat a point to measure from
        f["nose_projection"] = (tip[1] - (lm[L + "inner"][1] + lm[R + "inner"][1]) / 2) * mm
    mz = (lm["mouthL"][2] + lm["mouthR"][2]) / 2
    my = (lm["mouthL"][1] + lm["mouthR"][1]) / 2
    f["mouth_width"] = abs(lm["mouthR"][0] - lm["mouthL"][0]) * mm
    if tip is not None:
        f["mouth_level"] = (tip[2] - mz) * mm
    if "upper_lip" in lm:
        f["upper_lip_projection"] = (lm["upper_lip"][1] - my) * mm
        if "chin" in lm:
            f["chin_projection"] = (lm["chin"][1] - lm["upper_lip"][1]) * mm
    if "menton" in lm:
        f["chin_height"] = (mz - lm["menton"][2]) * mm
    for k in ("jaw", "cheekbone"):
        if k + "L" in lm:
            f[k + "_width"] = (lm[k + "R"][0] - lm[k + "L"][0]) * mm
    return {k: round(float(x), 2) for k, x in f.items() if x is not None}


def skyrim_features(fg_bytes) -> Dict[str, float]:
    """features of a Skyrim FaceGen head NIF (its head and eyes shapes, one frame): lid rings by skyrim_lid_rings,
    the mouth's opening (Skyrim's mouths are open) by its boundary loop."""
    from . import childshape as CS, headcorr
    got = CS._facegen_head_and_eyes(fg_bytes)
    if got is None:
        raise ValueError("Skyrim FaceGen head: no head and eyes shape in one frame")
    head, eye = got
    hv, ht, ev = np.asarray(head[1], float), np.asarray(head[2], int), np.asarray(eye[1], float)
    rings = skyrim_lid_rings(hv, ev)
    if any(len(r) < 4 for r in rings):
        raise ValueError("Skyrim FaceGen head: lid rings not found")
    cen = [ring_points(hv, r)["centre"] for r in rings]
    nv = normalise(hv, cen)
    wv, wt, _inv = CS.welded(nv, ht)
    mc = CS.skyrim_mouth(nv, ht)
    loops = [lp for lp in headcorr.boundary_loops(wt) if np.linalg.norm(wv[lp].mean(0) - mc) < 0.02]
    if not loops:
        raise ValueError("Skyrim FaceGen head: mouth opening not found")
    return features(nv, landmarks(nv, rings, wv[max(loops, key=len)]))


class StarfieldMeasure:
    """features of a Starfield head (mesh-frame vertices in, as head.vertices) with the plain head's eye rims and
    lips (the same points on every head made from it: own heads, slider and blend results). fixed: normalised by the
    plain head's eye spacing (a slider that moves the eyes apart shows as such: the looks-menu map) instead of each
    head's own (as Skyrim faces are measured: what a fit compares)."""

    def __init__(self, head, fixed: bool = False):
        from . import childshape as CS, facefit
        self.apply4 = facefit.apply4
        self.node = np.asarray(head.model_xf, float)
        self.t = np.asarray(head.triangles, int)
        base = facefit.apply4(self.node, head.vertices)
        eyes, mouth = CS.starfield_eyes_mouth(base, self.t)
        if eyes is None or mouth is None:
            raise ValueError("Starfield head: eye / mouth openings not found")
        self.rings = CS.eye_rims(base, self.t, eyes)
        self.lips = CS.lip_loops(base, self.t, mouth)
        self.fixed = fixed
        self.centres = [ring_points(base, r)["centre"] for r in self.rings]

    def __call__(self, mesh_v) -> Dict[str, float]:
        mv = self.apply4(self.node, np.asarray(mesh_v, float))
        cen = self.centres if self.fixed else [ring_points(mv, r)["centre"] for r in self.rings]
        v = normalise(mv, cen)
        return features(v, landmarks(v, self.rings, v[self.lips]))
