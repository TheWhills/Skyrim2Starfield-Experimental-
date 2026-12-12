"""First-person preview of converted clips without the game: each clip read back from the .af files we wrote (CALUMI),
posed on Starfield's 1st-person skeleton and drawn from its Camera bone at the game's FOV - arms, hands and weapons
as simple shapes, several builds side by side, as an animated GIF (and a contact sheet PNG).

Why (owner, 2026-12-11, after game 31): "Do we have a way to render what it will look like out of game, like an
animation tool?" Each in-game test costs a close, an install and a relaunch; this compares builds before installing.
Not the game: no skin, no weapon models (a weapon is a line along its node's +Z, the blade axis of WEAPON and
WeaponLeft), no blending between clips; check it once against an in-game shot.

    python -I scripts\\armor\\fp_preview.py --calumi "<CALUMI.Animation.dll>" --starfield-data "<Starfield>\\Data" ^
        --build "game 18=C:\\Modding\\work\\s2s\\fp_dual_stage\\clips" --build "now=...\\clips15" ^
        --clip MeleeAttack_B --clip MeleeAttack_A --out preview.gif
"""
import argparse
import glob
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
sys.path.insert(0, HERE)
from fo4sf import retarget as R  # noqa: E402

HFOV_DEG = 85.0            # fFPWorldFOV
FPS = 30.0
# (bone, child, radius m) drawn as a tube; hands as a palm (wrist, index, pinky knuckles) and finger stubs
ARM = (("Biceps", "Forearm", 0.048), ("Forearm", "Wrist", 0.038))
FINGERS = (("Index1", "Index2"), ("Middle1", "Middle2"), ("Ring1", "Ring2"), ("Pinky1", "Pinky2"),
           ("Thumb", "Thumb1"), ("Thumb1", "Thumb2"))
WEAPONS = (("WEAPON", 0.70, (150, 205, 235)), ("WeaponLeft", 0.38, (215, 40, 40)))   # node, length (m), colour (fitted to game 31's idle shot: cutlass, rescue axe)
SKIN = (235, 190, 160)


def dense_track(keys, frames, rest, rotation):
    """(frames, 4|3) from sparse [(frame, value)] keys: held before the first and after the last key, slerped
    (rotations) or lerped between them; the rest value when there are no keys."""
    out = np.repeat(np.asarray(rest, float)[None], frames, axis=0)
    if not keys:
        return out
    keys = sorted(keys)
    fr = np.array([k[0] for k in keys], float)
    val = np.array([k[1] for k in keys], float)
    if rotation:                                   # one hemisphere, so slerp takes the short way
        for i in range(1, len(val)):
            if np.dot(val[i - 1], val[i]) < 0:
                val[i] = -val[i]
    for f in range(frames):
        j = int(np.searchsorted(fr, f, side="right"))
        if j == 0:
            out[f] = val[0]
        elif j >= len(fr):
            out[f] = val[-1]
        else:
            a, b = fr[j - 1], fr[j]
            t = 0.0 if b == a else (f - a) / (b - a)
            if rotation:
                out[f] = R.qslerp(val[j - 1][None], val[j][None], np.array([[t]]))[0]
            else:
                out[f] = val[j - 1] * (1 - t) + val[j] * t
    return out


def pose_from_readback(rb, sf, rig=None):
    """(lt, lq) per frame on the rig `sf` from af_writer.read_back(absolute=True) output; bones matched by name
    ignoring case. rig (af_writer.load_rig): the .rig the clip was read against; a bone whose rest there differs from
    the skeleton's keeps its motion relative to rest (Starfield's 1st-person .rig rests Camera 90 deg off the
    skeleton.nif's; vanilla clips key Camera, ours do not, so without this their view turns 90 deg)."""
    F = int(rb["frames"])
    lt = np.repeat(sf.t[None], F, axis=0).astype(float)
    lq = np.repeat(sf.q[None], F, axis=0).astype(float)
    by_lower = {n.lower(): i for i, n in enumerate(sf.names)}     # the .af says "Weapon", the skeleton "WEAPON"
    for name in rb["bones"]:
        i = by_lower.get(name.lower())
        if i is None:
            continue
        rq, rt = sf.q[i], sf.t[i]
        if rig is not None:
            k = {n.lower(): j for j, n in enumerate(rig["names"])}.get(name.lower())
            if k is not None:
                rq, rt = np.asarray(rig["q"][k], float), np.asarray(rig["t"][k], float)
        q = dense_track(rb["rotations"].get(name, []), F, rq, True)
        lq[:, i] = R.qmul(np.broadcast_to(R.qmul(sf.q[i], R.qinv(rq)), (F, 4)), q)    # onto the skeleton's rest
        lt[:, i] = dense_track(rb["translations"].get(name, []), F, rt, False) - rt + sf.t[i]
    return lt, lq


def mirror_name(n):
    """The other side's bone: R_x <-> L_x, WEAPON <-> WeaponLeft; centre bones are their own mirror."""
    if n.startswith("R_"):
        return "L_" + n[2:]
    if n.startswith("L_"):
        return "R_" + n[2:]
    return {"weapon": "WeaponLeft", "weaponleft": "WEAPON"}.get(n.lower(), n)


def mirror_pose(sf, lt, lq):
    """The clip mirrored left for right across the body's x = 0 plane (owner 2026-12-11: "look at Starfield's normal
    melee swing and build one for the left hand"). Each bone takes its mirror bone's world motion away from rest,
    reflected (a rotation's reflection across x = 0 is (x, -y, -z, w)), on its own rest; positions are reflected.
    Needs a skeleton whose sides mirror at rest (Starfield's 1st-person one does: positions to 1 mm, rest rotations
    one fixed turn apart). Returns local (lt, lq)."""
    F, B = lq.shape[:2]
    wt, wq = sf.fk(lt, lq)
    rt, rq = sf.rest_world()
    flip = np.array([1.0, -1.0, -1.0, 1.0])
    nwt, nwq = np.empty_like(wt), np.empty_like(wq)
    low = {x.lower(): k for k, x in enumerate(sf.names)}          # the .rig says "Weapon", the skeleton.nif "WEAPON"
    for i, n in enumerate(sf.names):
        j = low.get(mirror_name(n).lower(), i)
        delta = R.qmul(wq[:, j], np.broadcast_to(R.qinv(rq[j]), (F, 4))) * flip
        nwq[:, i] = R.qmul(delta, np.broadcast_to(rq[i], (F, 4)))
        nwt[:, i] = wt[:, j] * np.array([-1.0, 1.0, 1.0])
    out_t, out_q = lt.copy(), lq.copy()
    for i, pi in enumerate(sf.parents):
        if pi < 0:
            out_t[:, i], out_q[:, i] = nwt[:, i], nwq[:, i]
            continue
        inv = R.qinv(nwq[:, pi])
        out_q[:, i] = R.qmul(inv, nwq[:, i])
        out_t[:, i] = R.qrot(inv, nwt[:, i] - nwt[:, pi])
    return out_t, out_q


def side_bones(sf, side):
    """One arm: side's bones from the clavicle down (not the leg, eye or buttock bones) and its weapon node."""
    keep = [i for i, n in enumerate(sf.names) if n.startswith(side + "_")
            and not any(k in n for k in ("Thigh", "Calf", "Foot", "Toe", "Knee", "Butt", "Eye"))]
    keep.append({x.lower(): k for k, x in enumerate(sf.names)}["weapon" if side == "R" else "weaponleft"])
    return keep


def take_side(sf, lt, lq, st, sq, side="L"):
    """lt/lq with one arm's local tracks taken from (st, sq), frame by frame (the last frame held if shorter)."""
    keep = side_bones(sf, side)
    F = lt.shape[0]
    idx = np.minimum(np.arange(F), st.shape[0] - 1)
    out_t, out_q = lt.copy(), lq.copy()
    out_t[:, keep] = st[idx][:, keep]
    out_q[:, keep] = sq[idx][:, keep]
    return out_t, out_q


FINGER_KEYS = ("Thumb", "Index", "Middle", "Ring", "Pinky", "Cup")


def free_arm(sf, lt, lq, ft, fq, side="L"):
    """The clip's own motion for side's arm (Starfield moves its free hand out of the frame while the other swings),
    with the fingers held as the pose (ft, fq) has them at its first frame and the weapon node kept in the fist at
    that pose's grip (owner 2026-12-11: "copy how the other arm leaves the frame")."""
    low = {x.lower(): k for k, x in enumerate(sf.names)}
    fingers = [i for i, n in enumerate(sf.names) if n.startswith(side + "_") and any(k in n for k in FINGER_KEYS)]
    out_t, out_q = lt.copy(), lq.copy()
    out_t[:, fingers] = ft[0, fingers]
    out_q[:, fingers] = fq[0, fingers]
    w, h = low["weapon" if side == "R" else "weaponleft"], sf.index[side + "_Wrist"]
    gwt, gwq = sf.fk(ft[:1], fq[:1])
    inv = R.qinv(gwq[0, h])
    grip_t, grip_q = R.qrot(inv, gwt[0, w] - gwt[0, h]), R.qmul(inv, gwq[0, w])
    wt, wq = sf.fk(out_t, out_q)
    F = lt.shape[0]
    ww_q = R.qmul(wq[:, h], np.broadcast_to(grip_q, (F, 4)))
    ww_t = wt[:, h] + R.qrot(wq[:, h], np.broadcast_to(grip_t, (F, 3)))
    pi = sf.parents[w]
    pinv = R.qinv(wq[:, pi])
    out_q[:, w] = R.qmul(pinv, ww_q)
    out_t[:, w] = R.qrot(pinv, ww_t - wt[:, pi])
    return out_t, out_q


def on_screen(sf, lt, lq, bone, w=1920, h=1080):
    """(F,) bool: the bone inside the first-person view (85 deg wide, 16:9) in each frame."""
    wt, wq = sf.fk(lt, lq)
    pc, _ = camera_space(sf, wt, wq)
    px, d, _f = project(pc[:, sf.index[bone]], w, h)
    return (d > 0) & (px[:, 0] >= 0) & (px[:, 0] <= w) & (px[:, 1] >= 0) & (px[:, 1] <= h)


def strike_frame(sf, lt, lq, side="R", min_speed=0.10):
    """The first frame of side's strike: the wrist at half its top speed or more (metres a frame); None when the wrist
    never moves min_speed a frame (no strike, e.g. the draw)."""
    wt, _wq = sf.fk(lt, lq)
    v = np.r_[0.0, np.linalg.norm(np.diff(wt[:, sf.index[side + "_Wrist"]], axis=0), axis=1)]
    if v.max() < min_speed:
        return None
    return int(np.argmax(v >= 0.5 * v.max()))


def back_frame(sf, lt, lq, side="R", after=0):
    """The frame side's wrist comes back into the view after `after` (it having left it), or None."""
    on = on_screen(sf, lt, lq, side + "_Wrist")
    gone = False
    for f in range(after, len(on)):
        if not on[f]:
            gone = True
        elif gone:
            return f
    return None


def _axis_q(axis, deg):
    a = np.radians(deg) / 2
    v = np.zeros(4)
    v[axis], v[3] = np.sin(a), np.cos(a)
    return v


def hide_turn(sf, t1, q1, ft, fq, side, blade=0.70, margin=0.05, step=15, limit=90):
    """The smallest extra turn of side's wrist (a local quaternion) that takes the wrist and the held blade (`blade`
    metres along the weapon node's z) out of the view, in the one-frame pose (t1, q1); identity if already out or if
    no turn up to `limit` degrees per axis does it. Starfield's free hand is empty, so its out-of-view pose can leave a
    held blade showing (game 33: the cutlass tip at the bottom edge)."""
    low = {x.lower(): k for k, x in enumerate(sf.names)}
    w, wr = low["weapon" if side == "R" else "weaponleft"], sf.index[side + "_Wrist"]

    def outness(tq):
        tt, qq = free_arm(sf, t1, tq, ft, fq, side)
        wt, wq = sf.fk(tt, qq)
        pc, tc = camera_space(sf, wt, wq)
        ax = R.qrot(R.qinv(tc[0]), R.qrot(wq[0, w], np.array([0.0, 0.0, 1.0])))
        o = []
        for pt in (pc[0, wr], pc[0, w] + ax * blade, pc[0, w] + ax * blade * 0.5):
            px, d, _f = project(pt, 2.0, 2.0)
            o.append(float(np.abs(px - 1.0).max() - 1.0) if d > 0 else 9.0)
        return min(o)

    ident = np.array([0.0, 0.0, 0.0, 1.0])
    if outness(q1) > margin:
        return ident
    best = None
    angles = range(-limit, limit + 1, step)
    for ax_ in angles:
        for ay in angles:
            for az in angles:
                e = R.qmul(R.qmul(_axis_q(0, ax_), _axis_q(1, ay)), _axis_q(2, az))
                ang = 2 * np.degrees(np.arccos(min(1.0, abs(e[3]))))
                if best is not None and ang >= best[0]:
                    continue
                tq = q1.copy()
                tq[0, wr] = R.qmul(tq[0, wr], e)
                if outness(tq) > margin:
                    best = (ang, e)
    return ident if best is None else best[1]


def leave_frame(sf, lt, lq, ft, fq, side="L", ramp=4, strike=None, back=None, blade=0.70):
    """side's arm holds the pose (ft, fq) at its first frame, and leaves the view when the clip's own arm on that side
    does (owner 2026-12-11: "copy how the other arm leaves the frame"): over `ramp` frames it eases to the clip's
    farthest-out pose of that stretch, holds it while the clip's arm is out, and eases back. Following the clip's arm
    frame by frame instead swung the held weapon through the other blade's path (1 cm in MeleeAttack_A/C, frame 16);
    straight to the farthest-out pose the blades stay 7 cm or more apart while on screen. Starfield's free hand
    also crosses to the middle before it goes; with a weapon in it the blades met there, so that part is left out.
    The fingers keep the fist and the weapon stays in it throughout.
    strike (frame of the other hand's strike, strike_frame): the stretch around it starts early enough that the arm is
    out `ramp` frames before the strike, so it goes during the wind-up, as Skyrim's free hand does (owner 2026-12-11:
    "Yes" to Skyrim's timing); Starfield's own free hand only goes with the strike. back (the frame the other hand
    comes back into the view, back_frame): this arm is back in view a few frames before it, as in Skyrim (not when the
    other hand only shows mid-attack, as in MeleeAttackPower_B). While out, the wrist takes the smallest turn that
    hides the held blade too (hide_turn; ~33 deg in MeleeAttack_A/C), eased in and out with the arm."""
    free_t, free_q = free_arm(sf, lt, lq, ft, fq, side)
    held_t, held_q = hold_side(sf, lt, lq, ft, fq, side)
    out = ~on_screen(sf, free_t, free_q, side + "_Wrist")
    F = lt.shape[0]
    if not out.any():
        return held_t, held_q
    weight = np.zeros(F)
    target = np.arange(F)
    runs, f = [], 0
    while f < F:
        if out[f]:
            g = f
            while g + 1 < F and out[g + 1]:
                g += 1
            runs.append((f, g))
            f = g + 1
        else:
            f += 1
    wt_, wq_ = sf.fk(free_t, free_q)                             # how far out of the view the clip's wrist is
    pc_, _tc = camera_space(sf, wt_, wq_)
    px_, d_, _f = project(pc_[:, sf.index[side + "_Wrist"]], 2.0, 2.0)
    far = np.where(d_ > 0, np.abs(px_ - 1.0).max(axis=1), 1e9)
    pose = [a + int(np.argmax(far[a:b + 1])) for a, b in runs]   # the farthest-out pose of each stretch
    if strike is not None:
        for n, (a, b) in enumerate(runs):
            if b >= strike:
                a = max(0, min(a, strike - ramp))
                if back is not None and back > b - ramp and back - 2 * ramp > strike:
                    b = min(b, back - 2 * ramp)                  # back in view a few frames before the other hand
                runs[n] = (a, b)
                break
    wr = sf.index[side + "_Wrist"]
    for (a, b), k in zip(runs, pose):
        free_t[a:b + 1], free_q[a:b + 1] = free_t[k].copy(), free_q[k].copy()   # straight there, held
        e = hide_turn(sf, free_t[k:k + 1], free_q[k:k + 1], ft, fq, side, blade)
        free_q[a:b + 1, wr] = R.qmul(free_q[a:b + 1, wr], np.broadcast_to(e, (b + 1 - a, 4)))
        weight[a:b + 1] = 1.0
        for k in range(1, ramp + 1):
            x = 1.0 - k / (ramp + 1)
            s = x * x * (3 - 2 * x)                                   # smoothstep
            if a - k >= 0 and s > weight[a - k]:
                weight[a - k], target[a - k] = s, a
            if b + k < F and s > weight[b + k]:
                weight[b + k], target[b + k] = s, b
    arm = [i for i in side_bones(sf, side) if not any(k in sf.names[i] for k in FINGER_KEYS)]
    out_t, out_q = held_t.copy(), held_q.copy()
    for f in range(F):
        if weight[f] <= 0:
            continue
        g = target[f]
        out_q[f, arm] = R.qslerp(held_q[f, arm], free_q[g, arm], np.full((len(arm), 1), weight[f]))
        out_t[f, arm] = held_t[f, arm] * (1 - weight[f]) + free_t[g, arm] * weight[f]
    return free_arm(sf, out_t, out_q, ft, fq, side)          # the weapon back in the fist after the blend


def hold_side(sf, lt, lq, ht, hq, side="R"):
    """lt/lq with one arm (side_bones) replaced by the pose (ht, hq) at its first frame: the other hand keeps a steady
    grip while this one swings."""
    return take_side(sf, lt, lq, ht[:1], hq[:1], side)


def camera_space(sf, wt, wq, cam="Camera"):
    """(F, B, 3) every bone in the camera's view: x right, y ahead, z up (the camera's rest axes in the world)."""
    jc = sf.index[cam]
    _rt, rq = sf.rest_world()
    F, B = wt.shape[:2]
    to_cam = R.qmul(wq[:, jc], np.broadcast_to(R.qinv(rq[jc]), (F, 4)))
    rel = wt - wt[:, jc][:, None]
    return R.qrot(np.repeat(R.qinv(to_cam)[:, None], B, axis=1), rel), to_cam


def project(p, w, h, hfov_deg=HFOV_DEG):
    """Pixels (x, y) and depth of camera-space points (x right, y ahead, z up); the same focal length both ways."""
    p = np.asarray(p, float)
    f = (w / 2) / np.tan(np.radians(hfov_deg) / 2)
    d = p[..., 1]
    safe = np.where(d > 1e-6, d, 1e-6)
    return np.stack([w / 2 + f * p[..., 0] / safe, h / 2 - f * p[..., 2] / safe], -1), d, f


def shapes(sf, pc, to_cam, wq, f):
    """The frame's drawable shapes in camera space: [(depth, kind, points (n,3), radius m, colour)]."""
    out = []
    ix = sf.index
    for s in "LR":
        for a, b, r in ARM:
            if f"{s}_{a}" in ix and f"{s}_{b}" in ix:                    # a bone the skeleton lacks is not drawn
                pa, pb = pc[ix[f"{s}_{a}"]], pc[ix[f"{s}_{b}"]]
                out.append(((pa[1] + pb[1]) / 2, "tube", np.stack([pa, pb]), r, SKIN))
        if all(f"{s}_{k}" in ix for k in ("Wrist", "Index1", "Pinky1")):
            palm = np.stack([pc[ix[f"{s}_Wrist"]], pc[ix[f"{s}_Index1"]], pc[ix[f"{s}_Pinky1"]]])
            out.append((palm[:, 1].mean(), "poly", palm, 0.0, tuple(int(c * 0.92) for c in SKIN)))
        for a, b in FINGERS:
            if f"{s}_{a}" in ix and f"{s}_{b}" in ix:
                pa, pb = pc[ix[f"{s}_{a}"]], pc[ix[f"{s}_{b}"]]
                out.append(((pa[1] + pb[1]) / 2, "tube", np.stack([pa, pb]), 0.011, tuple(int(c * 0.85) for c in SKIN)))
    for node, length, col in WEAPONS:
        if node not in ix:
            continue
        i = ix[node]
        axis = R.qrot(R.qinv(to_cam[f]), R.qrot(wq[f, i], np.array([0.0, 0.0, 1.0])))
        base = pc[i] - axis * 0.10
        tip = pc[i] + axis * length
        out.append(((base[1] + tip[1]) / 2, "tube", np.stack([base, tip]), 0.012, col))
        out.append((tip[1], "dot", tip[None], 0.022, col))
    return out


def render(shp, w, h, label=""):
    """One panel (PIL image) from shapes(): far first, tubes as thick lines scaled by depth."""
    from PIL import Image, ImageDraw
    ss = 2
    im = Image.new("RGB", (w * ss, h * ss), (205, 205, 210))
    d = ImageDraw.Draw(im)
    d.rectangle([0, h * ss // 2, w * ss, h * ss], fill=(225, 225, 228))       # floor below the horizon
    for depth, kind, pts, r, col in sorted(shp, key=lambda s: -s[0]):
        if np.any(pts[:, 1] < 0.05):
            continue
        px, dep, fpx = project(pts, w * ss, h * ss)
        if kind == "tube":
            width = max(1, int(fpx * r * 2 / max(float(dep.mean()), 0.05)))
            d.line([tuple(px[0]), tuple(px[1])], fill=col, width=width)
            for q, dq in zip(px, dep):
                rr = fpx * r / max(float(dq), 0.05)
                d.ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=col)
        elif kind == "poly":
            d.polygon([tuple(q) for q in px], fill=col, outline=tuple(int(c * 0.8) for c in col))
        elif kind == "dot":
            rr = fpx * r / max(float(dep[0]), 0.05)
            d.ellipse([px[0][0] - rr, px[0][1] - rr, px[0][0] + rr, px[0][1] + rr], fill=col)
    im = im.resize((w, h), Image.LANCZOS)
    if label:
        ImageDraw.Draw(im).text((6, 4), label, fill=(170, 0, 0))
    return im


def clip_frames(sf, lt, lq, w, h, label):
    wt, wq = sf.fk(lt, lq)
    pc, to_cam = camera_space(sf, wt, wq)
    return [render(shapes(sf, pc[f], to_cam, wq, f), w, h, f"{label}  f{f}") for f in range(wt.shape[0])]


def find_clip(build_dir, clip):
    hits = [p for p in glob.glob(os.path.join(build_dir, "**", clip + ".af"), recursive=True)]
    return hits[0] if hits else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--calumi", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--build", action="append", required=True,
                    help="label=folder holding the built .af files; label=folder|mirror mirrors them left for "
                         "right; a trailing #Clip plays that clip in this column")
    ap.add_argument("--clip", action="append", required=True, help="clip name, e.g. MeleeAttack_B")
    ap.add_argument("--out", required=True, help="the GIF; a contact sheet PNG goes beside it")
    ap.add_argument("--size", default="480x270")
    ap.add_argument("--slow", type=float, default=2.0, help="playback slowed this many times")
    ap.add_argument("--hold-right", help="a clip (.af) whose first frame the right arm holds in mirrored builds")
    ap.add_argument("--no-left-weapon", action="store_true", help="hide WeaponLeft (vanilla one-handed clips move it too)")
    a = ap.parse_args(argv)
    from PIL import Image, ImageDraw
    import hkx_to_af
    from fo4sf import af_writer
    w, h = (int(x) for x in a.size.lower().split("x"))
    global WEAPONS
    if a.no_left_weapon:
        WEAPONS = tuple(x for x in WEAPONS if x[0] != "WeaponLeft")
    _sky, sf_rx, rig_rx = hkx_to_af.skeleton_sources(True)
    _n, nif_data = hkx_to_af.starfield_find(a.starfield_data, sf_rx)
    sf = R.rig_from_nif(nif_data)
    _n, rig_data = hkx_to_af.starfield_find(a.starfield_data, rig_rx, ("starfield - animations",))
    builds = [b.split("=", 1) for b in a.build]
    hold = None
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        rig_path = os.path.join(tmp, "skeleton.rig")
        with open(rig_path, "wb") as fh:
            fh.write(rig_data)
        rig = af_writer.load_rig(a.calumi, rig_path)
        for clip in a.clip:
            cols = []
            for label, folder in builds:
                folder, _, own_clip = folder.partition("#")         # label=folder#Clip: this column plays Clip
                mirror = folder.endswith("|mirror")
                folder = folder[:-len("|mirror")] if mirror else folder
                path = find_clip(folder, own_clip or clip)
                if path is None:
                    print(f"{label}: no {clip}.af in {folder}")
                    cols.append(None)
                    continue
                lt, lq = pose_from_readback(af_writer.read_back(a.calumi, path, rig_path), sf, rig)
                if mirror:
                    lt, lq = mirror_pose(sf, lt, lq)
                    if a.hold_right:
                        if hold is None:
                            hold = pose_from_readback(af_writer.read_back(a.calumi, a.hold_right, rig_path), sf, rig)
                        lt, lq = hold_side(sf, lt, lq, *hold, side="R")
                cols.append(clip_frames(sf, lt, lq, w, h, f"{label} - {own_clip or clip}"))
            n = max(len(c) for c in cols if c)
            for f in range(n):
                row = Image.new("RGB", (w * len(cols), h), (0, 0, 0))
                for k, c in enumerate(cols):
                    if c:
                        row.paste(c[min(f, len(c) - 1)], (k * w, 0))
                draw = ImageDraw.Draw(row)
                for k in range(1, len(cols)):                 # a divider, so one column's arm is not read as the next's
                    draw.rectangle([k * w - 2, 0, k * w + 1, h], fill=(40, 40, 40))
                rows.append(row)
    rows[0].save(a.out, save_all=True, append_images=rows[1:], duration=int(1000 / FPS * a.slow), loop=0)
    step = max(1, len(rows) // 24)
    pick = rows[::step][:24]
    sheet = Image.new("RGB", (pick[0].width, pick[0].height * len(pick)))
    for k, r in enumerate(pick):
        sheet.paste(r, (0, k * r.height))
    sheet.save(os.path.splitext(a.out)[0] + "_sheet.png")
    print(f"{len(rows)} frames -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
