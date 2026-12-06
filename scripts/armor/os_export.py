"""The gear os_convert.py fitted in Outfit Studio, written as real Starfield files, with a test plugin to wear it.

Why (owner 2026-11-06, os_convert runs 3 and 4): the fit and the weight copy work in Outfit Studio, but neither its
export_file nor BodySlide's build writes Starfield's format for shapes imported from Skyrim: both wrote a Gamebryo
20.2.0.7 NIF with NiTriShape / BSShaderPPLightingProperty, and with no bones at all (skin instance and skin data with
0 bones; only the skin transform, translation (0, 0.0018, -1.632) m). So this pulls the fitted shapes out of the open
project over MCP and writes them with this repo's skinned-NIF writer (the one the converted hairs use).

  1. units: Outfit Studio shows Starfield meshes in its own units around that skin offset (the male body at
     z -114 .. -8). The reference body's vertices (get_shape_geometry) are fitted to the same body read from the game
     (naked_m .mesh, metres, same vertex order) by least squares (an affine map); the residual is reported and the
     run stops when it is over --max-residual.
  2. each gear shape: positions, normals, UVs, triangles (get_shape_geometry), its bones (list_bones) and their
     weights (get_weights all), mapped to metres; at most 4 weights per vertex (the writer's limit), renormalised.
  3. files: meshes\\S2S\\<name>.nif + geometries\\...\\*.mesh with the naked body's own skin binds for
     each bone (the gear's weights are copied from that body, and its positions are in that body mesh's space).
  4. S2SArmorTest.esm: ARMO + ARMA copied from vanilla Clothes_Nightwear_01 (the Robes of Oblivion layout, docs/armor/
     robes-of-oblivion-reference.md) with the worn model pointed at our NIF, and an outfit (OTFT) holding it.
     The material is the nightwear's (shape test: textures will look wrong); real materials come next.

Run with Outfit Studio still holding os_convert's project (do not close it in between):

    python -I scripts\\armor\\os_export.py --starfield "D:\\...\\Starfield" --name Ralof_outfit --out "<MO2 mods>\\S2S Armor Test"
"""
import argparse
import json
import os
import re
import struct
import sys
from typing import Dict, List, Tuple

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts", "npc"))

from fo4sf import facefit, sfmesh, sfplugin, skyrimhair  # noqa: E402
from fo4sf import nif as nifmod  # noqa: E402
import hkx_to_af  # noqa: E402
import npc_hair  # noqa: E402
import os_convert  # noqa: E402
import os_probe  # noqa: E402

PLUGIN = "S2SArmorTest.esm"
TEMPLATE_ARMOR = "Clothes_Nightwear_01"
CHUNK = 20000                         # get_shape_geometry: at most 20000 vertices per call


# ------------------------------------------------------------------------------------- reading tool answers
def _rows(obj, *keys):
    for k in keys:
        if isinstance(obj, dict) and isinstance(obj.get(k), list):
            return obj[k]
    return None


def columns(fmt: str) -> List[str]:
    """Column names of a format text such as "[triangle index, vertex 1, vertex 2, vertex 3]" (lower case)."""
    return [c.strip().lower() for c in fmt.strip().strip("[]").split(",") if c.strip()]


def listed(answer: dict) -> Dict[str, Tuple[List[str], list]]:
    """{prefix: (columns, rows)} of every "<prefix>List" with a "<prefix>Format" in a tool answer (Outfit Studio's
    form, seen 2026-11-06: "triangleFormat": "[triangle index, vertex 1, vertex 2, vertex 3]", "triangleList")."""
    out = {}
    if not isinstance(answer, dict):
        return out
    for k, v in answer.items():
        if k.endswith("List") and isinstance(v, list):
            fmt = answer.get(k[:-4] + "Format")
            out[k[:-4]] = (columns(fmt) if isinstance(fmt, str) else [], v)
    return out


def _pick(cols: List[str], row, names) -> list:
    idx = [next((i for i, c in enumerate(cols) if c == n), None) for n in names]
    return [row[i] for i in idx] if all(i is not None for i in idx) else None


def _by_index(cols, rows, names, default_cols):
    """{vertex index: values} from rows whose first column is an index; the value columns by name, else by position."""
    out = {}
    for r in rows:
        if not isinstance(r, (list, tuple)):
            continue
        vals = _pick(cols, r, names) if cols else None
        if vals is None:
            vals = list(r[1:1 + default_cols])
        out[int(r[0])] = vals
    return out


def geometry(answer: dict) -> Dict[str, list]:
    """positions / normals / uvs (per vertex, in vertex order) and triangles of a get_shape_geometry answer.
    Accepts Outfit Studio's "<x>List" + "<x>Format" rows (first column the index), plain parallel lists
    ({"positions": [[x, y, z], ...]}) or vertex records ({"vertices": [{"index", "position", "normal", "uv"}]})."""
    out = {}
    for prefix, (cols, rows) in listed(answer).items():
        p = prefix.lower()
        if p.startswith("tri"):
            out["triangles"] = [tuple(int(x) for x in r[-3:]) for r in rows if isinstance(r, (list, tuple))]
            continue
        if p.startswith("pos") or (p.startswith("vert") and "nx" not in cols and "u" not in cols):
            d = _by_index(cols, rows, ["x", "y", "z"], 3)
            out["positions"] = [d[i] for i in sorted(d)]
        elif p.startswith("norm"):
            d = _by_index(cols, rows, ["x", "y", "z"], 3)
            out["normals"] = [d[i] for i in sorted(d)]
        elif p.startswith("uv") or p.startswith("tex"):
            d = _by_index(cols, rows, ["u", "v"], 2)
            out["uvs"] = [d[i] for i in sorted(d)]
        elif p.startswith("vert"):                           # one combined vertex list
            for key, names, n in (("positions", ["x", "y", "z"], 3), ("normals", ["nx", "ny", "nz"], 3),
                                  ("uvs", ["u", "v"], 2)):
                d = {}
                for r in rows:
                    vals = _pick(cols, r, names)
                    if vals is not None:
                        d[int(r[0])] = vals
                if d:
                    out[key] = [d[i] for i in sorted(d)]
    # Outfit Studio's vertex records (verified 2026-11-06): "vertexData": [{"index", "normal", "position", "uv"}]
    verts = next((v for v in (_rows(answer, "vertexData"), _rows(answer, "vertices")) if v and isinstance(v[0], dict)),
                 None)
    if verts:
        verts = sorted(verts, key=lambda v: v.get("index", v.get("vertex", 0)))
        for key, names in (("positions", ("position", "pos")), ("normals", ("normal",)), ("uvs", ("uv", "texCoord"))):
            vals = [next((v[n] for n in names if n in v), None) for v in verts]
            if any(x is not None for x in vals) and key not in out:
                out[key] = vals
    for key, names in (("positions", ("positions",)), ("normals", ("normals",)), ("uvs", ("uvs", "UVs"))):
        rows = _rows(answer, *names)
        if rows is not None and key not in out:
            out[key] = rows
    tris = _rows(answer, "triangles", "tris")
    if tris is not None and "triangles" not in out:
        out["triangles"] = [tuple(t.get("vertices") or t.get("indices") or t.get("points")) if isinstance(t, dict)
                            else tuple(t) for t in tris]
    return out


def weight_list(answer: dict) -> List[Tuple[int, float]]:
    """[(vertex, weight)] of a get_weights answer: "<x>List" rows [vertex, weight] (with a "<x>Format"), or
    {"weights": [{"vertex"/"index", "weight"}] | [[v, w]] | {v: w}}."""
    for prefix, (cols, rows) in listed(answer).items():
        if rows and isinstance(rows[0], (list, tuple)) and len(rows[0]) >= 2:
            wi = next((i for i, c in enumerate(cols) if "weight" in c), len(rows[0]) - 1)
            return [(int(r[0]), float(r[wi])) for r in rows]
    w = answer.get("weights") if isinstance(answer, dict) else None
    if w is None and isinstance(answer, dict):
        w = answer.get("vertices")
    if not (isinstance(w, list) and w and isinstance(w[0], dict)) and isinstance(answer, dict):
        # any list of records that carry a weight ("weightData", "vertexWeights", ...)
        w = next((v for v in answer.values() if isinstance(v, list) and v and isinstance(v[0], dict)
                  and any("weight" in k.lower() for k in v[0])), w)
    if isinstance(w, dict):
        return [(int(k), float(v)) for k, v in w.items()]
    out = []
    for r in w or []:
        if isinstance(r, dict):
            wk = next((k for k in r if "weight" in k.lower()), "value")
            out.append((int(r.get("vertex", r.get("index"))), float(r.get(wk))))
        else:
            out.append((int(r[0]), float(r[1])))
    return out


def bone_names(answer: dict) -> List[str]:
    rows = _rows(answer, "bones") or []
    return [r["name"] if isinstance(r, dict) else str(r) for r in rows]


# ------------------------------------------------------------------------------------------------ geometry
def fit_affine(src: np.ndarray, dst: np.ndarray) -> Tuple[np.ndarray, float]:
    """(4x4 affine mapping src points onto dst, RMS residual in dst units) by least squares."""
    a = np.hstack([src, np.ones((len(src), 1))])
    m, *_ = np.linalg.lstsq(a, dst, rcond=None)
    res = float(np.sqrt(np.mean(np.sum((a @ m - dst) ** 2, axis=1))))
    t = np.eye(4)
    t[:3, :3], t[:3, 3] = m[:3].T, m[3]
    return t, res


def apply(t: np.ndarray, pts) -> np.ndarray:
    p = np.asarray(pts, float).reshape(-1, 3)
    return p @ t[:3, :3].T + t[:3, 3]


def turn_normals(t: np.ndarray, normals) -> np.ndarray:
    n = np.asarray(normals, float).reshape(-1, 3) @ np.linalg.inv(t[:3, :3])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def tangents(pos: np.ndarray, nor: np.ndarray, uvs, tris) -> np.ndarray:
    """Per-vertex tangents from the UV gradients (Lengyel), orthogonalised against the normals."""
    t = np.zeros_like(pos)
    uv = np.asarray(uvs, float).reshape(-1, 2) if len(uvs) else np.zeros((len(pos), 2))
    for a, b, c in tris:
        e1, e2 = pos[b] - pos[a], pos[c] - pos[a]
        d1, d2 = uv[b] - uv[a], uv[c] - uv[a]
        r = d1[0] * d2[1] - d2[0] * d1[1]
        if abs(r) < 1e-12:
            continue
        tv = (e1 * d2[1] - e2 * d1[1]) / r
        t[[a, b, c]] += tv
    t -= nor * np.sum(t * nor, axis=1, keepdims=True)
    bad = np.linalg.norm(t, axis=1) < 1e-9
    if bad.any():                              # no usable UVs: any direction across the normal
        alt = np.cross(nor[bad], np.array([0.0, 0.0, 1.0]))
        alt[np.linalg.norm(alt, axis=1) < 1e-9] = (1.0, 0.0, 0.0)
        t[bad] = alt
    return t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)


def limit_weights(per_vertex: List[Dict[str, float]], k: int = skyrimhair.MAX_WEIGHTS) -> List[List[Tuple[str, float]]]:
    out = []
    for d in per_vertex:
        top = sorted(d.items(), key=lambda kv: -kv[1])[:k]
        s = sum(w for _b, w in top)
        out.append([(b, w / s) for b, w in top] if s > 0 else [])
    return out


# ------------------------------------------------------------------------------------------------ pulling
def pull_shape(s, shape: str, count: int) -> Dict:
    """Geometry and weights of one shape of the open project."""
    geo = {"positions": [], "normals": [], "uvs": []}
    tris, last_keys = None, []
    for start in range(0, max(count, 1), CHUNK):
        inc = ["positions", "normals", "uvs"] + (["triangles"] if start == 0 else [])
        raw = s("get_shape_geometry", shape=shape, start=start, count=min(CHUNK, count - start), include=inc)
        last_keys = list(raw.keys()) if isinstance(raw, dict) else []
        g = geometry(raw)
        for k in geo:
            geo[k] += list(g.get(k) or [])
        if start == 0:
            tris = g.get("triangles")
    if len(geo["positions"]) != count:
        raise os_convert.StepFailed(f"{shape}: {len(geo['positions'])} positions read, {count} vertices "
                                    f"(answer keys: {sorted(last_keys)})")
    if not tris:
        raise os_convert.StepFailed(f"{shape}: no triangles in get_shape_geometry's answer")
    per = [dict() for _ in range(count)]
    for b in bone_names(s("list_bones", shape=shape)):
        for v, w in weight_list(s("get_weights", shape=shape, bone=b, all=True)):
            if 0 <= v < count and w > 0:
                per[v][b] = per[v].get(b, 0.0) + w
    return dict(geo, triangles=tris, weights=per)


def vertex_counts(s) -> Dict[str, int]:
    return {r["name"]: r.get("vertices", 0) for r in s("list_shapes").get("shapes", [])}


# ------------------------------------------------------------------------------------------------ plugin
SKIN_TEMPLATE_ADDON = "AA_Clothes_Nightwear_01_Skin"   # vanilla outfit skin addon (slot 13, body material)
BODY_SLOT = 3                                          # the Starfield slot that hides the naked body
SKIN_SLOT = 13                                         # the skin addon's slot (Misc 1)


def armor_records(sf_esm: str, nif_rel: str, name: str, masters: int, full: str, drop=(), slots=None,
                  skin_nif_rel: str = None):
    """[ARMA, ARMO, OTFT] copied from the vanilla template armor with the worn model pointed at nif_rel (Data-relative
    under meshes\\), new EditorIDs and FormIDs. Returns (records, report)."""
    recs = {fid: (t, h, subs) for t, h, subs, fid in sfplugin.records(sf_esm, [b"ARMO", b"ARMA", b"OTFT"])}
    armo = next(((fid, r) for fid, r in recs.items() if r[0] == b"ARMO" and sfplugin.edid(r[2]) == TEMPLATE_ARMOR),
                None)
    if armo is None:
        raise SystemExit(f"no ARMO {TEMPLATE_ARMOR} in {sf_esm}")
    addon = next((struct.unpack_from("<I", bytes(d), 0)[0] for s, d in armo[1][2] if s == b"MODL" and len(d) >= 4
                  and struct.unpack_from("<I", bytes(d), 0)[0] in recs), None)
    if addon is None:
        raise SystemExit(f"{TEMPLATE_ARMOR}: no ARMA")
    otft = next(r for r in recs.values() if r[0] == b"OTFT")
    a_fid, o_fid, t_fid = (sfplugin.new_form_id(i, masters) for i in range(3))
    _t, ah, asubs = recs[addon]
    model = sfplugin.zs(nif_rel)
    asubs = [(sub, d) for sub, d in asubs if sub.decode("latin-1") not in drop]
    edits = {b"EDID": sfplugin.zs(f"S2S_{name}_AA"), b"MOD2": model, b"MOD3": model}
    if slots is not None:                         # BO64: which body slots the addon covers (3 hides the naked body)
        edits[b"BO64"] = slot_bits(slots, dict(asubs).get(b"BO64"))
    arma = (b"ARMA", ah, sfplugin.edit(asubs, edits), a_fid)
    skin = None
    if skin_nif_rel:
        # the skin piece as its own addon, copied from the vanilla outfit skin addon (2026-11-06: inside the clothing
        # addon it kept one size and the default skin tone; the vanilla skin addon follows both)
        tpl = next(((fid, r) for fid, r in recs.items() if r[0] == b"ARMA" and sfplugin.edid(r[2]) ==
                    SKIN_TEMPLATE_ADDON), None)
        if tpl is None:
            raise SystemExit(f"no ARMA {SKIN_TEMPLATE_ADDON} in {sf_esm}")
        s_fid = sfplugin.new_form_id(3, masters)
        sm = sfplugin.zs(skin_nif_rel)
        skin = (b"ARMA", tpl[1][1], sfplugin.edit(list(tpl[1][2]), {b"EDID": sfplugin.zs(f"S2S_{name}_Skin_AA"),
                                                                     b"MOD2": sm, b"MOD3": sm}), s_fid)
    # the addon list (INDX + MODL pairs in vanilla ARMOs) rebuilt with ours: the clothing addon, then the skin one
    addons = [a_fid] + ([skin[3]] if skin is not None else [])
    src = armo[1][2]
    has_indx = any(s == b"INDX" for s, _d in src)
    first_modl = next(bytes(d) for s, d in src if s == b"MODL" and len(d) >= 4
                      and struct.unpack_from("<I", bytes(d), 0)[0] in recs)
    osubs, placed = [], False
    for i, (s, d) in enumerate(src):
        is_addon = s == b"MODL" and len(d) >= 4 and struct.unpack_from("<I", bytes(d), 0)[0] in recs
        is_indx = s == b"INDX" and i + 1 < len(src) and src[i + 1][0] == b"MODL"
        if is_addon or is_indx:
            if not placed:
                for k, fid in enumerate(addons):
                    if has_indx:
                        osubs.append((b"INDX", struct.pack("<H", k)))
                    osubs.append((b"MODL", struct.pack("<I", fid) + first_modl[4:]))
                placed = True
            continue
        osubs.append((s, d))
    oedits = {b"EDID": sfplugin.zs(f"S2S_{name}"), b"FULL": sfplugin.zs(full)}
    if slots is not None and b"BO64" in dict(osubs):
        oedits[b"BO64"] = slot_bits(slots, dict(osubs).get(b"BO64"))
    osubs = sfplugin.edit(osubs, oedits)
    armor = (b"ARMO", armo[1][1], osubs, o_fid)
    outfit = (b"OTFT", otft[1], [(b"EDID", sfplugin.zs(f"S2S_{name}_Outfit")), (b"INAM", struct.pack("<I", o_fid))],
              t_fid)
    rep = {"template": TEMPLATE_ARMOR, "template_addon": f"{addon:08X}", "ARMA": f"{a_fid:08X}",
           "ARMO": f"{o_fid:08X}", "OTFT": f"{t_fid:08X}", "model": nif_rel}
    if skin is not None:
        rep.update(skin_ARMA=f"{skin[3]:08X}", skin_model=skin_nif_rel)
        return [arma, skin, armor, outfit], rep
    return [arma, armor, outfit], rep


# one addon per shape (2026-11-06, verified with morph_ref_probe: an ARMA's NAM4 / NAM6 name ONE MRPH record each, and
# the MRPH's TCMP names the folder holding morph.dat; our copied addon still named the nightwear's lower-body morph, so
# its slider data hit our first shape by vertex number and our own morph.dat files were never read)
PART_SLOTS = ([3, 5], [7], [8], [9], [10], [11], [12])   # gear parts in order; the skin part keeps its template's slots


def part_slug(shape_name: str) -> str:
    """A file name for a part. Keeps a ':N' suffix as '_N' (2026-11-07: Farengar's 'boots:0' and 'boots:1' both
    became boots.nif and one overwrote the other)."""
    return re.sub(r"[^A-Za-z0-9_]+", "_", shape_name).strip("_") or "Shape"


def part_nif(name: str, shape_name: str) -> str:
    return f"S2S\\{name}\\{part_slug(shape_name)}.nif"


def morph_folder(nif_rel: str, shape_name: str) -> str:
    """The MRPH TCMP text for a part: the folder gearfit.morph_path writes morph.dat into, Windows style."""
    stem = nif_rel[:-4] if nif_rel.lower().endswith(".nif") else nif_rel
    return f"Meshes\\Morphs\\{stem}\\Chargen\\{shape_name.split(':')[0]}"


def replace_text(d: bytes, new: str) -> bytes:
    """A field whose longest printable run (the template's path) is replaced by `new`; a u16 / u32 length just before
    the run (counting the run, or the run plus its terminating zero) is updated to match."""
    d = bytes(d)
    runs = list(re.finditer(rb"[ -~]{4,}", d))
    nb = new.encode("latin-1")
    if not runs:
        return nb + b"\0"
    m = max(runs, key=lambda r: len(r.group(0)))
    a, b = m.span()
    old = b - a
    head, tail = bytearray(d[:a]), d[b:]
    for size, fmt in ((2, "<H"), (4, "<I")):
        if len(head) >= size:
            v, = struct.unpack_from(fmt, head, len(head) - size)
            if v in (old, old + 1):
                struct.pack_into(fmt, head, len(head) - size, len(nb) + (v - old))
                break
    return bytes(head) + nb + tail


def u32_offsets(d: bytes, value: int) -> list:
    d = bytes(d)
    return [i for i in range(0, len(d) - 3) if struct.unpack_from("<I", d, i)[0] == value]


def _fid(d) -> int:
    return struct.unpack_from("<I", bytes(d), 0)[0] if d is not None and len(d) >= 4 else 0


def with_fields(subs, fields: Dict[bytes, bytes]) -> list:
    """subs with each of `fields` replaced in place, or, if missing, added after the last model field (MOD*)."""
    out = sfplugin.edit(list(subs), {k: v for k, v in fields.items() if any(s == k for s, _d in subs)})
    missing = [(k, v) for k, v in fields.items() if not any(s == k for s, _d in subs)]
    if missing:
        at = max([i + 1 for i, (s, _d) in enumerate(out) if s.startswith(b"MOD")] or [len(out)])
        out[at:at] = missing
    return out


CHILD_TEMPLATE_ARMOR = "Clothes_Child_CoraCoe_NOTPLAYABLE"   # Starfield's own child outfit (one addon, slot 3)


def part_templates(sf_esm: str, child: bool = False) -> dict:
    """The vanilla records our addons, morphs, armors and outfits are copied from: {"recs", "armo" (fid, record) of
    TEMPLATE_ARMOR, "gear" its first addon, "skin" SKIN_TEMPLATE_ADDON's addon or None, "otft" any outfit,
    "is_addon", "child"}. child: Starfield's own child outfit (CHILD_TEMPLATE_ARMOR) for the armor, its addon for every
    part, skin pieces too (2026-11-20, owner: children headless in our clothes built on the adult nightwear's records,
    with or without its morphs; Starfield's child addons differ from it in every other field too)."""
    recs = {fid: (t, h, subs) for t, h, subs, fid in sfplugin.records(sf_esm, [b"ARMO", b"ARMA", b"OTFT", b"MRPH"])}
    name = CHILD_TEMPLATE_ARMOR if child else TEMPLATE_ARMOR
    armo = next(((fid, r) for fid, r in recs.items() if r[0] == b"ARMO" and sfplugin.edid(r[2]) == name), None)
    if armo is None and child:
        return part_templates(sf_esm)
    if armo is None:
        raise SystemExit(f"no ARMO {TEMPLATE_ARMOR} in {sf_esm}")
    is_addon = lambda d: len(d) >= 4 and recs.get(_fid(d), (None,))[0] == b"ARMA"      # noqa: E731
    gear_tpl = next((_fid(d) for s, d in armo[1][2] if s == b"MODL" and is_addon(d)), None)
    if gear_tpl is None:
        raise SystemExit(f"{TEMPLATE_ARMOR}: no ARMA")
    skin_tpl = gear_tpl if child else next((fid for fid, r in recs.items()
                                            if r[0] == b"ARMA" and sfplugin.edid(r[2]) == SKIN_TEMPLATE_ADDON), None)
    otft = next(r for r in recs.values() if r[0] == b"OTFT")
    return {"recs": recs, "armo": armo, "gear": gear_tpl, "skin": skin_tpl, "otft": otft, "is_addon": is_addon,
            "child": child, "name": name}


def child_models(subs, male, female) -> list:
    """An addon copied from a one-model child addon (MOD2, its FLLD run) with our models: MOD2 the male model (the
    female's when there is none), MOD3 the female model placed after MOD2's first FLLD (as the vanilla two-sex
    addons: MOD2, FLLD, MOD3, FLLD ...) when it differs; any MOD3 of the template dropped."""
    first = male or female
    out, placed = [], False
    subs = [(s_, d) for s_, d in subs if s_ != b"MOD3"]
    for i, (s_, d) in enumerate(subs):
        if s_ == b"MOD2":
            d = sfplugin.zs(first)
        out.append((s_, d))
        if (s_ == b"FLLD" and not placed and any(x == b"MOD2" for x, _ in out) and female and male
                and female != male):
            out.append((b"MOD3", sfplugin.zs(female)))
            placed = True
    return out


def morph_template(t: dict, addon_subs):
    """The MRPH the addon template names (NAM4), else the gear template's; None when neither names one."""
    recs = t["recs"]
    m_tpl = recs.get(_fid(dict(addon_subs).get(b"NAM4")))
    if m_tpl is None or m_tpl[0] != b"MRPH":       # skin template without its own morph: the gear template's
        m_tpl = recs.get(_fid(dict(recs[t["gear"]][2]).get(b"NAM4")))
    return m_tpl if m_tpl is not None and m_tpl[0] == b"MRPH" else None


def morph_record(m_tpl, edid: str, folder: str, vertices, template_vertices, fid: int):
    """(MRPH record, report) copied from m_tpl: TCMP pointed at `folder`, a u32 in MOBC equal to template_vertices
    set to `vertices`."""
    medits = {b"EDID": sfplugin.zs(edid)}
    msubs = dict(m_tpl[2])
    if b"TCMP" in msubs:
        medits[b"TCMP"] = replace_text(msubs[b"TCMP"], folder)
    mobc = bytes(msubs.get(b"MOBC", b""))
    info = {"MOBC_template": mobc.hex()}
    if mobc and template_vertices and vertices:
        at = u32_offsets(mobc, int(template_vertices))
        if at:
            b = bytearray(mobc)
            for i in at:
                struct.pack_into("<I", b, i, int(vertices))
            medits[b"MOBC"] = bytes(b)
    info["MOBC"] = bytes(medits.get(b"MOBC", mobc)).hex()
    info.update(MRPH=f"{fid:08X}", morph_folder=folder,
                template_morph_folder=sfplugin_zstring(msubs.get(b"TCMP", b"")[2:]
                                                       if _len_prefixed(msubs.get(b"TCMP", b"")) else
                                                       msubs.get(b"TCMP", b"")))
    return (b"MRPH", m_tpl[1], sfplugin.edit(list(m_tpl[2]), medits), fid), info


def armor_record(t: dict, addons, edid: str, full: str, slots, fid: int):
    """(ARMO record, template INDX / MODL pairs): TEMPLATE_ARMOR with its addon list replaced by `addons` (INDX 0 on
    each when the template numbers them) and its biped slots by `slots`."""
    src = t["armo"][1][2]
    is_addon = t["is_addon"]
    has_indx = any(s == b"INDX" for s, _d in src)
    first_modl = next(bytes(d) for s, d in src if s == b"MODL" and is_addon(d))
    indx = [(bytes(src[i][1]).hex(), f"{_fid(src[i + 1][1]):08X}") for i in range(len(src) - 1)
            if src[i][0] == b"INDX" and src[i + 1][0] == b"MODL"]
    osubs, placed = [], False
    for i, (s, d) in enumerate(src):
        addon_field = s == b"MODL" and is_addon(d)
        indx_field = s == b"INDX" and i + 1 < len(src) and src[i + 1][0] == b"MODL"
        if addon_field or indx_field:
            if not placed:
                for a_fid in addons:
                    if has_indx:
                        # INDX 0 on every addon (2026-11-06: numbered 0, 1, 2, 3 only the first addon showed; as in
                        # Fallout 4, INDX looks like the armor's variant index, not a list position)
                        osubs.append((b"INDX", struct.pack("<H", 0)))
                    osubs.append((b"MODL", struct.pack("<I", a_fid) + first_modl[4:]))
                placed = True
            continue
        osubs.append((s, d))
    oedits = {b"EDID": sfplugin.zs(edid), b"FULL": sfplugin.zs(full)}
    if b"BO64" in dict(osubs):
        oedits[b"BO64"] = slot_bits(slots, dict(osubs).get(b"BO64"))
    return (b"ARMO", t["armo"][1][1], sfplugin.edit(osubs, oedits), fid), indx


def outfit_record(t: dict, edid: str, armor_fids, fid: int):
    """An OTFT holding the given armors (INAM: one u32 per item)."""
    return (b"OTFT", t["otft"][1], [(b"EDID", sfplugin.zs(edid)),
                                    (b"INAM", b"".join(struct.pack("<I", x) for x in armor_fids))], fid)


def armor_records_parts(sf_esm: str, name: str, masters: int, full: str, parts, drop=(), template_vertices=None,
                        variants: bool = False, start: int = 0, reuse=None):
    """ARMA + MRPH per part, then ARMO and OTFT. parts: [{"shape", "nif", "vertices", "skin": bool, "slots": list or
    None}]. Gear parts copy the template armor's addon, the skin part AA_Clothes_Nightwear_01_Skin; each part's MRPH
    is a copy of the morph record its template addon names (NAM4), with TCMP pointed at the part's morph folder, and
    the part's NAM4 / NAM6 point at it. MOBC (meaning unknown): copied, except a u32 in it equal to the template
    model's vertex count (template_vertices) becomes the part's vertex count. Returns (records, report)."""
    t = part_templates(sf_esm)
    recs, gear_tpl, skin_tpl = t["recs"], t["gear"], t["skin"]
    nxt = iter(range(start, 10 ** 6))
    out, addons, rep = [], [], {"template": TEMPLATE_ARMOR, "template_addon": f"{gear_tpl:08X}", "parts": []}
    gear_i = 0
    for p in parts:
        tpl = skin_tpl if p.get("skin") else gear_tpl
        if tpl is None:
            raise SystemExit(f"no ARMA {SKIN_TEMPLATE_ADDON} in {sf_esm}")
        _t, ah, asubs = recs[tpl]
        asubs = [(s, d) for s, d in asubs if s.decode("latin-1") not in drop]
        a_fid = sfplugin.new_form_id(next(nxt), masters)
        key = part_slug(p["shape"])
        model = sfplugin.zs(p["nif"])
        edits = {b"EDID": sfplugin.zs(f"S2S_{name}_{key}_AA"), b"MOD2": model, b"MOD3": model}
        slots = p.get("slots")
        if slots is None and not p.get("skin"):
            slots = PART_SLOTS[min(gear_i, len(PART_SLOTS) - 1)]
        if not p.get("skin"):
            gear_i += 1
        if slots is not None:
            edits[b"BO64"] = slot_bits(slots, dict(asubs).get(b"BO64"))
        row = {"shape": p["shape"], "model": p["nif"], "ARMA": f"{a_fid:08X}", "template": sfplugin.edid(asubs),
               "slots": slots if slots is not None else _slot_list(dict(asubs).get(b"BO64"))}
        m_tpl = morph_template(t, asubs)
        if m_tpl is not None:
            m_fid = sfplugin.new_form_id(next(nxt), masters)
            folder = p.get("morph_folder") or morph_folder(p["nif"], p["shape"])
            out_m, info = morph_record(m_tpl, f"S2S_{name}_{key}_Morph", folder, p.get("vertices"),
                                       template_vertices, m_fid)
            edits_m = {b"NAM4": struct.pack("<I", m_fid), b"NAM6": struct.pack("<I", m_fid)}
            row.update(info)
        else:
            out_m, edits_m = None, {}
            row["MRPH"] = None
        arma = (b"ARMA", ah, with_fields(sfplugin.edit(asubs, edits), edits_m), a_fid)
        out.append(arma)
        if out_m is not None:
            out.append(out_m)
        addons.append(a_fid)
        rep["parts"].append(row)
    o_fid, t_fid = (sfplugin.new_form_id(next(nxt), masters) for _ in range(2))
    reuse = reuse or {}
    o_fid = reuse.get(f"S2S_{name}", o_fid)
    t_fid = reuse.get(f"S2S_{name}_Outfit", t_fid)
    union = sorted({b for r in rep["parts"] for b in r["slots"]})
    armor, rep["template_indx"] = armor_record(t, addons, f"S2S_{name}", full, union, o_fid)
    outfit = outfit_record(t, f"S2S_{name}_Outfit", [o_fid], t_fid)
    rep.update(ARMO=f"{o_fid:08X}", OTFT=f"{t_fid:08X}", slots=union)
    extra = test_variants(out, armor, name, full, masters, nxt) if variants else []
    rep["variants"] = [{"ARMO": f"{r[3]:08X}", "name": sfplugin_zstring(dict(r[2])[b"FULL"])}
                       for r in extra if r[0] == b"ARMO"]
    return out + [armor, outfit] + extra, rep


# Clothing converted per item, both sexes (2026-11-09, owner: "use however starfield does the male and female version
# of the same outfit ... with the right id so everyone thats supposed to wear that clothing wears it, male or female").
# Both games' ARMA carry a male and a female model (MOD2 / MOD3, xEdit wbDefinitionsTES5 / wbDefinitionsSF1) and the
# engine picks by the wearer's sex; Starfield adds a slider morph per sex (NAM4 male, NAM6 female).
SEX_FIELDS = {"male": (b"MOD2", b"NAM4", "M"), "female": (b"MOD3", b"NAM6", "F")}


def item_records(sf_esm: str, items, outfits=(), fid_of=None, template_vertices=None, race=None, extra_armo=None):
    """ARMA (+ one MRPH per sex) per part pair, one ARMO per Skyrim armor, one OTFT per Skyrim outfit.
    items: [{"edid": Skyrim ARMO EditorID, "full", "pairs": [{"key", "skin": bool, "slots": list or None,
    "male": row or None, "female": row or None}], "extra_addons" (optional): [{"ARMA": FormID, "slots": Starfield
    slots, "male": model, "female": model}] made elsewhere (a hooded robe's hood, item_convert.head_gear)}],
    row = {"shape", "nif", "vertices"} (gear_fit --stage);
    outfits: [{"edid": Skyrim OTFT EditorID, "items": [Skyrim ARMO EditorIDs]}]; fid_of(EditorID) -> FormID (kept
    across runs by the caller). A pair with one sex only gets that sex's model and morph and no field for the other
    (in-game behaviour unchecked). EditorIDs: S2S_<ARMO>, S2S_<ARMO>_<key>_AA, S2S_<ARMO>_<key>_<M|F>_Morph,
    S2S_<OTFT>. race: a RACE FormID for the addons' and armors' RNAM (children's clothes: ChildRace, as Starfield's
    child outfits, AA_Clothes_Child_CoraCoe_NOTPLAYABLE RNAM 002AABCD; else the templates'); those addons also have no
    morph records and no additional races, as the vanilla child addons. extra_armo: {Skyrim ARMO EditorID: FormID} of
    items made elsewhere that the outfits list too (item_convert's head gear, helmet_pack.HeadGear). Returns (records,
    report)."""
    t = part_templates(sf_esm, child=race is not None)
    race_edit = {b"RNAM": struct.pack("<I", race)} if race is not None else {}
    recs = t["recs"]
    out, armors, rep = [], [], {"template": t["name"], "items": [], "outfits": []}
    armo_fid = {}
    for it in items:
        base = f"S2S_{it['edid']}"
        addons, rows = [], []
        gear_slots = sorted({b for pr in it["pairs"] if not pr.get("skin") for b in (pr.get("slots") or [])})
        for pr in it["pairs"]:
            tpl = t["skin"] if pr.get("skin") else t["gear"]
            if pr.get("skin") and pr.get("slots") is None and gear_slots and BODY_SLOT not in gear_slots:
                # 2026-11-09 (owner: Orgnar in the barkeeper clothes and shoes showed skin through the shirt; without
                # the shoes it was right): every skin piece took the vanilla skin addon's slot 13, so a pair of shoes
                # with a bit of skin claimed the shirt's skin slot. An item that does not cover the body keeps its
                # skin piece in its own slots.
                pr = dict(pr, slots=gear_slots)
            if pr.get("skin") and pr.get("slots") is None and t["child"]:
                pr = dict(pr, slots=[SKIN_SLOT])     # the child template's addon is on the body slot, not the skin's
            if tpl is None:
                raise SystemExit(f"no ARMA {SKIN_TEMPLATE_ADDON} in {sf_esm}")
            _t, ah, asubs = recs[tpl]
            key = part_slug(pr["key"])
            a_fid = fid_of(f"{base}_{key}_AA")
            edits, drop, morphs = {b"EDID": sfplugin.zs(f"{base}_{key}_AA"), **race_edit}, [], {}
            if pr.get("slots") is not None:
                edits[b"BO64"] = slot_bits(pr["slots"], dict(asubs).get(b"BO64"))
            row = {"key": key, "ARMA": f"{a_fid:08X}", "template": sfplugin.edid(asubs),
                   "slots": pr["slots"] if pr.get("slots") is not None else _slot_list(dict(asubs).get(b"BO64"))}
            m_tpl = morph_template(t, asubs)
            if race is not None:
                # 2026-11-20 (owner, in game: Dorthe's head, hair and neck vanished with our children's clothes on and
                # came back with unequipall; the shoes alone, one part on slot 7, hid it too): Starfield's child addons
                # carry no body-slider morph (NAM4 / NAM6) and no additional races (MODL; the nightwear template names
                # 001EE4DA), our template's addons do. Children's addons get neither, as the vanilla child ones.
                m_tpl = None
                drop += [b"NAM4", b"NAM6", b"MODL"]
            for sex, (mod, nam, tag) in SEX_FIELDS.items():
                r = pr.get(sex)
                if not r:
                    drop += [mod, nam]
                    row[sex] = None
                    continue
                if not t["child"]:
                    edits[mod] = sfplugin.zs(r["nif"])
                row[sex] = {"shape": r["shape"], "model": r["nif"], "MRPH": None}
                if m_tpl is not None:
                    m_edid = f"{base}_{key}_{tag}_Morph"
                    m_rec, info = morph_record(m_tpl, m_edid, r.get("morph_folder") or morph_folder(r["nif"], r["shape"]),
                                               r.get("vertices"), template_vertices, fid_of(m_edid))
                    out.append(m_rec)
                    morphs[nam] = struct.pack("<I", m_rec[3])
                    row[sex].update(MRPH=info["MRPH"], morph_folder=info["morph_folder"])
            row["one_sex"] = None if (row["male"] and row["female"]) else ("male" if row["male"] else "female")
            if t["child"]:
                subs = child_models(sfplugin.edit(list(asubs), edits, drop=[d_ for d_ in drop
                                                                         if d_ not in (b"MOD2", b"MOD3")]),
                                    (pr.get("male") or {}).get("nif"), (pr.get("female") or {}).get("nif"))
            else:
                subs = with_fields(sfplugin.edit(list(asubs), edits, drop=drop), morphs)
            out.append((b"ARMA", ah, subs, a_fid))
            addons.append(a_fid)
            rows.append(row)
        for x in it.get("extra_addons") or ():
            addons.append(x["ARMA"])
            rows.append({"key": x.get("key", "Head"), "ARMA": f"{x['ARMA']:08X}", "template": "head apparel",
                         "slots": list(x["slots"]), "one_sex": None,
                         **{sx: ({"model": x[sx], "MRPH": None} if x.get(sx) else None) for sx in ("male", "female")}})
        if not addons:
            rep["items"].append({"edid": it["edid"], "ARMO": None, "parts": [], "note": "no parts"})
            continue
        o_fid = fid_of(base)
        union = sorted({b for r in rows for b in r["slots"]})
        armor, _indx = armor_record(t, addons, base, it.get("full") or it["edid"], union, o_fid)
        if race_edit and any(sg == b"RNAM" for sg, _d in armor[2]):
            armor = (armor[0], armor[1], sfplugin.edit(list(armor[2]), race_edit), armor[3])
        armors.append(armor)
        armo_fid[it["edid"].lower()] = o_fid
        rep["items"].append({"edid": it["edid"], "ARMO": f"{o_fid:08X}", "full": it.get("full"), "slots": union,
                             "parts": rows})
    armo_fid.update({k.lower(): v for k, v in (extra_armo or {}).items()})
    otfts = []
    for o in outfits:
        have = [armo_fid[e.lower()] for e in o["items"] if e.lower() in armo_fid]
        missing = [e for e in o["items"] if e.lower() not in armo_fid]
        row = {"edid": o["edid"], "OTFT": None, "items": [f"{x:08X}" for x in have], "missing": missing}
        if have:
            t_fid = fid_of(f"S2S_{o['edid']}")
            otfts.append(outfit_record(t, f"S2S_{o['edid']}", have, t_fid))
            row["OTFT"] = f"{t_fid:08X}"
        rep["outfits"].append(row)
    return out + armors + otfts, rep


VARIANT_SLOTS = [3, 5, 7]    # what the single-NIF addon covered (it showed every piece)


def test_variants(parts_recs, armor, name: str, full: str, masters: int, nxt) -> list:
    """Two more armors for telling causes apart in one game session (2026-11-06: with one addon per shape the boots
    stood up as two pillars and the cuffs did not show; the coat and skin were fine): "[no morph]", every addon
    copied without NAM4 / NAM6; "[same slots]", every gear addon on slots VARIANT_SLOTS (morphs kept)."""
    arma = [r for r in parts_recs if r[0] == b"ARMA"]
    out = []

    def armor_with(tag, fids):
        a_subs, k = [], 0
        for s, d in armor[2]:
            if s == b"MODL" and len(d) >= 4 and _fid(d) in fids:
                d = struct.pack("<I", fids[_fid(d)]) + bytes(d)[4:]
            a_subs.append((s, d))
        a_subs = sfplugin.edit(a_subs, {b"EDID": sfplugin.zs(f"S2S_{name}_{tag}"),
                                        b"FULL": sfplugin.zs(f"{full} [{tag.replace('_', ' ').lower()}]")})
        out.append((b"ARMO", armor[1], a_subs, sfplugin.new_form_id(next(nxt), masters)))
    fids = {}
    for t, h, subs, fid in arma:
        nf = sfplugin.new_form_id(next(nxt), masters)
        fids[fid] = nf
        out.append((t, h, sfplugin.edit(list(subs), {b"EDID": sfplugin.zs(sfplugin.edid(subs) + "_NoMorph")},
                                        drop=[b"NAM4", b"NAM6"]), nf))
    armor_with("No_Morph", fids)
    fids = {}
    for t, h, subs, fid in arma:
        if sfplugin.edid(subs).endswith("_S2S_Skin_AA"):
            continue
        nf = sfplugin.new_form_id(next(nxt), masters)
        fids[fid] = nf
        out.append((t, h, sfplugin.edit(list(subs), {b"EDID": sfplugin.zs(sfplugin.edid(subs) + "_SameSlots"),
                                                     b"BO64": slot_bits(VARIANT_SLOTS, dict(subs).get(b"BO64"))}),
                    nf))
    armor_with("Same_Slots", fids)
    return out


def _len_prefixed(d) -> bool:
    d = bytes(d)
    return len(d) >= 2 and struct.unpack_from("<H", d, 0)[0] in (len(d) - 2, len(d) - 3)


def _slot_list(bo64) -> list:
    if not bo64:
        return []
    v = int.from_bytes(bytes(bo64)[:8], "little")
    return [i for i in range(64) if v >> i & 1]


def slot_bits(slots, old=None) -> bytes:
    """A BO64 field with these slot bits set (the field's other bytes after the first 8 kept)."""
    v = 0
    for b in slots:
        v |= 1 << int(b)
    tail = bytes(old)[8:] if old is not None else b""
    return v.to_bytes(8, "little") + tail


def nif_material(nif_bytes: bytes) -> str:
    m = re.search(rb"[Mm]aterials\\[\x20-\x7e]+?\.mat", nif_bytes)
    return m.group(0).decode("latin-1") if m else ""


# ------------------------------------------------------------------------------------------------ main
def export(client, sf_data: str, name: str, out: str, max_residual: float = 0.002, skip=(), reverse=False) -> Dict:
    s = os_convert.Session(client, os.path.join(out, "_os_export"))
    rep = {"steps": s.rows}
    status = s("get_status")
    body = (status.get("reference") or {}).get("shape")
    gear = [n for n in status.get("outfitShapes", []) if n != body]
    skipped = [n for n in gear if n.lower() in {x.lower() for x in skip}]
    gear = [n for n in gear if n not in skipped]
    rep["skipped"] = skipped
    if reverse:
        gear = gear[::-1]
    if not body or not gear:
        raise os_convert.StepFailed("open project has no reference body or no gear: run os_convert.py first")
    counts = vertex_counts(s)
    female = "_f" in body.lower() or "naked_f" in body.lower()
    nif_bytes, _ = hkx_to_af.vanilla_file(os_convert.SF_BODY[female], sf_data)
    paths, _skin = facefit.starfield_head_parts(nif_bytes)
    real, _w = facefit.mesh_arrays(sfmesh.parse(hkx_to_af.vanilla_file(
        "geometries/" + paths[0].replace("\\", "/") + ".mesh", sf_data)[0]))
    shown = pull_shape(s, body, counts[body])["positions"]
    if len(shown) != len(real):
        raise os_convert.StepFailed(f"body: {len(shown)} vertices in Outfit Studio, {len(real)} in the game's mesh")
    t, res = fit_affine(np.asarray(shown, float), real)
    rep["calibration"] = {"rms_m": res, "matrix": t.round(6).tolist(),
                          "scale": float(np.cbrt(abs(np.linalg.det(t[:3, :3]))))}
    if res > max_residual:
        raise os_convert.StepFailed(f"body calibration residual {res:.4f} m > {max_residual} m")
    shapes = []
    for g in gear:
        d = pull_shape(s, g, counts[g])
        pos = apply(t, d["positions"])
        nor = turn_normals(t, d["normals"]) if len(d["normals"]) == len(pos) else np.tile([0.0, 0.0, 1.0], (len(pos), 1))
        uv = [tuple(map(float, u)) for u in d["uvs"]] if len(d["uvs"]) == len(pos) else [(0.0, 0.0)] * len(pos)
        tri = [tuple(int(i) for i in x) for x in d["triangles"]]
        w = limit_weights(d["weights"])
        missing = sum(1 for x in w if not x)
        shapes.append(skyrimhair.HairShape(g.encode("latin-1"), pos, nor, tangents(pos, nor, uv, tri), uv, tri, w,
                                           -1, -1, -1, colors=[(255, 255, 255, 255)] * len(pos)))
        rep.setdefault("shapes", {})[g] = {"vertices": len(pos), "triangles": len(tri), "unweighted": missing,
                                           "bones": sorted({b for x in w for b, _ in x})}
    world = npc_hair.skeleton_world(hkx_to_af.vanilla_file(npc_hair.SF_SKELETON, sf_data)[0])
    unknown = sorted({b for sh in shapes for x in sh.weights for b, _ in x} - set(world))
    if unknown:
        raise os_convert.StepFailed(f"bones not in Starfield's skeleton: {unknown}")
    body_binds = dict(zip([b.decode("latin-1") for b in _skin.get("bones", [])], _skin.get("binds", [])))
    unbound = sorted({b for sh in shapes for x in sh.weights for b, _ in x} - set(body_binds))
    if unbound:
        raise os_convert.StepFailed(f"bones the body is not skinned to: {unbound}")
    rep["body_transform"] = shape_transform(nif_bytes)
    return dict(rep, shapes_data=shapes, world=world, body_binds=body_binds)


def shape_transform(nif_bytes: bytes):
    """(translation, rotation 9) of the first BSGeometry of a NIF: the lift vanilla worn meshes give their shapes
    (vertices stay in the body mesh's space)."""
    from fo4sf import sfnif
    try:
        n = nifmod.parse(nif_bytes)
    except Exception:                               # not a NIF (synthetic tests): no offset
        return [0.0, 0.0, 0.0], [1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0]
    for i, b in enumerate(n.blocks):
        if n.type_of(i) == "BSGeometry":
            g = sfnif.parse_bsgeometry(b)
            return [round(float(x), 6) for x in g.translation], [round(float(x), 6) for x in g.rotation]
    return [0.0, 0.0, 0.0], [1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0]


def anchor_shape(body_binds: Dict[str, tuple], bone: str = "C_Chest"):
    """A 1 mm triangle, all three corners on one bone, to stand first in the NIF (2026-11-06: the game throws a rigid
    bar off the FIRST shape of our NIFs, whichever shape that is; a shape that only moves rigidly cannot stretch)."""
    if bone not in body_binds:
        bone = sorted(body_binds)[0]
    _sp, rot, trans, scale = body_binds[bone]
    r = np.array(rot, float).reshape(3, 3)
    origin = -r.T @ np.array(trans, float) / (float(scale) or 1.0)       # the bone's origin in mesh space
    pos = origin + np.array([[0, 0, 0], [0.001, 0, 0], [0, 0.001, 0]])
    nor = np.tile([0.0, 0.0, 1.0], (3, 1))
    uv = [(0.0, 0.0), (0.01, 0.0), (0.0, 0.01)]
    return skyrimhair.HairShape(b"S2S_Anchor", pos, nor, tangents(pos, nor, uv, [(0, 1, 2)]), uv, [(0, 1, 2)],
                                [[(bone, 1.0)]] * 3, -1, -1, -1, colors=[(255, 255, 255, 255)] * 3)


SPHERE_MARGIN = 0.15   # metres added to the body's per-bone bounding sphere: the gear sits a little outside the body


def body_nif_files(shapes, materials: List[str], body_binds: Dict[str, tuple], out_name: str,
                   transform=None, back_faces=None) -> Dict[str, bytes]:
    """{"meshes/<out_name>.nif", "geometries/...mesh"}: the gear skinned with the naked body's own binds (2026-11-06:
    binds from the skeleton's rest world put the gear in tall pillars in game; the positions are calibrated into the
    body mesh's space, so the body's binds are the ones that match). Spheres: the body's, widened by SPHERE_MARGIN."""
    from fo4sf import convert_static, sfmesh, sfnif
    files, skinned = {}, []
    for i, sh in enumerate(shapes):
        bones = sorted({b for vw in sh.weights for b, _w in vw})
        m = skyrimhair._mesh(sh, bones, bool(back_faces[i]) if back_faces else False)
        data = sfmesh.serialize(m)
        d, f = convert_static.mesh_file_path(data)
        files[f"geometries/{d}/{f}.mesh"] = data
        binds = []
        for b in bones:
            sphere, rot, trans, scale = body_binds[b]
            binds.append((tuple(sphere[:3]) + (float(sphere[3]) + SPHERE_MARGIN,), tuple(rot), tuple(trans), scale))
        skinned.append(sfnif.SkinnedShape(sh.name or f"Shape{i}".encode(), f"{d}\\{f}".encode(),
                                          len(m.triangles) * 3, len(m.positions), materials[i],
                                          [b.encode("latin-1") for b in bones], binds,
                                          *(transform if transform else ())))
    n = sfnif.build_skinned_nif(out_name.rsplit("/", 1)[-1].encode(), skinned)
    files[f"meshes/{out_name}.nif"] = nifmod.serialize(n)
    return files


def write_armor(sf_data: str, out: str, name: str, full: str, shapes, binds: Dict[str, tuple], transform=None,
                anchor: bool = True, drop=(), back_faces=None, materials=None, slots=None, skin_shape=None,
                skin_material: str = None):
    """Write meshes\\S2S\\<name>.nif + its .mesh files and S2SArmorTest.esm (ARMA / ARMO / OTFT from the vanilla
    template) into the mod folder `out`. shapes in the body mesh's space, weights by Starfield bone name; binds per
    bone. Returns (files, records, record report, material, model path)."""
    tpl_arma_nif = None
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    nif_rel = f"S2S\\{name}.nif"
    masters = ["Starfield.esm"]
    skin_rel = f"S2S\\{name}_Skin.nif" if skin_shape is not None else None
    recs, prep = armor_records(sf_esm, nif_rel, name, len(masters), full, list(drop), slots, skin_rel)
    model = next((sfplugin_zstring(d) for s_, d in recs[0][2] if s_ == b"MOD2"), "")
    vanilla_arma = next((r for r in sfplugin.records(sf_esm, [b"ARMA"]) if r[3] == int(prep["template_addon"], 16)),
                        None)
    if vanilla_arma is not None:
        vm = next((sfplugin_zstring(d) for s_, d in vanilla_arma[2] if s_ == b"MOD2"), "")
        try:
            tpl_arma_nif = hkx_to_af.vanilla_file("meshes/" + vm.replace("\\", "/"), sf_data)[0]
        except SystemExit:
            tpl_arma_nif = None
    material = nif_material(tpl_arma_nif or b"") or "Materials\\Clothes\\Outfit_Nightwear\\Outfit_Nightwear_01.mat"
    back = list(back_faces) if back_faces else [False] * len(shapes)
    mats = [m or material for m in materials] if materials else [material] * len(shapes)
    if anchor:
        shapes = [anchor_shape(binds)] + list(shapes)
        back = [False] + back
        mats = [material] + mats
    files = body_nif_files(shapes, mats, binds, f"S2S/{name}", transform, back)
    if skin_shape is not None:
        sk = [anchor_shape(binds), skin_shape] if anchor else [skin_shape]
        files.update(body_nif_files(sk, [skin_material or material] * len(sk), binds, f"S2S/{name}_Skin", transform))
    for rel, data in files.items():
        dst = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(data)
    info = sfplugin.header_info(sf_esm)
    with open(os.path.join(out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build(recs, info, author="Skyrim2Starfield armor test", masters=masters))
    return files, recs, prep, material, model


ZERO_SUFFIX = "_ZeroMorph"
def morph_tests(sf_esm: str, name: str, rows, body_folder: str) -> list:
    """Test armors telling apart where slider spikes come from (2026-11-06: thin pillars shoot out of every piece,
    the skin piece too, whose deltas are the body's own; without NAM4 / NAM6 there are none):
      zero:      our pieces, each MRPH pointing at a morph.dat of the same layout with every delta 0 (gear_fit writes
                 them into <folder>_ZeroMorph): pillars here = the layout / record, not the values;
      body:      the vanilla naked body model (AA_Naked_Body's) with the vanilla body morph folder (body_folder, as
                 TCMP text): pillars here = our
                 copied MRPH / ARMA records;
      bodyours:  the vanilla naked body model with our round-trip copy of the body morph.dat (parsed and rebuilt by
                 sfmorph; gear_fit writes it): pillars here but not in "body" = our morph.dat writer.
    [(tag, label, rows)]."""
    body = next((r for r in sfplugin.records(sf_esm, [b"ARMA"]) if sfplugin.edid(r[2]) == "AA_Naked_Body"), None)
    out = [("Zero", "zero morph", [dict(r, morph_folder=morph_folder(r["nif"], r["shape"]) + ZERO_SUFFIX)
                                   for r in rows])]
    if body is not None:
        model = sfplugin_zstring(dict(body[2]).get(b"MOD2", b""))
        b = {"shape": "Body", "nif": model, "slots": [3], "vertices": None}
        out.append(("Body", "vanilla body", [dict(b, morph_folder=body_folder)]))
        out.append(("BodyOurs", "body our morph", [dict(b, morph_folder=f"Meshes\\Morphs\\S2S\\{name}\\BodyOurs")]))
    return out


def template_model(sf_data: str):
    """(material, vertex count) of TEMPLATE_ARMOR's worn model in the game's archives ((default, None) if unread)."""
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    tpl_nif, tpl_vertices = None, None
    tpl = next((r for r in sfplugin.records(sf_esm, [b"ARMA", b"ARMO"]) if r[0] == b"ARMO"
                and sfplugin.edid(r[2]) == TEMPLATE_ARMOR), None)
    if tpl is not None:
        a_fid = next((_fid(d) for s, d in tpl[2] if s == b"MODL"), 0)
        arma = next((r for r in sfplugin.records(sf_esm, [b"ARMA"]) if r[3] == a_fid), None)
        vm = next((sfplugin_zstring(d) for s_, d in (arma[2] if arma else []) if s_ == b"MOD2"), "")
        if vm:
            try:
                tpl_nif = hkx_to_af.vanilla_file("meshes/" + vm.replace("\\", "/"), sf_data)[0]
            except SystemExit:
                tpl_nif = None
    if tpl_nif:
        try:
            import slot_probe
            shapes = slot_probe.model_shapes(tpl_nif)
            tpl_vertices = shapes[0]["vertices"] if shapes else None
        except Exception:                              # report without the count; MOBC is then copied as is
            tpl_vertices = None
    material = nif_material(tpl_nif or b"") or "Materials\\Clothes\\Outfit_Nightwear\\Outfit_Nightwear_01.mat"
    return material, tpl_vertices


def write_part_files(out: str, name: str, parts, binds: Dict[str, tuple], material: str, transform=None):
    """One NIF (+ .mesh files) per part, meshes\\S2S\\<name>\\<shape>.nif, written into `out`; no plugin.
    Returns (files, rows for armor_records_parts / item_records, {shape name: nif path})."""
    files, rows, nifs = {}, [], {}
    for p in parts:
        sh = p["shape"]
        sname = sh.name.decode("latin-1")
        rel = part_nif(name, sname)
        nifs[sname] = rel
        files.update(body_nif_files([sh], [p.get("material") or material], p.get("binds") or binds,
                                    rel[:-4].replace("\\", "/"), transform, [bool(p.get("back"))]))
        rows.append({"shape": sname, "nif": rel, "skin": bool(p.get("skin")), "slots": p.get("slots"),
                     "vertices": len(sh.positions) * (2 if p.get("back") else 1)})
    for rel, data in files.items():
        dst = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(data)
    return files, rows, nifs


def write_armor_parts(sf_data: str, out: str, name: str, full: str, parts, binds: Dict[str, tuple], transform=None,
                      drop=(), variants: bool = False, morph_test: str = "", add: bool = False):
    """One NIF, ARMA and MRPH per part (see armor_records_parts): meshes\\S2S\\<name>\\<shape>.nif each, and
    S2SArmorTest.esm. parts: [{"shape": HairShape, "material", "back": bool, "skin": bool, "slots": list or None}].
    Returns (files, records, report, template material, {shape name: nif path})."""
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    material, tpl_vertices = template_model(sf_data)
    files, rows, nifs = write_part_files(out, name, parts, binds, material, transform)
    keep, mine = kept_records(os.path.join(out, PLUGIN), name, with_own=True) if add else ([], [])
    every = keep + mine
    start = (max(r[3] & 0xFFFFFF for r in every) - sfplugin.FIRST_OBJECT + 1) if every else 0
    # this outfit's armor and outfit keep their FormIDs across --add runs (2026-11-07: the test NPCs point at the
    # outfit; a new id each run would leave them undressed until face_fit is run again)
    reuse = {sfplugin.edid(r[2]): r[3] for r in mine if r[0] in (b"ARMO", b"OTFT")}
    recs, prep = armor_records_parts(sf_esm, name, 1, full, rows, list(drop), tpl_vertices, variants, start=start,
                                     reuse=reuse)
    prep["kept_from_plugin"] = len(keep)
    prep["tests"] = []
    for tag, label, t_rows in (morph_tests(sf_esm, name, rows, morph_test) if morph_test else []):
        start = max(r[3] & 0xFFFFFF for r in recs) - sfplugin.FIRST_OBJECT + 1
        t_recs, t_rep = armor_records_parts(sf_esm, f"{name}_{tag}", 1, f"{full} [{label}]", t_rows, list(drop),
                                            tpl_vertices, start=start)
        recs += t_recs
        prep["tests"].append({"tag": tag, "name": f"{full} [{label}]", "ARMO": t_rep["ARMO"],
                              "parts": t_rep["parts"]})
    prep["template_vertices"] = tpl_vertices
    info = sfplugin.header_info(sf_esm)
    with open(os.path.join(out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build(keep + recs, info, author="Skyrim2Starfield armor test", masters=["Starfield.esm"]))
    return files, recs, prep, material, nifs


def kept_records(path: str, name: str, with_own: bool = False):
    """The records of an existing S2SArmorTest.esm other than this name's own (S2S_<name> and S2S_<name>_*), so
    several outfits can live in one plugin (2026-11-07: the owner wants Ralof's, Ysolda's, Nazeem's and Saadia's
    outfits in game at once)."""
    if not os.path.isfile(path):
        return ([], []) if with_own else []
    own = f"s2s_{name}".lower()
    out, mine = [], []
    for r in sfplugin.records(path, [b"ARMA", b"MRPH", b"ARMO", b"OTFT"]):
        e = sfplugin.edid(r[2]).lower()
        (mine if e == own or e.startswith(own + "_") else out).append(r)
    return (out, mine) if with_own else out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--name", required=True, help="file / record name, e.g. Ralof_outfit")
    ap.add_argument("--full", default=None, help="the armor's in-game name (default: the name)")
    ap.add_argument("--out", required=True, help="a mod folder (outside the repository)")
    ap.add_argument("--url", default=os_probe.DEFAULT_URL)
    ap.add_argument("--token", default="")
    ap.add_argument("--skip", default="", help="comma-separated shape names to leave out, e.g. MaleBodyStormcloak")
    ap.add_argument("--drop-fields", default="", help="ARMA fields not copied from the vanilla template, e.g. FLLD")
    ap.add_argument("--no-shape-offset", action="store_true",
                    help="leave the shapes at 0 instead of the body's own offset (the old behaviour)")
    ap.add_argument("--no-anchor", dest="anchor", action="store_false",
                    help="leave out the 1 mm one-bone triangle written first (it absorbs the game's first-shape bar)")
    ap.add_argument("--reverse", action="store_true", help="write the shapes in reverse order (spike test)")
    ap.add_argument("--max-residual", type=float, default=0.002, help="metres (default %(default)s)")
    a = ap.parse_args(argv)
    if os.path.abspath(a.out).lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    sf_data = os.path.join(a.starfield, "Data")
    client = os_probe.Client(a.url, a.token)
    client.initialize()
    os.makedirs(a.out, exist_ok=True)
    try:
        rep = export(client, sf_data, a.name, a.out, a.max_residual,
                     [x.strip() for x in a.skip.split(",") if x.strip()], a.reverse)
    except os_convert.StepFailed as e:
        print("failed:", e)
        return 1
    shapes, _world, binds = rep.pop("shapes_data"), rep.pop("world"), rep.pop("body_binds")
    files, recs, prep, material, model = write_armor(
        sf_data, a.out, a.name, a.full or a.name.replace("_", " "), shapes, binds,
        None if a.no_shape_offset else rep["body_transform"], a.anchor,
        [x.strip() for x in a.drop_fields.split(",") if x.strip()])
    rep.update(records=prep, material=material, files=sorted(files), model=model,
               arma_fields=[(sub.decode("latin-1"), bytes(d)[:80].hex()) for sub, d in recs[0][2]])
    with open(os.path.join(a.out, "armor_test.json"), "w", encoding="utf-8") as fh:
        json.dump({k: v for k, v in rep.items() if k != "steps"}, fh, indent=1)
    if rep.get("skipped"):
        print("left out:", ", ".join(rep["skipped"]))
    print(f"calibration: {rep['calibration']['rms_m'] * 1000:.2f} mm rms, scale {rep['calibration']['scale']:.5f}")
    for g, r in rep["shapes"].items():
        print(f"  {g}: {r['vertices']} vertices, {r['unweighted']} unweighted, {len(r['bones'])} bones")
    print("shape offset:", "none" if a.no_shape_offset else rep["body_transform"][0])
    print("shape order:", ", ".join(rep["shapes"]))
    print("ARMA fields:", " ".join(f for f, _d in rep["arma_fields"]))
    for sub, d in recs[0][2]:
        if sub in (b"FLLD", b"MODL", b"MNAM", b"TNAM", b"SNAM", b"VNAM", b"NAM4", b"NAM6", b"BSMP", b"DNAM"):
            print(f"  {sub.decode()}: {field_text(bytes(d))}")
    print(f"{PLUGIN}: ARMO {prep['ARMO']} (S2S_{a.name}), outfit {prep['OTFT']}; material {material}")
    print(f"in game: player.additem xx{int(prep['ARMO'], 16) & 0xFFFFFF:06X} 1  (xx = {PLUGIN}'s load order index)")
    return 0


def field_text(d: bytes) -> str:
    """A record field for a person: its printable text runs if it holds any, else its bytes in hex (first 48)."""
    runs = [r.decode("latin-1") for r in re.findall(rb"[ -~]{4,}", d)]
    return (" | ".join(runs) + f"  ({len(d)} bytes)") if runs else d[:48].hex() + (" ..." if len(d) > 48 else "")


def sfplugin_zstring(d) -> str:
    return bytes(d).split(b"\0")[0].decode("latin-1")


if __name__ == "__main__":
    sys.exit(main())
