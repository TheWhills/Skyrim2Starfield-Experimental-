"""Retarget a decoded Skyrim clip (skyrimhkx.decode_clip) onto the Starfield human skeleton (skeletonmap table).

Method (world-space rotation deltas): for every frame, each Skyrim bone's world rotation relative to its own rest
world rotation (the delta D = W(f) * W_rest^-1) is applied to the mapped Starfield bone's rest world rotation; Starfield
local rotations follow from the parents. Bone lengths stay Starfield's (local translations = Starfield rest), so
proportions never stretch; only COM / Root move, by the Skyrim COM's offset from rest scaled by the leg-length ratio.
The two rest poses face the same way (both A-poses, +Y forward, +Z up, left = -X; verified on BodySlide's reference
skeletons), but their limbs do not point the same way (upper arms 16 deg, fingers up to 46 deg apart, hands rolled 13.5
deg): each driven bone's Starfield rest is first swung onto the Skyrim bone's rest direction (rest_alignment; hands also
rolled by the knuckle line), so limbs point exactly where Skyrim's do (verified on 1hm_attackright: arm, forearm, hand,
finger directions within 0.02 deg every frame). The weapon is held with the vanilla Starfield grip (skeletonmap.GRIP).

Conventions (verified 2026-10-19): quaternions (x, y, z, w); world = parent_world * local (t rotated by the parent);
Skyrim .hkx reference pose FK reproduces the Skyrim .nif skeleton's joints within 4e-5 units; .nif rotation matrices,
used as stored (v' = R v), equal the .hkx reference quaternions within 5e-5.

SPLIT (Skyrim Spine1 -> C_Spine1 + C_Spine2): cumulative weights blend from the nearest driven ancestor's delta to the
source's. WORLD bones (WEAPON, WeaponLeft, hand IK targets): keep their rest offset from the Starfield wrist, turned by
the Skyrim source bone's delta. DERIVED / REST / unmapped: Starfield rest local transform.
"""
import math
import struct
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import nif, skeletonmap as M

SKYRIM_M_PER_UNIT = 0.0142875


# ------------------------------------------------------------------------------------------------- quaternions
def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], axis=-1)


def qinv(q):
    return q * np.array([-1.0, -1.0, -1.0, 1.0])


def qrot(q, v):
    u, w = q[..., :3], q[..., 3:4]
    return v + 2.0 * np.cross(u, np.cross(u, v) + w * v)


def qslerp(a, b, t: float):
    d = np.sum(a * b, axis=-1, keepdims=True)
    b = np.where(d < 0, -b, b)
    d = np.abs(d)
    lin = d > 0.9995
    th = np.arccos(np.clip(d, -1.0, 1.0))
    s = np.sin(th)
    s = np.where(s == 0, 1.0, s)
    wa = np.where(lin, 1.0 - t, np.sin((1.0 - t) * th) / s)
    wb = np.where(lin, t, np.sin(t * th) / s)
    out = wa * a + wb * b
    return out / np.linalg.norm(out, axis=-1, keepdims=True)


def mat_to_quat(m) -> tuple:
    m = np.asarray(m, dtype=float).reshape(3, 3)
    tr = m.trace()
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        return ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s)
    i = int(np.argmax(np.diag(m)))
    if i == 0:
        s = math.sqrt(1 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        return (0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
    if i == 1:
        s = math.sqrt(1 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        return ((m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
    s = math.sqrt(1 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
    return ((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s)


# ------------------------------------------------------------------------------------------------- rigs
class Rig:
    """names, parents (index, -1 = root; parents come before children), rest local t (B, 3) and q (B, 4)."""

    def __init__(self, names: List[str], parents: List[int], t, q):
        order = _topological(parents)
        if order != list(range(len(names))):                 # renumber so parents precede children
            remap = {old: new for new, old in enumerate(order)}
            names = [names[i] for i in order]
            parents = [remap[parents[i]] if parents[i] >= 0 else -1 for i in order]
            t = np.asarray(t, float)[order]
            q = np.asarray(q, float)[order]
        self.names, self.parents = list(names), list(parents)
        self.t, self.q = np.asarray(t, float), np.asarray(q, float)
        self.index = {n: i for i, n in enumerate(self.names)}

    def fk(self, lt, lq):
        """World (t, q) from local arrays shaped (..., B, 3) / (..., B, 4)."""
        wt, wq = np.empty_like(lt), np.empty_like(lq)
        for i, p in enumerate(self.parents):
            if p < 0:
                wt[..., i, :], wq[..., i, :] = lt[..., i, :], lq[..., i, :]
            else:
                wq[..., i, :] = qmul(wq[..., p, :], lq[..., i, :])
                wt[..., i, :] = wt[..., p, :] + qrot(wq[..., p, :], lt[..., i, :])
        return wt, wq

    def rest_world(self):
        return self.fk(self.t, self.q)


def hold_rest_rotation(rig: "Rig", lt, lq, bones=()):
    """Locals in which the named bones keep their rest rotation relative to the root (character space) on every frame;
    every bone's world position and every other bone's world rotation are unchanged (their locals absorb the turn),
    so the pose looks the same. See skeletonmap.HOLD_REST_ROTATION."""
    lt, lq = np.asarray(lt, float), np.asarray(lq, float)
    hold = [rig.index[b] for b in bones if b in rig.index and rig.parents[rig.index[b]] >= 0]
    if not hold:
        return lt, lq
    wt, wq = rig.fk(lt, lq)
    rt, rq = rig.rest_world()
    root = next(i for i, p in enumerate(rig.parents) if p < 0)
    for i in hold:
        wq[:, i] = qmul(wq[:, root], np.broadcast_to(qmul(qinv(rq[root]), rq[i]), wq[:, root].shape))
    out_t, out_q = lt.copy(), lq.copy()
    for i, p in enumerate(rig.parents):
        if p >= 0:
            inv = qinv(wq[:, p])
            out_q[:, i] = qmul(inv, wq[:, i])
            out_t[:, i] = qrot(inv, wt[:, i] - wt[:, p])
    return out_t, out_q


def copy_world(rig: "Rig", lt, lq, pairs) -> tuple:
    """Locals in which each bone of pairs {bone: source} has the source's world transform on every frame; the bone's
    children keep their world transforms. See skeletonmap.WEAPON_FOLLOWERS."""
    lt, lq = np.asarray(lt, float), np.asarray(lq, float)
    todo = [(rig.index[b], rig.index[s]) for b, s in pairs.items() if b in rig.index and s in rig.index
            and rig.parents[rig.index[b]] >= 0]
    if not todo:
        return lt, lq
    wt, wq = rig.fk(lt, lq)
    for b, s in todo:
        wt[:, b], wq[:, b] = wt[:, s], wq[:, s]
    out_t, out_q = lt.copy(), lq.copy()
    changed = {b for b, _s in todo}
    for i, p in enumerate(rig.parents):
        if p >= 0 and (i in changed or p in changed):
            inv = qinv(wq[:, p])
            out_q[:, i] = qmul(inv, wq[:, i])
            out_t[:, i] = qrot(inv, wt[:, i] - wt[:, p])
    return out_t, out_q


def qmirror_x(q):
    """The rotation S R S for S = diag(-1, 1, 1): the same turn seen in a mirror across the YZ plane (left <-> right)."""
    return np.asarray(q, float) * np.array([1.0, -1.0, -1.0, 1.0])


# Half a turn about a Skyrim weapon node's +Y (the blade). First person (retarget): Skyrim's 1st-person clips turn the
# left weapon node half a turn about the blade in some clips and not others (a blade looks the same either way):
# dw1hm1hmidle holds Shield so the left fist mirrors the right, dw_sprintforwardsword / the turns / most attacks so a
# hand aiming it turns 178 deg from Skyrim's own left hand (the right hand stays within 25 deg in every clip).
BLADE_HALF_ROLL = np.array([0.0, 1.0, 0.0, 0.0])


def mirror_grip(t, q, right_rest_q, left_rest_q):
    """A grip (offset t, rotation q in the right hand's frame) mirrored onto the left hand: the left hand holds its
    object as the mirror image of the right hand's. The two hands' rest frames need not be mirror images of each other
    (Starfield's wrists are not: their local axes differ by a fixed turn F, L_rest = mirror(R_rest) * F, which is
    taken out). Returns (t, q) in the left hand's frame."""
    F = qmul(qinv(qmirror_x(right_rest_q)), np.asarray(left_rest_q, float))
    t_l = qrot(qinv(F), np.array(t, float) * np.array([-1.0, 1.0, 1.0]))
    q_l = qmul(qinv(F), qmirror_x(q))
    return t_l, q_l / np.linalg.norm(q_l)


def _rotation_between(a, b):
    """(F, 4) shortest rotations taking direction a onto direction b (both (F, 3))."""
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    c = np.cross(a, b)
    d = np.sum(a * b, axis=-1, keepdims=True)
    q = np.concatenate([c, 1.0 + d], axis=-1)
    flip = (1.0 + d[..., 0]) < 1e-8                           # opposite: any axis perpendicular to a
    if np.any(flip):
        perp = np.cross(a[flip], np.array([1.0, 0.0, 0.0]))
        small = np.linalg.norm(perp, axis=-1) < 1e-6
        perp[small] = np.cross(a[flip][small], np.array([0.0, 1.0, 0.0]))
        q[flip] = np.concatenate([perp, np.zeros((perp.shape[0], 1))], axis=-1)
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def _arm_turn(q_upper, upper, fore, upper_new, hinge_new):
    """(F, 4) world turns of an upper arm (world rotations q_upper, directions upper, its forearm's fore) taking its
    direction onto upper_new and its elbow hinge axis onto hinge_new (both (F, 3)). The hinge axis is read in the upper
    arm's own axes, averaged over the frames where the elbow bends more than 15 deg (all frames if none)."""
    un = upper / np.maximum(np.linalg.norm(upper, axis=-1, keepdims=True), 1e-12)
    fn = fore / np.maximum(np.linalg.norm(fore, axis=-1, keepdims=True), 1e-12)
    n = np.cross(un, fn)
    sin = np.linalg.norm(n, axis=-1)
    bent = sin > np.sin(np.radians(15))
    use = bent if np.any(bent) else np.ones_like(bent)
    h_local = qrot(qinv(q_upper[use]), n[use] / np.maximum(sin[use], 1e-12)[:, None]).mean(axis=0)
    hinge_old = qrot(q_upper, np.broadcast_to(h_local, upper.shape))

    def frame(x, y):
        x = x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
        y = y - np.sum(y * x, axis=-1, keepdims=True) * x
        y = y / np.maximum(np.linalg.norm(y, axis=-1, keepdims=True), 1e-12)
        return np.stack([x, y, np.cross(x, y)], axis=-1)                # columns
    m = frame(upper_new, hinge_new) @ np.swapaxes(frame(upper, hinge_old), -1, -2)
    q = np.array([mat_to_quat(k) for k in m])
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def _rate_limited_side(side, axis, max_rad):
    """(F, 3) unit directions across the lines `axis` (F, 3, unit): frame by frame the previous one, put across the
    new line, turned toward `side` about it by at most max_rad."""
    out = np.empty_like(side)
    prev = None
    for f in range(len(side)):
        a = axis[f]
        want = side[f] - np.dot(side[f], a) * a
        want = want / max(np.linalg.norm(want), 1e-12)
        if prev is None:
            cur = want
        else:
            p = prev - np.dot(prev, a) * a
            pn = np.linalg.norm(p)
            if pn < 1e-9:
                cur = want
            else:
                p = p / pn
                ang = np.arctan2(np.dot(np.cross(p, want), a), np.dot(p, want))
                st = float(np.clip(ang, -max_rad, max_rad))
                cur = p * np.cos(st) + np.cross(a, p) * np.sin(st)
        out[f] = cur
        prev = cur
    return out


# camera_anchor with follow_forearm: the elbow's side from Skyrim's bend plane (its elbow hinge axis), not from where
# its forearm points
FOLLOW_PLANE = True
# camera_anchor with follow_forearm: the collarbone turns at most this far to put the shoulder where Skyrim's sits
# against the camera (None: left as the clip has it)
SHOULDER_TURN_MAX_DEG = 45.0
# camera_anchor with follow_forearm: from Skyrim's bend plane the elbow's side swings at most this far about the reach
# line toward the side that points the forearm as Skyrim's (None: the plane alone)
FOLLOW_DIR_MAX_DEG = 60.0


def _side_angle(a, b, axis):
    """(F,) signed angles (radians) about `axis` (F, 3, unit) from a's part across it to b's."""
    a = a - np.sum(a * axis, axis=-1, keepdims=True) * axis
    b = b - np.sum(b * axis, axis=-1, keepdims=True) * axis
    return np.arctan2(np.sum(np.cross(a, b) * axis, axis=-1), np.sum(a * b, axis=-1))


def _axis_angle(axis, ang):
    """(F, 4) rotations by ang (F,) radians about axis (F, 3, unit)."""
    h = np.asarray(ang)[..., None] / 2
    return np.concatenate([axis * np.sin(h), np.cos(h)], axis=-1)


# camera_anchor with follow_forearm: the most the elbow's side may swing about the reach line per frame (two_bone_ik)
POLE_TURN_MAX_DEG = 25.0


def two_bone_ik(rig: "Rig", lt, lq, upper: str, lower: str, end: str, target, pole=None,
                pole_turn_max_deg: Optional[float] = None):
    """Locals in which `end` (the wrist) reaches the world positions `target` (F, 3) by turning `upper` (upper arm)
    and `lower` (forearm), elbow kept in its current bend plane, the end bone's world rotation unchanged (the hand
    keeps its orientation) and every other bone untouched. Targets out of reach are approached as far as the arm goes.
    pole (F, 3) world points: the elbow goes on their side of the reach line instead (the swivel about it);
    pole_turn_max_deg: that side swings about the reach line at most this much per frame.
    Returns (lt, lq, per-frame distance left in metres)."""
    lt, lq = np.asarray(lt, float).copy(), np.asarray(lq, float).copy()
    iu, il, ie = rig.index[upper], rig.index[lower], rig.index[end]
    wt, wq = rig.fk(lt, lq)
    a, b, c = wt[:, iu], wt[:, il], wt[:, ie]
    T = np.asarray(target, float)
    l1 = np.linalg.norm(b - a, axis=-1)
    l2 = np.linalg.norm(c - b, axis=-1)
    at = T - a
    d_raw = np.linalg.norm(at, axis=-1)
    d = np.clip(d_raw, np.abs(l1 - l2) + 1e-6, l1 + l2 - 1e-6)
    u = at / np.maximum(d_raw, 1e-9)[:, None]
    ab = b - a
    perp = ab - np.sum(ab * u, axis=-1, keepdims=True) * u          # keep the elbow on its side of the reach line
    if pole is not None:                                             # or put it on the pole's side
        pv = np.asarray(pole, float) - a
        pp = pv - np.sum(pv * u, axis=-1, keepdims=True) * u
        ok = np.linalg.norm(pp, axis=-1) > 1e-6
        perp = np.where(ok[:, None], pp, perp)
        if pole_turn_max_deg is not None and len(perp) > 1:
            # the elbow's side swings about the reach line at most pole_turn_max_deg per frame toward the pole's: the
            # pole crossed the line and its side flipped half a turn between two frames (owner, game 25: "the right
            # arm is like bending when it swings"; the forearm spun up to 155 deg in one frame)
            perp = _rate_limited_side(perp, u, np.radians(pole_turn_max_deg))
    pn = np.linalg.norm(perp, axis=-1)
    weak = pn < 1e-6
    if np.any(weak):
        alt = np.cross(u[weak], np.array([0.0, 0.0, 1.0]))
        perp[weak] = alt
        pn[weak] = np.linalg.norm(alt, axis=-1)
    perp = perp / np.maximum(pn, 1e-9)[:, None]
    x = (l1 ** 2 - l2 ** 2 + d ** 2) / (2 * d)
    h = np.sqrt(np.maximum(l1 ** 2 - x ** 2, 0.0))
    b_new = a + u * x[:, None] + perp * h[:, None]
    if pole is not None:
        # the upper arm turned so its direction and its elbow hinge axis land on the new ones (the hinge axis read
        # in the upper arm's own axes, so it is defined for a straight arm too). The shortest turn of the elbow went
        # undefined when the new side lay opposite the old one (owner, game 25, "the right arm is like bending when it
        # swings": the right forearm spun 79 deg in one frame of the left swing, Skyrim's 4)
        r1 = _arm_turn(wq[:, iu], b - a, c - b, b_new - a, np.cross(perp, u))
    else:
        r1 = _rotation_between(b - a, b_new - a)
    q_upper = qmul(r1, wq[:, iu])
    c1 = a + qrot(r1, c - a)
    reach = a + u * d[:, None]
    r2 = _rotation_between(c1 - b_new, reach - b_new)
    q_lower = qmul(r2, qmul(r1, wq[:, il]))
    pu, pl = rig.parents[iu], rig.parents[il]
    pw_q = wq[:, pu] if pu >= 0 else np.tile([0.0, 0.0, 0.0, 1.0], (len(T), 1))
    lq[:, iu] = qmul(qinv(pw_q), q_upper)
    lq[:, il] = qmul(qinv(q_upper), q_lower) if pl == iu else qmul(qinv(rig.fk(lt, lq)[1][:, pl]), q_lower)
    wt2, wq2 = rig.fk(lt, lq)
    pe = rig.parents[ie]
    lq[:, ie] = qmul(qinv(wq2[:, pe]), wq[:, ie])                    # the hand keeps its world rotation
    wt3, _ = rig.fk(lt, lq)
    return lt, lq, np.linalg.norm(wt3[:, ie] - T, axis=-1)


# First person (docs/magic/README.md "First person"): each game's 1st-person skeleton carries the camera as a bone
# (verified 2026-12-10 on the files: Skyrim's skeletonfirst.hkx "Camera1st [Cam1]" at 1.722 m, axes as the root's;
# Starfield's _1stperson skeleton.nif "Camera" at 1.67 m, x right, y up, z back, looking down -z). What the player sees
# of the arms is where the hands sit relative to that bone. Starfield's vanilla fists idle holds R_Wrist 0.175 m right,
# 0.13 m down, 0.333 m in front of it, which is where the owner's in-game log put the 1st-person wrist (right +0.17,
# forward +0.33, up 1.54 m), so the 1st-person bones' world positions are where the arms are drawn.
FIRST_PERSON_CAMERAS = ("Camera1st [Cam1]", "Camera")                 # (Skyrim, Starfield)
FIRST_PERSON_ARMS = (("NPC R Hand [RHnd]", "R_Biceps", "R_Forearm", "R_Wrist"),
                     ("NPC L Hand [LHnd]", "L_Biceps", "L_Forearm", "L_Wrist"))


# camera_anchor: the most the arm's re-aim may add to the wrist's bend (degrees); past it the hand rides with the
# forearm. Why (owner, game 20, 2026-12-11: the right wrist folded back at the end of attack A): with view_back the
# re-aimed arm kept the hand's world turn and bent the wrist to 124 deg (Skyrim's own clip: 61; without view_back: 71).
WRIST_BEND_MARGIN_DEG = 15.0
# First person (retarget): the wrist bends at most this much more than following Skyrim's hand would (degrees), both
# when the hand is turned to aim the blade and when camera_anchor re-aims the arm. Why (owner, game 21: the left wrist
# folded back at the end of the left swing): dw1hm1hm_attackright's left wrist peaked at 134 deg (following Skyrim's
# hand: 99; Skyrim's own: 95), +20 from aiming the blade, +15 from the re-aimed arm.
FP_WRIST_OVER_SKYRIM_DEG = 10.0
# First person with follow_forearm (camera_anchor puts the elbow so the forearm points as Skyrim's): the most a wrist
# bends (degrees), in place of WRIST_BEND_MARGIN_DEG / FP_WRIST_OVER_SKYRIM_DEG in camera_anchor. Why (owner, game 23,
# bare arms: "it stops following through and starts bending and twisting"): those limits held the hand back 95-106 deg
# off Skyrim's aim in the swings; with the forearm following, only the left swing (96) and the right wrist in
# dw1hm1hm_powerattack (124) bend past 85.
FP_WRIST_BEND_MAX_DEG = 85.0


def wrist_bend_deg(local_q, rest_q, rest_t):
    """(F,) bend of a hand against its rest seat in the forearm, the roll about the forearm's long axis (the hand's rest
    offset rest_t) left out: the swing part of rest^-1 * local in forearm axes."""
    q = np.asarray(local_q, float)
    d = qmul(np.broadcast_to(qinv(rest_q), q.shape), q)
    d = qmul(qmul(np.broadcast_to(rest_q, q.shape), d), np.broadcast_to(qinv(rest_q), q.shape))   # forearm axes
    ax = np.asarray(rest_t, float) / max(np.linalg.norm(rest_t), 1e-9)
    tw = np.concatenate([np.sum(d[:, :3] * ax, axis=-1, keepdims=True) * ax, d[:, 3:]], axis=-1)
    tw = tw / np.maximum(np.linalg.norm(tw, axis=-1, keepdims=True), 1e-12)
    sw = qmul(d, qinv(tw))
    return np.degrees(2 * np.arccos(np.clip(np.abs(sw[:, 3]), 0.0, 1.0)))


def wrist_roll_deg(local_q, rest_q, rest_t):
    """(F,) signed roll of a hand about the forearm's long axis (the hand's rest offset rest_t) against its rest seat:
    the twist part of rest^-1 * local in forearm axes (wrist_bend_deg is the rest)."""
    q = np.asarray(local_q, float)
    d = qmul(np.broadcast_to(qinv(rest_q), q.shape), q)
    d = qmul(qmul(np.broadcast_to(rest_q, q.shape), d), np.broadcast_to(qinv(rest_q), q.shape))   # forearm axes
    ax = np.asarray(rest_t, float) / max(np.linalg.norm(rest_t), 1e-9)
    sgn = np.where(d[:, 3] < 0, -1.0, 1.0)
    return np.degrees(2 * np.arctan2(np.sum(d[:, :3] * ax, axis=-1) * sgn, np.abs(d[:, 3])))


def steady_wrist(sf: "Rig", lq, hold_deg: Optional[float], rate_deg: Optional[float], arms=FIRST_PERSON_ARMS):
    """Locals with each wrist's joint (the hand against its forearm) kept near the clip's first frame: at most
    hold_deg away from it and turning at most rate_deg per frame; the arm carries the hand and its weapon through the
    swing. Returns (lq, {wrist: {"held_max_deg", "slowed_max_deg", "step_max_deg"}}).

    Why (owner, game 28, 2026-12-11): "it just needs to follow through on that swing without tilting the wrist weird".
    Aiming each hand to Skyrim's blade left our wrist joint changing 20-33 deg in a frame near the end of a swing
    (Skyrim's fist holds its weapon 28 deg differently from Starfield's, so our hand sat ~40 deg off Skyrim's)."""
    lq = np.array(lq, float)
    report = {}
    for _src, _upper, lower, end in arms:
        if end not in sf.index or lower not in sf.index or sf.parents[sf.index[end]] != sf.index[lower]:
            continue
        ie = sf.index[end]
        q = lq[:, ie] * np.where(np.sum(lq[:, ie] * lq[:1, ie], -1) < 0, -1.0, 1.0)[:, None]
        F = q.shape[0]
        ref = np.broadcast_to(q[0], (F, 4))
        dev = 2 * np.degrees(np.arccos(np.clip(np.abs(np.sum(q * ref, -1)), 0.0, 1.0)))
        held = q
        if hold_deg is not None:
            t = np.where(dev > hold_deg, hold_deg / np.maximum(dev, 1e-9), 1.0)
            held = qslerp(ref, q, t[:, None])
        out = held.copy()
        slowed = 0.0
        if rate_deg is not None:
            for f in range(1, F):
                step = 2 * np.degrees(np.arccos(min(1.0, abs(float(np.dot(out[f - 1], held[f]))))))
                if step > rate_deg:
                    out[f] = qslerp(out[f - 1][None], held[f][None], np.array([[rate_deg / step]]))[0]
                    slowed = max(slowed, 2 * np.degrees(np.arccos(min(1.0, abs(float(np.dot(out[f], held[f])))))))
        steps = [2 * np.degrees(np.arccos(min(1.0, abs(float(np.dot(out[f - 1], out[f])))))) for f in range(1, F)]
        report[end] = {"held_max_deg": round(float(max(0.0, dev.max() - (hold_deg or dev.max()))), 1),
                       "slowed_max_deg": round(float(slowed), 1), "step_max_deg": round(float(max(steps or [0.0])), 1)}
        lq[:, ie] = out
    return lq, report


def limit_wrist_bend(sf: "Rig", lq, max_deg: float, arms=FIRST_PERSON_ARMS):
    """Locals with each wrist bent at most max_deg against its rest seat in the forearm: past it the bend (swing about
    an axis across the forearm) is scaled back to max_deg, its direction and the roll kept; the hand turns by the
    excess only. Returns (lq, {wrist: {"bend_max_deg", "cut_max_deg"}})."""
    lq = np.array(lq, float)
    report = {}
    for _src, _upper, lower, end in arms:
        if end not in sf.index or lower not in sf.index or sf.parents[sf.index[end]] != sf.index[lower]:
            continue
        ie = sf.index[end]
        rest_q = np.asarray(sf.q[ie], float)
        ax = np.asarray(sf.t[ie], float) / max(np.linalg.norm(sf.t[ie]), 1e-9)
        F = lq.shape[0]
        d = qmul(np.broadcast_to(qinv(rest_q), (F, 4)), lq[:, ie])
        d = qmul(qmul(np.broadcast_to(rest_q, (F, 4)), d), np.broadcast_to(qinv(rest_q), (F, 4)))   # forearm axes
        tw = np.concatenate([np.sum(d[:, :3] * ax, axis=-1, keepdims=True) * ax, d[:, 3:]], axis=-1)
        tw = tw / np.maximum(np.linalg.norm(tw, axis=-1, keepdims=True), 1e-12)
        sw = qmul(d, qinv(tw))
        sw = sw * np.where(sw[:, 3:] < 0, -1.0, 1.0)
        ang = 2 * np.arccos(np.clip(sw[:, 3], -1.0, 1.0))
        cap = np.radians(max_deg)
        over = ang > cap
        report[end] = {"bend_max_deg": round(float(np.degrees(ang.max())), 1),
                       "cut_max_deg": round(float(np.degrees(np.max(np.where(over, ang - cap, 0.0)))), 1)}
        if not np.any(over):
            continue
        axis = sw[:, :3] / np.maximum(np.linalg.norm(sw[:, :3], axis=-1, keepdims=True), 1e-12)
        new_sw = np.concatenate([axis * np.sin(cap / 2), np.full((F, 1), np.cos(cap / 2))], axis=-1)
        sw2 = np.where(over[:, None], new_sw, sw)
        d2 = qmul(sw2, tw)
        local = qmul(qmul(np.broadcast_to(qinv(rest_q), (F, 4)), d2), np.broadcast_to(rest_q, (F, 4)))
        lq[:, ie] = qmul(np.broadcast_to(rest_q, (F, 4)), local)
    return lq, report


def forearm_takes_roll(sf: "Rig", lq, max_deg: float, arms=FIRST_PERSON_ARMS):
    """Locals with each wrist's roll about the forearm past max_deg moved into the forearm: the forearm turns about its
    own long axis by the excess and the hand turns back by it, so the wrist's place and the hand's world rotation do
    not change. Why (owner, game 22, 2026-12-11: the left wrist "twisted"): no clip keys Starfield's forearm twist
    bones, so all of the hand's roll shows at the wrist skin; ours rolled -70 deg in the Dual idle and -97 in the left
    swing (vanilla first person: left -15..+18, right 13..65)."""
    lq = np.array(lq, float)
    report = {}
    for _src, _upper, lower, end in arms:
        if end not in sf.index or lower not in sf.index:
            continue
        ie, il = sf.index[end], sf.index[lower]
        if sf.parents[ie] != il:
            continue
        rest_t = np.asarray(sf.t[ie], float)
        ax = rest_t / max(np.linalg.norm(rest_t), 1e-9)
        roll = wrist_roll_deg(lq[:, ie], np.asarray(sf.q[ie], float), rest_t)
        # unwrapped over time: a roll passing +-180 flipped the excess and spun the forearm ~120 deg in one frame
        # (owner, game 25: the right arm in the left swing, "like bending when it swings")
        roll = np.degrees(np.unwrap(np.radians(roll)))
        excess = roll - np.clip(roll, -max_deg, max_deg)
        report[end] = {"roll_max_deg": round(float(np.max(np.abs(roll))), 1),
                       "moved_max_deg": round(float(np.max(np.abs(excess))), 1)}
        if not np.any(np.abs(excess) > 1e-6):
            continue
        h = np.radians(excess) / 2
        turn = np.concatenate([np.sin(h)[:, None] * ax, np.cos(h)[:, None]], axis=-1)      # (F, 4) about the axis
        lq[:, il] = qmul(lq[:, il], turn)
        lq[:, ie] = qmul(qinv(turn), lq[:, ie])
    return lq, report


def smooth_quats(q, sigma: float):
    """(F, 4) unit quaternions smoothed over time with a Gaussian of `sigma` frames (signs aligned first; the ends held
    by edge repeat). sigma <= 0: unchanged."""
    q = np.array(q, float)
    if sigma <= 0 or len(q) < 2:
        return q
    for f in range(1, len(q)):
        if np.dot(q[f], q[f - 1]) < 0:
            q[f] = -q[f]
    r = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    pad = np.concatenate([np.repeat(q[:1], r, 0), q, np.repeat(q[-1:], r, 0)])
    out = np.stack([np.tensordot(k, pad[f:f + 2 * r + 1], axes=(0, 0)) for f in range(len(q))])
    return out / np.linalg.norm(out, axis=-1, keepdims=True)


def smooth_hand_turn(sf: "Rig", lq, pose_q, sigma: float, arms=FIRST_PERSON_ARMS):
    """Locals with each hand's turn away from `pose_q` (its local rotation in Skyrim's pose) smoothed over time: the
    hand keeps the aim where the difference changes slowly and follows the pose's own change where it changes fast.
    Returns (lq, {wrist: {"bend_step_max_deg"}}) with the largest frame-to-frame change of the hand in the forearm."""
    lq = np.array(lq, float)
    report = {}
    for _src, _upper, _lower, end in arms:
        if end not in sf.index:
            continue
        ie = sf.index[end]
        e = qmul(qinv(pose_q[:, ie]), lq[:, ie])            # pose -> aim, in the hand's axes
        lq[:, ie] = qmul(pose_q[:, ie], smooth_quats(e, sigma))
        steps = [np.degrees(2 * np.arccos(min(1.0, abs(float(np.dot(lq[f, ie], lq[f + 1, ie]))))))
                 for f in range(lq.shape[0] - 1)]
        report[end] = {"bend_step_max_deg": round(max(steps, default=0.0), 1)}
    return lq, report


def _within_reach(eye, target, shoulder, reach: float):
    """(targets, how many moved): each target beyond `reach` of `shoulder` moved toward `eye` along the eye's line to
    it until it is just within reach (the farthest such point; one the line never brings within reach is left)."""
    d = target - eye
    dist = np.linalg.norm(d, axis=-1)
    u = d / np.maximum(dist, 1e-9)[:, None]
    w = eye - shoulder
    b = np.sum(u * w, axis=-1)
    disc = b * b - (np.sum(w * w, axis=-1) - reach * reach)
    far = (np.linalg.norm(target - shoulder, axis=-1) > reach) & (disc >= 0)
    s = np.where(far, np.minimum(dist, -b + np.sqrt(np.maximum(disc, 0.0))), dist)
    return eye + u * s[:, None], int(np.count_nonzero(far & (s < dist)))


def camera_anchor(sk: "Rig", sf: "Rig", lt, lq, wt_sk, wq_sk, unit: float = SKYRIM_M_PER_UNIT,
                  cameras=FIRST_PERSON_CAMERAS, arms=FIRST_PERSON_ARMS, view_back: float = 0.0,
                  bend_margin_deg: Optional[float] = WRIST_BEND_MARGIN_DEG, bend_caps: Optional[Dict] = None,
                  follow_forearm: bool = False, view_up: float = 0.0, view_fov: Optional[Tuple[float, float]] = None):
    """First-person locals with each wrist put where Skyrim's hand sits relative to Skyrim's 1st-person camera bone,
    scaled by the two cameras' rest heights, by two-bone IK on the arm (the hand keeps its world rotation). The plain
    retarget keeps Starfield's arm and spine lengths, which moved Skyrim's ready hand ~5 cm down, 6 cm in and 4 cm
    nearer the camera (measured 2026-12-10 on mrh_readyloop), and the wrist below a 16:9 screen's edge.
    The two cameras' rest frames are matched (both skeletons face +Y with +Z up), so a hand ahead of Skyrim's camera is
    ahead of Starfield's. Returns (lt, lq, {wrist: {"before_m", "after_m"}} or None without the camera bones).

    view_back (metres, Starfield scale): Skyrim's view point sits that far behind its camera bone; each wrist is put on
    the line of sight from that point, at its own distance from the camera bone, so it shows where Skyrim shows it.
    Why (2026-12-11, owner's Skyrim dual-wield shot): Skyrim's dw1hm1hmidle has the hands 0.29 m ahead of and 0.29 m
    below Camera1st (45 deg down), yet its fists show at the bottom edge of the screen; both fists' screen places fit
    a view point 0.31-0.35 m behind Camera1st (an arms FOV would need ~125 deg). At the full 0.7 m Starfield's
    first-person arm (0.51 m reach) cannot get there, so the hand keeps its distance and moves along the ray: same screen
    place and look (the hand keeps its world rotation, seen along the same direction), drawn larger.

    view_up (metres, Starfield scale): Skyrim's view point that far above its camera bone (negative: below).
    view_fov (Skyrim's arms horizontal FOV, Starfield's, degrees at 16:9): the line of sight is widened by the ratio of
    the two half-angle tangents, so each hand lands at the same place of Starfield's screen as of Skyrim's; its
    distance from the view point is kept. Why (2026-12-11, Skyrim filmed in slow motion, owner: "Load into Skyrim and
    see"): Skyrim's view turns with Camera1st's keys (the room's shift matched them to 1 px) and both fists' screen
    places over the left and right swings fit a view point at Camera1st's rest place, 0.08 m lower, at ~71 deg; the
    earlier 0.33 m back at 85 deg put the left fist ~20 deg low through the sweep."""
    ck, cf = cameras
    if ck not in sk.index or cf not in sf.index:
        return lt, lq, None
    ik, jc = sk.index[ck], sf.index[cf]
    rt_sk, rq_sk = sk.rest_world()
    rt_sf, rq_sf = sf.rest_world()
    h_sk, h_sf = float(rt_sk[ik][2]) * unit, float(rt_sf[jc][2])
    scale = h_sf / h_sk if h_sk > 1e-6 and h_sf > 1e-6 else 1.0
    lt, lq = np.asarray(lt, float), np.asarray(lq, float)
    F = lt.shape[0]
    report, pulled_in = {}, {}
    for hand, upper, lower, end in arms:
        if hand not in sk.index or not all(b in sf.index for b in (upper, lower, end)):
            continue
        wt, wq = sf.fk(lt, lq)
        iu_sf = sf.index[upper]
        icl = sf.parents[iu_sf]
        sk_sh = sk.parents[sk.parents[sk.index[hand]]] if sk.parents[sk.index[hand]] >= 0 else -1
        while sk_sh >= 0 and "UpperArm [" not in sk.names[sk_sh]:
            sk_sh = sk.parents[sk_sh]
        if follow_forearm and SHOULDER_TURN_MAX_DEG and icl >= 0 and sk_sh >= 0:
            # the collarbone turned so the shoulder sits where Skyrim's does against the camera: Starfield's sat
            # ~10 cm lower and 7 cm further back, so the elbow came from below, the forearm stood up steeply and the
            # wrist bent ~85 deg to lay the blade across at the end of a swing (owner, game 26: "at the end of the
            # swing, for both left and right, the position at the wrist changes and looks weird"; Skyrim's forearm
            # comes across from the side)
            to_cam0 = qmul(wq[:, jc], np.broadcast_to(qinv(rq_sf[jc]), (F, 4)))
            want = wt[:, jc] + qrot(to_cam0, qrot(np.broadcast_to(rq_sk[ik], (F, 4)),
                                                  qrot(qinv(wq_sk[:, ik]), wt_sk[:, sk_sh] - wt_sk[:, ik]) * (unit * scale)))
            c = wt[:, icl]
            r = _rotation_between(wt[:, iu_sf] - c, want - c)
            ang = 2 * np.arccos(np.clip(np.abs(r[:, 3]), 0.0, 1.0))
            keep = np.minimum(ang, np.radians(SHOULDER_TURN_MAX_DEG)) / np.maximum(ang, 1e-9)
            r = qslerp(np.tile([0.0, 0.0, 0.0, 1.0], (F, 1)), r, keep[:, None])
            pc = sf.parents[icl]
            pwq = wq[:, pc] if pc >= 0 else np.tile([0.0, 0.0, 0.0, 1.0], (F, 1))
            lq[:, icl] = qmul(qinv(pwq), qmul(r, wq[:, icl]))
            # the upper arm keeps its world rotation (the IK below re-aims it anyway)
            lq[:, iu_sf] = qmul(qinv(qmul(r, wq[:, icl])), wq[:, iu_sf])
            wt, wq = sf.fk(lt, lq)
        rel = qrot(qinv(wq_sk[:, ik]), wt_sk[:, sk.index[hand]] - wt_sk[:, ik]) * (unit * scale)  # Skyrim camera
        rel_rest = qrot(np.broadcast_to(rq_sk[ik], (F, 4)), rel)                                 # the rest frame
        if view_fov:                               # Skyrim's view point and FOV onto Starfield's camera bone at its FOV
            # from the camera bone's rest place on its parent: a clip that moves Camera1st (1hm_attackrightdiagonal
            # 8.7 cm down, 1hm_attackright 3.5) turns the view but did not move it (the filmed right fist: 18 px rms
            # against 52 with the moved place; supported hypothesis)
            pk = sk.parents[ik]
            base = (wt_sk[:, pk] + qrot(wq_sk[:, pk], np.broadcast_to(sk.t[ik], (F, 3)))) if pk >= 0 else rt_sk[ik]
            rel_rest = qrot(np.broadcast_to(rq_sk[ik], (F, 4)),
                            qrot(qinv(wq_sk[:, ik]), wt_sk[:, sk.index[hand]] - base) * (unit * scale))
            ray = rel_rest - np.array([0.0, -view_back, view_up])          # from Skyrim's view point (+Y ahead)
            dist = np.linalg.norm(ray, axis=-1, keepdims=True)
            k = np.tan(np.radians(view_fov[1]) / 2) / np.tan(np.radians(view_fov[0]) / 2)
            ray = ray * np.array([k, 1.0, k])
            rel_rest = ray / np.maximum(np.linalg.norm(ray, axis=-1, keepdims=True), 1e-9) * dist
        elif view_back:
            dist = np.linalg.norm(rel_rest, axis=-1, keepdims=True)
            ray = rel_rest + np.array([0.0, view_back, 0.0])     # from the point behind (+Y ahead in the rest frame)
            rel_rest = ray / np.maximum(np.linalg.norm(ray, axis=-1, keepdims=True), 1e-9) * dist
        to_cam = qmul(wq[:, jc], np.broadcast_to(qinv(rq_sf[jc]), (F, 4)))
        target = wt[:, jc] + qrot(to_cam, rel_rest)
        if view_fov:
            # past the arm's reach the wrist comes nearer along its line of sight (same screen place, drawn larger):
            # Starfield's wider view puts the hands further out, which the right arm could not reach in the right
            # swings (2.6 cm short in 1hm_attackright, the hand 64 px off Skyrim's on a 960-wide screen)
            target, pulled = _within_reach(wt[:, jc], target, wt[:, sf.index[upper]],
                                           0.995 * float(np.linalg.norm(sf.t[sf.index[lower]]) +
                                                         np.linalg.norm(sf.t[sf.index[end]])))
            pulled_in[end] = int(pulled)
        before = float(np.max(np.linalg.norm(wt[:, sf.index[end]] - target, axis=-1)))
        ie = sf.index[end]
        seat_before = lq[:, ie].copy()
        pole = None
        if follow_forearm:                         # the elbow where the forearm points as Skyrim's (camera frame)
            fa = sk.parents[sk.index[hand]]
            while fa >= 0 and "Forearm [" not in sk.names[fa]:
                fa = sk.parents[fa]
            if fa >= 0:
                def to_sf(v):                      # a Skyrim world direction into Starfield's world (camera frame)
                    v = qrot(qinv(wq_sk[:, ik]), v)
                    return qrot(to_cam, qrot(np.broadcast_to(rq_sk[ik], (F, 4)), v))
                d = to_sf(wt_sk[:, sk.index[hand]] - wt_sk[:, fa])
                d = d / np.maximum(np.linalg.norm(d, axis=-1, keepdims=True), 1e-9)
                pole = target - d * float(np.linalg.norm(sf.t[ie]))
                ua = sk.parents[fa]
                if FOLLOW_PLANE and ua >= 0:
                    # the elbow on the side that bends the arm in Skyrim's plane (its hinge axis), so the forearm turns
                    # about its length as Skyrim's and the hand keeps Skyrim's roll on it. Owner, game 25: following
                    # the forearm's direction alone put the right elbow on the far side in the left swing (the hand
                    # rolled ~150 deg on its forearm, Skyrim's ~75)
                    hinge = to_sf(np.cross(wt_sk[:, fa] - wt_sk[:, ua], wt_sk[:, sk.index[hand]] - wt_sk[:, fa]))
                    sh = wt[:, sf.index[upper]]
                    u = (target - sh) / np.maximum(np.linalg.norm(target - sh, axis=-1, keepdims=True), 1e-9)
                    side_plane = np.cross(u, hinge)
                    if FOLLOW_DIR_MAX_DEG:
                        # then swung about the reach line toward the side that points the forearm as Skyrim's, at
                        # most FOLLOW_DIR_MAX_DEG: with the plane alone our forearm ended 35-56 deg off Skyrim's at
                        # the end of a swing and the wrist bent to make up for it (owner, game 26: "at the end of the
                        # swing, for both left and right, the position at the wrist changes and looks weird")
                        side_dir = pole - sh
                        a = _side_angle(side_plane, side_dir, u)
                        a = np.clip(a, -np.radians(FOLLOW_DIR_MAX_DEG), np.radians(FOLLOW_DIR_MAX_DEG))
                        side_plane = qrot(_axis_angle(u, a), side_plane)
                    pole = sh + side_plane * 10.0
        lt, lq, left = two_bone_ik(sf, lt, lq, upper, lower, end, target, pole=pole,
                                    pole_turn_max_deg=POLE_TURN_MAX_DEG)
        extra = None
        if bend_margin_deg is not None and pole is None and sf.parents[ie] == sf.index[lower]:   # the wrist's bend, not the re-aim
            rest = np.asarray(sf.q[ie], float)
            b0, b1 = (wrist_bend_deg(q, rest, sf.t[ie]) for q in (seat_before, lq[:, ie]))
            allowed = b0 + bend_margin_deg
            if bend_caps and end in bend_caps:                         # retarget's cap (Skyrim's bend + margin)
                allowed = np.minimum(allowed, np.maximum(bend_caps[end], b0))
            over = b1 > allowed
            if np.any(over):
                t = np.where(over, (b1 - allowed) / np.maximum(b1 - b0, 1e-6), 0.0)
                lq[:, ie] = qslerp(lq[:, ie], seat_before, np.clip(t, 0.0, 1.0)[:, None])
            extra = round(float(np.max(np.minimum(b1, allowed) - b0)), 1)
            report.setdefault("bend_after_deg", {})[end] = round(float(np.max(np.minimum(b1, allowed))), 1)
        report[end] = {"before_m": round(before, 4), "after_m": round(float(np.max(left)), 4)}
        if extra is not None:
            report[end]["wrist_bend_added_deg"] = extra
    return lt, lq, {"scale": round(scale, 4), "view_back_m": view_back, "view_up_m": view_up,
                    "view_fov_deg": list(view_fov) if view_fov else None, "pulled_in_frames": pulled_in,
                    "wrists": report}


def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def lift_hands(rig: "Rig", lt, lq, clearance: float, outside: float = 0.0, sides=(("L", -1.0), ("R", 1.0)),
               max_lift: float = 0.10):
    """Locals in which a hand resting on its thigh sits at least `clearance` metres above the hip-knee line (and at
    least `outside` metres to the outside of it), reached by two-bone IK on the arm (Biceps / Forearm / Wrist), the hand
    keeping its world rotation. Hands away from the thighs (past the hip or knee, off to the side, or well above) are
    left alone, with a smooth blend in between so enters and exits do not jump.

    Why (2026-11-14, owner): Skyrim's seated hands, on Starfield's body, sink into the thighs: with the arm rotations
    copied, the wrist sat 0.05-0.06 m above the hip-knee line where Starfield's own chair Idle has it at 0.13 (af_pose
    hands_on_thighs); Starfield's thighs are thicker than Skyrim's. Only while seated (thigh near level): standing at the
    start / end of an enter or exit, a hanging hand is level with the downward thigh and was lifted up to 0.2 m (owner's
    pack report, 2026-11-14); hands below the thigh line (on the seat beside it) are left, and no lift exceeds
    max_lift. Returns (lt, lq, {side: {frames, max_lift_m}})."""
    lt, lq = np.asarray(lt, float), np.asarray(lq, float)
    info = {}
    for side, sign in sides:
        names = [f"{side}_{b}" for b in ("Thigh", "Calf", "Biceps", "Forearm", "Wrist")]
        if any(n not in rig.index for n in names):
            continue
        hip, knee, upper, lower, end = (rig.index[n] for n in names)
        wt, _wq = rig.fk(lt, lq)
        a, b, h = wt[:, hip], wt[:, knee], wt[:, end]
        ab = b - a
        t = np.sum((h - a) * ab, axis=-1) / np.maximum(np.sum(ab * ab, axis=-1), 1e-9)
        d = h - (a + np.clip(t, 0.0, 1.0)[:, None] * ab)
        up, out = d[:, 2], d[:, 0] * sign
        steep = np.abs(ab[:, 2]) / np.maximum(np.linalg.norm(ab, axis=-1), 1e-9)
        w = (_smooth((t + 0.15) / 0.15) * _smooth((1.15 - t) / 0.15)       # along the thigh
             * _smooth((0.16 - np.abs(out)) / 0.06)                          # over it, not off to the side
             * _smooth((clearance + 0.10 - up) / 0.05)                       # resting on it, not raised
             * _smooth((up + 0.04) / 0.04)                                   # on top, not beside / under it
             * _smooth((0.6 - steep) / 0.25))                                # seated: a standing thigh points down
        dz = np.minimum(np.maximum(clearance - up, 0.0), max_lift) * w
        dx = np.maximum(outside - out, 0.0) * w * sign
        move = (dz > 1e-4) | (np.abs(dx) > 1e-4)
        if not np.any(move):
            info[side] = {"frames": 0, "max_lift_m": 0.0}
            continue
        target = h + np.stack([dx, np.zeros_like(dz), dz], axis=-1)
        nt, nq, _left = two_bone_ik(rig, lt, lq, names[2], names[3], names[4], target)
        lq = lq.copy()
        lq[move] = nq[move]
        info[side] = {"frames": int(np.sum(move)), "max_lift_m": round(float(np.max(dz)), 3)}
    return lt, lq, info


CONTACT_NEAR = 0.06      # a hand this close to a body surface (metres, Skyrim's gap) keeps that gap on Starfield's body
CONTACT_FAR = 0.14       # ... fading out by this gap: a hand away from the body moves as the arm's rotations put it


def keep_contacts(sk: "Rig", sf: "Rig", out_t, out_q, wt_sk, wq_sk, profiles: Dict, unit: float = SKYRIM_M_PER_UNIT,
                  scale: float = 1.0, sides=("L", "R")):
    """Locals in which each hand near the body keeps its place relative to the body's surface: where Skyrim's wrist
    is relative to a body segment (position along it, direction around it, gap from its surface, fo4sf.bodyprofile),
    Starfield's is put relative to the same segment of Starfield's body (its own radius there, Skyrim's gap scaled to
    Starfield's height), by two-bone IK on the arm, the hand keeping its world rotation. Each segment near the hand
    pulls by how near it is (CONTACT_NEAR .. CONTACT_FAR), so contacts blend in and out without jumps.

    Why (2026-11-14, owner: "the difference in body is going to cause issues with every animation"): Starfield's arm
    is proportioned differently (upper arm ~10 % shorter, forearm ~14 % longer, shoulders lower: body_profiles), so
    Skyrim's arm rotations put the hands into the thighs when seated and into the chest with arms crossed.
    profiles: body_profiles.json ({"skyrim": {segment: profile}, "starfield": {...}}). Returns (lt, lq, report)."""
    from . import bodyprofile as BP
    lt, lq = np.asarray(out_t, float), np.asarray(out_q, float).copy()
    psk, psf = profiles.get("skyrim", {}), profiles.get("starfield", {})
    segs = []
    for name, ska, skb, sfa, sfb in BP.SEGMENTS:
        if name in psk and name in psf and all(n in sk.index for n in (ska, skb)) and all(
                n in sf.index for n in (sfa, sfb)):
            drv = BP.DRIVER.get(name, (ska, sfa))
            segs.append((name, sk.index[ska], sk.index[skb], sf.index[sfa], sf.index[sfb],
                         sk.index.get(drv[0], sk.index[ska]), sf.index.get(drv[1], sf.index[sfa])))
    _rt_sk, rq_sk = sk.rest_world()
    _rt_sf, rq_sf = sf.rest_world()
    report = {}
    for side in sides:
        hand_sk = sk.index.get(f"NPC {side} Hand [{side}Hnd]")
        chain = [f"{side}_Biceps", f"{side}_Forearm", f"{side}_Wrist"]
        if hand_sk is None or any(n not in sf.index for n in chain):
            continue
        own = (f"{side}_upperarm", f"{side}_forearm")
        wt_sf, wq_sf = sf.fk(lt, lq)
        hs = wt_sk[:, hand_sk] * unit                                        # (F, 3) Skyrim wrist, metres
        hf = wt_sf[:, sf.index[chain[2]]]
        pull = np.zeros_like(hf)
        weight = np.zeros(len(hf))
        used = {}
        for name, a_s, b_s, a_f, b_f, d_s, d_f in segs:
            if name in own:
                continue
            frs = np.asarray(psk[name]["frame"], float)
            frf = np.asarray(psf[name]["frame"], float)
            ds = qmul(wq_sk[:, d_s], qinv(rq_sk[d_s])[None])                 # the segment's turn from rest
            df = qmul(wq_sf[:, d_f], qinv(rq_sf[d_f])[None])
            A, B = wt_sk[:, a_s] * unit, wt_sk[:, b_s] * unit
            ax = qrot(ds, np.broadcast_to(frs[0], A.shape))
            r0 = qrot(ds, np.broadcast_to(frs[1], A.shape))
            r1 = qrot(ds, np.broadcast_to(frs[2], A.shape))
            p = hs - A
            length = np.maximum(np.linalg.norm(B - A, axis=1), 1e-9)
            along = np.sum(p * ax, axis=1)
            t = along / length
            perp = p - along[:, None] * ax
            ang = np.arctan2(np.sum(perp * r1, axis=1), np.sum(perp * r0, axis=1))
            tc = np.clip(t, 0.0, 1.0)
            gap = np.linalg.norm(perp, axis=1) - BP.radius_at(psk[name], tc, ang)
            outside = np.maximum(np.maximum(-t, t - 1.0), 0.0) * length    # past the segment's ends
            w = _smooth((CONTACT_FAR - gap) / (CONTACT_FAR - CONTACT_NEAR)) * _smooth(1.0 - outside / 0.05)
            if not np.any(w > 1e-4):
                continue
            Af, Bf = wt_sf[:, a_f], wt_sf[:, b_f]
            f1 = qrot(df, np.broadcast_to(frf[1], Af.shape))
            f2 = qrot(df, np.broadcast_to(frf[2], Af.shape))
            d = np.cos(ang)[:, None] * f1 + np.sin(ang)[:, None] * f2
            target = Af + tc[:, None] * (Bf - Af) + d * (BP.radius_at(psf[name], tc, ang) + gap * scale)[:, None]
            pull += w[:, None] * (target - hf)
            weight += w
            used[name] = int(np.sum(w > 0.5))
        move = weight > 1e-4
        if not np.any(move):
            report[side] = {"frames": 0, "max_move_m": 0.0, "segments": {}}
            continue
        delta = pull / np.maximum(weight, 1.0)[:, None]                      # several contacts: their mean pull
        _nt, nq, left = two_bone_ik(sf, lt, lq, chain[0], chain[1], chain[2], hf + delta)
        lq[move] = nq[move]
        report[side] = {"frames": int(np.sum(move)),
                        "max_move_m": round(float(np.max(np.linalg.norm(delta[move], axis=1))), 3),
                        "unreached_m": round(float(np.max(left[move])), 3),
                        "segments": {k: v for k, v in sorted(used.items()) if v}}
    return lt, lq, report


SHOULDER_BONES = {"chest": "C_Chest", "neck": "C_Neck", "L": "L_Clavicle", "R": "R_Clavicle",
                  "L_arm": "L_Biceps", "R_arm": "R_Biceps"}


def body_frames(chest, neck, l_clav, r_clav) -> np.ndarray:
    """(F, 3, 3) per-frame body frames (columns: x to the actor's right, y forward, z up the spine) from joint
    positions (F, 3): the frame clavicle directions are compared in, the same for both games' clips."""
    z = np.asarray(neck, float) - np.asarray(chest, float)
    z /= np.maximum(np.linalg.norm(z, axis=-1, keepdims=True), 1e-12)
    x = np.asarray(r_clav, float) - np.asarray(l_clav, float)
    x -= np.sum(x * z, axis=-1, keepdims=True) * z
    x /= np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
    y = np.cross(z, x)
    return np.stack([x, y, z], axis=-1)


def clavicle_dirs(positions: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
    """{side: (F, 3) unit clavicle direction (clavicle joint -> upper arm joint) in the body frame} from per-frame
    joint positions keyed by SHOULDER_BONES' Starfield names."""
    b = SHOULDER_BONES
    fr = body_frames(positions[b["chest"]], positions[b["neck"]], positions[b["L"]], positions[b["R"]])
    out = {}
    for side in ("L", "R"):
        d = np.asarray(positions[b[side + "_arm"]], float) - np.asarray(positions[b[side]], float)
        d = np.einsum("fji,fj->fi", fr, d)                                 # world -> body: frame transposed
        out[side] = d / np.maximum(np.linalg.norm(d, axis=-1, keepdims=True), 1e-12)
    return out


def shoulder_calibration(ours: Dict[str, np.ndarray], reference: Dict[str, np.ndarray]) -> Dict[str, list]:
    """{side: quaternion (x, y, z, w) in the body frame} turning our clips' mean clavicle direction onto a Starfield
    reference clip's, both from clavicle_dirs over a clip doing the same thing (a neutral or seated idle)."""
    out = {}
    for side in ("L", "R"):
        a = np.mean(ours[side], axis=0)
        b = np.mean(reference[side], axis=0)
        out[side] = [round(float(v), 6) for v in _from_to(a[None], b[None])[0]]
    return out


def _arc(a, b):
    """(F, 4) shortest rotation taking unit vectors a onto b (F, 3)."""
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    c = np.cross(a, b)
    w = 1.0 + np.sum(a * b, axis=-1, keepdims=True)
    q = np.concatenate([c, w], axis=-1)
    bad = w[..., 0] < 1e-8                                  # opposite: any perpendicular axis
    if np.any(bad):
        perp = np.cross(a[bad], np.array([0.0, 0.0, 1.0]))
        perp[np.linalg.norm(perp, axis=-1) < 1e-8] = [1.0, 0.0, 0.0]
        q[bad] = np.concatenate([perp, np.zeros((perp.shape[0], 1))], axis=-1)
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def look_ahead(rig: "Rig", lt, lq, max_deg: float, head: str = "C_Head", necks=("C_Neck", "C_Neck1"),
               chest: str = "C_Chest", root: str = "Root", neck_share: float = 0.4):
    """Locals with the neck and head turned, each frame, so the head faces the character's forward (Root's +Y), at most
    `max_deg` away from where the chest faces; the turn is shared (neck_share to the neck bones, the rest to the head).
    Returns (lt, lq, {"largest_turn_deg", "frames_turned"}).

    Why (2026-11-23, head_turn_probe): TK Dodge's forward dodge turns the head ~145 deg right and ~85 deg down
    mid-dodge in the clip itself; Skyrim's player head tracking turns it back in game. Starfield's head tracking does
    so too, but it also drives the chest's look poses, which hold the left arm out in the combat stance; with it off,
    the clip carries the look instead. "Facing" is the bone's turn from its rest pose applied to +Y (both rigs face +Y
    at rest)."""
    names = [head, chest, root]
    if any(n not in rig.index for n in names):
        return lt, lq, None
    lt, lq = np.asarray(lt, float), np.asarray(lq, float).copy()
    _rt, rq = rig.rest_world()
    h, c, r = (rig.index[n] for n in names)
    neck_ids = [rig.index[n] for n in necks if n in rig.index]
    fwd = np.array([0.0, 1.0, 0.0])

    def facing(wq, i):
        d = qmul(wq[:, i], qinv(rq[i])[None])
        return qrot(d, np.broadcast_to(fwd, d.shape[:-1] + (3,)))

    def turn_bone(i, rot, wq):
        """world rotation of bone i pre-multiplied by rot; its children keep their locals (they follow)."""
        p = rig.parents[i]
        new_w = qmul(rot, wq[:, i])
        lq[:, i] = qmul(qinv(wq[:, p]), new_w) if p >= 0 else new_w

    _wt, wq = rig.fk(lt, lq)
    target = facing(wq, r)
    chest_f = facing(wq, c)
    # keep the target within max_deg of the chest's facing
    cosang = np.clip(np.sum(target * chest_f, axis=-1) / (np.linalg.norm(target, axis=-1) *
                                                         np.linalg.norm(chest_f, axis=-1)), -1.0, 1.0)
    ang = np.arccos(cosang)
    lim = math.radians(max_deg)
    over = ang > lim
    if np.any(over):
        frac = np.where(over, lim / np.maximum(ang, 1e-9), 1.0)
        limited = np.stack([qrot(_slerp_q(np.array([0.0, 0.0, 0.0, 1.0]), _arc(chest_f[k:k + 1], target[k:k + 1])[0],
                                         float(frac[k])), chest_f[k]) for k in range(len(frac))])
        target = np.where(over[:, None], limited, target)
    full = _arc(facing(wq, h), target)
    largest = float(np.degrees(np.max(2 * np.arccos(np.clip(np.abs(full[:, 3]), 0, 1)))))
    if neck_ids and neck_share > 0:
        part = np.stack([_slerp_q(np.array([0.0, 0.0, 0.0, 1.0]), q, neck_share / len(neck_ids)) for q in full])
        for i in neck_ids:
            _wt, wq = rig.fk(lt, lq)
            turn_bone(i, part, wq)
    _wt, wq = rig.fk(lt, lq)
    turn_bone(h, _arc(facing(wq, h), target), wq)
    turned = int(np.sum(2 * np.arccos(np.clip(np.abs(full[:, 3]), 0, 1)) > math.radians(1.0)))
    return lt, lq, {"largest_turn_deg": round(largest, 1), "frames_turned": turned}


def _slerp_q(a, b, t: float):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + t * (b - a)
        return q / np.linalg.norm(q)
    th = math.acos(d)
    return (math.sin((1 - t) * th) * a + math.sin(t * th) * b) / math.sin(th)


def held_order(parents, after: Dict[int, int]):
    """The retarget's one pass over the bones: parents before children, and each bone of `after` ({bone: hand}) after
    its hand, so a bone held in a hand but hanging off the chest (Weapon, WeaponLeft, the hand IK targets) is placed
    from a hand already computed. Otherwise in rig order (the smallest index first). Returns (order, position).

    Why (2026-12-11, first-person dual wield): Starfield's 1st-person skeleton lists Weapon (14), R_HandIk (15),
    L_HandIk (16) and WeaponLeft (17) before L_Wrist (28) and R_Wrist (36); the 3rd-person one lists the wrists first
    (19, 26 against 30-36), so there the order is the rig's own. In rig order no weapon got into a 1st-person hand.
    A constraint whose hand hangs below the bone itself is dropped (it cannot come first)."""
    import heapq
    n = len(parents)

    def below(a, b):
        for _ in range(n + 1):
            if a < 0:
                return False
            if a == b:
                return True
            a = parents[a]
        return False

    wait = {i: h for i, h in after.items() if 0 <= h < n and h != i and not below(h, i)}
    nxt = [[] for _ in range(n)]
    need = [0] * n
    for i, p in enumerate(parents):
        if p >= 0:
            nxt[p].append(i)
            need[i] += 1
    for i, h in wait.items():
        nxt[h].append(i)
        need[i] += 1
    ready = [i for i in range(n) if need[i] == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        i = heapq.heappop(ready)
        order.append(i)
        for c in nxt[i]:
            need[c] -= 1
            if need[c] == 0:
                heapq.heappush(ready, c)
    if len(order) < n:                                   # a loop through the constraints: rig order for the rest
        order += [i for i in range(n) if i not in set(order)]
    pos = [0] * n
    for k, i in enumerate(order):
        pos[i] = k
    return order, pos


def reattach(rig: "Rig", lt, lq, before, pairs: Dict[int, int]):
    """Locals with each bone of `pairs` ({bone: hand}) put back where it was RELATIVE TO ITS HAND in `before` (world
    (t, q) of the same frames before a change that moved the hands), wherever it hangs in the skeleton. Returns (lt,
    lq, largest move in metres).

    Why (2026-11-23, owner: "the sword ever so slightly goes out of the hand when dodging", only with the shoulder
    calibration): Starfield's Weapon / WEAPON / WeaponLeft and the hand IK targets hang off C_Chest, not the hand; the
    retarget places them against the hand, then apply_shoulder_offsets turns the clavicles, which moves the hands but
    not those bones."""
    if not pairs:
        return lt, lq, 0.0
    wt0, wq0 = before
    lt, lq = np.asarray(lt, float).copy(), np.asarray(lq, float).copy()
    moved = 0.0
    for i in sorted(pairs):                                   # parents before children (Rig order)
        h = pairs[i]
        wt, wq = rig.fk(lt, lq)
        rel_q = qmul(qinv(wq0[:, h]), wq0[:, i])
        rel_t = qrot(qinv(wq0[:, h]), wt0[:, i] - wt0[:, h])
        tq = qmul(wq[:, h], rel_q)
        tt = wt[:, h] + qrot(wq[:, h], rel_t)
        moved = max(moved, float(np.max(np.linalg.norm(tt - wt[:, i], axis=-1))))
        p = rig.parents[i]
        if p >= 0:
            lq[:, i] = qmul(qinv(wq[:, p]), tq)
            lt[:, i] = qrot(qinv(wq[:, p]), tt - wt[:, p])
        else:
            lq[:, i], lt[:, i] = tq, tt
    return lt, lq, moved


def apply_shoulder_offsets(rig: "Rig", lt, lq, offsets: Dict[str, list]):
    """Locals with each clavicle turned by offsets[side] (body-frame quaternion, shoulder_calibration), its children
    keeping their world rotations, so the shoulder joint moves and the arm still points where it did.

    Why (2026-11-15, owner: "all animations seem to cause the shoulders to go down"; af_pose shoulders): ours sat
    0.137-0.151 m below the neck with the clavicle 10-14 deg below level, Starfield's chair Idle 0.074-0.079 m and 7-9
    deg above, its bar lean 0.014-0.027 m. rest_alignment points Starfield's clavicle where Skyrim's points, but the two
    skeletons put the clavicle joint differently (37 deg apart at rest), so the same direction is not the same
    shoulder. Returns (lt, lq, report)."""
    b = SHOULDER_BONES
    names = [b[k] for k in ("chest", "neck", "L", "R")]
    if not offsets or any(n not in rig.index for n in names):
        return lt, lq, None
    lt, lq = np.asarray(lt, float), np.asarray(lq, float).copy()
    wt, wq = rig.fk(lt, lq)
    fr = body_frames(*(wt[:, rig.index[n]] for n in names))
    qb = np.array([mat_to_quat(m) for m in fr])
    report = {}
    for side, off in offsets.items():
        c = rig.index.get(b.get(side, ""))
        if c is None:
            continue
        o = np.asarray(off, float) / np.linalg.norm(off)
        o_world = qmul(qmul(qb, np.broadcast_to(o, qb.shape)), qinv(qb))
        new_w = qmul(o_world, wq[:, c])
        par = rig.parents[c]
        lq[:, c] = qmul(qinv(wq[:, par]), new_w) if par >= 0 else new_w
        for k, p in enumerate(rig.parents):
            if p == c:
                lq[:, k] = qmul(qinv(new_w), wq[:, k])
        report[side] = round(float(np.degrees(2 * np.arccos(min(1.0, abs(o[3]))))), 1)
    return lt, lq, report


def rehome(src: "Rig", lt, lq, names: List[str], parents: List[int], rest_t, rest_q):
    """Re-express a clip given as local (t, q) on `src` in another hierarchy (`names`, `parents`, rest locals), e.g.
    the game's skeleton.rig, whose bone order and parenting differ from the skeleton NIF's (Root at the top, twist bones
    under the limb, Weapon under C_Chest). Bones are matched by name, ignoring case (NIF WEAPON = rig Weapon); a bone
    the source lacks keeps its rest local transform under its (moving) parent. Returns local (t, q) shaped
    (F, len(names), 3 / 4). Parents must precede children."""
    wt, wq = src.fk(np.asarray(lt, float), np.asarray(lq, float))
    F = wt.shape[0]
    low = {n.lower(): i for i, n in enumerate(src.names)}
    rest_t, rest_q = np.asarray(rest_t, float), np.asarray(rest_q, float)
    D = len(names)
    ot, oq = np.empty((F, D, 3)), np.empty((F, D, 4))
    gt, gq = np.empty((F, D, 3)), np.empty((F, D, 4))
    for i, (n, p) in enumerate(zip(names, parents)):
        if p >= i:
            raise ValueError("parents must precede children")
        j = low.get(n.lower())
        if j is not None:
            gt[:, i], gq[:, i] = wt[:, j], wq[:, j]
            if p < 0:
                ot[:, i], oq[:, i] = gt[:, i], gq[:, i]
            else:
                inv = qinv(gq[:, p])
                oq[:, i] = qmul(inv, gq[:, i])
                ot[:, i] = qrot(inv, gt[:, i] - gt[:, p])
        else:
            ot[:, i], oq[:, i] = rest_t[i], rest_q[i]
            if p < 0:
                gt[:, i], gq[:, i] = ot[:, i], oq[:, i]
            else:
                gq[:, i] = qmul(gq[:, p], oq[:, i])
                gt[:, i] = gt[:, p] + qrot(gq[:, p], ot[:, i])
    return ot, oq


def _topological(parents):
    done, order = set(), []

    def visit(i, depth=0):
        if i in done or depth > 512:
            return
        if parents[i] >= 0:
            visit(parents[i], depth + 1)
        done.add(i)
        order.append(i)
    for i in range(len(parents)):
        visit(i)
    return order


def rig_from_hkx_skeleton(sk: dict) -> Rig:
    """A Rig from skyrimhkx.describe()["skeletons"][k] (Havok units)."""
    pose = sk["reference_pose"]
    return Rig(sk["bones"], sk["parents"], [p["t"] for p in pose], [p["q"] for p in pose])


def rig_from_nif(data: bytes, node_types=("NiNode", "BSFadeNode", "BSLeafAnimNode")) -> Rig:
    """A Rig from a skeleton NIF (units as stored: Starfield metres, Skyrim game units)."""
    f = nif.parse(data)
    nodes = [i for i in range(len(f.blocks)) if f.type_of(i) in node_types]
    parent = {}
    for i in nodes:
        for c in nif.node_children(f, i):
            parent[c] = i
    pos = {b: k for k, b in enumerate(nodes)}
    names, parents, ts, qs = [], [], [], []
    for i in nodes:
        si, = struct.unpack_from("<i", f.blocks[i], 0)
        names.append(f.strings[si].decode("latin-1") if 0 <= si < len(f.strings) else "")
        parents.append(pos[parent[i]] if i in parent and parent[i] in pos else -1)
        t, r, _s = nif._av_transform(f.blocks[i])
        ts.append(t)
        qs.append(mat_to_quat(r))
    return Rig(names, parents, ts, qs)


# ------------------------------------------------------------------------------------------------- retarget
def play_speed(clip: dict, speed: float) -> dict:
    """The clip as played at `speed` (MCO_AttackSpeed 0.9 = 10 % slower): the same keys at fps * speed, duration and
    annotation times / speed. resample() then brings it to 30 fps."""
    if not speed or abs(speed - 1.0) < 1e-6:
        return clip
    fps = float(clip.get("fps") or 30.0)
    F = int(clip["frames"])
    dur = float(clip.get("duration") or 0.0) or (F - 1) / fps
    ann = [dict(a, time=float(a.get("time", 0.0)) / speed) for a in clip.get("annotations") or []]
    return dict(clip, fps=fps * speed, duration=dur / speed, annotations=ann, play_speed=speed)


def resample(clip: dict, fps: float = 30.0) -> dict:
    """The clip at `fps` (Starfield clips play at 30; Skyrim packs also ship 60 fps clips, e.g. BFCO_Attack1: 105
    frames over 1.75 s), same duration: translations / scales linear, rotations slerp. Annotations keep their times."""
    F = int(clip["frames"])
    src_fps = clip.get("fps")
    dur = float(clip.get("duration") or 0.0) or ((F - 1) / src_fps if src_fps else 0.0)
    if F < 2 or not dur or (src_fps and abs(src_fps - fps) < 0.01):
        return clip
    n = int(round(dur * fps)) + 1
    u = np.clip(np.arange(n) / fps / dur * (F - 1), 0, F - 1)
    i0 = np.minimum(np.floor(u).astype(int), F - 2)
    w = (u - i0)[:, None]
    tracks = []
    for tr in clip["tracks"]:
        t = np.array([f[0] for f in tr], float)
        q = np.array([f[1] for f in tr], float)
        sc = np.array([f[2] for f in tr], float).reshape(F, -1)
        tn = t[i0] * (1 - w) + t[i0 + 1] * w
        qn = qslerp(q[i0], q[i0 + 1], w)
        sn = sc[i0] * (1 - w) + sc[i0 + 1] * w
        tracks.append([(tuple(tn[k]), tuple(qn[k]), tuple(sn[k])) for k in range(n)])
    return dict(clip, tracks=tracks, frames=n, fps=float(fps), resampled_from=src_fps)


def join_turns(a: dict, b: dict) -> list:
    """How far `b` starts from where `a` ends, per bone both animate: [(bone, local turn degrees, local translation
    change in the clip's units)], largest turn first. ~0 everywhere: b can follow a without a jump."""
    at = {x: k for k, x in enumerate(b["bones"])}
    out = []
    for k, name in enumerate(a["bones"]):
        if name not in at:
            continue
        ta, qa = a["tracks"][k][-1][0], a["tracks"][k][-1][1]
        tb, qb = b["tracks"][at[name]][0][0], b["tracks"][at[name]][0][1]
        qa, qb = np.array(qa, float), np.array(qb, float)
        dot = min(1.0, abs(float(np.dot(qa, qb))) / ((np.linalg.norm(qa) * np.linalg.norm(qb)) or 1.0))
        out.append((name, round(float(np.degrees(2 * np.arccos(dot))), 1),
                    round(float(np.linalg.norm(np.array(ta, float) - np.array(tb, float))), 3)))
    return sorted(out, key=lambda x: -x[1])


def concat(clips, fps: float = 30.0, blend: float = 0.0, cut_prefix: str = "animobject") -> dict:
    """Clips played one after another as one clip (2026-11-16, the forge's Discard + Pull: one flavor from the
    hammering pose back to it). Each is resampled to `fps` first; the tracks kept are the bones every clip animates (by
    name, the first clip's order). With `blend` seconds, each next clip starts that long before the previous one ends
    and the overlap crossfades (smoothstep; translations / scales linear, rotations slerp), as a Havok blending
    transition does; bones named `cut_prefix`* (props) take the next clip's keys through the overlap instead of
    sweeping between two places. Without it the joins are cuts. "part_starts": each clip's first frame in the result;
    annotation times move with it. "join_turn_deg": the largest body-bone turn across each join before blending."""
    clips = [resample(c, fps) for c in clips]
    if len(clips) == 1:
        return clips[0]
    common = [b for b in clips[0]["bones"] if all(b in c["bones"] for c in clips[1:])]
    tracks = {b: [] for b in common}
    ann, starts = [], []
    for i, c in enumerate(clips):
        at = {b: k for k, b in enumerate(c["bones"])}
        F = int(c["frames"])
        k = 0 if i == 0 else min(int(round(blend * fps)), F - 1, len(tracks[common[0]]) - 1 if common else 0)
        k = max(k, 0)
        start = (len(tracks[common[0]]) if common else 0) - k
        starts.append(start)
        if k:
            w = np.arange(1, k + 1, dtype=float) / (k + 1)
            w = (w * w * (3 - 2 * w))[:, None]
        for b in common:
            new = list(c["tracks"][at[b]])
            if k:
                old = tracks[b][-k:]
                if b.lower().startswith(cut_prefix):
                    mixed = new[:k]
                else:
                    ta, tb = np.array([f[0] for f in old], float), np.array([f[0] for f in new[:k]], float)
                    qa, qb = np.array([f[1] for f in old], float), np.array([f[1] for f in new[:k]], float)
                    sa = np.array([f[2] for f in old], float).reshape(k, -1)
                    sb = np.array([f[2] for f in new[:k]], float).reshape(k, -1)
                    tm, qm, sm = ta * (1 - w) + tb * w, qslerp(qa, qb, w), sa * (1 - w) + sb * w
                    mixed = [(tuple(tm[j]), tuple(qm[j]), tuple(sm[j])) for j in range(k)]
                tracks[b] = tracks[b][:-k] + mixed + new[k:]
            else:
                tracks[b] += new
        ann += [dict(x, time=float(x.get("time", 0.0)) + start / fps) for x in c.get("annotations") or []]
    joins, worst_bones = [], []
    for c, d in zip(clips, clips[1:]):       # the largest local turn of a body bone across each join, degrees
        body = [x for x in join_turns(c, d) if not x[0].lower().startswith(cut_prefix)]
        joins.append(body[0][1] if body else 0.0)
        worst_bones.append([f"{b} {deg}" for b, deg, _dt in body[:3]])
    first = clips[0]
    idx = [first["bone_indices"][first["bones"].index(b)] for b in common] if first.get("bone_indices") else None
    n = len(tracks[common[0]]) if common else 0
    return dict(first, fps=float(fps), frames=n, duration=(n - 1) / fps, bones=common, bone_indices=idx,
                tracks=[tracks[b] for b in common], annotations=ann,
                concatenated=[int(c["frames"]) for c in clips], part_starts=starts, blend_frames=int(round(blend * fps)),
                join_turn_deg=joins, join_worst=worst_bones)


def skyrim_locals(clip: dict, sk: Rig):
    """(F, B, 3) / (F, B, 4) Skyrim local transforms: rest everywhere, clip tracks where the clip has them."""
    F = clip["frames"]
    lt = np.repeat(sk.t[None], F, axis=0)
    lq = np.repeat(sk.q[None], F, axis=0)
    for k, name in enumerate(clip["bones"]):
        i = sk.index.get(name)
        if i is None:
            continue
        tr = clip["tracks"][k]
        lt[:, i, :] = [sk.t[i] if f[0] is None else f[0] for f in tr]
        lq[:, i, :] = [f[1] for f in tr]
    return lt, lq


def hold_pose(clip: dict, pose: Dict[str, tuple]) -> dict:
    """The clip with the bones of `pose` ({Skyrim bone: local rotation}) held at that rotation on every frame (their
    translations kept); bones the clip does not key are added. Why (owner, game 24: "Look at the grip"): Skyrim's
    1hm_attackright keeps its empty left hand open (fingertips 4.8 cm off the dual idle's fist the whole clip), and
    dw1hm1hm_attackright starts from it, so the left fist held the axe half open; in the dual pack both hands always
    hold a weapon, so their fingers keep the dual idle's fists."""
    bones = list(clip["bones"])
    tracks = [list(t) for t in clip["tracks"]]
    F = clip["frames"]
    for name, q in pose.items():
        q = tuple(float(x) for x in q)
        if name in bones:
            k = bones.index(name)
            tracks[k] = [(f[0], q, f[2]) for f in tracks[k]]
        else:                                   # not keyed: added, at the rig's rest translation (skyrim_locals)
            bones.append(name)
            tracks.append([(None, q, (1.0, 1.0, 1.0))] * F)
    return dict(clip, bones=bones, tracks=tracks)


def finger_pose(clip: dict, frame: int = 0, word: str = "Finger") -> Dict[str, tuple]:
    """{bone: local rotation} of the clip's finger bones (names holding `word`) at `frame`."""
    return {n: tuple(clip["tracks"][k][frame][1]) for k, n in enumerate(clip["bones"]) if word in n}


UPRIGHT_BODY = ("COM", "Pelvis", "Spine", "Thigh", "Calf", "Foot", "Toe")


def body_bones(names, words=UPRIGHT_BODY):
    """Indexes of the body bones a clip on Starfield's upper-body layer should not bend (COM, pelvis, spine, legs):
    names holding one of `words` as a whole word ("NPC Spine1 [Spn1]" holds Spine, "NPC R Thigh [RThg]" Thigh)."""
    out = []
    for i, n in enumerate(names):
        parts = n.replace("[", " ").replace("]", " ").split()
        if any(p.rstrip("0123456789") == w for p in parts for w in words):
            out.append(i)
    return out


def _yaw_about_z(q, axis):
    """(F,) angle (radians) about world Z of `axis` (a bone-local vector) rotated by the world rotations q (F, 4), as
    measured from world +Y (Skyrim's forward): a rotation by phi about Z takes +Y to (-sin phi, cos phi)."""
    f = qrot(q, np.broadcast_to(axis, q.shape[:-1] + (3,)))
    return np.arctan2(-f[..., 0], f[..., 1])


def upright_body(clip: dict, sk: Rig, bones=None, still=("Neck", "Head"), chest="NPC Spine2 [Spn2]") -> dict:
    """The clip with the body bones (body_bones: COM, pelvis, spine, legs) at the skeleton's rest pose on every frame,
    for Skyrim's casting clips on Starfield's upper-body layer (scripts/magic/cast_pack.py). Their stance turns the
    whole body ~60 degrees side-on, lowers it and leans it forward over bent knees (research log 2026-12-09); over
    Starfield's straight legs that showed as a deep hunch.
    - the bones named with a word in `still` (neck, head) and all below them are at rest too: the head sits on the upright
      chest facing forward. Tried before (2026-12-10, in game): the neck's world rotation kept (Skyrim's neck is twisted
      ~60 degrees and bent ~48 forward against its side-on, leaning chest) pushed the head forward and aside and swung it
      ~85 degrees in the first frames of the release; Skyrim's head itself faces ahead (yaw within ~3 degrees);
    - the other bones hanging off the body (the clavicles, so the arms) keep their world rotation turned about the
      vertical by the chest's side-on twist (the `chest` bone's yaw from its rest facing): the arm faces forward with
      the chest, its height and reach as in Skyrim. Tried before (2026-12-09, in game): the arms' plain world rotation
      folded the right arm against the side, hand up by the helmet (it is posed for a turned chest); the arms' pose
      relative to the chest put the hand at chin height and the throw above the head (it is posed for a chest leaning
      17 degrees forward);
    - their children keep their local rotations.
    Bone lengths (local translations) are kept; the root's tracks too."""
    lt, lq = skyrim_locals(clip, sk)
    _wt, wq = sk.fk(lt, lq)
    reset = set(body_bones(sk.names) if bones is None else bones)
    head = set(body_bones(sk.names, still))
    for i, p in enumerate(sk.parents):                                 # parents come first: whole subtrees
        if p in head:
            head.add(i)
    reset |= head
    _rt, rq = sk.rest_world()
    ci = sk.index.get(chest)
    if ci is not None:
        fwd = qrot(qinv(rq[ci]), np.array([0.0, 1.0, 0.0]))            # the chest's forward, in its own frame
        twist = _yaw_about_z(wq[:, ci], fwd) - _yaw_about_z(rq[ci][None], fwd)[0]
    else:
        twist = np.zeros(clip["frames"])
    half = -0.5 * twist
    untwist = np.stack([np.zeros_like(half), np.zeros_like(half), np.sin(half), np.cos(half)], axis=-1)
    nlt, nlq = lt.copy(), lq.copy()
    nwq = np.empty_like(wq)
    for i, p in enumerate(sk.parents):
        if i in reset:
            nlt[:, i], nlq[:, i] = sk.t[i], sk.q[i]
            nwq[:, i] = nlq[:, i] if p < 0 else qmul(nwq[:, p], nlq[:, i])
        elif p >= 0 and p in reset:
            nwq[:, i] = qmul(untwist, wq[:, i])
            nlq[:, i] = qmul(qinv(nwq[:, p]), nwq[:, i])
        else:
            nwq[:, i] = nlq[:, i] if p < 0 else qmul(nwq[:, p], nlq[:, i])
    scale = {n: [fr[2] if len(fr) > 2 else (1.0, 1.0, 1.0) for fr in tr] for n, tr in zip(clip["bones"], clip["tracks"])}
    one = [(1.0, 1.0, 1.0)] * clip["frames"]
    tracks = [[(nlt[f, i].copy(), nlq[f, i].copy(), scale.get(n, one)[f]) for f in range(clip["frames"])]
              for i, n in enumerate(sk.names)]
    return dict(clip, bones=list(sk.names), tracks=tracks, upright_bones=sorted(sk.names[i] for i in reset),
                chest_twist_deg=[round(float(np.degrees(x)), 1) for x in twist])


def retarget(clip: dict, sk: Rig, sf: Rig, unit: float = SKYRIM_M_PER_UNIT, weapon_in_hand: bool = False,
             left_weapon: bool = False, two_hand_grip: bool = False, body_profiles: Optional[Dict] = None,
             shoulder_offsets: Optional[Dict] = None, props: Optional[Dict[str, str]] = None,
             look_ahead_deg: float = 0.0, first_person: bool = False, view_back: float = 0.0,
             wrist_roll_max_deg: Optional[float] = None, follow_forearm: bool = False,
             hand_smooth: float = 0.0, view_up: float = 0.0, view_fov: Optional[Tuple[float, float]] = None,
             fp_dual: bool = False, wrist_hold_deg: Optional[float] = None,
             wrist_rate_deg: Optional[float] = None) -> Dict:
    """{"bones", "parents", "fps", "frames", "t" (F, B, 3) metres, "q" (F, B, 4), "world_t" (F, B, 3)} on sf.

    The weapon always sits in the fist at the vanilla grip (skeletonmap.GRIP). weapon_in_hand: also turn the gripping
    hand so that, held that way, the weapon points and faces as Skyrim's weapon node does (skeletonmap.WEAPON_AXES);
    the hand then differs from Skyrim's by a fixed ~20-30 deg, the blade not at all. Off, the hand follows Skyrim's
    hand and the blade differs by that angle instead.
    left_weapon (dual wield): WeaponLeft is held in the left fist at the mirror image of the right grip
    (skeletonmap.LEFT_GRIP) and, with weapon_in_hand, the left hand is turned so the left blade points as Skyrim's
    (the left weapon hangs rigidly off Skyrim's Shield node). Off, WeaponLeft keeps the WORLD rule.
    two_hand_grip (greatswords, battleaxes, warhammers): the left wrist is put back where Skyrim has it relative to
    the weapon on every frame (two-bone IK on the left arm), so the support hand stays on the handle; Starfield's arm
    proportions otherwise let it slide 3-6 cm (measured 2026-10-20 on Nordic Combat Animations' greatsword set).
    body_profiles (body_profiles.json): hands near the body keep their place relative to its surface (keep_contacts).
    shoulder_offsets ({side: body-frame quaternion}, shoulder_calibration): clavicles turned so the shoulders sit as
    Starfield's own clips have them (apply_shoulder_offsets); before the contacts, which then see the moved arms.
    first_person (1st-person skeletons on both sides): the wrists placed against the camera bone as Skyrim has them
    (camera_anchor; view_back / view_up / view_fov: Skyrim's view point and FOV against it), last;
    fp_dual (fp_dual_pack): the first-person dual-wield hand rules too: held bones placed after their hands
    (held_order) and camera_anchor's wrist-bend margin. Off, a first-person conversion is the one the first-person
    casting clips were verified with in game (casting session, 2026-12-11: 7 right-hand casts launched from one spot
    within 2 mm; WEAPON turned up to 4 deg and the right wrist up to 10 deg in mrh_precharge with the rules on); what hangs against a hand (weapon, hand
    IK targets) follows."""
    lt, lq = skyrim_locals(clip, sk)
    wt_sk, wq_sk = sk.fk(lt, lq)
    rt_sk, rq_sk = sk.rest_world()
    delta = qmul(wq_sk, qinv(rq_sk)[None])                             # (F, B, 4) world delta per Skyrim bone
    F, B = lq.shape[0], len(sf.names)
    rt_sf, rq_sf = sf.rest_world()
    # which Skyrim delta drives each Starfield bone
    drive: Dict[int, list] = {}
    for a, b in M.MAP.items():
        if a in sk.index and b in sf.index:
            drive[sf.index[b]] = [("full", sk.index[a])]
    for a, parts in M.SPLIT.items():
        if a not in sk.index:
            continue
        acc = 0.0
        for b, w in parts:
            acc += w
            if b in sf.index:
                drive[sf.index[b]] = [("split", sk.index[a], acc)]
    world_src = {sf.index[b]: sk.index[a] for b, a in M.WORLD.items() if b in sf.index and a in sk.index}
    align = rest_alignment(sk, sf, rt_sk, rt_sf)                       # Starfield bone -> world swing onto Skyrim's rest
    low = {n.lower(): i for i, n in enumerate(sf.names)}
    grip_table = dict(M.GRIP)
    axes_table = dict(M.WEAPON_AXES)
    if left_weapon:
        grip_table.update(M.LEFT_GRIP)
        axes_table.update(M.LEFT_WEAPON_AXES_FP if first_person and fp_dual else M.LEFT_WEAPON_AXES)
    grips = {low[k]: (sf.index[h], np.array(t, float), np.array(q, float) / np.linalg.norm(q))
             for k, (h, t, q) in grip_table.items() if k in low and h in sf.index}
    targets = {low[k]: sf.index[h] for k, h in M.HAND_TARGETS.items() if k in low and h in sf.index}
    weapon_axes = {low[k]: (sk.index[src], np.array(q, float) / np.linalg.norm(q))
                   for k, (src, q) in axes_table.items() if k in low and src in sk.index}
    # held bones come after their hands in the pass (held_order); `first(a, b)`: a is placed before b
    after = {i: g[0] for i, g in grips.items()}
    after.update({i: h for i, h in targets.items() if i not in after})
    for i in world_src:
        hand = sf.index.get("R_Wrist" if not sf.names[i].startswith(("L_", "WeaponLeft")) else "L_Wrist")
        if hand is not None and i not in after:
            after[i] = hand
    if first_person and not fp_dual:          # rig order: the first-person casting clips as verified in game
        order, pos = list(range(len(sf.parents))), list(range(len(sf.parents)))
    else:
        order, pos = held_order(sf.parents, after)

    def first(a, b):
        return pos[a] < pos[b]
    hand_follow = {}                                                   # gripping hand -> (Skyrim weapon, axes, grip q)
    if weapon_in_hand:
        for i, (h, _gt, gq) in grips.items():
            if i in weapon_axes and first(h, i):
                hand_follow[h] = (weapon_axes[i][0], weapon_axes[i][1], gq)
    # Hand-overs: some Skyrim clips move the weapon node out of its hand (Nordic's battleaxe power attacks swing the
    # axe with the left hand alone: the Weapon node leaves the right hand by 1.4 m). There the weapon follows Skyrim's
    # weapon node from the nearer Starfield hand instead of the grip, and the hand that let go stops aiming it.
    sk_of = {b: a for a, b in M.MAP.items()}
    sk_hands = [sk.index[n] for n in (M.SUPPORT_HAND_SKYRIM, "NPC R Hand [RHnd]") if n in sk.index]
    sf_hand_of = {sk.index[a]: sf.index[b] for a, b in M.MAP.items() if a in sk.index and b in sf.index}
    handover = {}                                                      # weapon -> (weight (F,), Skyrim weapon)
    hk_of_weapon = {}                                                  # weapon -> its Skyrim hand
    for i, (h, _gt, _gq) in grips.items():
        src = weapon_axes.get(i, (None,))[0]
        hk = sk.index.get(sk_of.get(sf.names[h], ""))
        if src is None or hk is None:
            continue
        rel_now = qrot(qinv(wq_sk[:, hk]), wt_sk[:, src] - wt_sk[:, hk])
        rel_rest = qrot(qinv(rq_sk[hk]), rt_sk[src] - rt_sk[hk])
        dev = np.linalg.norm(rel_now - rel_rest[None], axis=-1)
        u = np.clip((dev - M.HANDOVER_UNITS[0]) / (M.HANDOVER_UNITS[1] - M.HANDOVER_UNITS[0]), 0.0, 1.0)
        w = u * u * (3 - 2 * u)
        if np.any(w > 0):
            handover[i] = (w, src)
            hk_of_weapon[i] = hk
    # COM movement scale: leg length (thigh joint -> ankle, both legs), so a crouch bends the knees as far as in
    # Skyrim and the feet stay on the ground (hip height overshoots: Starfield's thigh joint sits 11 cm below C_Hips)
    def leg(rig, rt, thigh, foot):
        if thigh in rig.index and foot in rig.index:
            return float(np.linalg.norm(rt[rig.index[thigh]] - rt[rig.index[foot]]))
        return None
    ls = [leg(sk, rt_sk, f"NPC {s} Thigh [{s}Thg]", f"NPC {s} Foot [{s}ft ]") for s in "LR"]
    lf = [leg(sf, rt_sf, f"{s}_Thigh", f"{s}_Foot") for s in "LR"]
    scale = (sum(lf) / (sum(ls) * unit)) if all(ls) and all(lf) else 1.0
    out_t = np.repeat(sf.t[None], F, axis=0)
    out_q = np.repeat(sf.q[None], F, axis=0)
    wt = np.zeros((F, B, 3))
    wq = np.zeros((F, B, 4))
    dsf = np.zeros((F, B, 4))                                          # Starfield world delta per bone
    dsf[..., 3] = 1.0
    # The extra world turn a hand_follow hand got (its aimed rotation against the one Skyrim's hand gives), carried to
    # the bones below it that follow Skyrim's own world deltas (the fingers): they keep their pose IN the hand.
    # Without it the left hand's dual-wield turn (~150 deg about the blade) left the fingers where Skyrim's were in the
    # world, splayed open (owner's run 2026-10-26: "the hand is still open").
    turn = np.zeros((F, B, 4))
    turn[..., 3] = 1.0
    rolled = {}                                                        # hand -> (F,) frames aimed by the half-rolled blade
    bend_caps = {}                                                     # first person: wrist name -> (F,) most bend
    for i in order:
        p = sf.parents[i]
        pw_t = wt[:, p, :] if p >= 0 else np.zeros((F, 3))
        pw_q = wq[:, p, :] if p >= 0 else np.tile([0.0, 0.0, 0.0, 1.0], (F, 1))
        pd = dsf[:, p, :] if p >= 0 else np.tile([0.0, 0.0, 0.0, 1.0], (F, 1))
        if p >= 0:          # a bone kept in its parent's frame (L_Cup, at rest) carries its parent's turn down
            turn[:, i, :] = turn[:, p, :]
        rule = drive.get(i)
        target_q, target_t = None, None
        if i in grips and first(grips[i][0], i):                       # weapon held as in vanilla clips
            h, gt, gq = grips[i]
            target_q = qmul(wq[:, h, :], np.broadcast_to(gq, (F, 4)))
            target_t = wt[:, h, :] + qrot(wq[:, h, :], np.broadcast_to(gt, (F, 3)))
            if i in handover:                                          # weapon out of its hand in Skyrim
                w, src = handover[i]
                dist = np.stack([np.linalg.norm(wt_sk[:, src] - wt_sk[:, k], axis=-1) for k in sk_hands], axis=1)
                near = np.array(sk_hands)[np.argmin(dist, axis=1)]
                anchor_sf = np.array([a if first(a, i) else h for a in (sf_hand_of.get(k, h) for k in near)])
                near = np.where(anchor_sf == h, hk_of_weapon[i], near)     # (hands placed after the weapon: own)
                free_t = wt[np.arange(F), anchor_sf] + (wt_sk[:, src] - wt_sk[np.arange(F), near]) * unit
                aq = np.broadcast_to(weapon_axes[i][1], (F, 4))
                if h in rolled:                                        # the same blade roll its hand was aimed with
                    aq = np.where(rolled[h][:, None], qmul(np.broadcast_to(BLADE_HALF_ROLL, (F, 4)), aq), aq)
                free_q = qmul(wq_sk[:, src, :], aq)
                target_t = target_t + (free_t - target_t) * w[:, None]
                target_q = np.stack([qslerp(target_q[f], free_q[f], float(w[f])) for f in range(F)])
            dsf[:, i, :] = qmul(target_q, qinv(rq_sf[i])[None])
        elif i in targets and first(targets[i], i):                    # IK targets on their hands
            h = targets[i]
            target_q, target_t = wq[:, h, :], wt[:, h, :]
            dsf[:, i, :] = qmul(target_q, qinv(rq_sf[i])[None])
        elif rule and rule[0][0] == "full":
            d = delta[:, rule[0][1], :]
            target_q = qmul(d, qmul(align.get(i, np.array([0.0, 0.0, 0.0, 1.0])), rq_sf[i])[None])
            if p >= 0 and i not in hand_follow:
                target_q = qmul(turn[:, p, :], target_q)
                turn[:, i, :] = turn[:, p, :]
            dsf[:, i, :] = d
        elif rule and rule[0][0] == "split":
            _k, src, w = rule[0]
            d = qslerp(pd, delta[:, src, :], w)
            target_q = qmul(d, rq_sf[i][None])
            if p >= 0 and i not in hand_follow:
                target_q = qmul(turn[:, p, :], target_q)
                turn[:, i, :] = turn[:, p, :]
            dsf[:, i, :] = d
        elif i in world_src:
            d = delta[:, world_src[i], :]
            hand = "R_Wrist" if not sf.names[i].startswith(("L_", "WeaponLeft")) else "L_Wrist"
            hi = sf.index.get(hand)
            target_q = qmul(d, rq_sf[i][None])
            if hi is not None and first(hi, i):
                off = rt_sf[i] - rt_sf[hi]
                target_t = wt[:, hi, :] + qrot(d, np.broadcast_to(off, (F, 3)))
            dsf[:, i, :] = d
        else:
            dsf[:, i, :] = pd
        if i in hand_follow:                                           # hand turned so the grip aims the blade
            src, aq, gq = hand_follow[i]
            follow = qmul(qmul(wq_sk[:, src, :], np.broadcast_to(aq, (F, 4))), np.broadcast_to(qinv(gq), (F, 4)))
            if first_person and fp_dual and target_q is not None:      # blade roll: whichever keeps Skyrim's hand
                alt = qmul(qmul(wq_sk[:, src, :], np.broadcast_to(qmul(BLADE_HALF_ROLL, aq), (F, 4))),
                           np.broadcast_to(qinv(gq), (F, 4)))
                use = np.abs(np.sum(alt * target_q, axis=-1)) > np.abs(np.sum(follow * target_q, axis=-1))
                if np.any(use):
                    follow = np.where(use[:, None], alt, follow)
                    rolled[i] = use
            w = next((hw for wi, (hw, _s) in handover.items() if grips[wi][0] == i), None)
            if w is not None and target_q is not None:                 # the hand let go: back to Skyrim's hand
                follow = np.stack([qslerp(follow[f], target_q[f], float(w[f])) for f in range(F)])
            if first_person and fp_dual and not follow_forearm and target_q is not None and p >= 0:   # Skyrim's + margin
                rest_i = np.asarray(sf.q[i], float)
                b_free = wrist_bend_deg(qmul(qinv(pw_q), target_q), rest_i, sf.t[i])
                b_aim = wrist_bend_deg(qmul(qinv(pw_q), follow), rest_i, sf.t[i])
                cap = b_free + FP_WRIST_OVER_SKYRIM_DEG
                over = b_aim > cap
                if np.any(over):
                    t = np.where(over, (b_aim - cap) / np.maximum(b_aim - b_free, 1e-6), 0.0)
                    follow = qslerp(follow, target_q, np.clip(t, 0.0, 1.0)[:, None])
                bend_caps[sf.names[i]] = cap
            if target_q is not None:
                turn[:, i, :] = qmul(follow, qinv(target_q))
            target_q = follow
            dsf[:, i, :] = qmul(target_q, qinv(rq_sf[i])[None])
        name = sf.names[i]
        if name in ("COM", "Root") and name in M.MAP.values():
            src = sk.index[[a for a, b in M.MAP.items() if b == name][0]]
            move = (wt_sk[:, src, :] - rt_sk[src][None]) * unit * scale
            target_t = rt_sf[i][None] + move
        if target_q is not None:
            out_q[:, i, :] = qmul(qinv(pw_q), target_q)
        if target_t is not None:
            out_t[:, i, :] = qrot(qinv(pw_q), target_t - pw_t)
        wq[:, i, :] = qmul(pw_q, out_q[:, i, :])
        wt[:, i, :] = pw_t + qrot(pw_q, out_t[:, i, :])
    shoulder_report = None
    if shoulder_offsets:
        before = sf.fk(out_t, out_q)
        out_t, out_q, shoulder_report = apply_shoulder_offsets(sf, out_t, out_q, shoulder_offsets)
        # bones held against a hand but hanging off the chest follow the moved hands (the weapon stays in the fist)
        held = {i: h for i, h in after.items() if first(h, i)}
        out_t, out_q, moved = reattach(sf, out_t, out_q, before, held)
        if shoulder_report is not None:
            shoulder_report = {**shoulder_report, "held_bones_moved_m": round(moved, 4)}
        wt = sf.fk(out_t, out_q)[0]
    grip_report = None
    if two_hand_grip:
        out_t, out_q, wt, grip_report = _support_hand(sk, sf, out_t, out_q, wt_sk, wq_sk, unit, low, weapon_axes)
    contact_report = None
    if body_profiles:
        sides = ("R",) if two_hand_grip else ("L", "R")                 # a two-hand grip keeps the left on the weapon
        out_t, out_q, contact_report = keep_contacts(sk, sf, out_t, out_q, wt_sk, wq_sk, body_profiles, unit, scale,
                                                     sides)
        wt = sf.fk(out_t, out_q)[0]
    look_report = None
    if look_ahead_deg:
        before = sf.fk(out_t, out_q)
        out_t, out_q, look_report = look_ahead(sf, out_t, out_q, look_ahead_deg)
        held = {i: g[0] for i, g in grips.items() if first(g[0], i)}  # nothing hand-held hangs off the head, but keep it
        out_t, out_q, _m = reattach(sf, out_t, out_q, before, held)
        wt = sf.fk(out_t, out_q)[0]
    prop_report = None
    if props:
        out_t, out_q, prop_report = place_props(sk, sf, out_t, out_q, wt_sk, wq_sk, unit, props)
        wt = sf.fk(out_t, out_q)[0]
    camera_report = None
    if first_person:
        before = sf.fk(out_t, out_q)
        pre_q = out_q.copy()
        out_t, out_q, camera_report = camera_anchor(sk, sf, out_t, out_q, wt_sk, wq_sk, unit, view_back=view_back,
                                                    bend_caps=bend_caps, follow_forearm=follow_forearm,
                                                    view_up=view_up, view_fov=view_fov,
                                                    bend_margin_deg=WRIST_BEND_MARGIN_DEG if fp_dual else None)
        if hand_smooth > 0:
            # the hand's turn away from Skyrim's pose in the forearm smoothed over hand_smooth frames: the aim is kept
            # where it moves slowly (the idle unchanged), the grip follows Skyrim's where the aim would snap it.
            # Owner, game 25 (2026-12-11): "that swing should keep that grip and follow it through"; the left wrist
            # bent 16 -> 75 deg in one frame of the left swing (Skyrim's own: 39 -> 48)
            out_q, smooth_report = smooth_hand_turn(sf, out_q, pre_q, hand_smooth)
            camera_report = dict(camera_report, hand_smooth=smooth_report)
        if follow_forearm:                       # the forearm follows Skyrim's: only a plain most-bend on the wrist
            out_q, bend_report = limit_wrist_bend(sf, out_q, FP_WRIST_BEND_MAX_DEG)
            camera_report = dict(camera_report, wrist_bend=bend_report)
        if wrist_hold_deg is not None or wrist_rate_deg is not None:   # the wrist steady, the arm swings (steady_wrist)
            out_q, steady_report = steady_wrist(sf, out_q, wrist_hold_deg, wrist_rate_deg)
            camera_report = dict(camera_report, steady_wrist=steady_report)
        held = {i: h for i, h in after.items() if first(h, i)}
        out_t, out_q, _m = reattach(sf, out_t, out_q, before, held)
        if wrist_roll_max_deg is not None:
            out_q, roll_report = forearm_takes_roll(sf, out_q, wrist_roll_max_deg)
            camera_report = dict(camera_report, forearm_roll=roll_report)
        wt = sf.fk(out_t, out_q)[0]
    return {"bones": sf.names, "parents": sf.parents, "fps": clip.get("fps"), "frames": F, "t": out_t, "q": out_q,
            "world_t": wt, "height_scale": scale, "two_hand_grip": grip_report, "contacts": contact_report,
            "shoulders": shoulder_report, "props": prop_report, "look_ahead": look_report,
            "first_person": camera_report}


def place_props(sk, sf, out_t, out_q, wt_sk, wq_sk, unit, props):
    """Hand-held props (2026-11-15, owner: Embry sweeps with no broom; Skyrim's sweep clips hold AnimObjectR, under
    NPC R Hand, at a fixed offset the whole clip): each Starfield prop bone (props {Skyrim bone: Starfield bone}) gets
    Skyrim's prop bone's WORLD rotation and its offset from its parent (the hand) in world space, from the Starfield
    parent's position: the prop keeps Skyrim's orientation (a converted Skyrim prop model keeps Skyrim's axes) and
    stays in the Starfield hand. Returns (t, q, {Starfield bone: {"from", "offset_m"}})."""
    out_t, out_q = out_t.copy(), out_q.copy()
    report = {}
    for sk_name, sf_name in props.items():
        if sk_name not in sk.index or sf_name not in sf.index:
            report[sf_name] = {"from": sk_name, "missing": True}
            continue
        si, fi = sk.index[sk_name], sf.index[sf_name]
        sp, fp = sk.parents[si], sf.parents[fi]
        if sp < 0 or fp < 0:
            report[sf_name] = {"from": sk_name, "missing": "no parent"}
            continue
        wt, wq = sf.fk(out_t, out_q)
        offset = (wt_sk[:, si] - wt_sk[:, sp]) * unit                       # world, metres
        want_t = wt[:, fp] + offset
        want_q = wq_sk[:, si]
        out_q[:, fi] = qmul(qinv(wq[:, fp]), want_q)
        out_t[:, fi] = qrot(qinv(wq[:, fp]), want_t - wt[:, fp])
        report[sf_name] = {"from": sk_name, "offset_m": [round(float(x), 3) for x in np.mean(offset, axis=0)]}
    return out_t, out_q, report


def _support_hand(sk, sf, out_t, out_q, wt_sk, wq_sk, unit, low, weapon_axes):
    """Two-hand grip: the left wrist at Skyrim's left-hand offset from the weapon, in the weapon's frame (Skyrim
    Weapon frame -> Starfield WEAPON frame through skeletonmap.WEAPON_AXES), reached by two-bone IK on the left arm."""
    names = M.SUPPORT_ARM
    wi = low.get("weapon")
    hk, wk = sk.index.get(M.SUPPORT_HAND_SKYRIM), sk.index.get("Weapon")
    if wi is None or hk is None or wk is None or any(n not in sf.index for n in names):
        return out_t, out_q, sf.fk(out_t, out_q)[0], None
    _src, axes = weapon_axes.get(wi, (None, np.array([0.0, 0.0, 0.0, 1.0])))
    rel_u = qrot(qinv(wq_sk[:, wk]), wt_sk[:, hk] - wt_sk[:, wk])              # Skyrim weapon frame, units
    off_axis = np.sqrt(rel_u[:, 0] ** 2 + rel_u[:, 2] ** 2)                    # from the haft (+Y)
    lo, hi = M.SUPPORT_ON_GRIP_UNITS
    u = np.clip((hi - off_axis) / (hi - lo), 0.0, 1.0)
    w = u * u * (3 - 2 * u)                                                     # 1 on the grip, 0 once let go
    rel = qrot(np.broadcast_to(qinv(axes), rel_u.shape[:-1] + (4,)), rel_u * unit)   # Starfield weapon frame, m
    wt, wq = sf.fk(out_t, out_q)
    ideal = wt[:, wi] + qrot(wq[:, wi], rel)
    end = wt[:, sf.index[names[2]]]
    before = np.linalg.norm(end - ideal, axis=-1)
    target = end + (ideal - end) * w[:, None]
    out_t, out_q, left = two_bone_ik(sf, out_t, out_q, *names, target)
    wt, _ = sf.fk(out_t, out_q)
    on = w > 0.999
    return out_t, out_q, wt, {"before_m": round(float(np.max(before[on])) if on.any() else 0.0, 4),
                              "mean_before_m": round(float(np.mean(before[on])) if on.any() else 0.0, 4),
                              "after_m": round(float(np.max(left[on])) if on.any() else 0.0, 4),
                              "released_frames": int(np.sum(w < 0.001))}


def ease_out(lt, lq, frames: int):
    """The last `frames` frames re-timed so the clip comes to rest on its last pose instead of stopping dead: frame
    F-1-n+k shows the pose at time (F-1-n) + n*h(k/n), h(u) = u + u^2 - u^3 (speed unchanged where the tail starts,
    zero at the last frame; same first and last pose, same length). Skyrim attacks end mid-step (1hm_attackright's left
    foot moves 11 cm in its last frame); Skyrim's behaviour hides that, a Starfield clip end shows it as a foot that
    slides back and stops dead."""
    lt, lq = np.asarray(lt, float), np.asarray(lq, float)
    F = lt.shape[0]
    n = min(int(frames), F - 1)
    if n < 2:
        return lt, lq
    out_t, out_q = lt.copy(), lq.copy()
    a = F - 1 - n
    for k in range(1, n):
        u = k / n
        s = a + n * (u + u * u - u ** 3)
        i = min(int(np.floor(s)), F - 2)
        w = s - i
        out_t[a + k] = lt[i] * (1 - w) + lt[i + 1] * w
        out_q[a + k] = qslerp(lq[i], lq[i + 1], w)
    return out_t, out_q


def blade_peak(rig: "Rig", t, q, bone: str = "Weapon", tip=(0.0, 0.0, 0.6)) -> Optional[int]:
    """Frame where the weapon tip moves fastest (k: between frames k and k + 1), or None without the bone. On the
    vanilla one-handed attacks this is the HitFrame within 1 frame in 39 of 41 clips, 2-3 frames in the other two
    (verified 2026-10-19; Starfield blades run along Weapon +Z), so it stands in for the hit frame Skyrim keeps in
    its behaviour graph rather than in the clip."""
    if bone not in rig.index or len(t) < 2:
        return None
    wt, wq = rig.fk(np.asarray(t, float), np.asarray(q, float))
    i = rig.index[bone]
    tips = wt[:, i] + qrot(wq[:, i], np.broadcast_to(np.asarray(tip, float), (len(wt), 3)))
    return int(np.argmax(np.linalg.norm(np.diff(tips, axis=0), axis=1)))


def rest_alignment(sk: "Rig", sf: "Rig", rt_sk=None, rt_sf=None, unit: float = SKYRIM_M_PER_UNIT) -> Dict[int, np.ndarray]:
    """Per driven Starfield bone, the world rotation (swing only) that turns its rest direction (to its mapped child)
    onto the Skyrim bone's rest direction. The two rest poses differ more than first assumed (measured 2026-10-19 on
    BodySlide's skeletons: upper arms 16 deg, clavicles 37 deg, finger joints 11-46 deg), so plain world deltas left
    arms and fingers consistently off (owner, in game: stiff arms, sword not in the fist); with the swing applied to
    the Starfield rest the bone points where the Skyrim bone points. Bones with several mapped children use
    skeletonmap.DIRECTION_CHILD; the trunk (NO_ALIGN) stays as it is."""
    if rt_sk is None:
        rt_sk, _ = sk.rest_world()
    if rt_sf is None:
        rt_sf, _ = sf.rest_world()
    out = {}
    for a, b in M.MAP.items():
        if a in M.NO_ALIGN or a not in sk.index or b not in sf.index:
            continue
        c = M.DIRECTION_CHILD.get(a)
        if c is None:
            kids = [n for n in sk.names if sk.parents[sk.index[n]] == sk.index[a] and M.MAP.get(n) in sf.index]
            if len(kids) != 1:
                continue
            c = kids[0]
        if c not in sk.index or M.MAP.get(c) not in sf.index:
            continue
        v_sk = rt_sk[sk.index[c]] - rt_sk[sk.index[a]]
        v_sf = rt_sf[sf.index[M.MAP[c]]] - rt_sf[sf.index[b]]
        if np.linalg.norm(v_sk) < 1e-9 or np.linalg.norm(v_sf) < 1e-9:
            continue
        swing = _from_to(v_sf[None], v_sk[None])[0]
        ref = M.ROLL_REF.get(a)
        if ref and all(r in sk.index and M.MAP.get(r) in sf.index for r in ref):
            axis = v_sk / np.linalg.norm(v_sk)
            u_sk = rt_sk[sk.index[ref[1]]] - rt_sk[sk.index[ref[0]]]
            u_sf = qrot(swing, rt_sf[sf.index[M.MAP[ref[1]]]] - rt_sf[sf.index[M.MAP[ref[0]]]])
            u_sk, u_sf = u_sk - axis * np.dot(u_sk, axis), u_sf - axis * np.dot(u_sf, axis)
            if np.linalg.norm(u_sk) > 1e-9 and np.linalg.norm(u_sf) > 1e-9:
                twist = _from_to(u_sf[None], u_sk[None])[0]           # both lie in the plane normal to the axis
                swing = qmul(twist, swing)
        out[sf.index[b]] = swing
    # leaves (finger tips, toes) take their parent's swing, so a corrected curl carries on to the tip
    for a, b in M.MAP.items():
        if a in M.NO_ALIGN or a not in sk.index or b not in sf.index or sf.index[b] in out:
            continue
        pa = sk.parents[sk.index[a]]
        pb = M.MAP.get(sk.names[pa]) if pa >= 0 else None
        if pb in sf.index and sf.index[pb] in out:
            out[sf.index[b]] = out[sf.index[pb]]
    return out


def _from_to(a, b):
    """(F, 4) quaternions turning vectors a onto b (F, 3)."""
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    c = np.cross(a, b)
    d = np.sum(a * b, axis=-1, keepdims=True)
    q = np.concatenate([c, 1.0 + d], axis=-1)
    flip = (d[..., 0] < -0.999999)                                     # opposite: any perpendicular axis
    if np.any(flip):
        perp = np.cross(a[flip], np.array([1.0, 0.0, 0.0]))
        small = np.linalg.norm(perp, axis=-1) < 1e-6
        perp[small] = np.cross(a[flip][small], np.array([0.0, 1.0, 0.0]))
        q[flip] = np.concatenate([perp, np.zeros((perp.shape[0], 1))], axis=-1)
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


LEGS = [("NPC L Foot [Lft ]", "L_Thigh", "L_Calf", "L_Foot"), ("NPC R Foot [Rft ]", "R_Thigh", "R_Calf", "R_Foot")]


def plant_feet(clip: dict, sk: Rig, sf: Rig, res: dict, unit: float = SKYRIM_M_PER_UNIT) -> Dict:
    """Foot planting: a two-bone IK per leg so each Starfield ankle sits as far above (or below) its own rest height as
    Skyrim's ankle does above its rest height, scaled like the COM (leg-length ratio); ankle x / y stay where the
    retarget put them, the knee keeps its bend plane, the foot keeps its world rotation. Returns res with "t", "q",
    "world_t" updated and "feet_planted": the largest ankle correction (m)."""
    lt, lq = skyrim_locals(clip, sk)
    wt_sk, _ = sk.fk(lt, lq)
    rt_sk, _ = sk.rest_world()
    rt_sf, _ = sf.rest_world()
    out_q = res["q"].copy()
    wt, wq = sf.fk(res["t"], out_q)
    scale = res.get("height_scale", 1.0)
    moved = 0.0
    for skf, th, ca, fo in LEGS:
        if not all(n in sf.index for n in (th, ca, fo)) or skf not in sk.index:
            continue
        i0, i1, i2, s = sf.index[th], sf.index[ca], sf.index[fo], sk.index[skf]
        A, B, C = wt[:, i0], wt[:, i1], wt[:, i2]
        T = C.copy()
        T[:, 2] = rt_sf[i2, 2] + (wt_sk[:, s, 2] - rt_sk[s, 2]) * unit * scale
        moved = max(moved, float(np.max(np.abs(T[:, 2] - C[:, 2]))))
        l1 = np.linalg.norm(B - A, axis=-1)
        l2 = np.linalg.norm(C - B, axis=-1)
        AT = T - A
        d = np.clip(np.linalg.norm(AT, axis=-1), np.abs(l1 - l2) + 1e-6, l1 + l2 - 1e-6)
        u = AT / np.linalg.norm(AT, axis=-1, keepdims=True)
        v = (B - A) - np.sum((B - A) * u, axis=-1, keepdims=True) * u          # knee direction off the A-T line
        vn = np.linalg.norm(v, axis=-1, keepdims=True)
        v = np.where(vn > 1e-9, v / np.where(vn > 1e-9, vn, 1.0), np.array([0.0, 1.0, 0.0]))
        cos_a = np.clip((l1 ** 2 + d ** 2 - l2 ** 2) / (2 * l1 * d), -1, 1)
        Bn = A + l1[:, None] * (cos_a[:, None] * u + np.sqrt(1 - cos_a ** 2)[:, None] * v)
        Tn = A + d[:, None] * u
        q1 = _from_to(B - A, Bn - A)
        thigh_w = qmul(q1, wq[:, i0])
        calf_vec = qrot(q1, C - B)
        q2 = _from_to(calf_vec, Tn - Bn)
        calf_w = qmul(q2, qmul(q1, wq[:, i1]))
        foot_w = wq[:, i2]                                                    # keep the foot's world rotation
        p0 = sf.parents[i0]
        parent_w = wq[:, p0] if p0 >= 0 else np.tile([0.0, 0.0, 0.0, 1.0], (len(A), 1))
        out_q[:, i0] = qmul(qinv(parent_w), thigh_w)
        # the calf / foot may hang off helper bones in between; walk up the actual parents
        def world_of(i, thigh_w=thigh_w, calf_w=calf_w):
            return {i0: thigh_w, i1: calf_w}.get(i)
        pc = sf.parents[i1]
        out_q[:, i1] = qmul(qinv(world_of(pc) if world_of(pc) is not None else wq[:, pc]), calf_w)
        pf = sf.parents[i2]
        out_q[:, i2] = qmul(qinv(world_of(pf) if world_of(pf) is not None else wq[:, pf]), foot_w)
        wt, wq = sf.fk(res["t"], out_q)
    res = dict(res)
    res["q"], res["world_t"], res["feet_planted"] = out_q, wt, round(moved, 4)
    return res


def check(clip: dict, sk: Rig, sf: Rig, res: dict, unit: float = SKYRIM_M_PER_UNIT) -> Dict:
    """Numbers that tell a good retarget from a broken one:
    segment_angle_change_deg: per mapped limb segment, how far the angle between the Skyrim and Starfield segment
      directions moves away from its rest value over the clip (0 = the limb turns exactly as in Skyrim);
    foot_lowest_m: lowest foot / toe height over the clip, Skyrim (scaled) vs Starfield (ground contact)."""
    lt, lq = skyrim_locals(clip, sk)
    wt_sk, _ = sk.fk(lt, lq)
    rt_sk, _ = sk.rest_world()
    rt_sf, _ = sf.rest_world()
    wt_sf = res["world_t"]
    segs = [("NPC L UpperArm [LUar]", "NPC L Forearm [LLar]"), ("NPC L Forearm [LLar]", "NPC L Hand [LHnd]"),
            ("NPC R UpperArm [RUar]", "NPC R Forearm [RLar]"), ("NPC R Forearm [RLar]", "NPC R Hand [RHnd]"),
            ("NPC L Thigh [LThg]", "NPC L Calf [LClf]"), ("NPC L Calf [LClf]", "NPC L Foot [Lft ]"),
            ("NPC R Thigh [RThg]", "NPC R Calf [RClf]"), ("NPC R Calf [RClf]", "NPC R Foot [Rft ]"),
            ("NPC Neck [Neck]", "NPC Head [Head]")]
    out = {}

    def ang(a, b):
        a = a / np.linalg.norm(a, axis=-1, keepdims=True)
        b = b / np.linalg.norm(b, axis=-1, keepdims=True)
        return np.degrees(np.arccos(np.clip(np.sum(a * b, axis=-1), -1, 1)))
    for a, b in segs:
        if not all(x in sk.index and M.MAP.get(x) in sf.index for x in (a, b)):
            continue
        ia, ib, ja, jb = sk.index[a], sk.index[b], sf.index[M.MAP[a]], sf.index[M.MAP[b]]
        rest = ang(rt_sk[ib] - rt_sk[ia], rt_sf[jb] - rt_sf[ja])
        cur = ang(wt_sk[:, ib] - wt_sk[:, ia], wt_sf[:, jb] - wt_sf[:, ja])
        out[f"{M.MAP[a]}->{M.MAP[b]}"] = round(float(np.max(np.abs(cur - rest))), 2)
    feet = [n for n in ("NPC L Toe0 [LToe]", "NPC R Toe0 [RToe]", "NPC L Foot [Lft ]", "NPC R Foot [Rft ]")
            if n in sk.index and M.MAP.get(n) in sf.index]
    sky = min(float(np.min(wt_sk[:, sk.index[n], 2])) for n in feet) * unit
    star = min(float(np.min(wt_sf[:, sf.index[M.MAP[n]], 2])) for n in feet)
    return {"segment_angle_change_deg": out, "foot_lowest_m": {"skyrim": round(sky, 3), "starfield": round(star, 3)}}
