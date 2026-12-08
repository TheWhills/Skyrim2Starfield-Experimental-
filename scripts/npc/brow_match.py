"""Which Starfield brow and brow colour each Skyrim brow becomes (fo4sf.browmatch; 2026-12-08).

Reads every Skyrim eyebrow head part of the load order (its model placed as the game does, its texture set's diffuse)
and every adult Starfield one (eyebrow_01.nif per sex, NAM2's opacity texture), lays each on its face (Skyrim: the
NordRace default head and eyes; Starfield: its plain head) and matches them; the Starfield brow colours (one style's
<NAM2>_<colour>_color.dds per sex) come along for the colour. face_fit keeps the result as _brow_map.json in its --out
(load_or_build) and gives each NPC its brow (npc_dress). With --sheet, a picture of every brow and its match.

usage: python -I scripts/npc/brow_match.py --skyrim-data <Skyrim Data> --starfield <Starfield> --out <dir> [--sheet]
"""
import argparse
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "armor"))

MAP_FILE = "_brow_map.json"
VERSION = 2                       # bump when the measuring or matching changes (load_or_build rebuilds)
EYEBROWS = 6                      # HDPT PNAM, both games
SF_MALE, SF_FEMALE = 0x2, 0x4     # Starfield HDPT DATA flags (npc_hair.starfield_part_template)
SF_BROW_TEXTURES = "textures/actors/human/faces/eyebrows/"
REFERENCE_RACE = "NordRace"       # whose default head and eyes place Skyrim's brows


def _placed(nif_bytes):
    """[(name, model-space points, uvs, triangles, shader ref)] of a Skyrim NIF's shapes, each by its own skin ->
    model matrix (as FaceGen heads are read: fo4sf.childshape._facegen_head_and_eyes)."""
    from fo4sf import facefit, nif as nifmod, skyrimskin
    n = nifmod.parse(nif_bytes)
    out = []
    for s in skyrimskin.skinned_shapes(n):
        p = facefit.apply4(facefit.skyrim_model_matrix(n, s), np.asarray(s.positions, float))
        out.append(((s.name or b"").decode("latin-1"), p, np.asarray(s.uvs, float), np.asarray(s.triangles, int),
                    getattr(s, "shader_ref", -1), n))
    return out


def _mesh_rel(model):
    m = model.replace("/", "\\")
    return m if m.lower().startswith("meshes\\") else "meshes\\" + m


def skyrim_eye_centres(sky, esm, hdpt, female):
    """Eye centres (model space) of REFERENCE_RACE's default head and eyes for one sex (facefeatures' lid rings)."""
    import npc_records
    from fo4sf import facefeatures as FF, sfplugin, skyrimload
    race = next((rs for _t, _h, rs, _f in skyrimload.records(esm, [b"RACE"]) if sfplugin.edid(rs) == REFERENCE_RACE),
                None)
    if race is None:
        raise KeyError(REFERENCE_RACE)
    parts = npc_records.race_defaults(race)[female]
    model = {t: next((hdpt[f]["model"] for f in parts if hdpt.get(f, {}).get("type") == t and hdpt[f].get("model")),
                     None) for t in (1, 2)}
    if not model[1] or not model[2]:
        raise KeyError(f"{REFERENCE_RACE} has no default head and eyes for this sex")
    head = _placed(sky.mesh(_mesh_rel(model[1])))[0]
    eyes = _placed(sky.mesh(_mesh_rel(model[2])))
    ev = np.concatenate([e[1] for e in eyes])
    rings = FF.skyrim_lid_rings(head[1], ev)
    return [FF.ring_points(head[1], r)["centre"] for r in rings]


def skyrim_brows(sky, esm, hdpt):
    """{EditorID: {"female", "no_brow", "measures", "texture_rgb", "coverage"}} of the load order's eyebrow head
    parts (a part without a model: no brow)."""
    from fo4sf import browmatch, facefeatures as FF, skyrimload, skyrimnif
    txst = {}
    for _t, _h, subs, fid in skyrimload.records(esm, [b"TXST"]):
        tx = next((bytes(d).split(b"\0")[0].decode("latin-1") for s, d in subs if s == b"TX00"), None)
        if tx:
            txst[fid] = tx
    centres, out = {}, {}
    for fid, p in hdpt.items():
        if p.get("type") != EYEBROWS:
            continue
        female = None
        # the sex from the model's own name (vanilla: MaleBrows.nif / FemaleBrows.nif) or the EditorID
        low = ((p.get("model") or "") + " " + p["edid"]).lower()
        female = "female" in low
        row = {"female": female, "no_brow": not p.get("model"), "model": p.get("model") or ""}
        out[p["edid"]] = row
        if row["no_brow"]:
            continue
        try:
            shapes = _placed(sky.mesh(_mesh_rel(p["model"])))
            if female not in centres:
                centres[female] = skyrim_eye_centres(sky, esm, hdpt, female)
            tex = txst.get(p.get("texture_set"))
            if tex is None:
                tex = next((t for t in (skyrimnif.texture_set(shapes[0][5], shapes[0][4]) or []) if t), None)
            data = sky.texture(tex) if tex else None
            if data is None:
                raise KeyError(f"texture {tex} not found")
            img = browmatch.decode(data)
        except (KeyError, OSError, ValueError, IndexError, SystemExit, TypeError) as e:
            row["error"] = f"{type(e).__name__}: {e}"
            continue
        cov = np.zeros(browmatch.grid_shape())
        for _nm, pts, uv, tris, _sh, _n in shapes:
            cov = np.maximum(cov, browmatch.coverage(FF.normalise(pts, centres[female]), uv, tris, img[..., 3]))
        row.update(measures=browmatch.descriptors(cov), texture_rgb=browmatch.opaque_rgb(img), texture=tex,
                   coverage=cov)
    return out


def _sf_textures(sf_data):
    import hkx_to_af
    return hkx_to_af._archives(sf_data, ("starfield - textures",))


def sf_texture(sf_data, rel):
    for arc in _sf_textures(sf_data):
        i = arc.find(rel)
        if i is not None:
            return arc.read(i)
    raise KeyError(rel)


def starfield_brows(sf_data):
    """({EditorID: {"female", "form_id", "nam2", "measures", "coverage"}}, {"male" / "female": {colour: rgb}}) of
    Starfield.esm's adult eyebrow head parts."""
    import face_fit
    import hkx_to_af
    from fo4sf import browmatch, facefeatures as FF, facefit, sfmesh, sfplugin
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    out, centres, geo = {}, {}, {}
    for _t, _h, subs, fid in sfplugin.records(sf_esm, [b"HDPT"]):
        d = dict((s, bytes(v)) for s, v in subs)
        if len(d.get(b"PNAM", b"")) < 4 or struct.unpack_from("<I", d[b"PNAM"])[0] != EYEBROWS:
            continue
        flags = d.get(b"DATA", b"\0")[0]
        if not flags & (SF_MALE | SF_FEMALE) or b"NAM2" not in d or b"MODL" not in d:
            continue                                     # the children's brows
        female = bool(flags & SF_FEMALE) and not flags & SF_MALE
        nam2 = d[b"NAM2"].split(b"\0")[0].decode("latin-1").lower()
        model = d[b"MODL"].split(b"\0")[0].decode("latin-1")
        row = {"female": female, "form_id": f"{fid:08X}", "nam2": nam2}
        out[sfplugin.edid(subs)] = row
        try:
            if female not in centres:
                head, _r = face_fit.starfield_head(sf_data, female)
                centres[female] = FF.StarfieldMeasure(head).centres
            if model not in geo:
                nb = hkx_to_af.vanilla_file("meshes/" + model.replace("\\", "/"), sf_data)[0]
                paths, _skin = facefit.starfield_head_parts(nb)
                mesh = sfmesh.parse(hkx_to_af.vanilla_file("geometries/" + paths[0].replace("\\", "/") + ".mesh",
                                                           sf_data)[0])
                pos, _ws = facefit.mesh_arrays(mesh)
                uv = np.array([[sfmesh.half_to_float(a), sfmesh.half_to_float(b)] for a, b in mesh.uv1], float)
                geo[model] = (facefit.apply4(face_fit.starfield_head_node(nb), pos), uv,
                              np.array([tuple(t) for t in mesh.triangles], int))
            pts, uv, tris = geo[model]
            img = browmatch.decode(sf_texture(sf_data, f"{SF_BROW_TEXTURES}{nam2}_opacity.dds"))
        except (KeyError, OSError, ValueError, IndexError, SystemExit) as e:
            row["error"] = f"{type(e).__name__}: {e}"
            continue
        cov = browmatch.coverage(FF.normalise(pts, centres[female]), uv, tris, img[..., 0])
        row.update(measures=browmatch.descriptors(cov), coverage=cov, opacity=img[..., 0])
    colours = {}
    for female in (False, True):
        mine = sorted((e for e, r in out.items() if r["female"] == female and "opacity" in r))
        if not mine:
            continue
        r = out[mine[0]]
        names = [n for arc in _sf_textures(sf_data) for n in arc.names
                 if n.startswith(f"{SF_BROW_TEXTURES}{r['nam2']}_") and n.endswith("_color.dds")]
        pal = {}
        for n in sorted(set(names)):
            c = n[len(f"{SF_BROW_TEXTURES}{r['nam2']}_"):-len("_color.dds")]
            pal[c] = browmatch.opaque_rgb(browmatch.decode(sf_texture(sf_data, n)), r["opacity"])
        colours["female" if female else "male"] = {"from": r["nam2"], "rgb": pal}
    for r in out.values():
        r.pop("opacity", None)
    return out, colours


def skyrim_hair_rgb(sky, hdpt):
    """Mean colour (where opaque) of the hair textures Skyrim's human hair head parts use, each texture weighted by
    how many parts use it (vanilla: HairLong.dds 128 of 156)."""
    import collections
    from fo4sf import browmatch, nif as nifmod, skyrimnif, skyrimskin
    used = collections.Counter()
    for p in hdpt.values():
        if p.get("type") != 3 or not p.get("model") or any(w in p["edid"] for w in ("Argonian", "Khajiit")):
            continue
        try:
            raw = sky.mesh(_mesh_rel(p["model"]))
            if raw is None:
                continue
            n = nifmod.parse(raw)
            for s in skyrimskin.skinned_shapes(n):
                tex = next((x for x in (skyrimnif.texture_set(n, s.shader_ref) or []) if x), None)
                if tex:
                    used[tex.lower()] += 1
        except (KeyError, OSError, ValueError, IndexError, SystemExit):
            continue
    total, acc = 0, np.zeros(3)
    for tex, k in used.items():
        try:
            data = sky.texture(tex)
            rgb = browmatch.opaque_rgb(browmatch.decode(data)) if data else None
        except (KeyError, OSError, ValueError, IndexError):
            rgb = None
        if rgb:
            acc += k * np.asarray(rgb)
            total += k
    return [round(float(v), 1) for v in acc / total] if total else None


def human_pool(sky_b, female):
    """The Skyrim brows that set the spread: of one sex, on that sex's most used brow model (the humans' MaleBrows.nif /
    FemaleBrows.nif, not the Argonians'), each texture once (the Orcs' parts reuse the humans' textures)."""
    import collections
    mine = {e: r for e, r in sky_b.items() if r["female"] == female and r.get("measures")}
    if not mine:
        return []
    model = collections.Counter(r["model"].lower() for r in mine.values()).most_common(1)[0][0]
    seen, out = set(), []
    for e in sorted(mine):
        r = mine[e]
        key = (r.get("texture") or "").lower()
        if r["model"].lower() == model and key not in seen:
            seen.add(key)
            out.append(e)
    return out


def build(sky, esm, hdpt, sf_data):
    """The brow map: {"version", "skyrim": {EditorID: {"female", "starfield" (EditorID or None: no brow),
    "form_id", "distance", "texture_rgb"}}, "colours": {sex: {"from", "rgb": {colour: rgb}}}, "measures": {...}},
    and the coverage maps {("skyrim" / "starfield", EditorID): map} (for the sheet)."""
    from fo4sf import browmatch
    sky_b = skyrim_brows(sky, esm, hdpt)
    sf_b, colours = starfield_brows(sf_data)
    res = {"version": VERSION, "skyrim": {}, "colours": colours, "starfield": {},
           "skyrim_hair_texture_rgb": skyrim_hair_rgb(sky, hdpt)}
    for female in (False, True):
        sk = {e: r["measures"] for e, r in sky_b.items() if r["female"] == female and r.get("measures")}
        sf = {e: r["measures"] for e, r in sf_b.items() if r["female"] == female and r.get("measures")}
        for e, (to, dist) in browmatch.match(sk, sf, skyrim_pool=human_pool(sky_b, female),
                                             skip=browmatch.SKIP_STYLES).items():
            res["skyrim"][e] = {"female": female, "starfield": to, "form_id": sf_b[to]["form_id"], "distance": dist,
                                "texture_rgb": sky_b[e]["texture_rgb"]}
    for e, r in sky_b.items():
        if r["no_brow"]:
            res["skyrim"][e] = {"female": r["female"], "starfield": None, "form_id": None, "no_brow": True}
        elif e not in res["skyrim"]:
            res["skyrim"][e] = {"female": r["female"], "starfield": None, "form_id": None,
                                "error": r.get("error", "not measured")}
    for e, r in sf_b.items():
        res["starfield"][e] = {k: r[k] for k in ("female", "form_id", "nam2", "measures", "error") if k in r}
    res["skyrim_measures"] = {e: r.get("measures") for e, r in sky_b.items()}
    maps = {("skyrim", e): r["coverage"] for e, r in sky_b.items() if "coverage" in r}
    maps.update({("starfield", e): r["coverage"] for e, r in sf_b.items() if "coverage" in r})
    return res, maps


def cache_key(hdpt, sf_data):
    """What the map depends on: the version, the load order's brow head parts and Starfield.esm's size."""
    parts = sorted((p["edid"], p.get("model") or "", p.get("texture_set") or 0) for p in hdpt.values()
                   if p.get("type") == EYEBROWS)
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    return json.dumps([VERSION, parts, os.path.getsize(sf_esm) if os.path.isfile(sf_esm) else 0])


def load_or_build(out, sky, esm, hdpt, sf_data, quiet=False):
    """The brow map from out/_brow_map.json when it was made for the same key, else built and written there."""
    path = os.path.join(out, MAP_FILE)
    key = cache_key(hdpt, sf_data)
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                got = json.load(fh)
            if got.get("key") == key:
                return got
        except (OSError, ValueError):
            pass
    if not quiet:
        print("measuring every Skyrim and Starfield eyebrow (brow_match.py) ...", flush=True)
    res, _maps = build(sky, esm, hdpt, sf_data)
    res["key"] = key
    os.makedirs(out, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    os.replace(tmp, path)
    return res


def brow_for(brow_map, skyrim_edid, female, sf_by_edid=None):
    """(Starfield brow FormID or None, report) for a Skyrim brow EditorID: None with "no_brow" for Skyrim's NoBrow
    parts (the brow is taken off), None without it when the brow is unknown (the NPC keeps its template's)."""
    r = (brow_map.get("skyrim") or {}).get(skyrim_edid)
    if r is None:
        return None, {"skyrim": skyrim_edid, "note": "not in the brow map"}
    if r.get("no_brow"):
        return None, {"skyrim": skyrim_edid, "starfield": None, "no_brow": True}
    if not r.get("form_id") or bool(r.get("female")) != bool(female):
        return None, {"skyrim": skyrim_edid, "note": r.get("error") or "a brow of the other sex"}
    return int(r["form_id"], 16), {"skyrim": skyrim_edid, "starfield": r["starfield"], "distance": r.get("distance")}


def brow_colour(brow_map, skyrim_edid, female, hair_name):
    """(Starfield brow colour name or None, report): the brow colour of the NPC's Starfield hair colour name, as much
    darker as Skyrim shows that brow against its hair (fo4sf.browmatch.brow_colour_name)."""
    from fo4sf import browmatch
    r = (brow_map.get("skyrim") or {}).get(skyrim_edid) or {}
    tex, hair_tex = r.get("texture_rgb"), brow_map.get("skyrim_hair_texture_rgb")
    pal = ((brow_map.get("colours") or {}).get("female" if female else "male") or {}).get("rgb")
    if not tex or not hair_tex or not pal or not hair_name:
        return None, {"note": "no brow or hair texture colour, palette or hair colour"}
    return browmatch.brow_colour_name(hair_name, pal, browmatch.brow_ratio(tex, hair_tex))


def sheet(res, maps, path):
    """A picture: each Skyrim brow beside the Starfield brow it became, then every Starfield brow."""
    from PIL import Image, ImageDraw

    def tile(cov, label):
        im = Image.fromarray((255 * (1 - np.clip(cov, 0, 1))).astype(np.uint8)).convert("RGB")
        ImageDraw.Draw(im).text((3, 2), label, fill=(200, 0, 0))
        return im
    pairs = []
    for e, r in sorted(res["skyrim"].items(), key=lambda kv: (kv[1]["female"], kv[0])):
        if ("skyrim", e) in maps and r.get("starfield") and ("starfield", r["starfield"]) in maps:
            pairs.append((tile(maps[("skyrim", e)], f"Skyrim {e}"),
                          tile(maps[("starfield", r["starfield"])], f"-> {r['starfield']} ({r['distance']})")))
    if not pairs:
        return
    w, h = pairs[0][0].size
    img = Image.new("RGB", (2 * w, len(pairs) * h), "white")
    for i, (a, b) in enumerate(pairs):
        img.paste(a, (0, i * h))
        img.paste(b, (w, i * h))
    img.save(path)


def main(argv=None):
    import face_fit
    import npc_hair
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet", action="store_true", help="also brow_match.png: each Skyrim brow and its match")
    a = ap.parse_args(argv)
    fa = face_fit.arg_parser().parse_args(["--skyrim-data", a.skyrim_data, "--starfield", a.starfield, "--out", a.out])
    st = face_fit.fit_state(fa, quiet=True)
    hdpt, _clfm = npc_hair.head_parts(st.esm)
    res, maps = build(st.sky, st.esm, hdpt, st.sf_data)
    res["key"] = cache_key(hdpt, st.sf_data)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, MAP_FILE), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1)
    for e, r in sorted(res["skyrim"].items(), key=lambda kv: (kv[1]["female"], kv[0])):
        to = r.get("starfield") or ("no brow" if r.get("no_brow") else r.get("error"))
        dist = "" if r.get("distance") is None else f"  ({r['distance']})"
        print(f"{e:32s} -> {to}{dist}")
    if a.sheet:
        sheet(res, maps, os.path.join(a.out, "brow_match.png"))
        print(os.path.join(a.out, "brow_match.png"))


if __name__ == "__main__":
    main()
