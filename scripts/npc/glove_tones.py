"""Gloves whose bare skin is the wearer's skin colour (2026-11-30).

Owner, on Jenassa and Irileth (Dunmer, grey face) with pink hands in their leather / hide bracers: "Skyrim hides the
hands in gloves like we're doing and just has the actual skin color on glove copies".

Why the hands were pink (verified from the files): a converted gauntlet hides Starfield's hands (slot 6) and brings
its own bare-hand piece (gear_fit's S2S_HandSkin, its own ARMA S2S_<item>_S2S_HandSkin_AA) on the hands' vanilla
material, Materials/Actors/Human/Hands/DefaultHands<F|M>.mat, whose colour texture is DefaultHands<F|M>_sk3_color: skin
tone 3. Starfield swaps the wearer's tone (its hands tone group, SimpleGroup_<Female|Male>_Hands, entry STON) onto the
naked hands only; an item keeps its material's (the same was seen on a child's body skin piece, 2026-11-20).

So, per skin tone worn with such an item (shared by every NPC on that tone): a copy of the hands material with that
tone's hands texture, a copy of the hand piece's model on it, copies of its ARMA, of the ARMO holding it and of the
outfit (OTFT) holding that, and the NPC's outfit set to the copy. Tone 3 needs none. Records are new in face_fit's
plugin (its master: the items plugin); the copies' links into the items plugin are moved to its master index.
"""
import json
import os
import re
import struct
import sys
from typing import Dict, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(ROOT, "src") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "src"))

HAND_PIECE = re.compile(r"_S2S_HandSkin_AA$", re.I)
HANDS_GROUP = {True: 0x016404, False: 0x016405}          # SimpleGroup_Female_Hands / SimpleGroup_Male_Hands
VANILLA_MAT = {True: "Materials/Actors/Human/Hands/DefaultHandsF.mat",
               False: "Materials/Actors/Human/Hands/DefaultHandsM.mat"}
VANILLA_TONE = 3                                         # the vanilla hands materials' colour texture: _sk3_color
MAT_DIR = "S2S\\Hands"
LINKS = {b"ARMA": (b"NAM4", b"NAM6"), b"ARMO": (b"MODL",), b"OTFT": (b"INAM",)}   # fields naming the items plugin's
                                                          # own records (ARMA: its MRPH morphs; verified, S2SClothes)


def u32(d) -> int:
    return struct.unpack_from("<I", bytes(d), 0)[0]


def hands_textures(group_versions) -> Dict[bool, list]:
    """{female: [colour texture per STON]} of the hands tone groups, the last of group_versions (AVMD records, load
    order: vanilla, the race plugin's override, ours) winning."""
    out = {}
    for rec in group_versions:
        for female, gid in HANDS_GROUP.items():
            if (rec[3] & 0xFFFFFF) == gid and rec[3] >> 24 == 0:
                out[female] = [bytes(d).rstrip(b"\0").decode("latin-1") for s, d in rec[2] if s == b"VNAM"]
    return out


def tone_label(texture: str) -> str:
    """A file-name label for a hands texture: its base name without _color.dds."""
    base = os.path.basename(texture.replace("\\", "/")).lower()
    return re.sub(r"_color\.dds$", "", base)


def data_path(texture: str) -> str:
    """textures/a/b.dds -> Data\\Textures\\a\\b.dds (how .mat files name textures)."""
    t = texture.replace("/", "\\")
    t = re.sub(r"^textures\\", "", t, flags=re.I)
    return "Data\\Textures\\" + t


def tone_material(template: dict, female: bool, texture: str) -> dict:
    """The vanilla hands material with its colour texture (_sk3_color) swapped for texture; a material of its own
    (convert_material.retextured: object ids remapped)."""
    from fo4sf import convert_material
    new_tex = data_path(texture)
    return convert_material.retextured(
        template, f"s2s_hands_{'f' if female else 'm'}_{tone_label(texture)}",
        lambda x: new_tex if re.search(r"_sk\d+_color\.dds$", x, re.I) and "hands" in x.lower() else None)


def material_path(female: bool, texture: str) -> str:
    return f"Materials\\{MAT_DIR}\\hands{'f' if female else 'm'}_{tone_label(texture)}.mat"


def with_material(nif_bytes: bytes, material: str) -> bytes:
    """A worn NIF with every shape's material set to material (path as NIFs name it; MaterialID extra updated)."""
    from fo4sf import nif as nifmod, sfnif
    n = nifmod.parse(nif_bytes)
    done = 0
    for i in range(len(n.blocks)):
        if n.type_of(i) != "BSGeometry":
            continue
        g = sfnif.parse_bsgeometry(n.blocks[i])
        if g.shader >= 0:
            blk = bytearray(n.blocks[g.shader])
            struct.pack_into("<i", blk, 0, n.string_index(material.encode("latin-1")))
            n.blocks[g.shader] = bytes(blk)
        for r in g.extra_refs:
            if r >= 0 and n.type_of(r) == "NiIntegerExtraData":
                blk = n.blocks[r]
                name = n.strings[struct.unpack_from("<i", blk, 0)[0]]
                if name == b"MaterialID":
                    n.blocks[r] = struct.pack("<iI", struct.unpack_from("<i", blk, 0)[0], sfnif.material_id(material))
        done += 1
    if not done:
        raise ValueError("no shape in the hand piece's model")
    return nifmod.serialize(n)


def relinked(sig: bytes, subs, items_index: int):
    """subs of an items-plugin record copied into another plugin: its links to the items plugin's own records (top
    byte 1, the items plugin having one master) moved to items_index."""
    out = []
    for s, d in subs:
        d = bytes(d)
        if s in LINKS.get(sig, ()):
            vals = [struct.unpack_from("<I", d, k)[0] for k in range(0, len(d) - 3, 4)]
            vals = [((items_index << 24) | (v & 0xFFFFFF)) if v >> 24 == 1 else v for v in vals]
            d = struct.pack(f"<{len(vals)}I", *vals) + d[4 * len(vals):]
        out.append((s, d))
    return out


def edited(subs, values: Dict[bytes, bytes]):
    return [(s, values.get(s, d)) for s, d in subs]


def plan(items_recs, wearers, textures, items_index: int):
    """What to copy. items_recs: the items plugin's ARMO / ARMA / OTFT records (its own FormIDs, top byte 1).
    wearers: [{"edid", "female", "ston", "outfit"}] (outfit: the NPC's DOFT as the items plugin sees it, or None).
    textures: hands_textures(). Returns {"outfits": {(outfit, ston): [(armo, hand arma)]}, "skipped": {edid: why}}."""
    by = {r[3]: r for r in items_recs}
    hand_arma = {fid for fid, r in by.items() if r[0] == b"ARMA" and HAND_PIECE.search(_edid(r[2]))}
    out, skipped = {}, {}
    for w in wearers:
        o = by.get(w.get("outfit"))
        if o is None or o[0] != b"OTFT":
            continue
        pieces = []
        for s, d in o[2]:
            if s != b"INAM":
                continue
            for k in range(0, len(d) - 3, 4):
                item = by.get(struct.unpack_from("<I", bytes(d), k)[0])
                if item is None or item[0] != b"ARMO":
                    continue
                arms = [u32(dd) for ss, dd in item[2] if ss == b"MODL" and len(dd) >= 4]
                pieces += [(item[3], a) for a in arms if a in hand_arma]
        if not pieces:
            continue
        ston = w.get("ston")
        if ston is None or ston == VANILLA_TONE:
            skipped[w["edid"]] = f"tone {ston}: the vanilla hands material's own"
            continue
        if ston >= len(textures.get(w["female"], [])):
            skipped[w["edid"]] = f"tone {ston} not in the hands tone group"
            continue
        out.setdefault((w["outfit"], ston), []).extend(p for p in pieces if p not in out.get((w["outfit"], ston), []))
    return {"outfits": out, "skipped": skipped}


def _edid(subs) -> str:
    return next((bytes(d).rstrip(b"\0").decode("latin-1") for s, d in subs if s == b"EDID"), "")


def build(items_recs, wanted, textures, items_index: int, new_fid, read_model, templates, mesh_dir="S2S\\Items"):
    """The copies for plan()'s outfits. new_fid(): the next new FormID of the plugin; read_model(path under meshes/)
    -> bytes; templates {female: vanilla hands .mat dict}. Returns {"records": [(sig, header, subs, FormID)], "files":
    {path under the mod: bytes}, "outfit_for": {(outfit, ston): new OTFT FormID}, "report": {...}}."""
    by = {r[3]: r for r in items_recs}
    records, files, outfit_for, rep = [], {}, {}, {}
    arma_copy, armo_copy, mats = {}, {}, {}

    def mat_for(female, ston):
        tex = textures[female][ston]
        path = material_path(female, tex)
        if path not in mats:
            files["materials/" + path.split("\\", 1)[1].replace("\\", "/").lower()] = json.dumps(
                tone_material(templates[female], female, tex), indent=2).encode("utf-8")
            mats[path] = tex
        return path

    for (outfit, ston), pieces in sorted(wanted.items()):
        for armo, arma in pieces:
            key = (arma, ston)
            if key not in arma_copy:
                src = by[arma]
                vals = {}
                for sig, female in ((b"MOD2", False), (b"MOD3", True)):
                    model = next((bytes(d).rstrip(b"\0").decode("latin-1") for s, d in src[2] if s == sig), None)
                    if not model or ston >= len(textures.get(female, [])):
                        continue
                    new_model = re.sub(r"\.nif$", f"_sk{ston}.nif", model, flags=re.I)
                    files["meshes/" + new_model.replace("\\", "/").lower()] = with_material(
                        read_model("meshes/" + model.replace("\\", "/")), mat_for(female, ston))
                    vals[sig] = new_model.encode("latin-1") + b"\0"
                vals[b"EDID"] = f"{_edid(src[2])[:-3]}_sk{ston}_AA".encode("latin-1") + b"\0"
                fid = new_fid()
                records.append((b"ARMA", src[1], edited(relinked(b"ARMA", src[2], items_index), vals), fid))
                arma_copy[key] = fid
            akey = (armo, ston)
            if akey not in armo_copy:
                src = by[armo]
                subs = relinked(b"ARMO", src[2], items_index)
                local = (items_index << 24) | (arma & 0xFFFFFF)
                subs = [(s, struct.pack("<I", arma_copy[(arma, ston)]) if s == b"MODL" and u32(d) == local else d)
                        for s, d in subs]
                subs = edited(subs, {b"EDID": f"{_edid(src[2])}_sk{ston}".encode("latin-1") + b"\0"})
                fid = new_fid()
                records.append((b"ARMO", src[1], subs, fid))
                armo_copy[akey] = fid
        src = by[outfit]
        subs = relinked(b"OTFT", src[2], items_index)
        swap = {(items_index << 24) | (a & 0xFFFFFF): armo_copy[(a, ston)] for a, _r in pieces}
        new = []
        for s, d in subs:
            if s == b"INAM":
                vals = [struct.unpack_from("<I", d, k)[0] for k in range(0, len(d) - 3, 4)]
                d = struct.pack(f"<{len(vals)}I", *[swap.get(v, v) for v in vals])
            new.append((s, d))
        new = edited(new, {b"EDID": f"{_edid(src[2])}_sk{ston}".encode("latin-1") + b"\0"})
        fid = new_fid()
        records.append((b"OTFT", src[1], new, fid))
        outfit_for[(outfit, ston)] = fid
        rep[f"{_edid(src[2])}_sk{ston}"] = {"hands": textures_for(textures, ston), "items": len(pieces)}
    return {"records": records, "files": files, "outfit_for": outfit_for, "report": rep,
            "materials": sorted(mats)}


def textures_for(textures, ston) -> Dict[str, Optional[str]]:
    return {("female" if f else "male"): (t[ston] if ston < len(t) else None) for f, t in textures.items()}
