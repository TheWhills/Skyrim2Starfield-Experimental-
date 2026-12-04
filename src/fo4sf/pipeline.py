"""Batch conversion of Fallout 4 statics read straight from the game's BA2 archives.

    src = Fo4Archives("<FO4 Data dir>")
    conv = Converter(src, staging, texconv, content_resources_zip, collision_template_nif_bytes)
    result = conv.convert_nif("meshes/setdressing/patiofurniture/chairpatio01.nif")

Each shape uses its own material; materials/textures are converted once and cached. Anything that cannot be converted falls
back to a placeholder material (tier T1) instead of failing the asset. Needs numpy and texconv.
"""
import hashlib
import os
import re
import shutil
import struct
import tempfile
from typing import Dict, List, Optional

from . import ba2 as ba2mod
from . import convert_material as cm
from . import convert_static, nif, sfcollision, sfnif, textures


def publish(dst: str, data: bytes = None, src: str = None, tries: int = 20) -> None:
    """dst written whole or not at all: to a file of this process's own next to it, then renamed over dst (2026-11-30:
    item_convert fits items in parallel processes, and the male and female fits of an item convert the same textures
    into the same _staging files; the contents are the same, the last rename wins). src: copied as shutil.copy2 did
    (its times kept); else data. Retries while another process's rename holds the file (Windows)."""
    import time
    tmp = f"{dst}.{os.getpid()}.tmp"
    if src is not None:
        shutil.copy2(src, tmp)
    else:
        with open(tmp, "wb") as fh:
            fh.write(data)
    for i in range(tries):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if i == tries - 1:
                os.remove(tmp)
                raise
            time.sleep(0.05 * (i + 1))


def publish_text(dst: str, text: str) -> None:
    """publish() of text written as open(dst, "w", encoding="utf-8", newline="\n") did."""
    publish(dst, text.encode("utf-8"))

DOOR_RE = re.compile(r"[\\/]doors?[\\/]|door[^\\/]*\.nif$", re.I)
NOT_HINGED_RE = re.compile(r"vault|elevator|garage|gate|hatch|slid", re.I)   # sliding / lifting doors animate differently
# FO4 load doors never swing open into the next space: activating one teleports. Destinations are not ported yet, so a
# rigged swing opened onto the void behind the wall (Parsons: walked through the entrance door, fell to z -72). Keep
# them shut and solid with their native collision; the missing teleport is reported per asset as "load_door".
LOAD_DOOR_RE = re.compile(r"door[^\\/]*load[^\\/]*\.nif$|load[^\\/]*door[^\\/]*\.nif$", re.I)


class Fo4Archives:
    def __init__(self, data_dir: str):
        self.meshes, self.materials, self.textures = [], [], []
        for fn in sorted(os.listdir(data_dir)):
            low = fn.lower()
            if not (low.endswith(".ba2") and low.startswith("fallout4 - ")):
                continue
            if "meshes" in low:
                self.meshes.append(ba2mod.Ba2(os.path.join(data_dir, fn)))
            elif "materials" in low:
                self.materials.append(ba2mod.Ba2(os.path.join(data_dir, fn)))
            elif "textures" in low:
                self.textures.append(ba2mod.Ba2(os.path.join(data_dir, fn)))

    @staticmethod
    def _read(archives, name):
        for a in archives:
            i = a.find(name)
            if i is not None:
                return a.read(i)
        return None

    def mesh(self, name):
        return self._read(self.meshes, name)

    def material(self, name):
        return self._read(self.materials, name)

    def texture(self, name):
        n = name.replace("\\", "/").lstrip("/")
        return self._read(self.textures, n if n.lower().startswith("textures/") else "textures/" + n)

    def mesh_names(self, pattern: str):
        rx = re.compile(pattern, re.I)
        out = []
        for a in self.meshes:
            out += [n for n in a.names if n.lower().endswith(".nif") and rx.search(n.replace("\\", "/"))]
        return sorted(set(out), key=str.lower)


def _box_blur(img, r, rx=None):
    """Separable box blur (edge-clamped) of a 2-D float array: radius r down the rows (V), rx across (U; default r)."""
    import numpy as np
    out = np.asarray(img, np.float64)
    for axis, r in ((0, r), (1, r if rx is None else rx)):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r + 1, r)
        c = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
        hi = np.take(c, range(2 * r + 1, c.shape[axis]), axis=axis)
        lo = np.take(c, range(0, c.shape[axis] - 2 * r - 1), axis=axis)
        out = (hi - lo) / (2 * r + 1)
    return out


# Starfield's own hair maps, measured by scripts/armor/hair_probe.py on the owner's game (2026-11-03: the bob's
# Medium_Hair_Shared and Long_Unkempt_Wavy_Hair_Shared, the buzz cuts' Beard_shared): albedo a dark brown, mean sRGB
# (36-42, 22-26, 12-14) with a luminance spread of only ~10 (the hair colour option tints it); ambient occlusion mostly
# 108 / 255 (p10 = median 108-125, p90 ~190); hair ID low (median 30-48, p90 62-101). Ours were a light Skyrim
# albedo (~120-180), AO white and IDs spread over 0-255: the hair drew far brighter and patchier than vanilla.
VANILLA_HAIR_ALBEDO = (38, 23, 12)
VANILLA_AO = (108, 190)
VANILLA_HAIR_ID = (28, 101)


# ... and the luminance of the visible albedo texels (owner's game, the three materials above, 2026-11-03): sRGB
# percentiles 5 / 25 / 50 / 75 / 95 = 7-10 / 13-17 / 20-24 / 28-32 / 44-49, roots darker than tips; colour ratio
# R : G : B = 1.56-1.62 : 1 : 0.52-0.56. Starfield colours hair from a colour map shared by all hairstyles (Nexus
# 'Ombre Hair Colours': a colour's light-to-dark gradient shows along every hairstyle's strands), i.e. supported:
# looked up by the albedo's brightness. A brighter or wider albedo than vanilla's lands elsewhere on that map: the
# owner's blonde shots after f5280e6 (albedo only scaled to vanilla's mean) were grey-white and patchy.
VANILLA_LUMINANCE = ((0, 3.0), (5, 8.7), (25, 14.5), (50, 21.5), (75, 30.0), (95, 45.5), (100, 70.0))
VANILLA_RATIO = (1.59, 1.0, 0.54)


def vanilla_albedo(rgba):
    """The albedo's brightness remapped by rank onto vanilla hair's (VANILLA_LUMINANCE, from its visible texels:
    alpha >= 128, all when none), coloured in vanilla's brown ratio: the texture's own light / dark pattern kept, its
    range and colour Starfield's. (h, w, 3) uint8."""
    import numpy as np
    px = np.asarray(rgba)
    rgb = px[:, :, :3].astype(np.float64)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    seen = px[:, :, 3] >= 128 if px.shape[2] > 3 else np.ones(px.shape[:2], bool)
    if not seen.any():
        seen = np.ones(px.shape[:2], bool)
    qs = [q for q, _v in VANILLA_LUMINANCE]
    src = np.percentile(lum[seen], qs)
    src = np.maximum.accumulate(src + np.arange(len(src)) * 1e-6)          # strictly rising
    target = np.interp(lum, src, [v for _q, v in VANILLA_LUMINANCE])
    ratio = np.asarray(VANILLA_RATIO, np.float64)
    g = target / float(ratio @ np.array([0.2126, 0.7152, 0.0722]))
    return np.clip(np.rint(g[:, :, None] * ratio[None, None, :]), 0, 255).astype(np.uint8)


def vanilla_strand_maps(hair_id):
    """(ambient occlusion, hair ID) per strand in the ranges of Starfield's own hair maps, from strand_maps' per-strand
    random value (0-255): AO mostly near its low end (squared), as vanilla's (p10 = median), IDs spread evenly."""
    import numpy as np
    r = np.asarray(hair_id, np.float64) / 255.0
    ao = VANILLA_AO[0] + (VANILLA_AO[1] - VANILLA_AO[0]) * r * r
    hid = VANILLA_HAIR_ID[0] + (VANILLA_HAIR_ID[1] - VANILLA_HAIR_ID[0]) * r
    return np.rint(ao).astype(np.uint8), np.rint(hid).astype(np.uint8)


def cutout_alpha(alpha, threshold: int, width: int = 48):
    """Alpha remapped for the strand cut so that it draws what Skyrim's alpha test drew: solid from `width` / 2 over
    Skyrim's threshold, nothing from `width` / 2 under it, a ramp between (the strands' ragged ends). Plain alpha as
    coverage left the hair Skyrim drew solid half see-through (alpha 0.4-0.7 over a threshold of 0.3: owner's front
    shot 2026-11-03, the sides stringy with dark gaps next to the solid top)."""
    import numpy as np
    a = np.asarray(alpha, np.float64)
    return np.clip(np.rint((a - (threshold - width / 2.0)) / width * 255.0), 0, 255).astype(np.uint8)


def sample_texels(img, uv, scale: float = 1.0):
    """Values of a (h, w) image at UV points (n, 2) (wrapping; row = v), at `scale` x the image's own size."""
    import numpy as np
    img = np.asarray(img)
    h, w = img.shape[:2]
    uv = np.asarray(uv, float)
    col = np.floor(np.mod(uv[:, 0], 1.0) * w).astype(int).clip(0, w - 1)
    row = np.floor(np.mod(uv[:, 1], 1.0) * h).astype(int).clip(0, h - 1)
    return img[row, col]


def normalize_region_alpha(alpha, uv, level: float = 0.9, floor: int = 8, max_gain: float = 8.0):
    """The alpha scaled so the `level` percentile of the hair the shape shows (its UV sample points `uv`, texels over
    `floor`) becomes full: a layer Skyrim alpha-blended at a low alpha (the vanilla hairlines: a faint wash of
    colour over the scalp) reaches the strand cut at the same density as the hair over it. (alpha, report)."""
    import numpy as np
    a = np.asarray(alpha)
    seen = sample_texels(a, uv).astype(np.float64)
    hair = seen[seen > floor]
    rep = {"samples": int(len(seen)), "alpha_mean": round(float(seen.mean()) / 255.0, 3) if len(seen) else 0.0}
    if len(hair) < 4:
        rep["gain"] = 1.0
        return a, rep
    gain = float(np.clip(255.0 / max(np.percentile(hair, 100 * level), 1.0), 1.0, max_gain))
    rep["gain"] = round(gain, 2)
    return np.clip(np.rint(a.astype(np.float64) * gain), 0, 255).astype(np.uint8), rep


def strand_orientation(alpha, rgb=None, block: int = 32, ratio: float = 1.3):
    """Per texel True where the texture's strands run along U (across the image), False where along V (down it),
    judged per `block`-texel square from where the image changes most: strands vary across their width, little along
    their length (gradient energy of the alpha plus the luminance; one direction must win by `ratio`). Undecided
    squares take their neighbours' majority, then V (the common layout: KS / IDG, verified). 2026-11-03: vanilla
    Skyrim hair atlases mix both layouts (the owner saw strands cut across on the back of a Skyrim hairstyle), and
    cards of either kind can share one shape, so the direction comes from the texture, not from the mesh."""
    import numpy as np
    a = np.asarray(alpha, np.float64) / 255.0
    sig = [a]
    if rgb is not None:
        sig.append((np.asarray(rgb, np.float64)[:, :, :3] @ np.array([0.2126, 0.7152, 0.0722])) / 255.0)
    h, w = a.shape
    gu = sum(np.abs(np.diff(x, axis=1, append=x[:, -1:])) for x in sig)    # change along U: strands run down
    gv = sum(np.abs(np.diff(x, axis=0, append=x[-1:, :])) for x in sig)    # change along V: strands run across
    nb_r, nb_c = (h + block - 1) // block, (w + block - 1) // block
    pad = lambda x: np.pad(x, ((0, nb_r * block - h), (0, nb_c * block - w)))     # noqa: E731
    eu = pad(gu).reshape(nb_r, block, nb_c, block).sum((1, 3))
    ev = pad(gv).reshape(nb_r, block, nb_c, block).sum((1, 3))
    lab = np.where(ev > ratio * eu + 1e-9, 1, np.where(eu > ratio * ev + 1e-9, -1, 0))   # 1: along U, -1: along V
    for _ in range(8):                                    # fill undecided squares from their neighbours
        if not (lab == 0).any():
            break
        acc = np.zeros_like(lab)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                acc += np.roll(np.roll(lab, dy, 0), dx, 1)
        lab = np.where(lab == 0, np.sign(acc), lab)
    across = np.repeat(np.repeat(lab > 0, block, 0), block, 1)[:h, :w]
    return across


def flatten_albedo(rgba, radius: int = 4, radius_u: int = 64, strength: float = 0.9, across=None) -> "np.ndarray":
    """The RGB of an (h, w, 4) uint8 texture with its painted light / dark bands evened out (each texel divided by
    the brightness of the visible texels in a window `radius` texels tall and `radius_u` wide, `strength` 0-1) and
    its strand detail kept. KS paints horizontal light / dark bands across its strands (Anna: ~200 texels apart,
    darker roots: Skyrim-era fake highlights) and shading (darker underlayers); each card samples the bands at its
    own height, so under Starfield's lit, tinted hair shader they draw as a brick / maze pattern and patches of
    another colour (2026-11-03, owner's looks-menu shots, still there with crisp strands and the cards apart). The
    window is wide across the strands (their own light / dark averages out) and short along them (the bands do
    not); the game's own hair albedo is even, its variation per strand. across (strand_orientation): where strands
    run along U the window is turned (tall and narrow)."""
    import numpy as np
    if across is not None and np.asarray(across).any():
        down = flatten_albedo(rgba, radius, radius_u, strength)
        side = np.ascontiguousarray(np.transpose(
            flatten_albedo(np.ascontiguousarray(np.transpose(np.asarray(rgba), (1, 0, 2))), radius, radius_u,
                           strength), (1, 0, 2)))
        return np.where(np.asarray(across)[:, :, None], side, down)
    px = np.asarray(rgba)
    rgb = px[:, :, :3].astype(np.float64)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    seen = (px[:, :, 3] >= 64).astype(np.float64) if px.shape[2] > 3 else np.ones(lum.shape)
    if seen.sum() < 1:
        return px[:, :, :3].copy()
    den = np.maximum(_box_blur(seen, radius, radius_u), 1e-6)
    out = rgb.copy()
    for ch in range(3):                                   # per channel: the bands differ in hue as well as light
        local = _box_blur(rgb[:, :, ch] * seen, radius, radius_u) / den
        mean = float((rgb[:, :, ch] * seen).sum() / seen.sum())
        gain = np.clip((mean / np.maximum(local, 1.0)) ** strength, 0.33, 3.0)
        out[:, :, ch] = rgb[:, :, ch] * gain
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def strand_maps(alpha, scale: int = 2, width: int = 2, wobble: float = 0.06, seed: int = 7, across=None):
    """(opacity, hair ID) for Starfield's hair shader from a soft Skyrim hair alpha: the alpha upscaled `scale` times,
    then cut into crisp strands running along V (KS's strands do, verified, as IDG's): each `width`-texel column is a
    strand with its own random threshold (wobbling slowly along it), solid where the soft alpha exceeds it, so the
    share of solid texels follows the alpha (its density) and every edge is a strand edge. The hair ID map is that
    strand's random value (the shader's per-strand variation; a flat ID made every strand alike). 2026-11-03: KS's
    soft alpha drew as blotchy patches under the hair shader, and ramped as plastic sheets (owner's looks-menu shots);
    the game's own hair opacity is thin crisp strands. across (strand_orientation, per source texel): there the
    strands are cut along U instead (rows), so they follow the texture's own strands."""
    import numpy as np
    if across is not None and np.asarray(across).any():
        op_d, id_d = strand_maps(alpha, scale, width, wobble, seed)
        op_s, id_s = strand_maps(np.ascontiguousarray(np.asarray(alpha).T), scale, width, wobble, seed + 1)
        m = np.repeat(np.repeat(np.asarray(across, bool), scale, 0), scale, 1)[:op_d.shape[0], :op_d.shape[1]]
        return np.where(m, op_s.T, op_d), np.where(m, id_s.T, id_d)
    a = np.asarray(alpha, np.float32) / 255.0
    if scale > 1:                                     # bilinear-ish: repeat, then a [1 2 1] smoothing both ways
        a = np.repeat(np.repeat(a, scale, axis=0), scale, axis=1)
        a = (np.roll(a, 1, 1) + 2 * a + np.roll(a, -1, 1)) / 4.0
        a = (np.vstack([a[:1], a[:-1]]) + 2 * a + np.vstack([a[1:], a[-1:]])) / 4.0
    h, w = a.shape
    rng = np.random.default_rng(seed)
    n = (w + width - 1) // width
    base = np.repeat(rng.random(n), width)[:w]
    phase = np.repeat(rng.random(n), width)[:w]
    period = np.repeat(rng.uniform(24.0, 64.0, n), width)[:w] * scale
    v = np.arange(h, dtype=np.float32)[:, None]
    thr = np.clip(base[None, :] + wobble * np.sin(2 * np.pi * (v / period[None, :] + phase[None, :])), 0.02, 0.98)
    opacity = np.where(a > thr, 255, 0).astype(np.uint8)
    hair_id = np.broadcast_to(np.rint(base[None, :] * 255).astype(np.uint8), (h, w)).copy()
    return opacity, hair_id


def ramp_alpha(alpha, lo: int, hi: int) -> "np.ndarray":
    """Alpha (uint8) stretched linearly so `lo` -> 0 and `hi` -> 255 (clipped): fewer half-transparent texels. The hair
    shader dithers partial opacity into a screen-space pattern that the game's anti-aliasing smooths over frames;
    KS's textures are made for Skyrim's alpha blending and are ~20 % half-transparent (alpha 40-199 on Anna), which
    drew as flickering checkered patches (2026-11-02, owner's in-game shots). (0, 255) leaves it as it is."""
    import numpy as np
    a = np.asarray(alpha, np.float64)
    hi = max(int(hi), int(lo) + 1)
    return np.clip(np.rint((a - lo) * 255.0 / (hi - lo)), 0, 255).astype(np.uint8)


def recolor(rgba, target) -> "np.ndarray":
    """The RGB of an (h, w, 4) uint8 texture scaled per channel so its visible texels (alpha >= 128; all when none
    are) average `target` (sRGB 0-255): brightness variation kept, the colour chosen. Skyrim tints hair by the actor's
    hair colour (HairTint shader); a Starfield wig is an armor item and shows the texture as it is (2026-11-02: the
    KS wigs, a pale grey ~(145, 128, 114), drew grey-white in game under the hair shader)."""
    import numpy as np
    px = np.asarray(rgba)
    rgb = px[:, :, :3].astype(np.float64)
    seen = px[:, :, 3] >= 128 if px.shape[2] > 3 else np.ones(px.shape[:2], bool)
    if not seen.any():
        seen = np.ones(px.shape[:2], bool)
    mean = np.maximum(rgb[seen].mean(axis=0), 1.0)
    return np.clip(np.rint(rgb * (np.asarray(target, np.float64)[:3] / mean)), 0, 255).astype(np.uint8)

def _plane_pair(dds: bytes, tmp: str, texconv_exe: str):
    """(R, G) uint8 planes of a DDS: native BC5, otherwise decoded through texconv."""
    h = textures.read_dds_header(dds)
    import numpy as np
    if h["dxgi"] == 84:                                   # BC5_SNORM: signed, mapped to the unorm convention used here
        r, g = textures.decode_bc5(dds[h["data_offset"]:], h["width"], h["height"], signed=True)
        to_u = lambda a: np.clip(np.round(a.astype(np.float32) / 127.0 * 127.5 + 127.5), 0, 255).astype(np.uint8)  # noqa: E731
        return to_u(r), to_u(g)
    if h["dxgi"] == 83 or h["fourcc"] in (b"BC5U", b"ATI2"):
        return textures.decode_bc5(dds[h["data_offset"]:], h["width"], h["height"])
    src = os.path.join(tmp, "dec_in.dds")
    open(src, "wb").write(dds)
    textures.texconv(texconv_exe, src, tmp, "R8G8B8A8_UNORM", ("-m", "1"))
    out = open(os.path.join(tmp, "dec_in.dds"), "rb").read()
    hh = textures.read_dds_header(out)
    px = np.frombuffer(out[hh["data_offset"]:hh["data_offset"] + hh["width"] * hh["height"] * 4], dtype=np.uint8)
    px = px.reshape(hh["height"], hh["width"], 4)
    return px[:, :, 0].copy(), px[:, :, 1].copy()


def _alpha_plane(dds: bytes, tmp: str, texconv_exe: str):
    """The alpha plane (uint8) of a DDS, decoded through texconv (top mip). BC4 / BC5 have none: 0."""
    import numpy as np
    h = textures.read_dds_header(dds)
    if h["dxgi"] in (80, 81, 83, 84) or h["fourcc"] in (b"BC5U", b"ATI2", b"BC4U", b"ATI1"):
        return np.zeros((4, 4), np.uint8)
    src = os.path.join(tmp, "alpha_in.dds")
    open(src, "wb").write(dds)
    textures.texconv(texconv_exe, src, tmp, "R8G8B8A8_UNORM", ("-m", "1"))
    out = open(src, "rb").read()
    hh = textures.read_dds_header(out)
    px = np.frombuffer(out[hh["data_offset"]:hh["data_offset"] + hh["width"] * hh["height"] * 4], dtype=np.uint8)
    return px.reshape(hh["height"], hh["width"], 4)[:, :, 3].copy()


class Converter:
    def __init__(self, src: Fo4Archives, staging: str, texconv_exe: str, content_resources: str,
                 collision_template: Optional[bytes] = None, prefix: str = "fo4port",
                 no_collision_pattern: str = r"^meshes[\\/](architecture|interiors|scol)[\\/]", rig_doors: bool = False,
                 door_physics_donor: Optional[bytes] = None, sf_mesh_template: Optional[bytes] = None,
                 max_texture=None):
        self.src, self.staging, self.texconv = src, staging, texconv_exe
        # max_texture: optional size cap per texture kind (textures.parse_texture_caps: '1024' or 'color=1024,...'); the
        # converted DDS loses its top mip levels until it fits (textures.cap_dds). Off by default: FO4Port keeps full
        # resolution. When set, texture_log records every texture's full and written size.
        self.texture_caps = textures.parse_texture_caps(max_texture)
        self.texture_log: Dict[str, dict] = {}
        # rig_doors: hinged doors become DOOR NIFs that open (needs door_physics_donor: without a keyframed leaf body the leaf
        # is pinned and blocks the doorway). Off by default because the donor comes from the Starfield install.
        self.rig_doors = rig_doors
        self.door_physics_donor = door_physics_donor
        # vanilla Starfield mesh-collision blob: FO4's own collision meshes are transplanted (meshcollision.transplant)
        self.sf_mesh_template = sf_mesh_template   # body of a vanilla door leaf (sfcollision.physics_blob_from_nif)
        self.template_mat = cm.read_template(content_resources)
        self.collision_template = collision_template
        self.prefix = prefix
        # one AABB box is wrong for architecture (a corridor piece would become a solid block), so skip it there for now
        self.no_collision = re.compile(no_collision_pattern, re.I) if no_collision_pattern else None
        self._materials: Dict[str, Optional[str]] = {}
        self.stats = {"assets": 0, "failed": 0, "materials_ok": 0, "materials_fallback": 0}
        self.material_errors: Dict[str, str] = {}
        self._blend_cache: Dict[str, bool] = {}
        self._glass_template = None
        self._decal_template = None
        self.content_resources = content_resources
        self.neutral = self._make_neutral_material()

    def _make_neutral_material(self) -> str:
        """Plain mid-grey, flat, fairly rough material used when a shape's own material cannot be converted
        (instead of the vanilla template's marble look)."""
        import numpy as np
        stem = "_neutral"
        tex_rel = f"textures/{self.prefix}/{stem}"
        out = {}
        with tempfile.TemporaryDirectory() as tmp:
            grey = np.full((16, 16), 128, np.uint8)
            rgba = np.stack([grey, grey, grey, np.full((16, 16), 255, np.uint8)], axis=-1)
            textures.write_dds_dx10(os.path.join(tmp, "c_in.dds"), 16, 16, textures.DXGI_R8G8B8A8_UNORM, rgba.tobytes(), 4)
            textures.texconv(self.texconv, os.path.join(tmp, "c_in.dds"), tmp, "BC1_UNORM_SRGB")
            textures.write_rg8_snorm(os.path.join(tmp, "n_in.dds"), np.full((16, 16), 128, np.uint8), np.full((16, 16), 128, np.uint8))
            textures.texconv(self.texconv, os.path.join(tmp, "n_in.dds"), tmp, "BC5_SNORM")
            textures.write_r8(os.path.join(tmp, "r_in.dds"), np.full((16, 16), 190, np.uint8))
            textures.texconv(self.texconv, os.path.join(tmp, "r_in.dds"), tmp, "BC4_UNORM")
            for kind, fn in (("color", "c_in.dds"), ("normal", "n_in.dds"), ("rough", "r_in.dds")):
                dst = os.path.join(self.staging, *f"{tex_rel}_{kind}.dds".split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(tmp, fn), dst)
                out[kind] = cm.game_path(f"{tex_rel}_{kind}.dds")
        mat = cm.build_mat(self.template_mat, "FO4Port_Neutral", out["color"], out["normal"], out["rough"])
        mat_rel = f"materials/{self.prefix}/{stem}.mat"
        p = os.path.join(self.staging, *mat_rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        publish_text(p, cm.dump_mat(mat))
        return mat_rel.replace("/", "\\")

    def _publish_texture(self, src_path: str, dst: str, kind: str):
        """Copy a converted texture into the staging folder; with a cap for its kind, without the top mip levels that
        exceed it (the full size is logged either way while caps are on)."""
        cap = self.texture_caps.get(kind, 0)
        if not self.texture_caps:
            publish(dst, src=src_path)
            return
        with open(src_path, "rb") as f:
            data = f.read()
        out, info = textures.cap_dds(data, cap)
        publish(dst, out)
        rel = os.path.relpath(dst, self.staging).replace("\\", "/").lower()
        self.texture_log[rel] = {"kind": kind, "cap": cap, **info}

    # -- materials ---------------------------------------------------------------------------
    def material(self, bgsm_path: str) -> Optional[str]:
        """Convert a .bgsm (once) and return its Starfield material path, or None to use the placeholder."""
        m = re.search(r"materials[\\/].*", bgsm_path, re.I)      # some NIFs store the developer's absolute build path
        bgsm_path = m.group(0) if m else bgsm_path
        key = bgsm_path.replace("/", "\\").lower()
        if key not in self._materials:
            try:
                self._materials[key] = self._convert_material(bgsm_path)
                self.stats["materials_ok"] += 1
            except Exception as e:                        # noqa: BLE001  (fallback by design; reason is recorded)
                self._materials[key] = None
                self.stats["materials_fallback"] += 1
                self.material_errors[bgsm_path] = f"{type(e).__name__}: {e}"
        return self._materials[key]

    def _convert_material(self, bgsm_path: str) -> str:
        raw = self.src.material(bgsm_path)
        if raw is None:
            raise FileNotFoundError("bgsm not in archives")
        b = cm.parse_bgsm(raw)
        if not (b.diffuse and b.normal):
            raise ValueError("material lacks diffuse/normal textures")
        rel = re.sub(r"^materials[\\/]", "", bgsm_path.replace("\\", "/"), flags=re.I)
        return self._convert_texture_set(os.path.splitext(rel)[0].lower(), b.diffuse, b.normal, b.smooth_spec,
                                         smoothness=b.smoothness, spec_mult=b.spec_mult,
                                         alpha_test=b.alpha_test, alpha_ref=b.alpha_ref)

    def decal_material(self, bgsm_path: str) -> Optional[str]:
        """Alpha-blended FO4 material -> Starfield decal material (or None: the shape is skipped, as before decals)."""
        m = re.search(r"materials[\\/].*", bgsm_path, re.I)
        bgsm_path = m.group(0) if m else bgsm_path
        key = "decal:" + bgsm_path.replace("/", "\\").lower()
        if key not in self._materials:
            try:
                raw = self.src.material(bgsm_path)
                if raw is None:
                    raise FileNotFoundError("bgsm not in archives")
                b = cm.parse_bgsm(raw)
                if not (b.diffuse and b.normal):
                    raise ValueError("material lacks diffuse/normal textures")
                rel = re.sub(r"^materials[\\/]", "", bgsm_path.replace("\\", "/"), flags=re.I)
                self._materials[key] = self._convert_texture_set("decals/" + os.path.splitext(rel)[0].lower(), b.diffuse,
                                                                 b.normal, b.smooth_spec, smoothness=b.smoothness,
                                                                 spec_mult=b.spec_mult, decal=True)
                self.stats["materials_ok"] += 1
            except Exception as e:                        # noqa: BLE001
                self._materials[key] = None
                self.stats["materials_fallback"] += 1
                self.material_errors[key] = f"{type(e).__name__}: {e}"
        return self._materials[key]

    def effect_decal_material(self, base: str, normal: str) -> Optional[str]:
        """FO4 effect-shader grime (wall stains, oil puddles: alpha-blended overlays drawn with BSEffectShaderProperty) ->
        Starfield decal material from the effect's base texture (its alpha is the opacity). None if it cannot convert."""
        ident = "|".join(x.replace("\\", "/").lower() for x in (base, normal))
        stem = ("fxdecals/" + os.path.splitext(re.sub(r"^textures[\\/]", "", base.replace("\\", "/"), flags=re.I))[0].lower()
                + "_" + hashlib.sha1(ident.encode()).hexdigest()[:8])
        key = "fxdecal:" + stem
        if key not in self._materials:
            try:
                self._materials[key] = self._convert_texture_set(stem, base, normal, "", decal=True)
                self.stats["materials_ok"] += 1
            except Exception as e:                        # noqa: BLE001
                self._materials[key] = None
                self.stats["materials_fallback"] += 1
                self.material_errors[key] = f"{type(e).__name__}: {e}"
        return self._materials[key]

    def texture_set_material(self, diffuse: str, normal: str, spec: str) -> Optional[str]:
        """Material for a shape that names its textures directly (BSShaderTextureSet, no .bgsm). Cached by diffuse path."""
        stem = "texsets/" + re.sub(r"^textures[\\/]", "", diffuse.replace("\\", "/"), flags=re.I).lower()
        ident = "|".join(x.replace("\\", "/").lower() for x in (diffuse, normal, spec))      # every input is part of identity
        stem = os.path.splitext(stem)[0] + "_" + hashlib.sha1(ident.encode()).hexdigest()[:8]
        key = "texset:" + stem
        if key not in self._materials:
            try:
                self._materials[key] = self._convert_texture_set(stem, diffuse, normal, spec)
                self.stats["materials_ok"] += 1
            except Exception as e:                        # noqa: BLE001
                self._materials[key] = None
                self.stats["materials_fallback"] += 1
                self.material_errors[key] = f"{type(e).__name__}: {e}"
        return self._materials[key]

    def _convert_texture_set(self, stem: str, diffuse: str, normal: str, spec: str,
                             smoothness: float = 1.0, spec_mult: float = 1.0,
                             alpha_test: bool = False, alpha_ref: int = 128, decal: bool = False,
                             template: Optional[dict] = None, extra_files: Optional[dict] = None,
                             color_alpha: Optional[int] = None, albedo_luminance: Optional[float] = None,
                             albedo_tint: Optional[tuple] = None, flat_normal_ok: bool = False,
                             hair: bool = False, albedo_target: Optional[tuple] = None,
                             opacity_ramp: Optional[tuple] = None, strands: bool = False,
                             transpose: bool = False, orient: bool = False, look: Optional[str] = None,
                             coverage: float = 1.0, region=None, cutout: Optional[int] = None,
                             vanilla_maps: bool = False, skyrim_specular: Optional[dict] = None) -> str:
        """FO4 diffuse / normal / smooth-spec textures -> Starfield colour / normal / rough DDS + a .mat. Spec is optional.
        skyrim_specular: a Skyrim shape's specular (skyrimnif.specular): the roughness comes from it and the normal
        map's alpha (textures.roughness_from_specular_mask) instead of the uniform 'fairly rough' value.
        decal: alpha-blended overlay; the diffuse alpha always becomes the opacity map and the .mat is cloned from the
        vanilla decal template (cm.DECAL_TEMPLATE_MAT) so it blends over the surface behind it."""
        import numpy as np
        tex_rel = f"textures/{self.prefix}/{stem}"
        d, n = self.src.texture(diffuse), (self.src.texture(normal) if normal else None)
        s = self.src.texture(spec) if spec else None
        if d is None or (n is None and not decal and template is None and not flat_normal_ok):   # decals / ground
            # / grass may lack a normal: flat
            raise FileNotFoundError("diffuse or normal texture missing from archives")
        out = {}
        with tempfile.TemporaryDirectory() as tmp:
            open(os.path.join(tmp, "d.dds"), "wb").write(d)
            opacity = None
            if alpha_test or decal:                        # cutout / blend: the diffuse alpha becomes a BC4 opacity map
                open(os.path.join(tmp, "a.dds"), "wb").write(d)
                textures.texconv(self.texconv, os.path.join(tmp, "a.dds"), tmp, "R8G8B8A8_UNORM", ("-m", "1"))
                raw_a = open(os.path.join(tmp, "a.dds"), "rb").read()
                ha = textures.read_dds_header(raw_a)
                px = np.frombuffer(raw_a[ha["data_offset"]:ha["data_offset"] + ha["width"] * ha["height"] * 4], np.uint8)
                rgba_a = px.reshape(ha["height"], ha["width"], 4)
                alpha = rgba_a[:, :, 3].copy()
                if transpose:                              # strands across the texture: turned to run down it
                    alpha = np.ascontiguousarray(alpha.T)
                    rgba_a = np.ascontiguousarray(rgba_a.transpose(1, 0, 2))
                hair_id = None
                region_rep = None
                if region is not None and len(region):     # the part of the texture this shape uses: its own level
                    alpha, region_rep = normalize_region_alpha(alpha, region)
                if cutout is not None:                     # Skyrim alpha-tested this: solid where it drew
                    alpha = cutout_alpha(alpha, cutout)
                if coverage > 1.0:                         # Skyrim blended this: denser, 1 - (1 - a) ** coverage
                    alpha = np.rint(255.0 * (1.0 - (1.0 - alpha.astype(np.float64) / 255.0) ** coverage)
                                    ).astype(np.uint8)
                if strands:                                # crisp strands at KS's density (strand_maps)
                    across = strand_orientation(alpha, rgba_a) if orient else None
                    if across is not None:
                        self.hair_orientation[stem] = across
                    before = alpha
                    if look != "soft":                     # 'soft': the soft alpha kept (the shader dithers it)
                        alpha, hair_id = strand_maps(alpha, across=across)
                    if orient:                             # report: how much of it is hair, before / after the cut
                        self.hair_coverage[stem] = {
                            "alpha_mean": round(float(before.mean()) / 255.0, 3),
                            "over_threshold": round(float((before >= alpha_ref).mean()), 3),
                            "after_cut": round(float((alpha >= 128).mean()), 3)}
                        if region_rep is not None:
                            region_rep["after_cut"] = round(float(
                                (sample_texels(alpha, region, scale=alpha.shape[0] / before.shape[0]) >= 128).mean()),
                                3)
                            self.hair_coverage[stem]["region"] = region_rep
                elif opacity_ramp is not None:
                    alpha = ramp_alpha(alpha, *opacity_ramp)
                if look == "solid":                        # diagnostic: nothing seen through the hair
                    alpha = np.full_like(alpha, 255)
                ao = None
                if vanilla_maps and hair_id is not None:   # the ranges of Starfield's own hair maps (hair_probe)
                    ao, hair_id = vanilla_strand_maps(hair_id)
                if decal or alpha.min() < 250 or look == "solid":   # only if the texture really has a cutout
                    if getattr(self, "coverage_mips", False) and not decal:   # grass (2026-11-24): keep coverage
                        textures.write_bc4_coverage_mips(self.texconv, alpha, int(alpha_ref or 128),
                                                         os.path.join(tmp, "o_in.dds"), tmp)
                    else:
                        textures.write_r8(os.path.join(tmp, "o_in.dds"), alpha)
                        textures.texconv(self.texconv, os.path.join(tmp, "o_in.dds"), tmp, "BC4_UNORM")
                    opacity = "o_in.dds"
                if hair_id is not None:
                    textures.write_r8(os.path.join(tmp, "id_in.dds"), hair_id)
                    textures.texconv(self.texconv, os.path.join(tmp, "id_in.dds"), tmp, "BC4_UNORM")
                if ao is not None:
                    textures.write_r8(os.path.join(tmp, "ao_in.dds"), ao)
                    textures.texconv(self.texconv, os.path.join(tmp, "ao_in.dds"), tmp, "BC4_UNORM")
            if color_alpha is None:
                # BC1 below keeps 1-bit alpha: texconv turns every texel under alpha 0.5 into transparent BLACK.
                # Skyrim / FO4 diffuse alpha is often a specular mask, not opacity (cutouts use the opacity map
                # above), so those texels drew black: Skyrim's FieldGrass02 on the riverbank ledges showed only its
                # bright flowers on a near-black sheet (owner's Riverwood tests). Opaque colour it is.
                color_alpha = 255
            if (color_alpha is not None or albedo_luminance is not None or albedo_tint is not None
                    or albedo_target is not None or strands):                                                  # rewrite colour
                textures.texconv(self.texconv, os.path.join(tmp, "d.dds"), tmp, "R8G8B8A8_UNORM", ("-m", "1"))
                raw_d = open(os.path.join(tmp, "d.dds"), "rb").read()
                hd = textures.read_dds_header(raw_d)
                pd = np.frombuffer(raw_d[hd["data_offset"]:hd["data_offset"] + hd["width"] * hd["height"] * 4],
                                   np.uint8).reshape(hd["height"], hd["width"], 4).copy()
                if transpose:
                    pd = np.ascontiguousarray(pd.transpose(1, 0, 2))
                if albedo_tint is not None:                 # Skyrim's vertex colour, multiplied in sRGB like Skyrim
                    pd[:, :, :3] = np.clip(np.rint(pd[:, :, :3] * np.array(albedo_tint, np.float32)), 0, 255)
                if strands:                                 # even it out: the hair shader / tint add the light
                    turned = self.hair_orientation.get(stem) if orient else None
                    if turned is not None and turned.shape != pd.shape[:2]:
                        turned = None
                    pd[:, :, :3] = flatten_albedo(pd, across=turned)
                if look == "flat":                          # diagnostic: one colour (the visible texels' mean)
                    seen = pd[:, :, 3] >= 128 if (pd[:, :, 3] >= 128).any() else np.ones(pd.shape[:2], bool)
                    pd[:, :, :3] = np.rint(pd[:, :, :3][seen].astype(np.float64).mean(0)).astype(np.uint8)
                if albedo_target is None and vanilla_maps and albedo_tint is None:   # Starfield's own hair albedo
                    pd[:, :, :3] = vanilla_albedo(pd)
                if albedo_target is not None:               # recoloured so the visible texels average this sRGB
                    pd[:, :, :3] = recolor(pd, albedo_target)
                if albedo_luminance is not None:
                    pd[:, :, :3] = textures.scale_albedo(pd[:, :, :3], albedo_luminance)
                if color_alpha is not None:
                    pd[:, :, 3] = color_alpha
                textures.write_dds_dx10(os.path.join(tmp, "d.dds"), pd.shape[1], pd.shape[0],
                                        textures.DXGI_R8G8B8A8_UNORM, pd.tobytes(), 4)
            # BC1 cannot keep a colour under alpha 0 (punch-through black): an explicit alpha needs BC3
            fmt = "BC3_UNORM_SRGB" if color_alpha is not None and color_alpha < 255 else "BC1_UNORM_SRGB"
            textures.texconv(self.texconv, os.path.join(tmp, "d.dds"), tmp, fmt, ("-srgbi",))
            if n is not None:
                nr, ng = _plane_pair(n, tmp, self.texconv)
            else:                                          # flat: x = y = 0 in signed form
                nr = np.zeros((4, 4), dtype=np.int8)
                ng = np.zeros((4, 4), dtype=np.int8)
            textures.write_rg8_snorm(os.path.join(tmp, "n_in.dds"), nr, ng)
            textures.texconv(self.texconv, os.path.join(tmp, "n_in.dds"), tmp, "BC5_SNORM")
            if skyrim_specular is not None:                # Skyrim: specular flag, glossiness, mask in the normal alpha
                mask = (_alpha_plane(n, tmp, self.texconv) if (n is not None and skyrim_specular["on"])
                        else np.zeros((4, 4), np.uint8))
                rough = textures.roughness_from_specular_mask(textures.mean_pool(mask, 4),
                                                              skyrim_specular["glossiness"],
                                                              skyrim_specular["strength"])
            elif s is not None:
                _sr, sg = _plane_pair(s, tmp, self.texconv)
                rough = textures.roughness_from_smoothness(sg, smoothness, spec_mult)
            else:                                          # no spec map: uniformly fairly rough
                rough = np.full((max(4, nr.shape[0] // 4), max(4, nr.shape[1] // 4)), 190, dtype=np.uint8)
            textures.write_r8(os.path.join(tmp, "r_in.dds"), rough)
            textures.texconv(self.texconv, os.path.join(tmp, "r_in.dds"), tmp, "BC4_UNORM")
            kinds = [("color", "d.dds"), ("normal", "n_in.dds"), ("rough", "r_in.dds")] + ([("opacity", opacity)] if opacity else [])
            if hair and (alpha_test or decal) and hair_id is not None:
                kinds.append(("hairid", "id_in.dds"))
            if hair and (alpha_test or decal) and ao is not None:
                kinds.append(("ao", "ao_in.dds"))
            for kind, fn in kinds:
                dst = os.path.join(self.staging, *f"{tex_rel}_{kind}.dds".split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                self._publish_texture(os.path.join(tmp, fn), dst, kind)
                out[kind] = cm.game_path(f"{tex_rel}_{kind}.dds")
        if hair:                                           # Starfield's hair shader (cm.build_hair_mat)
            if not out.get("opacity"):
                raise ValueError(f"hair texture {diffuse}: no alpha to make an opacity map from")
            maps = dict(self._hair_fillers())
            if out.get("hairid"):
                maps["HairID"] = out["hairid"]
            if out.get("ao"):
                maps["AmbientOcclusion"] = out["ao"]
            mat = cm.build_hair_mat("S2SHair_" + re.sub(r"[^a-z0-9]+", "_", stem),
                                    dict(Albedo=out["color"], Opacity=out["opacity"], **maps),
                                    getattr(self, "hair_settings", None))
        elif template is not None:                         # any single-layer vanilla material (terrain ground, ...)
            mat = cm.build_from_template(template, "FO4Port_" + re.sub(r"[^a-z0-9]+", "_", stem),
                                         dict({"Albedo": out["color"], "Normal": out["normal"], "Roughness": out["rough"]},
                                              **(extra_files or {})))
        elif decal:
            if self._decal_template is None:
                self._decal_template = cm.read_template_path(self.content_resources, cm.DECAL_TEMPLATE_MAT)
            mat = cm.build_from_template(self._decal_template, "FO4Port_" + re.sub(r"[^a-z0-9]+", "_", stem),
                                         {"Albedo": out["color"], "Normal": out["normal"], "Roughness": out["rough"],
                                          "Opacity": out["opacity"]})
        else:
            mat = cm.build_mat(self.template_mat, "FO4Port_" + re.sub(r"[^a-z0-9]+", "_", stem), out["color"], out["normal"],
                               out["rough"], opacity=out.get("opacity"), alpha_threshold=alpha_ref / 255.0)
        mat_rel = f"materials/{self.prefix}/{stem}.mat"
        p = os.path.join(self.staging, *mat_rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        publish_text(p, cm.dump_mat(mat))
        return mat_rel.replace("/", "\\")

    @property
    def hair_coverage(self) -> dict:
        """stem -> opacity before / after the strand cut of each hair texture converted with orient=True."""
        if "_hair_coverage" not in self.__dict__:
            self._hair_coverage = {}
        return self._hair_coverage

    @property
    def hair_orientation(self) -> dict:
        """stem -> strand_orientation map of each hair texture converted with orient=True (True: strands along U)."""
        if "_hair_orientation" not in self.__dict__:
            self._hair_orientation = {}
        return self._hair_orientation

    def _hair_fillers(self) -> dict:
        """Flat maps for the hair shader's slots a Skyrim hair has no texture for, written once: ambient occlusion
        white (none), depth offset and hair ID mid grey (no per-strand variation)."""
        if getattr(self, "_hair_fill", None) is None:
            import numpy as np
            out = {}
            with tempfile.TemporaryDirectory() as tmp:
                for kind, value in (("AmbientOcclusion", 255), ("DepthOffset", 128), ("HairID", 128)):
                    src = os.path.join(tmp, f"{kind}_in.dds")
                    textures.write_r8(src, np.full((16, 16), value, np.uint8))
                    textures.texconv(self.texconv, src, tmp, "BC4_UNORM")
                    rel = f"textures/{self.prefix}/_hair_{kind.lower()}.dds"
                    dst = os.path.join(self.staging, *rel.split("/"))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst)
                    out[kind] = cm.game_path(rel)
            self._hair_fill = out
        return self._hair_fill

    def glass_material(self, base: str, normal: str) -> Optional[str]:
        key = "glass:" + "|".join(x.replace("/", "\\").lower() for x in (base, normal))
        if key not in self._materials:
            try:
                self._materials[key] = self._convert_glass(base, normal)
                self.stats["materials_ok"] += 1
            except Exception as e:                        # noqa: BLE001
                self._materials[key] = None
                self.stats["materials_fallback"] += 1
                self.material_errors[key] = f"{type(e).__name__}: {e}"
        return self._materials[key]

    def _convert_glass(self, base: str, normal: str) -> str:
        import numpy as np
        d = self.src.texture(base) if base else None
        n = self.src.texture(normal) if normal else None
        if d is None:
            raise FileNotFoundError("glass base texture missing")
        rel = re.sub(r"^textures[\\/]", "", base.replace("\\", "/"), flags=re.I)
        stem = ("glass/" + os.path.splitext(rel)[0].lower() + "_"
                + hashlib.sha1((base + "|" + normal).lower().encode()).hexdigest()[:8])
        tex_rel = f"textures/{self.prefix}/{stem}"
        out = {}
        with tempfile.TemporaryDirectory() as tmp:
            if d is not None:
                open(os.path.join(tmp, "d.dds"), "wb").write(d)
                textures.texconv(self.texconv, os.path.join(tmp, "d.dds"), tmp, "BC1_UNORM_SRGB", ("-srgbi",))
                out["Albedo"] = "d.dds"
            if n is not None:
                nr, ng = _plane_pair(n, tmp, self.texconv)
                textures.write_rg8_snorm(os.path.join(tmp, "n_in.dds"), nr, ng)
                textures.texconv(self.texconv, os.path.join(tmp, "n_in.dds"), tmp, "BC5_SNORM")
                out["Normal"] = "n_in.dds"
            textures.write_r8(os.path.join(tmp, "r_in.dds"), np.full((16, 16), 25, np.uint8))   # glass: very smooth
            textures.texconv(self.texconv, os.path.join(tmp, "r_in.dds"), tmp, "BC4_UNORM")
            out["Roughness"] = "r_in.dds"
            files = {}
            for slot, fn in out.items():
                kind = {"Albedo": "color", "Normal": "normal", "Roughness": "rough"}[slot]
                dst = os.path.join(self.staging, *f"{tex_rel}_{kind}.dds".split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                self._publish_texture(os.path.join(tmp, fn), dst, kind)
                files[slot] = cm.game_path(f"{tex_rel}_{kind}.dds")
        if self._glass_template is None:
            self._glass_template = cm.read_template_path(self.content_resources, cm.GLASS_TEMPLATE_MAT)
        mat = cm.build_from_template(self._glass_template, "FO4Port_" + re.sub(r"[^a-z0-9]+", "_", stem), files,
                                     opacity_value=0.15)
        mat_rel = f"materials/{self.prefix}/{stem}.mat"
        p = os.path.join(self.staging, *mat_rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        publish_text(p, cm.dump_mat(mat))
        return mat_rel.replace("/", "\\")

    def _is_blended(self, bgsm_path: str) -> bool:
        m = re.search(r"materials[\\/].*", bgsm_path, re.I)
        key = (m.group(0) if m else bgsm_path).replace("/", "\\").lower()
        if key not in self._blend_cache:
            raw = self.src.material(key)
            try:
                self._blend_cache[key] = bool(raw) and cm.parse_bgsm(raw).alpha_blend
            except Exception:                         # noqa: BLE001
                self._blend_cache[key] = False
        return self._blend_cache[key]

    # -- meshes -------------------------------------------------------------------------------
    def _shape_material(self, src, s) -> Optional[str]:
        """Starfield material path for one FO4 shape; None = skip the shape (effect shaders: glass, glow, frost)."""
        if s.shader_ref < 0:
            return self.neutral
        kind = src.type_of(s.shader_ref)
        if kind == "BSEffectShaderProperty":
            idx, = struct.unpack_from("<i", src.blocks[s.shader_ref], 4)
            name = src.strings[idx].decode("latin-1") if 0 <= idx < len(src.strings) else ""
            if name.lower().endswith(".bgem"):
                raw = self.src.material(name) or b""
                try:
                    base, normal = cm.parse_bgem_textures(raw)
                except ValueError:
                    base, normal = "", ""
                cubemap = b"cubemap" in raw.lower()
            else:                                       # textures stored inline in the effect block
                dds = [x.decode("latin-1") for x in re.findall(rb"[\w\\/ .-]+\.dds", src.blocks[s.shader_ref])]
                base = dds[0] if dds else ""
                normal = next((x for x in dds if x.lower().endswith("_n.dds")), "")
                cubemap = any("cubemap" in x.lower() for x in dds)
            # glass: named glass/window, or an environment-mapped effect with its own normal map (beakers, test tubes,
            # bottles: FO4's usual glass setup); never textures from the effects folder (glow, smoke, dust)
            glassy = re.search(r"glass|window", base, re.I) or (cubemap and normal)
            if glassy and not re.search(r"[\\/]effects[\\/]", base, re.I):
                return self.glass_material(base, normal)   # windows, cryo-pod glass: vanilla glass shader model
            if base and re.search(r"stain|streak|grime|leak|blood|decal", base, re.I) \
                    and not re.search(r"[\\/]effects[\\/]", base, re.I):
                return self.effect_decal_material(base, normal)   # alpha-blended grime: decal; None = skip as before
            return None                                 # other effects (glow, frost, dust, smoke, signs): skipped
        if kind != "BSLightingShaderProperty":
            return self.neutral
        blk = src.blocks[s.shader_ref]
        idx, = struct.unpack_from("<i", blk, 4)
        name = src.strings[idx] if 0 <= idx < len(src.strings) else b""
        if name.lower().endswith(b".bgsm"):
            if self._is_blended(name.decode("latin-1")):
                return self.decal_material(name.decode("latin-1"))   # overlay shells (cracks, grime): decal; None = skip
            return self.material(name.decode("latin-1")) or self.neutral
        # no material file: shader type, name, extra data list, controller, flags1, flags2, UV offset, UV scale, texture set
        n_extra, = struct.unpack_from("<I", blk, 8)
        ts_ref, = struct.unpack_from("<i", blk, 12 + 4 * n_extra + 4 + 8 + 16)
        if not (0 <= ts_ref < len(src.blocks)) or src.type_of(ts_ref) != "BSShaderTextureSet":
            return self.neutral
        tb = src.blocks[ts_ref]
        count, = struct.unpack_from("<I", tb, 0)
        paths, p = [], 4
        for _ in range(count):
            ln, = struct.unpack_from("<I", tb, p)
            paths.append(tb[p + 4:p + 4 + ln].decode("latin-1"))
            p += 4 + ln
        diffuse = paths[0] if paths else ""
        normal = paths[1] if len(paths) > 1 else ""
        spec = paths[7] if len(paths) > 7 else ""
        if not (diffuse and normal):
            return self.neutral
        return self.texture_set_material(diffuse, normal, spec) or self.neutral

    def convert_nif(self, nif_name: str) -> dict:
        res = {"nif": nif_name, "ok": False}
        try:
            raw = self.src.mesh(nif_name)
            src = nif.parse(raw)
            # skinned props (lockers, cabinets, desks: skinned only so drawers/doors can animate) are taken in bind pose
            shapes = [s for s in nif.fo4_trishapes(src) if s.positions and s.triangles]
            if not shapes:
                raise ValueError("no static BSTriShape geometry")
            mats: List[Optional[str]] = []
            for s in shapes:
                mats.append(self._shape_material(src, s))
            if all(m is None for m in mats):
                raise ValueError("only effect-shader shapes (glass/glow), skipped")
            rel = re.sub(r"^meshes[\\/]", "", nif_name.replace("\\", "/"), flags=re.I)
            out_name = f"{self.prefix}/{os.path.splitext(rel)[0].lower()}"
            arch = bool(self.no_collision and self.no_collision.search(nif_name))
            mode = "surfaces" if arch else "box"        # architecture: thin boxes behind flat surfaces; props: one AABB
            # Vegetation, mounds and door-named models (wall plugs around doorways, vault hall pieces, signs) keep FO4's
            # own collision but never get a guessed box: a box around a tree or a doorway is an invisible wall. (These
            # used to get no collision at all, so walls beside doors and grass mounds could be walked through.)
            no_guess = bool(re.search(r"[\\/]landscape[\\/](trees|plants|grass)|roots|cobweb|vines|hanging"
                                      r"|[\\/]doors?[\\/]|door[^\\/]*\.nif$", nif_name, re.I))
            load_door = bool(LOAD_DOOR_RE.search(nif_name))
            if load_door:
                res["load_door"] = "teleport not ported: door stays shut"
            # A door leaf that animates in FO4 ("Open" sequence) but is not rigged here (sliding / vault / elevator doors,
            # or rigging failed) cannot open: keep it passable rather than a closed wall, and say so.
            seq_names = [struct.unpack_from("<i", src.blocks[i], 0)[0] for i in range(len(src.blocks))
                         if src.type_of(i) == "NiControllerSequence"]
            animated = any(0 <= s < len(src.strings) and src.strings[s] == b"Open" for s in seq_names)
            use_box = self.collision_template is not None
            coll_report = {}
            files = None
            if self.rig_doors and self.door_physics_donor is not None and DOOR_RE.search(nif_name) and not NOT_HINGED_RE.search(nif_name) and not load_door and nif.door_hinge(src):
                try:                                     # hinged door: rigged like the vanilla template door so it opens
                    files, offset, bounds = convert_static.convert_door(raw, out_name, mats,
                                                                collision_template=self.collision_template,
                                                                leaf_physics_donor=self.door_physics_donor)
                    t = sfnif.DOOR_TEMPLATE
                    res["door"] = {"origin_offset": [round(x, 5) for x in offset], "anim_graph": t["anim_graph"],
                                   "bounds": [[round(x, 4) for x in b] for b in bounds],
                                   "skeleton": t["skeleton"], "animations": t["animations"]}
                except Exception as e:                   # noqa: BLE001  (falls back to a static door)
                    res["door_error"] = f"{type(e).__name__}: {e}"
            if files is None:
                if animated and not load_door and DOOR_RE.search(nif_name):
                    use_box = False
                    res["door_not_opening"] = "open animation not ported: passable"
                files = convert_static.convert_static(raw, out_name, material_paths=mats, collision_mode=mode,
                                                      include_skinned=True, report=coll_report,
                                                      sf_mesh_template=self.sf_mesh_template if use_box else None,
                                                      collision_template=self.collision_template if use_box else None,
                                                      allow_guess=not no_guess)
                if "door_not_opening" in res:
                    coll_report["source"] = "passable-door"   # deliberately none (see above), not a failed conversion
            for relp, data in files.items():
                p = os.path.join(self.staging, *relp.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(data)
            res.update(ok=True, out_name=out_name, shapes=len(shapes), materials=mats, collision=mode if use_box else None, collision_report=coll_report,
                       skipped_effect_shapes=sum(1 for m in mats if m is None),
                       fallback_materials=sum(1 for m in mats if m == self.neutral))
            self.stats["assets"] += 1
        except Exception as e:                           # noqa: BLE001  (recorded per asset, batch continues)
            res["reason"] = f"{type(e).__name__}: {e}"
            self.stats["failed"] += 1
        return res
