"""Skyrim worn gear onto Starfield's body by its own skeleton (owner 2026-11-06: "fit the Starfield body the way it
does on Skyrim's"; Outfit Studio's fit left the collar over the face, the gloves on hip weights and the coat folded).

1. Bones: every Skyrim bone the meshes use gets a transform Skyrim model space -> Starfield skeleton space. A
   similarity fit of the matched joints (skeletonmap) lines the skeletons up as a whole; then each mapped bone moves
   its joint onto the Starfield joint, turns its direction (joint -> child joint) onto Starfield's and stretches along
   that direction by the length ratio (clamped). Bones without a child inherit their parent's turn; unmapped Skyrim
   bones (skirt chains, pauldrons, belly) follow the nearest mapped joint.
2. Gear: each vertex moves by the blend of its own Skyrim bones' transforms (linear blend, its Skyrim weights), so the
   collar follows the neck, the gloves the hands and the boots the feet.
3. Body: the Skyrim body moved the same way is compared with the Starfield body (nearest surface); the offset that
   puts it on the Starfield surface is smoothed and carried onto the gear nearby (girth, shoulders, chest). Gear left
   inside the Starfield body is pushed out to a small gap; skin pieces (gear lying on the Skyrim body) follow the
   offset only.
4. Weights: Skyrim bones renamed to Starfield bones (skeletonmap; a SPLIT bone shares its weight), at most 4.
Binds for the writer: bone rest world (skeleton.nif) against the body mesh's frame, as the game's own body.

Supported hypothesis until the owner's screenshots: the clamp range, the smoothing, the gap.
"""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import sfmorph, skeletonmap
from .skyrimhair import MAX_WEIGHTS, UNIT, HairShape, nearest_surface, _vertex_face_normals

STRETCH = (0.75, 1.33)          # bone length ratio clamp
REACH = 0.08                    # m: Skyrim body points farther from Starfield's surface get no offset
CARRY = 0.10                    # m: gear takes the body offset of Skyrim body points within this distance
KEEP_REACH = 0.06               # m: gear that sat within this of Skyrim's body keeps its Skyrim gap on Starfield's
PULL_MAX = 0.04                 # m: most a vertex is pulled back in
COVER_MAX = 0.025               # m: most a gear vertex is moved to cover body points coming through it
FIT_VERSION = 1                 # bump when what a fit produces changes (item_convert reuses fits by it)
#                                 2026-11-20 not bumped for the hand skin piece: it changes only items on Skyrim's
#                                 hands slot (ArmorHideGauntlets, ClothesFarmGloves03, PrisonerCuffs so far), refitted
#                                 by name (item_convert --armor ... --refit --refit-male) instead of every item
FEMALE_FIT_VERSION = 4          # bump when only female fits change (owner 2026-11-19: male outfits look great, not a
#                                 thing changes on them, not even a refit). 2: strap gap 12 mm (withdrawn); 3: the
#                                 game body's own binds on the gear (skeleton_binds body_binds); 4: the hands mesh's
#                                 own binds on hand bones too (gear_fit.hand_binds_for_gear)
GAP = 0.004                     # m: gear pushed this far outside the Starfield body
PUSH_REACH = 0.06               # m: only gear this close to the Starfield body is pushed
SKIN_DEPTH = 0.003              # m: a shape whose vertices lie this close to the Skyrim body is a skin piece


def _chains() -> List[Tuple[str, str]]:
    out = [("NPC Pelvis [Pelv]", "NPC Spine [Spn0]"), ("NPC Spine [Spn0]", "NPC Spine1 [Spn1]"),
           ("NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]"), ("NPC Spine2 [Spn2]", "NPC Neck [Neck]"),
           ("NPC Neck [Neck]", "NPC Head [Head]")]
    for s in "LR":
        out += [(f"NPC {s} Thigh [{s}Thg]", f"NPC {s} Calf [{s}Clf]"),
                (f"NPC {s} Calf [{s}Clf]", f"NPC {s} Foot [{s}ft ]"),
                (f"NPC {s} Foot [{s}ft ]", f"NPC {s} Toe0 [{s}Toe]"),
                (f"NPC {s} Clavicle [{s}Clv]", f"NPC {s} UpperArm [{s}Uar]"),
                (f"NPC {s} UpperArm [{s}Uar]", f"NPC {s} Forearm [{s}Lar]"),
                (f"NPC {s} Forearm [{s}Lar]", f"NPC {s} Hand [{s}Hnd]"),
                (f"NPC {s} Hand [{s}Hnd]", f"NPC {s} Finger20 [{s}F20]")]
        for d in "01234":
            out += [(f"NPC {s} Finger{d}0 [{s}F{d}0]", f"NPC {s} Finger{d}1 [{s}F{d}1]"),
                    (f"NPC {s} Finger{d}1 [{s}F{d}1]", f"NPC {s} Finger{d}2 [{s}F{d}2]")]
    return out


CHILD: Dict[str, str] = dict(_chains())
# bones with no child of their own turn like this one
INHERIT: Dict[str, str] = {"NPC Head [Head]": "NPC Neck [Neck]", "NPC Root [Root]": "NPC Pelvis [Pelv]",
                           "NPC COM [COM ]": "NPC Pelvis [Pelv]"}
for _s in "LR":
    INHERIT.update({f"NPC {_s} UpperarmTwist1 [{_s}Ut1]": f"NPC {_s} UpperArm [{_s}Uar]",
                    f"NPC {_s} UpperarmTwist2 [{_s}Ut2]": f"NPC {_s} UpperArm [{_s}Uar]",
                    f"NPC {_s} ForearmTwist1 [{_s}Lt1]": f"NPC {_s} Forearm [{_s}Lar]",
                    f"NPC {_s} ForearmTwist2 [{_s}Lt2]": f"NPC {_s} Forearm [{_s}Lar]",
                    f"NPC {_s} Toe0 [{_s}Toe]": f"NPC {_s} Foot [{_s}ft ]"})
    for _d in "01234":
        INHERIT[f"NPC {_s} Finger{_d}2 [{_s}F{_d}2]"] = f"NPC {_s} Finger{_d}1 [{_s}F{_d}1]"


# torso bones: moved onto Starfield's joints only, no turn or stretch (2026-11-06, Ralof: Skyrim's pelvis joint sits
# level with the spine base, so pelvis -> spine pointed sideways and turned the hips 53 deg; Starfield has four spine
# bones to Skyrim's three, so segment lengths do not compare and the clamp squashed them to 0.75)
NO_TURN = ("NPC Pelvis [Pelv]", "NPC Spine [Spn0]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]", "NPC Root [Root]",
           "NPC COM [COM ]",
           # the neck too (2026-11-06, Ralof's cowl: weighted chest + neck, the neck moved onto its own Starfield joint
           # and the two halves pulled the cowl out into a bulge behind the neck)
           "NPC Neck [Neck]",
           # and the head (2026-11-06: the cowl's top is partly head-weighted; Starfield's head joint sits farther
           # forward, so moving it onto that joint pulled the cowl forward). Helmets will want their own head fit.
           "NPC Head [Head]")
# joints the overall fit lines up: the body's axis and legs. Arms and fingers are left out (2026-11-06, Ralof: with
# them in, Skyrim's different A-pose arm angle tipped the whole torso back, chest forward and coat hem behind); the
# arms get their own per-bone turns.
AXIAL = ("NPC Pelvis [Pelv]", "NPC Spine [Spn0]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]", "NPC Neck [Neck]",
         "NPC Head [Head]", "NPC L Thigh [LThg]", "NPC R Thigh [RThg]", "NPC L Calf [LClf]", "NPC R Calf [RClf]",
         "NPC L Foot [Lft ]", "NPC R Foot [Rft ]")
AGREE = 0.7                     # body offsets: Skyrim and Starfield normals must agree this well (cos)
CAP = 0.04                      # m: largest body offset
SKIN_GAP = 0.002                # m: skin pieces (Skyrim body-textured parts, e.g. trousers painted on) pushed this far
ENVELOPE = {s: ((f"NPC {s} Foot [{s}ft ]", f"NPC {s} Toe0 [{s}Toe]"), (f"{s}_Foot", f"{s}_Toe")) for s in "LR"}
ENVELOPE_SCALE = (0.9, 1.35)    # per-axis clamp of the foot box fit
NEAR_WEIGHTS = (0.025, 0.05)    # m: gear this close to the body takes the body's weights, fading to its own by the 2nd
# weights only (animation keeps skeletonmap's bones): Starfield's body turns its neck with C_Neck_Twist (395 body
# vertices; C_Neck moves none), so gear on C_Neck stayed put when the head turned (owner 2026-11-06)
WEIGHT_REMAP = {"C_Neck": "C_Neck_Twist"}
NECK_SQUASH = (0.7, 1.0)        # clamp of the neck height ratio (Starfield / Skyrim, neck joint -> head joint)
DROP_TO_JOINT = ("NPC Neck [Neck]", "NPC Head [Head]")   # torso bones that still take their joint's height
FAR = 0.5                       # m: gear farther than this outside the Starfield body box means a broken transform


@dataclass
class SkyShape:
    """A Skyrim skinned shape in metres, Skyrim model space."""
    name: bytes
    points: np.ndarray
    normals: np.ndarray
    uvs: list
    triangles: list
    bones: List[str]
    weights: list                    # per vertex [(bone index, weight)]
    joints: Dict[str, np.ndarray] = field(default_factory=dict)     # bone -> 4x4 bind world, metres


def from_skyrim(s) -> SkyShape:
    """A skyrimskin.SkinnedShape as a SkyShape (vertices to model space, units to metres, bind worlds per bone)."""
    from .skyrimhair import _bind_world, skin_to_model
    to_model, rot = skin_to_model(s)
    pts = np.array([to_model(v) for v in s.positions], float).reshape(-1, 3) * UNIT
    names = [b.decode("latin-1") if isinstance(b, bytes) else b for b in s.bones]
    tris = [tuple(int(i) for i in t) for t in s.triangles]
    if s.normals:
        nrm = np.array([rot(v) for v in s.normals], float)
    else:
        nrm = _vertex_face_normals(pts, np.array(tris, int).reshape(-1, 3))
    nrm = nrm / np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    joints = {}
    for k, nm in enumerate(names):
        if k < len(s.binds):
            w = _bind_world(s, k).copy()
            w[:3, 3] *= UNIT
            joints[nm] = w
    return SkyShape(s.name, pts, nrm, list(s.uvs), tris, names, [list(vw) for vw in s.weights], joints)


def sf_of(sky_bone: str) -> List[Tuple[str, float]]:
    if sky_bone in skeletonmap.MAP:
        return [(skeletonmap.MAP[sky_bone], 1.0)]
    if sky_bone in skeletonmap.SPLIT:
        return list(skeletonmap.SPLIT[sky_bone])
    return []


def similarity(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """4x4 s R x + t taking src points onto dst points (least squares, Umeyama)."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    u, sv, vt = np.linalg.svd(b.T @ a / len(src))
    d = np.eye(3)
    if np.linalg.det(u @ vt) < 0:
        d[2, 2] = -1
    r = u @ d @ vt
    s = float(np.trace(np.diag(sv) @ d) / ((a * a).sum() / len(src)))
    m = np.eye(4)
    m[:3, :3] = s * r
    m[:3, 3] = md - s * r @ ms
    return m


def rot_between(a, b) -> np.ndarray:
    """The smallest rotation turning direction a onto direction b."""
    a = np.asarray(a, float) / (np.linalg.norm(a) or 1.0)
    b = np.asarray(b, float) / (np.linalg.norm(b) or 1.0)
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.999999:
        axis = np.cross(a, [1.0, 0, 0])
        if np.linalg.norm(axis) < 1e-6:
            axis = np.cross(a, [0, 1.0, 0])
        axis /= np.linalg.norm(axis)
        return 2 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1.0 + c)


def bone_transforms(joints: Dict[str, np.ndarray], sf_world: Dict[str, np.ndarray],
                    stretch=STRETCH) -> Tuple[Dict[str, np.ndarray], Dict]:
    """({Skyrim bone: 4x4 Skyrim model (m) -> Starfield skeleton space}, report)."""
    def sf_main(b):
        hits = [n for n, _w in sorted(sf_of(b), key=lambda x: -x[1]) if n in sf_world]
        return hits[0] if hits else None
    pairs = [(b, sf_main(b)) for b in joints if sf_main(b)]
    if len(pairs) < 3:
        raise ValueError(f"only {len(pairs)} Skyrim joints match Starfield bones")
    axial = [(b, f) for b, f in pairs if b in AXIAL]
    fit_pairs = axial if len(axial) >= 4 else pairs
    src = np.array([joints[b][:3, 3] for b, _f in fit_pairs])
    dst = np.array([sf_world[f][:3, 3] for _b, f in fit_pairs])
    g = similarity(src, dst)
    rep_fit = [b for b, _f in fit_pairs]
    gl = g[:3, :3]
    aligned = {b: g[:3, :3] @ m[:3, 3] + g[:3, 3] for b, m in joints.items()}
    turn, out, rep = {}, {}, {"global_scale": float(np.cbrt(np.linalg.det(gl))), "bones": {}}

    def make(b, r, s_len, u):
        """x -> q + R S (G x - G p): the joint onto Starfield's, turned and stretched about it."""
        q = sf_world[sf_main(b)][:3, 3]
        rs = r @ (np.eye(3) + (s_len - 1.0) * np.outer(u, u)) @ gl
        a = np.eye(4)
        a[:3, :3] = rs
        a[:3, 3] = q - rs @ joints[b][:3, 3]
        return a

    for b, f in pairs:
        if b in NO_TURN:
            # the torso moves as one piece, by the overall fit (2026-11-06, Ralof: each torso joint moved onto its own
            # Starfield joint stepped the chest forward of the belly into a bulge with a crease)
            turn[b] = np.eye(3)
            out[b] = g.copy()
            rep["bones"][b] = {"to": f, "stretch": 1.0, "turn_deg": 0.0, "torso": True}
            if b in DROP_TO_JOINT:
                # height only (2026-11-06, Ralof's cowl too high: Starfield's neck sits lower on the shoulders);
                # forward / sideways stay with the torso (moving onto the joint fully made the cowl jut forward)
                dz = float(sf_world[f][2, 3] - (gl @ joints[b][:3, 3] + g[:3, 3])[2])
                out[b][2, 3] += dz
                rep["bones"][b]["height_mm"] = round(dz * 1000, 1)
                head_sky, head_sf = "NPC Head [Head]", sf_main("NPC Head [Head]")
                if b == "NPC Neck [Neck]" and head_sky in joints and head_sf:
                    # Starfield's neck is shorter: squash the neck's gear in height about the neck joint
                    # (2026-11-06, owner: the cowl a turtleneck where Skyrim's is a half one)
                    sky_len = float(np.linalg.norm(aligned[head_sky] - aligned[b]))
                    sf_len = float(np.linalg.norm(sf_world[head_sf][:3, 3] - sf_world[f][:3, 3]))
                    r = float(np.clip(sf_len / max(sky_len, 1e-6), *NECK_SQUASH))
                    qz = float(sf_world[f][2, 3])
                    sq = np.eye(4)
                    sq[2, 2], sq[2, 3] = r, qz * (1.0 - r)
                    out[b] = sq @ out[b]
                    rep["bones"][b]["neck_height_ratio"] = round(r, 3)
            continue
        c = CHILD.get(b)
        cf = sf_main(c) if c in joints else None
        if c in joints and cf:
            ds = aligned[c] - aligned[b]
            df = sf_world[cf][:3, 3] - sf_world[f][:3, 3]
            if np.linalg.norm(ds) > 1e-4 and np.linalg.norm(df) > 1e-4:
                r = rot_between(ds, df)
                s_len = float(np.clip(np.linalg.norm(df) / np.linalg.norm(ds), *stretch))
                turn[b] = r
                out[b] = make(b, r, s_len, ds / np.linalg.norm(ds))
                rep["bones"][b] = {"to": f, "stretch": round(s_len, 3),
                                   "turn_deg": round(float(np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1)))), 1)}
    for _ in range(4):                                     # childless bones: their parent's turn, no stretch
        for b, f in pairs:
            if b in out:
                continue
            p = INHERIT.get(b)
            if p in turn or p is None:
                r = turn.get(p, np.eye(3))
                turn[b] = r
                out[b] = make(b, r, 1.0, np.array([0.0, 0.0, 1.0]))
                rep["bones"][b] = {"to": f, "stretch": 1.0, "turn_from": p}
    for b, f in pairs:                                     # anything left: no turn
        if b not in out:
            out[b] = make(b, np.eye(3), 1.0, np.array([0.0, 0.0, 1.0]))
            rep["bones"][b] = {"to": f, "stretch": 1.0, "turn_from": None}
    mapped = list(out)
    mp = np.array([aligned[b] for b in mapped])
    for b in joints:                                       # unmapped Skyrim bones follow the nearest mapped joint
        if b not in out:
            near = mapped[int(np.argmin(np.linalg.norm(mp - aligned[b], axis=1)))]
            out[b] = out[near]
            rep["bones"][b] = {"follows": near}
    rep["fit_joints"] = rep_fit
    rep["joint_rms_m"] = float(np.sqrt(np.mean(np.sum((src @ gl.T + g[:3, 3] - dst) ** 2, axis=1))))
    return out, rep


def follow_map(joints: Dict[str, np.ndarray], transforms: Dict[str, np.ndarray]) -> Dict[str, str]:
    """{unmapped Skyrim bone: mapped Skyrim bone it follows} (same transform object)."""
    mapped = {b for b in transforms if sf_of(b)}
    out = {}
    for b in transforms:
        if b not in mapped:
            out[b] = next((m for m in mapped if transforms[m] is transforms[b]), None)
    return out


def blend(points: np.ndarray, normals: np.ndarray, bones: List[str], weights, transforms) -> Tuple[np.ndarray,
                                                                                                    np.ndarray]:
    """Linear blend of each vertex's Skyrim bone transforms (its own weights); normals by the blended matrix."""
    pts = np.empty_like(points)
    nrm = np.empty_like(normals)
    for v, vw in enumerate(weights):
        m = np.zeros((4, 4))
        tot = 0.0
        for bi, w in vw:
            t = transforms.get(bones[bi]) if 0 <= bi < len(bones) else None
            if t is not None and w > 0:
                m += w * t
                tot += w
        if tot <= 0:
            m = next(iter(transforms.values()))
        else:
            m /= tot
        pts[v] = m[:3, :3] @ points[v] + m[:3, 3]
        n = np.linalg.inv(m[:3, :3]).T @ normals[v]
        nrm[v] = n / (np.linalg.norm(n) or 1.0)
    return pts, nrm


# Skyrim's skirt chains (SkirtFBone01..03 etc.) have no Starfield bones; the animations swing them part way with the
# legs. Shared between the hips and the thighs (2026-11-07, owner: Hadvar's tassets lifted with each leg when running,
# opening round the legs; they had taken the thigh skin's weights). Front / back plates between both thighs.
SKIRT_SHARES = {"F": (("C_Hips", 0.5), ("L_Thigh", 0.25), ("R_Thigh", 0.25)),
                "B": (("C_Hips", 0.5), ("L_Thigh", 0.25), ("R_Thigh", 0.25)),
                "L": (("C_Hips", 0.6), ("L_Thigh", 0.4)),
                "R": (("C_Hips", 0.6), ("R_Thigh", 0.4))}


def skirt_shares(sky_bone: str) -> List[Tuple[str, float]]:
    m = re.match(r"Skirt([FBLR])Bone\d+$", sky_bone or "")
    return list(SKIRT_SHARES[m.group(1)]) if m else []


SKIRT_THIGH = (0.3, 0.9)     # thigh share at the skirt's top (the hips) and at knee height; it rises with the square
#                              root of the way down (2026-11-07, owner: in a wide combat stance the thighs still came
#                              through the middle of the skirt with (0.2, 0.8) rising evenly)


def skirt_gradient(points: np.ndarray, joints: Dict[str, np.ndarray]):
    """Per point [(Starfield bone, weight)]: hips at the top, more and more thigh down to knee height, split between
    the thighs by how far left or right the point is (2026-11-07, owner: with fixed hips / thigh shares Hadvar's
    tassets stood out like a tutu and the thighs showed through them in a wide combat stance; Skyrim's skirt bones
    are swung by the animations, Starfield has none). None without pelvis, thigh and calf joints."""
    need = ("NPC Pelvis [Pelv]", "NPC L Thigh [LThg]", "NPC R Thigh [RThg]", "NPC L Calf [LClf]", "NPC R Calf [RClf]")
    if any(b not in joints for b in need):
        return None
    pel, lt, rt, lc, rc = (np.asarray(joints[b], float)[:3, 3] for b in need)
    top, knee = pel[2], (lc[2] + rc[2]) / 2
    p = np.asarray(points, float)
    t = np.clip((top - p[:, 2]) / max(top - knee, 1e-6), 0.0, 1.0)
    thigh = SKIRT_THIGH[0] + (SKIRT_THIGH[1] - SKIRT_THIGH[0]) * np.sqrt(t)
    span = lt[0] - rt[0]
    f = np.clip((p[:, 0] - rt[0]) / (span if abs(span) > 1e-6 else 1e-6), 0.0, 1.0)   # 1: left side
    out = []
    for h, fl in zip(thigh, f):
        vw = [("C_Hips", 1.0 - h), ("L_Thigh", h * fl), ("R_Thigh", h * (1.0 - fl))]
        out.append(sorted(((b, float(x)) for b, x in vw if x > 1e-4), key=lambda bx: -bx[1]))
    return out


HANG_GAP = 0.04      # m (2026-11-07, owner: at 2 cm the skirt hugged the legs and they came through in a
#                      wide stance): a hanging skirt's distance outside the body's outline (both legs and the hips together)
HANG_KEEP = 0.35     # share of the skirt's own outward flare kept (2026-11-07, owner's side views: Skyrim's in-game
#                      skirt leaves room in front of the thigh and tilts out a little)
HANG_RAMP = 0.15     # m below the skirt's top over which the gap (and kept flare) grows from nothing
HANG_SECTORS = 48
HANG_BODY_R = 0.22   # m from the hips' axis: the body's section without the hands hanging at its sides


def _hull(points2: np.ndarray) -> np.ndarray:
    """Convex hull (counter-clockwise) of 2-D points."""
    p = np.unique(np.round(np.asarray(points2, float), 6), axis=0)
    if len(p) < 3:
        return p
    p = p[np.lexsort((p[:, 1], p[:, 0]))]

    def half(pts):
        h = []
        for q in pts:
            while len(h) >= 2 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1])
                                   - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h
    lower, upper = half(p), half(p[::-1])
    return np.array(lower[:-1] + upper[:-1])


def _hull_radius(hull: np.ndarray, angles: np.ndarray) -> np.ndarray:
    """Distance from the origin to the hull boundary along each angle (atan2(x, y) convention); nan if none."""
    out = np.full(len(angles), np.nan)
    if len(hull) < 3:
        return out
    a, b = hull, np.roll(hull, -1, axis=0)
    for k, t in enumerate(angles):
        d = np.array([np.sin(t), np.cos(t)])
        e = b - a
        den = d[0] * e[:, 1] - d[1] * e[:, 0]
        ok = np.abs(den) > 1e-12
        s_ = np.where(ok, (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0]) / np.where(ok, den, 1), np.nan)
        u = np.where(ok, (a[:, 0] * d[1] - a[:, 1] * d[0]) / np.where(ok, den, 1), np.nan)
        hit = ok & (s_ > 0) & (u >= -1e-9) & (u <= 1 + 1e-9)
        if hit.any():
            out[k] = float(np.nanmax(np.where(hit, s_, np.nan)))
    return out


def _ring_radius(r: np.ndarray, sec: np.ndarray, z: np.ndarray, top: float) -> np.ndarray:
    """Per sector, the median radius of the points within 3 cm of the top (gaps filled round)."""
    out = np.full(HANG_SECTORS, np.nan)
    for k in range(HANG_SECTORS):
        m = (sec == k) & (z > top - 0.03)
        if m.any():
            out[k] = np.median(r[m])
    good = ~np.isnan(out)
    if not good.any():
        return out
    return np.interp(np.arange(HANG_SECTORS), np.nonzero(good)[0], out[good], period=HANG_SECTORS)


def _polar(p: np.ndarray, axis) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    d = p[:, :2] - np.asarray(axis, float)[:2]
    r = np.hypot(d[:, 0], d[:, 1])
    ang = np.arctan2(d[:, 0], d[:, 1])
    sec = np.mod(((ang + np.pi) / (2 * np.pi) * HANG_SECTORS).astype(int), HANG_SECTORS)
    return d, r, ang, sec


def hang_skirt(pts: np.ndarray, mask: np.ndarray, body_pts: np.ndarray, axis, gap: float = HANG_GAP,
               sky_pts=None, sky_axis=None, scale: float = 1.0):
    """Skirt vertices hung down round the body's outline (2026-11-07, measured on the owner's Hadvar debug meshes:
    Skyrim's skirt is modelled flared, an A 27 cm from the centre at the hem against 20 cm of hips; Skyrim's
    animations turn its skirt bones so it hangs; Starfield has none, so ours stood out and up like a tutu). Per 2 cm
    band the outline is the convex hull of the body's section (both legs and the hips together, so front and back
    plates hang flat across). Each skirt vertex below the top band goes to the outline + gap (+ its layer: how far
    it lay outside the innermost skirt vertex of its band and direction, up to 3 cm, so plates stay over the cloth)
    and hangs from the skirt's top ring at its Skyrim distance from that ring (sky_pts, times scale; else the
    current one): it swings in and down, as Skyrim's does. Returns (points, vertices moved)."""
    pts = np.asarray(pts, float).copy()
    idx = np.nonzero(mask)[0]
    if not len(idx):
        return pts, 0
    ax = np.asarray(axis, float)[:2]
    body = np.asarray(body_pts, float)
    sk = pts[idx]
    d, r, ang, sec = _polar(sk, ax)
    top = float(sk[:, 2].max())
    r_top = _ring_radius(r, sec, sk[:, 2], top)
    if np.isnan(r_top).all():
        return pts, 0
    length = np.hypot(r - r_top[sec], top - sk[:, 2])
    if sky_pts is not None and sky_axis is not None:
        sp = np.asarray(sky_pts, float)[idx]
        _d2, r2, _a2, sec2 = _polar(sp, sky_axis)
        top2 = float(sp[:, 2].max())
        rt2 = _ring_radius(r2, sec2, sp[:, 2], top2)
        if not np.isnan(rt2).all():
            length = np.hypot(r2 - rt2[sec2], top2 - sp[:, 2]) * scale
    zs = np.round(sk[:, 2] / 0.02) * 0.02
    outline = np.full(len(sk), np.nan)
    for z in np.unique(zs):
        band = body[(np.abs(body[:, 2] - z) < 0.012) & (np.hypot(body[:, 0] - ax[0], body[:, 1] - ax[1]) < HANG_BODY_R)]
        if len(band) >= 10:
            sel = np.nonzero(zs == z)[0]
            outline[sel] = _hull_radius(_hull(band[:, :2] - ax), ang[sel])
    excess = r - outline
    layer = np.zeros(len(sk))
    for z in np.unique(zs):
        for k in np.unique(sec[zs == z]):
            m = (zs == z) & (sec == k) & np.isfinite(excess)
            if m.any():
                layer[m] = np.clip(excess[m] - excess[m].min(), 0.0, 0.03)
    moved = 0
    for j in range(len(sk)):
        if not np.isfinite(outline[j]) or sk[j, 2] > top - 0.03:
            continue
        down = float(np.clip((top - sk[j, 2]) / HANG_RAMP, 0.0, 1.0))
        flare = max(excess[j] - layer[j], 0.0) if np.isfinite(excess[j]) else 0.0
        new_r = outline[j] + layer[j] + down * (gap + HANG_KEEP * flare)
        rt = r_top[sec[j]]
        dz = np.sqrt(max(length[j] ** 2 - (new_r - rt) ** 2, 0.0))
        u = d[j] / max(r[j], 1e-9)
        pts[idx[j], :2] = ax + u * new_r
        pts[idx[j], 2] = top - dz
        moved += 1
    return pts, moved


def skirt_weighted(bones: List[str], weights, share: float = 0.5) -> np.ndarray:
    """Vertices with at least `share` of their Skyrim weight on skirt bones."""
    sk = np.array([bool(skirt_shares(b)) for b in bones], bool)
    out = np.zeros(len(weights), bool)
    for i, vw in enumerate(weights):
        tot = sum(w for _b, w in vw)
        out[i] = tot > 0 and sum(w for b, w in vw if 0 <= b < len(sk) and sk[b]) >= share * tot
    return out


def sf_weights(bones: List[str], weights, sf_bones, follows: Dict[str, str]) -> List[List[Tuple[str, float]]]:
    """Skyrim weights renamed to Starfield bones (SPLIT shared, unmapped via the bone they follow), top 4."""
    out = []
    for vw in weights:
        acc: Dict[str, float] = {}
        for bi, w in vw:
            if not (0 <= bi < len(bones)) or w <= 0:
                continue
            b = bones[bi]
            hits = skirt_shares(b) or sf_of(b) or sf_of(follows.get(b) or "")
            for f, share in hits:
                f = WEIGHT_REMAP.get(f, f)
                if f in sf_bones:
                    acc[f] = acc.get(f, 0.0) + w * share
        top = sorted(acc.items(), key=lambda kv: -kv[1])[:MAX_WEIGHTS]
        tot = sum(w for _b, w in top)
        out.append([(b, w / tot) for b, w in top] if tot > 0 else [])
    return out


def _knn_mean(src: np.ndarray, values: np.ndarray, query: np.ndarray, k: int, radius: float,
              chunk: int = 256) -> np.ndarray:
    """Inverse-distance mean of `values` at the k nearest `src` points within radius of each query (0 if none)."""
    out = np.zeros((len(query), values.shape[1]))
    ss = (src * src).sum(1)
    for c in range(0, len(query), chunk):
        q = query[c:c + chunk]
        d2 = (q * q).sum(1)[:, None] + ss[None, :] - 2.0 * q @ src.T
        kk = min(k, len(src))
        idx = np.argpartition(d2, kk - 1, axis=1)[:, :kk]
        d = np.sqrt(np.maximum(np.take_along_axis(d2, idx, 1), 0.0))
        w = np.where(d < radius, 1.0 / np.maximum(d, 1e-3), 0.0)
        tot = w.sum(1, keepdims=True)
        out[c:c + chunk] = np.where(tot > 0, (w[:, :, None] * values[idx]).sum(1) / np.maximum(tot, 1e-12), 0.0)
    return out


def _knn_mean_facing(src: np.ndarray, src_n: np.ndarray, values: np.ndarray, query: np.ndarray, query_n: np.ndarray,
                     k: int, radius: float, chunk: int = 256) -> np.ndarray:
    """As _knn_mean, each source weighted also by how well its normal agrees with the query's (cos^2, facing only):
    a shin point learns from the shin, not from the calf behind it (2026-11-06, owner: the leg's shape differs)."""
    out = np.zeros((len(query), values.shape[1]))
    ss = (src * src).sum(1)
    for c in range(0, len(query), chunk):
        q, qn = query[c:c + chunk], query_n[c:c + chunk]
        d2 = (q * q).sum(1)[:, None] + ss[None, :] - 2.0 * q @ src.T
        kk = min(k, len(src))
        idx = np.argpartition(d2, kk - 1, axis=1)[:, :kk]
        d = np.sqrt(np.maximum(np.take_along_axis(d2, idx, 1), 0.0))
        face = np.clip(np.einsum("ij,ikj->ik", qn, src_n[idx]), 0.0, 1.0) ** 2
        w = np.where(d < radius, face / np.maximum(d, 1e-3), 0.0)
        tot = w.sum(1, keepdims=True)
        out[c:c + chunk] = np.where(tot > 0, (w[:, :, None] * values[idx]).sum(1) / np.maximum(tot, 1e-12), 0.0)
    return out


def outward(points: np.ndarray, normals: np.ndarray) -> np.ndarray:
    """Normals flipped if most point toward the body's vertical axis (a body surface's normals point out)."""
    c = points.mean(0)
    radial = points - c
    radial[:, 2] = 0.0
    s = np.einsum("ij,ij->i", normals, radial)
    return -normals if np.median(s) < 0 else normals


def body_offsets(sky_body: np.ndarray, sf_pts: np.ndarray, sf_nrm: np.ndarray, reach: float = REACH,
                 smooth: int = 2, sky_nrm: Optional[np.ndarray] = None, agree: float = AGREE,
                 cap: float = CAP) -> Tuple[np.ndarray, Dict]:
    """Per moved-Skyrim-body point the offset onto the Starfield surface (along Starfield's normal), smoothed. A
    point counts only when the two surfaces face the same way there (normals within acos(agree)); offsets are capped
    (2026-11-06, Ralof: unchecked matches moved the chest up to 68 mm into a shelf)."""
    depth, dist, idx = nearest_surface(sky_body, sf_pts, sf_nrm)
    ok = dist < reach
    if sky_nrm is not None and len(sky_nrm) == len(sky_body):
        ok &= np.einsum("ij,ij->i", sky_nrm, sf_nrm[idx]) > agree
    depth = np.clip(depth, -cap, cap)
    off = np.where(ok[:, None], -depth[:, None] * sf_nrm[idx], 0.0)
    for _ in range(smooth):
        off = _knn_mean(sky_body, off, sky_body, 6, 0.03)
    return off, {"matched": int(ok.sum()), "points": int(len(sky_body)),
                 "median_depth_mm": float(np.median(np.abs(depth[ok])) * 1000) if ok.any() else None}


def _vertex_triangles(n: int, tris: np.ndarray) -> np.ndarray:
    """(n, most) triangle ids round each vertex, ascending, -1 padded."""
    flat = tris.ravel()
    if not len(flat):
        return np.full((n, 1), -1, int)
    order = np.argsort(flat, kind="stable")              # stable: each vertex's triangles in ascending order
    vids, tids = flat[order], order // 3
    counts = np.bincount(vids, minlength=n)
    start = np.concatenate([[0], np.cumsum(counts)[:-1]])
    vt = np.full((n, max(1, int(counts.max()))), -1, int)
    vt[vids, np.arange(len(vids)) - start[vids]] = tids
    return vt


_SCIPY_NOTED = []


def scipy_note() -> Optional[str]:
    """A one-time line for the outfit tools when scipy is missing (2026-11-30, measured on scripts/armor/fit_bench.py:
    a real-size fit 72.7 s numpy-only, 17.9 s with scipy, the same result; most of the difference is _k_nearest)."""
    if _SCIPY_NOTED:
        return None
    _SCIPY_NOTED.append(True)
    try:
        import scipy.spatial  # noqa: F401
        return None
    except Exception:                                          # noqa: BLE001
        return ("NOTE: scipy is not installed, so each outfit fit runs about 4x slower (same result). "
                "Install it once: python -m pip install scipy")


def _k_nearest(points: np.ndarray, verts: np.ndarray, k: int, chunk: int = 512) -> np.ndarray:
    """(len(points), k) indices of the k nearest vertices: scipy's k-d tree when it is installed, else numpy in
    chunks (2026-11-12: the full distance matrix against the ~20k-vertex body was a large part of each fit)."""
    try:
        from scipy.spatial import cKDTree
    except Exception:                                          # noqa: BLE001 - numpy only
        cKDTree = None
    if cKDTree is not None:
        _d, idx = cKDTree(verts).query(points, k=k)
        return np.asarray(idx, int).reshape(len(points), k)
    vv = (verts * verts).sum(1)
    out = np.empty((len(points), k), int)
    for c0 in range(0, len(points), chunk):
        q = points[c0:c0 + chunk]
        d2 = (q * q).sum(1)[:, None] + vv[None, :] - 2.0 * q @ verts.T
        out[c0:c0 + chunk] = np.argpartition(d2, k - 1, axis=1)[:, :k]
    return out


def closest_on_mesh(points: np.ndarray, verts: np.ndarray, tris: np.ndarray, vnrm: np.ndarray, k: int = 6,
                    chunk: int = 1024, with_normals: bool = False):
    """(closest surface point, signed depth along the outward face normal, distance) of each point on a triangle
    mesh, searching the triangles around its k nearest vertices (2026-11-06: nearest-VERTEX depth missed boot and
    sole points just inside the shins and feet, where the body's vertices lie several cm apart). Vectorised over
    the points (2026-11-12: the per-point loop was most of a fit's time); among equally close triangles the lowest
    id wins, as before."""
    points = np.asarray(points, float)
    verts = np.asarray(verts, float)
    tris = np.asarray(tris, int).reshape(-1, 3)
    best_p = np.zeros_like(points)
    best_d = np.full(len(points), np.inf)
    best_s = np.zeros(len(points))
    best_n = np.zeros_like(points)
    if len(points) and len(verts) and len(tris):
        a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
        fn = np.cross(b - a, c - a)
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        flip = np.einsum("ij,ij->i", fn, vnrm[tris].sum(1)) < 0      # face normals the way the vertex normals point
        fn[flip] *= -1
        vt = _vertex_triangles(len(verts), tris)
        near = _k_nearest(points, verts, min(k, len(verts)))
        for c0 in range(0, len(points), chunk):
            q = points[c0:c0 + chunk]
            cand = np.sort(vt[near[c0:c0 + chunk]].reshape(len(q), -1), axis=1)
            ok = cand >= 0
            ci = np.where(ok, cand, 0)
            cp = _closest_on_triangles(q[:, None, :], a[ci], b[ci], c[ci])
            dist = np.where(ok, np.linalg.norm(cp - q[:, None, :], axis=-1), np.inf)
            i = np.argmin(dist, axis=1)                          # first of equals: the lowest triangle id
            rows = np.arange(len(q))
            have = np.isfinite(dist[rows, i])
            t = ci[rows, i]
            sl = slice(c0, c0 + len(q))
            best_p[sl] = np.where(have[:, None], cp[rows, i], 0.0)
            best_d[sl] = np.where(have, dist[rows, i], np.inf)
            # the same arithmetic as a per-point (q - cp) @ n, so depths exactly on the surface keep their sign
            # (batched matmul: the same bits as x @ y per point, 2026-11-30; SpeedEquivalenceTests)
            s_ = np.matmul((q - cp[rows, i])[:, None, :], fn[t][:, :, None])[:, 0, 0] if len(q) else np.zeros(0)
            best_s[sl] = np.where(have, s_, 0.0)
            best_n[sl] = np.where(have[:, None], fn[t], 0.0)
    if with_normals:
        return best_p, best_s, best_d, best_n
    return best_p, best_s, best_d


def _closest_on_triangles(p, a, b, c) -> np.ndarray:
    """Closest point to p on each triangle (a, b, c) (Ericson, Real-Time Collision Detection 5.1.5), vectorised;
    p broadcasts against a / b / c (a point and (m, 3) triangles, or (n, 1, 3) points and (n, m, 3) triangles)."""
    dot = lambda u, v: np.einsum("...j,...j->...", u, v)               # noqa: E731
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = dot(ab, ap), dot(ac, ap)
    bp = p - b
    d3, d4 = dot(ab, bp), dot(ac, bp)
    cp = p - c
    d5, d6 = dot(ab, cp), dot(ac, cp)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) > 1e-20, va + vb + vc, 1e-20)
    v, w = vb / den, vc / den
    out = a + ab * v[..., None] + ac * w[..., None]                    # inside the face
    with np.errstate(divide="ignore", invalid="ignore"):
        # edges
        e_ab = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        t = np.where(e_ab, d1 / np.where(d1 - d3 != 0, d1 - d3, 1), 0)
        out = np.where(e_ab[..., None], a + ab * t[..., None], out)
        e_ac = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        t = np.where(e_ac, d2 / np.where(d2 - d6 != 0, d2 - d6, 1), 0)
        out = np.where(e_ac[..., None], a + ac * t[..., None], out)
        e_bc = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
        t = np.where(e_bc, (d4 - d3) / np.where((d4 - d3) + (d5 - d6) != 0, (d4 - d3) + (d5 - d6), 1), 0)
        out = np.where(e_bc[..., None], b + (c - b) * t[..., None], out)
    # vertices
    out = np.where(((d1 <= 0) & (d2 <= 0))[..., None], a, out)
    out = np.where(((d3 >= 0) & (d4 <= d3))[..., None], b, out)
    out = np.where(((d6 >= 0) & (d5 <= d6))[..., None], c, out)
    return out


# Per-mesh results reused within a fit (2026-11-30, owner: "what the majority of time is spent doing"; profiled on a
# synthetic real-size fit: seam_tris / part_links ran 30 times on the same few meshes and were a quarter of the fit,
# _neighbours rebuilt in Python for every smooth_moves call). Keyed by the arrays' contents, so a changed mesh is never
# served an old answer; results are read-only arrays (callers do not change them). Same numbers, to the bit.
_MESH_CACHE: Dict[tuple, object] = {}
_MESH_CACHE_MAX = 64


def _key(*parts) -> tuple:
    import hashlib
    h = hashlib.blake2b(digest_size=16)
    for x in parts:
        if isinstance(x, np.ndarray):
            a = np.ascontiguousarray(x)
            h.update(str((a.dtype.str, a.shape)).encode())
            h.update(a.tobytes())
        else:
            h.update(repr(x).encode())
        h.update(b"|")
    return (h.digest(),)


def _cached(name: str, key: tuple, make):
    k = (name,) + key
    if k not in _MESH_CACHE:
        if len(_MESH_CACHE) >= _MESH_CACHE_MAX:
            _MESH_CACHE.pop(next(iter(_MESH_CACHE)))
        _MESH_CACHE[k] = make()
    return _MESH_CACHE[k]


def _readonly(*arrs):
    for a in arrs:
        a.setflags(write=False)
    return arrs if len(arrs) > 1 else arrs[0]


def _neighbours(n: int, tris: np.ndarray) -> List[np.ndarray]:
    t = np.asarray(tris, int).reshape(-1, 3)
    return _cached("neighbours", _key(int(n), t), lambda: _neighbours_raw(n, t))


def _neighbours_raw(n: int, tris: np.ndarray) -> List[np.ndarray]:
    nb = [set() for _ in range(n)]
    for a, b, c in tris:
        nb[a] |= {b, c}
        nb[b] |= {a, c}
        nb[c] |= {a, b}
    return [_readonly(np.array(sorted(x), int)) for x in nb]


def _neighbour_table(n: int, tris: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(n, most) neighbour ids per vertex in _neighbours' order, padded with n (a zero row), and the degrees."""
    t = np.asarray(tris, int).reshape(-1, 3)

    def make():
        nb = _neighbours(n, t)
        deg = np.array([len(x) for x in nb], int)
        pad = np.full((n, max(1, int(deg.max()) if n else 1)), n, int)
        for v, x in enumerate(nb):
            pad[v, :len(x)] = x
        return _readonly(pad, deg)
    return _cached("neighbour_table", _key(int(n), t), make)


def cover(gear: np.ndarray, gear_nrm: np.ndarray, gear_tris, body: np.ndarray, body_nrm: Optional[np.ndarray] = None,
          gap: float = GAP, reach: float = 0.04, iters: int = 6, k: int = 3,
          most: float = COVER_MAX) -> Tuple[np.ndarray, int]:
    """Push gear faces out over body points that come through them (2026-11-06, Ralof's boots: 202 vertices, every one
    outside the leg, yet the flat faces between them cut through the calf and toes). A body point counts when its
    closest gear point is within `reach`, lies inside a face (the offset runs along the face normal, not off an
    edge, so the leg above an opening does not drag its rim), that face looks away from the body (its normal agrees
    with the body's there: inner layers facing the skin are left alone) and the point is less than `gap` inside it.
    The k gear vertices nearest the spot get the shortfall; the push is spread over each vertex's neighbours (two
    averaging passes, so single vertices do not spike), capped at `most` in total, and repeated."""
    tris = np.asarray(gear_tris, int).reshape(-1, 3)
    if not len(tris) or not len(body):
        return gear, 0
    out = gear.copy()
    nrm = gear_nrm / np.maximum(np.linalg.norm(gear_nrm, axis=1, keepdims=True), 1e-12)
    lo, hi = gear.min(0) - reach, gear.max(0) + reach
    sel = ((body >= lo) & (body <= hi)).all(1)
    near_body = body[sel]
    near_n = body_nrm[sel] if body_nrm is not None else None
    nb = _neighbours(len(out), tris)
    total = np.zeros(len(out))
    for _ in range(iters):
        if not len(near_body):
            break
        cp, depth, dist, fn = closest_on_mesh(near_body, out, tris, nrm, with_normals=True)
        along = np.abs(depth) >= 0.9 * np.maximum(dist, 1e-9)
        bad = (dist < reach) & along & (depth > -gap)
        if near_n is not None:
            bad &= np.einsum("ij,ij->i", fn, near_n) > 0.3
        if not bad.any():
            break
        need = depth[bad] + gap
        push = np.zeros(len(out))
        gg = (out * out).sum(1)
        q = cp[bad]
        d2 = (q * q).sum(1)[:, None] + gg[None, :] - 2.0 * q @ out.T
        kk = min(k, len(out))
        idx = np.argpartition(d2, kk - 1, axis=1)[:, :kk]
        for j in range(len(q)):
            for v in idx[j]:
                if need[j] > push[v]:
                    push[v] = need[j]
        for _p in range(2):                               # spread to neighbours: no single-vertex spikes
            spread = np.array([max(push[v], push[nb[v]].mean() if len(nb[v]) else 0.0) * 1.0
                               if push[v] > 0 else (0.5 * push[nb[v]].max() if len(nb[v]) else 0.0)
                               for v in range(len(out))])
            push = spread
        push = np.minimum(push, np.maximum(most - total, 0.0))
        if not (push > 1e-5).any():
            break
        out += push[:, None] * nrm
        total += push
    return out, int((total > 1e-5).sum())


NECK_RATIO = (0.6, 1.0)        # clamp of the Starfield / Skyrim neck height ratio (clavicles -> head joint)
NECK_RADIUS = (0.07, 0.14)      # m from the neck's axis: full squash inside the first, none past the second


def neck_squash_params(joints: Dict[str, np.ndarray], transforms: Dict[str, np.ndarray],
                       sf_world: Dict[str, np.ndarray]):
    """(ratio, Starfield clavicle height, neck axis x y) or None: Starfield's neck is shorter than Skyrim's (clavicles
    to head joint), so gear around it is squashed in height above the clavicles (2026-11-06, Ralof: the cowl's top
    sat ~5 cm higher on Starfield's neck than on Skyrim's: a turtleneck where Skyrim's is a half one)."""
    g = transforms.get("NPC Spine2 [Spn2]")
    clav_sky = [joints[b][:3, 3] for b in ("NPC L Clavicle [LClv]", "NPC R Clavicle [RClv]") if b in joints]
    clav_sf = [sf_world[b][:3, 3] for b in ("L_Clavicle", "R_Clavicle") if b in sf_world]
    if g is None or not clav_sky or not clav_sf or "NPC Head [Head]" not in joints or "C_Head" not in sf_world:
        return None
    sky = lambda p: g[:3, :3] @ p + g[:3, 3]
    sky_base = float(np.mean([sky(p)[2] for p in clav_sky]))
    sky_top = float(sky(joints["NPC Head [Head]"][:3, 3])[2])
    sf_base = float(np.mean([p[2] for p in clav_sf]))
    sf_top = float(sf_world["C_Head"][2, 3])
    r = float(np.clip((sf_top - sf_base) / max(sky_top - sky_base, 1e-6), *NECK_RATIO))
    axis = (sf_world["C_Neck"] if "C_Neck" in sf_world else sf_world["C_Head"])[:2, 3]
    return r, sf_base, np.asarray(axis, float)


def wrap_params(heads, sky_bp, sky_bt, sf_pts, sf_tris, joints, sf_world):
    """neck_wrap's (Skyrim surface, Starfield surface, axes, clavicle heights): the bodies plus the whole heads."""
    sky_clav = [joints[b][:3, 3] for b in ("NPC L Clavicle [LClv]", "NPC R Clavicle [RClv]") if b in joints]
    sf_clav = [sf_world[b][:3, 3] for b in ("L_Clavicle", "R_Clavicle") if b in sf_world]
    # the neck joint, else the head joint (same x, y; 2026-11-07, Farengar: his robe and body have no neck-weighted
    # vertices, so the Skyrim neck joint was unknown and every neck step was skipped)
    sky_n = next((joints[b] for b in ("NPC Neck [Neck]", "NPC Head [Head]") if b in joints), None)
    sf_n = next((sf_world[b] for b in ("C_Neck", "C_Head") if b in sf_world), None)
    if heads is None or sky_n is None or sf_n is None or not sky_clav or not sf_clav:
        return None
    (sh_p, sh_t), (fh_p, fh_t) = heads

    def join(p1, t1, p2, t2):
        p1, p2 = np.asarray(p1, float).reshape(-1, 3), np.asarray(p2, float).reshape(-1, 3)
        return (np.concatenate([p1, p2]), np.concatenate([np.asarray(t1, int).reshape(-1, 3),
                                                          np.asarray(t2, int).reshape(-1, 3) + len(p1)]))
    return (join(sky_bp, sky_bt, sh_p, sh_t), join(sf_pts, sf_tris, fh_p, fh_t),
            sky_n[:3, 3], sf_n[:3, 3],
            float(np.mean([p[2] for p in sky_clav])), float(np.mean([p[2] for p in sf_clav])))


def neck_squash(pts: np.ndarray, params) -> np.ndarray:
    if params is None or not len(pts):
        return pts
    r, base, axis = params
    rho = np.linalg.norm(pts[:, :2] - axis, axis=1)
    w = np.clip((NECK_RADIUS[1] - rho) / (NECK_RADIUS[1] - NECK_RADIUS[0]), 0.0, 1.0)
    above = pts[:, 2] > base
    out = pts.copy()
    out[:, 2] = np.where(above, pts[:, 2] + w * (base + r * (pts[:, 2] - base) - pts[:, 2]), pts[:, 2])
    return out


CHIN_REACH = 0.08     # m: gear with the Skyrim head this close straight above it keeps that clearance under the head


def gap_above(pts: np.ndarray, mesh_pts: np.ndarray, mesh_tris, chunk: int = 256) -> np.ndarray:
    """Per point, the distance straight up (+z) to the mesh (inf: no triangle above it)."""
    pts = np.asarray(pts, float)
    out = np.full(len(pts), np.inf)
    t = np.asarray(mesh_tris, int).reshape(-1, 3)
    if not len(pts) or not len(t):
        return out
    a, b, c = (np.asarray(mesh_pts, float)[t[:, k]] for k in range(3))
    v0, v1 = (b - a)[:, :2], (c - a)[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-12
    a, b, c, v0, v1, den = a[ok], b[ok], c[ok], v0[ok], v1[ok], den[ok]
    for i in range(0, len(pts), chunk):
        p = pts[i:i + chunk]
        q = p[:, None, :2] - a[None, :, :2]
        u = (q[..., 0] * v1[:, 1] - v1[:, 0] * q[..., 1]) / den
        v = (v0[:, 0] * q[..., 1] - q[..., 0] * v0[:, 1]) / den
        inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        z = a[None, :, 2] + u * (b[None, :, 2] - a[None, :, 2]) + v * (c[None, :, 2] - a[None, :, 2])
        d = np.where(inside & (z > p[:, None, 2]), z - p[:, None, 2], np.inf)
        out[i:i + chunk] = d.min(1)
    return out


def chin_clearance(sky_pts: np.ndarray, pts: np.ndarray, tris, sky_head, sf_head, scale: float = 1.0,
                   reach: float = CHIN_REACH):
    """Gear lowered so the gap straight up to the Starfield head is at least its gap to the Skyrim head in Skyrim
    (times scale) (2026-11-07, Ralof: the cowl's front stood up to the chin, a turtleneck where Skyrim's folds below
    it; the clavicle-to-head ratio is 1.0, so the neck squash does nothing). sky_head / sf_head: (points, triangles)
    in the same space as sky_pts / pts. Neighbours follow (smoothed), never less than each vertex's own need.
    Returns (points, vertices lowered, largest drop in m)."""
    g_sky = gap_above(sky_pts, *sky_head) * scale
    near = g_sky < reach
    if not near.any():
        return pts, 0, 0.0
    g_sf = gap_above(pts, *sf_head)
    ok = near & np.isfinite(g_sf)
    need = np.zeros(len(pts))
    need[ok] = np.maximum(0.0, g_sky[ok] - g_sf[ok])
    if not (need > 0).any():
        return pts, 0, 0.0
    raw = np.zeros_like(pts)
    raw[:, 2] = -need
    soft = smooth_moves(pts, pts + raw, tris, rounds=4) - pts
    d = np.minimum(raw, soft)
    return pts + d, int((need > 0).sum()), float(need.max())


WRAP_REACH = (0.025, 0.045)   # m: Skyrim gap to the neck fully kept inside the first, not at all past the second
WRAP_MIN = 0.004              # m: closest the wrapped collar comes to the neck


def ray_hits(origins: np.ndarray, dirs: np.ndarray, mesh_pts: np.ndarray, mesh_tris, chunk: int = 32) -> np.ndarray:
    """Per ray, the distance to its first hit on the mesh (either side), inf if none (Moller-Trumbore)."""
    o, dv = np.asarray(origins, float), np.asarray(dirs, float)
    out = np.full(len(o), np.inf)
    t = np.asarray(mesh_tris, int).reshape(-1, 3)
    if not len(o) or not len(t):
        return out
    mp = np.asarray(mesh_pts, float)
    a = mp[t[:, 0]]
    e1, e2 = mp[t[:, 1]] - a, mp[t[:, 2]] - a
    for i in range(0, len(o), chunk):
        oo, dd = o[i:i + chunk, None, :], dv[i:i + chunk, None, :]
        p = np.cross(dd, e2[None])
        det = np.einsum("ijk,jk->ij", p, e1)
        good = np.abs(det) > 1e-12
        inv = np.where(good, 1.0 / np.where(good, det, 1.0), 0.0)
        s = oo - a[None]
        u = np.einsum("ijk,ijk->ij", s, p) * inv
        q = np.cross(s, e1[None])
        v = np.einsum("ijk,ijk->ij", np.broadcast_to(dd, q.shape), q) * inv
        tt = np.einsum("ijk,jk->ij", q, e2) * inv
        hit = good & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (tt > 1e-6)   # edges count
        out[i:i + chunk] = np.where(hit, tt, np.inf).min(1)
    return out


def neck_wrap(sky_pts: np.ndarray, pts: np.ndarray, tris, sky_surface, sf_surface, sky_axis, sf_axis,
              sky_base: float, sf_base: float, scale: float = 1.0, reach=WRAP_REACH, necks=None):
    """Collar wrapped round the Starfield neck as it wraps Skyrim's (2026-11-07, Ralof: the cowl stood off the back
    and sides of the neck, not rounding it). Above the clavicles, each gear vertex's horizontal distance out from the
    neck surface (a ray from the neck axis at its height, through it) is measured in Skyrim; where that gap is small
    (reach), the vertex is moved in or out horizontally to the same gap (times scale, at least WRAP_MIN) over the
    Starfield neck / head. surfaces: (points, triangles); axes: neck joint x, y. Returns (points, moved, largest move
    in m)."""
    sky_pts, pts = np.asarray(sky_pts, float), np.asarray(pts, float)
    sel = np.nonzero((sky_pts[:, 2] > sky_base) & (pts[:, 2] > sf_base))[0]
    if not len(sel):
        return pts, 0, 0.0

    def radial(p, axis, surface):
        d = p[:, :2] - np.asarray(axis, float)[:2]
        r = np.linalg.norm(d, axis=1)
        u = d / np.maximum(r, 1e-9)[:, None]
        dirs = np.column_stack([u, np.zeros(len(u))])
        orig = np.column_stack([np.broadcast_to(np.asarray(axis, float)[:2], (len(p), 2)), p[:, 2]])
        sp, st = np.asarray(surface[0], float), np.asarray(surface[1], int).reshape(-1, 3)
        tz = sp[st][:, :, 2]                             # only triangles spanning the rays' heights
        st = st[(tz.max(1) >= p[:, 2].min() - 0.01) & (tz.min(1) <= p[:, 2].max() + 0.01)]
        return r, ray_hits(orig, dirs, sp, st), dirs
    r_sky, n_sky, _d = radial(sky_pts[sel], sky_axis, sky_surface)
    r_sf, n_sf, dirs = radial(pts[sel], sf_axis, sf_surface)
    gap = (r_sky - n_sky) * scale
    ok = np.isfinite(n_sky) & np.isfinite(n_sf) & (gap < reach[1]) & (gap >= 0.0)   # inside: bury's
    if necks is not None:
        # only where both rays meet the neck itself, not the shoulders (2026-11-07, measured on the owner's Farengar
        # textured debug meshes: at the back the Skyrim ray met the shoulders, Starfield's (whose shoulders lie lower
        # under the head) the thinner neck, and the beige trim was pulled 2-5 cm in and up round the neck)
        _r1, h_sky, _x = radial(sky_pts[sel], sky_axis, necks[0])
        _r2, h_sf, _y = radial(pts[sel], sf_axis, necks[1])
        with np.errstate(invalid="ignore"):            # rays that miss: inf - inf, masked out by ok
            ok &= np.isfinite(h_sky) & np.isfinite(h_sf) & (np.abs(np.where(np.isfinite(h_sky), h_sky - n_sky, 1.0))
                                                             < 0.002) \
                & (np.abs(np.where(np.isfinite(h_sf), h_sf - n_sf, 1.0)) < 0.002)
    w = np.where(ok, np.clip((reach[1] - np.where(ok, gap, 0.0)) / (reach[1] - reach[0]), 0.0, 1.0), 0.0)
    target = n_sf + np.maximum(np.where(ok, gap, 0.0), WRAP_MIN)
    step = np.where(ok, (target - r_sf) * w, 0.0)
    move = np.zeros_like(pts)
    move[sel] = dirs * step[:, None]
    if not (np.abs(step) > 1e-4).any():
        return pts, 0, 0.0
    out = smooth_moves(pts, pts + move, tris, rounds=2)
    return out, int((np.abs(step) > 1e-4).sum()), float(np.abs(step).max())


def neck_inside(sky_pts: np.ndarray, pts: np.ndarray, tris, sky_surface, sf_surface, sky_axis, sf_axis,
                sky_base: float, sf_base: float, scale: float = 1.0, depth: float = 0.003):
    """Gear that lies inside Skyrim's neck, measured horizontally from the neck axis (a ray through it, as
    neck_wrap), put as far inside Starfield's neck (2026-11-07, measured on the owner's Farengar debug meshes: the
    robe's top closes across inside Skyrim's neck at shoulder height, so its neckline is low and the neck shows;
    push-out stood those parts up round Starfield's thinner neck as a band collar; bury, which measures depth to the
    nearest surface, missed them where the nearest surface is the body's open top). Returns (points, moved mask)."""
    sky_pts, pts = np.asarray(sky_pts, float), np.asarray(pts, float)
    mask = np.zeros(len(pts), bool)
    sel = np.nonzero((sky_pts[:, 2] > sky_base) & (pts[:, 2] > sf_base))[0]
    if not len(sel):
        return pts, mask

    def radial(p, axis, surface):
        d = p[:, :2] - np.asarray(axis, float)[:2]
        r = np.linalg.norm(d, axis=1)
        u = d / np.maximum(r, 1e-9)[:, None]
        dirs = np.column_stack([u, np.zeros(len(u))])
        orig = np.column_stack([np.broadcast_to(np.asarray(axis, float)[:2], (len(p), 2)), p[:, 2]])
        sp, st = np.asarray(surface[0], float), np.asarray(surface[1], int).reshape(-1, 3)
        tz = sp[st][:, :, 2]
        st = st[(tz.max(1) >= p[:, 2].min() - 0.01) & (tz.min(1) <= p[:, 2].max() + 0.01)]
        return r, ray_hits(orig, dirs, sp, st), dirs
    r_sky, n_sky, _d = radial(sky_pts[sel], sky_axis, sky_surface)
    r_sf, n_sf, dirs = radial(pts[sel], sf_axis, sf_surface)
    gap = (r_sky - n_sky) * scale
    ok = np.isfinite(n_sky) & np.isfinite(n_sf) & (gap < -depth)
    if not ok.any():
        return pts, mask
    target = np.maximum(n_sf + gap, 0.3 * n_sf)
    step = np.where(ok, np.minimum(target - r_sf, 0.0), 0.0)        # only inwards
    out = pts.copy()
    out[sel] += dirs * step[:, None]
    mask[sel[ok]] = True
    soft = smooth_moves(pts, out, tris, rounds=2)
    soft[mask] = out[mask]
    return soft, mask


BURY = 0.003     # m: gear deeper than this inside Skyrim's neck / head stays inside Starfield's


def bury(pts: np.ndarray, sky_gap: np.ndarray, mask: np.ndarray, tris, sf_pts: np.ndarray, sf_tris, sf_nrm: np.ndarray,
         gap: float = GAP, scale: float = 1.0):
    """Gear hidden inside the Skyrim neck / head kept inside Starfield's at the same depth (2026-11-07, verified on
    the owner's fit debug meshes: the Stormcloak cowl's top rim lies 2-3 cm from the neck's axis, up to 48 mm inside
    Skyrim's neck, so only its lower part shows: a half turtleneck; push-out had lifted the whole rim out round the
    neck, a full one). mask: the vertices to bury; sky_gap: their signed gaps in Skyrim (negative inside). Moved only
    inwards; neighbours follow (smoothed), the rest is pushed back out. Returns (points, buried count)."""
    b = np.nonzero(mask)[0]
    t = np.asarray(sf_tris, int).reshape(-1, 3)
    _cp, depth, _dist, nrm = closest_on_mesh(pts[b], sf_pts, t, sf_nrm, with_normals=True)
    step = np.minimum(0.0, sky_gap[b] * scale - depth)
    out = pts.copy()
    out[b] = pts[b] + nrm * step[:, None]
    soft = smooth_moves(pts, out, tris, rounds=2)
    soft[b] = out[b]
    rest = np.nonzero(~mask)[0]
    if len(rest):
        soft[rest], _n = push_out(soft[rest], sf_pts, sf_nrm, gap, tris=t)
    return soft, int((step < -1e-4).sum())


DRAPE_REACH = (0.06, 0.10)   # m above the shoulders: fully draped inside the first, not past the second
DRAPE_MAX = 0.10             # m: a longer move means the surfaces below do not correspond
DRAPE_UP = 0.3               # a surface counts as shoulder top when its normal's z is above this


def surface_below(pts: np.ndarray, mesh_pts: np.ndarray, mesh_tris, chunk: int = 128):
    """Per point, the first mesh surface straight below it: (height, the triangle normal's |z|); nan, 0 if none."""
    pts = np.asarray(pts, float)
    h, nz = np.full(len(pts), np.nan), np.zeros(len(pts))
    t = np.asarray(mesh_tris, int).reshape(-1, 3)
    if not len(pts) or not len(t):
        return h, nz
    a, b, c = (np.asarray(mesh_pts, float)[t[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    tz = np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    v0, v1 = (b - a)[:, :2], (c - a)[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-12
    a, b, c, v0, v1, den, tz = a[ok], b[ok], c[ok], v0[ok], v1[ok], den[ok], tz[ok]
    for i in range(0, len(pts), chunk):
        p = pts[i:i + chunk]
        q = p[:, None, :2] - a[None, :, :2]
        u = (q[..., 0] * v1[:, 1] - v1[:, 0] * q[..., 1]) / den
        v = (v0[:, 0] * q[..., 1] - q[..., 0] * v0[:, 1]) / den
        z = a[None, :, 2] + u * (b[None, :, 2] - a[None, :, 2]) + v * (c[None, :, 2] - a[None, :, 2])
        hit = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (z <= p[:, None, 2])
        zz = np.where(hit, z, -np.inf)
        j = zz.argmax(1)
        got = np.isfinite(zz[np.arange(len(p)), j])
        h[i:i + chunk] = np.where(got, zz[np.arange(len(p)), j], np.nan)
        nz[i:i + chunk] = np.where(got, tz[j], 0.0)
    return h, nz


def drape(sky_pts: np.ndarray, pts: np.ndarray, tris, sky_surface, sf_surface, sky_axis, sf_axis, sky_base: float,
          scale: float = 1.0, reach=DRAPE_REACH):
    """Gear lying on the shoulders round the neck placed on Starfield's shoulders as on Skyrim's (2026-11-07,
    measured on the owner's fit debug meshes: relative to the crown, Starfield's shoulders start 1.5-3 cm lower and
    narrower than Skyrim's; the cowl kept its height and was pulled in round the neck, a turtleneck, where Skyrim's
    lies out on the trapezius 4-6 cm further from the neck). For each gear vertex above the Skyrim clavicles with an
    upward-facing Skyrim body surface straight below it within reach: its direction and distance (times scale) from
    the neck axis and its height above that surface are kept over Starfield's (same direction and distance from its
    neck axis, height above its surface there). Blended out with height; smoothed. Returns (points, moved, largest
    move in m)."""
    sky_pts, pts = np.asarray(sky_pts, float), np.asarray(pts, float)
    sel = np.nonzero(sky_pts[:, 2] > sky_base)[0]
    if not len(sel):
        return pts, 0, 0.0
    sp = sky_pts[sel]
    h_sky, nz_sky = surface_below(sp, *sky_surface)
    above = (sp[:, 2] - h_sky) * scale
    d = (sp[:, :2] - np.asarray(sky_axis, float)[:2]) * scale
    xy = np.asarray(sf_axis, float)[:2] + d
    probe = np.column_stack([xy, np.maximum(pts[sel, 2], sp[:, 2]) + 0.05])
    h_sf, nz_sf = surface_below(probe, *sf_surface)
    ok = np.isfinite(h_sky) & np.isfinite(h_sf) & (nz_sky > DRAPE_UP) & (nz_sf > DRAPE_UP) & (above > -0.01)
    w = np.clip((reach[1] - above) / (reach[1] - reach[0]), 0.0, 1.0) * ok
    w *= np.clip((sp[:, 2] - sky_base) / 0.03, 0.0, 1.0)
    target = np.column_stack([xy, h_sf + np.where(ok, above, 0.0)])
    far = ~ok | (np.linalg.norm(np.where(ok[:, None], target, pts[sel]) - pts[sel], axis=1) > DRAPE_MAX)
    w = np.where(far, 0.0, w)            # another surface below (an arm), not the shoulder: left alone
    move = np.zeros_like(pts)
    move[sel] = (np.where(ok[:, None], target, pts[sel]) - pts[sel]) * w[:, None]
    if not (np.linalg.norm(move, axis=1) > 1e-4).any():
        return pts, 0, 0.0
    out = smooth_moves(pts, pts + move, tris, rounds=2)
    return out, int((np.linalg.norm(move, axis=1) > 1e-4).sum()), float(np.linalg.norm(move, axis=1).max())


RELAX_ROUNDS = 8      # rounds of smoothing of the fit's total moves (neighbour averaging over the mesh)
SHOULDER_RADII = (0.09, 0.11, 0.13)     # m from the neck axis where the shoulder heights are compared
SHOULDER_ANGLES = 24
SHOULDER_DROP_LIMITS = (-0.08, 0.03)    # m
SHOULDER_REACH = (0.16, 0.22)           # m from the neck axis: full drop inside the first, none past the second
SHOULDER_FADE = (-0.02, 0.02)           # m relative to the clavicles: no drop below the first, full above the second


def shoulder_drop_field(sky_pts: np.ndarray, sky_tris, sf_pts: np.ndarray, sf_tris, axis, top: float):
    """Per direction round the neck (SHOULDER_ANGLES, from +y towards +x), how much lower (negative) Starfield's
    shoulder top lies than the fitted Skyrim body's, compared straight below points SHOULDER_RADII from the neck
    axis (upward-facing surfaces only; median over the radii; missing directions filled from their neighbours;
    clamped; smoothed round). axis: the neck joint (x, y); top: a height above both shoulders. None if unmeasured."""
    a = np.arange(SHOULDER_ANGLES) * 2 * np.pi / SHOULDER_ANGLES
    d = np.zeros(SHOULDER_ANGLES)
    got = np.zeros(SHOULDER_ANGLES, bool)
    for k, t in enumerate(a):
        u = np.array([np.sin(t), np.cos(t)])
        probe = np.array([[axis[0] + r * u[0], axis[1] + r * u[1], top] for r in SHOULDER_RADII])
        h1, n1 = surface_below(probe, sky_pts, sky_tris)
        h2, n2 = surface_below(probe, sf_pts, sf_tris)
        ok = np.isfinite(h1) & np.isfinite(h2) & (n1 > DRAPE_UP) & (n2 > DRAPE_UP)
        if ok.any():
            d[k], got[k] = float(np.median(h2[ok] - h1[ok])), True
    if not got.any():
        return None
    idx = np.nonzero(got)[0]
    ext = np.concatenate([idx - SHOULDER_ANGLES, idx, idx + SHOULDER_ANGLES])
    d = np.interp(np.arange(SHOULDER_ANGLES), ext, np.tile(d[idx], 3))
    d = np.clip(d, *SHOULDER_DROP_LIMITS)
    return (np.roll(d, 1) + 2 * d + np.roll(d, -1)) / 4


def shoulder_drop(pts: np.ndarray, field, axis, clav_z: float) -> np.ndarray:
    """pts moved down (or up) by the field's value for their direction round the neck axis, near the neck (REACH)
    and above the clavicles (FADE) (2026-11-07, owner: the cowl sat up on the chest as a separate piece where
    Skyrim's lies low round the base of the neck and the neck shows; measured: Starfield's shoulders 3-5 cm lower
    than Skyrim's under the head)."""
    if field is None or not len(pts):
        return pts
    p = np.asarray(pts, float)
    dx, dy = p[:, 0] - axis[0], p[:, 1] - axis[1]
    t = np.mod(np.arctan2(dx, dy), 2 * np.pi) / (2 * np.pi) * SHOULDER_ANGLES
    i0 = np.floor(t).astype(int) % SHOULDER_ANGLES
    f = t - np.floor(t)
    dz = field[i0] * (1 - f) + field[(i0 + 1) % SHOULDER_ANGLES] * f
    r = np.hypot(dx, dy)
    w = np.clip((SHOULDER_REACH[1] - r) / (SHOULDER_REACH[1] - SHOULDER_REACH[0]), 0, 1)
    w *= np.clip((p[:, 2] - clav_z - SHOULDER_FADE[0]) / (SHOULDER_FADE[1] - SHOULDER_FADE[0]), 0, 1)
    out = p.copy()
    out[:, 2] += dz * w
    return out


HEAD_HUG = (0.01, 0.025)  # m from the head mesh: neck-skin weights inside the first, own weights past the second
SKIN_HUG = (0.006, 0.015)  # m from the body: skin weights inside the first, own weights (above the clavicles) past
OWN_WEIGHT_BLEND = 0.03   # m above the clavicles over which gear goes from the body's weights to its own
COLLAR_SECTORS = 8
NECKLINE_R = 0.085       # m from the neck axis: lowered collar this close may stay inside the body (the shoulders
#                          beyond are pushed back out, or skin showed through them)
COLLAR_RADIUS = 0.13     # m from the neck axis: gear counted as the collar
COLLAR_DEPTH = (-0.10, 0.0)   # m: clamp of the collar's height correction (never raised)
COLLAR_SPREAD = 0.03     # m: no direction's correction more than this below the median one


def with_normals(points, tris):
    """(points, triangles, outward vertex normals) of a mesh."""
    p, t = np.asarray(points, float), np.asarray(tris, int).reshape(-1, 3)
    n = _vertex_face_normals(p, t)
    return p, t, outward(p, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12))


def inside_mesh(pts: np.ndarray, mesh) -> np.ndarray:
    """Which points lie inside a closed-ish mesh (points, triangles, outward normals) (all False for None)."""
    pts = np.asarray(pts, float)
    if mesh is None or not len(pts):
        return np.zeros(len(pts), bool)
    _cp, depth, dist = closest_on_mesh(pts, *mesh)
    return (depth < 0) & (dist < 0.15)


def collar_height_field(sky_pts, sky_vis, sky_axis, sky_crown, pts, vis, sf_axis, sf_crown, scale: float = 1.0):
    """Per direction round the neck (SHOULDER_ANGLES), how far the collar's visible top edge must come down to sit
    as far below the crown as Skyrim's does (2026-11-07, measured on the owner's debug meshes, heads lined up at the
    crown: our visible collar top 5.8 cm too high at the front, 2-2.6 cm at the sides and back; Skyrim's lies at the
    base of the neck and the neck shows). The top edge: the 2nd percentile of 'below the crown' of the visible gear
    within COLLAR_RADIUS of each neck axis, per sector; sectors without gear filled from their neighbours.
    *_vis: visible (outside the body) masks. None if nothing to compare."""
    def tops(p, v, axis, crown, sc):
        p = np.asarray(p, float)
        d = p[:, :2] - np.asarray(axis, float)[:2]
        near = v & (np.hypot(d[:, 0], d[:, 1]) * sc < COLLAR_RADIUS)
        sec = (np.mod(np.arctan2(d[:, 0], d[:, 1]), 2 * np.pi) / (2 * np.pi) * COLLAR_SECTORS).astype(int)
        below = (crown - p[:, 2]) * sc
        out = np.full(COLLAR_SECTORS, np.nan)
        for k in range(COLLAR_SECTORS):
            m = near & (sec == k)
            if m.sum() >= 3:
                out[k] = np.percentile(below[m], 2)
        return out
    a = tops(sky_pts, np.asarray(sky_vis, bool), sky_axis, sky_crown, scale)
    b = tops(pts, np.asarray(vis, bool), sf_axis, sf_crown, 1.0)
    d = b - a                      # ours closer to the crown -> negative: come down
    ok = np.isfinite(d)
    if not ok.any():
        return None
    idx = np.nonzero(ok)[0]
    ext = np.concatenate([idx - COLLAR_SECTORS, idx, idx + COLLAR_SECTORS])
    centres = (np.arange(SHOULDER_ANGLES) + 0.5) / SHOULDER_ANGLES * COLLAR_SECTORS - 0.5
    f = np.interp(centres, ext, np.tile(d[idx], 3))
    f = np.clip(f, *COLLAR_DEPTH)
    # no single direction far below the rest (2026-11-08, owner: skin through the iron cuirass's shoulder; one
    # sector's correction hit the 10 cm clamp and dragged the shoulder piece into the body)
    f = np.maximum(f, np.median(f) - COLLAR_SPREAD)
    return (np.roll(f, 1) + 2 * f + np.roll(f, -1)) / 4


def edge_stretch(sky_pts: np.ndarray, pts: np.ndarray, tris, scale: float = 1.0, mask=None) -> np.ndarray:
    """Per edge (of triangles with every vertex in mask, if given): its length now / its Skyrim length times scale.
    Above 1 the texture is stretched there (2026-11-07, owner: Farengar's beige collar trim came out thick)."""
    t = np.asarray(tris, int).reshape(-1, 3)
    if mask is not None:
        t = t[np.asarray(mask, bool)[t].all(1)]
    if not len(t):
        return np.zeros(0)
    e = np.unique(np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1), axis=0)
    a = np.linalg.norm(np.asarray(sky_pts, float)[e[:, 0]] - np.asarray(sky_pts, float)[e[:, 1]], axis=1) * scale
    b = np.linalg.norm(np.asarray(pts, float)[e[:, 0]] - np.asarray(pts, float)[e[:, 1]], axis=1)
    ok = a > 1e-6
    return b[ok] / a[ok]


TRANSPLANT_R = (0.09, 0.13)   # m from the neck opening's centre: the collar copied whole inside, fitted beyond
#                               (2026-11-07: with (0.11, 0.17) the copy reached the shoulder tops and they showed
#                               through at every weight)


def neck_rim_centre(points: np.ndarray, tris, window: float = 0.18, half_width: float = 0.12):
    """Centre of a body mesh's neck opening: the open-edge vertices within half_width of x = 0 and window below the
    highest of them. None if the mesh has no such edge."""
    t = np.asarray(tris, int).reshape(-1, 3)
    p = np.asarray(points, float)
    if not len(t):
        return None
    e = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    u, n = np.unique(e, axis=0, return_counts=True)
    b = np.unique(u[n == 1])
    q = p[b]
    q = q[np.abs(q[:, 0]) < half_width]
    if not len(q):
        return None
    q = q[q[:, 2] > q[:, 2].max() - window]
    return q.mean(0)


def collar_transplant(sky_pts: np.ndarray, pts: np.ndarray, anchor, scale: float = 1.0, r=TRANSPLANT_R):
    """Gear round the neck opening copied whole from Skyrim, placed by the centres of the two bodies' neck openings
    (2026-11-07, owner with textured comparisons of Farengar's robe: the beige trim did not go round the neck flat and
    wide as in Skyrim; each surface step moved single vertices and the band came out stretched and tight; checked
    offline on his debug meshes: the copied collar matches Skyrim's ring). Full inside r[0] of the opening (Skyrim
    distance, scaled), blended to the fitted shape by r[1]. Returns (points, weights)."""
    sky_c, sf_c = (np.asarray(a, float) for a in anchor)
    rel = (np.asarray(sky_pts, float) - sky_c) * scale
    w = np.clip((r[1] - np.linalg.norm(rel, axis=1)) / (r[1] - r[0]), 0.0, 1.0)
    target = sf_c + rel
    pts = np.asarray(pts, float)
    return pts + (target - pts) * w[:, None], w


FACE_GAP = 0.003    # m: every face's centre at least this far outside the body
FACE_DEEP = 0.01    # m: a face centre deeper than this is not a dip between outside corners (left alone)


def push_faces_out(pts: np.ndarray, tris, body_pts: np.ndarray, body_tris, body_nrm: np.ndarray,
                   gap: float = FACE_GAP, rounds: int = 3) -> Tuple[np.ndarray, int]:
    """Faces whose centre dips under the body (all three corners outside it) lifted until the centre is gap out
    (2026-11-07, verified on the owner's Farengar debug meshes: on the shoulder tops the robe's corners were 4 mm out
    but face centres down to 1.2 mm inside the body; the whole-body skin piece showed through as skin diamonds).
    Only faces whose corners are all outside are touched (the neckline and hidden parts stay as they are)."""
    p = np.asarray(pts, float).copy()
    t = np.asarray(tris, int).reshape(-1, 3)
    bt = np.asarray(body_tris, int).reshape(-1, 3)
    moved = np.zeros(len(p), bool)
    if not len(t):
        return p, 0
    _c, vdep, _d = closest_on_mesh(p, body_pts, bt, body_nrm)
    out_face = (vdep[t] > 0).all(1)
    for _ in range(rounds):
        c = p[t].mean(1)
        _cp, dep, _dist, nrm = closest_on_mesh(c, body_pts, bt, body_nrm, with_normals=True)
        need = np.where(out_face & (dep < gap) & (dep > -FACE_DEEP), np.minimum(gap - dep, 0.006), 0.0)  # deeper: no dip
        if not (need > 1e-5).any():
            break
        lift = np.zeros_like(p)
        amt = np.zeros(len(p))
        for k in range(3):
            v = t[:, k]
            bigger = need > amt[v]
            np.maximum.at(amt, v, need)
            lift[v[bigger]] = nrm[bigger]
        sel = amt > 1e-5
        p[sel] += lift[sel] * amt[sel, None]
        moved |= sel
    return p, int(moved.sum())


DETAIL_ROUNDS = 25     # smoothing rounds splitting placement (fit) from detail (Skyrim)
FINAL_ROUNDS = 12      # neighbour-averaging rounds of the final relax


def final_relax(sky_pts: np.ndarray, pts: np.ndarray, tris, body_pts: np.ndarray, body_tris, body_nrm: np.ndarray,
                outside: np.ndarray, rounds: int = FINAL_ROUNDS, gap: float = GAP) -> np.ndarray:
    """The fit's change from the Skyrim shape (pts - sky_pts) smoothed over the mesh, then the parts that should be
    outside the body pushed out with the push spread to their neighbours (2026-11-07, owner comparing Saadia's dress
    with Skyrim's: the halter strap and the bust line came out jagged where Skyrim's curve smoothly; each step moved
    single vertices). The Skyrim shape's own detail is kept, only the change is smoothed. outside: vertices to keep
    outside the body (the others, e.g. tucked into the neck, are left where the smoothing puts them)."""
    sky = np.asarray(sky_pts, float)
    p = np.asarray(pts, float)
    t = np.asarray(tris, int).reshape(-1, 3)
    if not len(t):
        return p
    bt = np.asarray(body_tris, int).reshape(-1, 3)
    out = smooth_moves(sky, p, t, rounds=rounds)
    outside = np.asarray(outside, bool)
    pad, deg = _neighbour_table(len(out), t)
    rows_ = np.arange(len(out))
    for _ in range(4):
        pushed, n = push_out(out, body_pts, body_nrm, gap, tris=bt)
        lift = np.where(outside[:, None], pushed - out, 0.0)
        if not (np.linalg.norm(lift, axis=1) > 1e-5).any():
            break
        mag = np.linalg.norm(lift, axis=1)
        spread = lift.copy()
        for _r in range(2):                       # neighbours of a lifted vertex rise with it (a soft bump)
            # each vertex takes 0.6 of its largest neighbour's lift when that is longer than its own: all vertices
            # at once, the same norms and first-largest choice as the per-vertex loop (2026-11-30; equivalence test)
            nrm_ = np.vstack([np.linalg.norm(spread, axis=1)[:, None], [[0.0]]])[:, 0]
            j = pad[rows_, np.argmax(nrm_[pad], axis=1)]
            own = np.sqrt(np.matmul(spread[:, None, :], spread[:, :, None])[:, 0, 0])
            up = (deg > 0) & (nrm_[j] * 0.6 > own)
            spread = np.where(up[:, None], np.vstack([spread, np.zeros((1, 3))])[j] * 0.6, spread)
        spread = np.where((mag > 1e-5)[:, None], lift, spread)
        out = out + spread
    pushed, _n = push_out(out, body_pts, body_nrm, gap, tris=bt)
    return np.where(outside[:, None], pushed, out)


BUST_FRONT = 0.5      # body normal's forward (+y) share above which a point counts as the front of the chest
BUST_Z = (0.04, 0.30)  # m below Starfield's clavicles: the bust band for round_bust
# 2026-11-19: tried 12 mm over (3, 9) cm for the skin through Hilde's / Gerdur's shoulders, then back to these: the
# cause was the dresses' binds (skeleton_binds body_binds), not the gap.
STRAP_GAP = 0.008     # m: visible gear round the neck and shoulders stays this far off the skin
STRAP_NECK = (0.085, 0.105)  # m from the neck's axis: no strap lift inside the first, full past the second
STRAP_RAMP = (0.02, 0.06)  # m below Skyrim's clavicles: STRAP_GAP above the first, GAP below the second


def strap_target(below: np.ndarray, gap: float = GAP, strap_gap: float = STRAP_GAP):
    """(target gap per point, in the band) for gear `below` metres under Skyrim's clavicles (negative = above):
    strap_gap down to STRAP_RAMP[0], fading to gap by STRAP_RAMP[1], where the band ends."""
    below = np.asarray(below, float)
    ramp = np.clip((below - STRAP_RAMP[0]) / (STRAP_RAMP[1] - STRAP_RAMP[0]), 0.0, 1.0)
    return strap_gap + (gap - strap_gap) * ramp, below < STRAP_RAMP[1]


def lift_to(pts: np.ndarray, target: np.ndarray, mask: np.ndarray, body_pts: np.ndarray, body_tris,
            body_nrm: np.ndarray) -> Tuple[np.ndarray, int]:
    """Masked points closer to the body than their target gap (per point) moved out to it along the body's normal;
    outward only, points inside the body left alone."""
    p = np.asarray(pts, float).copy()
    h = np.nonzero(np.asarray(mask, bool))[0]
    if not len(h):
        return p, 0
    _c, dep, dist, nrm = closest_on_mesh(p[h], body_pts, np.asarray(body_tris, int).reshape(-1, 3), body_nrm,
                                         with_normals=True)
    need = np.where((dep >= 0) & (dist < 0.05), np.maximum(np.asarray(target, float)[h] - dep, 0.0), 0.0)
    p[h] += nrm * need[:, None]
    return p, int((need > 1e-4).sum())


POSE_ROUNDS = 40      # rounds of smoothing the move from Skyrim's skeleton onto Starfield's (0: off)


def skin_through(pts: np.ndarray, tris, mask: np.ndarray, body_pts: np.ndarray, body_nrm: np.ndarray,
                 gap: float = GAP, rounds: int = 6, reach: float = 0.03) -> Tuple[np.ndarray, int]:
    """Body points that come out through the gear (or lie within gap under it) push the nearest masked gear vertices
    out along the body's normal, the push spread to their neighbours (2026-11-08, verified on the owner's iron and
    Stormcloak boots: no boot vertex inside the foot, yet the toe tip stood up to 2 cm out through the sole between
    them; push-out only moves gear vertices that are inside the body). Returns (points, vertices moved)."""
    p = np.asarray(pts, float).copy()
    t = np.asarray(tris, int).reshape(-1, 3)
    m = np.asarray(mask, bool)
    if not m.any() or not len(t):
        return p, 0
    bp, bn = np.asarray(body_pts, float), np.asarray(body_nrm, float)
    lo, hi = p[m].min(0) - reach, p[m].max(0) + reach
    sel = np.nonzero(((bp >= lo) & (bp <= hi)).all(1))[0]
    if not len(sel):
        return p, 0
    start = p.copy()
    st, canon = seam_tris(p, t)
    e = np.unique(np.sort(np.concatenate([st[:, [0, 1]], st[:, [1, 2]], st[:, [2, 0]]]), 1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(p)).astype(float)
    idx_m = np.nonzero(m)[0]
    for _ in range(rounds):
        gp, gt, gn = with_normals(p, t)
        cp_, d, dist, gnn = closest_on_mesh(bp[sel], gp, gt, gn, with_normals=True)
        bad = (d > -gap) & (dist < reach)
        if not bad.any():
            break
        # the gear moves along its own outward normal there (not the body's: at the sole that points down)
        push = np.zeros_like(p)
        for q, n_, amt in zip(cp_[bad], gnn[bad], np.minimum(d[bad] + gap, 0.006)):
            j = idx_m[np.argsort(np.linalg.norm(p[idx_m] - q, axis=1))[:4]]
            for v in j:
                if amt > np.dot(push[v], n_):
                    push[v] = n_ * amt
        peak = np.linalg.norm(push, axis=1)
        for _r in range(3):                     # spread smoothly, the pushed vertices keep their push
            acc = push.copy()
            np.add.at(acc, e[:, 0], push[e[:, 1]])
            np.add.at(acc, e[:, 1], push[e[:, 0]])
            sm = acc / (1 + deg)[:, None]
            push = np.where((peak > 0)[:, None], push, sm * m[:, None])
        p = p + with_seams(push, canon)
    return p, int((np.linalg.norm(p - start, axis=1) > 1e-4).sum())


RING_BAND = 0.05      # m from an armhole's rim over which its Skyrim shape is restored (fading out)


def ring_restore(base: np.ndarray, pts: np.ndarray, tris, centres, band: float = RING_BAND,
                 reach: float = 0.14, arm=None) -> Tuple[np.ndarray, int]:
    """Openings of the gear near the given centres (the shoulder joints) given back their posed Skyrim shape: the
    open-edge loop's posed points (base) fitted onto where the fit put it by a similarity transform (Procrustes),
    applied to the loop and, fading out over band, to the gear round it (2026-11-08, owner: the iron cuirass's
    armhole pinched into a teardrop with a notch at the armpit, his drawing showed the round path it should take;
    the per-point steps pull the rim into the armpit crease). arm: per-vertex arm share; loops mostly on the arm
    (sleeve edges) are left. Returns (points, vertices moved)."""
    b = np.asarray(base, float)
    p = np.asarray(pts, float).copy()
    t = np.asarray(tris, int).reshape(-1, 3)
    st, canon = seam_tris(b, t, join=False)
    cnt: Dict[Tuple[int, int], int] = {}
    for x, y, z in st:
        for e in ((x, y), (y, z), (z, x)):
            k = (min(e), max(e))
            cnt[k] = cnt.get(k, 0) + 1
    adj: Dict[int, List[int]] = {}
    for (x, y), n in cnt.items():
        if n == 1:
            adj.setdefault(x, []).append(y)
            adj.setdefault(y, []).append(x)
    seen, loops = set(), []
    for v0 in adj:
        if v0 in seen:
            continue
        comp, stack = [], [v0]
        seen.add(v0)
        while stack:
            v = stack.pop()
            comp.append(v)
            for u in adj[v]:
                if u not in seen:
                    seen.add(u)
                    stack.append(u)
        loops.append(np.array(comp))
    par = np.arange(len(b))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for x, y, z in st:                         # connected parts (union-find)
        for u, v in ((x, y), (y, z)):
            ru, rv = find(u), find(v)
            if ru != rv:
                par[ru] = rv
    comp_ = np.array([find(i) for i in range(len(b))])[canon]
    moved = np.zeros(len(p), bool)
    for c in centres:
        c = np.asarray(c, float)
        best = None
        for L in loops:
            if len(L) < 8:
                continue
            if arm is not None and float(np.mean(np.asarray(arm)[L])) > 0.5:
                continue                       # a sleeve's edge, not the body armour's armhole
            other = comp_ != comp_[L[0]]
            if other.any():
                dd_ = np.sqrt(((b[L][:, None, :] - b[other][None]) ** 2).sum(-1)).min(1)
                if (dd_ < 0.015).mean() > 0.3:
                    continue                   # a sleeve (another part) is attached along it, as on Ralof's tunic
            d = float(np.linalg.norm(p[L] - c, axis=1).mean())     # the loop round the joint, closest all round
            if d < reach and (best is None or d < best[0]):
                best = (d, L)
        if best is None:
            continue
        L = best[1]
        A, B = b[L], p[L]
        ca, cb = A.mean(0), B.mean(0)
        A0, B0 = A - ca, B - cb
        U, S_, Vt = np.linalg.svd(A0.T @ B0)
        dd = np.sign(np.linalg.det(U @ Vt))
        D = np.diag([1.0, 1.0, dd])
        R = (U @ D @ Vt).T
        sc = float((S_ * np.diag(D)).sum() / max((A0 ** 2).sum(), 1e-12))
        target = (b - ca) @ R.T * sc + cb
        dist = np.sqrt(((b[:, None, :] - A[None]) ** 2).sum(-1).min(1)) if len(b) < 20000 else None
        if dist is None:
            continue
        w = np.clip(1 - dist / band, 0.0, 1.0) ** 2
        w = with_seams(w, canon)
        p = p + (target - p) * w[:, None]
        moved |= w > 0
    return p, int(moved.sum())


END_BONES = ("foot", "toe", "hand", "finger", "thumb")   # feet and hands: pinned in smooth_pose


def end_share(bones, weights) -> np.ndarray:
    """Per vertex, the share of its weights (bone index, w) on foot / toe / hand / finger bones."""
    end = {i for i, b in enumerate(bones) if any(k in str(b).lower() for k in END_BONES)}
    out = np.zeros(len(weights))
    for v, vw in enumerate(weights):
        tot = sum(x for _b, x in vw)
        out[v] = sum(x for b, x in vw if b in end) / tot if tot > 0 else 0.0
    return out


def smooth_pose(rest: np.ndarray, posed: np.ndarray, tris, rounds: int = POSE_ROUNDS,
                pin: np.ndarray = None) -> np.ndarray:
    """The move each vertex made from Skyrim's skeleton onto Starfield's (posed - rest) smoothed over the mesh, UV
    seams joined (2026-11-08, verified on Saadia's debug meshes, step 0: the outfit only posed on Starfield's skeleton,
    before any fitting, already had the jagged top trim, the bumpy bust and the dented sleeve tops the owner pointed
    at; neighbouring vertices with different bone weights moved up to 2 cm apart because the two skeletons' bones
    differ. Smoothed, the trim came out one curve as in Skyrim). The skeletons' difference is smooth; the weights'
    mix is what added the dents."""
    if not rounds:
        return np.asarray(posed, float)
    rest = np.asarray(rest, float)
    t = np.asarray(tris, int).reshape(-1, 3)
    if not len(t):
        return np.asarray(posed, float)
    st, canon = seam_tris(rest, t)
    e = np.unique(np.sort(np.concatenate([st[:, [0, 1]], st[:, [1, 2]], st[:, [2, 0]]]), 1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(rest)).astype(float)
    d0 = with_seams(np.asarray(posed, float) - rest, canon)
    d = d0.copy()
    pn = None if pin is None else with_seams(np.asarray(pin, bool), canon)
    for _ in range(rounds):
        acc = d.copy()
        np.add.at(acc, e[:, 0], d[e[:, 1]])
        np.add.at(acc, e[:, 1], d[e[:, 0]])
        d = acc / (1 + deg)[:, None]
        if pn is not None:
            d[pn] = d0[pn]
    return rest + with_seams(d, canon)


CONFORM_SIGMA = 0.04   # m: width of the smooth field of body offsets (conform)
CONFORM_ROUNDS = 15    # push-and-smooth rounds clearing the body (conform)


def conform_field(body_pts: np.ndarray, body_nrm: np.ndarray, off: np.ndarray, pts: np.ndarray,
                  sigma: float = CONFORM_SIGMA, chunk: int = 512) -> np.ndarray:
    """The body's change (Skyrim body point -> Starfield body) as one smooth field at the gear's points: a Gaussian
    (sigma) average over the body points the gear point lies outside of (facing weight), so arms take the arm's change
    and the chest the chest's (2026-11-08, conform: the whole outfit bent at once, Skyrim's folds and edges kept)."""
    bp, bn, of = np.asarray(body_pts, float), np.asarray(body_nrm, float), np.asarray(off, float)
    p = np.asarray(pts, float)
    out = np.zeros_like(p)
    if not len(bp):
        return out
    for c in range(0, len(p), chunk):
        q = p[c:c + chunk]
        d = q[:, None, :] - bp[None]
        r = np.linalg.norm(d, axis=2)
        face = np.sqrt(np.clip((d * bn[None]).sum(2) / np.maximum(r, 1e-9), 0.0, 1.0))
        w = np.exp(-(r / sigma) ** 2) * face
        w[r > 3 * sigma] = 0.0
        sw = w.sum(1, keepdims=True)
        out[c:c + chunk] = np.where(sw > 1e-9, (w @ of) / np.maximum(sw, 1e-12), 0.0)
    return out


def conform_push(pts: np.ndarray, tris, mask: np.ndarray, body_pts: np.ndarray, body_tris, body_nrm: np.ndarray,
                 gap: float = GAP, rounds: int = CONFORM_ROUNDS, sky_pts=None) -> Tuple[np.ndarray, int]:
    """Masked points closer to the body than gap pushed out, the push smoothed over the mesh each round (UV seams
    joined) so the cloth rises round a bump instead of single vertices jumping; a last direct push to FACE_GAP for
    what is left. Returns (points, vertices moved)."""
    p = np.asarray(pts, float)
    t = np.asarray(tris, int).reshape(-1, 3)
    bt = np.asarray(body_tris, int).reshape(-1, 3)
    st, canon = seam_tris(np.asarray(sky_pts if sky_pts is not None else p, float), t)
    e = np.unique(np.sort(np.concatenate([st[:, [0, 1]], st[:, [1, 2]], st[:, [2, 0]]]), 1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(p)).astype(float)
    m = np.asarray(mask, bool)
    push = np.zeros_like(p)
    for _ in range(rounds):
        _c, dep, dist, nrm = closest_on_mesh(p + push, body_pts, bt, body_nrm, with_normals=True)
        need = np.where(m & (dist < 0.08) & (dep > -0.06), np.maximum(gap - dep, 0.0), 0.0)
        if need.max() < 5e-4:
            break
        push = push + nrm * need[:, None]
        for _r in range(4):
            acc = push.copy()
            np.add.at(acc, e[:, 0], push[e[:, 1]])
            np.add.at(acc, e[:, 1], push[e[:, 0]])
            push = acc / (1 + deg)[:, None]
        push = with_seams(push, canon)
    out = p + push
    _c, dep, dist, nrm = closest_on_mesh(out, body_pts, bt, body_nrm, with_normals=True)
    need = np.where(m & (dist < 0.08) & (dep > -0.06), np.maximum(FACE_GAP - dep, 0.0), 0.0)
    out = out + nrm * need[:, None]
    return out, int((np.linalg.norm(out - p, axis=1) > 1e-4).sum())


ARM_GAP = 0.008       # m: gear round the top of the upper arm (by the armpit) stays this far off the skin
ARM_TOP = (0.35, 0.6)  # share of the way shoulder -> elbow: ARM_GAP above the first, GAP past the second


def w_arm_share(bones, weights, sf_world, follows) -> np.ndarray:
    """Per vertex, the share of its (Skyrim) weights on arm bones, by the Starfield names they map to."""
    return np.array([arm_share(vw) for vw in sf_weights(bones, weights, set(sf_world), follows)])


def arm_top_gap(pts: np.ndarray, share: np.ndarray, sf_world, gap: float = GAP) -> Tuple[np.ndarray, np.ndarray]:
    """(target gap per vertex, mask): gear mostly on arm bones (share > 0.5) near the top of the upper arm, from the
    shoulder joint to ARM_TOP of the way to the elbow, gets ARM_GAP, fading to gap."""
    p = np.asarray(pts, float)
    target = np.full(len(p), gap)
    mask = np.zeros(len(p), bool)
    for side in ("L", "R"):
        up = next((sf_world[b] for b in (f"{side}_Biceps", f"{side}_Bicep", f"{side}_UpperArm") if b in sf_world),
                  None)
        lo = sf_world.get(f"{side}_Forearm")
        if up is None or lo is None:
            continue
        a, b = np.asarray(up)[:3, 3], np.asarray(lo)[:3, 3]
        ab = b - a
        L2 = float(ab @ ab)
        if L2 < 1e-8:
            continue
        t = ((p - a) @ ab) / L2
        on = (share > 0.5) & (t > -0.3) & (t < ARM_TOP[1])
        ramp = np.clip((t - ARM_TOP[0]) / (ARM_TOP[1] - ARM_TOP[0]), 0.0, 1.0)
        target = np.where(on, ARM_GAP + (gap - ARM_GAP) * ramp, target)
        mask |= on
    return target, mask


SMOOTH_ROUNDS = 30    # rounds of the last smoothing of the fit's moves
SMOOTH_FLOOR = 0.75   # gear that was outside the body and sinks under this share of GAP in it is pushed back out to it


def smooth_final(base: np.ndarray, pts: np.ndarray, tris, body_pts: np.ndarray, body_tris, body_nrm: np.ndarray,
                 fixed: np.ndarray = None, rounds: int = SMOOTH_ROUNDS, gap: float = GAP) -> Tuple[np.ndarray, int]:
    """The fit's moves (pts - base) smoothed once more over the mesh, fixed vertices pinned; gear that was outside the
    body and sinks under SMOOTH_FLOOR * gap pushed back out to that, no further (2026-11-08, owner's side view of
    Saadia's dress, "how unsmooth the breast area is"; verified on the debug meshes: the top fold of the blouse went
    up and down by 4-5 mm every 1-2 cm across the bust and bumped up over the cleavage where Skyrim's is one smooth
    curve. Keeping Skyrim's gap and pushing out to GAP, vertex by vertex against two faceted bodies, printed the
    facets of both into the cloth; pushing out to the full GAP again after smoothing put them back). Returns
    (points, vertices pushed back out)."""
    base = np.asarray(base, float)
    p = np.asarray(pts, float)
    t = np.asarray(tris, int).reshape(-1, 3)
    if not len(t) or not rounds:
        return p, 0
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(p)).astype(float)
    pin = np.zeros(len(p), bool) if fixed is None else np.asarray(fixed, bool)
    d0 = p - base
    d = d0.copy()
    for _ in range(rounds):
        acc = d.copy()
        np.add.at(acc, e[:, 0], d[e[:, 1]])
        np.add.at(acc, e[:, 1], d[e[:, 0]])
        d = acc / (1 + deg)[:, None]
        d[pin] = d0[pin]
    out = base + d
    bt = np.asarray(body_tris, int).reshape(-1, 3)
    _c, dep0, _d = closest_on_mesh(p, body_pts, bt, body_nrm)
    _c, dep, _d = closest_on_mesh(out, body_pts, bt, body_nrm)
    low = (dep0 >= 0) & (dep < gap * SMOOTH_FLOOR) & ~pin
    if low.any():
        pushed, _n = push_out(out[low], body_pts, body_nrm, gap * SMOOTH_FLOOR, tris=bt)
        out[low] = pushed
    return out, int(low.sum())


DRAWN_REACH = 0.05    # m: gear inside Skyrim's body and under its drawn skin within this counts as hidden by it
HIDDEN_MIN = 0.003    # m: gear hidden inside Skyrim's body stays at least this deep inside Starfield's
HIDDEN_MAX = 0.03     # m: and needs to go no deeper than this


VIS_PIXEL = 0.003     # m per pixel of the visibility renders
VIS_TOL = 0.001       # m: a point this close behind the nearest surface still counts as seen
VIS_VIEWS = [(az, el) for el in (0, 35) for az in range(0, 360, 45)] + [(0, 70), (180, 70)]   # not from below


def _raster_max(zb: np.ndarray, X: np.ndarray, Y: np.ndarray, Z: np.ndarray, faces: np.ndarray, n: int,
                most: int = 1 << 22) -> None:
    """zb (n x n) raised to each face's depth at the pixel centres it covers: all faces at once, grouped by their
    pixel box size (2026-11-12: one face at a time in Python was the slowest step of a fit); the same arithmetic
    per pixel as drawing them one by one."""
    if not len(faces):
        return
    x, y = X[faces], Y[faces]
    x0 = np.maximum(0, np.floor(x.min(1)).astype(np.int64))
    x1 = np.minimum(n - 1, np.ceil(x.max(1)).astype(np.int64))
    y0 = np.maximum(0, np.floor(y.min(1)).astype(np.int64))
    y1 = np.minimum(n - 1, np.ceil(y.max(1)).astype(np.int64))
    den = (y[:, 1] - y[:, 2]) * (x[:, 0] - x[:, 2]) + (x[:, 2] - x[:, 1]) * (y[:, 0] - y[:, 2])
    keep = (x0 <= x1) & (y0 <= y1) & (np.abs(den) >= 1e-12)
    side = np.maximum(x1 - x0, y1 - y0) + 1
    size = np.ones(len(faces), np.int64)
    while (size < side).any():
        size = np.where(size < side, size * 2, size)
    for b in np.unique(size[keep]):
        idx = np.nonzero(keep & (size == b))[0]
        oy, ox = np.divmod(np.arange(b * b), b)
        step = max(1, most // int(b * b))
        for c0 in range(0, len(idx), step):
            k = idx[c0:c0 + step]
            px = x0[k, None] + ox[None, :]
            py = y0[k, None] + oy[None, :]
            inbox = (px <= x1[k, None]) & (py <= y1[k, None])
            gx, gy = px + 0.5, py + 0.5
            xa, xb, xc = (x[k, i][:, None] for i in range(3))
            ya, yb, yc = (y[k, i][:, None] for i in range(3))
            d = den[k][:, None]
            w0 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / d
            w1 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / d
            w2 = 1 - w0 - w1
            m = inbox & (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not m.any():
                continue
            f = faces[k]
            z = w0 * Z[f[:, 0]][:, None] + w1 * Z[f[:, 1]][:, None] + w2 * Z[f[:, 2]][:, None]
            np.maximum.at(zb, (py[m], px[m]), z[m])


def seen_from_outside(query: np.ndarray, pts: np.ndarray, tris, views=VIS_VIEWS, pixel: float = VIS_PIXEL,
                      tol: float = VIS_TOL) -> np.ndarray:
    """Which query points can be seen from outside the mesh (points, tris), in any of the orthographic views
    (azimuth, elevation in degrees): a z-buffer of the mesh per view, a point seen if nothing lies more than tol in
    front of it at its pixel (2026-11-07: Skyrim draws the outfit plus its own skin pieces and the head, never the
    naked body, so what Skyrim hides is what none of those let you see)."""
    q = np.asarray(query, float)
    p = np.asarray(pts, float)
    t = np.asarray(tris, int).reshape(-1, 3)
    out = np.zeros(len(q), bool)
    if not len(q) or not len(t):
        return ~out
    # no 3-D crop round the query (2026-11-07, verified on Ysolda's debug meshes: cropping at 25 cm above the
    # dress's top dropped the crown of the head, and the lining tucked inside the neck counted as seen from above
    # through the open top; it was then pushed 3 cm out behind the neck as a brown flap); faces are cropped per view
    # to the query's screen square instead
    c = (q.min(0) + q.max(0)) / 2
    for az, el in views:
        a, e = np.radians(az), np.radians(el)
        r = np.array([[np.cos(a), np.sin(a), 0.0],
                      [-np.sin(a) * np.sin(e), np.cos(a) * np.sin(e), np.cos(e)],
                      [np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)]])
        pp = (p - c) @ r.T
        qq = (q - c) @ r.T
        half = float(np.abs(np.concatenate([qq[:, :2], [[0.3, 0.3]]])).max()) + 0.05
        n = int(2 * half / pixel) + 1
        zb = np.full((n, n), -np.inf)
        X = (pp[:, 0] + half) / pixel
        Y = (pp[:, 1] + half) / pixel
        Z = pp[:, 2]
        on = ((X[t].max(1) >= 0) & (X[t].min(1) <= n) & (Y[t].max(1) >= 0) & (Y[t].min(1) <= n))
        _raster_max(zb, X, Y, Z, t[on], n)
        ix = np.clip(((qq[:, 0] + half) / pixel).astype(int), 0, n - 1)
        iy = np.clip(((qq[:, 1] + half) / pixel).astype(int), 0, n - 1)
        out |= qq[:, 2] >= zb[iy, ix] - tol
    return out


def keep_hidden(pts: np.ndarray, sky_gap: np.ndarray, body_pts: np.ndarray, body_tris, body_nrm: np.ndarray,
                scale: float = 1.0) -> Tuple[np.ndarray, int]:
    """Gear inside Skyrim's body (sky_gap < -BURY: linings and fill panels the skin hides) put back inside
    Starfield's at its Skyrim depth (scaled; between HIDDEN_MIN and HIDDEN_MAX) (2026-11-07, verified on Ysolda's
    debug meshes: 136 of the 219 vertices of the dress's brown chest panel hidden in Skyrim were pushed out by the
    fit and showed as dark patches in the neckline). Moved inwards only. Returns (points, moved)."""
    p = np.asarray(pts, float).copy()
    h = np.nonzero(np.isfinite(sky_gap) & (sky_gap < -BURY))[0]
    if not len(h):
        return p, 0
    _cp, dep, _d, nrm = closest_on_mesh(p[h], body_pts, np.asarray(body_tris, int).reshape(-1, 3), body_nrm,
                                        with_normals=True)
    target = -np.clip(-sky_gap[h] * scale, HIDDEN_MIN, HIDDEN_MAX)
    step = np.minimum(target - dep, 0.0)
    p[h] += nrm * step[:, None]
    return p, int((step < -1e-4).sum())


TUCK_MIN = 0.0015    # m: hidden gear drawn in no closer to the body than this (visible gear sits at GAP, further out)


def keep_tucked(pts: np.ndarray, sky_gap: np.ndarray, tucked: np.ndarray, body_pts: np.ndarray, body_tris,
                body_nrm: np.ndarray, scale: float = 1.0) -> Tuple[np.ndarray, int]:
    """Gear Skyrim keeps out of sight (tucked: not seen from outside the Skyrim outfit + skin + head, whether or not
    inside Skyrim's body) drawn in to no further out than its Skyrim gap (scaled; at least TUCK_MIN, so under the visible gear the
    push-out leaves at GAP) (2026-11-07, verified on
    the owner's Ysolda debug meshes: a lining tab at the back of the collar sat 1.5 mm off Skyrim's neck and hidden
    under the collar, but 40 mm off Starfield's after the fit and showed as a brown flap; the front lining of the
    V-neck 8-20 mm out showed as a pale strip). Moved inwards only. Returns (points, moved)."""
    p = np.asarray(pts, float).copy()
    h = np.nonzero(np.asarray(tucked, bool) & np.isfinite(sky_gap))[0]
    if not len(h):
        return p, 0
    _cp, dep, _d, nrm = closest_on_mesh(p[h], body_pts, np.asarray(body_tris, int).reshape(-1, 3), body_nrm,
                                        with_normals=True)
    cap = np.maximum(sky_gap[h] * scale, TUCK_MIN)
    step = np.where(dep > cap, cap - dep, 0.0)
    p[h] += nrm * step[:, None]
    return p, int((step < -1e-4).sum())


def seam_tris(points: np.ndarray, tris, decimals: int = 5, join: bool = True) -> np.ndarray:
    """Triangles re-indexed to one vertex per Skyrim position (UV-seam copies joined), for smoothing across seams
    (2026-11-07, owner: the Skyrim-detail step opened gaps along Ysolda's sleeve seam and at the trim; each side of a
    seam was smoothed on its own). The copies keep the result of the vertex they map to: use with_seams after.
    Cached per mesh (the fit asks for the same shape's many times)."""
    pts_ = np.asarray(points, float)
    t_ = np.asarray(tris, int).reshape(-1, 3)
    return _cached("seam_tris", _key(pts_, t_, int(decimals), bool(join)),
                   lambda: _readonly(*_seam_tris_raw(pts_, t_, decimals, join)))


def _seam_tris_raw(points: np.ndarray, tris, decimals: int, join: bool):
    key = np.round(np.asarray(points, float), decimals)
    _u, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    canon = first[inv.reshape(-1)]
    st = canon[np.asarray(tris, int).reshape(-1, 3)]
    if join and len(st):
        links = part_links(np.asarray(points, float), st, canon)
        if len(links):
            st = np.concatenate([st, np.column_stack([links[:, 0], links[:, 1], links[:, 1]])])
    return st, canon


def join_weights(rest: np.ndarray, tris, w: list, rounds: int = 2) -> list:
    """Weights [(bone, w)] per vertex made equal across the links between separate parts (part_links): both ends of a
    link take their average, then rounds of spreading half of it to their mesh neighbours, so the join bends as one."""
    t = np.asarray(tris, int).reshape(-1, 3)
    if not len(t):
        return w
    st, canon = seam_tris(rest, t, join=False)
    links = part_links(np.asarray(rest, float), st, canon)
    if not len(links):
        return w
    groups: Dict[int, List[int]] = {}
    for i, c in enumerate(canon):
        groups.setdefault(int(c), []).append(i)
    out = list(w)
    for a, b in links:
        avg = blend_weights(out[groups[int(a)][0]], out[groups[int(b)][0]], 0.5)
        for i in groups[int(a)] + groups[int(b)]:
            out[i] = avg
    nb = _neighbours(len(rest), st)
    ring = set(int(x) for x in links.ravel())
    done = set(ring)
    for r in range(rounds):
        nxt = set()
        for v in ring:
            for u in nb[v]:
                u = int(u)
                if u not in done:
                    nxt.add(u)
        f = 0.5 / (r + 1)
        for u in nxt:
            src = [v for v in nb[u] if int(v) in done]
            if src:
                mean = out[groups[int(src[0])][0]]
                new_ = blend_weights(mean, out[groups[u][0]] if u in groups else out[u], f)
                for i in groups.get(u, [u]):
                    out[i] = new_
        done |= nxt
        ring = nxt
    return out


PART_JOIN = 0.012   # m: vertices of separate parts of one shape this close are smoothed together


def part_links(points: np.ndarray, st: np.ndarray, canon: np.ndarray, reach: float = PART_JOIN,
               chunk: int = 512) -> np.ndarray:
    """[(a, b)] links between each (canonical) vertex and the nearest vertex of another connected part within reach
    (2026-11-08, verified on Ralof's --debug-steps meshes: his mail sleeves and the tunic are separate parts of one
    shape; every smoothing step smoothed each part on its own and the gap between them grew from 7 to 20 mm, the
    detail-transfer step alone from 11 to 20 mm; in game the sleeves stood clear of the tunic)."""
    p = np.asarray(points, float)
    n = len(p)
    st = np.asarray(st, int).reshape(-1, 3)
    comp = _components(n, st)
    used = np.unique(st)
    if len(np.unique(comp[used])) < 2:
        return np.zeros((0, 2), int)
    q = p[used]
    cu = comp[used]
    # candidates from a grid of reach-sized cells (2026-11-30: the full distance matrix of every vertex against every
    # other was a fifth of a fit): anything within reach lies in the 27 cells round a vertex's own. Per vertex the
    # same squared distances, the same lowest-index choice among equals as the full matrix gave
    cell = np.floor(q / reach).astype(np.int64)
    cell -= cell.min(0)
    dims = cell.max(0) + 3
    code = ((cell[:, 0] + 1) * dims[1] + (cell[:, 1] + 1)) * dims[2] + (cell[:, 2] + 1)
    order = np.argsort(code, kind="stable")
    sc = code[order]
    keys, start, count = np.unique(sc, return_index=True, return_counts=True)
    m = len(q)
    best = np.full(m, np.inf)
    best_j = np.full(m, m, np.int64)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                nk = code + (dx * dims[1] + dy) * dims[2] + dz
                pos = np.searchsorted(keys, nk)
                hit = (pos < len(keys)) & (keys[np.minimum(pos, len(keys) - 1)] == nk)
                i_ = np.nonzero(hit)[0]
                st_, cn_ = start[pos[i_]], count[pos[i_]]
                for r in range(int(cn_.max()) if len(cn_) else 0):
                    have = cn_ > r
                    ii = i_[have]
                    jj = order[st_[have] + r]
                    d2 = ((q[ii] - q[jj]) ** 2).sum(-1)
                    d2 = np.where(cu[ii] == cu[jj], np.inf, d2)
                    take = (d2 < best[ii]) | ((d2 == best[ii]) & (jj < best_j[ii]))
                    best[ii[take]] = d2[take]
                    best_j[ii[take]] = jj[take]
    ok = np.nonzero(best < reach ** 2)[0]
    return np.column_stack([used[ok], used[best_j[ok]]]).astype(int).reshape(-1, 2)


def _components(n: int, st: np.ndarray) -> np.ndarray:
    """Per vertex a label shared by exactly the vertices of its connected part (edges a-b, b-c of each triangle, as
    part_links' union-find had them): the smallest vertex id in the part, by repeated min over the edges."""
    lab = np.arange(n)
    if not len(st):
        return lab
    a = np.concatenate([st[:, 0], st[:, 1]])
    b = np.concatenate([st[:, 1], st[:, 2]])
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]                          # pointer jumping: labels point at their part's smallest id faster
        if np.array_equal(new, lab):
            return lab
        lab = new


def with_seams(arr: np.ndarray, canon: np.ndarray) -> np.ndarray:
    return np.asarray(arr)[canon]


def smooth_moves(base: np.ndarray, pts: np.ndarray, tris, rounds: int = 3) -> np.ndarray:
    """The fit's moves (pts - base) averaged with each vertex's neighbours: neighbours pushed apart (pull-in,
    push-out, cover each moving single vertices) folded the small subdivided faces over, and folded faces are not
    drawn (2026-11-06, Ralof: see-through patches on the chest under the cowl)."""
    t = np.asarray(tris, int).reshape(-1, 3)
    if not len(t):
        return pts
    n = len(pts)
    pad, deg = _neighbour_table(n, t)
    has = (deg > 0)[:, None]
    div = (1 + deg)[:, None]
    d = pts - base
    for _ in range(rounds):
        # the neighbours summed one column at a time in _neighbours' order, as the per-vertex loop did (2026-11-30:
        # the same numbers to the bit, checked in tests/test_gearfit.py SpeedEquivalenceTests)
        z = np.vstack([d, np.zeros((1, d.shape[1]))])
        acc = z[pad[:, 0]]
        for j in range(1, pad.shape[1]):
            acc = acc + z[pad[:, j]]
        d = np.where(has, (d + acc) / div, d)
    return base + d


def weld(original: np.ndarray, pts: np.ndarray, decimals: int = 5) -> Tuple[np.ndarray, int]:
    """Vertices that were one point in the Skyrim mesh (copies along UV seams) put back on one point: their mean
    (2026-11-06, Ralof's boots: the fit steps moved the two sides of the heel seam apart into a crack)."""
    key = np.round(np.asarray(original, float), decimals)
    _u, inv, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    if (counts > 1).sum() == 0:
        return pts, 0
    sums = np.zeros((len(counts), 3))
    np.add.at(sums, inv, pts)
    mean = sums / counts[:, None]
    out = np.where((counts[inv] > 1)[:, None], mean[inv], pts)
    return out, int((counts[inv] > 1).sum())


def top_bones(sky_pts: np.ndarray, weights, share: float = 0.1, n: int = 6) -> Dict[str, float]:
    """Mean weight per bone of the top tenth of a shape by its Skyrim height (on a coat, the collar): which bones it
    follows (2026-11-06: does the cowl turn with the head?)."""
    if not len(sky_pts):
        return {}
    sel = np.nonzero(sky_pts[:, 2] >= np.quantile(sky_pts[:, 2], 1.0 - share))[0]
    acc: Dict[str, float] = {}
    for v in sel:
        for b, w in weights[v]:
            acc[b] = acc.get(b, 0.0) + w / len(sel)
    return {b: round(w, 3) for b, w in sorted(acc.items(), key=lambda kv: -kv[1])[:n]}


def gap_report(sky_pts: np.ndarray, sky_gap: np.ndarray, pts: np.ndarray, sf_pts, sf_tris, sf_nrm) -> Dict:
    """Median gap to the body (mm) in Skyrim and now in Starfield, for the vertices that sat within KEEP_REACH of
    Skyrim's body: all of them and the top tenth by height (on a coat, the collar)."""
    _cp, now, _d = closest_on_mesh(pts, sf_pts, np.asarray(sf_tris, int).reshape(-1, 3), sf_nrm)
    near = np.isfinite(sky_gap) & (sky_gap > -0.005) & (sky_gap < KEEP_REACH)
    out = {}
    for name, sel in (("all", near), ("top", near & (sky_pts[:, 2] >= np.quantile(sky_pts[:, 2], 0.9)))):
        if sel.any():
            out[name] = {"skyrim": round(float(np.median(sky_gap[sel])) * 1000, 1),
                         "starfield": round(float(np.median(now[sel])) * 1000, 1), "vertices": int(sel.sum())}
    return out


def keep_gap(pts: np.ndarray, sky_gap: np.ndarray, sf_pts: np.ndarray, sf_tris, sf_nrm: np.ndarray, gap: float = GAP,
             reach: float = KEEP_REACH, most: float = PULL_MAX) -> Tuple[np.ndarray, int]:
    """Pull gear back in to the gap it had on Skyrim's body (2026-11-06, owner: sleeve hems standing off the arm, the
    collar thicker than in Skyrim, boot tops off the leg: the fit only ever moves gear outward). sky_gap: each
    vertex's signed distance outside Skyrim's body; a vertex now farther than that (and than `gap`) outside
    Starfield's body moves toward it by the excess (at most `most`); push-out and cover run after this."""
    cp, depth, dist = closest_on_mesh(pts, sf_pts, np.asarray(sf_tris, int).reshape(-1, 3), sf_nrm)
    target = np.maximum(sky_gap, gap)
    excess = depth - target
    ok = (sky_gap > -0.005) & (sky_gap < reach) & (dist < reach + 0.03) & (excess > 0.002) & (depth > 0)
    out = pts.copy()
    move = np.minimum(excess[ok], most)
    toward = (cp[ok] - pts[ok]) / np.maximum(dist[ok], 1e-9)[:, None]
    out[ok] += toward * move[:, None]
    return out, int(ok.sum())


def push_out(points: np.ndarray, sf_pts: np.ndarray, sf_nrm: np.ndarray, gap: float = GAP,
             reach: float = PUSH_REACH, tris: Optional[np.ndarray] = None) -> Tuple[np.ndarray, int]:
    """Gear points inside (or within `gap` of) the body moved out to `gap` along the body's outward normal; against
    the triangles when given, else the nearest vertex."""
    if tris is not None and len(tris):
        cp, depth, dist = closest_on_mesh(points, sf_pts, tris, sf_nrm)
        tri_n = np.zeros_like(points)
        ok = np.isfinite(dist)
        diff = points - cp
        # outward direction: from the surface point to the gear point when outside, the reverse when inside
        nn = np.linalg.norm(diff, axis=1, keepdims=True)
        tri_n[ok] = np.where(nn[ok] > 1e-9, diff[ok] / np.maximum(nn[ok], 1e-12) * np.sign(depth[ok])[:, None],
                             0.0)
        bad = ok & (dist < reach) & (depth < gap)
        _d, _dist, idx = nearest_surface(points[bad], sf_pts, sf_nrm)
        fallback = sf_nrm[idx]
        nrm = np.where((np.linalg.norm(tri_n[bad], axis=1) > 0.5)[:, None], tri_n[bad], fallback)
        out = points.copy()
        out[bad] = cp[bad] + gap * nrm
        return out, int(bad.sum())
    depth, dist, idx = nearest_surface(points, sf_pts, sf_nrm)
    bad = (dist < reach) & (depth < gap)
    out = points.copy()
    out[bad] += (gap - depth[bad])[:, None] * sf_nrm[idx[bad]]
    return out, int(bad.sum())


@dataclass
class FitResult:
    shapes: List[HairShape]          # Starfield skeleton space, Starfield bone names
    report: Dict


def region(points: np.ndarray, bones: List[str], weights, wanted, min_weight: float = 0.5) -> np.ndarray:
    """The points whose weights on the wanted bones sum to at least min_weight."""
    keep = [v for v, vw in enumerate(weights)
            if sum(w for bi, w in vw if 0 <= bi < len(bones) and bones[bi] in wanted) >= min_weight]
    return points[keep] if keep else np.zeros((0, 3))


def box_fit(src: np.ndarray, dst: np.ndarray, clamp=ENVELOPE_SCALE) -> np.ndarray:
    """4x4 taking src's axis-aligned box onto dst's: centre onto centre, per-axis scale (clamped)."""
    lo_s, hi_s, lo_d, hi_d = src.min(0), src.max(0), dst.min(0), dst.max(0)
    sc = np.clip((hi_d - lo_d) / np.maximum(hi_s - lo_s, 1e-6), *clamp)
    m = np.eye(4)
    m[:3, :3] = np.diag(sc)
    m[:3, 3] = (lo_d + hi_d) / 2 - sc * (lo_s + hi_s) / 2
    return m


def fit(gear: List[SkyShape], sky_body: List[SkyShape], sf_world: Dict[str, np.ndarray], sf_body_pts: np.ndarray,
        sf_body_tris: np.ndarray, gap: float = GAP, sf_body_weights=None, size_feet: bool = False,
        weight_src=None, heads=None, collar_anchor=None, head_weights_all: bool = True, shoulders: bool = False, drape_on: bool = False,
        wrap_on: bool = True, round_bust: bool = False, strap_gap: float = STRAP_GAP,
        conform: bool = False) -> FitResult:
    """The gear in Starfield skeleton space. sf_body_pts: the Starfield body in skeleton space (metres);
    sf_body_weights: its per-vertex [(Starfield bone name, weight)] (feet box fit; None skips it). weight_src:
    (points, triangles, weights) gear near it takes its weights from instead of the body surface (the whole head as
    well, so a collar under the jaw turns with the head as the head's own neck skin does). heads: ((Skyrim head points
    in Skyrim space, triangles), (Starfield head points in skeleton space, triangles)) for chin_clearance."""
    joints: Dict[str, np.ndarray] = {}
    for s in sky_body + gear:
        for b, w in s.joints.items():
            joints.setdefault(b, w)
    transforms, rep = bone_transforms(joints, sf_world)
    follows = follow_map(joints, transforms)
    sf_nrm = _vertex_face_normals(sf_body_pts, np.asarray(sf_body_tris, int).reshape(-1, 3))
    sf_nrm = outward(sf_body_pts, sf_nrm / np.maximum(np.linalg.norm(sf_nrm, axis=1, keepdims=True), 1e-12))
    if weight_src is not None:
        w_pts, w_tris, w_w = np.asarray(weight_src[0], float), np.asarray(weight_src[1], int).reshape(-1, 3), \
            list(weight_src[2])
        w_nrm = _vertex_face_normals(w_pts, w_tris)
        w_nrm = outward(w_pts, w_nrm / np.maximum(np.linalg.norm(w_nrm, axis=1, keepdims=True), 1e-12))
    body_moved = [blend(s.points, s.normals, s.bones, s.weights, transforms) for s in sky_body]
    # off by default (2026-11-06, Ralof: scaling only the foot section opened a seam at the ankle; cover keeps the toes in)
    if size_feet and sf_body_weights is not None and sky_body:
        # feet: the joints alone leave Starfield's longer foot sticking out of the boot (2026-11-06, Ralof running:
        # toes and heels through the boot); fit the moved Skyrim foot's box onto Starfield's foot box
        rep["feet"] = {}
        sf_names = sorted({b for vw in sf_body_weights for b, _w in vw})
        sf_idx = [[(sf_names.index(b), w) for b, w in vw] for vw in sf_body_weights]
        for side, (sky_b, sf_b) in ENVELOPE.items():
            src = np.concatenate([region(p, s.bones, s.weights, sky_b) for (p, _n), s in zip(body_moved, sky_body)])
            dst = region(sf_body_pts[:len(sf_idx)], sf_names, sf_idx, sf_b)
            if len(src) >= 20 and len(dst) >= 20:
                c = box_fit(src, dst)
                for b in sky_b:
                    if b in transforms:
                        transforms[b] = c @ transforms[b]
                rep["feet"][side] = {"scale": np.diag(c)[:3].round(3).tolist(),
                                     "shift_mm": (c[:3, 3] * 1000).round(0).tolist()}
        body_moved = [blend(s.points, s.normals, s.bones, s.weights, transforms) for s in sky_body]
    # feet and hands pinned: their bones move them far apart from the leg / arm (2026-11-08, owner: toes through the
    # bottom of the boots again, on Ralof's, the female outfits' and the iron boots, after smooth_pose)
    body_moved = [(smooth_pose(s.points, p, s.triangles, pin=end_share(s.bones, s.weights) > 0.3), n)
                  for (p, n), s in zip(body_moved, sky_body)]
    body_moved = [(neck_squash(p, neck_squash_params(joints, transforms, sf_world)), n) for p, n in body_moved]
    bp = np.concatenate([p for p, _n in body_moved]) if body_moved else np.zeros((0, 3))
    sky_bp = np.concatenate([s.points for s in sky_body]) if sky_body else np.zeros((0, 3))
    sky_bn = np.concatenate([s.normals for s in sky_body]) if sky_body else np.zeros((0, 3))
    sky_bt, base = [], 0
    for s_ in sky_body:
        sky_bt += [(a + base, b + base, c + base) for a, b, c in s_.triangles]
        base += len(s_.points)
    sky_bt = np.array(sky_bt, int).reshape(-1, 3)
    if len(sky_bn):
        sky_bn = outward(sky_bp, sky_bn)
    bn = np.concatenate([n for _p, n in body_moved]) if body_moved else np.zeros((0, 3))
    # which Skyrim body points are arm (for limb-matched offsets, see the shift below)
    body_arm = np.concatenate([np.array([arm_share([(s_.bones[b], x) for b, x in vw]) > 0.5 for vw in s_.weights], bool)
                               for s_ in sky_body]) if sky_body and LIMB_MATCH else np.zeros(0, bool)
    if len(bn):
        bn = outward(bp, bn)
    drop_field, drop_axis = None, None
    sf_clav = [sf_world[b][2, 3] for b in ("L_Clavicle", "R_Clavicle") if b in sf_world]
    sf_clav_z = float(np.mean(sf_clav)) if sf_clav else None
    if shoulders and len(bp) and len(sky_bt) and sf_clav and "C_Neck" in sf_world:
        drop_axis = sf_world["C_Neck"][:2, 3]
        drop_field = shoulder_drop_field(bp, sky_bt, sf_body_pts, np.asarray(sf_body_tris, int).reshape(-1, 3),
                                         drop_axis, float(max(bp[:, 2].max(), sf_body_pts[:, 2].max()) + 0.1))
        if drop_field is not None:
            rep["shoulder_drop_mm"] = (drop_field * 1000).round(0).tolist()
            bp = shoulder_drop(bp, drop_field, drop_axis, sf_clav_z)
    off, rep["body"] = body_offsets(bp, sf_body_pts, sf_nrm, sky_nrm=bn) if len(bp) else (np.zeros((0, 3)), {})
    shapes, rep["shapes"] = [], {}
    neck = neck_squash_params(joints, transforms, sf_world)
    wrap = wrap_params(heads, sky_bp, sky_bt, sf_body_pts, sf_body_tris, joints, sf_world)
    head_sky = head_sf = None
    if heads is not None:
        head_sky, head_sf = (with_normals(*h) for h in heads)
    sky_clav = [joints[b][:3, 3][2] for b in ("NPC L Clavicle [LClv]", "NPC R Clavicle [RClv]") if b in joints]
    sky_clav_z = float(np.mean(sky_clav)) if sky_clav else None
    if neck is not None:
        rep["neck_squash"] = {"ratio": round(neck[0], 3), "clavicle_height_m": round(neck[1], 3)}
    # where Skyrim actually draws skin: the outfit's own bare-skin shapes and the head (2026-11-07, verified on
    # Saadia's / Ysolda's debug meshes: of 411 dress vertices inside Skyrim's full body only 83 lie by drawn skin; the
    # rest show in Skyrim, because the naked body is not drawn under an outfit; putting them back inside Starfield's
    # body sank the bodice into the bust and the skin showed over it)
    # as a surface (2026-11-07: as a point cloud, the low-poly Skyrim skin pieces' vertices lay too far apart and
    # Ysolda's brown chest panel under hers no longer counted as hidden)
    dp, dt, base_ = [], [], 0
    skin_test = {}                               # per gear shape: nearest_surface against Skyrim's body (used twice)
    if len(sky_bp):
        for s_ in gear:
            d_, dist_, _i = skin_test[id(s_)] = nearest_surface(s_.points, sky_bp, sky_bn)
            if np.median(np.abs(d_)) < SKIN_DEPTH and np.median(dist_) < 0.01 and len(s_.triangles):
                dp.append(np.asarray(s_.points, float))
                dt.append(np.asarray(s_.triangles, int).reshape(-1, 3) + base_)
                base_ += len(s_.points)
    if heads is not None:
        dp.append(np.asarray(heads[0][0], float))
        dt.append(np.asarray(heads[0][1], int).reshape(-1, 3) + base_)
    drawn = with_normals(np.concatenate(dp), np.concatenate(dt)) if dp else None
    # everything Skyrim draws: its skin pieces (in the gear list), the head and all the gear (2026-11-07, Ysolda: half her brown
    # chest panel lies under the dress's own outer layer, not under skin)
    cp_, ct_, b2 = [], [], 0
    for s_ in gear:
        if len(s_.triangles):
            cp_.append(np.asarray(s_.points, float))
            ct_.append(np.asarray(s_.triangles, int).reshape(-1, 3) + b2)
            b2 += len(s_.points)
    if heads is not None:
        cp_.append(np.asarray(heads[0][0], float))
        ct_.append(np.asarray(heads[0][1], int).reshape(-1, 3) + b2)
    covers = (np.concatenate(cp_), np.concatenate(ct_)) if cp_ else None
    steps_ = {}                                  # per shape, the points after each group of steps (debug)
    rep["_steps"] = steps_
    rep["_body_posed"] = (np.asarray(bp, float).copy(), np.asarray(off, float).copy())
    for s in gear:
        steps_[s.name.decode("latin-1", "replace")] = {}
        pts, nrm = blend(s.points, s.normals, s.bones, s.weights, transforms)
        pts = smooth_pose(s.points, pts, s.triangles, pin=end_share(s.bones, s.weights) > 0.3)
        pts = neck_squash(pts, neck)
        pts = shoulder_drop(pts, drop_field, drop_axis, sf_clav_z) if drop_field is not None else pts
        moved_base = pts.copy()
        steps_[s.name.decode("latin-1", "replace")]["0_posed"] = pts.copy()
        skin = False
        sky_gap = None
        if len(sky_bp):
            d, dist, _i = skin_test[id(s)] if id(s) in skin_test else nearest_surface(s.points, sky_bp, sky_bn)
            skin = bool(np.median(np.abs(d)) < SKIN_DEPTH and np.median(dist) < 0.01)
            if len(sky_bt):
                _cp, sky_gap, sky_dist = closest_on_mesh(s.points, sky_bp, sky_bt, sky_bn)
                sky_gap = np.where(sky_dist < KEEP_REACH + 0.03, sky_gap, np.inf)
        sky_hidden = np.zeros(len(s.points), bool)
        sky_tucked = np.zeros(len(s.points), bool)
        if sky_gap is not None and covers is not None:
            near_ = np.nonzero(np.isfinite(sky_gap))[0]
            sky_tucked[near_] = ~seen_from_outside(np.asarray(s.points, float)[near_], *covers)
        if sky_gap is not None:
            sky_hidden = np.isfinite(sky_gap) & (sky_gap < -BURY)
            if sky_hidden.any():
                under = np.zeros(len(s.points), bool)
                hi_ = np.nonzero(sky_hidden)[0]
                if covers is not None:
                    under[hi_] = sky_tucked[hi_]
                sky_hidden &= under
        # never on the feet or hands (2026-11-08, owner: toes through the bottom of the boots again, on Ralof's, the
        # female outfits' and the iron boots; verified on Saadia's debug steps: keep_hidden put 107 more shoe vertices
        # up to 15 mm inside Starfield's foot. The views never look from below, so the soles counted as hidden)
        ends_ = end_share(s.bones, s.weights) > 0.3
        sky_hidden &= ~ends_
        sky_tucked &= ~ends_
        def body_shift(sel):
            if not sel.any():
                return np.zeros_like(pts)
            if conform and not skin:
                return conform_field(bp[sel], bn[sel], off[sel], pts)
            return _knn_mean_facing(bp[sel], bn[sel], off[sel], pts, nrm, 24, CARRY)
        if LIMB_MATCH and len(bp) and len(body_arm) == len(bp) and body_arm.any() and not body_arm.all() \
                and not skin:
            # limb to limb (2026-11-08, owner: the iron cuirass's armhole pinched into a teardrop at the armpit,
            # verified on the debug steps right after this shift: the rim took the offsets of the arm's skin, which
            # Starfield has thicker and closer to the chest): gear takes the torso's or the arm's body offsets by
            # its own (smoothed) arm share
            own_arm = smooth_share_near(np.array([arm_share([(s.bones[b], x) for b, x in vw])
                                                  for vw in s.weights]), s.points)
            k_ = np.clip((own_arm - ARM_MIX[0]) / (ARM_MIX[1] - ARM_MIX[0]), 0.0, 1.0)[:, None]
            shift = (1 - k_) * body_shift(~body_arm) + k_ * body_shift(body_arm)
            # where a sleeve joins the body armour both sides take the same, unsplit offsets (2026-11-08, verified on
            # Ralof's debug meshes: with split offsets the mail sleeve's edge moved 10 mm down and out with the arm,
            # the tunic's edge next to it 4 mm in with the torso, and they parted)
            kj_ = join_keep(np.array([arm_share([(s.bones[b], x) for b, x in vw]) for vw in s.weights]),
                            np.asarray(s.points, float))[:, None]
            if (kj_ > 0).any():
                shift = kj_ * body_shift(np.ones(len(bp), bool)) + (1 - kj_) * shift
        else:
            shift = body_shift(np.ones(len(bp), bool)) if len(bp) else np.zeros_like(pts)
        bust = np.zeros(len(pts), bool)
        if round_bust and sf_clav_z is not None and len(sf_body_pts) and not skin:
            # the front of the chest keeps Skyrim's rounder shape where Starfield's bust is smaller: not carried
            # inward with the body's change, not pulled in to Skyrim's gap (2026-11-08, owner drew the bust line
            # Skyrim's cloth follows; an option for A/B)
            _c_, _d_, _x_, bn_ = closest_on_mesh(pts, sf_body_pts, np.asarray(sf_body_tris, int).reshape(-1, 3),
                                                 sf_nrm, with_normals=True)
            zf = pts[:, 2]
            bust = (bn_[:, 1] > BUST_FRONT) & (zf < sf_clav_z - BUST_Z[0]) & (zf > sf_clav_z - BUST_Z[1])
            inward = np.minimum((shift * bn_).sum(1), 0.0)
            shift = np.where(bust[:, None], shift - bn_ * inward[:, None], shift)
        pts = pts + shift
        steps_[s.name.decode("latin-1", "replace")]['1_shift'] = np.array(pts, float).copy()
        pulled = 0
        if not skin and sky_gap is not None and len(sf_body_pts) and not conform:
            # not round the neck (2026-11-07, measured: pulling the cowl to its Skyrim gap from the nearest surface
            # drew it 2-3 cm in onto Starfield's neck, a tube up the neck where Skyrim's slopes out over the shoulders)
            kg = sky_gap if sky_clav_z is None else np.where(np.asarray(s.points)[:, 2] > sky_clav_z, np.inf, sky_gap)
            kg = np.where(bust, np.inf, kg)
            pts, pulled = keep_gap(pts, kg, sf_body_pts, sf_body_tris, sf_nrm, gap)
        steps_[s.name.decode("latin-1", "replace")]['2_keep_gap'] = np.array(pts, float).copy()
        pushed = 0
        if conform and not skin and len(sf_body_pts):
            # conform: out of the body with the push spread smoothly; what Skyrim hid stays where the bend put it
            pts, pushed = conform_push(pts, s.triangles, ~sky_tucked & ~sky_hidden, sf_body_pts, sf_body_tris,
                                       sf_nrm, gap, sky_pts=s.points)
        elif len(sf_body_pts):
            # skin pieces too, closer: Skyrim paints clothes on body-textured parts (Stormcloak trousers)
            pts, pushed = push_out(pts, sf_body_pts, sf_nrm, SKIN_GAP if skin else gap,
                                   tris=np.asarray(sf_body_tris, int).reshape(-1, 3))
        covered = 0
        if not skin and len(sf_body_pts) and not conform:
            before_cover = pts
            pts, covered = cover(pts, nrm, s.triangles, sf_body_pts, sf_nrm, gap)
            hang = skirt_weighted(s.bones, s.weights)
            if hang.any():
                # skirt plates hang: cover's outward pull flared them (2026-11-07, owner: Hadvar's tassets stood out
                # like a tutu where Skyrim's hang straight down); push-out still keeps them off the thighs
                pts = np.where(hang[:, None], before_cover, pts)
            # smooth the moves (no folded faces), then make sure nothing came back inside the body
            pts = smooth_moves(moved_base, pts, s.triangles)
            pts, _again = push_out(pts, sf_body_pts, sf_nrm, gap, tris=np.asarray(sf_body_tris, int).reshape(-1, 3))
        # chin_clearance is not used (2026-11-07: it dropped the cowl's back 7.6 cm under the skull while its front
        # stayed; the real difference was the buried top, see bury)
        lowered, drop = 0, 0.0
        hung = 0
        if not skin and len(sf_body_pts) and "C_Hips" in sf_world:
            hang_mask = skirt_weighted(s.bones, s.weights)
            if hang_mask.any():
                pel = joints.get("NPC Pelvis [Pelv]")
                hung_pts, hung = hang_skirt(pts, hang_mask, sf_body_pts, sf_world["C_Hips"][:3, 3],
                                            sky_pts=s.points, sky_axis=None if pel is None else pel[:3, 3],
                                            scale=rep.get("global_scale", 1.0))
                pts = smooth_moves(pts, hung_pts, s.triangles, rounds=2)
                pts[hang_mask] = hung_pts[hang_mask]
        if not skin and RELAX_ROUNDS and len(sf_body_pts) and not conform:
            # the moves of all the steps above, smoothed hard over the mesh, then out of the body once more
            # (2026-11-07, owner: the cloth lines of the texture, smooth curves in Skyrim, wiggled in Starfield: each
            # step moved single vertices)
            pts = smooth_moves(moved_base, pts, s.triangles, rounds=RELAX_ROUNDS)
            bt_ = np.asarray(sf_body_tris, int).reshape(-1, 3)
            for _ in range(2):           # push-outs spread to the neighbours too, so no single vertex jumps
                before = pts
                pushed_, _n = push_out(pts, sf_body_pts, sf_nrm, gap, tris=bt_)
                pts = smooth_moves(before, pushed_, s.triangles, 2)
                pts = np.where((np.linalg.norm(pushed_ - before, axis=1) > 0)[:, None], pushed_, pts)
            pts, _again = push_out(pts, sf_body_pts, sf_nrm, gap, tris=bt_)
        steps_[s.name.decode("latin-1", "replace")]['3_push_cover_relax'] = np.array(pts, float).copy()
        collar_mm = None
        collar_keep = np.zeros(len(pts), bool)
        neck_why = {"heads": heads is not None, "wrap": wrap is not None, "sky_clavicles": sky_clav_z is not None,
                    "sf_clavicles": sf_clav_z is not None, "skin": skin}
        if heads is not None and not skin and sky_gap is not None and sky_clav_z is not None and sf_clav_z is not None \
                and wrap is not None and len(sf_body_pts):
            bt_ = np.asarray(sf_body_tris, int).reshape(-1, 3)
            _cp, dep_now, _dd = closest_on_mesh(pts, sf_body_pts, bt_, sf_nrm)
            sky_vis = np.isfinite(sky_gap) & (sky_gap > 0) & ~inside_mesh(s.points, head_sky)
            vis_now = (dep_now > 0) & ~inside_mesh(pts, head_sf)
            cfield = collar_height_field(s.points, sky_vis, wrap[2],
                                         float(np.asarray(heads[0][0])[:, 2].max()), pts, vis_now, wrap[3],
                                         float(np.asarray(heads[1][0])[:, 2].max()), rep.get("global_scale", 1.0))
            ax_s, ax_f = np.asarray(wrap[2], float)[:2], np.asarray(wrap[3], float)[:2]
            sc_ = rep.get("global_scale", 1.0)
            neck_why.update(
                skyrim_visible_near=int((sky_vis & (np.hypot(*(np.asarray(s.points)[:, :2] - ax_s).T) * sc_
                                                    < COLLAR_RADIUS)).sum()),
                ours_visible_near=int((vis_now & (np.hypot(*(pts[:, :2] - ax_f).T) < COLLAR_RADIUS)).sum()),
                skyrim_near=int((np.hypot(*(np.asarray(s.points)[:, :2] - ax_s).T) * sc_ < COLLAR_RADIUS).sum()),
                ours_near=int((np.hypot(*(pts[:, :2] - ax_f).T) < COLLAR_RADIUS).sum()),
                axes_mm=[(ax_s * 1000).round(0).tolist(), (ax_f * 1000).round(0).tolist()],
                field=cfield is not None)
            if cfield is not None and not (np.asarray(s.points)[:, 2] > sky_clav_z).any():
                cfield = None                   # nothing above the clavicles (boots): no collar
            if cfield is not None:
                collar_mm = (cfield * 1000).round(0).tolist()
                lowered_pts = shoulder_drop(pts, cfield, wrap[3][:2], sf_clav_z)
                lowered_pts = smooth_moves(pts, lowered_pts, s.triangles, rounds=2)
                # what came down stays down, even where that is inside the body: the neckline is where the cloth
                # goes into the skin, as Skyrim's (2026-11-07, measured on the owner's Farengar meshes: the field asked
                # for 2-3.4 cm down all round, push-out put it straight back up the neck)
                came_down = ((pts[:, 2] - lowered_pts[:, 2]) > 1e-4) & (
                    np.hypot(lowered_pts[:, 0] - wrap[3][0], lowered_pts[:, 1] - wrap[3][1]) < NECKLINE_R)
                pts = lowered_pts
                rest = np.nonzero(~came_down)[0]
                if len(rest):
                    pts[rest], _again = push_out(pts[rest], sf_body_pts, sf_nrm, gap, tris=bt_)
                collar_keep = came_down & sky_hidden      # visible parts (straps) are pushed out again
        draped, drape_max = 0, 0.0
        if drape_on and wrap is not None and not skin and sky_clav_z is not None and len(sky_bt):
            pts, draped, drape_max = drape(s.points, pts, s.triangles, (sky_bp, sky_bt),
                                           (sf_body_pts, np.asarray(sf_body_tris, int).reshape(-1, 3)), wrap[2],
                                           wrap[3], sky_clav_z, rep.get("global_scale", 1.0))
            if draped and len(sf_body_pts):
                pts, _again = push_out(pts, sf_body_pts, sf_nrm, gap,
                                       tris=np.asarray(sf_body_tris, int).reshape(-1, 3))
        wrapped, wrap_max = 0, 0.0
        if wrap_on and wrap is not None and not skin:
            pts, wrapped, wrap_max = neck_wrap(s.points, pts, s.triangles, *wrap, rep.get("global_scale", 1.0),
                                               necks=heads)
            if wrapped and len(sf_body_pts):
                rest = np.nonzero(~collar_keep)[0]
                pts[rest], _again = push_out(pts[rest], sf_body_pts, sf_nrm, gap,
                                             tris=np.asarray(sf_body_tris, int).reshape(-1, 3))
        buried = 0
        if not skin and sky_gap is not None and sky_clav_z is not None and len(sf_body_pts):
            mask = sky_hidden & (np.asarray(s.points)[:, 2] > sky_clav_z)
            if mask.any() and heads is not None and wrap is not None:
                # the hidden part first back where Skyrim has it relative to the head (crown and neck axis lined
                # up, scaled): 2026-11-07, owner looking at the cuts: ours ran up into the head where Skyrim's runs
                # straight across inside the neck
                sc = rep.get("global_scale", 1.0)
                sky_c = float(np.asarray(heads[0][0])[:, 2].max())
                sf_c = float(np.asarray(heads[1][0])[:, 2].max())
                sp_ = np.asarray(s.points, float)[mask]
                head_mapped = np.column_stack([np.asarray(wrap[3][:2]) + (sp_[:, :2] - np.asarray(wrap[2][:2])) * sc,
                                               sf_c + (sp_[:, 2] - sky_c) * sc])
                moved_ = pts.copy()
                moved_[mask] = head_mapped
                pts = smooth_moves(pts, moved_, s.triangles, rounds=2)
                pts[mask] = head_mapped
            if mask.any():
                keep_ = pts.copy()
                pts, buried = bury(pts, sky_gap, mask, s.triangles, sf_body_pts, sf_body_tris, sf_nrm, gap,
                                   rep.get("global_scale", 1.0))
                lowered_only = collar_keep & ~mask
                pts[lowered_only] = keep_[lowered_only]          # bury's push-out must not lift the neckline
        steps_[s.name.decode("latin-1", "replace")]['4_collar'] = np.array(pts, float).copy()
        inside_n = 0
        if wrap_on and wrap is not None and not skin:
            pts, ins = neck_inside(s.points, pts, s.triangles, *wrap, rep.get("global_scale", 1.0))
            inside_n = int(ins.sum())
        transplanted = 0
        if collar_anchor is not None and not skin:
            sc_ = rep.get("global_scale", 1.0)
            tp_pts, tw = collar_transplant(s.points, pts, collar_anchor, sc_)
            if (tw > 0).any():
                transplanted = int((tw > 0).sum())
                vis = (tw > 0) & np.isfinite(sky_gap) & (sky_gap >= 0) if sky_gap is not None else (tw > 0)
                fixed, _n = keep_gap(tp_pts, np.where(vis, sky_gap * sc_ if sky_gap is not None else np.inf, np.inf),
                                     sf_body_pts, sf_body_tris, sf_nrm, gap)
                fixed, _n = push_out(fixed, sf_body_pts, sf_nrm, gap, tris=np.asarray(sf_body_tris, int).reshape(-1, 3))
                pts = np.where(vis[:, None], fixed, tp_pts)       # what hid inside Skyrim's neck stays hidden
        neck_stretch = None
        if not skin and sky_clav_z is not None:
            st_ = edge_stretch(s.points, pts, s.triangles, rep.get("global_scale", 1.0),
                               np.asarray(s.points)[:, 2] > sky_clav_z)
            if len(st_):
                neck_stretch = [round(float(np.percentile(st_, q)), 2) for q in (10, 50, 90)]
        if not skin and DETAIL_ROUNDS and len(pts) and not conform:
            # Skyrim's own surface detail back (2026-11-07, owner comparing Saadia's dress with Skyrim's: the bust
            # mangled, the strap's path and the shape over the arm different; checked offline on his debug meshes:
            # the fit's smooth placement plus Skyrim's detail matched Skyrim's bust, lacing and straps). The detail
            # is the Skyrim shape minus its smoothed self, posed by the same bone blend as the points.
            sp_ = np.asarray(s.points, float)
            st_, canon = seam_tris(sp_, s.triangles)
            lap = sp_ - with_seams(smooth_moves(np.zeros_like(sp_), sp_, st_, rounds=DETAIL_ROUNDS), canon)
            posed = blend(sp_ + lap, s.normals, s.bones, s.weights, transforms)[0] - \
                blend(sp_, s.normals, s.bones, s.weights, transforms)[0]
            posed = with_seams(posed, canon)
            new_pts = with_seams(smooth_moves(np.zeros_like(pts), with_seams(pts, canon), st_, rounds=DETAIL_ROUNDS),
                                 canon) + posed
            fixed = skirt_weighted(s.bones, s.weights) | collar_keep
            pts = np.where(fixed[:, None], pts, new_pts)
        steps_[s.name.decode("latin-1", "replace")]['5_detail'] = np.array(pts, float).copy()
        if not skin and FINAL_ROUNDS and len(sf_body_pts) and not conform:
            keep_out = ~sky_hidden
            keep_out &= ~collar_keep
            st2, canon2 = seam_tris(s.points, s.triangles)
            pts = with_seams(final_relax(with_seams(moved_base, canon2), with_seams(pts, canon2), st2, sf_body_pts,
                                         np.asarray(sf_body_tris, int).reshape(-1, 3), sf_nrm,
                                         with_seams(keep_out, canon2), gap=gap), canon2)
        steps_[s.name.decode("latin-1", "replace")]['6_final_relax'] = np.array(pts, float).copy()
        ringed = 0
        if not skin and len(sf_body_pts):
            cen = [np.asarray(sf_world[b_])[:3, 3] for b_ in ("L_Biceps", "R_Biceps") if b_ in sf_world]
            if cen:
                arm_v = np.array([arm_share([(s.bones[b], x) for b, x in vw]) for vw in s.weights])
                rp, ringed = ring_restore(moved_base, pts, s.triangles, cen, arm=arm_v)
                if ringed:
                    vis_ = ~sky_hidden & ~sky_tucked
                    pts, _pp = conform_push(rp, s.triangles, vis_, sf_body_pts, sf_body_tris, sf_nrm, gap,
                                            sky_pts=s.points)
        strapped = 0
        target = np.full(len(pts), gap)
        mask = np.zeros(len(pts), bool)
        if not skin and len(sf_body_pts):
            # sleeves round the top of the upper arm a few mm farther off it (2026-11-08, owner: with the arms down the
            # skin comes through Saadia's sleeve top at the back of the arm by the armpit, "slightly noticed it in the
            # same place in the other outfits")
            share_ = w_arm_share(s.bones, s.weights, sf_world, follows)
            ta, ma = arm_top_gap(pts, share_, sf_world, gap)
            ma &= ~sky_hidden & ~collar_keep
            # not where a sleeve joins the body armour (2026-11-08, verified on Ralof's debug meshes: the gap between
            # his mail sleeves and the tunic grew from 8-14 mm to 13-21 mm when this lift came in, and in game the
            # sleeve no longer met the body under the arm)
            ma &= join_keep(share_, np.asarray(s.points, float)) < 0.5
            target = np.where(ma, np.maximum(target, ta), target)
            mask |= ma
        if not skin and sky_clav_z is not None and len(sf_body_pts) and strap_gap > gap:
            # straps and collars a few mm farther off the skin (2026-11-08, owner's Saadia in game: the halter straps
            # 3-4 mm off the skin in the fit were covered by skin at every slider, also after they took the skin's
            # weights; "straps are still too close to body")
            below = sky_clav_z - np.asarray(s.points)[:, 2]
            target_s, band = strap_target(below, gap, strap_gap)
            if heads is not None:
                # not the collar hugging the neck (2026-11-08, owner: a brown band round Ralof's neck; on his debug
                # meshes the cowl's inner rim, 6-11 cm from the neck's axis, was lifted 8 mm off the neck and the
                # cowl's inside showed through the gap; --strap-gap 0 removed it in game)
                hp_ = np.asarray(heads[1][0], float)
                top_ = hp_[:, 2].max()
                ring_ = hp_[(hp_[:, 2] < top_ - 0.24) & (hp_[:, 2] > top_ - 0.26)]
                if len(ring_):
                    rad = np.hypot(*(pts[:, :2] - ring_[:, :2].mean(0)).T)
                    near_neck = np.clip((rad - STRAP_NECK[0]) / (STRAP_NECK[1] - STRAP_NECK[0]), 0.0, 1.0)
                    target_s = gap + (target_s - gap) * near_neck
            ms = band & ~sky_hidden & ~collar_keep & ~skirt_weighted(s.bones, s.weights)
            target = np.where(ms, np.maximum(target, target_s), target)
            mask |= ms
        if mask.any():
            pts, strapped = lift_to(pts, target, mask, sf_body_pts, sf_body_tris, sf_nrm)
        tucked = 0
        if not skin and sky_gap is not None and len(sf_body_pts) and sky_tucked.any():
            free = sky_tucked & ~sky_hidden & ~collar_keep & ~skirt_weighted(s.bones, s.weights)
            pts, tucked = keep_tucked(pts, sky_gap, free, sf_body_pts, sf_body_tris, sf_nrm,
                                      rep.get("global_scale", 1.0))
        steps_[s.name.decode("latin-1", "replace")]['7_strap_tuck'] = np.array(pts, float).copy()
        smoothed_pushed = 0
        if not skin and SMOOTH_ROUNDS and len(sf_body_pts):
            st3, canon3 = seam_tris(s.points, s.triangles)
            fixed3 = sky_hidden | collar_keep | skirt_weighted(s.bones, s.weights)
            sm, smoothed_pushed = smooth_final(with_seams(moved_base, canon3), with_seams(pts, canon3), st3,
                                               sf_body_pts, np.asarray(sf_body_tris, int).reshape(-1, 3), sf_nrm,
                                               with_seams(fixed3, canon3), gap=gap)
            pts = with_seams(sm, canon3)
            # the last word on smoothness (2026-11-08, owner comparing our renders with Skyrim's: the bodice's top
            # trim, the bust's side outline and the sleeve tops still jagged; smoothing the debug result once more
            # took it out, so the steps that moved single vertices (strap lift, tuck) now run before it)
            if strapped:
                pts, _s2 = lift_to(pts, target, mask, sf_body_pts, sf_body_tris, sf_nrm)
        steps_[s.name.decode("latin-1", "replace")]['8_smooth_final'] = np.array(pts, float).copy()
        faces_lifted = 0
        if not skin and len(sf_body_pts):
            pts, faces_lifted = push_faces_out(pts, s.triangles, sf_body_pts, sf_body_tris, sf_nrm)
        if not skin and sky_gap is not None and len(sf_body_pts) and sky_tucked.any():
            pts, _t2 = keep_tucked(pts, sky_gap, free, sf_body_pts, sf_body_tris, sf_nrm, rep.get("global_scale", 1.0))
        steps_[s.name.decode("latin-1", "replace")]['9_faces_tuck'] = np.array(pts, float).copy()
        rehidden = 0
        if not skin and sky_gap is not None and len(sf_body_pts):
            pts, rehidden = keep_hidden(pts, np.where(sky_hidden, sky_gap, np.inf), sf_body_pts, sf_body_tris, sf_nrm,
                                        rep.get("global_scale", 1.0))
        steps_[s.name.decode("latin-1", "replace")]['10_hidden'] = np.array(pts, float).copy()
        through = 0
        if not skin and len(sf_body_pts):
            # boots and gloves: no toe or finger out through them (checked from the body's side)
            pts, through = skin_through(pts, s.triangles, ends_, sf_body_pts, sf_nrm, gap)
        pts, welded = weld(s.points, pts)
        bad = ~np.isfinite(pts).all(1)
        if len(sf_body_pts):
            lo, hi = sf_body_pts.min(0) - FAR, sf_body_pts.max(0) + FAR
            far = int((((pts < lo) | (pts > hi)).any(1) & ~bad).sum())
        else:
            far = 0
        w = sf_weights(s.bones, s.weights, set(sf_world), follows)
        own = list(w)
        w_head_src = None
        near = 0
        if weight_src is not None and len(pts) and head_weights_all:
            w, near = body_weights_near(pts, w, w_pts, w_nrm, w_w, set(sf_world))
        elif weight_src is not None and len(pts) and sf_body_weights is not None \
                and len(sf_body_weights) == len(sf_body_pts):
            own_w = list(w)
            w, near = body_weights_near(pts, w, sf_body_pts, sf_nrm, sf_body_weights, set(sf_world))
            # where a sleeve meets the body armour Skyrim's own weights, made for that join, are kept, fading to the
            # skin's by JOIN_KEEP[1] (2026-11-08, owner: Ralof's mail sleeve parted from the tunic under the arm with
            # the skin's arm / torso weights, and with them averaged in space the sleeve stood off the arm running)
            kj = join_keep(np.array([arm_share(vw) for vw in own_w]), np.asarray(s.points, float)) if LIMB_MATCH \
                else np.zeros(len(w))
            if (kj > 0).any():
                w = [blend_weights(own_w[i], w[i], kj[i]) if kj[i] > 0 else w[i] for i in range(len(w))]
            wh, _n = body_weights_near(pts, w, w_pts, w_nrm, w_w, set(sf_world))
            w_head_src = wh
        elif sf_body_weights is not None and len(sf_body_weights) == len(sf_body_pts) and len(pts):
            w, near = body_weights_near(pts, w, sf_body_pts, sf_nrm, sf_body_weights, set(sf_world))
        if not skin:
            # skirt plates hang free of the legs: their own (hips + thighs) weights, not the thigh skin's
            skirt_v = np.nonzero(skirt_weighted(s.bones, s.weights))[0]
            grad = skirt_gradient(np.asarray(s.points)[skirt_v], joints) if len(skirt_v) else None
            for k, i in enumerate(skirt_v):
                w[i] = [(b, x) for b, x in grad[k] if b in sf_world] if grad is not None else own[i]
        if not skin and sky_clav_z is not None:
            # above the clavicles the gear keeps its own (Skyrim's) weights: 2026-11-07, owner: Skyrim's cowl sits on
            # the outfit and does not move with the neck or head; with the neck skin's weights its side rose when the
            # head turned
            zz = np.asarray(s.points)[:, 2] - sky_clav_z
            hd = np.full(len(pts), np.inf)
            if heads is not None and not head_weights_all and weight_src is not None:
                hp_ = np.asarray(heads[1][0], float)
                for c0 in range(0, len(pts), 512):
                    q = pts[c0:c0 + 512]
                    hd[c0:c0 + 512] = np.sqrt(((q[:, None, :] - hp_[None, :, :]) ** 2).sum(-1).min(1))
            # gear lying on the skin keeps the skin's weights (2026-11-08, owner's Saadia in game: the halter straps
            # 3-4 mm over the skin in the bind pose were covered by skin at every slider in the standing pose; above
            # the clavicles they had Skyrim's own weights, so with the arms down they moved apart from the skin)
            bd = np.full(len(pts), np.inf)
            if len(sf_body_pts):
                _c, _dep, bd = closest_on_mesh(pts, sf_body_pts, np.asarray(sf_body_tris, int).reshape(-1, 3),
                                               sf_nrm)
            for i in np.nonzero(zz > 0)[0]:
                t = min(1.0, zz[i] / OWN_WEIGHT_BLEND)          # blended in over the first few cm
                t *= float(np.clip((bd[i] - SKIN_HUG[0]) / (SKIN_HUG[1] - SKIN_HUG[0]), 0.0, 1.0))
                # right against the neck the gear keeps the neck skin's weights (2026-11-07, owner: turning the head,
                # the neck came through the back of Farengar's collar trim)
                t *= float(np.clip((hd[i] - HEAD_HUG[0]) / (HEAD_HUG[1] - HEAD_HUG[0]), 0.0, 1.0))
                mix: Dict[str, float] = {}
                for b, x in (w_head_src[i] if w_head_src is not None and hd[i] < HEAD_HUG[1] else w[i]):
                    mix[b] = mix.get(b, 0.0) + (1 - t) * x
                for b, x in own[i]:
                    mix[b] = mix.get(b, 0.0) + t * x
                w[i] = sorted(((b, x) for b, x in mix.items() if x > 0), key=lambda bx: -bx[1])
        if not skin and len(w) == len(s.points):
            # separate parts that meet (a sleeve and the tunic) share their weights at the join, so they bend together
            # (2026-11-08, owner: with the sleeve reattached, a sliver of armpit skin still showed between Ralof's
            # mail sleeve and the tunic when aiming; the bind-pose gap was at Skyrim's, the two sides took different
            # skin weights)
            w = join_weights(np.asarray(s.points, float), s.triangles, w)
        shapes.append(HairShape(s.name, pts, nrm, np.zeros_like(nrm), list(s.uvs), list(s.triangles), w, -1, -1, -1,
                                colors=[(255, 255, 255, 255)] * len(pts)))
        rep["shapes"][s.name.decode("latin-1", "replace")] = {
            "vertices": int(len(pts)), "skin_piece": skin, "pushed_out": pushed,
            "max_body_shift_mm": float(np.linalg.norm(shift, axis=1).max() * 1000) if len(shift) else 0.0,
            "not_finite": int(bad.sum()), "far_outside": far,
            "box_m": [np.nanmin(pts, 0).round(3).tolist(), np.nanmax(pts, 0).round(3).tolist()] if len(pts) else [],
            "unweighted": sum(1 for x in w if not x), "bones": sorted({b for x in w for b, _ in x}),
            "body_weighted": near, "covered": covered, "pulled_in": pulled, "welded": welded,
            "chin_lowered": lowered, "chin_drop_mm": round(drop * 1000, 1),
            "neck_wrapped": wrapped, "neck_wrap_mm": round(wrap_max * 1000, 1),
            "buried": buried, "inside_neck": inside_n, "faces_lifted": faces_lifted, "rehidden": rehidden, "tucked": tucked, "smoothed_pushed": smoothed_pushed, "armholes_restored": ringed, "skin_through": through, "strapped": strapped, "collar_transplanted": transplanted,
            "skirt_hung": hung,
            "skirt_vertices": int(len(skirt_v)) if not skin else 0,
            "collar_drop_mm": collar_mm, "neck_steps": neck_why, "neck_stretch": neck_stretch,
            "draped": draped, "drape_mm": round(drape_max * 1000, 1),
            "top_bones": top_bones(s.points, w),
            "gaps_mm": gap_report(s.points, sky_gap, pts, sf_body_pts, sf_body_tris, sf_nrm) if (
                sky_gap is not None and len(sf_body_pts) and not skin) else {}}
    return FitResult(shapes, rep)


SHARE_RADIUS = 0.035   # m: the arm share averaged over gear points this close (across separate parts too)


JOIN_KEEP = (0.03, 0.07)   # m from the arm / torso join of the gear's own weights: own weights, fading to skin's


def join_keep(share: np.ndarray, pts: np.ndarray, keep=JOIN_KEEP, chunk: int = 512) -> np.ndarray:
    """Per gear vertex, how much of its own (Skyrim) weights to keep: 1 within keep[0] of a vertex whose own arm share
    is between 0.05 and 0.95 or of the boundary between arm and torso vertices (closer than 1.5 cm across), 0 past
    keep[1]."""
    p = np.asarray(pts, float)
    sh = np.asarray(share, float)
    arm, tor = sh >= 0.95, sh <= 0.05
    seam = ~arm & ~tor
    if arm.any() and tor.any():
        pa, pt = p[arm], p[tor]
        for c in range(0, len(pa), chunk):
            d2 = ((pa[c:c + chunk, None, :] - pt[None]) ** 2).sum(-1).min(1)
            idx = np.nonzero(arm)[0][c:c + chunk]
            seam[idx[d2 < 0.015 ** 2]] = True
    out = np.zeros(len(p))
    if not seam.any():
        return out
    sp = p[seam]
    for c in range(0, len(p), chunk):
        d = np.sqrt(((p[c:c + chunk, None, :] - sp[None]) ** 2).sum(-1).min(1))
        out[c:c + chunk] = np.clip((keep[1] - d) / (keep[1] - keep[0]), 0.0, 1.0)
    return out


def blend_weights(a, b, t: float) -> list:
    """t * a + (1 - t) * b of two [(bone, w)] lists, top MAX_WEIGHTS, renormalised."""
    acc: Dict[str, float] = {}
    for vw, f in ((a, t), (b, 1 - t)):
        for bn_, x in vw:
            acc[bn_] = acc.get(bn_, 0.0) + f * x
    top = sorted(acc.items(), key=lambda kv: -kv[1])[:MAX_WEIGHTS]
    tot = sum(x for _b, x in top)
    return [(bn_, x / tot) for bn_, x in top if x > 0] if tot > 0 else list(a)


def smooth_share_near(share: np.ndarray, pts, radius: float = SHARE_RADIUS, chunk: int = 512) -> np.ndarray:
    """A per-vertex value averaged (Gaussian) over the gear's points within about radius, whether or not the mesh
    joins them (2026-11-08, owner: a gap under Ralof's arm where the mail sleeve meets the tunic, both in one shape
    but separate parts: Skyrim's arm share jumps from ~0 to ~1 across the join, the mesh smoothing did not cross it,
    so the sleeve took the arm's skin weights and the tunic the torso's and they moved apart)."""
    p = np.asarray(pts, float)
    x = np.asarray(share, float)
    out = np.empty(len(p))
    for c in range(0, len(p), chunk):
        d2 = ((p[c:c + chunk, None, :] - p[None]) ** 2).sum(-1)
        w = np.exp(-d2 / (radius / 2) ** 2) * (d2 < radius ** 2)
        out[c:c + chunk] = (w @ x) / np.maximum(w.sum(1), 1e-12)
    return out


def smooth_share(share: np.ndarray, rest, tris, rounds: int = 8) -> np.ndarray:
    """A per-vertex value averaged with its neighbours (UV seams joined) (2026-11-08, owner: a seam across the
    Stormcloak sleeve after the arm / torso weight split; where Skyrim's arm share jumps between neighbours they took
    skin weights from different limbs)."""
    t = np.asarray(tris, int).reshape(-1, 3)
    if not len(t):
        return share
    st, canon = seam_tris(np.asarray(rest, float), t)
    e = np.unique(np.sort(np.concatenate([st[:, [0, 1]], st[:, [1, 2]], st[:, [2, 0]]]), 1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(share)).astype(float)
    x = with_seams(np.asarray(share, float), canon)
    for _ in range(rounds):
        acc = x.copy()
        np.add.at(acc, e[:, 0], x[e[:, 1]])
        np.add.at(acc, e[:, 1], x[e[:, 0]])
        x = acc / (1 + deg)
    return with_seams(x, canon)


# limb-matched skin weights and body offsets (sleeves from the arm, the rest from the torso): OFF by default
# (2026-11-08, owner: Ralof's mail sleeves stood clear of the tunic in game with it, "this was NOT an issue before";
# the 11:38 build without it was fine). gear_fit --limb-match turns it on.
LIMB_MATCH = False
ARM_MIX = (0.2, 0.8)   # own arm share: torso skin weights at or under the first, arm skin weights at or over the second
ARM_BONES = ("arm", "elbow", "bicep", "forearm", "wrist", "hand", "deltoid", "finger", "thumb", "pinky", "index",
             "middle", "ring", "upperarm", "shoulder")


def arm_share(vw) -> float:
    """The share of a vertex's weights [(bone name, w)] on arm bones (upper arm down to the fingers)."""
    tot = sum(x for _b, x in vw)
    arm = sum(x for b, x in vw if any(k in str(b).lower() for k in ARM_BONES) and "clavicle" not in str(b).lower())
    return arm / tot if tot > 0 else 0.0


def body_weights_near(pts: np.ndarray, own, body_pts: np.ndarray, body_nrm: np.ndarray, body_w, bones,
                      near=NEAR_WEIGHTS, arm_s=None, limb: bool = None) -> Tuple[list, int]:
    """Gear lying on the body takes the nearest body vertex's weights (fully within near[0], blended to its own by
    near[1]), so it bends exactly like the skin under it (2026-11-06, Ralof running: boot heels and the Starfield
    heel moved apart with Skyrim's own weights)."""
    _d, dist, idx = nearest_surface(pts, body_pts, body_nrm)
    # a sleeve takes the arm's skin weights, not the chest's or the back's next to the armpit (2026-11-08, owner:
    # Saadia's sleeve tops "give out" and fold at the front of the armpit with the arms down, smooth in the bind
    # pose); and gear that Skyrim weights partly to the arm (an armhole's rim) mixes the arm's and the torso's skin
    # weights the same way (2026-11-08, owner: the iron cuirass's armhole tore at the armpit when aiming; its rim
    # had only the torso's): the nearest arm vertex and the nearest torso vertex, mixed by the gear's own arm share
    raw_s = np.array([arm_share(vw) for vw in own]) if arm_s is None else np.asarray(arm_s, float)
    own_s = np.clip((raw_s - ARM_MIX[0]) / (ARM_MIX[1] - ARM_MIX[0]), 0.0, 1.0)
    if LIMB_MATCH if limb is None else limb:
        body_arm = np.array([arm_share(bw) > 0.5 for bw in body_w])
    else:
        # off: the nearest skin vertex, whatever limb it is on (not worked out per body vertex only to be dropped:
        # 2026-11-30, a third of this function's time)
        body_arm = np.zeros(len(body_w), bool)
    mix_idx = None
    if body_arm.any() and not body_arm.all():
        bpa, bna = np.asarray(body_pts, float), np.asarray(body_nrm, float)
        ia, it_ = np.nonzero(body_arm)[0], np.nonzero(~body_arm)[0]
        _d1, da, ja = nearest_surface(np.asarray(pts, float), bpa[ia], bna[ia])
        _d2, dt, jt = nearest_surface(np.asarray(pts, float), bpa[it_], bna[it_])
        mix_idx = (ia[ja], it_[jt])
        dist = own_s * da + (1 - own_s) * dt
    t = np.clip((dist - near[0]) / max(near[1] - near[0], 1e-6), 0.0, 1.0)
    out, n = [], 0
    for v, vw in enumerate(own):
        if mix_idx is not None:
            acc_: Dict[str, float] = {}
            for src, share in ((mix_idx[0][v], own_s[v]), (mix_idx[1][v], 1 - own_s[v])):
                if share > 0:
                    for b, x in body_w[src]:
                        acc_[b] = acc_.get(b, 0.0) + share * x
            bw = [(b, x) for b, x in acc_.items() if b in bones]
        else:
            bw = [(b, x) for b, x in body_w[idx[v]] if b in bones]
        if t[v] >= 1.0 or not bw:
            out.append(vw)
            continue
        acc: Dict[str, float] = {}
        for b, x in bw:
            acc[b] = acc.get(b, 0.0) + (1.0 - t[v]) * x
        for b, x in vw:
            acc[b] = acc.get(b, 0.0) + t[v] * x
        top = [(b, float(x)) for b, x in sorted(acc.items(), key=lambda kv: -kv[1])[:MAX_WEIGHTS] if x > 1e-6]
        tot = sum(x for _b, x in top)
        out.append([(b, x / tot) for b, x in top] if tot > 0 else vw)
        n += 1
    return out, n


def mesh_frame(body_binds: Dict[str, tuple], sf_world: Dict[str, np.ndarray]) -> np.ndarray:
    """4x4 body mesh space -> skeleton space: world @ bind, the same for every bone of the game's body (median)."""
    ms = []
    for b, (_sp, rot, trans, scale) in body_binds.items():
        if b in sf_world:
            m = np.eye(4)
            m[:3, :3] = np.array(rot, float).reshape(3, 3) * float(scale or 1.0)
            m[:3, 3] = trans
            ms.append(sf_world[b] @ m)
    if not ms:
        raise ValueError("no body bone in the skeleton")
    return np.median(np.stack(ms), axis=0)


def skeleton_binds(bones, sf_world: Dict[str, np.ndarray], frame: np.ndarray, shapes=(),
                   body_binds: Optional[Dict[str, tuple]] = None) -> Dict[str, tuple]:
    """{bone: (sphere, rot 9, trans 3, scale)}: bind = inverse(rest world) @ frame, the game body's convention; the
    sphere (bone space) around the vertices weighted to the bone, from shapes given in mesh space.
    body_binds: the game body's own binds, used for every bone the body has (2026-11-19, verified on the owner's staged
    Hilde / Gerdur / Ysolda dresses: the skin piece carries the body's binds since 2026-11-07 and the dresses these,
    which differ on the arm bones - Biceps 22 mm / 3.7 deg, Biceps_Twist1, Forearm, Wrist_Twist 13-14 mm - so in game
    the skin, and the body, are drawn 9-14 mm from where the fit put them; through the tight shoulders of Hilde's and
    Gerdur's dresses, not Ysolda's looser one). Bones the body lacks keep the skeleton's."""
    out = {}
    for b in bones:
        if body_binds and b in body_binds:
            _sp, rot, trans, scale = body_binds[b]
            bind = np.eye(4)
            bind[:3, :3] = np.array(rot, float).reshape(3, 3) * float(scale or 1.0)
            bind[:3, 3] = trans
        else:
            bind = np.linalg.inv(sf_world[b]) @ frame
        pts = [np.asarray(sh.positions[k]) for sh in shapes for k, vw in enumerate(sh.weights)
               if any(x == b for x, _w in vw)]
        if pts:
            loc = np.array(pts) @ bind[:3, :3].T + bind[:3, 3]
            c = (loc.min(0) + loc.max(0)) / 2
            r = float(np.linalg.norm(loc - c, axis=1).max())
        else:
            c, r = np.zeros(3), 0.0
        if body_binds and b in body_binds:
            _sp, rot, trans, scale = body_binds[b]
            out[b] = (tuple(map(float, c)) + (r,), tuple(map(float, rot)), tuple(map(float, trans)), float(scale or 1.0))
        else:
            out[b] = (tuple(map(float, c)) + (r,), tuple(map(float, bind[:3, :3].reshape(9))),
                      tuple(map(float, bind[:3, 3])), 1.0)
    return out


def to_mesh_space(shapes: List[HairShape], frame: np.ndarray) -> List[HairShape]:
    inv = np.linalg.inv(frame)
    out = []
    for sh in shapes:
        p = np.asarray(sh.positions) @ inv[:3, :3].T + inv[:3, 3]
        n = np.asarray(sh.normals) @ inv[:3, :3].T
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        out.append(HairShape(sh.name, p, n, sh.tangents, sh.uvs, sh.triangles, sh.weights, -1, -1, -1,
                             colors=sh.colors))
    return out


def morph_path(nif_rel: str, shape_name: str) -> str:
    """Where the game looks for a worn shape's body-slider morphs (verified 2026-11-06 from the vanilla layout:
    meshes/morphs/<NIF path below meshes, no .nif>/chargen/<shape name, lower case, no ':N'>/morph.dat)."""
    stem = nif_rel.replace("\\", "/").lower()
    stem = stem[len("meshes/"):] if stem.startswith("meshes/") else stem
    stem = stem[:-4] if stem.endswith(".nif") else stem
    shape = shape_name.split(":")[0].lower()
    return f"meshes/morphs/{stem}/chargen/{shape}/morph.dat"


def morph_deltas(points: np.ndarray, body_pts: np.ndarray, body_morph, k: int = 4, chunk: int = 256):
    """({key: {vertex: delta}}, {key: {vertex: (colour, normal, tangent)}}) for gear points (body mesh space): the
    inverse-distance blend of the k nearest body vertices' slider deltas, the packed words of the nearest one."""
    keys = list(body_morph.keys)
    nb = len(body_pts)
    dense = {key: np.zeros((nb, 3)) for key in keys}
    for key in keys:
        for v, d in body_morph.deltas[key].items():
            if v < nb:
                dense[key][v] = d
    out = {key: {} for key in keys}
    extra = {key: {} for key in keys}
    bb = (body_pts * body_pts).sum(1)
    for c in range(0, len(points), chunk):
        q = points[c:c + chunk]
        d2 = (q * q).sum(1)[:, None] + bb[None, :] - 2.0 * q @ body_pts.T
        kk = min(k, nb)
        idx = np.argpartition(d2, kk - 1, axis=1)[:, :kk]
        d = np.sqrt(np.maximum(np.take_along_axis(d2, idx, 1), 0.0))
        # inverse squared distance over 4 (was 6, linear): the skin right under the gear dominates, so it grows as
        # much as that skin (2026-11-07, owner: Saadia's sleeve band sank into the arm on heavy bodies)
        w = 1.0 / np.maximum(d, 1e-3) ** 2
        w /= w.sum(1, keepdims=True)
        near = idx[np.arange(len(q)), np.argmin(d, axis=1)]
        for key in keys:
            blend = (w[:, :, None] * dense[key][idx]).sum(1)
            ex = body_morph.extra[key]
            for j in np.nonzero(np.abs(blend).max(1) > 1e-5)[0].tolist():
                out[key][c + j] = tuple(blend[j].tolist())
                extra[key][c + j] = ex.get(int(near[j]), sfmorph.NEUTRAL_EXTRA)
    return out, extra
