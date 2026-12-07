"""Fallout 4 .bgsm material + textures -> Starfield .mat + converted DDS files (spike S3, fidelity tier T2).

The Starfield `.mat` is a component database in JSON. We clone a vanilla single-layer PBR material read from the user's own
Creation Kit install (`Tools/ContentResources.zip`, never committed), re-point its three texture slots, set a white tint and
give every object it defines a new ID so it cannot clash with the vanilla material it was cloned from.
"""
import json
import struct
import zipfile
import zlib
from dataclasses import dataclass
from typing import Dict, Optional

TEMPLATE_MAT = "Materials/Common/Metal/MetalIronCast01.mat"      # inside ContentResources.zip
TEMPLATE_TEXTURES = {   # the three texture slots of that template (as written in the file)
    "Albedo": "Data\\Textures\\Common\\stone\\StoneMarblePolished02_color.DDS",
    "Normal": "Data\\Textures\\Common\\Concrete\\ConcretePlain02_normal.DDS",
    "Roughness": "Data\\Textures\\Common\\Concrete\\ConcretePlain02_rough.DDS",
}


@dataclass
class Bgsm:
    version: int
    tile_u: bool
    tile_v: bool
    uv_offset: tuple
    uv_scale: tuple
    diffuse: str
    normal: str
    smooth_spec: str
    greyscale: str
    envmap: str
    glow: str
    alpha_blend: bool = False      # header byte 32: alpha blending (overlay shells, glass)
    alpha_test: bool = False       # header byte 42
    alpha_ref: int = 128           # header byte 41: alpha-test reference (0..255)
    decal: bool = False            # header byte 47
    two_sided: bool = False        # header byte 48
    smoothness: float = 1.0        # scales the spec map's gloss channel (v2: 32 bytes after the 9 texture strings)
    spec_mult: float = 1.0


def parse_bgsm(d: bytes) -> Bgsm:
    if d[:4] != b"BGSM":
        raise ValueError("not a BGSM file")
    version, tiles = struct.unpack_from("<II", d, 4)
    uo, vo, us, vs = struct.unpack_from("<4f", d, 12)
    # the texture block starts at the first length-prefixed string that ends in .dds/.tga (before it: flags/floats)
    start = None
    for off in range(8, len(d) - 8):
        ln, = struct.unpack_from("<I", d, off)
        if 4 < ln < 260 and off + 4 + ln <= len(d) and d[off + 3 + ln] == 0 \
                and d[off + 4:off + 3 + ln].lower().endswith((b".dds", b".tga")):
            start = off
            break
    if start is None:
        raise ValueError("no texture paths found")
    out, pos = [], start
    for _ in range(6):                      # missing trailing strings (short decal/label materials) read as ""
        if pos + 4 > len(d):
            out.append("")
            continue
        ln, = struct.unpack_from("<I", d, pos)
        if ln > 512 or pos + 4 + ln > len(d):
            out.append("")
            pos = len(d)
            continue
        out.append(d[pos + 4:pos + 4 + ln].rstrip(b"\0").decode("latin-1"))
        pos += 4 + ln
    # v2 stores 9 texture strings; the lighting block after them holds specular mult (+28) and smoothness (+32),
    # verified on PatioFurniture.BGSM (rim power 2.0, rolloff 0.3, spec colour 1,1,1, mult 0.8, smoothness 1.0, fresnel 5.0)
    smooth, mult = 1.0, 1.0
    if version == 2:
        q = start
        for _ in range(9):
            if q + 4 > len(d):
                break
            ln, = struct.unpack_from("<I", d, q)
            q += 4 + ln
        if q + 36 <= len(d):
            mult, smooth = struct.unpack_from("<ff", d, q + 28)
            if not (0.0 <= smooth <= 1.0):
                smooth = 1.0
            if not (0.0 <= mult <= 100.0):
                mult = 1.0
    flags = d[32], d[42], d[47], d[48]
    return Bgsm(version, bool(tiles & 2), bool(tiles & 1), (uo, vo), (us, vs), *out,
                alpha_blend=bool(flags[0]), alpha_test=bool(flags[1]), decal=bool(flags[2]), two_sided=bool(flags[3]),
                smoothness=smooth, spec_mult=mult, alpha_ref=d[41])


def read_template(content_resources_zip: str) -> dict:
    with zipfile.ZipFile(content_resources_zip) as z:
        name = next(n for n in z.namelist() if n.lower() == TEMPLATE_MAT.lower())
        return json.loads(z.read(name).decode("utf-8-sig"))


def _new_id(old: str, salt: str) -> str:
    a, b, c = old[4:].split(":")
    return f"res:{zlib.crc32((salt + old).encode()) & 0xFFFFFFFF:08X}:{b}:{c}"


METALNESS_SLOT = 4      # MRTextureFile / TextureReplacement index: 0 albedo, 1 normal, 2 opacity, 3 roughness, 4 metalness, 5 AO


def retextured(template: dict, salt: str, swap, require: bool = True) -> dict:
    """A copy of a vanilla .mat (dict) as a material of its own: every object id remapped (_new_id with salt), vanilla
    parents kept, and each texture path for which swap(path) returns a new one replaced (2026-11-30: the hands
    material in a wearer's skin tone, an eye material with a coloured sclera). Raises ValueError when nothing was
    swapped."""
    mat = json.loads(json.dumps(template))
    remap = {o["ID"]: _new_id(o["ID"], salt) for o in mat.get("Objects", []) if "ID" in o}
    done = [0]

    def walk(x):
        if isinstance(x, dict):
            return {k: (v if k == "Parent" else walk(v)) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, str):
            if x in remap:
                return remap[x]
            if x.lower().endswith(".dds"):
                new = swap(x)
                if new is not None:
                    done[0] += 1
                    return new
        return x
    mat = walk(mat)
    if require and not done[0]:
        raise ValueError(f"{salt}: no texture swapped")
    return mat


def _num(v: float) -> str:
    return f"{v:g}"


def build_mat(template: dict, name: str, albedo: str, normal: str, rough: str,
              tint=(1.0, 1.0, 1.0, 0.0), metalness: float = 0.0, opacity: str = None, alpha_threshold: float = 0.5) -> dict:
    """tint: x, y, z = colour, w = how strongly the tint replaces the albedo texture (1.0 = flat colour, texture
    ignored; measured in game). 0 keeps the converted texture as is."""
    """Return a new .mat dict. Texture arguments are game paths like 'Data\\Textures\\...\\x_color.dds'."""
    mat = json.loads(json.dumps(template))
    defined = {o["ID"] for o in mat["Objects"] if "ID" in o}
    remap = {i: _new_id(i, name) for i in defined}
    repl = {TEMPLATE_TEXTURES["Albedo"]: albedo, TEMPLATE_TEXTURES["Normal"]: normal, TEMPLATE_TEXTURES["Roughness"]: rough}

    def walk(x):
        if isinstance(x, dict):
            for k, v in list(x.items()):
                if k == "Parent":
                    continue                        # class ids / vanilla parents stay as they are
                x[k] = walk(v)
            if x.get("Type") == "BSComponentDB::CTName" and "Name" in x.get("Data", {}):
                x["Data"]["Name"] = x["Data"]["Name"].replace("MetalIronCast01", name)
            return x
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, str):
            return remap.get(x, repl.get(x, x))
        return x

    mat = walk(mat)
    for o in mat["Objects"]:                        # base colour tint of the material object
        for c in o.get("Components", []):
            if c.get("Type") == "BSMaterial::Color" and "Value" in c.get("Data", {}) and c.get("Index") == 0 \
                    and "Edges" in o and any(cc.get("Type") == "BSMaterial::TextureSetID" for cc in o["Components"]):
                d = c["Data"]["Value"]["Data"]
                d["x"], d["y"], d["z"], d["w"] = (str(tint[0]), str(tint[1]), str(tint[2]), str(tint[3]))
            # texture slot 4 = metalness; the iron template enables a constant 1.0 there (fully metal), which the engine uses
            # regardless of the Summary block below
            if c.get("Type") == "BSMaterial::TextureReplacement" and c.get("Index") == METALNESS_SLOT:
                d = c["Data"]["Color"]["Data"]["Value"]["Data"]
                d["x"] = d["y"] = d["z"] = _num(metalness)
    if opacity:                                    # alpha-tested cutout: opacity texture in slot 2 + alpha settings on the root
        for o in mat["Objects"]:
            comps = o.get("Components", [])
            if any(c.get("Type") == "BSMaterial::MRTextureFile" for c in comps):
                comps.append({"Data": {"FileName": opacity}, "Index": 2, "Type": "BSMaterial::MRTextureFile", "Version": 1})
            if "ID" not in o and any(c.get("Type") == "BSMaterial::LayerID" for c in comps):
                comps.append({"Data": {"AlphaTestThreshold": f"{alpha_threshold:.3f}", "HasOpacity": "true"}, "Index": 0,
                              "Type": "BSMaterial::AlphaSettingsComponent"})
    layer = mat["Summary"]["Layer1"]
    layer["Tint"] = {"w": tint[3], "x": tint[0], "y": tint[1], "z": tint[2]}
    m = layer["Textures"]["Metalness"]
    m["Replacement"] = {"w": 1, "x": metalness, "y": metalness, "z": metalness}
    m["UseReplacement"] = True
    return mat


GLASS_TEMPLATE_MAT = "Materials/SetDressing/Outpost/Mine/OPMineMaskBox01Glass.mat"   # 1LayerEffectGlassNoFrost, own textures
DECAL_TEMPLATE_MAT = "Materials/Architecture/City/Akila/Decal/AKDecalPrintedTechWall01.mat"   # 1LayerStandardDecal, albedo/normal/rough/opacity


def parse_bgem_textures(d: bytes):
    """FO4 effect material (.bgem): return (base, normal) texture paths. Strings follow the header in the order base, greyscale,
    envmap, normal, envmap mask, ... (length-prefixed). Found the same way as in parse_bgsm."""
    if d[:4] != b"BGEM":
        raise ValueError("not a BGEM file")
    start = None
    for off in range(8, len(d) - 8):
        ln, = struct.unpack_from("<I", d, off)
        if 4 < ln < 260 and off + 4 + ln <= len(d) and d[off + 3 + ln] == 0 \
                and d[off + 4:off + 3 + ln].lower().endswith((b".dds", b".tga")):
            start = off
            break
    if start is None:
        raise ValueError("no texture paths found")
    out, pos = [], start
    for _ in range(5):
        if pos + 4 > len(d):
            out.append("")
            continue
        ln, = struct.unpack_from("<I", d, pos)
        if ln > 512 or pos + 4 + ln > len(d):
            out.append("")
            pos = len(d)
            continue
        out.append(d[pos + 4:pos + 4 + ln].rstrip(b"\0").decode("latin-1"))
        pos += 4 + ln
    return out[0], out[3]


def read_template_path(content_resources_zip: str, path: str) -> dict:
    with zipfile.ZipFile(content_resources_zip) as z:
        name = next(n for n in z.namelist() if n.lower() == path.lower())
        return json.loads(z.read(name).decode("utf-8-sig"))


def build_from_template(template: dict, name: str, files: dict, opacity_value: float = None) -> dict:
    """Clone any single-layer vanilla material: every texture path the template's Summary names under Albedo / Normal /
    Roughness / ... is replaced by files[slot] (slots not given keep the template's file), object IDs are remapped (as in
    build_mat) and, for glass, the opacity replacement value is set."""
    old_layer = template["Summary"]["Layer1"]["Textures"]
    repl = {old_layer[k]["File"]: v for k, v in files.items() if k in old_layer and old_layer[k].get("File")}
    mat = json.loads(json.dumps(template))
    defined = {o["ID"] for o in mat["Objects"] if "ID" in o}
    remap = {i: _new_id(i, name) for i in defined}

    def walk(x):
        if isinstance(x, dict):
            for k, v in list(x.items()):
                if k != "Parent":
                    x[k] = walk(v)
            return x
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, str):
            return remap.get(x, repl.get(x, x))
        return x
    mat = walk(mat)
    for o in mat["Objects"]:
        for c in o.get("Components", []):
            if c.get("Type") == "BSComponentDB::CTName" and o is mat["Objects"][0]:
                c["Data"]["Name"] = name
    if opacity_value is not None:
        op = mat["Summary"]["Layer1"]["Textures"].get("Opacity")
        if op:
            op["Replacement"] = {"w": 1, "x": opacity_value, "y": opacity_value, "z": opacity_value}
        for o in mat["Objects"]:
            for c in o.get("Components", []):
                if c.get("Type") == "BSMaterial::TextureReplacement" and c.get("Index") == 2:
                    c["Data"]["Color"]["Data"]["Value"]["Data"].update(
                        {"x": str(opacity_value), "y": str(opacity_value), "z": str(opacity_value)})
    return mat


# Snow on up-facing surfaces (2026-11-25, Skyrim's directional snow materials): vanilla's own snow-on-rock material,
# 2LayerStandard with layer 2 (snow) blended over layer 1 by the vertex colour (Summary: Blender "VertexAlpha": true,
# "VertexColorChannel": "Red", BlendMode PositionContrast, a snow height map as BlendMask; "UseVertexColorAsTint":
# false). Layer 1 gets the object's own maps.
SNOW_TEMPLATE_MAT = "Materials/Landscape/Caves/Smooth/CaveSmoothSnow01.mat"
SNOW_BASE_SLOTS = (0, 1, 3, 5, 6)          # colour, normal, roughness, AO, height (the template's layer 1 fills these)


def _objects_by_id(mat: dict) -> dict:
    return {o["ID"]: o for o in mat["Objects"] if "ID" in o}


def _ref(obj: dict, comp_type: str, index: int = 0):
    return next((c["Data"]["ID"] for c in obj.get("Components", [])
                 if c.get("Type") == comp_type and c.get("Index", 0) == index), None)


def _set_layer(objs: dict, layer: dict, files: dict, uv_scale: float):
    """A layer's own texture files (replacing what it inherits) and UV scale."""
    material = objs[_ref(layer, "BSMaterial::MaterialID")]
    texset = objs[_ref(material, "BSMaterial::TextureSetID")]
    texset["Components"] = [c for c in texset.get("Components", []) if c.get("Type") not in
                            ("BSMaterial::MRTextureFile", "BSMaterial::TextureReplacement")]
    for slot in sorted(files):
        texset["Components"].append({"Data": {"FileName": files[slot]}, "Index": slot,
                                     "Type": "BSMaterial::MRTextureFile", "Version": 2})
    uv = objs.get(_ref(layer, "BSMaterial::UVStreamID"))
    for c in (uv or {}).get("Components", []):
        if c.get("Type") == "BSMaterial::Scale":
            c["Data"]["Value"]["Data"].update({"x": _num(uv_scale), "y": _num(uv_scale)})


def build_snow_mat(template: dict, name: str, base_files: dict, uv_scale: float = 1.0,
                   snow_files: dict = None, snow_uv_scale: float = None) -> dict:
    """A two-layer snow material from SNOW_TEMPLATE_MAT: base_files {slot: game path} for layer 1 (slots
    SNOW_BASE_SLOTS: colour, normal, roughness, AO, height) replace what the template's layer 1 inherits; layer 1's UV
    scale is set to uv_scale (the template tiles its rock 3x). snow_files (same slots) and snow_uv_scale do the same
    for layer 2, the snow (2026-11-25: Skyrim's Snow01 instead of vanilla's; None keeps vanilla's). The blender stays
    vanilla. The template's distant LOD material is rebuilt on our snow layer (add_lod_material: without it the
    objects drew glossy black from afar, owner 2026-12-07). Object IDs are remapped as in
    build_from_template."""
    for files, what in ((base_files, "base"), (snow_files or {s: "" for s in SNOW_BASE_SLOTS}, "snow")):
        missing = [s for s in SNOW_BASE_SLOTS if s not in files]
        if missing:
            raise ValueError(f"snow material {name}: no {what} file for slots {missing}")
    mat = build_from_template(template, name, {})
    mat.pop("Filename", None)                    # the template's own path; our working materials carry none
    objs = _objects_by_id(mat)
    root = mat["Objects"][0]
    root["Components"] = [c for c in root["Components"] if c.get("Type") != "BSMaterial::LODMaterialID"]
    _set_layer(objs, objs[_ref(root, "BSMaterial::LayerID", 0)], base_files, uv_scale)
    if snow_files:
        snow = objs[_ref(root, "BSMaterial::LayerID", 1)]
        _set_layer(objs, snow, snow_files, snow_uv_scale if snow_uv_scale is not None else 3.0)
    keep, todo = set(), [root]                   # drop what only the removed LOD material reached
    while todo:
        o = todo.pop()
        for c in o.get("Components", []):
            i = (c.get("Data") or {}).get("ID")
            if i in objs and i not in keep:
                keep.add(i)
                todo.append(objs[i])
    mat["Objects"] = [root] + [o for o in mat["Objects"][1:] if o.get("ID") in keep]
    add_lod_material(mat, template)              # the far material back, inheriting our snow layer (2026-12-07)
    return mat


def add_lod_material(mat: dict, template: dict) -> bool:
    """Give a build_snow_mat material the template's distant material back (2026-12-07, test: snow rocks glossy black
    from afar). Vanilla CaveSmoothSnow01 names a one-layer material (CaveSmoothSnow01_VeryLow, root LODMaterialID
    index 2) whose layer, material, texture set and UV stream are children of its own snow layer's; build_snow_mat
    dropped it. Copies those objects from the template with IDs remapped as build_from_template remapped the rest
    (_new_id with the material's name), parents included, so the far material inherits this material's snow layer
    (Skyrim's Snow01, its UV scale). Returns False when the material already has one. Raises ValueError when the
    material's objects are not the template's remapped ones."""
    root = mat["Objects"][0]
    if any(c.get("Type") == "BSMaterial::LODMaterialID" for c in root["Components"]):
        return False
    name = next(c["Data"]["Name"] for c in root["Components"] if c.get("Type") == "BSComponentDB::CTName")
    troot = template["Objects"][0]
    tname = next(c["Data"]["Name"] for c in troot["Components"] if c.get("Type") == "BSComponentDB::CTName")
    lod_ref = next(c for c in troot["Components"] if c.get("Type") == "BSMaterial::LODMaterialID")
    tobjs = _objects_by_id(template)
    keep, todo = [], [lod_ref["Data"]["ID"]]   # the far material and what it reaches through IDs and parents
    while todo:
        i = todo.pop()
        if i in keep or i not in tobjs:
            continue
        keep.append(i)
        o = tobjs[i]
        todo += [(c.get("Data") or {}).get("ID") for c in o.get("Components", [])]
    near = {i for i in tobjs if i not in keep}
    remap = {i: _new_id(i, name) for i in tobjs}
    have = {o.get("ID") for o in mat["Objects"]}
    for i in keep:
        p = tobjs[i].get("Parent")
        if p in near and remap[p] not in have:
            raise ValueError(f"{name}: no object {remap[p]} (template {p}) for the far material to inherit")

    def walk(x):
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return remap.get(x, x) if isinstance(x, str) else x
    new = [walk(tobjs[i]) for i in keep]
    for o in new:
        for c in o.get("Components", []):
            if c.get("Type") == "BSComponentDB::CTName":
                c["Data"]["Name"] = c["Data"]["Name"].replace(tname, name, 1)
    root["Components"].append(walk(lod_ref))
    mat["Objects"] += new
    return True


ROOT = "Data\\Materials\\Layered\\Root\\"


def _rid(name: str, role: str) -> str:
    return f"res:{zlib.crc32((name + '|' + role).encode()) & 0xFFFFFFFF:08X}:{zlib.crc32(name.encode()) & 0xFFFFFF:08X}:A487E721"


def build_mat_standalone(name: str, albedo: str, normal: str, rough: str, tint=(1.0, 1.0, 1.0, 0.0)) -> dict:
    """A single-layer material built from scratch like the Creation Kit's own test materials (TestQA1.mat): every object
    parents the generic Root classes, nothing inherits from a vanilla material, so no vanilla texture can leak through."""
    L, U, M, T = (_rid(name, r) for r in ("layer", "uv", "material", "textureset"))
    def obj(components, parent, outer=None, oid=None):
        o = {"Components": components,
             "Edges": [{"EdgeIndex": 0, "To": ROOT + parent, "Type": "BSMaterial::MaterialParent"}]}
        if outer:
            o["Edges"].append({"EdgeIndex": 0, "To": outer, "Type": "BSComponentDB2::OuterEdge"})
        if oid:
            o["ID"] = oid
        return o
    ctn = lambda n: {"Data": {"Name": n}, "Index": 0, "Type": "BSComponentDB::CTName"}  # noqa: E731
    tex = lambda i, f: {"Data": {"FileName": f}, "Index": i, "Type": "BSMaterial::MRTextureFile", "Version": 1}  # noqa: E731
    colour = {"Data": {"Value": {"Data": {"w": str(tint[3]), "x": str(tint[0]), "y": str(tint[1]), "z": str(tint[2])},
                                 "Type": "XMFLOAT4"}}, "Index": 0, "Type": "BSMaterial::Color"}
    return {"Objects": [
        obj([ctn(name), {"Data": {"ID": L}, "Index": 0, "Type": "BSMaterial::LayerID"}], "LayeredMaterials.mat"),
        obj([ctn(name + "_Layer1"), {"Data": {"ID": M}, "Index": 0, "Type": "BSMaterial::MaterialID"},
             {"Data": {"ID": U}, "Index": 0, "Type": "BSMaterial::UVStreamID"}], "Layers.mat", "<this>", L),
        obj([ctn(name + "_UVStream1")], "UVStreams.mat", L, U),
        obj([ctn(name + "_Material1"), {"Data": {"ID": T}, "Index": 0, "Type": "BSMaterial::TextureSetID", "Version": 1},
             colour], "Materials.mat", L, M),
        obj([ctn(name + "_TextureSet1"), tex(0, albedo), tex(1, normal), tex(3, rough)], "TextureSets.mat", M, T),
    ], "Version": 1}


# Starfield's hair shader (read from IDG Elegant Hair Collection's one custom hair material, Nexus 17706, owner upload
# 2026-11-02; its hairs otherwise use the vanilla hair materials): ShaderModel "Hair1Layer", alpha from an opacity map,
# BSMaterial::HairSettingsComponent (dithered edges, light transmission, depth offset), texture slots 0 albedo,
# 2 opacity, 5 ambient occlusion, 12 depth offset, 20 hair ID. Values as in that material.
HAIR_SETTINGS = {"DiffuseTransmissionScale": "0.675", "DitherScale": "1", "EdgeMaskMin": "0.5", "Enabled": "true",
                 "IndirectSpecularTransmissionScale": "0.05", "MaxDepthOffset": "0.01", "Roughness": "0.5125"}
HAIR_SLOTS = {"Albedo": 0, "Opacity": 2, "AmbientOcclusion": 5, "DepthOffset": 12, "HairID": 20}


def build_hair_mat(name: str, files: dict, settings: dict = None) -> dict:
    """A hair material built from scratch in the layout of the game's own (objects parented by 'Parent' to the Root
    classes, linked by OuterEdge): Hair1Layer shader, HairSettingsComponent, the files {slot name in HAIR_SLOTS: game
    path}. Albedo and Opacity are required."""
    for k in ("Albedo", "Opacity"):
        if not files.get(k):
            raise ValueError(f"hair material {name}: no {k} texture")
    L, U, M, T = (_rid(name, r) for r in ("layer", "uv", "material", "textureset"))
    ctn = lambda n: {"Data": {"Name": n}, "Index": 0, "Type": "BSComponentDB::CTName"}  # noqa: E731
    edge = lambda to: [{"EdgeIndex": 0, "To": to, "Type": "BSComponentDB2::OuterEdge"}]  # noqa: E731
    tex = [{"Data": {"FileName": files[k]}, "Index": i, "Type": "BSMaterial::MRTextureFile", "Version": 2}
           for k, i in HAIR_SLOTS.items() if files.get(k)]
    root = [ctn(name), {"Data": {"ID": L}, "Index": 0, "Type": "BSMaterial::LayerID"},
            {"Data": {"HasOpacity": "true"}, "Index": 0, "Type": "BSMaterial::AlphaSettingsComponent"},
            {"Data": {"FileName": "Hair1Layer"}, "Index": 0, "Type": "BSMaterial::ShaderModelComponent"},
            {"Data": dict(HAIR_SETTINGS, **(settings or {})), "Index": 0, "Type": "BSMaterial::HairSettingsComponent"}]
    return {"Filename": "", "Objects": [
        {"Components": root, "Parent": ROOT + "LayeredMaterials.mat"},
        {"Components": [ctn(name + "_Layer1"), {"Data": {"ID": M}, "Index": 0, "Type": "BSMaterial::MaterialID"},
                        {"Data": {"ID": U}, "Index": 0, "Type": "BSMaterial::UVStreamID"}],
         "Edges": edge("<this>"), "ID": L, "Parent": ROOT + "Layers.mat"},
        {"Components": [ctn(name + "_Material1"),
                        {"Data": {"ID": T}, "Index": 0, "Type": "BSMaterial::TextureSetID", "Version": 3}],
         "Edges": edge(L), "ID": M, "Parent": ROOT + "Materials.mat"},
        {"Components": [ctn(name + "_TextureSet1"),
                        {"Data": {"DisableMipBiasHint": "false"}, "Index": 0, "Type": "BSMaterial::MipBiasSetting"}] + tex,
         "Edges": edge(M), "ID": T, "Parent": ROOT + "TextureSets.mat"},
        {"Components": [ctn(name + "_UVStreamA")], "Edges": edge(L), "ID": U, "Parent": ROOT + "UVStreams.mat"},
    ], "Version": 1}


# Starfield's lit + emissive single-layer shader model (2026-11-29, the owner's ContentResources.zip; verified):
# Materials/Layered/ShaderModels/ColorEmissive.mat (ShaderModelComponent "ColorEmissive", EmissiveSettingsComponent
# enabled) is the parent of 554 vanilla materials, 317 of them with an emissive texture in slot 7 (e.g.
# ModelA_Indutrial_crates.mat: colour / normal / rough / metal / AO in slots 0 1 3 4 5, emissive in 7, the shader
# model's white slot-7 replacement switched off, EmittanceSettings LuminousEmittance 500, clip 0, exposure offset 0).
# Vanilla _emissive.dds textures are BC1_UNORM_SRGB (151 of 151 sampled from Starfield - Textures*.ba2). Emission is
# emissive texture x EmissiveTint x LuminousEmittance; 308 of 310 vanilla materials that set AdaptiveEmittance set it
# true, the shader model's default is false (fixed brightness, the eye adapting around it).
EMISSIVE_SHADER_MODEL = "Data\\Materials\\Layered\\ShaderModels\\ColorEmissive.mat"
EMISSIVE_SHADER_MAT = "Materials/Layered/ShaderModels/ColorEmissive.mat"      # inside ContentResources.zip
EMISSIVE_SLOT = 7
_ROOT_CLASSES = ("Layers.mat", "Materials.mat", "TextureSets.mat", "UVStreams.mat", "Blenders.mat")


def shader_model_parents(shader_model: dict) -> dict:
    """{root class file name (Layers.mat, ...): ID of the shader model's object of that class}: the parents a material
    made from the shader model gives its own objects (as vanilla children of ColorEmissive.mat do)."""
    out = {}
    for o in shader_model.get("Objects", []):
        cls = (o.get("Parent") or "").replace("/", "\\").split("\\")[-1]
        if "ID" in o and cls in _ROOT_CLASSES and cls not in out:
            out[cls] = o["ID"]
    missing = [c for c in _ROOT_CLASSES if c not in out]
    if missing:
        raise ValueError(f"shader model has no {missing} object")
    return out


def _colour(rgb, w=1.0) -> dict:
    return {"Data": {"Value": {"Data": {"w": _num(w), "x": _num(rgb[0]), "y": _num(rgb[1]), "z": _num(rgb[2])},
                               "Type": "XMFLOAT4"}}, "Type": "BSMaterial::Color", "Version": 1}


def build_emissive_mat(shader_model: dict, name: str, files: dict, tint, emittance: float,
                       opacity: str = None, alpha_threshold: float = 0.5, metalness: float = 0.0,
                       adaptive: bool = False) -> dict:
    """A lit single-layer material that glows, in the layout of vanilla's ColorEmissive children
    (ModelA_Indutrial_crates.mat): root parented to the ColorEmissive shader model, its layer / material / texture set /
    UV stream / blender parented to the shader model's own (shader_model: ColorEmissive.mat as read from
    ContentResources.zip). files: game paths for "Albedo", "Normal", "Roughness", "Emissive". tint: linear RGB
    (EmissiveTint), emittance: LuminousEmittance, fixed (adaptive False) unless asked. opacity: an alpha-test cutout.
    Metalness is a constant (texture replacement), as build_mat does."""
    for k in ("Albedo", "Normal", "Roughness", "Emissive"):
        if not files.get(k):
            raise ValueError(f"emissive material {name}: no {k} texture")
    par = shader_model_parents(shader_model)
    L, U, M, T, B = (_rid(name, r) for r in ("layer", "uv", "material", "textureset", "blender"))
    ctn = lambda n: {"Data": {"Name": n}, "Index": 0, "Type": "BSComponentDB::CTName"}  # noqa: E731
    edge = lambda to: [{"EdgeIndex": 0, "To": to, "Type": "BSComponentDB2::OuterEdge"}]  # noqa: E731
    tex = lambda i, f: {"Data": {"FileName": f}, "Index": i, "Type": "BSMaterial::MRTextureFile", "Version": 2}  # noqa
    emit = {"AdaptiveEmittance": "true" if adaptive else "false", "EmissiveClipThreshold": "0",
            "EmissiveTint": _colour(tint), "ExposureOffset": "0", "LuminousEmittance": f"{emittance:.4g}"}
    root = [ctn(name), {"Data": {"ID": B}, "Index": 0, "Type": "BSMaterial::BlenderID"},
            {"Data": {"ID": L}, "Index": 0, "Type": "BSMaterial::LayerID"},
            {"Data": {"Enabled": "true", "Settings": {"Data": emit, "Type": "BSMaterial::EmittanceSettings"}},
             "Index": 0, "Type": "BSMaterial::EmissiveSettingsComponent", "Version": 1}]
    if opacity:
        root.append({"Data": {"AlphaTestThreshold": f"{alpha_threshold:.3f}", "HasOpacity": "true"}, "Index": 0,
                     "Type": "BSMaterial::AlphaSettingsComponent"})
    slots = [tex(0, files["Albedo"]), tex(1, files["Normal"])] + ([tex(2, opacity)] if opacity else []) + \
        [tex(3, files["Roughness"]), tex(EMISSIVE_SLOT, files["Emissive"])]
    texset = [ctn(name + "_TextureSet1"),
              {"Data": {"Color": _colour((0, 0, 0)), "Enabled": "false"}, "Index": EMISSIVE_SLOT,
               "Type": "BSMaterial::TextureReplacement"},
              {"Data": {"Color": _colour((metalness,) * 3), "Enabled": "true"}, "Index": METALNESS_SLOT,
               "Type": "BSMaterial::TextureReplacement"}] + slots
    return {"Filename": "", "Objects": [
        {"Components": root, "Parent": EMISSIVE_SHADER_MODEL},
        {"Components": [ctn(name + "_Layer1"), {"Data": {"ID": M}, "Index": 0, "Type": "BSMaterial::MaterialID"},
                        {"Data": {"ID": U}, "Index": 0, "Type": "BSMaterial::UVStreamID"}],
         "Edges": edge("<this>"), "ID": L, "Parent": par["Layers.mat"]},
        {"Components": [ctn(name + "_Material1"),
                        {"Data": {"ID": T}, "Index": 0, "Type": "BSMaterial::TextureSetID", "Version": 3}],
         "Edges": edge(L), "ID": M, "Parent": par["Materials.mat"]},
        {"Components": texset, "Edges": edge(M), "ID": T, "Parent": par["TextureSets.mat"]},
        {"Components": [ctn(name + "_UVStream1")], "Edges": edge(L), "ID": U, "Parent": par["UVStreams.mat"]},
        {"Components": [ctn(name + "_Blender1")], "Edges": edge("<this>"), "ID": B, "Parent": par["Blenders.mat"]},
    ], "Version": 1}


def mat_texture_files(mat: dict) -> dict:
    """{slot index: file} of every MRTextureFile in a material (the last one wins), and the alpha-test threshold
    (key "alpha_threshold", None when the material has no AlphaSettingsComponent with HasOpacity)."""
    out = {"alpha_threshold": None}
    for o in mat.get("Objects", []):
        for c in o.get("Components", []):
            if c.get("Type") == "BSMaterial::MRTextureFile":
                out[c.get("Index", 0)] = c["Data"]["FileName"]
            elif c.get("Type") == "BSMaterial::AlphaSettingsComponent" and c["Data"].get("HasOpacity") == "true":
                out["alpha_threshold"] = float(c["Data"].get("AlphaTestThreshold", 0.5))
    return out


def _curve(controls, seconds: float) -> dict:
    return {"Data": {"Controls": {"Data": [{"Data": {"Input": _num(i), "Value": _num(v)}, "Type": "BSFloatCurve::Control"}
                                           for i, v in controls] or None,
                                  "ElementType": "BSFloatCurve::Control", "Type": "<collection>"},
                     "DefaultValue": "0", "Edge": "Clamp", "InputDistance": _num(seconds), "MaxInput": _num(seconds),
                     "MaxValue": "1", "MinInput": "0", "MinValue": "0", "Type": "Linear"}, "Type": "BSFloatCurve"}


def add_uv_scroll(mat: dict, seconds: float, dx: float = 0.0, dy: float = 1.0) -> bool:
    """Scroll the first layer's UV stream by (dx, dy) every `seconds`, looping (2026-12-07, river LOD). Built like
    vanilla NATerminalSignage02_Animated01.mat (ContentResources): a BSBind::DirectoryComponent (Version 2) naming the
    stream's Offset ("OffsetUVStreamA", MaterialUVStreamPropertyNode) and a BSBind::ControllerComponent with a looping
    Float2DCurveController on it, both on the root object. Every texture of the layer moves. Returns False when the
    root already has a controller component."""
    root = mat["Objects"][0]
    if any(c.get("Type", "").startswith("BSBind::") for c in root["Components"]):
        return False
    objs = _objects_by_id(mat)
    layer = objs[next(c["Data"]["ID"] for c in root["Components"] if c.get("Type") == "BSMaterial::LayerID")]
    stream = next(c["Data"]["ID"] for c in layer["Components"] if c.get("Type") == "BSMaterial::UVStreamID")
    key = "OffsetUVStreamA"
    node = {"Data": {"Data": {"BindingType": "Offset", "Name": key,
                              "StreamID": {"Data": {"ID": stream}, "Type": "BSMaterial::UVStreamID"}},
                     "Type": "BSMaterialBinding::MaterialUVStreamPropertyNode"}, "Type": "<ref>"}
    directory = {"Data": {"upDir": {"Data": {"Data": {"Children": {
        "Data": [{"Data": {"Key": key, "Value": node}, "Type": "StdMapType::Pair"}],
        "ElementType": "StdMapType::Pair", "Type": "<collection>"}, "Name": ""}, "Type": "BSBind::Directory"},
        "Type": "<ref>"}}, "Index": 0, "Type": "BSBind::DirectoryComponent", "Version": 2}
    axis = lambda d: _curve([(0, 0), (seconds, d)] if d else [], seconds)  # noqa: E731
    controller = {"Data": {"Data": {"Curve": {"Data": {"XCurve": axis(dx), "YCurve": axis(dy)}, "Type": "BSFloat2DCurve"},
                                    "Loop": "true", "Mask": "X;Y"}, "Type": "BSBind::Float2DCurveController"},
                  "Type": "<ref>"}
    mapping = {"Data": {"Address": {"Data": {"Path": {"Data": [key], "ElementType": "BSFixedString",
                                                      "Type": "<collection>"}}, "Type": "BSBind::Address"},
                        "Controller": controller}, "Type": "BSBind::Controllers::Mapping"}
    controllers = {"Data": {"upControllers": {"Data": {"Data": {"MappingsA": {
        "Data": [mapping], "ElementType": "BSBind::Controllers::Mapping", "Type": "<collection>"}},
        "Type": "BSBind::Controllers"}, "Type": "<ref>"}}, "Index": 0, "Type": "BSBind::ControllerComponent"}
    i = 1 if root["Components"] and root["Components"][0].get("Type") == "BSComponentDB::CTName" else 0
    root["Components"][i:i] = [directory, controllers]
    return True


def dump_mat(mat: dict) -> str:
    return json.dumps(mat, indent="\t", separators=(",", " : "), ensure_ascii=False)


def game_path(rel: str) -> str:
    return "Data\\" + rel.replace("/", "\\")
