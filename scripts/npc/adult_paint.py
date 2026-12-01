"""Own-head adults of a converted race with a skin tone of their own: their Skyrim face colour and face paint
(2026-11-30).

Owner, on Irileth with the Dunmer race tone: "face is grey (honestly kindve green)"; Skyrim's is ash-grey. The race
tones were made from Starfield's warm human skin texture (race_heads, skintone.relative) and read green. What Skyrim
draws (verified offline from its files): every race wears the same human head texture
(textures/actors/character/<sex>/<sex>head.dds; the elves' head texture sets differ only in normal maps), coloured by
the NPC's own FaceGen tint, multiplied twice over in gamma space. Median of that product: Irileth (179, 194, 201)
light blue-grey, Athis (186, 190, 192) grey, Elrindir (241, 216, 192) tan.

Per such NPC (an own head with paint correspondences, face_fit.adult_own_head -> child_paint_points), one more tone
appended to the race build's tone lists (S2SRaceTest.esm's overrides of the adult body, hands and face tone groups,
re-overridden by face_fit's plugin with the new entries after theirs; the alien mods' way, verified for adult groups
2026-11-11), its STON:
- face: the race tone's face texture of the NPC's slot, turned to the hue of its Skyrim face (brightness kept), with
  its Skyrim face tint painted on (fo4sf.childpaint, as Frodnar's face: features, lips, brows);
- body / hands: the race tone's of that slot at the same hue, so the neck and hands match the face.
The game draws no baked face on an own head (children-mods.md, 2026-11-19): the face comes from STON's face entry.
"""
import os
import re
from typing import Dict, List, Optional, Tuple

import numpy as np

TONE_DIR = "s2s/faces/tones"
LABEL = "s2s_npc"
SKYRIM_HEAD = {False: "textures/actors/character/male/malehead.dds",
               True: "textures/actors/character/female/femalehead.dds"}
FACE_GROUP = re.compile(r"^SimpleGroup_FaceSkinTones_(male|female)_", re.I)


def group_kind(edid: str) -> Optional[Tuple[str, bool]]:
    """(kind 'body' / 'hands' / 'face', female) of an adult tone group by its EditorID, or None."""
    e = edid or ""
    m = FACE_GROUP.match(e)
    if m:
        return "face", m.group(1).lower() == "female"
    if re.match(r"^SimpleGroup_(Female_)?Naked_Body_Skin_Tones$", e, re.I):
        return "body", e.lower().startswith("simplegroup_female")
    if re.match(r"^SimpleGroup_(Female|Male)_Hands$", e, re.I):
        return "hands", e.lower().startswith("simplegroup_female")
    return None


def skyrim_face_colour(head_rgba, tint_rgba) -> Tuple[int, int, int]:
    """sRGB median of Skyrim's drawn face: its head texture times the FaceGen tint, twice, in gamma space (the tint
    resampled to the head texture's size)."""
    h = np.asarray(head_rgba)[..., :3].astype(np.float32) / 255.0
    t = np.asarray(tint_rgba)[..., :3].astype(np.float32)
    if t.shape[:2] != h.shape[:2]:
        ys = (np.arange(h.shape[0]) * t.shape[0] // h.shape[0]).clip(0, t.shape[0] - 1)
        xs = (np.arange(h.shape[1]) * t.shape[1] // h.shape[1]).clip(0, t.shape[1] - 1)
        t = t[ys][:, xs]
    prod = np.clip(h * (t / 255.0) * 2.0, 0.0, 1.0) * 255.0
    return tuple(int(round(v)) for v in np.median(prod.reshape(-1, 3), axis=0))


def slot_texture(tone_textures, kind: str, female: bool, slot: int) -> Optional[str]:
    """The race tone texture (race_heads.json path, e.g. textures/s2s/races/dunmer/face/female_sk6_color.dds) of a
    kind, sex and slot, or None."""
    sex = "female" if female else "male"
    for rel in tone_textures:
        parts = rel.replace("\\", "/").split("/")
        if len(parts) >= 2 and parts[-2] == kind and parts[-1] == f"{sex}_sk{slot}_color.dds":
            return rel
    return None


def paint_tones(race_groups, npcs, read_tone, paint=None) -> Dict:
    """race_groups: the race plugin's AVMD records (type, header, subs, FormID) of the adult tone groups (others are
    ignored). npcs: [{"edid", "female", "slot", "tone_textures", "colour"}] (colour: the Skyrim face colour).
    read_tone(rel) -> RGBA of a race tone texture; paint(edid, face_rgba) -> RGBA or None (the face paint).
    Returns {"records": AVMD overrides, "textures": {path under textures/: (kind, rgba)}, "stons": {edid: STON},
    "report": {...}}: one appended entry per NPC in every group of its sex, at one index for all groups
    (child_hair.with_appended_entry pads the others)."""
    import child_hair
    from fo4sf import skintone
    groups = {}
    for rec in race_groups:
        k = group_kind(_edid(rec[2]))
        if k:
            groups[rec[3]] = (rec, k)
    if not groups:
        raise KeyError("no adult tone groups in the race plugin")
    first = max(sum(1 for s, _d in rec[2] if s == b"VNAM") for rec, _k in groups.values())
    entries = {fid: {} for fid in groups}
    textures, stons, rep = {}, {}, {}
    idx = first
    for n in npcs:
        made = {}
        try:
            for kind in ("face", "body", "hands"):
                rel = slot_texture(n["tone_textures"], kind, n["female"], n["slot"])
                if rel is None:
                    raise KeyError(f"no race {kind} tone texture for slot {n['slot']}")
                rgba = skintone.hue_to(read_tone(rel), n["colour"])
                if kind == "face" and paint is not None:
                    got = paint(n["edid"], rgba)
                    if got is not None:
                        rgba = got
                out_rel = f"{TONE_DIR}/{n['edid'].lower()}_{kind}_color.dds"
                made[kind] = (out_rel, rgba, rel)
        except (KeyError, ValueError, OSError) as e:
            rep[n["edid"]] = f"none: {type(e).__name__}: {e}"
            continue
        for kind, (out_rel, rgba, _src) in made.items():
            textures[out_rel] = (kind, rgba)
        for fid, (rec, (kind, female)) in groups.items():
            if female == n["female"]:
                entries[fid][idx] = (f"{LABEL}_{n['edid'].lower()}", "textures/" + made[kind][0])
        stons[n["edid"]] = idx
        rep[n["edid"]] = {"ston": idx, "colour": list(n["colour"]), "slot": n["slot"],
                          "from": {k: v[2] for k, v in made.items()},
                          "face_median": list(skintone.median_colour(made["face"][1]))}
        idx += 1
    records = []
    if stons:
        last = max(stons.values())
        for fid, (rec, _k) in groups.items():
            subs = rec[2]
            for i in sorted(entries[fid]):
                label, path = entries[fid][i]
                subs = child_hair.with_appended_entry(subs, label, path, i)
            if sum(1 for s, _d in subs if s == b"VNAM") <= last:
                # a group none of whose sex was added still reaches the last index (padded with its own last entry),
                # so every STON handed out is valid in every group
                lab = next(bytes(d).rstrip(b"\0").decode("latin-1") for s, d in reversed(subs) if s == b"LNAM")
                path = next(bytes(d).rstrip(b"\0").decode("latin-1") for s, d in reversed(subs) if s == b"VNAM")
                subs = child_hair.with_appended_entry(subs, lab, path, last)
            records.append((rec[0], rec[1], subs, fid))
    return {"records": records, "textures": textures, "stons": stons, "report": rep, "first": first}


def _edid(subs) -> str:
    for s, d in subs:
        if s == b"EDID":
            return bytes(d).rstrip(b"\0").decode("latin-1")
    return ""


def write_textures(textures, out, texconv="") -> List[str]:
    """Each texture under out/textures/: faces uncompressed RGBA8 sRGB (as the race build writes faces), body / hands
    BC1 sRGB through texconv when given (else uncompressed). Returns the written paths."""
    import shutil
    import tempfile
    from fo4sf import skintone, textures as tx
    written = []
    for rel, (kind, rgba) in sorted(textures.items()):
        path = os.path.join(out, "textures", *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if kind != "face" and texconv:
            with tempfile.TemporaryDirectory() as d:
                tmp = os.path.join(d, os.path.basename(path))
                with open(tmp, "wb") as fh:
                    fh.write(skintone.raw_dds(rgba))
                enc = os.path.join(d, "enc")
                os.makedirs(enc)
                tx.texconv(texconv, tmp, enc, "BC1_UNORM_SRGB")
                shutil.copyfile(os.path.join(enc, os.path.basename(path)), path)
        else:
            with open(path, "wb") as fh:
                fh.write(skintone.raw_dds(rgba))
        written.append(path)
    return written


def with_ston(subs, ston: int):
    import race_heads
    return race_heads.with_ston(subs, ston)

