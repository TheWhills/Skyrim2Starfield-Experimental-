"""Skyrim eye textures as Starfield iris textures (2026-11-30, owner: "get the eye textures themselves converted, elf
eyes in skyrim have different colors i.e. black eyes, big iris's, red eyes"; "vanilla skyrim eyes for now").

Verified layouts (owner's files, 2026-11-30):
  Skyrim: one 256 x 256 texture per eyes head part (TXST TX00, e.g. Actors\\Character\\Eyes\\EyeDarkElfDeepRed.dds),
  the eye painted in its lower half - the sclera (coloured: a Dunmer's is dark red) and the iris around a pupil near
  (0.5, 0.75); the upper half black, a small logo in the lower right corner.
  Starfield: a 1024 x 1024 BC1 sRGB iris texture per eye colour (AVMD SimpleGroup_EyeColor: LNAM name, VNAM
  textures/actors/human/faces/eyes/iris_<name>_color.dds), the eyeball seen from the front: iris centred (radius
  ~124 px), sclera around it, darkening to a dark rim.
The conversion keeps Skyrim's picture - its colours, its sclera, its iris size relative to a human Skyrim eye - and
lays it out as Starfield's: one scale around the pupil (Skyrim's iris radius -> Starfield's x the eye's relative iris
size), the sclera Skyrim does not paint filled with its own sclera colour, Starfield's fine detail (veins, fibres)
over it as a luminance ratio (Skyrim's 256 texture is a third of Starfield's resolution), Starfield's rim shading,
and one colour gain measured from the sclera of a human eye in both games, so Skyrim's brighter eye white does not
glow in Starfield.
"""
from typing import Dict, Optional, Tuple

import numpy as np

SKY_BAND = 0.23                  # the sclera Skyrim paints around its pupil, as a fraction of the texture width
HUMAN_IRIS_FRAC = 42 / 256       # vanilla Skyrim EyeHazel's iris radius / width (measured 2026-11-30)
DETAIL_IRIS = (0.85, 1.2)        # Starfield detail range inside the iris (Skyrim's own pattern stays)
DETAIL_SCLERA = (0.7, 1.4)


def lum(a: np.ndarray) -> np.ndarray:
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def _rgb(a: np.ndarray) -> np.ndarray:
    a = np.asarray(a)
    a = a[..., :3]
    return a.astype(np.float32) / 255.0 if a.dtype == np.uint8 else a.astype(np.float32)


def blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Separable Gaussian blur (edges clamped) of an (h, w[, c]) float array."""
    if sigma <= 0:
        return a
    r = int(3 * sigma + 0.5)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = a
    for axis in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (r, r)
        p = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        for i, w in enumerate(k):
            sl = [slice(None)] * a.ndim
            sl[axis] = slice(i, i + out.shape[axis])
            acc += w * p[tuple(sl)]
        out = acc
    return out


def bicubic(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Catmull-Rom sampling of an (h, w, c) image at float pixel coordinates (edges clamped)."""
    h, w = img.shape[:2]
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx = (x - x0)[..., None]
    fy = (y - y0)[..., None]

    def wts(t):
        return [((-t + 2) * t - 1) * t / 2, ((3 * t - 5) * t * t + 2) / 2, ((-3 * t + 4) * t + 1) * t / 2,
                (t - 1) * t * t / 2]
    wx, wy = wts(fx), wts(fy)
    out = 0
    for j in range(4):
        yy = np.clip(y0 + j - 1, 0, h - 1)
        row = 0
        for i in range(4):
            row = row + wx[i] * img[yy, np.clip(x0 + i - 1, 0, w - 1)]
        out = out + wy[j] * row
    return out


def sky_geometry(img) -> Dict:
    """{cx, cy, iris (px), sclera (rgb 0..1)} of a Skyrim eye texture: the pupil is the darkest blob near the middle
    of the lower half; the iris edge is where the radial colour profile comes down to the sclera's (the median of the
    ring at 0.215 - 0.235 of the width)."""
    img = _rgb(img)
    h, w = img.shape[:2]
    low = img[h // 2:]
    L = lum(low)
    yy, xx = np.mgrid[0:low.shape[0], 0:w]
    mid = ((xx - w / 2) ** 2 + (yy - low.shape[0] / 2) ** 2) < (0.3 * w) ** 2
    m = mid & (L <= np.percentile(L[mid], 2))
    cy, cx = float(yy[m].mean() + h // 2), float(xx[m].mean())
    Y, X = np.mgrid[0:h, 0:w]
    R = np.hypot(X - cx, Y - cy)
    below = Y > h // 2 + 2
    ring = (R > 0.215 * w) & (R < 0.235 * w) & below
    scl = np.median(img[ring], axis=0)
    radii = list(range(2, int(SKY_BAND * w)))
    prof = np.array([np.linalg.norm(img[(R >= r - 0.5) & (R < r + 0.5) & below].mean(0) - scl) for r in radii])
    lums = np.array([float(lum(img[(R >= r - 0.5) & (R < r + 0.5) & below].mean(0)[None])[0]) for r in radii])
    # the pupil ends where the luminance leaves its dark core; the iris is measured from there out, so a black pupil
    # does not set the contrast scale for an iris close to its sclera (a Dunmer's red on red)
    p_end = next((i for i, v in enumerate(lums) if v > lums[0] + 0.25 * (lums.max() - lums[0])), 0)
    start = min(int(p_end * 1.2) + 1, len(prof) - 1)
    peak = prof[start: max(start + 1, len(prof) * 3 // 4)].max()
    edge = next((radii[i] for i in range(len(prof) - 1, start, -1) if prof[i] > 0.35 * peak),
                int(HUMAN_IRIS_FRAC * w))
    return {"cx": cx, "cy": cy, "iris": float(edge), "sclera": scl}


# Starfield's iris radius / texture width: the same on every vanilla iris whose edge stands out (copper, hazel, blue,
# red, iron, brown, browndark: 122 - 126 px of 1024, the luminance halfway point; measured 2026-11-30); grey, green and
# sulfur are too close to their sclera in luminance to measure, and share the layout
SF_IRIS_FRAC = 124 / 1024


def sf_geometry(img) -> Dict:
    """{cx, cy, iris (px), sclera (rgb 0..1)} of a Starfield iris texture: centred, iris SF_IRIS_FRAC of the width,
    the sclera the median of the ring at 0.18 - 0.22 of the width."""
    img = _rgb(img)
    h, w = img.shape[:2]
    cx = cy = w / 2
    Y, X = np.mgrid[0:h, 0:w]
    R = np.hypot(X - cx, Y - cy)
    ring = (R > 0.18 * w) & (R < 0.22 * w)
    return {"cx": cx, "cy": cy, "iris": SF_IRIS_FRAC * w, "sclera": np.median(img[ring], axis=0)}


def colour_gain(sky_human, sf_human) -> np.ndarray:
    """Per-channel gain taking a human Skyrim eye's sclera to a human Starfield eye's (both games' eye white)."""
    g = sf_geometry(sf_human)["sclera"] / np.maximum(sky_geometry(sky_human)["sclera"], 1e-3)
    return np.clip(g, 0.3, 1.5).astype(np.float32)


def convert(sky, sf_template, gain=None, size: int = 1024, geometry: Optional[Dict] = None,
            iris_detail: bool = True) -> Tuple[np.ndarray, Dict]:
    """(rgb uint8 (size, size, 3), report) of a Skyrim eye texture laid out as a Starfield iris texture (module doc).
    sf_template: a vanilla Starfield iris texture (its geometry, fine detail and rim shading).
    geometry: {cx, cy, iris} to use instead of measuring them (2026-12-07: Skyrim's EyeBlind.dds has a milky iris
    with no pupil, so sky_geometry put its middle 18 px off; Skyrim's human eyes share one layout, so a human eye's
    geometry is passed). iris_detail False: no template detail inside the iris (its pupil and fibres: a blind eye
    has neither)."""
    sky = _rgb(sky)
    tpl = _rgb(sf_template)
    w = sky.shape[1]
    sg = dict(sky_geometry(sky), **{k: v for k, v in (geometry or {}).items() if k in ("cx", "cy", "iris")})
    fg = sf_geometry(tpl)
    k = size / tpl.shape[0]
    fcx, fcy, fr = fg["cx"] * k, fg["cy"] * k, fg["iris"] * k
    rel = (sg["iris"] / w) / HUMAN_IRIS_FRAC
    fr_t = fr * rel
    s = sg["iris"] / fr_t
    Y, X = np.mgrid[0:size, 0:size].astype(np.float32)
    dx, dy = X - fcx, Y - fcy
    r = np.hypot(dx, dy)
    smp = bicubic(sky, sg["cx"] + dx * s, sg["cy"] + dy * s)
    s_max = SKY_BAND * w
    t = np.clip((r * s - 0.85 * s_max) / (0.15 * s_max), 0, 1)[..., None]
    base = smp * (1 - t) + sg["sclera"][None, None, :] * t
    if tpl.shape[0] != size:
        idx = (np.arange(size) / k).astype(int).clip(0, tpl.shape[0] - 1)
        tpl = tpl[idx][:, idx]
    L = lum(tpl)
    ratio = L / np.maximum(blur(L, 5.0), 1e-3)
    inside = r < fr_t * 1.05
    detail = np.where(inside, np.clip(ratio, *DETAIL_IRIS) if iris_detail else 1.0,
                      np.clip(ratio, *DETAIL_SCLERA))[..., None]
    # the eyeball's rim shading from the template, its own (darker) iris taken out so it does not darken ours twice
    scl_l = max(float(lum(fg["sclera"][None, None, :])[0, 0]), 1e-3)
    shade = np.clip(blur(np.where(r < fr * 1.4, scl_l, L), 25.0) / scl_l, 0.15, 1.0)[..., None]
    out = base * detail * shade
    if gain is not None:
        out = out * np.asarray(gain, np.float32)[None, None, :]
    rgb = (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)
    return rgb, {"skyrim_iris_px": round(sg["iris"], 1), "iris_vs_human": round(rel, 2),
                 "starfield_iris_px": round(float(fr_t), 1), "skyrim_sclera": [round(float(v) * 255) for v in sg["sclera"]]}


def decode_raw(data: bytes, texconv: str = "") -> np.ndarray:
    """RGB uint8 (h, w, 3) of a DDS's top mip, its stored values as they are: skintone.decode_dds (RGBA8 / BC1:
    Starfield's iris textures), else texconv to R8G8B8A8_UNORM (Skyrim's eye textures are DXT5 flagged linear; into an
    _SRGB format texconv would 'correct' them, 123 -> 185, verified 2026-11-30)."""
    import os
    import tempfile
    from . import skintone, textures
    try:
        return skintone.decode_dds(data)[..., :3]
    except ValueError:
        if not texconv:
            raise
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.dds"), os.path.join(d, "out")
        os.makedirs(dst)
        with open(src, "wb") as fh:
            fh.write(data)
        textures.texconv(texconv, src, dst, "R8G8B8A8_UNORM", ("-m", "1"))
        with open(os.path.join(dst, "in.dds"), "rb") as fh:
            return skintone.decode_dds(fh.read())[..., :3]


def encode(rgb: np.ndarray, path: str, texconv: str = "") -> str:
    """Write rgb as Starfield's iris textures are stored: BC1 sRGB with every mip (texconv), else uncompressed RGBA8
    sRGB, one mip. Returns the format written."""
    import os
    import tempfile
    from . import skintone, textures
    rgba = np.concatenate([rgb, np.full(rgb.shape[:2] + (1,), 255, np.uint8)], -1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if texconv:
        with tempfile.TemporaryDirectory() as d:
            tmp = os.path.join(d, os.path.basename(path))
            with open(tmp, "wb") as fh:
                fh.write(skintone.raw_dds(rgba))
            textures.texconv(texconv, tmp, os.path.dirname(path), "BC1_UNORM_SRGB")
        return "BC1_UNORM_SRGB"
    with open(path, "wb") as fh:
        fh.write(skintone.raw_dds(rgba))
    return "R8G8B8A8_UNORM_SRGB"
