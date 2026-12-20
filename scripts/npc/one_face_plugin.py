"""Test NPCs of one Skyrim NPC from one_face.py's fits, in a plugin of their own (2026-12-20, owner: "the one NPC,
standalone not touching anything else as its own plugin"; then "Build both": the fit pushed to its features, and
the town's own head with vanilla skin).

Two kinds of NPC, any number of each, one plugin (S2SOneFace.esm):
- --fit "NAME|one_face.json": a copy of one vanilla Starfield NPC (--template: its head parts, body, baked face
  textures, skin layers) with the fit's shape blends (BMPN / BMPV) and sliders (FMSI / FMRS), its own blends / sliders
  / phenotype records removed; the Skyrim NPC's hair and beard as S2SSkyrimHairs.esm's looks-menu conversions (fitted
  to Starfield's vanilla head; the own-head hair would float), the vanilla brow brow_match picked, colour names.
- --own-skin "NAME|EditorID" (with --source-plugin, S2SFaceTest.esm): a copy of that converted NPC as the towns use
  it (its own head, race, hair, clothes, voice) with the template's skin instead of the painted Skyrim tint: the
  template's face layers (EDCT + MNAM .. INTV), skin tone (STON) and baked face textures. Tells whether the converted
  faces look painted-on because of the paint or because of the mesh.
Every NPC: no scripts, packages (it stands where it is placed), templates or quest data; the template's baked face
textures copied under its FormID (face_fit.write_baked_face; without them the game shows a default light face).
Masters: the source plugin's (or the hairs plugin's) and that plugin. Nothing else is read or changed.

    python -I scripts\\npc\\one_face_plugin.py --starfield $sf --hairs-plugin "$mods\\S2S Skyrim Hairs\\S2SSkyrimHairs.esm"
        --source-plugin "$mods\\S2S Face Test\\S2SFaceTest.esm" --template RAD05_LandryHollifeld
        --hair S2S_HairMaleNord03 --beard S2S_HumanBeard35 --brow Human_Male_Eyebrow_Connected --hair-color Platinum
        --brow-color DirtyBlonde --fit "Balgruuf (one face)|one_face_race1.json"
        --own-skin "Balgruuf (own head, vanilla skin)|S2SFace_BalgruuftheGreater" --out <mod folder>
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))
sys.path.insert(0, HERE)

from fo4sf import ba2, fo4land, sfplugin  # noqa: E402
import face_fit  # noqa: E402

PLUGIN = "S2SOneFace.esm"
HAIR, BEARD, BROW = 3, 4, 2           # head part types (xEdit: 3 hair, 4 facial hair, 2 eyebrows)
DROP = face_fit.STRIP + (b"PKID",)    # scripts, quest hooks, space outfit; packages (stands where placed)
LAYER_SIGS = (b"MNAM", b"TNAM", b"QNAM", b"VNAM", b"NNAM", b"INTV")   # one face layer (after EDCT, the count)
COLOUR_SIGS = (b"HCOL", b"FHCL", b"BCOL", b"ECOL", b"JCOL", b"TETC")   # vanilla order, after STON (verified on the
#                                                                      town NPCs: STON, HCOL, FHCL, BCOL, ECOL, PRON)


def plugin_masters(path):
    with open(path, "rb") as fh:
        buf = fh.read(65536)
    size = struct.unpack_from("<I", buf, 4)[0]
    return [fo4land.zstring(bytes(d)) for s, d in fo4land.iter_subrecords(buf[24:24 + size]) if s == b"MAST"]


def with_colours(subs, colours):
    """subs with the colour names of `colours` {sig: data} set, every colour subrecord in vanilla order right after
    STON (sfplugin.edit would append missing ones after EDID)."""
    have = {s: d for s, d in subs if s in COLOUR_SIGS}
    have.update(colours)
    kept = [(s, d) for s, d in subs if s not in COLOUR_SIGS]
    at = next((i + 1 for i, (s, _d) in enumerate(kept) if s == b"STON"), None)
    if at is None:
        at = next((i for i, (s, _d) in enumerate(kept) if s == b"PRON"), len(kept))
    return kept[:at] + [(s, have[s]) for s in COLOUR_SIGS if s in have] + kept[at:]


def layer_block(subs):
    """(start, end) of the face layer block: EDCT and the layer subrecords right after it; None without EDCT."""
    start = next((i for i, (s, _d) in enumerate(subs) if s == b"EDCT"), None)
    if start is None:
        return None
    end = start + 1
    while end < len(subs) and subs[end][0] in LAYER_SIGS:
        end += 1
    return start, end


def with_skin_of(subs, tpl_subs):
    """subs with the template's face layer block (EDCT + layers) and skin tone (STON) in place of their own (the
    block where theirs was, else before STON)."""
    src = layer_block(tpl_subs)
    block = list(tpl_subs[src[0]:src[1]]) if src else []
    ston = next((d for s, d in tpl_subs if s == b"STON"), None)
    own = layer_block(subs)
    if own:
        subs = list(subs[:own[0]]) + block + list(subs[own[1]:])
    else:
        at = next((i for i, (s, _d) in enumerate(subs) if s == b"STON"), len(subs))
        subs = list(subs[:at]) + block + list(subs[at:])
    if ston is not None:
        subs = [(s, ston if s == b"STON" else d) for s, d in subs]
    return subs


def with_parts(subs, swap, hdpt_type):
    """subs with the head parts of the types in swap {type: FormID} replaced (added after the last PNAM when the NPC
    has none of that type); -> (subs, [(type, FormID hex)])."""
    out, done, parts = [], set(), []
    for s, d in subs:
        if s == b"PNAM":
            fid = struct.unpack_from("<I", d)[0]
            t = hdpt_type(fid)
            if t in swap:
                if t in done:
                    continue
                done.add(t)
                fid = swap[t]
            parts.append((t, f"{fid:08X}"))
            d = struct.pack("<I", fid)
        out.append((s, d))
    missing = [t for t in swap if t not in done]
    if missing:
        at = max(i for i, (s, _d) in enumerate(out) if s == b"PNAM") + 1
        out[at:at] = [(b"PNAM", struct.pack("<I", swap[t])) for t in missing]
        parts += [(t, f"{swap[t]:08X}") for t in missing]
    return out, parts


def split(spec, what):
    if "|" not in spec:
        raise SystemExit(f"{what} wants \"NAME|value\", got {spec!r}")
    name, value = spec.split("|", 1)
    return name.strip(), value.strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--hairs-plugin", required=True, help="S2SSkyrimHairs.esm")
    ap.add_argument("--source-plugin", help="the plugin --own-skin NPCs are copied from (S2SFaceTest.esm)")
    ap.add_argument("--template", default="RAD05_LandryHollifeld", help="vanilla NPC: head, body, skin")
    ap.add_argument("--fit", action="append", default=[], help="\"NAME|one_face.json\" (repeatable)")
    ap.add_argument("--own-skin", action="append", default=[], help="\"NAME|EditorID in --source-plugin\" (repeatable)")
    ap.add_argument("--hair", help="--fit NPCs: hair head part EditorID in --hairs-plugin")
    ap.add_argument("--beard", help="--fit NPCs: facial hair head part EditorID in --hairs-plugin")
    ap.add_argument("--brow", help="--fit NPCs: vanilla eyebrow head part EditorID")
    ap.add_argument("--hair-color")
    ap.add_argument("--brow-color")
    ap.add_argument("--edid-prefix", default="S2SOneFace_")
    ap.add_argument("--out", required=True, help="the MO2 mod folder (or any folder) to write into")
    a = ap.parse_args(argv)
    if not a.fit and not a.own_skin:
        raise SystemExit("nothing to build: give --fit and / or --own-skin")
    if a.own_skin and not a.source_plugin:
        raise SystemExit("--own-skin needs --source-plugin")
    sf_data = os.path.join(a.starfield, "Data")
    sf_esm = os.path.join(sf_data, "Starfield.esm")

    masters = plugin_masters(a.hairs_plugin) + [os.path.basename(a.hairs_plugin)]
    if a.source_plugin:
        src_masters = plugin_masters(a.source_plugin)
        if [m.lower() for m in src_masters[:len(masters)]] != [m.lower() for m in masters]:
            raise SystemExit(f"{a.source_plugin}'s masters {src_masters} do not start with {masters}: the hair "
                             "FormIDs would need renumbering")
        masters = src_masters + [os.path.basename(a.source_plugin)]
    if masters[0].lower() != "starfield.esm":
        raise SystemExit("Starfield.esm is not the first master")

    npcs = sfplugin.records(sf_esm, [b"NPC_"])
    tpl = next((r for r in npcs if sfplugin.edid(r[2]).lower() == a.template.lower()), None)
    if tpl is None:
        raise SystemExit(f"no vanilla NPC {a.template}")
    sf_hdpt = {r[3]: r for r in sfplugin.records(sf_esm, [b"HDPT"])}
    sf_hdpt_edid = {sfplugin.edid(r[2]).lower(): r for r in sf_hdpt.values()}
    hairs = {sfplugin.edid(r[2]).lower(): r for r in sfplugin.records(a.hairs_plugin, [b"HDPT"])}

    def part(edid, table, what):
        r = table.get((edid or "").lower())
        if r is None:
            raise SystemExit(f"{what} {edid}: not found")
        return r[3]
    swap = {}
    if a.hair:
        swap[HAIR] = part(a.hair, hairs, "hair")
    if a.beard:
        swap[BEARD] = part(a.beard, hairs, "beard")
    if a.brow:
        swap[BROW] = part(a.brow, sf_hdpt_edid, "brow")
    colours = {}
    if a.hair_color:
        colours[b"HCOL"] = colours[b"FHCL"] = sfplugin.zs(a.hair_color)
    if a.brow_color:
        colours[b"BCOL"] = sfplugin.zs(a.brow_color)

    recs, rows = [], []

    def finish(subs, name, edid):
        fid = sfplugin.new_form_id(len(recs), masters=len(masters))
        subs = sfplugin.edit(subs, {b"EDID": sfplugin.zs(edid), b"FULL": sfplugin.zs(name)}, drop=DROP)
        subs = face_fit.without_templates(subs)
        recs.append((b"NPC_", hdr_of[edid], subs, fid))
        return fid
    hdr_of = {}

    for spec in a.fit:
        name, path = split(spec, "--fit")
        with open(path, encoding="utf-8") as fh:
            fit = json.load(fh)
        dials = {int(k.rsplit("(", 1)[1].rstrip(")")): v for k, v in fit["sliders"].items()}
        subs, parts = with_parts(tpl[2], swap, lambda f: face_fit.hdpt_type(sf_hdpt.get(f)))
        subs = face_fit.with_blends(face_fit.with_face(subs, dials), fit["blends"])
        subs = with_colours(subs, colours)
        edid = f"{a.edid_prefix}{len(recs)}"
        hdr_of[edid] = tpl[1]
        fid = finish(subs, name, edid)
        rows.append({"name": name, "kind": "fit", "from": os.path.basename(path), "local_form_id": f"{fid & 0xFFFFFF:06X}",
                     "blends": len(fit["blends"]), "sliders": len(dials), "head_parts": parts})

    if a.own_skin:
        src = {sfplugin.edid(r[2]).lower(): r for r in sfplugin.records(a.source_plugin, [b"NPC_"])}
        for spec in a.own_skin:
            name, edid_src = split(spec, "--own-skin")
            r = src.get(edid_src.lower())
            if r is None:
                raise SystemExit(f"{a.source_plugin}: no NPC {edid_src}")
            subs = with_colours(with_skin_of(r[2], tpl[2]), {})
            edid = f"{a.edid_prefix}{len(recs)}"
            hdr_of[edid] = r[1]
            fid = finish(subs, name, edid)
            rows.append({"name": name, "kind": "own head, template skin", "from": edid_src,
                         "local_form_id": f"{fid & 0xFFFFFF:06X}"})

    os.makedirs(a.out, exist_ok=True)
    info = sfplugin.header_info(sf_esm)
    with open(os.path.join(a.out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build(recs, info, author="Skyrim2Starfield one face", masters=masters))
    names = {fn: ba2.Ba2(os.path.join(sf_data, fn)).names for fn in sorted(os.listdir(sf_data))
             if fn.lower().startswith("starfield - textures") and fn.lower().endswith(".ba2")}
    baked = face_fit.baked_face_index(names)
    for (_t, _h, _s, fid), row in zip(recs, rows):
        row["baked_face_textures"] = len(face_fit.write_baked_face(baked, tpl[3], fid, sf_data, a.out, plugin=PLUGIN))
    rep = {"plugin": os.path.join(a.out, PLUGIN), "masters": masters, "template": a.template,
           "template_form_id": f"{tpl[3]:08X}", "npcs": rows,
           "console": "help <name> 4 finds them by name (the game keeps no NPC EditorIDs); the in-game FormID is the "
                      "plugin's load-order index followed by local_form_id"}
    with open(os.path.join(a.out, "one_face_plugin.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
