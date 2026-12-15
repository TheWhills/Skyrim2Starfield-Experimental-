"""Invisible ramps over stair steps in a collision mesh (metres, z up).

Skyrim's collision often models stairs as real steps; Skyrim's character controller climbs them, Starfield's does not
glide over steps that tall (owner's Oct 2026 run, Alva's House: "you run into each one and eventually go up"). Bethesda's
own fix in their games is a stair-helper ramp: a sloped plane through the step nosings on a layer only the character
controller collides with, so the player walks a slope while items and projectiles still meet the steps.

stair_ramps(points, triangles) finds runs of at least MIN_STEPS steps and returns ramp triangles. A step is an
up-facing flat region whose minimum-area rectangle is narrow (STEP_DEPTH) and longer than deep; consecutive steps are
parallel, offset the same way along the stair direction by about one run, higher by one rise (RISE), and overlap
sideways. The ramp runs through the step nosings (front edges), from one run before the first step (the floor below,
when a flat surface is there) to the landing above (when there is one), so uneven flights get a ramp that bends with
them and no nosing pokes through. Parts steeper than MAX_SLOPE are laid back from above (the ramp floats over the lower
steps and reaches further out over the floor). Nothing is returned for meshes that are already ramps.

Vanilla Starfield (2026-12-10 survey of 1086 "stair"/"step"/"ramp" meshes, docs/ai/research-log.md): 371 carry a
layer-31 helper parallel to the steps (median 0.4 degrees off the step angle), through the nosings or ~6 cm above them,
never steeper than 45 degrees; the 41 flights without one have 0.2 m rises.
"""
import math

UP = 0.97                       # |normal z| for a flat, up-facing triangle
SAME_Z = 0.012                  # metres: one tread
RISE = (0.06, 0.45)             # metres between consecutive steps
RUN = (0.10, 1.00)              # metres between consecutive step front edges (Imperial tower stairs: 0.82)
STEP_DEPTH = (0.10, 1.05)       # the short side of a step's rectangle (Dawnguard 0.76, Imperial tower 0.87)
MIN_LENGTH = 0.35               # the long side
PARALLEL = math.radians(12)
MIN_STEPS = 3
SHORT_RISE = 0.25               # metres: two steps and a landing (three risers) make a flight when the rise is over this.
                                # Bleak Falls' log stairs (NorPlatWallStair01/02, 2026-12-14): 0.34 m rises, two logs and
                                # the platform's edge in each model, side by side at one height; Starfield's own
                                # helper-less flights have 0.2 m rises (survey above), so lower two-step pieces stay as
                                # they are
MIN_SIDE_OVERLAP = 0.5          # of the narrower step
MAX_SLOPE = 44.0                # degrees: Starfield ships 178 helpers at 45 (none steeper) and FO4's ~46-degree ones
                                # stopped the player (meshcollision.STAIR_HELPER_MAX_SLOPE); 40 floated long 46-degree
                                # flights up to 1.3 m over their lower steps
BROKEN_SHARE = 0.8              # a flight whose steps share less than this of their usual width is ramped in slices
SLICE = 1.0                     # metres: about how wide each slice is
PROFILE_TOL = 0.01                 # metres a nosing may stand off the ramp where the profile is simplified


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                     - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out
    lo, hi = half(pts), half(reversed(pts))
    return lo[:-1] + hi[:-1]


def min_rect(pts):
    """Minimum-area rectangle of 2-D points: (angle of the long side, length, depth, centre (x, y))."""
    h = _hull(pts)
    best = None
    edges = [(h[i], h[(i + 1) % len(h)]) for i in range(len(h))] if len(h) > 1 else [((0, 0), (1, 0))]
    for a, b in edges:
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        c, s = math.cos(ang), math.sin(ang)
        us = [p[0] * c + p[1] * s for p in h]
        vs = [-p[0] * s + p[1] * c for p in h]
        du, dv = max(us) - min(us), max(vs) - min(vs)
        if best is None or du * dv < best[0]:
            cu, cv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
            centre = (cu * c - cv * s, cu * s + cv * c)
            best = (du * dv, ang, du, dv, centre) if du >= dv else (du * dv, ang + math.pi / 2, dv, du, centre)
    _area, ang, length, depth, centre = best
    return ang % math.pi, length, depth, centre


def treads(points, triangles):
    """Flat up-facing regions: [{z, pts: [(x, y)], area}], triangles joined when they share a vertex position (1 mm)
    at the same height."""
    flat = []
    for t in triangles:
        a, b, c = (points[i] for i in t)
        n = _cross(_sub(b, a), _sub(c, a))
        ln = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
        if ln < 2e-4 or abs(n[2]) / ln < UP:
            continue
        flat.append(((a, b, c), ln / 2))
    parent = list(range(len(flat)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    key_owner = {}
    for i, (tri, _area) in enumerate(flat):
        for p in tri:
            k = (round(p[0], 3), round(p[1], 3), round(p[2] / SAME_Z))
            j = key_owner.setdefault(k, i)
            if j != i:
                parent[find(i)] = find(j)
    groups = {}
    for i, (tri, area) in enumerate(flat):
        g = groups.setdefault(find(i), {"zs": [], "pts": [], "area": 0.0})
        g["zs"].extend(p[2] for p in tri)
        g["pts"].extend((p[0], p[1]) for p in tri)
        g["area"] += area
    return [{"z": sum(g["zs"]) / len(g["zs"]), "pts": g["pts"], "area": g["area"]} for g in groups.values()]


def _angle_diff(a, b):
    d = abs(a - b) % math.pi
    return min(d, math.pi - d)


def _span(pts, axis):
    vals = [p[0] * axis[0] + p[1] * axis[1] for p in pts]
    return min(vals), max(vals)


def _front_in_strip(pts, d, w, lo, hi):
    """Most forward point along d of a tread (pts: its triangles' vertices, three per triangle) between lo and hi
    sideways (along w): where a ramp running along d must already be at the tread's height. None if the tread does not
    reach into the strip."""
    best = None
    for k in range(0, len(pts) - 2, 3):
        tri = [(p[0] * d[0] + p[1] * d[1], p[0] * w[0] + p[1] * w[1]) for p in pts[k:k + 3]]
        cand = [dd for dd, ww in tri if lo <= ww <= hi]
        for (d0, w0), (d1, w1) in zip(tri, tri[1:] + tri[:1]):
            for edge in (lo, hi):
                if (w0 - edge) * (w1 - edge) < 0:
                    cand.append(d0 + (d1 - d0) * (edge - w0) / (w1 - w0))
        if cand:
            best = min(cand) if best is None else min(best, min(cand))
    return best


def stair_runs(points, triangles):
    """Runs of steps: [{steps: [tread], dir: (x, y) uphill, side: (x, y)}], each tread with its rectangle."""
    ts = treads(points, triangles)
    steps = []
    for t in ts:
        ang, length, depth, centre = min_rect(t["pts"])
        if STEP_DEPTH[0] <= depth <= STEP_DEPTH[1] and length >= MIN_LENGTH and length >= 1.5 * depth:
            steps.append(dict(t, ang=ang, length=length, depth=depth, centre=centre))
    steps.sort(key=lambda s: s["z"])
    # link each step to the next one up: parallel, one rise higher, one run further across the long side, overlapping.
    # The uphill direction is kept as a vector: a step's rectangle angle is taken modulo pi, so two parallel steps can
    # come out at 1 and 179 degrees with opposite normals (a sign per step broke such flights after two steps).
    nxt = {}
    for i, s in enumerate(steps):
        side = (math.cos(s["ang"]), math.sin(s["ang"]))
        normal = (-side[1], side[0])
        best = None
        for j in range(i + 1, len(steps)):
            u = steps[j]
            dz = u["z"] - s["z"]
            if dz > RISE[1]:
                break
            if dz < RISE[0] or _angle_diff(s["ang"], u["ang"]) > PARALLEL:
                continue
            off = (u["centre"][0] - s["centre"][0]) * normal[0] + (u["centre"][1] - s["centre"][1]) * normal[1]
            if not RUN[0] <= abs(off) <= RUN[1]:
                continue
            a0, a1 = _span(s["pts"], side)
            b0, b1 = _span(u["pts"], side)
            if min(a1, b1) - max(a0, b0) < MIN_SIDE_OVERLAP * min(a1 - a0, b1 - b0):
                continue
            sgn = 1 if off > 0 else -1
            up = (normal[0] * sgn, normal[1] * sgn)
            if abs(off) - (u["depth"] - s["depth"]) / 2 < RUN[0] / 2:
                continue                       # front edges in line: a strip at the foot of a riser, not the step below
            if best is None or dz < best[0]:
                best = (dz, j, up)
        if best:
            nxt[i] = (best[1], best[2])
    # chains from the lowest unused step up; a step left out of a chain too short to keep starts its own
    runs, used = [], set()
    for i in range(len(steps)):
        if i in used or i not in nxt:
            continue
        up = nxt[i][1]
        chain = [i]
        while chain[-1] in nxt and nxt[chain[-1]][0] not in used and nxt[chain[-1]][0] not in chain:
            j, v = nxt[chain[-1]]
            if v[0] * up[0] + v[1] * up[1] < math.cos(PARALLEL):
                break
            chain.append(j)
        if len(chain) < MIN_STEPS - 1:
            continue
        short = len(chain) < MIN_STEPS       # kept only with a landing above (stair_ramps), its steps free for others
        if not short:
            used.update(chain)
        runs.append({"steps": [steps[k] for k in chain], "dir": up, "side": (up[1], -up[0]), "short": short})
    return runs, ts


def _surface_at(ts, x, y, z, tol=0.05):
    """Height of a flat region at height z (within tol) whose rectangle contains (x, y), or None."""
    for t in ts:
        if abs(t["z"] - z) > tol:
            continue
        ang, length, depth, centre = min_rect(t["pts"])
        c, s = math.cos(ang), math.sin(ang)
        dx, dy = x - centre[0], y - centre[1]
        if abs(dx * c + dy * s) <= length / 2 + 0.02 and abs(-dx * s + dy * c) <= depth / 2 + 0.02:
            return t["z"]
    return None


def _landing_front(ts, d, w, lo, hi, z, tol, near, far):
    """Front edge (along d) of a flat region at height z (within tol) across the middle half of the strip lo..hi, when
    it lies between near and far: the landing a flight's last step leads onto, wherever its rectangle's centre is (a
    platform edge with posts at its ends is one wide region whose centre is behind the steps). None if there is none."""
    q = (hi - lo) / 4
    best = None
    for t in ts:
        if abs(t["z"] - z) > tol:
            continue
        f = _front_in_strip(t["pts"], d, w, lo + q, hi - q)
        if f is not None and near <= f <= far and (best is None or f < best[0]):
            best = (f, t["z"])
    return best


def _above(a, b, p):
    """How far b stands above the line a -> p (points (d, z), a[0] < b[0] < p[0])."""
    return b[1] - (a[1] + (p[1] - a[1]) * (b[0] - a[0]) / (p[0] - a[0]))


def ramp_profile(pts, max_slope=MAX_SLOPE, tol=PROFILE_TOL):
    """(d, z) points of a ramp over the nosings `pts` (sorted by d along the uphill direction): the lowest surface that
    is nowhere under a nosing, never goes down and is nowhere steeper than max_slope. That is the line through the
    nosings (one lower than a nosing before it raised to that one), laid back from above where it is steeper
    (z_i = max(nosing_i, z_i+1 - tan(max_slope) * gap)); a lifted bottom reaches further out at the lowest point's
    height. Points within tol of the line through their neighbours are dropped."""
    m = math.tan(math.radians(max_slope))
    z = [p[1] for p in pts]
    for i in range(1, len(z)):                                       # never down: no dip behind a high nosing
        z[i] = max(z[i], z[i - 1])
    for i in range(len(pts) - 2, -1, -1):
        z[i] = max(z[i], z[i + 1] - m * (pts[i + 1][0] - pts[i][0]))
    prof = [(p[0], zz) for p, zz in zip(pts, z)]
    if z[0] > pts[0][1] + 1e-9:
        prof.insert(0, (pts[0][0] - (z[0] - pts[0][1]) / m, pts[0][1]))
    out = [prof[0]]
    for k in range(1, len(prof) - 1):
        if abs(_above(out[-1], prof[k], prof[k + 1])) > tol:
            out.append(prof[k])
    return out + [prof[-1]]


def _height(profile, d):
    """Height of the profile at d (clamped to its ends: points are kept to 1 mm)."""
    d = min(max(d, profile[0][0]), profile[-1][0])
    for a, b in zip(profile, profile[1:]):
        if a[0] <= d <= b[0]:
            return a[1] + (b[1] - a[1]) * (d - a[0]) / (b[0] - a[0]) if b[0] > a[0] else max(a[1], b[1])
    return None


def stair_ramps(points, triangles):
    """(ramp points, ramp triangles, report list) for the stair runs found in this collision mesh (metres)."""
    runs, ts = stair_runs(points, triangles)
    out_p, out_t, report = [], [], []
    for r in runs:
        st, d, w = r["steps"], r["dir"], r["side"]
        # each step's front edge along the uphill dir, from its rectangle (the extreme point of a long tread turned a
        # few degrees is a far corner, not the edge where the ramp crosses it)
        fronts0 = [s["centre"][0] * d[0] + s["centre"][1] * d[1] - s["depth"] / 2 for s in st]
        zs0 = [s["z"] for s in st]
        n = len(st)
        rise = (zs0[-1] - zs0[0]) / (n - 1)
        run = (fronts0[-1] - fronts0[0]) / (n - 1)
        if run <= 0 or rise <= 0:
            continue
        # sideways extent: what every step shares (on a curving flight, the strip a straight ramp fits); the median
        # step's when that is too narrow (a tread split into pieces in the collision would lose the whole flight)
        spans = [_span(s["pts"], w) for s in st]
        lo, hi = max(a for a, _b in spans), min(b for _a, b in spans)
        mlo, mhi = sorted(a for a, _b in spans)[n // 2], sorted(b for _a, b in spans)[(n - 1) // 2]
        if hi - lo < MIN_LENGTH * 0.8:
            lo, hi = mlo, mhi
        if hi - lo < MIN_LENGTH * 0.8:
            continue
        strips = [(lo, hi)]
        if hi - lo < BROKEN_SHARE * (mhi - mlo):
            # a broken flight (steps missing their left or right part in turn): side-by-side slices across the usual
            # width, each through the steps that reach into it (Bleak Falls' hall stairs, 2026-12-14: 2.3 m shared of
            # 6.4 m)
            k = max(2, round((mhi - mlo) / SLICE))
            strips = [(mlo + (mhi - mlo) * i / k, mlo + (mhi - mlo) * (i + 1) / k) for i in range(k)]
        made = []
        for slo, shi in strips:
            got = _strip_ramp(ts, r, d, w, slo, shi, fronts0, zs0, rise, run, out_p, out_t, len(strips) > 1)
            if got:
                made.append((shi - slo, got))
        if not made:
            continue
        report.append({"steps": n, "rise_m": round(rise, 3), "run_m": round(run, 3),
                       "width_m": round(sum(wd for wd, _g in made), 3),
                       "from_z_m": round(min(g["from"] for _w, g in made), 3),
                       "to_z_m": round(max(g["to"] for _w, g in made), 3),
                       "slope_deg": round(max(g["slope"] for _w, g in made), 1),
                       "segments": max(g["segments"] for _w, g in made),
                       "max_lift_m": round(max(g["lift"] for _w, g in made), 3)}
                      | ({"slices": len(made)} if len(strips) > 1 else {}))
    return out_p, out_t, report


def _strip_ramp(ts, r, d, w, lo, hi, fronts0, zs0, rise, run, out_p, out_t, sliced=False):
    """The ramp of run r over the strip lo..hi sideways (appended to out_p / out_t): {from, to, slope, segments, lift},
    or None. In a broken flight's slice, steps that do not reach into it are left out."""
    st = r["steps"]
    mid_w = (lo + hi) / 2
    # where the ramp must reach each step's height: its front edge inside the ramp's strip (a step turned against
    # the flight, or curving with it, is further forward at one side)
    fs = [_front_in_strip(s["pts"], d, w, lo, hi) for s in st]
    keep = [i for i, f in enumerate(fs) if f is not None]
    if not sliced or len(keep) == len(st):
        fronts, zs = [f if f is not None else f0 for f, f0 in zip(fs, fronts0)], list(zs0)
    else:
        if len(keep) < 2:
            return None
        fronts, zs = [fs[i] for i in keep], [zs0[i] for i in keep]
    at = lambda dd, ww: (d[0] * dd + w[0] * ww, d[1] * dd + w[1] * ww)    # noqa: E731
    nosings = list(zip(fronts, zs))
    tol = max(0.05, rise * 0.5)
    floor = _surface_at(ts, *at(fronts[0] - run * 0.5, mid_w), zs[0] - rise, tol=tol)
    if floor is not None:                                            # the floor in front of the first step
        nosings.insert(0, (fronts[0] - run, floor))
    if not r.get("short"):
        landing = _surface_at(ts, *at(fronts[-1] + run * 1.5, mid_w), zs[-1] + rise, tol=tol)
        if landing is not None:                                      # the landing's front edge
            nosings.append((fronts[-1] + run, landing))
    else:
        # two steps: the landing makes the third, when its own front edge is about one run further (0.5 - 2: a chevron
        # landing's middle is further back) - not a shelf right over the last step (Solitude's smdcwalshelf01: a board
        # 0.4 m above the one below)
        landing = None
        edge = _landing_front(ts, d, w, lo, hi, zs[-1] + rise, tol, fronts[-1] + run * 0.5, fronts[-1] + run * 2.0)
        if edge is not None:
            nosings.append(edge)
            landing = edge[1]
    if r.get("short") and (landing is None or rise <= SHORT_RISE):
        return None
    merged = {}                                                      # one point per position (1 mm), the highest
    for dd, zz in nosings:
        k = round(dd, 3)
        merged[k] = max(merged.get(k, zz), zz)
    profile = ramp_profile(sorted(merged.items()))
    slopes = [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) for a, b in zip(profile, profile[1:])]
    base = len(out_p)
    for dd, zz in profile:
        for ww in (lo, hi):
            x, y = at(dd, ww)
            out_p.append((x, y, zz))
    for q in range(len(profile) - 1):
        # counter-clockwise seen from above (normal up): bottom-lo, bottom-hi, top-hi / bottom-lo, top-hi, top-lo
        a, b, c, e = base + 2 * q, base + 2 * q + 1, base + 2 * q + 3, base + 2 * q + 2
        crossz = ((out_p[b][0] - out_p[a][0]) * (out_p[c][1] - out_p[a][1])
                  - (out_p[b][1] - out_p[a][1]) * (out_p[c][0] - out_p[a][0]))
        out_t += [(a, b, c), (a, c, e)] if crossz > 0 else [(a, c, b), (a, e, c)]
    lift = max(_height(profile, f) - z for f, z in zip(fronts, zs))
    return {"from": profile[0][1], "to": profile[-1][1], "slope": max(slopes), "segments": len(slopes), "lift": lift}


def ramp_digest(points, triangles) -> str:
    """A short digest of the ramps stair_ramps returned (0.1 mm): what a model's converted collision holds on the stair
    layer. make_skyrim_objects keeps it per model, so a change to this module reconverts only the models whose ramps it
    changes (2026-12-10, owner: "will this rebuild ANYTHING else ... I don't want to get stuck in a hours long process")."""
    if not triangles:
        return "none"
    import hashlib
    h = hashlib.sha256()
    h.update(repr([tuple(round(v, 4) + 0.0 for v in p) for p in points]).encode())
    h.update(repr([tuple(t) for t in triangles]).encode())
    return h.hexdigest()[:16]
