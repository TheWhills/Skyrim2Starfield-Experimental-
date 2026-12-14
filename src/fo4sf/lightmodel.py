"""How much light Skyrim and Starfield put on a surface: the models the lighting audit (scripts/interior/light_audit.py)
compares, and later the converter's light fit. docs/interior/lighting-model.md has the evidence for each part.

Skyrim (verified for the point lights, Community Shaders' package/Shaders/Lighting.hlsl, the vanilla path without its
light-limit fix): a point light adds colour x (1 - (d / radius)^2) x max(0, N.L), nothing past the radius, no inverse
square; the colour is the LIGH colour (0..1) x its fade (supported: the engine fills PointLightColor with the fade
applied; the fix's own path multiplies light.fade explicitly). Lighting happens on gamma-space values (no
linearisation in the vanilla path). Ambient: the shader's DirectionalAmbient is a 3 x 4 matrix applied to (N, 1)
(verified), built from the cell's six directional ambient colours (how: supported hypothesis, AMBIENT_FIT below).
The cell's directional light: colour x directional fade x max(0, N.L) (direction from the XCLL rotations: hypothesis).

Starfield: physically based (lumens, metres). Its falloff is NOT known yet; STARFIELD_FALLOFF names the hypothesis in use
until the calibration cell measures it (docs/interior/lighting-model.md)."""
import math
import re

UNITS_PER_M = 70.0
AXES = ("x+", "x-", "y+", "y-", "z+", "z-")

# --- Rays against a room's collision (2026-12-14, Bleak Falls) ---
# gearfit.ray_hits tests every ray against every triangle: 1.4 ms a ray in a Dawnstar house (9,000 triangles), 26 - 53 ms
# in a Bleak Falls level (173,000 - 317,000), where the lights need tens of thousands of rays. RoomRays sorts the
# triangles into blocks of neighbours and hands gearfit.ray_hits only those whose block the ray passes through, so the
# hit test, and with it the result, stays the same. (gearfit itself is left alone: the gear and face fits use it.)
RAY_BLOCK = 48                    # triangles per block
RAY_PAD_M = 1e-4                  # blocks grown by this: hits on an edge count


class RoomRays:
    """ray_hits(origins, directions) -> distance per ray (inf: none) against one mesh, as gearfit.ray_hits."""

    def __init__(self, points_m, tris):
        import numpy as np
        self.pts = np.asarray(points_m, float)
        self.tris = np.asarray(tris, int).reshape(-1, 3)
        if not len(self.tris):
            return
        c = self.pts[self.tris]
        mid, lo = c.mean(1), self.pts.min(0)
        q = np.clip((mid - lo) / max(float((self.pts.max(0) - lo).max()), 1e-9) * 1023, 0, 1023).astype(np.int64)
        code = np.zeros(len(q), np.int64)         # Morton order: neighbours in space end up side by side
        for bit in range(10):
            for ax in range(3):
                code |= ((q[:, ax] >> bit) & 1) << (3 * bit + ax)
        self.order = np.argsort(code, kind="stable")
        starts = np.arange(0, len(self.order), RAY_BLOCK)
        c = c[self.order]
        self.lo = np.minimum.reduceat(c.min(1), starts, axis=0) - RAY_PAD_M
        self.hi = np.maximum.reduceat(c.max(1), starts, axis=0) + RAY_PAD_M

    def ray_hits(self, origins, dirs):
        import numpy as np
        from . import gearfit
        o, d = np.asarray(origins, float), np.asarray(dirs, float)
        out = np.full(len(o), np.inf)
        if not len(self.tris):
            return out
        for i in range(len(o)):
            flat = np.abs(d[i]) < 1e-12           # no way along this axis: inside the block's slab or never
            near, far = np.full(len(self.lo), 0.0), np.full(len(self.lo), np.inf)
            for ax in range(3):
                if flat[ax]:
                    far[(o[i, ax] < self.lo[:, ax]) | (o[i, ax] > self.hi[:, ax])] = -1.0
                    continue
                a, b = (self.lo[:, ax] - o[i, ax]) / d[i, ax], (self.hi[:, ax] - o[i, ax]) / d[i, ax]
                near, far = np.maximum(near, np.minimum(a, b)), np.minimum(far, np.maximum(a, b))
            blocks = np.nonzero(near <= far)[0]
            blocks = blocks[np.argsort(near[blocks], kind="stable")]
            for k in range(0, len(blocks), 16):   # nearest blocks first; the rest only if they start before the hit
                if near[blocks[k]] > out[i]:
                    break
                pick = (blocks[k:k + 16, None] * RAY_BLOCK + np.arange(RAY_BLOCK)).ravel()
                pick = self.order[pick[pick < len(self.order)]]
                out[i] = min(out[i], gearfit.ray_hits(o[i:i + 1], d[i:i + 1], self.pts, self.tris[pick])[0])
        return out


_room_rays = None                 # (points, triangles, RoomRays) of the room in hand: its lights share one index


def ray_hits(origins, dirs, points_m, tris):
    """gearfit.ray_hits, through the index of this room's mesh (built at its first ray)."""
    global _room_rays
    if _room_rays is None or _room_rays[0] is not points_m or _room_rays[1] is not tris:
        _room_rays = (points_m, tris, RoomRays(points_m, tris))
    return _room_rays[2].ray_hits(origins, dirs)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    n = math.sqrt(_dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n) if n > 0 else (0.0, 0.0, 0.0)


def in_spot(light: dict, light_pos, p) -> bool:
    """True unless the light is a spotlight ("spot" {dir, fov}, fo4sf.lightoverlay: a lighting mod's shadow spots) and p
    lies outside its cone (full angle fov; supported hypothesis that Skyrim's FOV is the full angle, as Starfield's)."""
    s = light.get("spot")
    if not s:
        return True
    v = _sub(p, light_pos)
    d = math.sqrt(_dot(v, v))
    if d <= 0:
        return True
    return _dot(_norm(v), s["dir"]) >= math.cos(math.radians(float(s["fov"])) / 2.0)


def skyrim_point(light: dict, light_pos, p, n=(0.0, 0.0, 1.0)) -> tuple:
    """RGB (0..1+, gamma space) one Skyrim light adds at point p (game units) on a surface facing n: colour x fade x
    (1 - (d / r)^2) x max(0, N.L). fade = the base's fade + the reference's XLIG fade offset (ref_fade_delta;
    supported hypothesis that it adds). Off-by-default lights add nothing."""
    if light.get("off_by_default"):
        return (0.0, 0.0, 0.0)
    r = float(light.get("radius") or 0.0)
    v = _sub(light_pos, p)
    d = math.sqrt(_dot(v, v))
    if r <= 0 or d >= r or not in_spot(light, light_pos, p):
        return (0.0, 0.0, 0.0)
    att = 1.0 - (d / r) ** 2
    ndl = max(0.0, _dot(n, _norm(v))) if d > 0 else 1.0
    fade = max(0.0, float(light.get("fade", 1.0)) + float(light.get("ref_fade_delta", 0.0)))
    k = fade * att * ndl / 255.0
    c = light.get("color") or (255, 255, 255)
    return (c[0] * k, c[1] * k, c[2] * k)


def ambient_fit(amb6: dict) -> tuple:
    """AMBIENT_FIT (supported hypothesis): the linear (constant + N-weighted) function a 3 x 4 matrix can hold that
    agrees with the six colours on average: constant = their mean, the N.x weight = (X+ - X-) / 2, and so on. Returns
    (constant RGB, [x, y, z] weight RGBs), 0..1."""
    c = [[v / 255.0 for v in amb6[a][:3]] for a in AXES]
    const = tuple(sum(c[i][ch] for i in range(6)) / 6.0 for ch in range(3))
    w = [tuple((c[2 * k][ch] - c[2 * k + 1][ch]) / 2.0 for ch in range(3)) for k in range(3)]
    return const, w


def skyrim_ambient(lighting: dict, n=(0.0, 0.0, 1.0)) -> tuple:
    """RGB ambient on a surface facing n: the directional ambient through ambient_fit; a cell without the six colours
    takes its single ambient colour."""
    amb6 = lighting.get("directional_ambient")
    if amb6 and any(any(v) for v in amb6.values()):
        const, w = ambient_fit(amb6)
        return tuple(max(0.0, const[ch] + n[0] * w[0][ch] + n[1] * w[1][ch] + n[2] * w[2][ch]) for ch in range(3))
    a = lighting.get("ambient") or (0, 0, 0)
    return (a[0] / 255.0, a[1] / 255.0, a[2] / 255.0)


def directional_vector(rotation) -> tuple:
    """Unit vector toward the cell's directional light from XCLL Directional Rotation XY / Z (degrees). Hypothesis:
    XY = heading about the vertical, Z = elevation above the horizon."""
    rxy, rz = (math.radians(float(v)) for v in (rotation or (0, 0)))
    return (math.cos(rz) * math.sin(rxy), math.cos(rz) * math.cos(rxy), math.sin(rz))


def skyrim_directional(lighting: dict, n=(0.0, 0.0, 1.0)) -> tuple:
    c = lighting.get("directional") or (0, 0, 0)
    k = max(0.0, _dot(n, directional_vector(lighting.get("directional_rotation")))) * \
        float(lighting.get("directional_fade", 1.0)) / 255.0
    return (c[0] * k, c[1] * k, c[2] * k)


def skyrim_light_at(lighting: dict, lights, p, n=(0.0, 0.0, 1.0)) -> dict:
    """{"ambient", "directional", "points", "total"}: RGB at p from each part (lights: [(light dict, pos)])."""
    amb = skyrim_ambient(lighting or {}, n)
    dl = skyrim_directional(lighting or {}, n)
    pts = [0.0, 0.0, 0.0]
    for light, pos in lights:
        c = skyrim_point(light, pos, p, n)
        for ch in range(3):
            pts[ch] += c[ch]
    tot = tuple(amb[ch] + dl[ch] + pts[ch] for ch in range(3))
    return {"ambient": amb, "directional": dl, "points": tuple(pts), "total": tot}


def luma(rgb) -> float:
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def srgb_to_linear(v: float) -> float:
    """Skyrim lights in gamma space: what reaches the screen as v (0..1) is linear v^2.2-ish (sRGB curve)."""
    v = max(0.0, min(1.0, v))
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


# Measured (the calibration cell, owner 2026-11-21 14:25 - 14:29, three screenshots from both sides; values relative to
# the 2 m tile, divided by the measured 2 m test tile (1.04 - 1.09): 1 m 1.9 - 2.25, 1.5 m 1.39 - 1.43, 3 m 0.45 - 0.64,
# 4 m 0.27 - 0.33, 6 m 0.107 - 0.114; docs/interior/lighting-model.md): a Starfield light straight above a surface gives
# E ~ lumens x (1 - (d / R)^4) / (d^2 + SF_SOFT_M2), SF_SOFT_M2 1.8 m^2 (R the light's radius, 8 m in the cell). The
# FalloffExponent field (1 vs 2) made no difference
STARFIELD_FALLOFF = "measured: lm (1 - (d/R)^4) / (d^2 + 1.8 m^2)"
SF_SOFT_M2 = 1.8
NEAR_M = 0.1


# the build's RadiusFalloutExponent (make_skyrim_interior LIGHT_RADIUS_EXPONENT, 2026-11-29): the window's exponent; the
# calibration lights kept the vanilla 4 (supported hypothesis that the field is this exponent)
SF_RADIUS_EXPONENT = 1.0
# with the distance attenuation off the window is the whole shape: 1 (a straight fade to R) is the closest exponent to
# Skyrim's seen (1 - (d/r)^2)^2.2 (at 0.5 R 0.50 vs 0.53, at 0.8 R 0.20 vs 0.105; 2 gives 0.75 / 0.36)
# 2026-11-29 (owner: "the whites are just too concentrated ... so bright right on the food ... the room itself still
# isnt fully lit, very bright at the light spots and not so much in corners"): our lights carry Starfield's
# DisableDistanceAttenuation flag (LIGH DATA flag 128, Mutagen Light.Flag; vanilla uses it on 33 lights: the sun stand-in
# spots LGT_Exterior_Sun_S_*, direct spots, gobo samples), so the inverse square is gone and the light is its radius
# window alone: (1 - (d/R)^2), Skyrim's own shape. Supported hypothesis (the flag's name and where vanilla uses it); what
# it puts in place of 1 / (d^2 + 1.8) is unresolved: SF_FLAT_D2 assumes the near-field value (1.8 m^2), so a light keeps
# its brightness right at the source and the lumens rule below holds the reference light's measured illuminance.
# 2026-12-02 (owner: "Yes, switch it"; lighting-model.md "Flag 64 drops the inverse square"): measured in game, flag 128
# never did that (no change on an omni, a spot cut to a disc); LIGH flag 64 does (Mutagen: DisableSpecular), on omni and
# both spot kinds, verified. With it a light is the shader's window alone, saturate(1 - (d/R)^(2e))^2 (TiledDeferredLight;
# e the RadiusFalloutExponent: e 1 gives (1 - (d/R)^2)^2, about Skyrim's (1 - (d/R)^2)^2.2), and SF_FLAT_D2 1.0: the
# omni 3 m up was 11.0x its unflagged twin, (9 + 1.8) / 11.0 = 0.98 on this model's scale (the shader's 1 / (0 + 1))
SF_DISTANCE_ATTENUATION = False
SF_FLAT_D2 = 1.0


def sf_window(d_m: float, radius_m: float, exponent: float) -> float:
    """Starfield's radius window as the shader has it (verified): saturate(1 - (d/R)^(2e))^2."""
    if not math.isfinite(radius_m):
        return 1.0
    return max(0.0, 1 - (d_m / radius_m) ** (2 * exponent)) ** 2


def starfield_falloff(d_m: float, radius_m: float = float("inf"), exponent: float = None,
                      attenuation: bool = None) -> float:
    """With distance attenuation: the calibration cell's measured fit (window (1 - (d/R)^n), 1 / (d^2 + 1.8)), which the
    reference lumens rest on. Without (flag 64): the shader's window over SF_FLAT_D2."""
    n = SF_RADIUS_EXPONENT if exponent is None else exponent
    att = SF_DISTANCE_ATTENUATION if attenuation is None else attenuation
    if not att:
        return sf_window(d_m, radius_m, n) / SF_FLAT_D2
    win = max(0.0, 1 - (d_m / radius_m) ** n) if math.isfinite(radius_m) else 1.0
    return win / (d_m * d_m + SF_SOFT_M2)


def starfield_point(lumens: float, radius_m: float, light_pos_units, p_units, n=(0.0, 0.0, 1.0)) -> float:
    """Illuminance (arbitrary units: lumens x the measured falloff) at p (game units) on a surface facing n; nothing past
    the radius."""
    v = _sub(light_pos_units, p_units)
    d = max(NEAR_M, math.sqrt(_dot(v, v)) / UNITS_PER_M)
    if radius_m <= 0 or d >= radius_m:
        return 0.0
    ndl = max(0.0, _dot(n, _norm(v)))
    return lumens * starfield_falloff(d, radius_m) / (4 * math.pi) * ndl


# --- per-light distance fit (2026-11-21) --------------------------------------------------------------------------------
# One Starfield light cannot follow Skyrim's curve: relative to 4 m it is 3.6x as bright at 1.5 m where Skyrim's (seen,
# gamma 2.2) is 2.2x. Each light's lumens are fitted at the distance where its light lands: the median distance (m) from
# the light to the room's objects inside its radius, D_FIT. factor = g(D_FIT) / g(D_REF), g(d) = Skyrim's seen falloff /
# Starfield's = (1 - (d/r)^2)^2.2 / starfield_falloff(d, r): a light whose objects are close (a candle in a small room) gets
# fewer lumens, one lighting a hall from afar keeps them. D_REF 4 m: the inn hall, which matched Skyrim at the old rule
FIT_D_REF_M = 4.0
FIT_LIMITS = (0.25, 2.0)
SKYRIM_GAMMA = 2.2


def _g(d, r):
    return max(1e-6, 1 - (d / r) ** 2) ** SKYRIM_GAMMA / max(1e-9, starfield_falloff(d, r, 4.0, True)) if d < r else 0.0


def distance_fit(light: dict, light_pos, points) -> tuple:
    """(factor, median distance m or None) for one Skyrim light over sample points (game units)."""
    r = float(light.get("radius") or 0.0) / UNITS_PER_M
    if r <= 0:
        return 1.0, None
    ds = sorted(math.dist(light_pos, p) / UNITS_PER_M for p in points if in_spot(light, light_pos, p))
    ds = [d for d in ds if d < r]
    if not ds:
        return 1.0, None
    dm = ds[len(ds) // 2]
    gref = _g(min(FIT_D_REF_M, 0.9 * r), r)
    f = _g(max(dm, 0.3), r) / gref if gref > 0 else 1.0
    return max(FIT_LIMITS[0], min(FIT_LIMITS[1], f)), dm


# --- matched lumens (2026-11-29) -----------------------------------------------------------------------------------------
# Owner, Whiterun's interiors: "so much of it looks like spotlights on places". The rule before (template lumens x
# max(fade, 1) x max(1, (R / 8 m)^2), never below the template, x distance_fit) gave every light under 8 m at least the
# template's lumens and ignored fades under 1, and distance_fit referenced lights under 4.4 m to 0.9 R, where Skyrim's
# light is nearly gone and Starfield's is not, so it pinned them at its 2x limit: Whiterun's median light (2.9 m, fade 1.5)
# came out 2.5 stops brighter than a big light at the same Skyrim brightness. Now one rule for every light: the lumens
# that make Starfield's measured falloff equal Skyrim's seen light (fade and window, gamma 2.2) where the light lands
# (the median distance to the room's objects in its radius), relative to the reference light (8 m, fade 1, 4 m away),
# which keeps its old lumens. PluginSpike: lumens = template x LIGHT_POWER x match_scale (LIGHT_RULE "area" = the old).
MATCH_REF = {"radius_m": 8.0, "fade": 1.0, "d_m": 4.0}
MATCH_LIMITS = (1.0 / 64.0, 64.0)
# the effective fade (base + the reference's XLIG offset) is held to this: Whiterun's highest base fade is 3; the
# Underforge has one light with an XLIG offset of +12.26 (fade 13; what Skyrim does with it: unresolved)
MATCH_FADE_MAX = 3.0


def skyrim_seen(d_m: float, radius_m: float, fade: float = 1.0) -> float:
    """Skyrim's light as seen, linearised: x^2.2 for x = fade x (1 - (d / r)^2) inside the radius (Lighting.hlsl's
    vanilla loop, gamma-space colour x fade); 0 beyond it. Above 1 (fade 1.5 - 3 near the light) linear, x: gamma is a
    display curve on 0 .. 1, and x^2.2 there made Whiterun's fade-3 fill lights 11x the reference (supported hypothesis:
    Skyrim's HDR pass sees those values roughly as they are)."""
    if radius_m <= 0 or d_m >= radius_m:
        return 0.0
    x = max(fade, 0.0) * (1 - (d_m / radius_m) ** 2)
    return x ** SKYRIM_GAMMA if x <= 1.0 else x


def match_scale(light: dict, d_m) -> float:
    """Lumens relative to the reference light for one Skyrim light whose light lands d_m away (None: half its radius),
    within MATCH_LIMITS."""
    r = max(float(light.get("radius") or 0.0) / UNITS_PER_M, 1.0)
    # the base's fade + the reference's XLIG offset, as skyrim_point (the build ignored the offset until now)
    fade = min(max(float(light.get("fade", 1.0) or 0.0) + float(light.get("ref_fade_delta", 0.0) or 0.0), 0.05),
               MATCH_FADE_MAX)
    d = r / 2 if d_m is None else min(max(d_m, 0.3), 0.9 * r)
    ref = MATCH_REF
    want = skyrim_seen(d, r, fade) / skyrim_seen(ref["d_m"], ref["radius_m"], ref["fade"])
    # the reference light as measured (with distance attenuation): flat lights keep its illuminance where they land
    have = starfield_falloff(d, r) / starfield_falloff(ref["d_m"], ref["radius_m"], attenuation=True)
    f = want / have if have > 0 else 1.0
    return max(MATCH_LIMITS[0], min(MATCH_LIMITS[1], f))


# --- Skyrim's eye adaptation, baked into each room's lights (2026-11-21) ---------------------------------------------
# Starfield's image space for our interiors (LGT_NoLut 1C6C37) holds a FIXED exposure (EXPOSURE_MODE_FIXED, EV 5;
# verified, the owner's imgsdump decoded), so Starfield never brightens a dark room. Skyrim's HDR pass scales every frame
# by its adapted average (ISHDR.hlsl, verified) with eye adaptation on in every Riverwood room (FarmInteriorIS, strength
# 1.5): a dark room comes up, a bright one down (the owner's screens: Skyrim's inn as bright as the houses with half their
# light). So the converter scales each room's lights by ADAPT_REF / the room's mean Skyrim light (linear), to the
# ADAPT_STRENGTH power (1 = Skyrim fully evens rooms out: supported hypothesis, how strength 1.5 maps is unresolved).
# ADAPT_REF: the Riverwood houses' mean (0.51 - 0.62; the owner's houses sit within a stop of Skyrim's screens as they are)
ADAPT_REF = 0.55
ADAPT_STRENGTH = 1.0
ADAPT_LIMITS = (0.125, 8.0)
SAMPLE_LIFT = 10.0               # units above an object's origin, facing up
SKIP_SAMPLE_BASES = {"COCMarkerHeading"}


def sample_points(refs) -> list:
    """Where a room's light is measured: just above every enabled, modelled, non-light reference (facing up)."""
    return [(r["pos"][0], r["pos"][1], r["pos"][2] + SAMPLE_LIFT) for r in refs
            if r.get("type") != "Light" and r.get("model") and r.get("base_editor_id") not in SKIP_SAMPLE_BASES
            and not r.get("disabled")]


def room_mean_linear(lighting: dict, refs) -> float:
    """The room's mean Skyrim light (luma, linearised, clipped at 1) over sample_points; None without points."""
    lights = [(r["light"], r["pos"]) for r in refs if r.get("type") == "Light" and r.get("light") and not r.get("disabled")]
    pts = sample_points(refs)
    if not pts:
        return None
    vals = [srgb_to_linear(min(1.0, luma(skyrim_light_at(lighting or {}, lights, p)["total"]))) for p in pts]
    return sum(vals) / len(vals)


def adaptation_scale(mean_linear, ref=ADAPT_REF, strength=ADAPT_STRENGTH, limits=ADAPT_LIMITS) -> float:
    """What the room's lights are multiplied by so it lands where Skyrim's eye adaptation puts it: (ref / mean)^strength,
    within limits; 1 when the room has no measurable light."""
    if not mean_linear or mean_linear <= 0:
        return 1.0
    return max(limits[0], min(limits[1], (ref / mean_linear) ** strength))


# --- Skyrim's ambient as the cell's environment light (2026-11-21) ------------------------------------------------------
# The owner's screens after the adaptation bake: the bright parts of each room within 1 - 2 stops of Skyrim, the dark
# parts (stairs, corners) 5 - 6 stops under. Skyrim's ambient lights every surface (4 - 20 % of its light on objects,
# all of it where no light reaches). Our cells give Starfield a black environment cube (PluginSpike, blackcube.dds: a
# default sky washed the rooms out), so supported hypothesis: no ambient at all in Starfield. Here the cell's cube is
# Skyrim's ambient instead: its six directional colours averaged (one colour on every face until the face order is
# verified), linearised, x the room's adaptation, x ENV_AMBIENT_SCALE (Starfield radiance per linear unit: unresolved;
# 38 is 1.2 x 2^5, what EV100 5, our fixed exposure, maps to white)
# owner 2026-11-21 13:56 (auto exposure EV100 4 .. 8): bright ends of the inn views within 1.3 stops of Skyrim, dark
# ends 4.8 - 5.7 stops under, contrast (sd log2) 2.5 - 3.1 against Skyrim's 1.2 - 1.8: the fill is too weak against
# the lights. 38 -> 150 (2 stops)
# 2026-11-21 14:55 with views adapting: contrast 1.2 - 1.5 against Skyrim's 1.5 - 2.2 (the fill too strong): 150 -> 75
# 2026-11-21 16:12 (owner's Skyrim shots of the same spots, views adapting): 75 put the inn hall at Skyrim's level, dark
# end +0.14, contrast 0.2 under Skyrim's (verified). 35 from 17:18 was the owner's "darken it a bit" with the lights'
# radii misread (XRDS, 2026-11-29). 2026-11-29 (owner, Warmaiden's: "look at this white light in the room"; its window
# light against a dark room): back to the measured 75; the audit's whole-room spread for Whiterun 1.94 -> 1.31 stops.
# riverwood_doors -AmbientScale 35 is the darker taste.
# 2026-11-29, owner's same-spot pair in Warmaiden's (Skyrim vs ours at 35, linearised, each against its own median):
# the dark corner -0.14 vs -2.65 stops, the floor +0.37 vs -1.29, the under-loft ceiling -0.30 vs +0.76; with the
# corner lit by the ambient alone and the median mostly by lights, the corner needs 4 - 6x the ambient: 150 (the
# pinned-exposure match of 2026-11-21 14:06 too). With Skyrim's radii (XRDS) its lights reach less than the misread
# radii did, so the ambient carries more than in Riverwood's 16:12 match (75).
# 2026-11-30 (owner, with the flat lights and the exposure pinned at EV 4: "almost still looks like everything has a
# biege filter on it compared to actually being lit by warm light"): 75. The 150 made up for lights that fell off with
# the inverse square; flat lights reach the corners now, and the even ambient (Skyrim's (57, 53, 49), warm grey) gave
# every surface one hue: red / blue 1.8 lit and unlit alike on the owner's shot, where Skyrim's lit parts run 2.6 - 5.
# Skyrim's WhiteRunIntIS adds no tint but contrast 1.22: lit against unlit counts more than the level.
ENV_AMBIENT_SCALE = 75.0


def ambient_env(lighting: dict, room_scale: float = 1.0, scale: float = ENV_AMBIENT_SCALE) -> tuple:
    """Linear RGB radiance for the cell's environment cube from Skyrim's ambient (lighting: skyrim_lighting)."""
    amb6 = (lighting or {}).get("directional_ambient")
    if amb6 and any(any(v) for v in amb6.values()):
        g = [sum(amb6[a][ch] for a in AXES) / 6.0 / 255.0 for ch in range(3)]
    else:
        a = (lighting or {}).get("ambient") or (0, 0, 0)
        g = [a[ch] / 255.0 for ch in range(3)]
    return tuple(round(srgb_to_linear(v) * room_scale * scale, 5) for v in g)


# --- room fills: a Skyrim light that lights the whole room becomes the room's ambient (2026-11-29) -------------------
# Owner on Whiterun's interiors (after the matched lumens): "it doesnt rlly look like a lit room, rather that theres a
# spotlight and few spots emitting light". Every Whiterun house is lit by one hearth light (WRFireLightShadow01 /
# WRFireLightNS: 11 m, fade 1.5 - 3) that reaches 60 - 100 % of the house's objects (verified, the batch's exports).
# Skyrim's light is nearly flat across its radius (fade x (1 - (d/r)^2): 1.98 at 1 m, 1.59 at 5 m, fade 2), so it lights
# the house evenly; one Starfield light is inverse-square (measured, starfield_falloff): matched at 5 m, it is 10x that at
# 1 m and the rest of the house sits in the dark (the model: 317 of the batch's 400 points that are 1.3+ stops over their
# room's median are within about 2 m of such a light). Skyrim's light splits exactly (in its gamma-space model) into an
# even part and a smaller light: fade (1 - (d/r)^2) = fade (1 - (F/r)^2) + fade (F/r)^2 (1 - (d/F)^2) for d < F. The even
# part, at F = the FILL_FAR_Q distance of the room's objects in the radius, goes into the cell's environment cube; the
# rest stays a point light of radius F and fade fade (F/r)^2, its lumens matched at the FILL_MATCH_Q distance of the
# objects inside it, so the hearth still glows. A light is a room fill when its radius is at least FILL_MIN_RADIUS_M and
# FILL_MIN_COVER of the room's objects are inside it (Whiterun's halls, where a 7 - 12 m light reaches 2 - 40 %, keep
# their point lights). FILL_FAR_Q / FILL_MATCH_Q: the best of the variants the audit's whole-room measure was run on
# (0.75 / 0.5, 0.75 / 0.25, 0.9 / 0.25, 0.9 / 0.1, 0.6 / 0.1).
FILL_MIN_RADIUS_M = 6.0
FILL_MIN_COVER = 0.6
FILL_MIN_POINTS = 8          # objects inside it: its distances' quantiles mean nothing over fewer (Whiterun's houses: 100+)
FILL_FAR_Q = 0.9
FILL_MATCH_Q = 0.25
# a uniform ambient lights every face; Skyrim's light only the faces towards it, max(0, N.L): 0.5 is its mean over the
# faces towards a light (supported hypothesis; the faces away get the ambient too, which Skyrim's light does not give)
FILL_NDL = 0.5
# environment radiance per linear Skyrim unit for the even part: ENV_MATCHED_SCALE, the ambient scale whose owner's
# screen pairs put our views at Skyrim's level with the views adapting (2026-11-21 16:12, docs/interior/lighting-model.md,
# verified; 150 matched with the exposure pinned at 14:06). The physical estimate (physical_env_scale: Starfield's lumens
# physical, E = lm x falloff / 4 pi, a uniform cube of radiance L giving E = pi L) is 20.1, 3.7x less: Starfield's cube
# lights diffuse surfaces less than that (ambient occlusion, or another unit; unresolved).
ENV_MATCHED_SCALE = 75.0
FILL_ENV_SCALE = ENV_MATCHED_SCALE
FILL_REF_LM = 8000.0             # the reference light's lumens in the build: the template 4000 x LIGHT_POWER 2


def physical_env_scale() -> float:
    """Environment radiance per linear Skyrim unit if Starfield's cube lit diffuse surfaces physically (E = pi L) and
    its lumens were physical: the reference light's illuminance at 4 m / pi / Skyrim's seen light there."""
    ref = MATCH_REF
    e_ref = FILL_REF_LM * starfield_falloff(ref["d_m"], ref["radius_m"], attenuation=True) / (4 * math.pi)
    return e_ref / (math.pi * skyrim_seen(ref["d_m"], ref["radius_m"], ref["fade"]))


def env_illuminance(radiance: float) -> float:
    """What a cube radiance adds on the scale of starfield_point: pi L, times what the owner's screens measured the cube
    to do against the physical estimate (physical_env_scale / ENV_MATCHED_SCALE)."""
    return math.pi * radiance * physical_env_scale() / ENV_MATCHED_SCALE


# 2026-12-02 (lighting-model.md "The Skyrim twin"): Skyrim's display = its light (added in display units); Starfield's
# display ~ light^0.72 (image space 1C6C37's toe, each lumen doubling x3 linear) - so Starfield needs light ~ Skyrim's
# display ^ (1 / 0.72) to show the same picture
TONE_EXP = 1.39


def _seen_linear(v: float) -> float:
    v = max(0.0, v)
    return v ** SKYRIM_GAMMA if v <= 1.0 else v


def fill_split(light: dict, light_pos, points):
    """None, or {"cover", "far_m", "ambient" (linear RGB, Skyrim units), "radius" (units), "fade", "match_m"} for a
    Skyrim light that lights the room (points: sample_points, game units): the even part as ambient and the smaller light
    that stays. Off-by-default lights are not fills."""
    if light.get("off_by_default") or not points or light.get("spot"):    # a spot is a key light, not a fill
        return None
    r = float(light.get("radius") or 0.0) / UNITS_PER_M
    if r < FILL_MIN_RADIUS_M:
        return None
    ds = sorted(math.dist(light_pos, p) / UNITS_PER_M for p in points)
    inside = [d for d in ds if d < r]
    cover = len(inside) / len(ds)
    if cover < FILL_MIN_COVER or len(inside) < FILL_MIN_POINTS:
        return None
    far = max(inside[min(len(inside) - 1, int(FILL_FAR_Q * len(inside)))], 1.0)
    fade = max(0.0, float(light.get("fade", 1.0)) + float(light.get("ref_fade_delta", 0.0)))
    fade = min(fade, MATCH_FADE_MAX)
    even = fade * (1 - (far / r) ** 2) * FILL_NDL
    c = light.get("color") or (255, 255, 255)
    amb = tuple(round(_seen_linear(c[ch] / 255.0 * even), 5) for ch in range(3))
    near = [d for d in inside if d < far] or [far / 2]
    match_m = near[min(len(near) - 1, int(FILL_MATCH_Q * len(near)))]
    return {"cover": round(cover, 3), "far_m": round(far, 2), "ambient": list(amb),
            "radius": round(far * UNITS_PER_M, 2), "fade": round(fade * (far / r) ** 2, 4), "match_m": round(match_m, 2)}


def fill_env(fill_ambient, room_scale: float = 1.0) -> tuple:
    """The room fills' share of the environment cube (linear RGB radiance) from their summed "ambient"."""
    k = FILL_ENV_SCALE * room_scale
    return tuple(round(float(v) * k, 5) for v in (fill_ambient or (0.0, 0.0, 0.0)))


# --- lights off their surfaces (2026-11-29) ------------------------------------------------------------------------------
# Owner, Warmaiden's: the window light "still looks white and fluorescent and circular". The light (WRWindowFill) sits
# 3 cm from a surface (the cell's collision, verified: median of 26 rays 0.3 m), its hearth 14 cm inside the fireplace.
# Starfield's light on a wall facing it falls with distance and N.L: half its centre brightness 0.06 m out from the
# centre when the light is 3 cm off the wall, 0.46 m at 0.3 m, 1 m at 1 m (starfield_falloff); Skyrim's flat window
# spreads it. A light closer than CLEAR_M (CLEAR_FRAC of its radius, at most CLEAR_MAX_M) to the cell's collision moves
# toward open space (the sum of the ray directions weighted by how far each runs) until it is that far, by at most
# CLEAR_MAX_MOVE_M, never past half way to what lies ahead. Lights under CLEAR_MIN_RADIUS_M (candles, sconces) stay
# on their flames. Lights inside collision (most rays hit within EMBEDDED_M) stay too.
CLEAR_FRAC = 0.35
CLEAR_MAX_M = 1.0
CLEAR_MAX_MOVE_M = 1.5
CLEAR_MIN_RADIUS_M = 2.5          # Warmaiden's fireplace light (2.71 m) moves; candles under 2.5 m stay
EMBEDDED_M = 0.05
CLEAR_RAYS = 64


def ray_directions(n: int = CLEAR_RAYS):
    """n unit vectors spread evenly over the sphere (a Fibonacci lattice)."""
    out, ga = [], math.pi * (3 - math.sqrt(5))
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append((r * math.cos(ga * i), r * math.sin(ga * i), z))
    return out


def clear_of_surfaces(pos_units, radius_m: float, points_m, tris):
    """(new position in units, moved m, clearance before m, after m) for a light at pos_units among the collision
    triangles (points in metres, triangle indices). Unmoved when clear, small, embedded or without geometry."""
    import numpy as np
    pos = np.asarray(pos_units, float) / UNITS_PER_M
    if points_m is None or not len(tris) or radius_m < CLEAR_MIN_RADIUS_M:
        return list(pos_units), 0.0, None, None
    want = min(CLEAR_MAX_M, CLEAR_FRAC * radius_m)
    dirs = np.asarray(ray_directions(), float)

    def cast(o):
        h = ray_hits(np.repeat(o[None], len(dirs), 0), dirs, points_m, tris)
        return np.minimum(h, radius_m)

    h = cast(pos)
    before = float(h.min())
    if before >= want or np.median(h) < EMBEDDED_M:
        return list(pos_units), 0.0, round(before, 3), round(before, 3)
    p, moved = pos.copy(), 0.0
    for _ in range(6):
        v = (dirs * h[:, None]).sum(0)
        if np.linalg.norm(v) < 1e-6:
            break
        v /= np.linalg.norm(v)
        ahead = float(ray_hits(p[None], v[None], points_m, tris)[0])
        step = min(want - float(h.min()) + 0.02, 0.5 * ahead, CLEAR_MAX_MOVE_M - moved)
        if step <= 1e-3:
            break
        p, moved = p + v * step, moved + step
        h = cast(p)
        if h.min() >= want:
            break
    if float(h.min()) <= before:          # no better (a hall's open side ran into something): stay
        return list(pos_units), 0.0, round(before, 3), round(before, 3)
    return [float(v) * UNITS_PER_M for v in p], round(moved, 3), round(before, 3), round(float(h.min()), 3)


# --- Skyrim's shadow lights as Starfield shadow spotlights (2026-11-30, docs/interior/lighting-model.md "Survey") ---
# Starfield lights its interiors with wide shadow-casting spotlights (52,637 placements, FOV 150 / 120) and has no
# shadow-casting point light; Skyrim's shadow lights carry its LIGH flag Omni Shadow (0x1000, xEdit TES5 bit 12,
# supported). Such a light becomes a ShadowSpotlight of FOV SHADOW_SPOT_FOV aimed away from the nearer of floor and
# ceiling: down when it hangs (a chandelier, a lantern: the ceiling nearer, or SHADOW_HANG_M or more above the floor),
# up when it sits low (a hearth), the room above it in its cone. A low light keeps a small non-shadow glow for the floor
# around it (PluginSpike). Supported hypothesis: a Starfield spotlight shines along its local +X (of Starfield's spots
# placed at the top of their cells 44 % point down that way, 9 % up; no other axis is as one-sided), so down is
# rotation (0, 270, 0) degrees - Starfield's most placed spotlight rotation (9,863) - and up (0, 90, 0).
SKYRIM_OMNI_SHADOW = 0x1000
SHADOW_HANG_M = 1.8
SHADOW_SPOT_FOV = 150.0


def shadow_aim(pos_units, light: dict, points_m, tris):
    """{"aim": "down" | "up", "floor_m", "ceiling_m"} for a Skyrim shadow-casting light (flags & SKYRIM_OMNI_SHADOW),
    else None. floor / ceiling: the distance straight down / up to the cell's collision (inf if none)."""
    if not (int(light.get("flags") or 0) & SKYRIM_OMNI_SHADOW) or light.get("spot"):
        return None
    import numpy as np
    o = np.asarray(pos_units, float) / UNITS_PER_M
    d = ray_hits(np.array([o, o]), np.array([[0.0, 0.0, -1.0], [0.0, 0.0, 1.0]]), points_m, tris)
    floor, ceiling = float(d[0]), float(d[1])
    aim = "down" if (ceiling <= floor or floor >= SHADOW_HANG_M) else "up"
    r = lambda v: round(v, 2) if math.isfinite(v) else None
    return {"aim": aim, "floor_m": r(floor), "ceiling_m": r(ceiling)}


# 2026-12-01 (owner: "Yes do that now", on Dragonsreach against Skyrim from the same spots: the windows' cool daylight
# and the great hall fire pit's warm glow were missing): a light's role, so PluginSpike can tune those two apart.
#   daylight  a steady light whose colour is white or cool (blue >= DAYLIGHT_BLUE_RATIO x red: WRWindowFill 205,218,217,
#             WRUderforgeOmniBrightShadow 255,255,255), or named for a window / the sun. PluginSpike: no warming gel
#             (DAYLIGHT_COOL_MIRED cools it instead) and lumens x DAYLIGHT_POWER;
#   hearth    a fire light (named for fire, not a candle) reaching HEARTH_MIN_RADIUS_M or more (WRFireLightNS, 13.5 m
#             over Dragonsreach's pit). PluginSpike: lumens x HEARTH_POWER.
DAYLIGHT_BLUE_RATIO = 0.95
DAYLIGHT_NAME_RE = re.compile(r"window|daylight|sunlight", re.I)
HEARTH_NAME_RE = re.compile(r"fire", re.I)
HEARTH_MIN_RADIUS_M = 5.0


def light_role(ref: dict):
    """"daylight", "hearth" or None for a Skyrim light reference (its "light" and "base_editor_id")."""
    L = ref.get("light") or {}
    if L.get("spot"):                 # a lighting mod's shadow spot keeps its own aim and power (fo4sf.lightoverlay)
        return None
    name = ref.get("base_editor_id") or ""
    if HEARTH_NAME_RE.search(name) and not re.search(r"candle", name, re.I):
        return "hearth" if float(L.get("radius") or 0.0) / UNITS_PER_M >= HEARTH_MIN_RADIUS_M else None
    c = L.get("color") or [0, 0, 0]
    if DAYLIGHT_NAME_RE.search(name) or (not L.get("flicker") and c[0] > 0 and c[2] >= DAYLIGHT_BLUE_RATIO * c[0]):
        return "daylight"
    return None


# 2026-12-01 (owner: "Build it", after the light spread test: a 90 degree shadow spot tilted 45 degrees lays a long,
# raking pool - the Lodge's window light): a window light becomes a shadow spot aimed into the room. A window light
# hangs at its window: the nearest wall (of WINDOW_DIRS horizontal rays through the collision, at the light's height)
# within WINDOW_NEAR_M; the beam leans WINDOW_TILT_DEG from straight down, away from that wall. A daylight light further
# from every wall (Dragonsreach's WRUderforgeOmniBrightShadow, 3.5 - 6.8 m: a hall's middle) is no window light: None.
# Starfield rotation (light study, verified): (0, 270, 0) degrees is straight down, Y tilts the beam towards +x
# (Y - 270 degrees), X towards -y (X degrees); combined for a diagonal (supported).
WINDOW_DIRS = 16
WINDOW_TILT_DEG = 45.0
WINDOW_OPEN_CAP_M = 20.0
WINDOW_NEAR_M = 3.0
WINDOW_INSET_M = 1.5
WINDOW_HANG_M = 6.0
WINDOW_CEIL_GAP_M = 0.5


def window_aim(pos_units, points_m, tris, tilt_deg: float = WINDOW_TILT_DEG):
    """{"dir": [ux, uy], "wall_m", "rot_deg": [x, y, z]} for a shadow spot at a window light: aimed away from the
    nearest wall when one is within WINDOW_NEAR_M, else None (also without geometry)."""
    import numpy as np
    if points_m is None or not len(points_m):
        return None
    o = np.asarray(pos_units, float) / UNITS_PER_M
    hs = [2 * math.pi * k / WINDOW_DIRS for k in range(WINDOW_DIRS)]
    d = np.array([(math.cos(h), math.sin(h), 0.0) for h in hs])
    t = ray_hits(np.repeat(o[None], len(hs), 0), d, np.asarray(points_m, float), tris)
    t = np.minimum(np.nan_to_num(t, posinf=WINDOW_OPEN_CAP_M), WINDOW_OPEN_CAP_M)
    k = int(np.argmin(t))
    if t[k] > WINDOW_NEAR_M:
        return None
    ux, uy = -math.cos(hs[k]), -math.sin(hs[k])
    rot = [round((-tilt_deg * uy) % 360.0, 1), round((270.0 + tilt_deg * ux) % 360.0, 1), 0.0]
    # the spot hangs WINDOW_INSET_M into the room: at the light itself (in the window's recess) the shadow spot's own
    # shadows from the lattice and wall held all its light back (2026-12-01 lab: x1 and x3 measured the same)
    px, py = float(o[0] + ux * WINDOW_INSET_M), float(o[1] + uy * WINDOW_INSET_M)
    # hung high like the Lodge's (6.5 m): WINDOW_HANG_M over the floor below, at most WINDOW_CEIL_GAP_M under the
    # ceiling (2026-12-01 lab: at the window lights' own 2.8 m the beams ran into pillars and benches: small patches)
    v = ray_hits(np.array([[px, py, o[2]]] * 2), np.array([[0.0, 0.0, -1.0], [0.0, 0.0, 1.0]]),
                         np.asarray(points_m, float), tris)
    floor_z = o[2] - v[0] if math.isfinite(v[0]) else o[2] - 3.0
    ceil_z = o[2] + v[1] if math.isfinite(v[1]) else floor_z + WINDOW_HANG_M + WINDOW_CEIL_GAP_M
    pz = min(floor_z + WINDOW_HANG_M, ceil_z - WINDOW_CEIL_GAP_M)
    p = [round(px * UNITS_PER_M, 1), round(py * UNITS_PER_M, 1), round(float(pz) * UNITS_PER_M, 1)]
    return {"dir": [round(ux, 3), round(uy, 3)], "wall_m": round(float(t[k]), 2), "rot_deg": rot, "pos": p,
            "hang_m": round(float(pz - floor_z), 2)}


# --- Starfield's own lighting rig (2026-12-01, docs/interior/lighting-model.md "Audit: how Starfield lights its own
# warm interiors"; owner: "Yes, Dragonsreach first") -------------------------------------------------------------------
# Starfield's warm rooms (the Lodge, Akila's inn and estates) are lit by 10 - 25 lights per 100 m2 and no ambient:
# ShadowSpotlights hung under the ceiling and aimed down, spotlights washing the walls, small omnis at the fixtures. The
# rig builds that for a converted room: Skyrim's lights are not converted one by one; they say how much light, and what
# colour, each floor and wall point had in Skyrim (skyrim_light_at with the cell's ambient: the rig has none of its
# own), and Starfield kit lights are placed and solved (non-negative least squares) to put that light back:
#   - "down": one per RIG_GRID_M column and storey (floor = a surface with RIG_MIN_CLEAR_M or more open above it, up to
#     the next surface), hung RIG_HANG_M under that ceiling but at most RIG_MAX_HANG_M above the floor;
#   - "wash": a wall within RIG_WALL_M of a floor point gets a spot RIG_WASH_OFF_M off it, aimed at it, solved to
#     RIG_WASH_SPAN_M of that wall either side (an even wash, not a pool);
#   - "bounce" (v2): one per RIG_BOUNCE_GRID_M tile and storey, a shadow spot RIG_BOUNCE_HEIGHT_M over the floor aimed
#     up, solved to the ceiling (Skyrim lights it with the directional ambient from below; the Lodge: 63 spots aim up);
#   - "glow": each Skyrim light keeps a small omni at its place (the candle or fire itself), radius RIG_GLOW_R of its own.
# Units: as starfield_point (the measured falloff with distance attenuation, as the vanilla kit lights have it), with
# Skyrim's seen light (linear) x RIG_K = the reference light's illuminance at 4 m per its seen light there
# (MATCH_REF), the scale the matched rule uses. A spot spreads its lumens over its cone (supported hypothesis, the
# SHADOW_SPOT_LUMENS note); the axis is local +X (supported hypothesis, shadow_aim).
RIG_TEMPLATES = {"down": "10ED80",     # LGT_Interior_Spot_SS_Warm_006_8k: ShadowSpotlight 8000 lm, 8 m (the Lodge: 33)
                 "wash": "25658A",     # LGT_Interior_Spot_NS_Warm_011_8k: NonShadowSpotlight, FOV 150 (the Lodge: 88)
                 "bounce": "10ED80",   # the down template, aimed up (a shadow spot: no light through the floor above)
                 "glow": "12A754",     # LGT_Interior_Omni_NS_Warm_003_4k: omni 4000 lm, 2 m (the Lodge: 14)
                 "fill": "12A754"}     # the same omni, as a fill light (fill=True)
RIG_FOV = {"down": 150.0, "wash": 150.0, "bounce": 150.0, "glow": None, "fill": None}
# fill=True (2026-12-01, light lab round 4; owner: "Yes, run round 4"): the measured falloff (lighting-model.md "Can
# Starfield's lights fall off like Skyrim's?") leaves no single light Skyrim's broad even shape, so the room gets what
# Starfield's own rooms have: overlapping soft omnis, one per RIG_GRID_M column and storey, hung RIG_FILL_HEIGHT_M over
# the floor (at most RIG_FILL_DROP_M under the ceiling), radius RIG_FILL_R_M, no shadows, solved to Skyrim's light on
# the floors, walls and ceilings; the converted Skyrim lights stay beside them (lighting.json LIGHT_RIG "add")
RIG_FILL_HEIGHT_M = 3.0
RIG_FILL_DROP_M = 0.6
RIG_FILL_R_M = 6.0
RIG_SHADOW = frozenset({"down", "bounce"})   # shadow spots: what a ray reaches first stops them
# v2 (2026-12-01, owner on v1: "yeah that did not come out good"; screenshot median 0.0021 linear, the build before
# 0.0136): v1 gave Dragonsreach 330 lm per m2 of floor; the audited warm rooms give 420 - 1950 (the Lodge 1684) before
# their per-reference fade (Fade1PlusMinus) and about 2700 with it (fade-weighted / base lumens 1.6 - 2.1, the Lodge
# 1.61: the fade as a lumens multiplier is the supported hypothesis above). RIG_GAIN x 8 (3 stops) puts the rig at
# that density at our fixed exposure (EV100 4): a measured correction of rig_k (supported hypothesis), not a filter
RIG_GAIN = 8.0
RIG_GRID_M = 3.0
RIG_MIN_CLEAR_M = 2.2
RIG_HANG_M = 0.4
RIG_MAX_HANG_M = 6.0
# a downlight reaches RIG_REACH_M past the floor below it (the Lodge shortens its 8 m kit lights where it places them:
# median 4.3 m), so neighbours share the floor and none lights the whole room; five floor points per column
# v2: v1 (1.5 / 4 m) left dark gaps between the columns' pools; the Lodge's effective radii run 4 - 10.5 m
RIG_REACH_M = 3.0
RIG_MIN_REACH_M = 6.0
RIG_WALL_M = 4.0
# v2: 1.2 m off the wall drew an oval per washer (v1 in game); 2.5 m spreads it, three wall points per washer
RIG_WASH_OFF_M = 2.5
RIG_WASH_SPAN_M = 1.5
RIG_WASH_HEIGHT_M = 3.0
RIG_WASH_MERGE_M = 2.5
RIG_BOUNCE_GRID_M = 6.0
RIG_BOUNCE_HEIGHT_M = 2.5              # over the floor (at most half the storey): above head height, cone clear of faces
RIG_BOUNCE_REACH_M = 1.5               # past the ceiling
# a bounce spot at most twice its template's lumens: Dragonsreach's 10 - 15 m roof asked 60000 of 28 of them (Skyrim's
# ceiling light comes from its directional ambient, which no light placed 2.5 m over the floor matches up there)
RIG_BOUNCE_MAX_LM = 16000.0
RIG_GLOW_R = (0.3, 1.5, 4.0)           # fraction of the Skyrim radius, held to 1.5 .. 4 m
RIG_MIN_LM, RIG_MAX_LM = 300.0, 60000.0
RIG_ITER = 60
RIG_MAX_LAYERS = 12


def rig_k() -> float:
    ref = MATCH_REF
    e = FILL_REF_LM * starfield_falloff(ref["d_m"], ref["radius_m"], exponent=4, attenuation=True) / (4 * math.pi)
    return e / skyrim_seen(ref["d_m"], ref["radius_m"], ref["fade"])


def aim_rotation(d) -> list:
    """Reference rotation (radians, as exterior.ref_matrix takes them) that turns local +X onto direction d:
    R (1, 0, 0) = (cos y cos z, -cos y sin z, sin y), so y = asin(d_z), z = atan2(-d_y, d_x)."""
    n = math.sqrt(sum(v * v for v in d)) or 1.0
    x, y, z = (v / n for v in d)
    return [0.0, math.asin(max(-1.0, min(1.0, z))), math.atan2(-y, x) if abs(x) + abs(y) > 1e-9 else 0.0]


def _sf_window(d, r):
    return max(0.0, 1 - (d / r) ** 4) / (d * d + SF_SOFT_M2) if d < r else 0.0


def _linear_to_srgb(v):
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def rig_colour(rgb_linear) -> list:
    """Display sRGB 0..255 (Starfield authors light colours as display sRGB, the survey) of a linear colour's
    chroma, brightest channel 255, rounded to steps of 8 (fewer LIGH records)."""
    m = max(rgb_linear) or 1.0
    return [int(min(255, round(_linear_to_srgb(v / m) * 255 / 8) * 8)) for v in rgb_linear]


def starfield_rig(refs, lighting: dict, points_m, tris, light_scale: float = 1.0, fill: bool = False,
                  shadow_clear_m: float = 0.0, tone_exp: float = None, fill_without_daylight=False) -> dict:
    """{"lights": [{"kind", "template", "pos" (units), "rot" (radians), "lumens", "radius_m", "fov", "color"}],
    "targets": n, "fit": relative rms error} for a room: see the block comment above. refs: the cell's references
    (positions in units; lights with their Skyrim "light"); points_m / tris: its collision (collision_geometry).
    shadow_clear_m (fill only; 2026-12-01, owner on Skyrim's pillar shadows: "Do that now"): no fill light within this
    many metres (across) of a Skyrim shadow-casting light over the same floor, so the non-shadow fills do not light
    in the shadows its Starfield shadow spot casts (the floor there stays a target: the fills further off still reach).
    fill_without_daylight (fill only; 2026-12-02, owner: "Yes" to tuning the window lights in small rooms): the fills
    are solved to Skyrim's light without its window lights (light_role "daylight"), which stay converted beside them:
    the Bannered Mare against Skyrim with Lux had the fill's brightest omni 1.7 m from a window light and the two
    spots facing windows 1.2 - 1.7 stops over, while the window lights alone came within 0.5 stop there.
    fill_without_daylight "omni": the fills are solved without any of Skyrim's omni lights (only the ambient, the
    directional light and the spotlights): every converted omni brings its own light.
    fill_without_daylight "low" (2026-12-03, owner: "Yes test it"): without the window lights and without the low shadow
    lights (shadow_aim "up": a hearth), which PluginSpike SHADOW_LIGHTS hang keeps as point lights that bring their own
    light; every other light stays in the target ("omni" left Warmaiden's 1 - 2 stops dark)."""
    import numpy as np
    pts = np.asarray(points_m, float)
    if not len(pts) or not len(tris):
        return {"lights": [], "targets": 0, "fit": None}
    sky = [(r["light"], r["pos"]) for r in refs if r.get("type") == "Light" and isinstance(r.get("light"), dict)
           and not r.get("disabled") and not r["light"].get("off_by_default")]
    k = rig_k() * RIG_GAIN * light_scale
    up = np.array([0.0, 0.0, 1.0])
    shadow_xyz = [tuple(v / UNITS_PER_M for v in pos) for L, pos in sky
                  if int(L.get("flags") or 0) & SKYRIM_OMNI_SHADOW] if shadow_clear_m > 0 else []
    # columns: RIG_GRID_M tiles that hold a reference
    cols = sorted({(math.floor(r["pos"][0] / UNITS_PER_M / RIG_GRID_M), math.floor(r["pos"][1] / UNITS_PER_M / RIG_GRID_M))
                   for r in refs})
    if not cols:
        return {"lights": [], "targets": 0, "fit": None}
    xy = np.array([[(i + 0.5) * RIG_GRID_M, (j + 0.5) * RIG_GRID_M] for i, j in cols])
    top = float(pts[:, 2].max()) + 1.0
    o = np.column_stack([xy, np.full(len(xy), top)])
    down = np.tile([0.0, 0.0, -1.0], (len(xy), 1))
    hits = [[] for _ in xy]                      # per column: surface heights, top first
    alive = np.arange(len(xy))
    for _ in range(RIG_MAX_LAYERS):
        if not len(alive):
            break
        t = ray_hits(o[alive], down[alive], pts, tris)
        keep = []
        for a, tt in zip(alive, t):
            if np.isfinite(tt):
                z = o[a, 2] - tt
                hits[a].append(z)
                o[a, 2] = z - 0.02
                keep.append(a)
        alive = np.array(keep, int)
    storeys = []                                 # (x, y, floor z, ceiling z)
    for (x, y), hs in zip(xy, hits):
        for above, below in zip(hs, hs[1:]):
            if above - below >= RIG_MIN_CLEAR_M:
                storeys.append((x, y, below, above))
    targets, lights, weight = [], [], []         # targets: (point m, normal, rgb linear wanted); weight: a column = a wall

    # tone_exp (2026-12-02, the Skyrim twin: Skyrim's screen is its light, Starfield's screen ~ light^0.72): the light
    # a target needs is Skyrim's total display light ^ tone_exp (TONE_EXP 1.39 measured; None: SKYRIM_GAMMA, as before)
    te = SKYRIM_GAMMA if tone_exp is None else tone_exp
    target_lights = sky
    if fill and fill_without_daylight:
        omni = fill_without_daylight == "omni"
        low = fill_without_daylight == "low"

        def low_shadow(r):                       # a low shadow light (a hearth), kept a point light (SHADOW_LIGHTS hang)
            a = shadow_aim(r["pos"], r["light"], points_m, tris)
            return bool(a) and a["aim"] == "up"
        target_lights = [(r["light"], r["pos"]) for r in refs if r.get("type") == "Light"
                         and isinstance(r.get("light"), dict) and not r.get("disabled")
                         and not r["light"].get("off_by_default")
                         and (r["light"].get("spot") if omni
                              else light_role(r) != "daylight" and not (low and low_shadow(r)))]

    def wanted(p_m, n):
        tot = skyrim_light_at(lighting or {}, target_lights, [v * UNITS_PER_M for v in p_m], tuple(n))["total"]
        return [(max(0.0, v) ** te if v <= 1.0 else v) * k for v in tot]

    q = RIG_GRID_M / 4
    for x, y, fz, cz in storeys:
        p = np.array([x, y, fz + 0.05])
        targets.append((p, up, wanted(p, up)))
        weight.append(0.2)
        for dx, dy in ((-q, -q), (q, -q), (-q, q), (q, q)):     # the column's floor in more detail: nearby lights share it
            pq = np.array([x + dx, y + dy, fz + 0.05])
            targets.append((pq, up, wanted(pq, up)))
            weight.append(0.2)
        if fill:
            if any(math.hypot(x - sx, y - sy) < shadow_clear_m and fz - 0.5 <= sz <= cz for sx, sy, sz in shadow_xyz):
                continue                                          # the shadow light's own floor (shadow_clear_m)
            lights.append({"kind": "fill", "pos": np.array([x, y, min(cz - RIG_FILL_DROP_M, fz + RIG_FILL_HEIGHT_M)]),
                           "axis": np.array([0.0, 0.0, -1.0]), "radius_m": RIG_FILL_R_M, "own": len(targets) - 5})
            continue
        hz = min(cz - RIG_HANG_M, fz + RIG_MAX_HANG_M)
        lights.append({"kind": "down", "pos": np.array([x, y, hz]), "axis": np.array([0.0, 0.0, -1.0]),
                       "radius_m": round(max(RIG_MIN_REACH_M, hz - fz + RIG_REACH_M), 1), "own": len(targets) - 5})
    # walls: four horizontal rays from each storey's floor point at 1.6 m (or half the room's height)
    wo, wd, wf = [], [], []
    for x, y, fz, cz in storeys:
        h = fz + min(1.6, (cz - fz) / 2)
        for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)):
            wo.append((x, y, h)); wd.append(d); wf.append((fz, cz))
    if wo:
        t = ray_hits(np.array(wo, float), np.array(wd, float), pts, tris)
        washers, found = [], []
        for oo, dd, (fz, cz), tt in zip(wo, wd, wf, t):
            if not (np.isfinite(tt) and 0.3 < tt <= RIG_WALL_M):
                continue
            dd = np.array(dd, float)
            w = np.array(oo) + dd * tt
            q = w - dd * min(RIG_WASH_OFF_M, tt - 0.1)
            q[2] = min(cz - RIG_HANG_M, fz + RIG_WASH_HEIGHT_M)
            if any(np.linalg.norm(q - u) < RIG_WASH_MERGE_M for u in washers):
                continue
            washers.append(q)
            found.append((np.array(oo, float), dd, tt, w, q))
        # the wall either side (where a ray from the floor point moved along the wall finds it near the same place)
        so, sd = [], []
        for oo, dd, tt, w, q in found:
            side = np.array([-dd[1], dd[0], 0.0])
            so += [oo + side * RIG_WASH_SPAN_M, oo - side * RIG_WASH_SPAN_M]
            sd += [dd, dd]
        st = ray_hits(np.array(so, float), np.array(sd, float), pts, tris) if so else []
        for i, (oo, dd, tt, w, q) in enumerate(found):
            n = -dd
            pw = [w] + [so[2 * i + k_] + dd * st[2 * i + k_] for k_ in (0, 1)
                        if np.isfinite(st[2 * i + k_]) and abs(st[2 * i + k_] - tt) < 0.5]
            for x in pw:
                targets.append((x + n * 0.05, n, wanted(x + n * 0.05, n)))
                weight.append(1.0 / len(pw))
            if fill:                                              # the wall is a target; the fill lights it
                continue
            axis = (w - q) / np.linalg.norm(w - q)
            lights.append({"kind": "wash", "pos": q, "axis": axis, "radius_m": 8.0, "own": len(targets) - len(pw)})
    # bounce: per RIG_BOUNCE_GRID_M tile and storey (its first column), a spot aimed up at the ceiling
    tiles = {}
    for x, y, fz, cz in storeys:
        tiles.setdefault((math.floor(x / RIG_BOUNCE_GRID_M), math.floor(y / RIG_BOUNCE_GRID_M), round(fz)), (x, y, fz, cz))
    for x, y, fz, cz in tiles.values():
        c_ = np.array([x, y, cz - 0.05])
        targets.append((c_, -up, wanted(c_, -up)))
        weight.append(0.5)
        if fill:
            continue
        bz = fz + min(RIG_BOUNCE_HEIGHT_M, (cz - fz) / 2)
        lights.append({"kind": "bounce", "pos": np.array([x, y, bz]), "axis": up.copy(),
                       "radius_m": round(cz - bz + RIG_BOUNCE_REACH_M, 1), "own": len(targets) - 1})
    if not targets:
        return {"lights": [], "targets": 0, "fit": None}
    # glows: fixed (their light at 1 m matches Skyrim's light at 1 m), subtracted from what the others must give
    glows = []
    for L, pos in ([] if fill else sky):                          # fill: the converted lights stay, no glows
        r_sky = float(L.get("radius") or 0.0) / UNITS_PER_M
        if r_sky <= 0:
            continue
        rg = min(RIG_GLOW_R[2], max(RIG_GLOW_R[1], RIG_GLOW_R[0] * r_sky))
        fade = min(max(float(L.get("fade", 1.0) or 0.0) + float(L.get("ref_fade_delta", 0.0) or 0.0), 0.05), MATCH_FADE_MAX)
        e1 = skyrim_seen(1.0, r_sky, fade) * k
        lm = e1 * 4 * math.pi / _sf_window(1.0, rg)
        c = L.get("color") or (255, 255, 255)
        glows.append({"kind": "glow", "pos": np.asarray(pos, float) / UNITS_PER_M, "radius_m": round(rg, 1),
                      "lumens": min(RIG_MAX_LM, max(RIG_MIN_LM, lm)), "color": [int(v) for v in c[:3]]})
    P = np.array([t[0] for t in targets]); N = np.array([t[1] for t in targets])
    W = np.array([t[2] for t in targets])                         # wanted, linear rgb
    tau = W @ np.array([0.2126, 0.7152, 0.0722])
    for g in glows:
        v = g["pos"][None] - P
        d = np.maximum(np.linalg.norm(v, axis=1), NEAR_M)
        ndl = np.maximum(0.0, (N * v).sum(1) / d)
        win = np.array([_sf_window(x, g["radius_m"]) for x in d])
        tau = tau - g["lumens"] * win / (4 * math.pi) * ndl
    tau = np.maximum(tau, 0.0)
    # transfer: target x light (spots: lumens over the cone's solid angle, nothing outside it)
    G = np.zeros((len(targets), len(lights)))
    for j, L in enumerate(lights):
        fov = RIG_FOV[L["kind"]] or 360.0                        # an omni: the whole sphere
        omega = 2 * math.pi * (1 - math.cos(math.radians(fov / 2)))
        v = P - L["pos"][None]
        d = np.maximum(np.linalg.norm(v, axis=1), NEAR_M)
        u = v / d[:, None]
        inside = (u @ L["axis"]) >= math.cos(math.radians(fov / 2))
        ndl = np.maximum(0.0, -(N * u).sum(1))
        win = np.array([_sf_window(x, L["radius_m"]) for x in d])
        G[:, j] = np.where(inside, win / omega * ndl, 0.0)
        if L["kind"] in RIG_SHADOW:                               # a shadow spot stops at walls
            idx = np.nonzero(G[:, j])[0]
            if len(idx):
                h = ray_hits(np.repeat(L["pos"][None], len(idx), 0), u[idx], pts, tris)
                G[idx[h < d[idx] - 0.1], j] = 0.0
    phi = np.array([tau[L["own"]] / max(G[L["own"], j], 1e-9) for j, L in enumerate(lights)])
    sw = np.sqrt(np.asarray(weight, float))
    Gw, tw = G * sw[:, None], tau * sw                            # weighted least squares
    cap = np.array([RIG_BOUNCE_MAX_LM if L["kind"] == "bounce" else RIG_MAX_LM for L in lights])
    phi = np.clip(phi, 0.0, cap) + 1.0
    for _ in range(RIG_ITER):                                      # Lee-Seung multiplicative NNLS
        a = Gw @ phi
        phi = phi * (Gw.T @ tw) / np.maximum(Gw.T @ a, 1e-12)
        phi = np.minimum(phi, cap)
    fit = float(np.sqrt(np.mean((Gw @ phi - tw) ** 2)) / max(float(np.sqrt(np.mean(tw ** 2))), 1e-9))
    out = []
    # the cut-off scales with light_scale (2026-12-01, round 5: at gain 0.5 the 300 lm cut dropped half the fill lights,
    # a different layout, not only a dimmer one)
    min_lm = RIG_MIN_LM * min(1.0, light_scale)
    for j, L in enumerate(lights):
        if phi[j] < min_lm:
            continue
        w = G[:, j] * phi[j]
        rgb = (W * w[:, None]).sum(0) if w.sum() > 0 else W[L["own"]]
        out.append({"kind": L["kind"], "template": RIG_TEMPLATES[L["kind"]],
                    "pos": [round(float(v) * UNITS_PER_M, 1) for v in L["pos"]],
                    "rot": [round(v, 4) for v in aim_rotation(L["axis"])], "lumens": float(f"{phi[j]:.2g}"),
                    "radius_m": float(L["radius_m"]), "fov": RIG_FOV[L["kind"]], "color": rig_colour(rgb)})
    for g in glows:
        out.append({"kind": "glow", "template": RIG_TEMPLATES["glow"],
                    "pos": [round(float(v) * UNITS_PER_M, 1) for v in g["pos"]], "rot": [0.0, 0.0, 0.0],
                    "lumens": float(f"{g['lumens']:.2g}"), "radius_m": g["radius_m"], "fov": None,
                    "color": [int(round(v / 8) * 8) if v < 252 else 255 for v in g["color"]]})
    return {"lights": out, "targets": len(targets), "fit": round(fit, 3)}
