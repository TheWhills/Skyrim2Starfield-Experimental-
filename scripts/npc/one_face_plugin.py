"""One test NPC from one_face.py's fit, in a plugin of its own (2026-12-20, owner: "the one NPC, standalone not
touching anything else as its own plugin").

The NPC is a copy of one vanilla Starfield NPC (the template: its head parts, body, baked face textures, skin layers)
with:
- the fitted shape blends (BMPN / BMPV) and sliders (FMSI / FMRS) of one_face.json, its own blends / sliders /
  phenotype records removed;
- the Skyrim NPC's hair and beard as the looks-menu conversions of S2SSkyrimHairs.esm (fitted to Starfield's vanilla
  head; the own-head hair would float), its brow as the vanilla brow brow_match picked, and hair / beard / brow colour
  names;
- no scripts, packages (it stands where it is placed), templates or quest data.
The template's baked face textures are copied under the new FormID (face_fit.write_baked_face: without them the game
shows a default light face). Masters: Starfield.esm, S2SHair.esm, S2SSkyrimHairs.esm. Nothing else is read or changed.

    python -I scripts\\npc\\one_face_plugin.py --starfield $sf --face-json <one_face_race1.json> --hairs-plugin
        "$mods\\S2S Skyrim Hairs\\S2SSkyrimHairs.esm" --template RAD05_LandryHollifeld --hair S2S_HairMaleNord03
        --beard S2S_HumanBeard35 --brow Human_Male_Eyebrow_Connected --hair-color Platinum --brow-color DirtyBlonde
        --name "Balgruuf (one face)" --out <mod folder>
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


def plugin_masters(path):
    buf = open(path, "rb").read(65536)
    size = struct.unpack_from("<I", buf, 4)[0]
    return [fo4land.zstring(bytes(d)) for s, d in fo4land.iter_subrecords(buf[24:24 + size]) if s == b"MAST"]


COLOUR_SIGS = (b"HCOL", b"FHCL", b"BCOL", b"ECOL", b"JCOL", b"TETC")   # vanilla order, after STON (verified on the
#                                                                      town NPCs: STON, HCOL, FHCL, BCOL, ECOL, PRON)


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


def by_edid(path, types=(b"HDPT",)):
    return {sfplugin.edid(r[2]).lower(): r for r in sfplugin.records(path, list(types))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--face-json", required=True, help="one_face.py's report (blends, sliders)")
    ap.add_argument("--hairs-plugin", required=True, help="S2SSkyrimHairs.esm")
    ap.add_argument("--template", default="RAD05_LandryHollifeld")
    ap.add_argument("--hair", help="hair head part EditorID in --hairs-plugin")
    ap.add_argument("--beard", help="facial hair head part EditorID in --hairs-plugin")
    ap.add_argument("--brow", help="vanilla eyebrow head part EditorID")
    ap.add_argument("--hair-color")
    ap.add_argument("--brow-color")
    ap.add_argument("--name", required=True)
    ap.add_argument("--edid", default="S2SOneFace_NPC")
    ap.add_argument("--out", required=True, help="the MO2 mod folder (or any folder) to write into")
    a = ap.parse_args(argv)
    sf_data = os.path.join(a.starfield, "Data")
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    with open(a.face_json, encoding="utf-8") as fh:
        fit = json.load(fh)
    dials = {int(k.rsplit("(", 1)[1].rstrip(")")): v for k, v in fit["sliders"].items()}
    blends = fit["blends"]

    hairs_masters = plugin_masters(a.hairs_plugin)
    masters = list(hairs_masters) + [os.path.basename(a.hairs_plugin)]
    if masters[0].lower() != "starfield.esm":
        raise SystemExit(f"{a.hairs_plugin}: Starfield.esm is not its first master")

    npcs = sfplugin.records(sf_esm, [b"NPC_"])
    tpl = next((r for r in npcs if sfplugin.edid(r[2]).lower() == a.template.lower()), None)
    if tpl is None:
        raise SystemExit(f"no vanilla NPC {a.template}")
    sf_hdpt = {r[3]: r for r in sfplugin.records(sf_esm, [b"HDPT"])}
    sf_hdpt_edid = {sfplugin.edid(r[2]).lower(): r for r in sf_hdpt.values()}
    hairs = by_edid(a.hairs_plugin)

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

    # the template's head parts, those of the swapped types replaced (added when it has none)
    subs, done, report_parts = [], set(), []
    for s, d in tpl[2]:
        if s == b"PNAM":
            fid = struct.unpack_from("<I", d)[0]
            t = face_fit.hdpt_type(sf_hdpt.get(fid))
            if t in swap:
                if t in done:
                    continue
                done.add(t)
                fid = swap[t]
            report_parts.append((t, f"{fid:08X}"))
            d = struct.pack("<I", fid)
        subs.append((s, d))
    missing = [t for t in swap if t not in done]
    if missing:
        at = max(i for i, (s, _d) in enumerate(subs) if s == b"PNAM") + 1
        subs[at:at] = [(b"PNAM", struct.pack("<I", swap[t])) for t in missing]
        report_parts += [(t, f"{swap[t]:08X}") for t in missing]

    new_fid = sfplugin.new_form_id(0, masters=len(masters))
    subs = face_fit.with_face(subs, dials)                     # dials in; FMRI / FMRG / BMPN / BMPV out
    subs = face_fit.with_blends(subs, blends)
    colours = {}
    if a.hair_color:
        colours[b"HCOL"] = colours[b"FHCL"] = sfplugin.zs(a.hair_color)
    if a.brow_color:
        colours[b"BCOL"] = sfplugin.zs(a.brow_color)
    subs = sfplugin.edit(subs, {b"EDID": sfplugin.zs(a.edid), b"FULL": sfplugin.zs(a.name)}, drop=DROP)
    subs = with_colours(subs, colours)
    subs = face_fit.without_templates(subs)
    rec = (b"NPC_", tpl[1], subs, new_fid)

    os.makedirs(a.out, exist_ok=True)
    info = sfplugin.header_info(sf_esm)
    with open(os.path.join(a.out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build([rec], info, author="Skyrim2Starfield one face", masters=masters))
    names = {fn: ba2.Ba2(os.path.join(sf_data, fn)).names for fn in sorted(os.listdir(sf_data))
             if fn.lower().startswith("starfield - textures") and fn.lower().endswith(".ba2")}
    baked = face_fit.baked_face_index(names)
    written = face_fit.write_baked_face(baked, tpl[3], new_fid, sf_data, a.out, plugin=PLUGIN)
    rep = {"plugin": os.path.join(a.out, PLUGIN), "masters": masters, "npc": a.name, "edid": a.edid,
           "form_id_in_plugin": f"{new_fid:08X}", "template": a.template, "template_form_id": f"{tpl[3]:08X}",
           "head_parts": report_parts, "blends": len(blends), "sliders": len(dials),
           "baked_face_textures": [os.path.relpath(p, a.out) for p in written],
           "console": f"help {a.edid} 4  ->  player.placeatme <its FormID>"}
    with open(os.path.join(a.out, "one_face_plugin.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
