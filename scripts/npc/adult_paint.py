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


def mesh_uv(mesh):
    """(points (V, 3) standing: x width, y depth, z up; triangles (T, 3); uv (V, 2)) of a parsed Starfield .mesh.
    Verified bounds: the female naked body, the hands and the heads stand along +x (body x -1.63 .. -0.12, width z),
    the male naked body along z; the longer of x and z is taken as up."""
    from fo4sf import facefit
    pts, _w = facefit.mesh_arrays(mesh)
    pts = np.asarray(pts, float)
    tris = np.array([tuple(t) for t in mesh.triangles], int).reshape(-1, 3)
    uv = np.array(mesh.uv1, np.uint16).reshape(-1, 2).view(np.float16).astype(float)
    ext = pts.max(0) - pts.min(0)
    return (pts[:, [2, 1, 0]] if ext[0] >= ext[2] else pts), tris, uv


def sample(tex, uv) -> np.ndarray:
    """Per-point sRGB colour (float) of tex (H, W, >=3 uint8) at uv (wrapped)."""
    tex = np.asarray(tex)
    h, w = tex.shape[:2]
    x = (np.mod(uv[:, 0], 1.0) * (w - 1)).round().astype(int)
    y = (np.mod(uv[:, 1], 1.0) * (h - 1)).round().astype(int)
    return tex[y, x, :3].astype(float)


def skin_uvs(meshes) -> dict:
    """{part: UVs of the skin the part's mesh draws} for meshes {part: mesh_uv()}: the face - its upper 60% (the head
    mesh's neck stub off); the body - the forearms and upper arms (out past the shoulders, |x| > 0.22 m: the torso's
    painted underwear off); the hands - every vertex. 2026-11-30 (owner: "why we ALWAYS cant match the face to the
    hands"): the whole-texture median is mostly background, a saturation test misses grey elf skin; this is the skin
    the game draws."""
    out = {}
    for part, (pts, tris, uv) in meshes.items():
        used = np.unique(tris)
        if part == "body":
            used = used[np.abs(pts[used, 0]) > 0.22]
        elif part == "face":
            used = used[pts[used, 2] > np.percentile(pts[used, 2], 40)]
        out[part] = uv[used]
    return out


def body_mesh(sf_data, female):
    """The game's naked body .mesh (parsed)."""
    import hkx_to_af
    import os_convert
    from fo4sf import facefit, sfmesh
    nif, _ = hkx_to_af.vanilla_file(os_convert.SF_BODY[female], sf_data)
    paths, _s = facefit.starfield_head_parts(nif)
    return sfmesh.parse(hkx_to_af.vanilla_file("geometries/" + paths[0].replace("\\", "/") + ".mesh", sf_data)[0])


def hands_mesh(sf_data, female):
    """The game's hands .mesh (parsed), found as gear_fit.find_hands does (without placing it)."""
    import gear_fit
    import hkx_to_af
    from fo4sf import ba2, facefit, sfmesh
    for fn in sorted(os.listdir(sf_data)):
        low = fn.lower()
        if not (low.startswith("starfield - meshes") and low.endswith(".ba2")):
            continue
        arc = ba2.Ba2(os.path.join(sf_data, fn))
        for i, name in enumerate(arc.names):
            p = name.replace("\\", "/").lower()
            base = p.rsplit("/", 1)[-1]
            if not (p.startswith("meshes/actors/human/") and p.endswith(".nif") and "hand" in base):
                continue
            if "1st" in base or not gear_fit.sex_ok(base, female):
                continue
            try:
                paths, skin = facefit.starfield_head_parts(arc.read(i))
            except Exception:
                continue
            if not paths or not any(b.decode("latin-1") in gear_fit.HAND_BONES for b in skin.get("bones", [])):
                continue
            return sfmesh.parse(hkx_to_af.vanilla_file("geometries/" + paths[0].replace("\\", "/") + ".mesh",
                                                       sf_data)[0])
    raise KeyError("no hands mesh")


def skin_mask(rgba) -> np.ndarray:
    """(H, W) bool: a tone texture's skin pixels (child_hair.skin_median's rule: some colour and brightness), all
    pixels when fewer than 16 qualify."""
    rgb = np.asarray(rgba)[..., :3].astype(np.float32)
    mx, mn = rgb.max(-1), rgb.min(-1)
    sel = (mx > 40) & ((mx - mn) / np.maximum(mx, 1) >= 0.12)
    return sel if sel.sum() >= 16 else np.ones(sel.shape, bool)


def masked_median(rgba, mask) -> Tuple[int, int, int]:
    return tuple(int(v) for v in np.median(np.asarray(rgba)[..., :3][mask].reshape(-1, 3), axis=0))


# How much of the human texture's own colour variation (pinker palms, knuckles, fingertips) a race tone's body / hands
# keep; the rest is its light-and-dark detail in the skin's one colour. 2026-11-30 (owner: "does it look like these are
# kindve painted onto a human skin?"; measured on Jenassa's hands: the warmest 5% of the skin (90, 79, 70) against the
# coolest (123, 155, 172), R - B from -41 to +16)
KEEP_HUMAN_HUE = 0.1


def flattened(rgba, centre, keep=KEEP_HUMAN_HUE):
    """rgba with each pixel's colour pulled toward centre's hue (sRGB, its skin median) at the pixel's own
    brightness (linear-light luma): keep of its own hue is left. Alpha kept."""
    from fo4sf import skintone
    lin = skintone.srgb_to_linear(np.asarray(rgba)[..., :3].astype(np.float32))
    c = skintone.srgb_to_linear(np.array(centre, np.float32))
    y = lin @ skintone.LUMA
    flat = c[None, None, :] * (y / max(float(c @ skintone.LUMA), 1e-6))[..., None]
    out = skintone.linear_to_srgb(skintone.scaled_keeping_hue(keep * lin + (1.0 - keep) * flat, np.ones(3, np.float32)))
    return np.concatenate([np.round(out).clip(0, 255).astype(np.uint8), np.asarray(rgba)[..., 3:4]], -1)


def to_skin(rgba, median, target):
    """rgba scaled per channel (linear light, hue-keeping past white) so median(rgba) (its skin's) becomes target."""
    from fo4sf import skintone
    have = skintone.srgb_to_linear(np.array(median(rgba), np.float32))
    f = skintone.srgb_to_linear(np.array(target, np.float32)) / np.maximum(have, 1e-4)
    out = skintone.linear_to_srgb(skintone.scaled_keeping_hue(skintone.srgb_to_linear(
        np.asarray(rgba)[..., :3].astype(np.float32)), f))
    return np.concatenate([np.round(out).clip(0, 255).astype(np.uint8), np.asarray(rgba)[..., 3:4]], -1)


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
            skin = None
            for kind in ("face", "body", "hands"):
                rel = slot_texture(n["tone_textures"], kind, n["female"], n["slot"])
                if rel is None:
                    raise KeyError(f"no race {kind} tone texture for slot {n['slot']}")
                tone = read_tone(rel)
                # where its skin is: the UVs its mesh draws as skin (skin_uvs), else the race tone's coloured pixels
                uv = (n.get("uvs") or {}).get(kind)
                mask = skin_mask(tone) if uv is None else None
                med = (lambda img: masked_median(img, mask)) if uv is None else                     (lambda img: tuple(int(v) for v in np.median(sample(img, uv), axis=0)))
                if kind == "face":
                    rgba = skintone.hue_to(tone, n["colour"], have=med(tone))
                    if paint is not None:
                        got = paint(n["edid"], rgba)
                        if got is not None:
                            rgba = got
                    # the face as drawn, paint and all (the paint shifts its shade: Irileth's body came out 9 steps
                    # lighter than her painted face; a median over the face is not moved by a few markings)
                    skin = med(rgba)
                else:
                    # 2026-11-30 (owner: "why we ALWAYS cant match the face to the hands", Jenassa's hands blue):
                    # the hands / body textures are mostly background around the skin, so a whole-texture median
                    # (what hue_to took) sent their skin elsewhere - hands skin (98, 101, 123) against the face's
                    # (91, 100, 106). Their skin now gets the face's skin colour itself, measured where the meshes
                    # draw skin, the same before and after (a saturation test misses grey elf skin)
                    rgba = to_skin(flattened(tone, med(tone)), med, skin)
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

