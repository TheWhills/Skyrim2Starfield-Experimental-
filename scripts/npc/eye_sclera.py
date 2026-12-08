"""Eyes whose white is coloured as in Skyrim (2026-11-30).

Owner, on Irileth with her red Skyrim irises converted: "in skyrim the entire eye is red, like even the white part ...
dark elf eye iris dont follow normal starfield or human shape and the white part is sometimes colored".

Starfield's eye (verified, ContentResources.zip Materials/Actors/Human/Faces/left_eye.mat / right_eye.mat): a layered
material - layer 1 the iris (Iris_*_color, the texture the eye colour list ECOL swaps), layer 2 the sclera
(ScleraBlank_sk1_color, fixed: no tone or colour list swaps it), layer 3 a bloodshot overlay. Vanilla's bloodshot and
jaundiced eyes are separate eye head parts on their own materials. So a coloured white is the same: per Skyrim eye
texture whose white is not white (its sclera, measured by fo4sf.eyeconvert, beyond SCLERA_TOLERANCE of a human
Skyrim eye's), Starfield's sclera texture recoloured by the ratio (linear light, its veins and shading kept), eye
materials copied onto it, the NPC's eye models copied onto those materials, and eye head parts with those models
that the NPC wears instead. Shared by every NPC on the same Skyrim eye and the same eye parts.
"""
import os
import struct
from typing import Optional

import numpy as np

SCLERA = "Data\\Textures\\Actors\\human\\faces\\Eyes\\ScleraBlank_sk1_color.dds"
SCLERA_TEX = "textures/actors/human/faces/eyes/sclerablank_sk1_color.dds"
EYE_MATS = {"left": "Materials/Actors/Human/Faces/left_eye.mat", "right": "Materials/Actors/Human/Faces/right_eye.mat"}
EYE_TYPES = (2, 12)          # HDPT PNAM: right eye (Eyes) 2, left eye 12 (Human_Female_RightEye / _LeftEye)
SCLERA_TOLERANCE = 0.25      # a white this far (largest channel ratio) from a human Skyrim eye's is coloured
OUT_DIR = "s2s/eyes"


def sclera_ratio(sky_sclera, human_sclera) -> np.ndarray:
    """Per channel, the Skyrim eye's white over a human Skyrim eye's (sRGB 0-1 each, eyeconvert.sky_geometry)."""
    return np.asarray(sky_sclera, np.float32) / np.maximum(np.asarray(human_sclera, np.float32), 1e-3)


def coloured(ratio) -> bool:
    return bool(np.max(np.abs(np.asarray(ratio) - 1.0)) > SCLERA_TOLERANCE)


def recoloured_sclera(rgb, ratio) -> np.ndarray:
    """Starfield's sclera texture (H, W, 3 uint8 sRGB) times ratio in linear light (fo4sf.skintone)."""
    from fo4sf import skintone
    lin = skintone.srgb_to_linear(np.asarray(rgb, np.float32)[..., :3])
    f = np.power(np.clip(np.asarray(ratio, np.float32), 0.0, 4.0), 2.2)     # an sRGB ratio in linear light
    out = skintone.linear_to_srgb(skintone.scaled_keeping_hue(lin, f))
    return np.round(out).clip(0, 255).astype(np.uint8)


def side_of(model: str) -> Optional[str]:
    m = model.lower()
    return "left" if "lefteye" in m or "left_eye" in m else "right" if "righteye" in m or "right_eye" in m else None


def sclera_sets(mat: dict) -> set:
    """IDs of a .mat's objects that name a sclera texture themselves (left_eye.mat: its layer-2 texture set)."""
    return {o["ID"] for o in mat.get("Objects", []) if "ID" in o and any(
        "sclerablank_sk" in str((c.get("Data") or {}).get("FileName", "")).lower() for c in o.get("Components", []))}


def eye_material(template: dict, label: str, side: str, sclera_texture: str, inherited=()) -> dict:
    """The eye material with its sclera texture swapped (a material of its own). inherited: IDs of vanilla texture
    sets the template takes its sclera from (2026-11-30, owner: "only one eye is right" - right_eye.mat names no
    sclera of its own: its layer-2 texture set has left_eye.mat's as Parent, so the copy kept vanilla's white); such
    a set gets the sclera as its own texture."""
    from fo4sf import convert_material
    rel = sclera_texture.replace("/", "\\")
    new = "Data\\Textures\\" + rel.split("\\", 1)[1] if rel.lower().startswith("textures\\") else rel
    inherited = set(inherited)
    takes = any(o.get("Parent") in inherited for o in template.get("Objects", []))
    mat = convert_material.retextured(template, f"s2s_eye_{label}_{side}",
                                      lambda x: new if "sclerablank_sk" in x.lower() else None,
                                      require=not takes)
    for o in mat.get("Objects", []):
        if o.get("Parent") in inherited:
            comps = [c for c in o.setdefault("Components", []) if not (
                c.get("Type") == "BSMaterial::MRTextureFile" and c.get("Index") == 0)]
            comps.append({"Data": {"FileName": new}, "Index": 0, "Type": "BSMaterial::MRTextureFile", "Version": 1})
            o["Components"] = comps
    return mat


def iris_sets(mat: dict) -> set:
    """IDs of a .mat's objects that name an iris texture themselves (left_eye.mat: its layer-1 texture set,
    Iris_Brown_color)."""
    return {o["ID"] for o in mat.get("Objects", []) if "ID" in o and any(
        "\\iris_" in str((c.get("Data") or {}).get("FileName", "")).lower() for c in o.get("Components", []))}


def eye_iris_material(template: dict, label: str, side: str, iris_texture: str, inherited=()) -> dict:
    """The eye material with its iris texture fixed to iris_texture (2026-12-07, owner on Skjor: "we'd need to convert
    the one eye first for his look": his blind eye). As eye_material, for the iris (layer 1) instead of the sclera;
    inherited: IDs of vanilla texture sets the template takes its iris from."""
    from fo4sf import convert_material
    rel = iris_texture.replace("/", "\\")
    new = "Data\\Textures\\" + rel.split("\\", 1)[1] if rel.lower().startswith("textures\\") else rel
    inherited = set(inherited)
    takes = any(o.get("Parent") in inherited for o in template.get("Objects", []))
    mat = convert_material.retextured(template, f"s2s_eye_{label}_{side}",
                                      lambda x: new if "\\iris_" in x.lower() else None, require=not takes)
    for o in mat.get("Objects", []):
        if o.get("Parent") in inherited:
            comps = [c for c in o.setdefault("Components", []) if not (
                c.get("Type") == "BSMaterial::MRTextureFile" and c.get("Index") == 0)]
            comps.append({"Data": {"FileName": new}, "Index": 0, "Type": "BSMaterial::MRTextureFile", "Version": 1})
            o["Components"] = comps
    return mat


def eye_fixed_material(left_template: dict, label: str, side: str, texture: str) -> dict:
    """A one-layer material showing texture over the whole eye, for an eye the eye colour must not reach (2026-12-07,
    owner on the S2S Skjor Test: "he has both eyes"). Starfield's eye colour (ECOL) swaps the eye material's iris
    texture in game, so eye_iris_material's blind iris showed as his brown eye (supported: S2SSkjorTest.esm's left eye
    part on that material, in game); this material has no iris layer to swap (convert_material.build_mat_standalone,
    nothing inherited). Its normal and roughness maps are the vanilla left eye's iris set's (the right eye's material
    takes the left's set too)."""
    from fo4sf import convert_material
    files = {}
    for o in left_template.get("Objects", []):
        tex = {c.get("Index"): (c.get("Data") or {}).get("FileName", "") for c in o.get("Components", [])
               if c.get("Type") == "BSMaterial::MRTextureFile"}
        if "\\iris_" in tex.get(0, "").lower():
            files = tex
            break
    rel = texture.replace("/", "\\")
    albedo = "Data\\Textures\\" + rel.split("\\", 1)[1] if rel.lower().startswith("textures\\") else rel
    normal = files.get(1) or r"Data\Textures\Actors\human\faces\Eyes\left_eye_normal.dds"
    rough = files.get(3) or r"Data\Textures\Actors\human\faces\Eyes\left_eye_rough.dds"
    return convert_material.build_mat_standalone(f"s2s_eye_{label}_{side}", albedo, normal, rough)


def material_path(label: str, side: str) -> str:
    return f"Materials\\S2S\\Eyes\\{label.lower()}_{side}_eye.mat"


def model_path(label: str, model: str) -> str:
    base = os.path.basename(model.replace("\\", "/"))
    return f"S2S\\Eyes\\{label.lower()}\\{base}"


def hdpt_copy(rec, label: str, model: str, own_index: int, drop_full: bool):
    """An eye head part (type, header, subs, FormID) copied with model as its MODL and an EditorID of its own; its
    links to its own plugin's records (top byte 1) moved to own_index (a race plugin's HDPT: its valid-race list)."""
    subs = []
    for s, d in rec[2]:
        d = bytes(d)
        if s == b"EDID":
            name = d.split(bytes(1), 1)[0].decode("latin-1")
            d = f"S2S_Eye_{label}_{name}".encode("latin-1") + bytes(1)
        elif s == b"MODL":
            d = model.encode("latin-1") + b"\0"
        elif s == b"FULL" and drop_full:
            continue
        elif s in (b"RNAM", b"MNAM", b"TNAM", b"HNAM") and len(d) == 4:
            v = struct.unpack("<I", d)[0]
            if v >> 24 == 1 and own_index is not None:
                d = struct.pack("<I", (own_index << 24) | (v & 0xFFFFFF))
        subs.append((s, d))
    return subs

