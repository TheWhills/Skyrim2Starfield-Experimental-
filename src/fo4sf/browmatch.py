"""Eyebrows: each Skyrim brow worn as the Starfield brow most like it, in the colour Skyrim shows it (2026-12-08).

Owner, on the plain own heads: "they're all getting the same eyebrows" (verified in S2SFaceTest.esm: every man wore
the template NPC's Human_Male_Eyebrow_Stardard, every woman Human_Female_Eyebrow_ThickArched, as race copies) and
"when their hair is blonde or grey it gives them an eyebrow colour that's too light" (BCOL was the hair colour name).

Shape. Both games use one brow mesh per sex and paint the style in its texture: Skyrim's MaleBrows.nif /
FemaleBrows.nif with 11 diffuse textures per sex (the alpha is the brow; BrowsMaleHumanoid12NoBrow and
FemaleBrowsHuman12NoBrow have no model: no brow), Starfield's eyebrow_01.nif per sex with HDPT NAM2 naming the style's
textures/actors/human/faces/eyebrows/<NAM2>_opacity.dds (11 male, 12 female adult styles). `coverage` lays a brow's
opacity on its face as seen from the front, in the eye-spacing frame of fo4sf.facefeatures (eye centres' midpoint at
the origin, REF_EYE_SPACING apart); `descriptors` measures it (one side, both mirrored together); `match` gives each
Skyrim brow the Starfield brow nearest in those measures, each measure standardised within its own game and sex (the
bushiest Skyrim brow goes to the bushiest Starfield one: the games' brows differ as a whole in size and place).

Colour. Verified 2026-12-08 on Ralof's FaceGen head: his brow and his hair shapes have the same "hair tint" shader
colour (162, 154, 114 = 2 x his CLFM HairColor03BrightBlond 81, 77, 57), and Skyrim's brow textures are darker than its
hair textures (where opaque: brows about 72, 66, 60; HairLong.dds, 128 hair parts, 119, 101, 90). Under one tint the
brow shows at `brow_ratio` (about 0.64) of the hair (a supported hypothesis: the hair tint shader multiplies texture
and tint, so the tint cancels). Starfield's brow colours are named as its hair colours and vanilla NPCs mostly wear the
hair's name on the brows (Brown hair: Brown brows 261 of 342), so the brow colour of the hair's name is "a brow like the
hair"; `brow_colour_name` darkens that by Skyrim's ratio and takes the nearest natural Starfield brow colour in CIELAB
(BCOL_NAMES; each <NAM2>_<colour>_color.dds is the finished colour, measured where the opacity is over half). Owner:
blonde and grey hair gave brows "too light". Vanilla darkens too: of 132 platinum-haired NPCs 110 have black brows.
"""
from typing import Dict, Iterable, Optional, Tuple

import numpy as np

# front view grid in the eye-spacing frame (metres): x across the face, z up from the eyes' centres
STEP = 0.0004
X0, X1, Z0, Z1 = -0.075, 0.075, -0.005, 0.045
ON = 1.0            # mm of opacity-weighted height a column needs to count as brow
SOLID = 0.3         # opacity counted as brow for the thickness
# measure -> weight in the match (2026-12-08, chosen by eye on the contact sheet: thickness and amount first, then the
# arch and how the brow runs, then where it starts and sits)
WEIGHTS = {"thick": 1.5, "mass": 1.5, "density": 1.0, "arch": 1.2, "slope": 1.0, "length": 0.7, "inner": 1.0,
           "height": 0.5, "inner_thick": 0.7, "outer_thick": 0.7}
# Starfield brow colours vanilla NPCs wear (BCOL, Starfield.esm 2026-12-08: Black 800 ... Platinum 3), the case as
# there; the bright ones (Ruby, Violet, Blue, Teal, ...) left out
BCOL_NAMES = ("Black", "Brown", "BlackBrown", "SaltAndBrown", "DirtyBlonde", "Copper", "Amber", "Grey", "Jet",
              "SaltAndPepper", "Auburn", "White", "Blonde", "Platinum")
# Starfield styles no Skyrim brow is like, never chosen: Sliced has a shaved gap (2026-12-08 sheet: it took Skyrim's
# short flat brow 04 and the long near-joined 07)
SKIP_STYLES = ("Sliced",)
# CIELAB distance another brow colour must beat the hair's own name by (2026-12-08: without it dark colours moved
# sideways for a step too small to see, BlackBrown -> Amber 1.9 nearer; the light ones move 5-12 nearer)
KEEP_MARGIN = 3.0


def decode(data: bytes) -> np.ndarray:
    """RGBA uint8 (h, w, 4) of a DDS's top mip: BC4 (Starfield's opacity, as grey with that alpha), BC1 / DXT1 / DXT5
    (Skyrim's brows, Starfield's colours) or uncompressed RGBA8."""
    from . import skintone, textures
    h = textures.read_dds_header(data)
    if h["dxgi"] in (80, 81):
        plane = textures.decode_bc4(data[h["data_offset"]:], h["width"], h["height"])
        plane = np.asarray(plane)
        if plane.dtype != np.uint8:
            plane = np.clip(np.round(plane * (255.0 if plane.max() <= 1.0 else 1.0)), 0, 255).astype(np.uint8)
        return np.stack([plane, plane, plane, plane], -1)
    if h["dxgi"] in skintone.RAW_RGBA:
        return skintone.decode_dds(data)
    return textures.decode_dxt(data)


def grid_shape() -> Tuple[int, int]:
    return int(round((Z1 - Z0) / STEP)), int(round((X1 - X0) / STEP))


def coverage(points, uvs, tris, plane) -> np.ndarray:
    """(H, W) 0-1: the texture plane (h, w, values 0-255) sampled through the mesh's UVs (wrapped) at each grid pixel
    of the front view (points in the eye-spacing frame, x and z), the most opaque layer where triangles overlap. Row 0
    is the top."""
    pts, uv, tris = np.asarray(points, float), np.asarray(uvs, float), np.asarray(tris, int)
    plane = np.asarray(plane)
    H, W = grid_shape()
    out = np.zeros((H, W))
    ih, iw = plane.shape[:2]
    for t in tris:
        a, b, c = pts[t][:, [0, 2]]
        lo = np.floor((np.minimum(np.minimum(a, b), c) - [X0, Z0]) / STEP).astype(int)
        hi = np.ceil((np.maximum(np.maximum(a, b), c) - [X0, Z0]) / STEP).astype(int)
        lo, hi = np.maximum(lo, 0), np.minimum(hi, [W - 1, H - 1])
        if (hi < lo).any():
            continue
        m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
        if abs(np.linalg.det(m)) < 1e-14:
            continue
        xs, zs = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        p = np.stack([X0 + (xs + 0.5) * STEP, Z0 + (zs + 0.5) * STEP], -1)
        l12 = np.einsum("ij,...j->...i", np.linalg.inv(m), p - a)
        w = np.concatenate([1 - l12.sum(-1, keepdims=True), l12], -1)
        inside = (w >= -1e-6).all(-1)
        if not inside.any():
            continue
        u = (w[inside][:, :, None] * uv[t][None]).sum(1)
        px = np.clip(((u[:, 0] % 1.0) * iw).astype(int), 0, iw - 1)
        py = np.clip(((u[:, 1] % 1.0) * ih).astype(int), 0, ih - 1)
        v = plane[py, px] / 255.0
        zz, xx = zs[inside], xs[inside]
        np.maximum.at(out, (zz, xx), v)
    return out[::-1]


def descriptors(cov) -> Optional[Dict[str, float]]:
    """Measures (mm) of a brow's coverage (both sides mirrored onto x >= 0): thick (opaque height, amount-weighted),
    mass (amount, mm^2), density (amount per opaque height), arch (centre line at the middle above its ends), slope
    (outer end above inner end), length, inner (where it starts from the middle), height (centre line above the
    eyes), inner_thick / outer_thick (the first / last fifth). None for an empty map."""
    c = np.asarray(cov, float)[::-1]                       # row 0 = lowest
    H, W = c.shape
    mm = STEP * 1000.0
    xs = (X0 * 1000.0) + (np.arange(W) + 0.5) * mm
    zs = (Z0 * 1000.0) + (np.arange(H) + 0.5) * mm
    side = np.where(xs >= 0)[0]
    cs = (c[:, side] + c[:, W - 1 - side]) / 2
    x = xs[side]
    amount = cs.sum(0) * mm
    on = np.where(amount > ON)[0]
    if not len(on):
        return None
    seg = np.arange(on[0], on[-1] + 1)
    zc = (cs * zs[:, None]).sum(0) / np.maximum(cs.sum(0), 1e-9)
    thick = (cs > SOLID).sum(0) * mm
    k = lambda f: seg[int(round(f * (len(seg) - 1)))]     # noqa: E731
    zin, zmid, zout = zc[k(0.1)], zc[k(0.5)], zc[k(0.9)]
    fifth = max(1, len(seg) // 5)
    wts = np.maximum(amount[seg], 1e-9)
    return {"thick": float(np.average(thick[seg], weights=wts)), "mass": float(amount[seg].sum() * mm),
            "density": float(amount[seg].sum() / max(thick[seg].sum(), 1e-9)), "arch": float(zmid - (zin + zout) / 2),
            "slope": float(zout - zin), "length": float(x[on[-1]] - x[on[0]]), "inner": float(x[on[0]]),
            "height": float(np.average(zc[seg], weights=wts)), "inner_thick": float(thick[seg[:fifth]].mean()),
            "outer_thick": float(thick[seg[-fifth:]].mean())}


def _standardised(group: Dict[str, Dict[str, float]], keys, pool=None) -> np.ndarray:
    """group's measures less the pool's mean (default: the group itself), over its spread."""
    a = np.array([[group[n][k] for k in keys] for n in group], float)
    ref = a if pool is None else np.array([[pool[n][k] for k in keys] for n in pool], float)
    sd = ref.std(0)
    return (a - ref.mean(0)) / np.where(sd > 1e-9, sd, 1.0)


def match(skyrim: Dict[str, Dict[str, float]], starfield: Dict[str, Dict[str, float]],
          weights: Dict[str, float] = None, skyrim_pool: Optional[Iterable[str]] = None,
          skip: Iterable[str] = ()) -> Dict[str, Tuple[str, float]]:
    """{Skyrim brow: (nearest Starfield brow, distance)}: each measure standardised within its own game's brows (one
    sex; Skyrim's mean and spread from skyrim_pool's brows when given: the human brows, each texture once), the
    weighted distance between them. Starfield brows whose name holds a word in skip are not chosen (their mean and
    spread still count)."""
    weights = WEIGHTS if weights is None else weights
    if not skyrim or not starfield:
        return {}
    keys = sorted(weights)
    w = np.array([weights[k] for k in keys])
    pool = {n: skyrim[n] for n in (skyrim_pool or ()) if n in skyrim} or None
    zs, zk = _standardised(starfield, keys), _standardised(skyrim, keys, pool)
    names = list(starfield)
    banned = np.array([any(s.lower() in n.lower() for s in skip) for n in names])
    out = {}
    for i, n in enumerate(skyrim):
        d = np.sqrt((((zs - zk[i]) * w) ** 2).sum(1))
        d = np.where(banned, np.inf, d)
        j = int(np.argmin(d))
        out[n] = (names[j], round(float(d[j]), 3))
    return out


def opaque_rgb(rgba, alpha=None, cut: int = 128) -> Optional[list]:
    """Mean RGB (0-255) where the alpha (its own, or the given plane) is over cut; None when nothing is."""
    rgba = np.asarray(rgba)
    a = rgba[..., 3] if alpha is None else np.asarray(alpha)
    if a.shape != rgba.shape[:2]:
        ys = (np.arange(rgba.shape[0]) * a.shape[0] // rgba.shape[0])
        xs = (np.arange(rgba.shape[1]) * a.shape[1] // rgba.shape[1])
        a = a[ys][:, xs]
    sel = a > cut
    if not sel.any():
        return None
    return [round(float(v), 1) for v in rgba[..., :3][sel].mean(0)]


def luma(rgb) -> float:
    r, g, b = (float(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def brow_ratio(brow_texture_rgb, hair_texture_rgb) -> float:
    """How bright Skyrim shows the brow against the hair under the same tint: their textures' lightness ratio (at most
    1)."""
    h = luma(hair_texture_rgb)
    return min(1.0, luma(brow_texture_rgb) / h) if h > 1e-6 else 1.0


def brow_colour_name(hair_name, palette, ratio, names: Iterable[str] = BCOL_NAMES) -> Tuple[Optional[str], dict]:
    """(Starfield brow colour, report): the brow colour of the hair's name (palette {name any case: rgb}) times ratio,
    the nearest of names when it is KEEP_MARGIN nearer than the hair's own name, else that name; (None, ...) when the
    palette has no colour of that name."""
    low = {k.lower(): v for k, v in palette.items() if v is not None}
    base = low.get((hair_name or "").lower())
    if base is None:
        return None, {"note": f"no brow colour named {hair_name}"}
    target = [round(float(v) * ratio, 1) for v in base]
    name, dist = nearest_colour(target, palette, names)
    own = round(float(np.linalg.norm(lab(base) - lab(target))), 2)
    if name is None or own - dist < KEEP_MARGIN:
        own_name = next((n for n in names if n.lower() == hair_name.lower()), hair_name)
        name, dist = own_name, own
    return name, {"hair": hair_name, "ratio": round(float(ratio), 3), "target_rgb": target, "starfield": name,
                  "lab_distance": dist}


def lab(rgb) -> np.ndarray:
    """CIELAB (D65) of sRGB 0-255."""
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = (m @ c) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def nearest_colour(rgb, palette: Dict[str, Iterable[float]], names: Iterable[str] = BCOL_NAMES) -> Tuple[Optional[str], float]:
    """(name, CIELAB distance) of the palette colour ({name, any case: rgb}) nearest rgb, among names (returned in
    their case)."""
    low = {k.lower(): v for k, v in palette.items() if v is not None}
    target = lab(rgb)
    best = (None, float("inf"))
    for n in names:
        if n.lower() in low:
            d = float(np.linalg.norm(lab(low[n.lower()]) - target))
            if d < best[1]:
                best = (n, round(d, 2))
    return best
