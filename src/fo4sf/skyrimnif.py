"""Skyrim (Special Edition, NIF 20.2.0.7 / BS 100; Skyrim LE BS 83 for collision) mesh reading for the converter:
render geometry, shader textures, alpha testing, and Skyrim's own Havok collision decoded to triangles.

Geometry (returned as nif.Fo4Shape so the existing converter code can take it):
* BSTriShape (BS 100): NiAVObject fields as FO4, then bounding sphere, skin, shader, alpha refs,
  u64 vertex descriptor, u16 triangle count (u32 only from BS 130), u16 vertex count, u32 data size. Vertex attribute
  offsets come from the descriptor's nibbles (x 4 bytes); positions are always full floats in BS 100 (BSVertexDataSSE).
* NiTriShape / NiTriStrips + their data blocks (older-style meshes, common in mods): parsed with and without the
  optional "Material CRC" field, keeping the variant that consumes the block exactly.
* BSLODTriShape: Skyrim's is an NiTriShape (NiTriBasedGeom: data block, skin, materials, shader, alpha) plus LOD0 /
  LOD1 / LOD2 triangle counts (nif.xml; vanilla tree stumps, logs and flora use it). Verified on the owner's files: an
  earlier reading as a BSTriShape failed on 16 of 3,000 vanilla meshes (2026-10-15 first run).
Shapes carry WORLD transforms (nif.world_transforms: every NiNode ancestor composed), as nif.fo4_trishapes does.

Collision (`collision_triangles`): bhkCollisionObject -> bhkRigidBody[T] -> shape tree. Supported shapes:
bhkMoppBvTreeShape, bhkCompressedMeshShape (+ data: chunks with strips / lists and big triangles), bhkPackedNiTriStrips-
Shape (+ hkPackedNiTriStripsData), bhkBoxShape, bhkSphereShape, bhkCapsuleShape, bhkConvexVerticesShape, bhkList-
Shape, bhkConvexListShape, bhkTransformShape, bhkConvexTransformShape. The rigid body's own transform applies (plain
and T bodies), then Skyrim's havok scale (69.99124 game units per havok unit), then the target node's world transform. Anything else is reported
by name, never guessed.

Field layouts follow niftools' nif.xml for Skyrim / Skyrim SE. They are checked here against synthetic files only; the
per-model sanity report (collision bounds against render bounds) is the check on real data.
"""
import math
import re
import struct
from typing import List, Optional, Tuple

from . import nif as nifmod

HAVOK_SCALE = 69.99124             # Skyrim game units per havok unit (tes4skyrim measured 69.9913 in SkyrimSE.exe)
CMS_STEP = 0.001                   # compressed-mesh chunk vertices: u16 offsets in 1/1000 havok-unit steps
BS_SSE = 100
TRI_TYPES = ("BSTriShape", "BSMeshLODTriShape")                 # BSTriShape layout (vertex buffer in the block)
NITRI_TYPES = ("NiTriShape", "NiTriStrips", "BSLODTriShape")    # NiTriBasedGeom layout (separate data block)
VF_VERTEX, VF_UV, VF_NORMAL, VF_TANGENT, VF_COLOR, VF_SKIN = 0x1, 0x2, 0x8, 0x10, 0x20, 0x40


def _av_size(blk: bytes) -> int:
    """Bytes of the NiAVObject part (name, extra data, controller, flags, transform, collision ref): BS 83/100/130."""
    _, nextra = struct.unpack_from("<iI", blk, 0)
    return 8 + 4 * nextra + 4 + 4 + 52 + 4


def _name(n, blk):
    idx, = struct.unpack_from("<i", blk, 0)
    return n.strings[idx] if 0 <= idx < len(n.strings) else b""


# ------------------------------------------------------------------------------------------------- editor markers
# 2026-11-16 (owner, Riverwood's forge / anvil in game: big untextured grey shapes, "a white outline of certain things
# around the smithing object"): Skyrim's furniture marker models (BlacksmithForgeMarker.nif, SmelterMarker.nif,
# HammerTableMarker.nif ...) carry editor-only helper geometry, untextured, that Skyrim does not draw in game (supported
# hypothesis); they may hold real geometry too (the forge pit and anvil are in BlacksmithForgeMarker.nif: dropping the
# whole model removed them, owner 2026-11-16 11:36). Nodes / shapes named EditorMarker are Skyrim's general editor-only
# geometry (BSXFlags bit 5).
MARKER_MODEL_RE = re.compile(r"marker[^\\/]*\.nif$", re.I)


def editor_marker_blocks(n: nifmod.NifFile) -> set:
    """Block indices of geometry Skyrim does not draw in game: blocks named EditorMarker* and everything under an
    NiNode named EditorMarker*."""
    parent = {}
    for i in range(len(n.blocks)):
        if n.type_of(i).endswith("Node"):
            try:
                for c in nifmod.node_children(n, i):
                    parent.setdefault(c, i)
            except struct.error:
                pass
    out = set()
    for i in range(len(n.blocks)):
        j, seen = i, set()
        while j is not None and j not in seen:
            seen.add(j)
            blk = n.blocks[j]
            nm = _name(n, blk) if len(blk) >= 4 else b""
            if isinstance(nm, bytes) and nm.lower().startswith(b"editormarker"):
                out.add(i)
                break
            j = parent.get(j)
    return out


APP_CULLED = 0x1          # NiAVObject flags bit 0: hidden in game


def hidden_blocks(n: nifmod.NifFile) -> set:
    """Block indices Skyrim does not draw because they or a node above them carry the NiAVObject hidden flag (bit 0).
    2026-11-18 (owner: Riverwood's mill wheel axle drawn plain white): lumbermill01waterwheel01.nif's particle emitter
    meshes (WheelEmitGeo01:0, WheelEmitGeoOld01:0) and its axle cylinder Ragdoll_Object02:0 have flags 0xF (hidden);
    the converter drew them untextured."""
    parent, flagged = {}, set()
    for i in range(len(n.blocks)):
        t = n.type_of(i)
        if not (t.endswith("Node") or t in TRI_TYPES or t in NITRI_TYPES):
            continue
        blk = n.blocks[i]
        try:
            _nm, nextra = struct.unpack_from("<iI", blk, 0)
            flags, = struct.unpack_from("<I", blk, 8 + 4 * nextra + 4)
        except struct.error:
            continue
        if flags & APP_CULLED:
            flagged.add(i)
        if t.endswith("Node"):
            try:
                for c in nifmod.node_children(n, i):
                    parent.setdefault(c, i)
            except struct.error:
                pass
    out = set()
    for i in range(len(n.blocks)):
        j, seen = i, set()
        while j is not None and j not in seen:
            seen.add(j)
            if j in flagged:
                out.add(i)
                break
            j = parent.get(j)
    return out


def editor_only(n, shape, marker_model: bool, hidden: set, culled: frozenset = frozenset()) -> Optional[str]:
    """Why a shape is editor-only geometry (None: drawn): "EditorMarker" (in editor_marker_blocks), "hidden" (in
    hidden_blocks: the hidden flag on it or above it) or, in a *Marker.nif model, "untextured" (a lighting shader with
    no diffuse, or no shader). Effect shaders are left to the flame code."""
    if shape.block in hidden:
        return "EditorMarker"
    if shape.block in culled:
        return "hidden"
    if not marker_model:
        return None
    if shape.shader_ref < 0 or shape.shader_ref >= len(n.blocks):
        return "untextured"
    if n.type_of(shape.shader_ref) == "BSEffectShaderProperty":
        return None
    try:
        paths = texture_set(n, shape.shader_ref)
    except Exception:                                               # noqa: BLE001
        return None
    return None if paths and paths[0] else "untextured"


# ------------------------------------------------------------------------------------------------- render geometry
def _bstrishape(n, i, blk, world):
    p = _av_size(blk) + 16
    skin, shader, alpha = struct.unpack_from("<iii", blk, p); p += 12
    desc, = struct.unpack_from("<Q", blk, p); p += 8
    if n.bs_version >= 130:
        ntri, nvert, dsize = struct.unpack_from("<IHI", blk, p); p += 10
    else:
        ntri, nvert, dsize = struct.unpack_from("<HHI", blk, p); p += 8
    if dsize == 0 or nvert == 0:
        return None
    vsize = (desc & 0xF) * 4
    attrs = (desc >> 44) & 0xFFF
    if dsize != vsize * nvert + ntri * 6:
        raise nifmod.NifError(f"block {i}: data size {dsize} != {vsize}*{nvert}+{ntri}*6")
    o_uv, o_n, o_t, o_c = (((desc >> s) & 0xF) * 4 for s in (8, 16, 20, 24))
    full = n.bs_version < 130 or attrs & 0x400       # BS 100 always stores float positions
    pos, uv, nor, tan, col = [], [], [], [], []
    unb = lambda b: tuple(c / 255.0 * 2.0 - 1.0 for c in b[:3])   # noqa: E731
    for v in range(nvert):
        q = p + v * vsize
        if attrs & VF_VERTEX:
            pos.append(struct.unpack_from("<3f", blk, q) if full else tuple(struct.unpack_from("<3e", blk, q)))
        if attrs & VF_UV:
            uv.append(tuple(struct.unpack_from("<2e", blk, q + o_uv)))
        if attrs & VF_NORMAL:
            nor.append(unb(blk[q + o_n:q + o_n + 4]))
            if attrs & VF_TANGENT:
                tan.append(unb(blk[q + o_t:q + o_t + 4]))
        if attrs & VF_COLOR:
            col.append(tuple(blk[q + o_c:q + o_c + 4]))
    p += vsize * nvert
    tris = list(struct.iter_unpack("<HHH", blk[p:p + ntri * 6]))
    if n.type_of(i) == "BSMeshLODTriShape" and len(blk) >= 12:
        sizes = struct.unpack_from("<3I", blk, len(blk) - 12)
        if sum(sizes) == ntri and max(sizes) > 0:      # all LOD levels back to back: keep the most detailed
            k = max(range(3), key=lambda j: sizes[j])
            tris = tris[sum(sizes[:k]):sum(sizes[:k]) + sizes[k]]
    tr, rot, scale = world(i)
    return nifmod.Fo4Shape(_name(n, blk), tr, rot, scale, shader, alpha, skin, pos, uv, nor, tan, col, tris,
                           bool(attrs & VF_SKIN), i)


def _geom_data(d: bytes, crc: bool, strips: bool):
    """(positions, uvs, normals, tangents, colours, triangles) of NiTriShapeData / NiTriStripsData (20.2.0.7,
    Bethesda), or None when this layout variant does not consume the block exactly."""
    try:
        p = 4                                                  # group id
        nv, = struct.unpack_from("<H", d, p); p += 2
        p += 2                                                 # keep / compress flags
        has_v = d[p]; p += 1
        pos = list(struct.iter_unpack("<3f", d[p:p + 12 * nv])) if has_v else []
        p += 12 * nv if has_v else 0
        vflags, = struct.unpack_from("<H", d, p); p += 2
        if crc:
            p += 4
        has_n = d[p]; p += 1
        nor = list(struct.iter_unpack("<3f", d[p:p + 12 * nv])) if has_n else []
        p += 12 * nv if has_n else 0
        tan = []
        if has_n and vflags & 0x1000:
            tan = list(struct.iter_unpack("<3f", d[p:p + 12 * nv]))
            p += 24 * nv                                       # tangents, bitangents
        p += 16                                                # centre, radius
        has_c = d[p]; p += 1
        col = []
        if has_c:
            col = [tuple(int(max(0.0, min(1.0, c)) * 255 + 0.5) for c in rgba)
                   for rgba in struct.iter_unpack("<4f", d[p:p + 16 * nv])]
            p += 16 * nv
        nuv = vflags & 0x3F
        uv = list(struct.iter_unpack("<2f", d[p:p + 8 * nv])) if nuv else []
        p += 8 * nv * nuv
        p += 2 + 4                                             # consistency flags, additional data
        ntri, = struct.unpack_from("<H", d, p); p += 2
        tris = []
        if strips:
            ns, = struct.unpack_from("<H", d, p); p += 2
            lens = struct.unpack_from(f"<{ns}H", d, p); p += 2 * ns
            has_p = d[p]; p += 1
            if has_p:
                for ln in lens:
                    s = struct.unpack_from(f"<{ln}H", d, p); p += 2 * ln
                    for k in range(ln - 2):
                        a, b, c = s[k], s[k + 1], s[k + 2]
                        if a != b and b != c and a != c:
                            tris.append((a, b, c) if k % 2 == 0 else (a, c, b))
        else:
            p += 4                                             # number of triangle points
            has_t = d[p]; p += 1
            if has_t:
                tris = list(struct.iter_unpack("<3H", d[p:p + 6 * ntri])); p += 6 * ntri
            nm, = struct.unpack_from("<H", d, p); p += 2
            for _ in range(nm):
                k, = struct.unpack_from("<H", d, p); p += 2 + 2 * k
        if p != len(d) or len(pos) != nv:
            return None
        return pos, uv, nor, tan, col, tris
    except (struct.error, IndexError):
        return None


def _nitrishape(n, i, blk, world):
    p = _av_size(blk)
    data, skin, nmat = struct.unpack_from("<iiI", blk, p); p += 12
    p += 8 * nmat + 4 + 1                                      # material names + extra, active material, needs update
    shader, alpha = struct.unpack_from("<ii", blk, p)
    if not (0 <= data < len(n.blocks)):
        return None
    strips = n.type_of(data) == "NiTriStripsData"
    if n.type_of(data) not in ("NiTriShapeData", "NiTriStripsData"):
        return None
    got = _geom_data(n.blocks[data], False, strips) or _geom_data(n.blocks[data], True, strips)
    if got is None:
        raise nifmod.NifError(f"block {data}: {n.type_of(data)} layout not recognised")
    pos, uv, nor, tan, col, tris = got
    if n.type_of(i) == "BSLODTriShape" and len(blk) >= p + 8 + 12:
        sizes = struct.unpack_from("<3I", blk, p + 8)
        if sum(sizes) == len(tris) and max(sizes) > 0:          # LOD levels back to back: keep the most detailed
            k = max(range(3), key=lambda j: sizes[j])
            tris = tris[sum(sizes[:k]):sum(sizes[:k]) + sizes[k]]
    tr, rot, scale = world(i)
    return nifmod.Fo4Shape(_name(n, blk), tr, rot, scale, shader, alpha, skin, pos, uv, nor, tan, col, tris,
                           skin >= 0, i)


def trishapes(n: nifmod.NifFile) -> List[nifmod.Fo4Shape]:
    """Every renderable triangle shape of a Skyrim NIF with its world transform (game units)."""
    if n.bs_version >= 130:
        return nifmod.fo4_trishapes(n)
    world = nifmod.world_transforms(n)
    out = []
    for i, blk in enumerate(n.blocks):
        t = n.type_of(i)
        if t in TRI_TYPES:
            s = _bstrishape(n, i, blk, world)
        elif t in NITRI_TYPES:
            s = _nitrishape(n, i, blk, world)
        else:
            continue
        if s is not None and s.positions and s.triangles:
            out.append(s)
    return out


# ------------------------------------------------------------------------------------------------- shader / alpha
def texture_set(n, shader_ref) -> Optional[List[str]]:
    """Texture paths of a BSLightingShaderProperty's BSShaderTextureSet (Skyrim slots: 0 diffuse, 1 normal (specular
    in alpha), 2 glow / skin, 3 height, 4 environment, 5 environment mask, 6 multilayer, 7 backlight), or None."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return None
    blk = n.blocks[shader_ref]
    n_extra, = struct.unpack_from("<I", blk, 8)
    ts, = struct.unpack_from("<i", blk, 12 + 4 * n_extra + 4 + 8 + 16)
    if not (0 <= ts < len(n.blocks)) or n.type_of(ts) != "BSShaderTextureSet":
        return None
    tb = n.blocks[ts]
    count, = struct.unpack_from("<I", tb, 0)
    paths, p = [], 4
    for _ in range(count):
        ln, = struct.unpack_from("<I", tb, p)
        paths.append(texture_path(tb[p + 4:p + 4 + ln].decode("latin-1").rstrip("\0")))
        p += 4 + ln
    return paths


def texture_path(path: str) -> str:
    """A shader texture path as the archives store it: some vanilla meshes keep Bethesda's build folder in front
    ("skyrimhd\\build\\pc\\data\\textures\\plants\\thistle01.dds": owner's first real run, thicket01 / thistle01), so
    everything before the first "textures\\" folder is dropped. Paths without one are returned unchanged."""
    norm = path.replace("/", "\\")
    k = ("\\" + norm.lower()).find("\\textures\\")     # index of "textures" in norm
    return norm[k:] if k > 0 else path


SLSF2_DOUBLE_SIDED = 0x10            # Shader Flags 2 bit 4 (nif.xml SkyrimShaderPropertyFlags2)


def double_sided(n, shader_ref) -> bool:
    """True when the shape's BSLightingShaderProperty sets SLSF2_Double_Sided (leaves, banners, cloth, cobwebs).
    Layout as texture_set: shader type, name, extra data list, controller, Shader Flags 1, Shader Flags 2."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return False
    blk = n.blocks[shader_ref]
    n_extra, = struct.unpack_from("<I", blk, 8)
    flags2, = struct.unpack_from("<I", blk, 12 + 4 * n_extra + 8)
    return bool(flags2 & SLSF2_DOUBLE_SIDED)


SKYRIM_SHADER_TYPES = {0: "default", 1: "environment map", 2: "glow", 3: "parallax", 4: "face tint", 5: "skin tint",
                       6: "hair tint", 7: "parallax occlusion", 11: "landscape", 14: "multilayer parallax", 15: "tree",
                       16: "eye environment", 18: "snow", 19: "sparkle snow"}


def shader_info(n, shader_ref) -> dict:
    """What a shape's shader property says, for inspection: block type, Skyrim shader type (lighting only), Shader
    Flags 1 / 2, emissive colour and multiple, textures (lighting: the texture set; effect: the source and greyscale
    textures). Layouts as texture_set (SSE, BS 100)."""
    if not (0 <= shader_ref < len(n.blocks)):
        return {"type": None}
    t, blk = n.type_of(shader_ref), n.blocks[shader_ref]
    info = {"type": t}
    try:
        if t == "BSLightingShaderProperty":
            st, = struct.unpack_from("<I", blk, 0)
            n_extra, = struct.unpack_from("<I", blk, 8)
            p = 12 + 4 * n_extra + 4
            f1, f2 = struct.unpack_from("<II", blk, p)
            p += 8 + 16 + 4                                    # flags, UV offset + scale, texture set
            emit = struct.unpack_from("<4f", blk, p)
            info.update(shader_type=SKYRIM_SHADER_TYPES.get(st, st), flags1=f"{f1:08X}", flags2=f"{f2:08X}",
                        emissive=[round(v, 3) for v in emit[:3]], emissive_multiple=round(emit[3], 3),
                        textures=[x for x in (texture_set(n, shader_ref) or []) if x])
        elif t == "BSEffectShaderProperty":
            n_extra, = struct.unpack_from("<I", blk, 4)
            p = 8 + 4 * n_extra + 4
            f1, f2 = struct.unpack_from("<II", blk, p)
            p += 8 + 16
            ln, = struct.unpack_from("<I", blk, p)
            info.update(flags1=f"{f1:08X}", flags2=f"{f2:08X}",
                        textures=[blk[p + 4:p + 4 + ln].decode("latin-1").rstrip("\0")] if ln else [])
    except struct.error:
        info["error"] = "shader block shorter than expected"
    return info


SLSF1_OWN_EMIT = 0x400000            # Shader Flags 1 bit 22 (nif.xml SkyrimShaderPropertyFlags1)
GLOWMAP_SHADER_TYPE = 2              # BSLightingShaderProperty shader type "glow": the Glowmap technique samples slot 2


def emissive(n, shader_ref) -> Optional[dict]:
    """A lit shape's own glow: {"color" (r, g, b), "multiple", "glow_map" (texture path or "")} when the
    BSLightingShaderProperty sets Own_Emit and its emissive colour x multiple is not black; None otherwise.
    Own_Emit alone means nothing: Skyrim sets it on nearly every shape with a black colour (2026-11-29, Whiterun's
    interiors batch: 2423 of 2423 lit shapes carry it, 88 have a colour; verified, own_emit survey in
    docs/interior/lit-emission.md). The glow map is used only by the "glow" shader type (Community Shaders'
    Lighting.hlsl gates the glow sample on the Glowmap lighting technique, not on SLSF2 Glow_Map); WRIntWallStr01WinB's
    glass is an environment-map shader with a _g texture in slot 2 that Skyrim does not read."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return None
    blk = n.blocks[shader_ref]
    try:
        st, = struct.unpack_from("<I", blk, 0)
        n_extra, = struct.unpack_from("<I", blk, 8)
        p = 12 + 4 * n_extra + 4
        flags1, = struct.unpack_from("<I", blk, p)
        r, g, b, mult = struct.unpack_from("<4f", blk, p + 8 + 16 + 4)
    except struct.error:
        return None
    if not flags1 & SLSF1_OWN_EMIT or not mult > 0 or not max(r, g, b) > 0:
        return None
    glow = ""
    if st == GLOWMAP_SHADER_TYPE:
        paths = texture_set(n, shader_ref) or []
        glow = paths[2] if len(paths) > 2 else ""
    return {"color": (round(r, 4), round(g, 4), round(b, 4)), "multiple": round(mult, 4), "glow_map": glow}


SLSF1_REFRACTION = 0x8000           # Shader Flags 1 bit 15 (nif.xml SkyrimShaderPropertyFlags1)
SLSF1_FIRE_REFRACTION = 0x10000     # bit 16


def refraction(n, shader_ref) -> bool:
    """True for a BSLightingShaderProperty that only bends what is behind it: the heat-haze plane above Skyrim fires
    (fireplacewood01burning.nif "Plane03": Refraction + Fire_Refraction, a normal map in the diffuse slot), which a
    solid Starfield material turns into a blue / purple slab (owner's Sleeping Giant Inn test)."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return False
    blk = n.blocks[shader_ref]
    n_extra, = struct.unpack_from("<I", blk, 8)
    flags1, = struct.unpack_from("<I", blk, 12 + 4 * n_extra + 4)
    return bool(flags1 & (SLSF1_REFRACTION | SLSF1_FIRE_REFRACTION))


SLSF1_MODEL_SPACE_NORMALS = 0x1000   # Shader Flags 1 bit 12: the normal map holds object-space normals (_msn)


def model_space_normals(n, shader_ref) -> bool:
    """True when a BSLightingShaderProperty's normal map is in model (object) space, as on many Skyrim landscape
    objects (riverbank ledges, cliffs). Starfield reads every normal map as tangent space, so such a map used as is
    tilts the lighting wrongly: the owner's Riverwood ledges drew dark and flat while the same texture on the
    terrain looked right."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return False
    blk = n.blocks[shader_ref]
    n_extra, = struct.unpack_from("<I", blk, 8)
    flags1, = struct.unpack_from("<I", blk, 12 + 4 * n_extra + 4)
    return bool(flags1 & SLSF1_MODEL_SPACE_NORMALS)


SLSF1_DECAL = 0x4000000              # Shader Flags 1 bit 26 (nif.xml SkyrimShaderPropertyFlags1)
SLSF1_DYNAMIC_DECAL = 0x8000000      # bit 27


def decal(n, shader_ref) -> bool:
    """True for a BSLightingShaderProperty flagged Decal / Dynamic_Decal: a layer Skyrim draws on another surface of
    the same plane with a depth bias (Whiterun's rugs: the pattern / fringe shape 'WRRugSmall03:9', f1 8E400308, over the
    carpet 'WRRugSmall03:8', f1 82400300, both 0.8 units thick). Starfield has no such bias on our materials: the two
    layers flicker (owner, Breezehome 2026-11-29)."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return False
    blk = n.blocks[shader_ref]
    n_extra, = struct.unpack_from("<I", blk, 8)
    flags1, = struct.unpack_from("<I", blk, 12 + 4 * n_extra + 4)
    return bool(flags1 & (SLSF1_DECAL | SLSF1_DYNAMIC_DECAL))


SLSF1_SPECULAR = 0x1                  # Shader Flags 1 bit 0: specular lighting on (mask: the normal map's alpha)


def specular(n, shader_ref) -> Optional[dict]:
    """{"on", "glossiness", "strength"} of a BSLightingShaderProperty (SSE, BS 100: after the emissive colour and
    multiple come texture clamp mode, alpha, refraction strength, glossiness, specular colour, specular strength).
    strength = specular strength x the specular colour's luminance. Verified 2026-11-25: RoadChunkM01's shapes
    specular on, glossiness 30, colour white, strength 1; RockL01 off (glossiness 187, colour 0.37, strength 1.04).
    None for other shader types or a short block."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return None
    blk = n.blocks[shader_ref]
    try:
        n_extra, = struct.unpack_from("<I", blk, 8)
        p = 12 + 4 * n_extra + 4
        flags1, = struct.unpack_from("<I", blk, p)
        p += 8 + 16 + 4 + 16                           # flags 1 / 2, UV offset + scale, texture set, emissive
        _clamp, _alpha, _refr, gloss = struct.unpack_from("<Ifff", blk, p)
        r, g, b, strength = struct.unpack_from("<4f", blk, p + 16)
    except struct.error:
        return None
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return {"on": bool(flags1 & SLSF1_SPECULAR), "glossiness": round(float(gloss), 3),
            "strength": round(max(0.0, float(strength) * lum), 4)}


def normal_map_as_diffuse(paths) -> bool:
    """A texture set whose diffuse slot holds a normal map ("..._n.dds"): a distortion surface, not a coloured one."""
    return bool(paths) and paths[0].lower().endswith("_n.dds")


def alpha_test(n, alpha_ref) -> Tuple[bool, bool, int]:
    """(alpha test, alpha blend, threshold 0..255) from a NiAlphaProperty (flags bit 0 blend, bit 9 test)."""
    if not (0 <= alpha_ref < len(n.blocks)) or n.type_of(alpha_ref) != "NiAlphaProperty":
        return False, False, 128
    blk = n.blocks[alpha_ref]
    p = 8 + 4 * struct.unpack_from("<I", blk, 4)[0] + 4
    flags, thr = struct.unpack_from("<HB", blk, p)
    return bool(flags & 0x200), bool(flags & 0x1), thr


_IDENTITY_AV = struct.pack("<3f9ff", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)


def clear_root_transform(n) -> list:
    """Set the model's root node(s) (NiNode-derived blocks no node lists as a child) to the identity transform, in place,
    and return [(block, (t, R, s))] of those that were not. Skyrim draws a placed model without its root node's own
    transform (verified 2026-11-26, owner's Whiterun: WRCastleBridge01.nif's BSFadeNode turns it 90 deg about Z; without
    that turn the bridge's long axis lies on the line to Dragonsreach's door, 45 deg, and its end meets
    WRCastleEntrance01 within 1 unit; with it the bridge lies across that line, 167 units off, as the owner saw in
    game). 22 of Whiterun's 309 models have such a root (house bases WRBreezeBase, WRDrunkenHuntsmanBase, ...)."""
    nodes = [i for i in range(len(n.blocks)) if n.type_of(i).endswith("Node") and n.type_of(i) != "BSFaceGenNiNode"]
    children = set()
    for i in nodes:
        try:
            children.update(nifmod.node_children(n, i))
        except struct.error:
            pass
    out = []
    for i in nodes:
        if i in children:
            continue
        blk = n.blocks[i]
        try:
            t, r, s = nifmod._av_transform(blk)
        except struct.error:
            continue
        if all(abs(a - b) < 1e-6 for a, b in zip(t + r + (s,), (0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1))):
            continue
        _, nextra = struct.unpack_from("<iI", blk, 0)
        p = 8 + 4 * nextra + 8
        n.blocks[i] = blk[:p] + _IDENTITY_AV + blk[p + len(_IDENTITY_AV):]
        out.append((i, (t, r, s)))
    return out


SLSF1_VERTEX_ALPHA = 0x8             # Shader Flags 1 bit 3: the vertex colour's alpha multiplies the texture's alpha
SLSF2_VERTEX_COLORS = 0x20            # Shader Flags 2 bit 5: the shape's vertex colours are used
SLSF2_TREE_ANIM = 0x20000000          # Shader Flags 2 bit 29: leaves swaying (BSLeafAnimNode); vertex alpha = sway weight


def vertex_alpha(n, shader_ref) -> bool:
    """True when a BSLightingShaderProperty sets Vertex_Alpha and Vertex_Colors and not Tree_Anim: Skyrim draws an
    alpha-tested surface where texture alpha x vertex alpha passes the threshold. Whiterun's ground meshes (2026-11-25,
    WRMainRoadMarket: grass 'WRMainRoadMarket:15' over stone floor ':29', same footprint) paint where the grass shows
    this way; Starfield's cutout material only sees the texture, so the grass covered the market's stone floor (owner's
    screenshots). Tree_Anim shapes (shrubs, tree leaves) are left out: their vertex alpha is the sway weight (supported
    hypothesis: WRTempleTree02:1 has vertex alpha 0 on every vertex, TundraShrub01's leaves a mean of 21 against
    threshold 180, yet both are full in Skyrim)."""
    if not (0 <= shader_ref < len(n.blocks)) or n.type_of(shader_ref) != "BSLightingShaderProperty":
        return False
    blk = n.blocks[shader_ref]
    try:
        n_extra, = struct.unpack_from("<I", blk, 8)
        f1, f2 = struct.unpack_from("<II", blk, 12 + 4 * n_extra + 4)
    except struct.error:
        return False
    return bool(f1 & SLSF1_VERTEX_ALPHA) and bool(f2 & SLSF2_VERTEX_COLORS) and not f2 & SLSF2_TREE_ANIM


# ------------------------------------------------------------------------------------------------- collision
class CollisionError(ValueError):
    pass


def _quat_matrix(x, y, z, w):
    ln = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / ln, y / ln, z / ln, w / ln
    return (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y))


def _apply(m, t, v):
    return (m[0] * v[0] + m[1] * v[1] + m[2] * v[2] + t[0], m[3] * v[0] + m[4] * v[1] + m[5] * v[2] + t[1],
            m[6] * v[0] + m[7] * v[1] + m[8] * v[2] + t[2])


IDENT = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


def _box(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6),
         (3, 0, 4), (3, 4, 7)]
    return v, f


def _hull(points):
    """Triangles of the convex hull of a small point set (scipy-free: meshcollision's hull)."""
    from . import meshcollision
    pts = [tuple(p) for p in points]
    try:
        return pts, [tuple(t) for t in meshcollision.convex_hull_triangles(pts)]
    except Exception:                          # noqa: BLE001  flat / degenerate piece: its bounding box instead
        lo = tuple(min(p[a] for p in pts) for a in range(3))
        hi = tuple(max(p[a] for p in pts) for a in range(3))
        return _box(lo, hi)


RB_TRANSLATION, RB_ROTATION = 52, 68


def _rigid_body_transform(blk) -> Tuple[tuple, tuple, bool]:
    """(translation in havok units, rotation matrix, stored-as-unit) of a bhkRigidBody / bhkRigidBodyT.

    Layout (niftools nif.xml, cross-checked with tes4skyrim's 250-byte bhkRigidBody: bhkWorldObject 28 + bhkEntityCInfo
    4 + bhkRigidBodyCInfo2010 212): CInfo2010 starts at 32 with unused 4, HavokFilter 4, unused 4, UnknownInt1 4,
    response / unused / contact delay 4, so Translation (Vector4) sits at 52 and Rotation (quaternion x y z w) at 68.
    Applied on bhkRigidBodyT only (collision_triangles). CORRECTION 2026-10-15: tes4skyrim's note that Skyrim also
    applies them on plain bhkRigidBody (its trapmace01 example) does not hold for vanilla clutter on the owner's files:
    plain bodies store values the engine evidently ignores (baskets 768 units off, the Orc door repeating its node
    translation), and applying them misplaced 284 surveyed models. A rotation that is not a unit quaternion is reported and treated as identity, never searched for: one
    field off, an identity body reads (0, 0, 1, 0), itself a unit quaternion (a 180 degree turn)."""
    t = struct.unpack_from("<3f", blk, RB_TRANSLATION)
    q = struct.unpack_from("<4f", blk, RB_ROTATION)
    unit = all(math.isfinite(c) for c in q) and abs(sum(c * c for c in q) - 1.0) < 1e-3
    if not unit or not all(math.isfinite(c) and abs(c) < 1e5 for c in t):
        return (0.0, 0.0, 0.0), IDENT, False
    return t, _quat_matrix(*q), True


def _vec4s(d, p, count):
    return [struct.unpack_from("<3f", d, p + 16 * k) for k in range(count)], p + 16 * count


def _cms_data(d: bytes):
    """Vertices (havok units) and triangles of a bhkCompressedMeshShapeData."""
    p = 54                                     # bits, masks, error, AABB min/max, welding and material types
    for _ in range(3):                         # materials 32 / 16 / 8
        k, = struct.unpack_from("<I", d, p); p += 4 + 4 * k
    k, = struct.unpack_from("<I", d, p); p += 4 + 8 * k            # chunk materials
    p += 4                                                          # named materials (0)
    nt, = struct.unpack_from("<I", d, p); p += 4
    transforms = []
    for _ in range(nt):
        t = struct.unpack_from("<3f", d, p)
        q = struct.unpack_from("<4f", d, p + 16)
        transforms.append((t, _quat_matrix(*q)))
        p += 32
    nbv, = struct.unpack_from("<I", d, p); p += 4
    big, p = _vec4s(d, p, nbv)
    nbt, = struct.unpack_from("<I", d, p); p += 4
    verts, tris = list(big), []
    for _ in range(nbt):
        a, b, c = struct.unpack_from("<3H", d, p); p += 12
        tris.append((a, b, c))
    nch, = struct.unpack_from("<I", d, p); p += 4
    for _ in range(nch):
        ct = struct.unpack_from("<3f", d, p); p += 16
        p += 4                                                      # material index
        _ref, ti = struct.unpack_from("<HH", d, p); p += 4
        nv, = struct.unpack_from("<I", d, p); p += 4
        q = struct.unpack_from(f"<{nv}H", d, p); p += 2 * nv
        ni, = struct.unpack_from("<I", d, p); p += 4
        idx = struct.unpack_from(f"<{ni}H", d, p); p += 2 * ni
        ns, = struct.unpack_from("<I", d, p); p += 4
        strips = struct.unpack_from(f"<{ns}H", d, p); p += 2 * ns
        nw, = struct.unpack_from("<I", d, p); p += 4 + 2 * nw
        t, m = transforms[ti] if ti < len(transforms) else ((0.0, 0.0, 0.0), IDENT)
        base = len(verts)
        for k in range(nv // 3):            # NifSkope drawCMS / tes4skyrim cms.py: translations, then the rotation
            v = (ct[0] + t[0] + q[3 * k] * CMS_STEP, ct[1] + t[1] + q[3 * k + 1] * CMS_STEP,
                 ct[2] + t[2] + q[3 * k + 2] * CMS_STEP)
            verts.append(_apply(m, (0.0, 0.0, 0.0), v))
        o = 0
        for ln in strips:
            s = idx[o:o + ln]
            for k in range(ln - 2):
                a, b, c = s[k], s[k + 1], s[k + 2]
                if a != b and b != c and a != c:
                    tris.append((base + a, base + b, base + c) if k % 2 == 0 else (base + a, base + c, base + b))
            o += ln
        for k in range(o, ni - 2, 3):
            tris.append((base + idx[k], base + idx[k + 1], base + idx[k + 2]))
    return verts, tris


def _packed_data(d: bytes):
    nt, = struct.unpack_from("<I", d, 0)
    tris = [struct.unpack_from("<3H", d, 4 + 8 * k) for k in range(nt)]
    p = 4 + 8 * nt
    nv, = struct.unpack_from("<I", d, p); p += 4
    compressed = d[p]; p += 1
    if compressed:
        verts = [tuple(struct.unpack_from("<3e", d, p + 6 * k)) for k in range(nv)]
    else:
        verts = [struct.unpack_from("<3f", d, p + 12 * k) for k in range(nv)]
    return verts, [tuple(t) for t in tris]


def _shape(n, i, depth=0):
    """(vertices in havok units, triangles, [unsupported type names]) of one havok shape block."""
    if not (0 <= i < len(n.blocks)) or depth > 32:
        return [], [], ["missing shape"]
    t, d = n.type_of(i), n.blocks[i]
    if t == "bhkMoppBvTreeShape":
        return _shape(n, struct.unpack_from("<i", d, 0)[0], depth + 1)
    if t in ("bhkCompressedMeshShape", "bhkPackedNiTriStripsShape"):
        data, = struct.unpack_from("<i", d, 52)
        if not (0 <= data < len(n.blocks)):
            return [], [], [f"{t} without data"]
        dt = n.type_of(data)
        if dt == "bhkCompressedMeshShapeData":
            v, f = _cms_data(n.blocks[data])
        elif dt == "hkPackedNiTriStripsData":
            v, f = _packed_data(n.blocks[data])
        else:
            return [], [], [f"{t} data {dt}"]
        return v, f, []
    if t == "bhkBoxShape":
        h = struct.unpack_from("<3f", d, 16)
        return (*_box((-h[0], -h[1], -h[2]), h), [])
    if t == "bhkSphereShape":
        r, = struct.unpack_from("<f", d, 4)
        return (*_box((-r, -r, -r), (r, r, r)), [])
    if t == "bhkCapsuleShape":
        r, = struct.unpack_from("<f", d, 4)
        a = struct.unpack_from("<3f", d, 16)
        b = struct.unpack_from("<3f", d, 32)
        pts = [(c[0] + dx, c[1] + dy, c[2] + dz) for c in (a, b) for dx in (-r, r) for dy in (-r, r) for dz in (-r, r)]
        return (*_hull(pts), [])
    if t == "bhkConvexVerticesShape":
        nv, = struct.unpack_from("<I", d, 32)
        pts, _ = _vec4s(d, 36, nv)
        return (*_hull(pts), [])
    if t in ("bhkListShape", "bhkConvexListShape"):
        k, = struct.unpack_from("<I", d, 0)
        verts, tris, bad = [], [], []
        for c in struct.unpack_from(f"<{k}i", d, 4):
            v, f, b = _shape(n, c, depth + 1)
            tris += [(a + len(verts), b_ + len(verts), c_ + len(verts)) for a, b_, c_ in f]
            verts += v
            bad += b
        return verts, tris, bad
    if t in ("bhkTransformShape", "bhkConvexTransformShape"):
        child, = struct.unpack_from("<i", d, 0)
        m = struct.unpack_from("<16f", d, 20)                 # hkTransform: three rotation columns, translation
        rot = (m[0], m[4], m[8], m[1], m[5], m[9], m[2], m[6], m[10])
        tr = (m[12], m[13], m[14])
        if abs(m[3]) + abs(m[7]) + abs(m[11]) > 1e-4 and abs(m[12]) + abs(m[13]) + abs(m[14]) < 1e-6:
            rot = (m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10])   # stored row-major instead
            tr = (m[3], m[7], m[11])
        v, f, b = _shape(n, child, depth + 1)
        return [_apply(rot, tr, x) for x in v], f, b
    return [], [], [t]


BODY_TRANSFORM_MODES = ("all", "t_only", "none", "body_only")
BODY_TRANSFORM_DEFAULT = "t_only"


def collision_bodies(n: nifmod.NifFile, report: Optional[dict] = None,
                     body_transform: str = BODY_TRANSFORM_DEFAULT):
    """[(layer, points, triangles)] per rigid body, points in the NIF's root frame in GAME units (see
    collision_triangles for body_transform). layer = the body's Havok layer (bhkWorldObject filter byte 4: 1 static,
    2 animstatic, 12 trigger, 15 non-collidable, 31 stair helper ... as Skyrim's COLL list)."""
    world = nifmod.world_transforms(n)
    out, bad = [], []
    for i in range(len(n.blocks)):
        if n.type_of(i) not in ("bhkCollisionObject", "bhkSPCollisionObject", "bhkBlendCollisionObject"):
            continue
        target, _flags, body = struct.unpack_from("<iHi", n.blocks[i], 0)
        if not (0 <= body < len(n.blocks)) or not n.type_of(body).startswith("bhkRigidBody"):
            bad.append(f"collision object body {n.type_of(body) if 0 <= body < len(n.blocks) else 'missing'}")
            continue
        blk = n.blocks[body]
        shape, = struct.unpack_from("<i", blk, 0)
        v, f, b = _shape(n, shape)
        bad += b
        t, m, unit = _rigid_body_transform(blk)            # used on bhkRigidBodyT only by default (see docstring)
        if not unit:
            bad.append(f"{n.type_of(body)} rotation is not a unit quaternion (identity used)")
        is_t = n.type_of(body) == "bhkRigidBodyT"
        if body_transform in ("all", "body_only") or (body_transform == "t_only" and is_t):
            v = [_apply(m, t, x) for x in v]
        tr, rot, scale = world(target) if 0 <= target < len(n.blocks) else ((0.0, 0.0, 0.0), IDENT, 1.0)
        if body_transform == "body_only":
            tr, rot, scale = (0.0, 0.0, 0.0), IDENT, 1.0
        layer = blk[4] if len(blk) > 4 else None
        if report is not None:
            report.setdefault("body_list", []).append({
                "class": n.type_of(body), "layer": layer, "node": target,
                "translation": [round(c * HAVOK_SCALE, 1) for c in t], "rotated": m != IDENT,
                "node_translation": [round(c, 1) for c in tr]})
        points = [_apply(tuple(scale * r for r in rot), tr, tuple(c * HAVOK_SCALE for c in x)) for x in v]
        out.append((layer, points, list(f)))
    if report is not None and bad:
        report["unsupported"] = sorted(set(bad))
    return out


def collision_triangles(n: nifmod.NifFile, report: Optional[dict] = None,
                        body_transform: str = BODY_TRANSFORM_DEFAULT, skip_layers=()):
    """(points, triangles) of every rigid body's collision in the NIF's root frame, in GAME units; empty when the
    model has no collision. Unsupported shape types go to report['unsupported'] (the model then keeps what decoded).
    skip_layers: Havok layers left out (non-solid bodies: triggers, portals ...), counted in report['skipped_layers'].

    body_transform: how a body's own stored translation / rotation (bytes 52 / 68) combines with its node's world
    transform. "t_only" (default, VERIFIED on the owner's Skyrim SE 2026-10-15): applied on bhkRigidBodyT only, then
    the node. "all" (tes4skyrim's reading, plain bodies too) put 285 of 2,473 surveyed vanilla models' collision off
    the visible mesh; "t_only" fixes 284 (the last is a collision-only wall piece). "all", "none" and "body_only"
    stay for the first-run survey, which re-measures this on every run."""
    points, tris, bodies, skipped = [], [], 0, {}
    for layer, v, f in collision_bodies(n, report, body_transform):
        if layer in skip_layers:
            skipped[layer] = skipped.get(layer, 0) + 1
            continue
        base = len(points)
        points += v
        tris += [(a + base, b_ + base, c + base) for a, b_, c in f]
        bodies += 1
    if report is not None:
        report["skyrim_bodies"] = bodies
        report["skyrim_collision_triangles"] = len(tris)
        if skipped:
            report["skipped_layers"] = {str(k): v for k, v in sorted(skipped.items())}
    return points, tris


# ------------------------------------------------------------------------------------------------- spinning parts
# 2026-11-18 (owner: Riverwood's mill water wheel should spin). Skyrim turns a part in place with a looping
# NiControllerSequence on one node (lumbermill01waterwheel01.nif: "Idle", cycle 0 = loop, 0-16.667 s, controlled block
# SawWaterWheel03 -> NiTransformInterpolator -> NiTransformData with XYZ euler keys x 0, z 90 deg fixed, y 0 -> -2 pi).
# The wheel and its hub are thin along their own Y (verified on the shapes), so the varying y key turns the node about
# its own Y axis: R(t) = Rz(z) Ry(y(t)) [Rx(x)], the varying angle innermost. spin_part reads that; Starfield turns the
# part with a graph on a separate static (skyrimconvert.convert_nif, make_skyrim_objects).
FULL_TURN = 2 * math.pi


def _xyz_keys(d: bytes, p: int):
    """([x keys], [y keys], [z keys], end offset) of an XYZ-rotation block: per axis count, interpolation and
    (time, value) pairs (linear 8 bytes, quadratic 16, TBC 20 per key)."""
    out = []
    for _axis in range(3):
        nk, = struct.unpack_from("<I", d, p)
        p += 4
        it = 0
        if nk:
            it, = struct.unpack_from("<I", d, p)
            p += 4
        size = {1: 8, 2: 16, 3: 20}.get(it, 8)
        keys = []
        for _k in range(nk):
            keys.append(struct.unpack_from("<2f", d, p))
            p += size
        out.append(keys)
    return out[0], out[1], out[2], p


def spin_part(n: nifmod.NifFile) -> Optional[dict]:
    """The part a Skyrim model turns in place, or None: {"node": name, "block": node index, "axis": 0 / 1 / 2 (the
    node's own x / y / z), "sign": +1 / -1 (direction of the turn about that axis), "period": seconds per loop}.
    Only a looping sequence (cycle type 0) whose transform data has XYZ euler keys with exactly one axis changing by a
    full turn, the others constant; when that axis is y or x, the inner angles (x for y) must be 0 so the turn stays
    about the node's own axis."""
    names = {}
    for i in range(len(n.blocks)):
        if n.type_of(i).endswith("Node"):
            names[_name(n, n.blocks[i])] = i
    for i in range(len(n.blocks)):
        if n.type_of(i) != "NiControllerSequence":
            continue
        b = n.blocks[i]
        try:
            count, = struct.unpack_from("<I", b, 4)
            at = 12 + 29 * count
            _w, _txt, cycle, _freq, start, stop = struct.unpack_from("<fiIfff", b, at)
        except struct.error:
            continue
        if cycle != 0 or stop <= start:
            continue
        for k in range(count):
            interp, _ctrl = struct.unpack_from("<ii", b, 12 + 29 * k)
            node_idx, = struct.unpack_from("<i", b, 12 + 29 * k + 9)
            if not (0 <= interp < len(n.blocks)) or n.type_of(interp) != "NiTransformInterpolator":
                continue
            data_ref, = struct.unpack_from("<i", n.blocks[interp], 32)
            if not (0 <= data_ref < len(n.blocks)) or n.type_of(data_ref) != "NiTransformData":
                continue
            d = n.blocks[data_ref]
            nrk, = struct.unpack_from("<I", d, 0)
            if not nrk:
                continue
            rtype, = struct.unpack_from("<I", d, 4)
            if rtype != 4:                                    # XYZ euler keys only
                continue
            axes = _xyz_keys(d, 8)[:3]
            moving = []
            for ax, keys in enumerate(axes):
                vals = [v for _t, v in keys]
                if vals and abs(max(vals) - min(vals)) > 1e-3:
                    moving.append((ax, vals[-1] - vals[0]))
            if len(moving) != 1 or abs(abs(moving[0][1]) - FULL_TURN) > 0.05:
                continue
            ax, turn = moving[0]
            inner = [v for a2 in range(ax) for _t, v in axes[a2]]     # angles applied inside the turning one
            if any(abs(v) > 1e-3 for v in inner):
                continue
            nm = n.strings[node_idx] if 0 <= node_idx < len(n.strings) else b""
            if nm not in names:
                continue
            return {"node": nm.decode("latin-1"), "block": names[nm], "axis": ax, "sign": 1 if turn > 0 else -1,
                    "period": float(stop - start)}
    return None


def subtree(n: nifmod.NifFile, root: int) -> set:
    """Block indices under (and including) a node."""
    out, todo = set(), [root]
    while todo:
        i = todo.pop()
        if i in out:
            continue
        out.add(i)
        if n.type_of(i).endswith("Node"):
            try:
                todo += [c for c in nifmod.node_children(n, i) if c >= 0]
            except struct.error:
                pass
    return out
