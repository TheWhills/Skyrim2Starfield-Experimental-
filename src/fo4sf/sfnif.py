"""Starfield (BS 173/175) NIF blocks we need to write, decoded from nif.xml and checked against vanilla files.

A minimal static prop is five blocks (see build_static_nif):
    0 NiNode            root, one child, extra data -> BSXFlags
    1 BSXFlags
    2 BSGeometry        bounds + `Meshes[0]` = path of an external .mesh (relative to Data/geometries, no extension)
    3 NiIntegerExtraData "MaterialID" = crc32_bethesda(lowercase material path)
    4 BSLightingShaderProperty   whose *name* is the .mat path
"""
import struct
import zlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import nif as nifmod

NIL = 0xFFFFFFFF


def material_id(path: str) -> int:
    """CRC32 (poly 0xEDB88320, init 0, no final xor) of the lowercase path, backslashes, latin-1.
    Verified against 60/60 vanilla NIFs."""
    return zlib.crc32(path.lower().replace("/", "\\").encode("latin-1"), 0xFFFFFFFF) ^ 0xFFFFFFFF


@dataclass
class MeshRef:
    indices_size: int
    num_verts: int
    flags: int
    path: bytes            # e.g. b"<20 hex>\\<20 hex>"


@dataclass
class BSGeometry:
    name_idx: int = 0
    extra_refs: List[int] = field(default_factory=list)
    controller: int = -1
    flags: int = 0xE
    translation: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: Tuple[float, ...] = (1, 0, 0, 0, 1, 0, 0, 0, 1)
    scale: float = 1.0
    collision: int = -1
    sphere: Tuple[float, float, float, float] = (0, 0, 0, 0)       # centre xyz, radius
    box: Tuple[float, ...] = (0, 0, 0, 0, 0, 0)                     # centre xyz, half-extent xyz
    skin: int = -1
    shader: int = -1
    alpha: int = -1
    meshes: List[Optional[MeshRef]] = field(default_factory=lambda: [None] * 4)


def parse_bsgeometry(b: bytes) -> BSGeometry:
    g = BSGeometry()
    g.name_idx, n = struct.unpack_from("<iI", b, 0)
    p = 8
    g.extra_refs = list(struct.unpack_from(f"<{n}i", b, p)); p += 4 * n
    g.controller, g.flags = struct.unpack_from("<iI", b, p); p += 8
    g.translation = struct.unpack_from("<3f", b, p); p += 12
    g.rotation = struct.unpack_from("<9f", b, p); p += 36
    g.scale, g.collision = struct.unpack_from("<fi", b, p); p += 8
    g.sphere = struct.unpack_from("<4f", b, p); p += 16
    g.box = struct.unpack_from("<6f", b, p); p += 24
    g.skin, g.shader, g.alpha = struct.unpack_from("<3i", b, p); p += 12
    g.meshes = []
    for _ in range(4):
        has = b[p]; p += 1
        if not has:
            g.meshes.append(None)
            continue
        isz, nv, fl = struct.unpack_from("<3I", b, p); p += 12
        if fl & 512:
            raise nifmod.NifError("embedded mesh data not supported")
        ln, = struct.unpack_from("<I", b, p); p += 4
        g.meshes.append(MeshRef(isz, nv, fl, b[p:p + ln])); p += ln
    if p != len(b):
        raise nifmod.NifError(f"BSGeometry: {len(b) - p} unparsed bytes")
    return g


def build_bsgeometry(g: BSGeometry) -> bytes:
    out = [struct.pack("<iI", g.name_idx, len(g.extra_refs)), struct.pack(f"<{len(g.extra_refs)}i", *g.extra_refs),
           struct.pack("<iI", g.controller, g.flags), struct.pack("<3f", *g.translation),
           struct.pack("<9f", *g.rotation), struct.pack("<fi", g.scale, g.collision),
           struct.pack("<4f", *g.sphere), struct.pack("<6f", *g.box),
           struct.pack("<3i", g.skin, g.shader, g.alpha)]
    for m in g.meshes:
        if m is None:
            out.append(b"\x00")
        else:
            out.append(b"\x01" + struct.pack("<3I", m.indices_size, m.num_verts, m.flags)
                       + struct.pack("<I", len(m.path)) + m.path)
    return b"".join(out)


def bounds_from_points(points):
    lo = [min(p[a] for p in points) for a in range(3)]
    hi = [max(p[a] for p in points) for a in range(3)]
    c = [(lo[a] + hi[a]) / 2 for a in range(3)]
    ext = [(hi[a] - lo[a]) / 2 for a in range(3)]
    radius = max(((p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2) ** 0.5 for p in points)
    return (*c, radius), (*c, *ext)


@dataclass
class StaticShape:
    name: bytes
    mesh_path: bytes        # b"<20 hex>\\<20 hex>"
    indices_size: int
    num_verts: int
    material_path: str
    sphere: tuple
    box: tuple


def build_static_nif(node_name: bytes, shapes: List[StaticShape], bs_version: int = 173,
                     collision_blob: Optional[bytes] = None,
                     child_collision_blobs: Optional[List[bytes]] = None,
                     bsx: Optional[int] = None, animated_node: Optional[bytes] = None) -> nifmod.NifFile:
    """A static prop NIF laid out like vanilla `setdressing` props: NiNode, BSXFlags, [bhkNPCollisionObject,
    bhkPhysicsSystem,] then per shape BSGeometry + NiIntegerExtraData("MaterialID") + BSLightingShaderProperty
    (named by its .mat path). The root node owns the collision object; BSXFlags is 2 when there is collision.
    animated_node: the root's children move under one child node of that name carrying NiStringExtraData "sgoKeep",
    the node a record's animation graph turns (verified layout 2026-11-18: Starfield's AK_Fan_Yard_03_Blade.nif is
    root -> NiNode "Rotate_Y01" (sgoKeep; its local Y is the fan's axis) -> the blade shapes, for its graph
    SimpleIdleLoop01 + genericrig + genericbehaviors\\idlebehaviors\\rotate_y01; a model without that node stands
    still in game, the mill wheel 2026-11-18)."""
    f = nifmod.NifFile(endian=1, user_version=12, bs_version=bs_version, author=b"\x00", unknown_int=0,
                       export_script=b"\x00", sf_data=b"\x7a\x00")
    s_node = f.string_index(node_name)
    s_bsx = f.string_index(b"BSX")
    s_matid = f.string_index(b"MaterialID")
    ident = struct.pack("<3f9ff", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)
    first = 4 if collision_blob is not None else 2
    extra = list(child_collision_blobs or [])
    extra_start = first + 3 * len(shapes)          # each extra body: NiNode, bhkNPCollisionObject, bhkPhysicsSystem
    children = [first + 3 * i for i in range(len(shapes))] + [extra_start + 3 * j for j in range(len(extra))]
    coll_ref = 2 if collision_blob is not None else -1
    f.add_block("NiNode", struct.pack("<iIiiI", s_node, 1, 1, -1, 0xE) + ident
                + struct.pack("<iI", coll_ref, len(children)) + struct.pack(f"<{len(children)}i", *children))
    f.add_block("BSXFlags", struct.pack("<iI", s_bsx, bsx if bsx is not None else
                                        (2 if (collision_blob is not None or extra) else 0)))
    if collision_blob is not None:
        f.add_block("bhkNPCollisionObject", struct.pack("<iHiI", 0, 0x80, 3, 0))      # target = root node, data = block 3
        f.add_block("bhkPhysicsSystem", struct.pack("<I", len(collision_blob)) + collision_blob)
    for i, s in enumerate(shapes):
        base = first + 3 * i
        g = BSGeometry(name_idx=f.string_index(s.name), extra_refs=[base + 1], sphere=s.sphere, box=s.box,
                       shader=base + 2,
                       meshes=[MeshRef(s.indices_size, s.num_verts, 0x40, s.mesh_path), None, None, None])
        f.add_block("BSGeometry", build_bsgeometry(g))
        f.add_block("NiIntegerExtraData", struct.pack("<iI", s_matid, material_id(s.material_path)))
        f.add_block("BSLightingShaderProperty",
                    struct.pack("<iIi", f.string_index(s.material_path.encode("latin-1")), 0, -1))
    for j, entry in enumerate(extra):             # one collision body per child node
        # entry: blob (identity node) or (blob, translation xyz, rotation row-major 3x3) for bodies that FO4 attaches
        # to a transformed child node
        blob, xform = (entry, ident) if isinstance(entry, (bytes, bytearray)) else \
            (entry[0], struct.pack("<3f9ff", *entry[1], *entry[2], 1.0))
        node = extra_start + 3 * j
        f.add_block("NiNode", struct.pack("<iIiI", f.string_index(b"Collision%d" % j), 0, -1, 0xE) + xform
                    + struct.pack("<iI", node + 1, 0))
        f.add_block("bhkNPCollisionObject", struct.pack("<iHiI", node, 0x80, node + 2, 0))
        f.add_block("bhkPhysicsSystem", struct.pack("<I", len(blob)) + blob)
    if animated_node:                              # root -> <animated_node> (sgoKeep) -> the shapes, as vanilla
        k = len(f.blocks)
        f.add_block("NiNode", struct.pack("<iIiiI", f.string_index(animated_node), 1, k + 1, -1, 0xE) + ident
                    + struct.pack("<iI", -1, len(children)) + struct.pack(f"<{len(children)}i", *children))
        s_keep = f.string_index(b"sgoKeep")
        f.add_block("NiStringExtraData", struct.pack("<ii", s_keep, s_keep))
        root = f.blocks[0]
        f.blocks[0] = root[:len(root) - 4 * len(children) - 4] + struct.pack("<Ii", 1, k)
    f.footer = struct.pack("<II", 1, 0)
    return f


@dataclass
class SkinnedShape:
    name: bytes
    mesh_path: bytes        # b"<20 hex>\\<20 hex>"; the .mesh carries the bone weights (indices into `bones`)
    indices_size: int
    num_verts: int
    material_path: str
    bones: List[bytes]      # Starfield bone NAMES (SkinAttach "SkinBMP"): the skeleton is not in the file
    # per bone (bounding sphere centre xyz + radius in bone space, rotation row-major 9, translation 3, scale):
    # the skin-to-bone bind; a vertex is drawn at bone_world * bind * vertex
    binds: List[Tuple[Tuple[float, ...], Tuple[float, ...], Tuple[float, ...], float]]
    # the shape's own transform (BSGeometry translation / rotation 9). Vanilla worn meshes keep their vertices in the
    # body mesh's space and lift the shape by it (Outfit_Nightwear_LowerBody_01_M: +1.632 m in z, 2026-11-06)
    translation: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: Tuple[float, ...] = (1, 0, 0, 0, 1, 0, 0, 0, 1)


FLT_MAX = 3.4028234663852886e38


def build_skinned_nif(node_name: bytes, shapes: List[SkinnedShape], bs_version: int = 173) -> nifmod.NifFile:
    """A worn (skinned) NIF with the blocks of the working community outfit read in
    docs/armor/robes-of-oblivion-reference.md (verified layout there, one shape): NiNode root (extra: BSXFlags 0x10000;
    children: the geometries), BSXFlags, then per shape BSGeometry (extra: MaterialID, SkinAttach; skin ->
    BSSkin::Instance; zero bounding sphere and FLT_MAX box: skinned shapes are culled by their bones),
    BSLightingShaderProperty, NiIntegerExtraData "MaterialID", SkinAttach "SkinBMP" (bone names),
    BSSkin::Instance (skeleton root 0, its BoneData, one empty bone ref per bone, no scales), BSSkin::BoneData
    (68 bytes per bone). Meshes are external (.mesh under geometries/), as vanilla and this repo's static props."""
    f = nifmod.NifFile(endian=1, user_version=12, bs_version=bs_version, author=b"\x00", unknown_int=0,
                       export_script=b"\x00", sf_data=b"\x7a\x00")
    ident = struct.pack("<3f9ff", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)
    if not shapes:
        raise ValueError("no shape")
    for sh in shapes:
        if not sh.bones or len(sh.binds) != len(sh.bones):
            raise ValueError("a skinned shape needs one bind per bone")
    geo = [2 + 6 * i for i in range(len(shapes))]
    f.add_block("NiNode", struct.pack("<iIiiI", f.string_index(node_name), 1, 1, -1, 0xE) + ident
                + struct.pack("<iI", -1, len(geo)) + struct.pack(f"<{len(geo)}i", *geo))
    f.add_block("BSXFlags", struct.pack("<iI", f.string_index(b"BSX"), 0x10000))
    for sh, base in zip(shapes, geo):
        nb = len(sh.bones)
        g = BSGeometry(name_idx=f.string_index(sh.name), extra_refs=[base + 2, base + 3], sphere=(0.0, 0.0, 0.0, 0.0),
                       translation=tuple(sh.translation), rotation=tuple(sh.rotation), box=(FLT_MAX,) * 6, skin=base + 4, shader=base + 1,
                       meshes=[MeshRef(sh.indices_size, sh.num_verts, 0x40, sh.mesh_path), None, None, None])
        f.add_block("BSGeometry", build_bsgeometry(g))
        f.add_block("BSLightingShaderProperty",
                    struct.pack("<iIi", f.string_index(sh.material_path.encode("latin-1")), 0, -1))
        f.add_block("NiIntegerExtraData", struct.pack("<iI", f.string_index(b"MaterialID"),
                                                      material_id(sh.material_path)))
        f.add_block("SkinAttach", struct.pack("<iI", f.string_index(b"SkinBMP"), nb)
                    + b"".join(struct.pack("<I", len(b)) + b for b in sh.bones))
        f.add_block("BSSkin::Instance", struct.pack("<iiI", 0, base + 5, nb) + struct.pack(f"<{nb}i", *([-1] * nb))
                    + struct.pack("<I", 0))
        f.add_block("BSSkin::BoneData", struct.pack("<I", nb) + b"".join(
            struct.pack("<4f9f3ff", *sphere, *rot, *trans, scale) for sphere, rot, trans, scale in sh.binds))
    f.footer = struct.pack("<II", 1, 0)
    return f


def skinned_shapes_of(n: nifmod.NifFile) -> List[SkinnedShape]:
    """The SkinnedShapes of a build_skinned_nif model read back (per BSGeometry: its mesh, material, SkinAttach bone
    names and BSSkin::BoneData binds), so several such models can be written as one."""
    out = []
    for i in range(len(n.blocks)):
        if n.type_of(i) != "BSGeometry":
            continue
        g = parse_bsgeometry(n.blocks[i])
        ref = next(m for m in g.meshes if m)
        mat = n.strings[struct.unpack_from("<i", n.blocks[g.shader], 0)[0]].decode("latin-1") if g.shader >= 0 else ""
        attach = next(r for r in g.extra_refs if r >= 0 and n.type_of(r) == "SkinAttach")
        b = n.blocks[attach]
        cnt, p = struct.unpack_from("<I", b, 4)[0], 8
        bones = []
        for _ in range(cnt):
            ln, = struct.unpack_from("<I", b, p)
            bones.append(bytes(b[p + 4:p + 4 + ln]))
            p += 4 + ln
        inst = n.blocks[g.skin]
        bd = n.blocks[struct.unpack_from("<i", inst, 4)[0]]
        nb, = struct.unpack_from("<I", bd, 0)
        binds = []
        for k in range(nb):
            v = struct.unpack_from("<4f9f3ff", bd, 4 + 68 * k)
            binds.append((tuple(v[:4]), tuple(v[4:13]), tuple(v[13:16]), v[16]))
        out.append(SkinnedShape(name=n.strings[g.name_idx] if g.name_idx >= 0 else b"", mesh_path=ref.path,
                                indices_size=ref.indices_size, num_verts=ref.num_verts, material_path=mat,
                                bones=bones, binds=binds, translation=tuple(g.translation),
                                rotation=tuple(g.rotation)))
    return out


def merge_skinned_nifs(nifs, node_name: bytes = b"S2S") -> nifmod.NifFile:
    """One worn model holding every shape of several build_skinned_nif models (2026-11-20: a child item's parts as one
    addon on one slot)."""
    shapes = [sh for n in nifs for sh in skinned_shapes_of(n)]
    return build_skinned_nif(node_name, shapes, nifs[0].bs_version if nifs else 173)


def add_cloth(n: nifmod.NifFile, payload: bytes) -> int:
    """Append a BSClothExtraData (u32 size + Havok cloth tagfile, no name: the layout of the game's and mods' physics
    hairs) and list it in the root NiNode's extra data after the existing entries (as OC Ponytail / Eris Hairstyles:
    root extras = BSXFlags, BSClothExtraData). Returns the block index."""
    if n.type_of(0) != "NiNode":
        raise nifmod.NifError("add_cloth: block 0 is not the root NiNode")
    idx = n.add_block("BSClothExtraData", struct.pack("<I", len(payload)) + payload)
    root = n.blocks[0]
    name, n_extra = struct.unpack_from("<iI", root, 0)
    extras = list(struct.unpack_from(f"<{n_extra}i", root, 8)) + [idx]
    n.blocks[0] = struct.pack("<iI", name, len(extras)) + struct.pack(f"<{len(extras)}i", *extras) \
        + root[8 + 4 * n_extra:]
    return idx


def merge_under_node(base: nifmod.NifFile, static: nifmod.NifFile, node_name: bytes) -> nifmod.NifFile:
    """`base` (a build_static_nif model) with a new child NiNode `node_name` of its root holding the shapes of `static`
    (a build_static_nif model without collision): their BSGeometry / NiIntegerExtraData / BSLightingShaderProperty
    copied with refs and strings renumbered. The dual wield pair weapon: the left blade rigid in the left hand's frame,
    under a node S2SCombat moves onto the left hand bone each frame."""
    import copy
    out = copy.deepcopy(base)
    if static.type_of(0) != "NiNode" or static.type_of(1) != "BSXFlags":
        raise nifmod.NifError("merge_under_node: not a build_static_nif layout")
    node = len(out.blocks)
    remap = {i: node + i - 1 for i in range(2, len(static.blocks))}

    def ref(r):
        return -1 if r < 0 else remap[r]

    def text(i):
        return -1 if i < 0 else out.string_index(static.strings[i])

    shapes = [remap[i] for i in range(2, len(static.blocks)) if static.type_of(i) == "BSGeometry"]
    ident = struct.pack("<3f9ff", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)
    out.add_block("NiNode", struct.pack("<iIiI", out.string_index(node_name), 0, -1, 0xE) + ident
                  + struct.pack("<iI", -1, len(shapes)) + struct.pack(f"<{len(shapes)}i", *shapes))
    for i in range(2, len(static.blocks)):
        t, b = static.type_of(i), static.blocks[i]
        if t == "BSGeometry":
            g = parse_bsgeometry(b)
            g.name_idx = text(g.name_idx)
            g.extra_refs = [ref(r) for r in g.extra_refs]
            g.controller, g.collision = ref(g.controller), ref(g.collision)
            g.skin, g.shader, g.alpha = ref(g.skin), ref(g.shader), ref(g.alpha)
            data = build_bsgeometry(g)
        elif t == "NiIntegerExtraData":
            data = struct.pack("<i", text(struct.unpack_from("<i", b, 0)[0])) + b[4:]
        elif t == "BSLightingShaderProperty":
            name, n_extra, ctrl = struct.unpack_from("<iIi", b, 0)
            if n_extra:
                raise nifmod.NifError("merge_under_node: shader with extra data")
            data = struct.pack("<iIi", text(name), 0, ref(ctrl)) + b[12:]
        else:
            raise nifmod.NifError(f"merge_under_node: block type {t} not known")
        out.add_block(t, data)
    root = out.blocks[0]
    _name, n_extra = struct.unpack_from("<iI", root, 0)
    p = 8 + 4 * n_extra + 8 + 52
    coll, n_child = struct.unpack_from("<iI", root, p)
    children = list(struct.unpack_from(f"<{n_child}i", root, p + 8)) + [node]
    out.blocks[0] = root[:p] + struct.pack("<iI", coll, len(children)) + struct.pack(f"<{len(children)}i", *children) \
        + root[p + 8 + 4 * n_child:]
    return out


def merge_skinned(base: nifmod.NifFile, skinned: nifmod.NifFile) -> nifmod.NifFile:
    """`base` (a build_static_nif model, e.g. a weapon) with the shapes of `skinned` (a build_skinned_nif model) added
    as further children of its root: their blocks copied after base's, block refs and string indices renumbered, the
    skin instances' skeleton root pointed at base's root. Used for the dual wield pair weapon: the right blade rigid in
    the weapon's frame, the left blade skinned to L_Wrist. Only the block types the two builders write are known."""
    import copy
    out = copy.deepcopy(base)
    first = len(out.blocks)
    skip = {0, 1}                                         # skinned's root NiNode and BSXFlags
    if skinned.type_of(0) != "NiNode" or skinned.type_of(1) != "BSXFlags":
        raise nifmod.NifError("merge_skinned: not a build_skinned_nif layout")
    remap = {}
    for i in range(len(skinned.blocks)):
        if i not in skip:
            remap[i] = first + len(remap)
    remap[0] = 0                                          # skeleton root / parent: base's root

    def ref(r):
        return -1 if r < 0 else remap[r]

    def text(i):
        return -1 if i < 0 else out.string_index(skinned.strings[i])

    added = []
    for i, b in enumerate(skinned.blocks):
        if i in skip:
            continue
        t = skinned.type_of(i)
        if t == "BSGeometry":
            g = parse_bsgeometry(b)
            g.name_idx = text(g.name_idx)
            g.extra_refs = [ref(r) for r in g.extra_refs]
            g.controller, g.collision = ref(g.controller), ref(g.collision)
            g.skin, g.shader, g.alpha = ref(g.skin), ref(g.shader), ref(g.alpha)
            data = build_bsgeometry(g)
            added.append(remap[i])
        elif t in ("BSLightingShaderProperty", "NiIntegerExtraData", "SkinAttach"):
            name, = struct.unpack_from("<i", b, 0)
            data = struct.pack("<i", text(name)) + b[4:]
            if t == "BSLightingShaderProperty":
                n_extra, = struct.unpack_from("<I", b, 4)
                if n_extra:
                    raise nifmod.NifError("merge_skinned: shader with extra data")
                ctrl, = struct.unpack_from("<i", b, 8)
                data = struct.pack("<iIi", text(name), 0, ref(ctrl)) + b[12:]
        elif t == "BSSkin::Instance":
            root, bone_data, nb = struct.unpack_from("<iiI", b, 0)
            bones = struct.unpack_from(f"<{nb}i", b, 12)
            data = struct.pack("<iiI", ref(root), ref(bone_data), nb) + struct.pack(f"<{nb}i", *map(ref, bones)) \
                + b[12 + 4 * nb:]
        elif t == "BSSkin::BoneData":
            data = b
        else:
            raise nifmod.NifError(f"merge_skinned: block type {t} not known")
        out.add_block(t, data)
    # base's root: the new geometries as more children
    root = out.blocks[0]
    _name, n_extra = struct.unpack_from("<iI", root, 0)
    p = 8 + 4 * n_extra + 8 + 52                          # extra refs, controller + flags, transform
    coll, n_child = struct.unpack_from("<iI", root, p)
    children = list(struct.unpack_from(f"<{n_child}i", root, p + 8)) + added
    out.blocks[0] = root[:p] + struct.pack("<iI", coll, len(children)) + struct.pack(f"<{len(children)}i", *children) \
        + root[p + 8 + 4 * n_child:]
    return out


def parse_skin(n: nifmod.NifFile) -> dict:
    """{"bones": [names], "binds": [(sphere, rot, trans, scale)], "instance": (root, data, n)} of a skinned NIF."""
    out = {}
    for i, b in enumerate(n.blocks):
        t = n.type_of(i)
        if t == "SkinAttach":
            cnt, = struct.unpack_from("<I", b, 4)
            p, names = 8, []
            for _ in range(cnt):
                ln, = struct.unpack_from("<I", b, p)
                names.append(b[p + 4:p + 4 + ln])
                p += 4 + ln
            out["bones"] = names
        elif t == "BSSkin::Instance":
            out["instance"] = struct.unpack_from("<iiI", b, 0)
        elif t == "BSSkin::BoneData":
            cnt, = struct.unpack_from("<I", b, 0)
            out["binds"] = [(v[:4], v[4:13], v[13:16], v[16]) for v in
                            (struct.unpack_from("<17f", b, 4 + 68 * k) for k in range(cnt))]
    return out


# Vanilla hinged door used as the animation template (DOOR 0AA24A AK_Ext_Bld_WallA_DoorA_01_Alt02). Its skeleton.rig stores
# the bind pose of these nodes, so a converted door must use the same node names and the same hinge position.
DOOR_TEMPLATE = {
    "nif": "meshes/architecture/city/akila/animated/doors/ak_ext_bld_walla_doora_01/ak_ext_bld_walla_doora_01.nif",
    "anim_graph": "AnimTextData\\Tables\\Graphs\\SimpleOpenClose01.agx",
    "skeleton": "architecture\\city\\akila\\animated\\doors\\ak_ext_bld_walla_doora_01\\characterassets\\skeleton.rig",
    "animations": "architecture\\city\\akila\\animated\\doors\\ak_ext_bld_walla_doora_01\\animations",
    "anim_root": b"AK_Door_Anim_02_Root",
    "hinge": b"Hinge01_Point",
    "hinge_pos": (-0.823, 1.698, 0.0),                       # metres, from skeleton.rig (and the vanilla NIF)
    "leaf": b"mesh001",                                       # node holding leaf geometry + body, as vanilla. rig: AK_Door_Anim_02_Root > Hinge01_Point > door > attach nodes
    "hinge_children": {b"REF_ATTACH_NODE": (1.123, 0.009, 1.069), b"LookAtNode": (1.117, -0.001, 1.024)},
}


def build_door_nif(node_name: bytes, static_shapes: List[StaticShape], moving_shapes: List[StaticShape],
                   template: dict = DOOR_TEMPLATE, bs_version: int = 173,
                   leaf_collision: Optional[bytes] = None,
                   frame_collision_blobs: Optional[List[bytes]] = None,
                   frame_collision_transforms: Optional[list] = None) -> nifmod.NifFile:
    """Door NIF laid out like the template door: root -> [frame node at the hinge position -> static shapes]
    and root -> anim root -> hinge (at the template's hinge position) -> moving shapes + attach nodes. All shape geometry is
    expected relative to the FO4 pivot, so both groups sit at the hinge position. Animated nodes carry NiStringExtraData
    "sgoKeep" like vanilla so they survive optimisation. leaf_collision (a bhkPhysicsSystem blob, hinge-local) goes on the
    node holding the moving shapes: activation ("Open") needs a body to hit.
    frame_collision_blobs are stationary bodies in the same pivot-local space,
    attached below Frame outside the animation tree. Caller must preserve openings.
    frame_collision_transforms optionally supplies (translation xyz, rotation
    row-major 3x3) per body in pivot-local space; blobs are then body-local."""
    frame_collision_blobs = list(frame_collision_blobs or [])
    import math
    identity = (1, 0, 0, 0, 1, 0, 0, 0, 1)
    transforms = list(frame_collision_transforms) if frame_collision_transforms is not None else [
        ((0.0, 0.0, 0.0), identity) for _ in frame_collision_blobs]
    if len(transforms) != len(frame_collision_blobs):
        raise ValueError("frame collision transform count must match body count")
    for translation, rotation in transforms:
        if len(translation) != 3 or len(rotation) != 9 or not all(math.isfinite(v) for v in (*translation, *rotation)):
            raise ValueError("frame collision transform must contain finite xyz and a 3x3 rotation")
        for i in range(3):
            for j in range(3):
                dot = sum(rotation[3 * i + k] * rotation[3 * j + k] for k in range(3))
                if abs(dot - (1 if i == j else 0)) > 1e-4:
                    raise ValueError("frame collision rotation must be orthonormal")
        a, b, c, d, e, g, h, j, k = rotation
        if abs(a * (e * k - g * j) - b * (d * k - g * h) + c * (d * j - e * h) - 1) > 1e-4:
            raise ValueError("frame collision rotation must preserve handedness")
    f = nifmod.NifFile(endian=1, user_version=12, bs_version=bs_version, author=b"\x00", unknown_int=0,
                       export_script=b"\x00", sf_data=b"\x7a\x00")
    s_matid = f.string_index(b"MaterialID")
    s_keep = f.string_index(b"sgoKeep")
    rot_scale = struct.pack("<9ff", 1, 0, 0, 0, 1, 0, 0, 0, 1, 1.0)

    node_rotations = {}

    def node(name: bytes, pos, keep: bool, coll: Optional[bytes] = None, rotation=None) -> int:
        i = f.add_block("NiNode", b"")                     # filled in by finish()
        extra = [f.add_block("NiStringExtraData", struct.pack("<ii", s_keep, s_keep))] if keep else []
        c = -1
        if coll is not None:
            c = f.add_block("bhkNPCollisionObject", struct.pack("<iHiI", i, 0x80, len(f.blocks) + 1, 0))
            f.add_block("bhkPhysicsSystem", struct.pack("<I", len(coll)) + coll)
        pending[i] = (f.string_index(name), extra, pos, [], c)
        if rotation is not None:
            node_rotations[i] = struct.pack("<9ff", *rotation, 1.0)
        return i

    def finish(i):
        name, extra, pos, kids, coll = pending[i]
        f.blocks[i] = (struct.pack("<iI", name, len(extra)) + struct.pack(f"<{len(extra)}i", *extra)
                       + struct.pack("<iI", -1, 0xE) + struct.pack("<3f", *pos) + node_rotations.get(i, rot_scale)
                       + struct.pack("<iI", coll, len(kids)) + struct.pack(f"<{len(kids)}i", *kids))

    def shape(s: StaticShape) -> int:
        base = len(f.blocks)
        g = BSGeometry(name_idx=f.string_index(s.name), extra_refs=[base + 1], sphere=s.sphere, box=s.box, shader=base + 2,
                       meshes=[MeshRef(s.indices_size, s.num_verts, 0x40, s.mesh_path), None, None, None])
        f.add_block("BSGeometry", build_bsgeometry(g))
        f.add_block("NiIntegerExtraData", struct.pack("<iI", s_matid, material_id(s.material_path)))
        f.add_block("BSLightingShaderProperty", struct.pack("<iIi", f.string_index(s.material_path.encode("latin-1")), 0, -1))
        return base

    pending = {}
    root = f.add_block("NiNode", b"")
    bsx = f.add_block("BSXFlags", struct.pack("<iI", f.string_index(b"BSX"), 0x0A if leaf_collision or frame_collision_blobs else 0))   # havok + complex, as vanilla doors (0x2A)
    pending[root] = (f.string_index(node_name), [bsx], (0.0, 0.0, 0.0), [], -1)
    hp = template["hinge_pos"]
    anim = node(template["anim_root"], (0.0, 0.0, 0.0), True)       # same order and nesting as the vanilla door
    pending[root][3].append(anim)
    if template.get("leaf"):
        hinge = node(template["hinge"], hp, True)
        pending[anim][3].append(hinge)
        leaf = node(template["leaf"], (0.0, 0.0, 0.0), True, leaf_collision)   # the bone the open/close animation rotates
        pending[hinge][3].append(leaf)
    else:                                         # geometry, collision and attach nodes directly on the hinge node
        hinge = leaf = node(template["hinge"], hp, True, leaf_collision)
        pending[anim][3].append(hinge)
    pending[leaf][3].extend(shape(s) for s in moving_shapes)
    for name, pos in template["hinge_children"].items():
        pending[leaf][3].append(node(name, pos, True))
    if static_shapes or frame_collision_blobs:
        frame = node(b"Frame", hp, False)
        pending[root][3].append(frame)
        pending[frame][3].extend(shape(s) for s in static_shapes)
        for i, blob in enumerate(frame_collision_blobs):
            translation, rotation = transforms[i]
            pending[frame][3].append(node(b"FrameCollision%d" % i, translation, False, blob, rotation))
    for i in pending:
        finish(i)
    f.footer = struct.pack("<II", 1, 0)
    return f


def build_object_nif(node_name: bytes, bones, bone_shapes: Dict[int, List[StaticShape]],
                     static_shapes: List[StaticShape] = (), bone_collision: Optional[Dict[int, bytes]] = None,
                     static_collision: List[bytes] = (), bs_version: int = 173) -> nifmod.NifFile:
    """A model whose parts an animation graph moves (gates, levers, puzzle rings): root -> still shapes and bodies, and
    root -> one node per rig bone, named as the bone and tagged "sgoKeep" as on vanilla doors, at the rig's rest pose.
    bones: [(name, parent index or -1, (x, y, z) metres, (x, y, z, w))], parents first; bone_shapes / bone_collision by
    bone index, in that bone's own frame. A bone's body must be keyframed (sfcollision.keyframed) or it pins its node."""
    f = nifmod.NifFile(endian=1, user_version=12, bs_version=bs_version, author=b"\x00", unknown_int=0,
                       export_script=b"\x00", sf_data=b"\x7a\x00")
    s_matid, s_keep = f.string_index(b"MaterialID"), f.string_index(b"sgoKeep")
    bone_collision = bone_collision or {}
    pending = {}

    def node(name: bytes, pos=(0.0, 0.0, 0.0), quat=(0.0, 0.0, 0.0, 1.0), keep=False, coll=None) -> int:
        i = f.add_block("NiNode", b"")                                # filled in below
        extra = [f.add_block("NiStringExtraData", struct.pack("<ii", s_keep, s_keep))] if keep else []
        c = -1
        if coll is not None:
            c = f.add_block("bhkNPCollisionObject", struct.pack("<iHiI", i, 0x80, len(f.blocks) + 1, 0))
            f.add_block("bhkPhysicsSystem", struct.pack("<I", len(coll)) + coll)
        x, y, z, w = quat
        rot = (1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
               2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
               2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y))
        pending[i] = [f.string_index(name), extra, pos, rot, c, []]
        return i

    def shape(s: StaticShape) -> int:
        base = len(f.blocks)
        g = BSGeometry(name_idx=f.string_index(s.name), extra_refs=[base + 1], sphere=s.sphere, box=s.box,
                       shader=base + 2, meshes=[MeshRef(s.indices_size, s.num_verts, 0x40, s.mesh_path), None, None, None])
        f.add_block("BSGeometry", build_bsgeometry(g))
        f.add_block("NiIntegerExtraData", struct.pack("<iI", s_matid, material_id(s.material_path)))
        f.add_block("BSLightingShaderProperty",
                    struct.pack("<iIi", f.string_index(s.material_path.encode("latin-1")), 0, -1))
        return base

    if node_name in {b[0] for b in bones}:
        raise ValueError("the model's name is also a bone's")
    root = node(node_name)
    bodies = bool(bone_collision) or bool(static_collision)
    pending[root][1].append(f.add_block("BSXFlags", struct.pack("<iI", f.string_index(b"BSX"), 0x0A if bodies else 0)))
    made = []
    for k, (name, parent, pos, quat) in enumerate(bones):
        if parent >= k:
            raise ValueError("a bone's parent must come first")
        i = node(name, pos, quat, True, bone_collision.get(k))
        pending[root if parent < 0 else made[parent]][5].append(i)
        made.append(i)
    for k, shapes in bone_shapes.items():
        pending[made[k]][5].extend(shape(s) for s in shapes)
    pending[root][5].extend(shape(s) for s in static_shapes)
    for k, blob in enumerate(static_collision):
        pending[root][5].append(node(b"Collision%d" % k, coll=blob))
    for i, (name, extra, pos, rot, coll, kids) in pending.items():
        f.blocks[i] = (struct.pack("<iI", name, len(extra)) + struct.pack(f"<{len(extra)}i", *extra)
                       + struct.pack("<iI", -1, 0xE) + struct.pack("<3f", *pos) + struct.pack("<9ff", *rot, 1.0)
                       + struct.pack("<iI", coll, len(kids)) + struct.pack(f"<{len(kids)}i", *kids))
    f.footer = struct.pack("<II", 1, 0)
    return f


def _node_transform_at(blk: bytes) -> int:
    """Byte offset of an NiNode's / BSGeometry's transform (translation 3f, rotation 9f, scale f): after the name, the
    extra data refs, the controller and the flags."""
    _, nextra = struct.unpack_from("<iI", blk, 0)
    return 8 + 4 * nextra + 8


def turned_copy(data: bytes, deg_ccw: float) -> bytes:
    """The model turned `deg_ccw` degrees about z (counter-clockwise seen from above, v' = R v): every direct child of
    the root (BSGeometry shapes, child NiNodes with their collision bodies) gets R in front of its own transform; the
    root itself is left alone, since the game sets a placed model's root to the reference's own transform (2026-11-30,
    beds made to run along x like Starfield's: docs/npc/furniture.md "Beds along x"). A model whose root carries the
    collision itself cannot be turned this way (ValueError)."""
    import math
    n = nifmod.parse(data)
    if not n.blocks or n.type_of(0) not in ("NiNode", "BSFadeNode"):
        raise ValueError("block 0 is not a node")
    root = n.blocks[0]
    if struct.unpack_from("<i", root, _node_transform_at(root) + 52)[0] != -1:
        raise ValueError("the root node carries the collision: not turnable by its children")
    c, s = math.cos(math.radians(deg_ccw)), math.sin(math.radians(deg_ccw))
    rz = (c, -s, 0.0, s, c, 0.0, 0.0, 0.0, 1.0)

    def turn(t, r):
        t2 = tuple(sum(rz[3 * a + k] * t[k] for k in range(3)) for a in range(3))
        r2 = tuple(sum(rz[3 * a + k] * r[3 * k + b] for k in range(3)) for a in range(3) for b in range(3))
        return t2, r2
    for i in nifmod.node_children(n, 0):
        typ = n.type_of(i)
        if typ == "BSGeometry":
            g = parse_bsgeometry(n.blocks[i])
            g.translation, g.rotation = turn(g.translation, g.rotation)
            n.blocks[i] = build_bsgeometry(g)
        elif typ.endswith("Node"):
            b = n.blocks[i]
            p = _node_transform_at(b)
            t, r = turn(struct.unpack_from("<3f", b, p), struct.unpack_from("<9f", b, p + 12))
            n.blocks[i] = b[:p] + struct.pack("<3f9f", *t, *r) + b[p + 48:]
        else:
            raise ValueError(f"root child {i} is a {typ}: not turned")
    return nifmod.serialize(n)


def turned_bounds(bounds, deg_ccw: float):
    """[[min], [max]] of a box turned `deg_ccw` about z (its eight corners turned, then boxed again)."""
    import math
    c, s = math.cos(math.radians(deg_ccw)), math.sin(math.radians(deg_ccw))
    (x0, y0, z0), (x1, y1, z1) = bounds
    pts = [(c * x - s * y, s * x + c * y) for x in (x0, x1) for y in (y0, y1)]
    return [[round(min(p[0] for p in pts), 4), round(min(p[1] for p in pts), 4), z0],
            [round(max(p[0] for p in pts), 4), round(max(p[1] for p in pts), 4), z1]]
