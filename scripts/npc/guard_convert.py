"""Skyrim's town guards as Starfield guards (stage 1 of docs/npc/guards.md: guards stand in the town in their Skyrim
armour, with Starfield's guard machinery). Writes S2SGuards.esm and guards.json into --out (an MO2 mod folder).

    python -I scripts\\npc\\guard_convert.py --skyrim-data "$sky" --starfield "$sf" ^
        --town-npcs C:\\Modding\\work\\s2s\\whiterun_npcs\\town_npcs.json --faces "$mods\\S2S Face Test\\faces.json" ^
        --clothes "$mods\\S2S Clothes" --weapons-plugin "$mods\\S2S Iron Weapons\\S2SWeapons.esm" --out "$mods\\S2S Guards"

2026-12-06 (owner: "get guards working for our converter", then "start stage 1"). Input: town_npcs.py's guards (status
'guard': a non-unique NPC in IsGuardFaction that a new game shows; Whiterun: the Imperial set, 17 posts and an
officer). Skyrim guards have no face of their own (their traits come from a leveled list of faces, LCharGuardImperial),
so each guard takes one of the faces its list gives, fitted by face_fit.py like any NPC (town_npcs' plan lists them),
spread over the guards in EditorID order.

Per guard, an NPC record = the face's face-test NPC (S2SFaceTest.esm: face, hair, race, body) with Starfield's guard
parts from a vanilla guard (--guard-template, UC_NA_GuardMale01, verified on Starfield.esm): factions GuardFaction and
the guard's own converted crime faction, class (CNAM), AI data (AIDT), combat style (ZNAM), actor values (PRPS), voice
type (VTCK: Starfield's crime dialogue is voiced for it), plus the keyword GuardKeyword (on EncSecurity01Template, the
template every UC security NPC inherits from). Starfield's arrest dialogue, quest DialogueCrimeGuards, asks IsGuard (the
condition's function 125) and GetInFaction GuardFaction; what IsGuard reads is unresolved, so the guard carries both
markers. Its Skyrim outfit (S2S_<outfit> from item_convert.py's S2SClothes.esm) and, with --weapons-plugin, a converted
sword. EditorID S2SGuard_<Skyrim EditorID>; its name is the Skyrim one ("Whiterun Guard").

Per Skyrim crime faction the guards use (CrimeFactionWhiterun): S2S_<EditorID>, a copy of Starfield's CrimeFactionUC
with Skyrim's name and bounties (CRVA: Skyrim's 20 bytes + Starfield's last float; --bounty starfield keeps UC's). Its
relations (XNAM), faction type (DNAM), crime group (CRGR) and prisons (PRIS: prison / companion-wait markers, contraband
containers, landing pads) are New Atlantis' and are dropped: the jail is stage 2.

Stage 3 (2026-12-07, owner's second run: "none of them have voicelines"), with --voice-lines (guard_voice.py's --out):
Skyrim's guard greetings in the guards' Skyrim voices. A quest S2S_SkyrimGuardGreetings (a copy of Starfield's
DialogueGeneric, as npc_voice.py's) with one greeting topic; one response per Skyrim line and voice, said by every guard
whose face has that Skyrim voice (GetIsID ... OR ...). The guards keep their Starfield voice type (VTCK: the arrest
lines need it), so the audio goes where the game looks for it: Sound\\Voice\\S2SGuards.esm\\<that voice type>\\
<response's audio ID>.wem (+ .ffxanim), the ID the response's FormID without its load-order byte (npc_voice.py).

Masters: S2SFaceTest.esm's own, S2SFaceTest.esm, then S2SClothes / S2SWeapons when used. guards.json is in faces.json's
form (npcs[].test_npc.form_id / template_form_id, "plugin"), so make_schedule.py --faces <guards.json> places them
(PluginSpike overrides each record with its packages). The face's baked textures are copied under each guard's FormID.
"""
import argparse
import json
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

from fo4sf import bsa, packages, sfplugin, skyrimnpc  # noqa: E402
import npc_records  # noqa: E402

PLUGIN = "S2SGuards.esm"
FACE_PLUGIN = "S2SFaceTest.esm"
CLOTHES_PLUGIN = "S2SClothes.esm"
CLOTHES_IDS = "S2SClothes_ids.json"
GUARD_TEMPLATE = "UC_NA_GuardMale01"
CRIME_TEMPLATE = "CrimeFactionUC"
GUARD_FACTIONS = ("GuardFaction",)
GUARD_KEYWORD = "GuardKeyword"
WEAPON = "S2S_IronSword"
# Starfield NPC_ subrecord order (vanilla guards UC_NA_GuardMale01 / UC_NA_GuardFemale02, EncSecurity01Template): new
# subrecords go after the last one that comes before them here, so Mutagen reads them where it expects them
ORDER = [b"EDID", b"OBND", b"ODTY", b"ACBS", b"SNAM", b"INAM", b"VTCK", b"TPLT", b"TPTA", b"RNAM", b"ECOR", b"ATKR",
         b"PRPS", b"COCT", b"CNTO", b"AIDT", b"PKID", b"KSIZ", b"KWDA", b"STOP", b"CNAM", b"FULL", b"SHRT", b"LNAM",
         b"DATA", b"DNAM", b"PNAM", b"ZNAM", b"NAM5", b"NAM6", b"NAM4", b"MWGT", b"DOFT", b"SOFT", b"DPLT", b"CRIF",
         b"EDCT"]
FROM_TEMPLATE = (b"CNAM", b"AIDT", b"ZNAM", b"PRPS")
# 2026-12-06 (owner's first run: "they all have UC lines", e.g. "UC Security! Stand down!"): the template's voice
# UCSecurityMale01 is what selects Starfield's UC barks (DialogueGenericGuards: GetIsVoiceType VoicesDialogueGuards_UC;
# the crime faction plays no part). The generic voices are in VoicesDialogueArrestingGuards_ALL [000AA20A] (verified)
# and have recorded every faction-free arrest line of DialogueCrimeGuards (pay / jail / resist); no voice of a security
# force is free of its name. They get no guard barks (hellos, combat): Skyrim's own guard lines are stage 3.
VOICES = {"male": "GenericMaleEvenToned", "female": "GenericFemaleEvenToned"}
CRIME_DROP = (b"XNAM", b"DNAM", b"CRGR", b"PRIS")
SKYRIM_CRVA = 20                                  # Skyrim's CRVA; Starfield's is 24 (one float more)


def put(subs, sig: bytes, values, order=ORDER) -> list:
    """subs with every `sig` subrecord replaced by [(sig, v) for v in values]: where the first one was, else after the
    last subrecord that comes before `sig` in `order` (subrecords not in `order` are skipped over), else at the end."""
    values = list(values)
    first = next((i for i, (s, _d) in enumerate(subs) if s == sig), None)
    out = [(s, d) for s, d in subs if s != sig]
    if first is None:
        rank = order.index(sig) if sig in order else len(order)
        at = len(out)
        for i, (s, _d) in enumerate(out):
            if s in order and order.index(s) < rank:
                at = i + 1
        first = at
    return out[:first] + [(sig, v) for v in values] + out[first:]


def with_keyword(subs, kw: int) -> list:
    """subs with kw in KWDA (KSIZ kept in step)."""
    have = sfplugin.keywords(subs)
    if kw in have:
        return subs
    have = have + [kw]
    subs = put(subs, b"KSIZ", [struct.pack("<I", len(have))])
    return put(subs, b"KWDA", [struct.pack(f"<{len(have)}I", *have)])


def guard_subs(face_subs, tpl_subs, edid: str, name: str, factions, crime_faction, outfit=None, weapon=None,
               keyword=None, voice=None) -> list:
    """The guard NPC record: the face NPC's subrecords with the guard's EditorID and name, the template guard's
    FROM_TEMPLATE subrecords, the voice type (VTCK), factions [(FormID, rank)] (SNAM: FormID + rank s8), CRIF, outfit (DOFT), a weapon in its
    inventory (COCT / CNTO) and the guard keyword. TPLT / TPTA are dropped (the face NPC's own traits are kept)."""
    subs = [(s, d) for s, d in face_subs if s not in (b"TPLT", b"TPTA")]
    subs = put(subs, b"EDID", [sfplugin.zs(edid)])
    subs = put(subs, b"FULL", [sfplugin.zs(name)])
    for sig in FROM_TEMPLATE:
        vals = [d for s, d in tpl_subs if s == sig]
        if vals:
            subs = put(subs, sig, vals)
    if voice is not None:
        subs = put(subs, b"VTCK", [struct.pack("<I", voice)])
    subs = put(subs, b"SNAM", [struct.pack("<Ib", f, r) for f, r in factions])
    if crime_faction is not None:
        subs = put(subs, b"CRIF", [struct.pack("<I", crime_faction)])
    if outfit is not None:
        # SOFT too, as face_fit does (DOFT = SOFT): 2026-12-08, owner's screenshot of a Markarth City Guard in Imperial
        # light armour - his inventory had the Reach outfit (DOFT) unworn and S2S_GuardImperialOutfit worn, the SOFT
        # left from the face NPC (EncGuardImperialM07MaleGuard's own outfit). Every town's guards had their face's SOFT
        subs = put(subs, b"DOFT", [struct.pack("<I", outfit)])
        subs = put(subs, b"SOFT", [struct.pack("<I", outfit)])
    if weapon is not None:
        items = [d for s, d in subs if s == b"CNTO"]
        items = [d for d in items if struct.unpack_from("<I", d)[0] != weapon] + [struct.pack("<Ii", weapon, 1)]
        subs = put(subs, b"COCT", [struct.pack("<I", len(items))])
        subs = put(subs, b"CNTO", items)
    if keyword is not None:
        subs = with_keyword(subs, keyword)
    return subs


def crime_crva(skyrim: bytes, starfield: bytes, bounty: str = "skyrim") -> bytes:
    """Starfield's CRVA (24 bytes) with Skyrim's bounties: Skyrim's 20 bytes (arrest, attack on sight, murder, assault,
    trespass, pickpocket, unused, steal multiplier, escape, werewolf) then Starfield's last 4 (a float, 0.0045 on
    CrimeFactionUC: not in Skyrim). bounty 'starfield': Starfield's unchanged (its bounties are about 15x Skyrim's)."""
    if bounty == "starfield" or len(skyrim) < SKYRIM_CRVA or len(starfield) <= SKYRIM_CRVA:
        return starfield
    return skyrim[:SKYRIM_CRVA] + starfield[SKYRIM_CRVA:]


def crime_subs(tpl_subs, edid: str, name: str, skyrim_crva: bytes, bounty: str = "skyrim") -> list:
    """A crime faction: Starfield's template faction with our EditorID, name and bounties, New Atlantis' relations,
    type, crime group and prisons dropped."""
    out = []
    for s, d in tpl_subs:
        if s in CRIME_DROP:
            continue
        if s == b"EDID":
            d = sfplugin.zs(edid)
        elif s == b"FULL":
            d = sfplugin.zs(name)
        elif s == b"CRVA":
            d = crime_crva(skyrim_crva, d, bounty)
        out.append((s, d))
    return out


def assign_faces(guards, keep=None) -> dict:
    """{guard EditorID: face EditorID}: per list of faces, its guards in EditorID order take them in turn (Skyrim picks
    one at random; this gives the same variety, the same every run). keep {guard: face}: the last run's faces
    (guards.json), kept where still in the guard's list (2026-12-07: new guards outside the city took faces in turn
    and shifted every city guard's); the others take the least used face of their list, in list order."""
    keep = keep or {}
    out, used = {}, {}
    gs = [g for g in sorted(guards, key=lambda r: r["edid"].lower()) if g.get("guard_faces")]
    for g in gs:
        f = keep.get(g["edid"])
        if f in g["guard_faces"]:
            out[g["edid"]] = f
            cnt = used.setdefault(tuple(g["guard_faces"]), {})
            cnt[f] = cnt.get(f, 0) + 1
    for g in gs:
        if g["edid"] in out:
            continue
        faces = g["guard_faces"]
        cnt = used.setdefault(tuple(faces), {})
        f = min(faces, key=lambda x: (cnt.get(x, 0), faces.index(x)))
        out[g["edid"]] = f
        cnt[f] = cnt.get(f, 0) + 1
    return out


def town_guards(towns) -> list:
    """The guard rows (status 'guard') of several town_npcs.json contents, in order, each EditorID once (the first):
    one S2SGuards.esm holds every town's guards (2026-12-08, the other cities' people)."""
    out, seen = [], set()
    for town in towns:
        for r in town.get("npcs", []):
            if r.get("status") == "guard" and r["edid"].lower() not in seen:
                seen.add(r["edid"].lower())
                out.append(r)
    return out


def previous_run(out_dir):
    """({guard EditorID: face}, {guard EditorID: FormID low 24 bits}, {crime faction EditorID: low 24 bits}) of the
    guards.json already in out_dir (empty without one): records keep their ids and faces when guards are added."""
    try:
        with open(os.path.join(out_dir, "guards.json"), encoding="utf-8") as fh:
            prev = json.load(fh)
    except (OSError, ValueError):
        return {}, {}, {}
    faces, ids = {}, {}
    for r in prev.get("npcs", []):
        if r.get("edid") and r.get("face"):
            faces[r["edid"]] = r["face"]
        try:
            ids[r["edid"]] = int(r["test_npc"]["form_id"], 16) & 0xFFFFFF
        except (KeyError, TypeError, ValueError):
            pass
    crimes = {}
    for c in prev.get("crime_factions", []):
        try:
            crimes[c["edid"]] = int(c["form_id"], 16) & 0xFFFFFF
        except (KeyError, TypeError, ValueError):
            pass
    return faces, ids, crimes


def masters_for(face_masters, extra) -> list:
    """The plugin's masters: the face plugin's, the face plugin, then each extra one not already there."""
    out = list(face_masters) + [FACE_PLUGIN]
    for m in extra:
        if m and m.lower() not in [x.lower() for x in out]:
            out.append(m)
    return out


def index_of(masters, name) -> int:
    return [m.lower() for m in masters].index(name.lower())


def chain_value(sky, fid, keys, flag):
    """(value, parsed NPC) of the first non-empty parsed NPC field of `keys` down fid's templates that use `flag`."""
    seen = set()
    while fid is not None and fid not in seen and len(seen) < 8 and sky.kind(fid) == "NPC_":
        seen.add(fid)
        n = skyrimnpc.parse_npc(sky.subs(fid), fid)
        for key in keys:
            if n.get(key) is not None:
                return n[key], n
        fid = n["template"] if n["template"] and n["template_flags"] & flag else None
    return None, None


def crime_faction_of(sky, fid):
    """A Skyrim NPC's crime faction (CRIF), down its factions templates."""
    seen = set()
    while fid is not None and fid not in seen and len(seen) < 8 and sky.kind(fid) == "NPC_":
        seen.add(fid)
        subs = sky.subs(fid)
        crif = next((struct.unpack_from("<I", d)[0] for s, d in subs if s == b"CRIF" and len(d) >= 4), None)
        if crif:
            return crif
        n = skyrimnpc.parse_npc(subs, fid)
        fid = n["template"] if n["template"] and n["template_flags"] & skyrimnpc.TEMPLATE_FACTIONS else None
    return None


def baked_textures(face_dir, fid: int, plugin: str = FACE_PLUGIN) -> dict:
    """{kind: bytes} of a face-test NPC's baked face textures: loose in the face mod, else in its textures archive."""
    rel = f"textures/actors/character/facecustomization/{plugin}"
    out = {}
    arc = None
    for kind in ("color", "normal", "rough", "ao"):
        name = f"{fid & 0xFFFFFF:08x}_{kind}.dds"
        p = os.path.join(face_dir, *rel.split("/"), name)
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                out[kind] = fh.read()
            continue
        if arc is None:
            from fo4sf import ba2
            ap = os.path.join(face_dir, plugin[:-4] + " - Textures.ba2")
            arc = ba2.Ba2(ap) if os.path.isfile(ap) else False
        if arc:
            i = arc.find(f"{rel}/{name}")
            if i is not None:
                out[kind] = arc.read(i)
    return out


def add_greetings(rows, voice_dir, out_dir, quest_tpl, new_fid, notes):
    """Stage 3 (module doc): ([the quest], {quest: its topic, topic: its responses}) of the guards' Skyrim greetings
    from guard_voice.py's --out (one folder, or a list: 2026-12-08, owner "other guards dont have voices?" - one per
    town, each picked for its own town's guards, merged here); copies each line's .wem / .ffxanim under out_dir. Sets
    row["greetings"]."""
    import npc_voice
    dirs = [voice_dir] if isinstance(voice_dir, str) else list(voice_dir)
    # guard_voice.py's per-guard pick (--guards-from): {Skyrim voice type lower: {guard EditorID: {INFO hex}}}. With a
    # pick, a guard not in it says nothing (2026-12-08: the lines are Whiterun's, picked for Whiterun Hold's guards;
    # Solitude's guards would otherwise greet with "Dragonsreach" tips); with none at all, every guard says every line.
    # Several folders: the picks are joined (each town's guards are in their own town's pick only)
    said = {}
    by_voice = {}
    for vd in dirs:
        try:
            with open(os.path.join(vd, "lines.json"), encoding="utf-8") as fh:
                rep = json.load(fh)
        except (OSError, ValueError):
            notes.append(f"{vd}: no lines.json")
            continue
        try:
            with open(os.path.join(vd, "guard_lines.json"), encoding="utf-8") as fh:
                for vt, v in (json.load(fh).get("voices") or {}).items():
                    per = said.setdefault(vt.lower(), {})
                    for g, i in (v.get("by_guard") or {}).items():
                        per[g] = per.get(g, set()) | set(i)
        except (OSError, ValueError):
            pass
        for n in rep.get("npcs", []):
            if not (n.get("voice_type") and n.get("lines")):
                continue
            e = by_voice.setdefault(n["voice_type"].lower(), {"voice_type": n["voice_type"], "lines": [], "keys": set()})
            for ln in n["lines"]:
                k = (ln.get("info"), ln.get("number"))
                if k not in e["keys"] and ln.get("result") == "wem":
                    e["keys"].add(k)
                    e["lines"].append(dict(ln, src=os.path.join(vd, "lines", n["voice_type"])))
    voice_dir = ", ".join(dirs)
    header = quest_tpl[1]
    groups = {}
    for r in rows:
        sv, fv = (r.get("skyrim_voice") or "").lower(), r.get("voice")
        if not sv or not fv or sv not in by_voice:
            notes.append(f"{r['edid']}: no greetings (Skyrim voice {r.get('skyrim_voice')}, Starfield voice {fv}; "
                         f"{voice_dir} has {sorted(by_voice)})")
            continue
        groups.setdefault((sv, fv), []).append(r)
    if not groups:
        return [], {}
    qfid, dfid = new_fid(), new_fid()
    infos = []
    cleared = set()
    for (sv, fv), members in sorted(groups.items()):
        entry = by_voice[sv]
        folder = os.path.join(out_dir, "Sound", "Voice", PLUGIN, fv)
        if folder not in cleared and os.path.isdir(folder):
            # our own folder: last run's lines go (their ids change when guards are added), this run's are copied
            for n in os.listdir(folder):
                if n.lower().endswith((".wem", ".ffxanim")):
                    os.remove(os.path.join(folder, n))
        cleared.add(folder)
        first = len(infos)
        heard = {}
        for ln in entry["lines"]:
            if ln.get("result") != "wem":
                continue
            per = said.get(sv, {})
            speakers = [m for m in members if (not per) or ln["info"] in per.get(m["edid"], ())]
            if not speakers:
                continue
            who = [int(m["test_npc"]["form_id"], 16) for m in speakers]
            for m in speakers:
                heard[m["edid"]] = heard.get(m["edid"], 0) + 1
            stem = f"{ln['info']}_{ln['number']}"
            src = ln["src"]
            ifid = new_fid()
            name = f"{ifid & 0xFFFFFF:08x}"
            os.makedirs(folder, exist_ok=True)
            shutil.copyfile(os.path.join(src, stem + ".wem"), os.path.join(folder, name + ".wem"))
            lip = os.path.join(src, stem + ".ffxanim")
            if os.path.isfile(lip):
                shutil.copyfile(lip, os.path.join(folder, name + ".ffxanim"))
            t, h, subs, f = npc_voice.response(header, ifid, ln["text"], who[0], sound_id=int(name, 16))
            ctdas = [(b"CTDA", bytes([1 if k + 1 < len(who) else 0]) + npc_voice.ctda_get_is_id(g)[1:])
                     for k, g in enumerate(who)]                   # GetIsID a OR GetIsID b ... (OR flag: bit 0)
            subs = [x for x in subs if x[0] != b"CTDA"]
            at = next(i for i, x in enumerate(subs) if x[0] == b"NAM0")
            infos.append((t, h, subs[:at] + ctdas + subs[at:], f))
        if len(infos) > first:                                     # the group's last random line: Random End
            t, h, subs, f = infos[-1]
            infos[-1] = (t, h, sfplugin.edit(subs, {b"ENAM": struct.pack("<HH", npc_voice.RANDOM |
                                                                         npc_voice.RANDOM_END, 0)}), f)
        for m in members:
            m["greetings"] = {"skyrim_voice": entry["voice_type"], "lines": heard.get(m["edid"], 0), "folder": fv}
    if not infos:
        notes.append(f"{voice_dir}: no converted (.wem) lines")
        return [], {}
    quest = npc_voice.quest(quest_tpl, qfid, "S2S_SkyrimGuardGreetings", "S2S Skyrim guard greetings")
    children = {qfid: (10, [npc_voice.topic(header, dfid, "S2S_SkyrimGuardGreetings_Hellos", qfid,
                                            [i[3] for i in infos])]),
                dfid: (7, infos)}
    return [quest], children


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield", required=True, help="Starfield install folder")
    ap.add_argument("--town-npcs", required=True, action="append",
                    help="town_npcs.py's town_npcs.json (status 'guard'); repeatable: every town's guards in the one "
                         "plugin (2026-12-08: a Solitude run must not drop Whiterun's)")
    ap.add_argument("--faces", required=True, help="face_fit.py's faces.json (S2SFaceTest.esm beside it)")
    ap.add_argument("--clothes", default="", help="the S2S Clothes mod folder (S2SClothes.esm, S2SClothes_ids.json)")
    ap.add_argument("--weapons-plugin", default="", help=f"S2SWeapons.esm: each guard carries its {WEAPON}")
    ap.add_argument("--weapon", default=WEAPON)
    ap.add_argument("--guard-template", default=GUARD_TEMPLATE, help="the vanilla Starfield guard whose parts are used")
    ap.add_argument("--crime-template", default=CRIME_TEMPLATE)
    ap.add_argument("--guard-faction", action="append", default=[],
                    help=f"Starfield factions every guard joins (default {', '.join(GUARD_FACTIONS)})")
    ap.add_argument("--bounty", choices=("skyrim", "starfield"), default="skyrim")
    ap.add_argument("--voice-male", default=VOICES["male"], help="Starfield voice type of male guards")
    ap.add_argument("--voice-female", default=VOICES["female"], help="Starfield voice type of female guards")
    ap.add_argument("--strings-language", default="english")
    ap.add_argument("--voice-lines", action="append", default=[],
                    help="guard_voice.py's --out (lines.json + converted .wem): the guards' Skyrim greetings; "
                         "repeatable, one per town (2026-12-08)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    notes = []
    guards = town_guards(read_json(t) for t in a.town_npcs)
    if not guards:
        sys.exit(f"no guards in {', '.join(a.town_npcs)} (town_npcs.py: status 'guard')")
    faces = read_json(a.faces)
    face_dir = os.path.dirname(os.path.abspath(a.faces))
    face_plugin = os.path.join(face_dir, FACE_PLUGIN)
    face_rows = {r["edid"].lower(): r for r in faces.get("npcs", []) if isinstance(r.get("test_npc"), dict)}

    sf_esm = os.path.join(a.starfield, "Data", "Starfield.esm")
    info = sfplugin.header_info(sf_esm)
    sf = sfplugin.records(sf_esm, [b"NPC_", b"FACT", b"KYWD", b"VTYP"] + ([b"QUST"] if a.voice_lines else []))
    sf_by = {(t, sfplugin.edid(s).lower()): (t, h, s, f) for t, h, s, f in sf}
    tpl = sf_by.get((b"NPC_", a.guard_template.lower()))
    ctpl = sf_by.get((b"FACT", a.crime_template.lower()))
    if tpl is None or ctpl is None:
        sys.exit(f"Starfield.esm has no {a.guard_template if tpl is None else a.crime_template}")
    joins = []
    for e in a.guard_faction or GUARD_FACTIONS:
        f = sf_by.get((b"FACT", e.lower()))
        if f is None:
            notes.append(f"no Starfield faction {e}")
        else:
            joins.append(f[3])
    kw = sf_by.get((b"KYWD", GUARD_KEYWORD.lower()))
    kw = kw[3] if kw else None
    voices = {}
    for sex, e in (("male", a.voice_male), ("female", a.voice_female)):
        v = sf_by.get((b"VTYP", e.lower()))
        if v is None:
            notes.append(f"no Starfield voice type {e}: {sex} guards keep their face NPC's voice")
        voices[sex] = v[3] if v else None

    face_masters = npc_records.plugin_masters(face_plugin)
    if not face_masters or face_masters[0].lower() != "starfield.esm":
        sys.exit(f"{face_plugin}: Starfield.esm is not its first master ({face_masters})")
    clothes_ids = {}
    if a.clothes and os.path.exists(os.path.join(a.clothes, CLOTHES_IDS)):
        clothes_ids = {k.lower(): int(v, 16) for k, v in read_json(os.path.join(a.clothes, CLOTHES_IDS))["ids"].items()}
    else:
        notes.append("no S2SClothes_ids.json: guards keep their face NPC's outfit")
    weapon_oid = None
    if a.weapons_plugin:
        wn = len(npc_records.plugin_masters(a.weapons_plugin))
        weapon_oid = next((f & 0xFFFFFF for _t, _h, s, f in sfplugin.records(a.weapons_plugin, [b"WEAP"])
                           if sfplugin.edid(s).lower() == a.weapon.lower() and f >> 24 == wn), None)
        if weapon_oid is None:
            notes.append(f"{a.weapons_plugin}: no {a.weapon}; guards unarmed")
    masters = masters_for(face_masters, [CLOTHES_PLUGIN if clothes_ids else None,
                                         os.path.basename(a.weapons_plugin) if weapon_oid is not None else None])
    own = len(masters)
    face_fids = {f: s for _t, _h, s, f in sfplugin.records(face_plugin, [b"NPC_"])}

    sky_bsa = bsa.SkyrimArchives(a.skyrim_data)
    strings = npc_records.skyrim_names(sky_bsa, a.strings_language)
    sky = packages.Index(os.path.join(a.skyrim_data, "Skyrim.esm"))
    recs, rows, crimes = [], [], {}
    prev_faces, prev_ids, prev_crimes = previous_run(a.out)
    picked = assign_faces(guards, prev_faces)
    nxt = [0]
    reserved = set(prev_ids.values()) | set(prev_crimes.values())

    def new_fid():
        while True:
            f = sfplugin.new_form_id(nxt[0], own)
            nxt[0] += 1
            if f & 0xFFFFFF not in reserved:
                return f

    def kept_fid(low):
        return (own << 24) | low if low is not None else new_fid()
    try:
        for g in sorted(guards, key=lambda r: r["edid"].lower()):
            base = int(g["base"], 16)
            face = picked.get(g["edid"])
            fr = face_rows.get((face or "").lower())
            if fr is None:
                notes.append(f"{g['edid']}: face {face} not fitted (face_fit.py --npc {face}); left out")
                continue
            ffid = int(fr["test_npc"]["form_id"], 16)
            fsubs = face_fids.get(ffid)
            if fsubs is None:
                notes.append(f"{g['edid']}: {face}'s face NPC {ffid:08X} not in {FACE_PLUGIN}; left out")
                continue
            crif = crime_faction_of(sky, base)
            crime = None
            if crif:
                if crif not in crimes:
                    csubs = sky.subs(crif)
                    cedid = sky.edid(crif) or f"{crif:08X}"
                    full = next((d for s, d in csubs if s == b"FULL"), None)
                    if full is not None and len(full) == 4:                  # localized: a string id
                        cname = strings.get(struct.unpack_from("<I", full)[0], cedid)
                    else:
                        cname = full.rstrip(b"\0").decode("utf-8", "replace") if full else cedid
                    crva = next((d for s, d in csubs if s == b"CRVA"), b"")
                    cf = kept_fid(prev_crimes.get("S2S_" + cedid))
                    recs.append((b"FACT", ctpl[1], crime_subs(ctpl[2], "S2S_" + cedid, cname, crva, a.bounty), cf))
                    crimes[crif] = {"edid": "S2S_" + cedid, "skyrim": cedid, "name": cname, "form_id": f"{cf:08X}"}
                crime = int(crimes[crif]["form_id"], 16)
            else:
                notes.append(f"{g['edid']}: no Skyrim crime faction")
            _f, named = chain_value(sky, base, ("full_name", "full_name_id"), 0x80)   # "Use Base Data": the name
            name = npc_records.npc_name(named, strings) if named else g["edid"]
            outfit = None
            oe = (g.get("outfit") or {}).get("edid")
            if oe and clothes_ids:
                oid = clothes_ids.get(f"s2s_{oe}".lower())
                if oid is None:
                    notes.append(f"{g['edid']}: outfit S2S_{oe} not in S2SClothes yet (item_convert.py --npc "
                                 f"{g['edid']}); wears its face NPC's")
                else:
                    outfit = (index_of(masters, CLOTHES_PLUGIN) << 24) | oid
            weapon = None if weapon_oid is None else \
                (index_of(masters, os.path.basename(a.weapons_plugin)) << 24) | weapon_oid
            fid = kept_fid(prev_ids.get(g["edid"]))
            edid = "S2SGuard_" + g["edid"]
            factions = [(f, 0) for f in joins] + ([(crime, 0)] if crime is not None else [])
            voice = voices["female" if fr.get("female") else "male"]
            recs.append((b"NPC_", tpl[1], guard_subs(fsubs, tpl[2], edid, name, factions, crime, outfit, weapon, kw,
                                                     voice), fid))
            tex = baked_textures(face_dir, ffid)
            folder = os.path.join(a.out, "textures", "actors", "character", "facecustomization", PLUGIN)
            for kind, data in tex.items():
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, f"{fid & 0xFFFFFF:08x}_{kind}.dds"), "wb") as fh:
                    fh.write(data)
            if not tex:
                notes.append(f"{g['edid']}: no baked face textures for {face}'s face NPC")
            sky_face = sky.find_edid(b"NPC_", face)
            vt = next((struct.unpack_from("<I", d)[0] for s_, d in (sky.subs(sky_face) if sky_face else [])
                       if s_ == b"VTCK" and len(d) == 4), None)
            rows.append({"edid": g["edid"], "female": bool(fr.get("female")), "face": face, "name": name,
                         "skyrim_voice": sky.edid(vt) if vt else None,
                         "voice": next((sfplugin.edid(x[2]) for x in sf_by.values() if x[3] == voice), None)
                         if voice else None,
                         "crime_faction": crimes.get(crif, {}).get("edid"), "outfit": f"S2S_{oe}" if outfit else None,
                         "weapon": a.weapon if weapon else None,
                         "test_npc": {"form_id": f"{fid:08X}", "edid": edid, "template": a.guard_template,
                                      "template_form_id": f"{tpl[3]:08X}", "face_npc": fr["test_npc"]["form_id"],
                                      "baked_face_textures": sorted(tex)}})
    finally:
        sky.close()
    if not rows:
        sys.exit("no guard written: " + "; ".join(notes))
    os.makedirs(a.out, exist_ok=True)
    children = {}
    if a.voice_lines:
        qt = sf_by.get((b"QUST", "dialoguegeneric"))
        if qt is None:
            notes.append("Starfield.esm has no DialogueGeneric quest: no greetings")
        else:
            greetings, children = add_greetings(rows, a.voice_lines, a.out, qt, new_fid, notes)
            recs += greetings
    with open(os.path.join(a.out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build(recs, info, masters=masters, children=children))
    out = {"plugin": PLUGIN, "masters": masters, "bounty": a.bounty, "guard_template": a.guard_template,
           "crime_factions": list(crimes.values()), "npcs": rows, "notes": notes}
    with open(os.path.join(a.out, "guards.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    for r in rows:
        print(f"{r['test_npc']['edid']} {r['test_npc']['form_id']}: face {r['face']}, {r['name']}, "
              f"{r['crime_faction']}, outfit {r['outfit']}, weapon {r['weapon']}")
    for c in crimes.values():
        print(f"{c['edid']} {c['form_id']}: {c['name']} (bounties: {a.bounty})")
    for n in notes:
        print("  note: " + n)
    print(f"-> {os.path.join(a.out, PLUGIN)} (masters {', '.join(masters)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
