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
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
from fo4sf import ba2, fo4land, sfplugin  # noqa: E402
import face_fit  # noqa: E402
import npc_records  # noqa: E402

PLUGIN = "S2SOneFace.esm"
# head part types, as npc_records (2026-12-20: 2 here, which is the eyes, put each NPC's brow in place of its eyes
# part; the matched brow never landed)
HAIR, BEARD, BROW = npc_records.HAIR, npc_records.FACIAL_HAIR, npc_records.EYEBROWS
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
    has none of that type; None: that type removed); -> (subs, [(type, FormID hex)])."""
    out, done, parts = [], set(), []
    for s, d in subs:
        if s == b"PNAM":
            fid = struct.unpack_from("<I", d)[0]
            t = hdpt_type(fid)
            if t in swap:
                if t in done or swap[t] is None:
                    done.add(t)
                    continue
                done.add(t)
                fid = swap[t]
            parts.append((t, f"{fid:08X}"))
            d = struct.pack("<I", fid)
        out.append((s, d))
    missing = [t for t in swap if t not in done and swap[t] is not None]
    if missing:
        at = max(i for i, (s, _d) in enumerate(out) if s == b"PNAM") + 1
        out[at:at] = [(b"PNAM", struct.pack("<I", swap[t])) for t in missing]
        parts += [(t, f"{swap[t]:08X}") for t in missing]
    return out, parts


DERMA = re.compile(r"^([a-z]+)_(male|female)_(yo|md|ol)\d_sk(\d+)$", re.I)
SKY_HAIR, SKY_BEARD, SKY_BROW = 3, 4, 6       # Skyrim head part types (HDPT PNAM)
RACE_ETHNICITY = {"RedguardRace": "african"}  # the rest of the human races: european


def derma(subs):
    """(ethnicity, female, age yo / md / ol, skin shade number) of an NPC's Dermaesthetic face layer, or None."""
    layer = None
    for s, d in subs:
        if s == b"TNAM":
            layer = fo4land.zstring(d)
        elif s == b"QNAM" and layer == "Dermaesthetic":
            m = DERMA.match(fo4land.zstring(d))
            return (m.group(1).lower(), m.group(2).lower() == "female", m.group(3).lower(), int(m.group(4))) if m else None
    return None


def voice_age(voice_edid):
    """yo / md / ol from a Skyrim voice type's EditorID (MaleOldGrumpy, FemaleYoungEager ...)."""
    v = (voice_edid or "").lower()
    return "ol" if "old" in v else "yo" if "young" in v else "md"


TAKEN_COST = 2.0    # a template already given to another NPC of the batch: as much worse as two shades off


# a template's face layers that are makeup: the game bakes them into its face texture, so a template with any of
# them puts that makeup on our NPC (2026-12-20 Ysolda: eyeshadow, eyeliner, lipstick from FC_Neon_KarolinaGortat;
# Adrianne: lower eyeshadow from Staryard_SofiaRuiz)
MAKEUP_LAYER = re.compile(r"^(lipstick|eyeshadow|eyeliner|cheeks|facepaint|paint|tattoo|makeup|blush)", re.I)
# accent layers that age a face (baked in the same way)
AGE_ACCENT = re.compile(r"crowsfeet|nasolabial|fullface_wrinkles|undereyebags|undereyecrease", re.I)
JEWELRY = re.compile(r"jewel|piercing", re.I)        # head parts of the template's own look (Ysolda's nose stud)


def face_layers(subs):
    """[(layer TNAM, QNAM)] of an NPC's face layers."""
    out, cur = [], None
    for s_, d in subs:
        if s_ == b"TNAM":
            cur = fo4land.zstring(d)
        elif s_ == b"QNAM" and cur is not None:
            out.append((cur, fo4land.zstring(d)))
            cur = None
    return out


def npc_age(voice_edid, race_edid, complexion_edid):
    """yo / md / ol and whether the face wants age lines, from the Skyrim NPC's voice type, race and face
    complexion texture set (FTST: SkinHeadMaleNordComplexion_Age50 ...). 2026-12-20: Kodlak (voice
    MaleUniqueKodlakWhitemane, complexion Age50) came out smooth on the voice alone."""
    v, c = (voice_edid or "").lower(), (complexion_edid or "").lower()
    if "young" in v:
        return "yo", False
    if "old" in v or race_edid == "ElderRace" or "age50" in c or "oldcomplexion" in c:
        return "ol", True
    return "md", "age40" in c


def srgb_to_lab(rgb):
    """CIE Lab (D65) of an sRGB 0-255 colour."""
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ c
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def cheek_colour(rgba):
    """Median sRGB of the two cheeks of a Starfield face colour texture (its UV layout: cheeks at about 35 - 43 % down,
    25 - 35 % and 65 - 75 % across), so eyes, brows, mouth and hair do not count."""
    h, w = rgba.shape[:2]
    rows = slice(int(.35 * h), int(.43 * h))
    pts = np.concatenate([rgba[rows, int(.25 * w):int(.35 * w), :3].reshape(-1, 3),
                          rgba[rows, int(.65 * w):int(.75 * w), :3].reshape(-1, 3)])
    return [float(x) for x in np.median(pts, 0)]


def skin_candidates(npcs, human, female, baked):
    """Vanilla HumanRace NPCs whose baked face can be borrowed: same sex, a baked face, their own face (no template),
    no scripts / quest data, a Dermaesthetic layer and no makeup layer."""
    out = []
    for r in npcs:
        subs = r[2]
        sigs = {x for x, _d in subs}
        acbs = next((d for x, d in subs if x == b"ACBS"), b"\0\0\0\0")
        rnam = next((struct.unpack_from("<I", d)[0] for x, d in subs if x == b"RNAM"), None)
        if rnam != human or bool(struct.unpack_from("<I", acbs)[0] & 1) != female or r[3] not in baked \
                or b"TPLT" in sigs or sigs & {b"VMAD", b"QSTA", b"BNAM"} or b"FMSI" not in sigs:
            continue
        dm = derma(subs)
        if dm is None or dm[1] != female:
            continue
        if any(MAKEUP_LAYER.match(t) for t, _q in face_layers(subs)):
            continue
        out.append(r)
    return out


def shade_colours(cands, colour_of):
    """{(ethnicity, shade): median Lab} of the candidates' measured cheek colours: what a Dermaesthetic shade looks
    like on average (one NPC's name is not reliable: SG02AlbanLopez says African shade 8, its texture is pale)."""
    by = {}
    for r in cands:
        dm = derma(r[2])
        by.setdefault((dm[0], dm[3]), []).append(srgb_to_lab(colour_of(r[3])))
    return {k: np.median(v, 0) for k, v in by.items()}


def target_lab(shades, ethnicity, shade):
    """The typical colour of (ethnicity, shade), else the nearest shade of that ethnicity, else of any."""
    same = [k for k in shades if k[0] == ethnicity] or list(shades)
    k = min(same, key=lambda k_: (abs(k_[1] - shade), k_[1]))
    return shades[k]


AGE_STEP = {"yo": 0, "md": 1, "ol": 2}


def colour_cost(lab_a, lab_b):
    """How far apart two skin colours look for picking: lightness 1 per 5 units, hue / saturation 1 per 15 (the
    town's painted faces are more saturated than Starfield's, so lightness decides)."""
    d = np.asarray(lab_a, float) - np.asarray(lab_b, float)
    return abs(d[0]) / 5 + float(np.hypot(d[1], d[2])) / 15


# brow colour for light hair: the town build's brow colour is a shade under the hair, which in game still reads
# white under grey hair and pale under blonde (owner, 2026-12-20: "Vignar has grey hair but stark white eyebrows, as do
# almost all grey haired characters, same thing happens with blonde"). Starfield's colour values
# (AVMD Modulation_HairFollicleMask, RGB): White 141 140 134, Platinum 162 147 120, Grey 68 65 61, SaltAndBrown 68 56 45,
# SaltAndPepper 56 50 44, Blonde 99 81 51, DirtyBlonde 86 71 45, BlackBrown 57 43 36, Brown 50 36 21; vanilla gives
# 110 of its Platinum-haired NPCs Black brows.
DARKER_BROW = {"White": "SaltAndPepper", "Platinum": "Brown", "Grey": "BlackBrown", "SaltAndBrown": "BlackBrown",
               "SaltAndPepper": "BlackBrown", "Blonde": "Brown", "DirtyBlonde": "Brown"}


def darker_brow(colours):
    """colours {sig: zstring bytes} with BCOL set from the hair colour (HCOL) by DARKER_BROW when the hair is light."""
    hair = fo4land.zstring(colours[b"HCOL"]) if b"HCOL" in colours else ""
    if hair in DARKER_BROW:
        colours = dict(colours)
        colours[b"BCOL"] = DARKER_BROW[hair].encode() + b"\0"
    return colours


NORD_FAMILY = ("NordRace", "ElderRace")
DARK_FACE_BUG_L = 20      # lightness this far under its race's median: Skyrim's dark-face bug (owner, 2026-12-20:
                          # "Vignar is glitched in Skyrim to be dark but shouldn't")


def skin_targets(a, sky_npcs, sky_races, src):
    """{skyrim edid lower: (Lab or None, where from)} for every --npc-fit NPC: its converted face texture's cheek
    colour (--source-plugin's textures, made from its Skyrim skin tone by the town build); an NPC of a light-skinned
    race (Nords and elders: Imperials and Bretons can be tanned, Adrianne is) more than DARK_FACE_BUG_L under the batch
    median of the Nords and elders of its sex gets that median (Vignar is the only elder man: his race alone has no
    median)."""
    from fo4sf import skintone
    folder = os.path.join(os.path.dirname(os.path.abspath(a.source_plugin)), "textures", "actors", "character",
                          "facecustomization", os.path.basename(a.source_plugin))
    out, race_of = {}, {}
    for spec in a.npc_fit:
        e = split(spec, "--npc-fit")[0]
        conv = src.get(f"s2sface_{e}".lower())
        n = sky_npcs.get(e.lower())
        race_of[e.lower()] = ("nord" if (sky_races.get(n["race"], "") if n else "") in NORD_FAMILY else "other",
                              bool(n and n["female"]))
        path = os.path.join(folder, f"{conv[3] & 0xFFFFFF:08x}_color.dds") if conv else ""
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                out[e.lower()] = (srgb_to_lab(cheek_colour(skintone.decode_dds(fh.read()))), "converted face")
        else:
            out[e.lower()] = (None, "shade")
    for k, (lab, _f) in list(out.items()):
        race = race_of[k]
        if lab is None or race[0] != "nord":
            continue
        same = [v[0] for kk, v in out.items() if race_of[kk] == race and v[0] is not None]
        med = np.median(same, 0)
        if lab[0] < med[0] - DARK_FACE_BUG_L:
            out[k] = (med, f"median of the batch's Nord and elder {'women' if race[1] else 'men'} (converted face "
                           f"L {lab[0]:.0f}: Skyrim's dark-face bug)")
    return out


def pick_skin_template(cands, ethnicity, age, wrinkles, lab, colour_of, taken=None):
    """The candidate whose baked face fits: nearest by its measured cheek colour (colour_cost to lab), then age
    (1.5 a step: yo / md / ol), ethnicity and age lines; one in `taken` {FormID: times used} costs TAKEN_COST per use
    (2026-12-20: three of six women came out on ChargenPresetFemale04's skin, the same face texture on three
    people)."""
    best = None
    for r in cands:
        subs = r[2]
        dm = derma(subs)
        layers = face_layers(subs)
        lines = sum(1 for _t, q in layers if AGE_ACCENT.search(q))
        cost = colour_cost(srgb_to_lab(colour_of(r[3])), lab) + (0 if dm[0] == ethnicity else 1) \
            + 1.5 * abs(AGE_STEP.get(dm[2], 1) - AGE_STEP.get(age, 1)) + (1.5 if wrinkles and not lines else 0) \
            + (0.5 * lines if age == "yo" else 0) + 0.1 * len(layers) + TAKEN_COST * (taken or {}).get(r[3], 0)
        if best is None or (cost, sfplugin.edid(subs)) < best[0]:
            best = ((cost, sfplugin.edid(subs)), r)
    return best[1] if best else None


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
    ap.add_argument("--npc-fit", action="append", default=[],
                    help="\"Skyrim EditorID|one_face.json\" (repeatable): that NPC with its skin template picked by "
                         "pick_skin_template (its converted Dermaesthetic layer's shade, its race, its Skyrim voice "
                         "type's age), its Skyrim hair / beard / brow (S2SSkyrimHairs.esm, --brow-map), and its "
                         "converted record's colours, outfit, voice and body (--source-plugin S2SFace_<EditorID>)")
    ap.add_argument("--skyrim-data", help="Skyrim's Data folder (--npc-fit)")
    ap.add_argument("--brow-map", help="face_fit's _brow_map.json (--npc-fit)")
    ap.add_argument("--beard-map", help="beard_match.py's beard_match.json (--npc-fit): each Skyrim beard as the "
                                        "closest-shaped vanilla Starfield beard, as face_fit --beard-map (2026-11-07, "
                                        "owner's choice); without it the converted beard in --hairs-plugin")
    ap.add_argument("--hair", help="--fit NPCs: hair head part EditorID in --hairs-plugin")
    ap.add_argument("--beard", help="--fit NPCs: facial hair head part EditorID in --hairs-plugin")
    ap.add_argument("--brow", help="--fit NPCs: vanilla eyebrow head part EditorID")
    ap.add_argument("--hair-color")
    ap.add_argument("--brow-color")
    ap.add_argument("--edid-prefix", default="S2SOneFace_")
    ap.add_argument("--out", required=True, help="the MO2 mod folder (or any folder) to write into")
    a = ap.parse_args(argv)
    if not a.fit and not a.own_skin and not a.npc_fit:
        raise SystemExit("nothing to build: give --fit and / or --own-skin")
    if (a.own_skin or a.npc_fit) and not a.source_plugin:
        raise SystemExit("--own-skin / --npc-fit need --source-plugin")
    if a.npc_fit and not (a.skyrim_data and a.brow_map):
        raise SystemExit("--npc-fit needs --skyrim-data and --brow-map")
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

    names = {fn: ba2.Ba2(os.path.join(sf_data, fn)).names for fn in sorted(os.listdir(sf_data))
             if fn.lower().startswith("starfield - textures") and fn.lower().endswith(".ba2")}
    baked = face_fit.baked_face_index(names)
    tpl_of = {}                                       # FormID -> template record (its baked face)

    if a.npc_fit:
        from fo4sf import skyrimload, skyrimnpc
        sky_esm = os.path.join(a.skyrim_data, "Skyrim.esm")
        human = next(r[3] for r in sfplugin.records(sf_esm, [b"RACE"]) if sfplugin.edid(r[2]) == "HumanRace")
        sky_race_recs = {fid: x for _t, _h, x, fid in skyrimload.records(sky_esm, [b"RACE"])}
        sky_races = {fid: sfplugin.edid(x) for fid, x in sky_race_recs.items()}
        sky_voices = {fid: sfplugin.edid(x) for _t, _h, x, fid in skyrimload.records(sky_esm, [b"VTYP"])}
        sky_hdpt = {fid: (sfplugin.edid(x), struct.unpack_from("<I", dict(x).get(b"PNAM", bytes(4)))[0])
                    for _t, _h, x, fid in skyrimload.records(sky_esm, [b"HDPT"])}
        sky_txst = {fid: sfplugin.edid(x) for _t, _h, x, fid in skyrimload.records(sky_esm, [b"TXST"])}
        sky_npcs, sky_ftst = {}, {}
        for _t, _h, x, fid in skyrimload.records(sky_esm, [b"NPC_"]):
            sky_npcs[sfplugin.edid(x).lower()] = skyrimnpc.parse_npc(x, fid)
            f = dict(x).get(b"FTST")
            sky_ftst[sfplugin.edid(x).lower()] = sky_txst.get(struct.unpack("<I", f)[0]) if f else None
        # the borrowed face textures' measured colours, cached beside --out (decoding about a thousand takes minutes)
        colour_cache_path = os.path.join(os.path.dirname(os.path.abspath(a.out)), "_baked_cheek_colours.json")
        colours = {}
        if os.path.isfile(colour_cache_path):
            with open(colour_cache_path, encoding="utf-8") as fh:
                colours = json.load(fh)
        opened = {}

        def colour_of(fid):
            k = f"{fid:08X}"
            if k not in colours:
                arc, name = baked[fid]["color"]
                if arc not in opened:
                    opened[arc] = ba2.Ba2(os.path.join(sf_data, arc))
                from fo4sf import skintone
                colours[k] = cheek_colour(skintone.decode_dds(opened[arc].read(name)))
            return colours[k]
        cands = {f: skin_candidates(npcs, human, f, baked) for f in (False, True)}
        shades = {f: shade_colours(cands[f], colour_of) for f in (False, True)}
        with open(colour_cache_path, "w", encoding="utf-8") as fh:
            json.dump(colours, fh)
        print(f"skin templates: {len(cands[False])} men, {len(cands[True])} women (no makeup)", flush=True)
        with open(a.brow_map, encoding="utf-8") as fh:
            brow_map = json.load(fh)["skyrim"]
        beard_map = {}
        if a.beard_map:
            with open(a.beard_map, encoding="utf-8") as fh:
                beard_map = json.load(fh).get("matches", {})
        src = {sfplugin.edid(r[2]).lower(): r for r in sfplugin.records(a.source_plugin, [b"NPC_"])}
        taken = {tpl[3]: 1} if a.fit else {}
        targets = skin_targets(a, sky_npcs, sky_races, src)
        for spec in a.npc_fit:
            sky_edid, path = split(spec, "--npc-fit")
            n = sky_npcs.get(sky_edid.lower())
            conv = src.get(f"s2sface_{sky_edid}".lower())
            if n is None or conv is None:
                raise SystemExit(f"{sky_edid}: not in Skyrim.esm or not S2SFace_{sky_edid} in {a.source_plugin}")
            female = bool(n["female"])
            race = sky_races.get(n["race"], "")
            parts = {t: e for e, t in (sky_hdpt.get(p, ("", None)) for p in n["head_parts"])}
            # a part type the record lacks comes from its race's defaults, as in Skyrim (Whiterun: Fianna, Nazeem,
            # Farengar, Olfrid and Saffir have no hair on their record)
            defaults = npc_records.race_defaults(sky_race_recs.get(n["race"], []))[female]
            for e, t in (sky_hdpt.get(p, ("", None)) for p in defaults):
                if t in (SKY_HAIR, SKY_BROW) and t not in parts:
                    parts[t] = e
            dm = derma(conv[2]) or ("european", female, "md", 1)
            age, wrinkles = npc_age(sky_voices.get(n["voice"]), race, sky_ftst.get(sky_edid.lower()))
            eth = RACE_ETHNICITY.get(race, "european")
            lab, lab_from = targets[sky_edid.lower()]
            if lab is None:
                lab, lab_from = target_lab(shades[female], eth, dm[3]), "shade"
            t = pick_skin_template(cands[female], eth, age, wrinkles, lab, colour_of, taken)
            if t is None:
                raise SystemExit(f"{sky_edid}: no skin template")
            taken[t[3]] = taken.get(t[3], 0) + 1
            # a Skyrim hair / beard without a converted twin in --hairs-plugin, or none on the record (the race's
            # default): the template's stays, and the report says so
            notes = []

            def converted(t_, what):
                e = parts.get(t_)
                if not e:
                    notes.append(f"no Skyrim {what} on the record: the template's")
                    return None
                r = hairs.get(f"s2s_{e}".lower())
                if r is None:
                    notes.append(f"{what} {e}: not converted, " + ("none" if what == "beard" else "the template's"))
                return r[3] if r is not None else None
            sw = {}
            h = converted(SKY_HAIR, "hair")
            if h:
                sw[HAIR] = h
            if not female:
                bm = beard_map.get(parts.get(SKY_BEARD) or "")
                if bm:
                    sw[BEARD] = int(bm["form_id"], 16)
                else:
                    sw[BEARD] = converted(SKY_BEARD, "beard") if parts.get(SKY_BEARD) else None
            brow = brow_map.get(parts.get(SKY_BROW) or "", {}).get("form_id")
            if brow:
                sw[BROW] = int(brow, 16)
            with open(path, encoding="utf-8") as fh:
                fit = json.load(fh)
            dials = {int(k.rsplit("(", 1)[1].rstrip(")")): v for k, v in fit["sliders"].items()}
            # the template's jewellery goes (its look, not this NPC's)
            tsubs = [(x, d) for x, d in t[2] if not (x == b"PNAM" and JEWELRY.search(
                sfplugin.edid(sf_hdpt[struct.unpack("<I", d)[0]][2]) if struct.unpack("<I", d)[0] in sf_hdpt else ""))]
            subs, plist = with_parts(tsubs, sw, lambda f: face_fit.hdpt_type(sf_hdpt.get(f)))
            subs = face_fit.with_blends(face_fit.with_face(subs, dials), fit["blends"])
            subs = with_colours(subs, darker_brow({x: d for x, d in conv[2] if x in COLOUR_SIGS}))
            keep = {x: d for x, d in conv[2] if x in (b"DOFT", b"VTCK", b"MWGT")}
            subs = sfplugin.edit(subs, keep)
            full = next((fo4land.zstring(d) for x, d in conv[2] if x == b"FULL"), sky_edid)
            edid = f"{a.edid_prefix}{len(recs)}"
            hdr_of[edid] = t[1]
            fid = finish(subs, f"{full} (one face)", edid)
            tpl_of[fid] = t
            rows.append({"name": f"{full} (one face)", "kind": "npc fit", "skyrim": sky_edid, "race": race,
                         "from": os.path.basename(path), "local_form_id": f"{fid & 0xFFFFFF:06X}",
                         "template": sfplugin.edid(t[2]), "template_derma": derma(t[2]),
                         "wanted": {"ethnicity": eth, "age": age, "age_lines": wrinkles, "shade": dm[3],
                                    "lab": [round(float(x), 1) for x in lab], "lab_from": lab_from,
                                    "complexion": sky_ftst.get(sky_edid.lower())},
                         "template_cheek_rgb": [round(x) for x in colour_of(t[3])],
                         "template_layers": [q for _t, q in face_layers(t[2])],
                         "blends": len(fit["blends"]), "sliders": len(dials), "head_parts": plist,
                         "notes": notes})

    os.makedirs(a.out, exist_ok=True)
    info = sfplugin.header_info(sf_esm)
    with open(os.path.join(a.out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build(recs, info, author="Skyrim2Starfield one face", masters=masters))
    for (_t, _h, _s, fid), row in zip(recs, rows):
        src_fid = tpl_of.get(fid, tpl)[3]
        row["baked_face_textures"] = len(face_fit.write_baked_face(baked, src_fid, fid, sf_data, a.out, plugin=PLUGIN))
    rep = {"plugin": os.path.join(a.out, PLUGIN), "masters": masters, "template": a.template,
           "template_form_id": f"{tpl[3]:08X}", "npcs": rows,
           "console": "help <name> 4 finds them by name (the game keeps no NPC EditorIDs); the in-game FormID is the "
                      "plugin's load-order index followed by local_form_id"}
    with open(os.path.join(a.out, "one_face_plugin.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
