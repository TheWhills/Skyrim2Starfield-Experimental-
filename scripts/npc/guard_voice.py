"""Skyrim's guard greetings for the converted guards (stage 3 of docs/npc/guards.md; 2026-12-07, owner's second guard
run: "none of them have voicelines").

Skyrim's guards greet from quest DialogueGuardsGeneral (and the town's own quest, DialogueWhiterun), lines chosen by
GetInFaction GuardDialogueFaction rather than by voice type, recorded in every guard voice (MaleGuard,
MaleNordCommander ...; verified, Skyrim.esm and Skyrim - Voices_en0.bsa: "I used to be an adventurer like you. Then I
took an arrow in the knee..." is INFO 00020954, condition GetInFaction GuardDialogueFaction == 1 only). So
skyrim_voice.py's own pick (lines by GetIsID / GetIsVoiceType) finds none for them.

This step picks, per Skyrim voice type, the greeting (HELO) lines of --quest that a guard (--speaker: a placed guard
base, its template's factions added) would say at the start of a new game (skyrimdialog.verdict, as the townsfolk's
greetings), standing in --location:
  - GetInCurrentLoc: true for the location and its parents (WhiterunLocation, WhiterunHoldLocation, Tamriel), false
    elsewhere (Dawnstar's nightmares, Windhelm's "Suicide": out); one of its children (Dragonsreach) stays undecided;
  - GetInCell: any cell outside the town (EditorID not starting with --cell-prefix, default the location's town name)
    false; a town cell stays undecided;
  - undecided conditions: only GetRandomPercent is kept (a line said now and then is still right); time of day,
    weather, a place inside the town ... are left out until they are written as Starfield conditions
    (voice-pipeline.md), so no guard says "Bit late to be wandering around" at noon, or a Dragonsreach line at the gate;
  - the line must have audio in that voice (Skyrim - Voices_en0.bsa).
2026-12-07 (owner: guards outside the city, "by that exterior gate, riverwood, etc."): with --guards-from
town_npcs.json, the pick is made for every guard there (its own factions and its template's): Skyrim's town tips
("Need a blade? You should talk to Adrianne") need GuardFactionWhiterun, which the farms' and watchtowers' guards have and
Riverwood's and Rorikstead's do not (verified, Skyrim.esm); guard_lines.json "by_guard" {guard: [INFO]}, and
guard_convert gives each line to the guards that say it. The lines converted are all of them.
Then skyrim_voice.py --info converts exactly those lines for one NPC of each voice (--voice VOICE=NPC), with --ffmpeg
/ --wwise / --lips passed through. guard_convert.py --voice-lines <--out> writes them into S2SGuards.esm.

    python -I scripts\\npc\\guard_voice.py --skyrim-data "<Skyrim>\\Data" --out C:\\Modding\\work\\voice_guards
        [--ffmpeg ffmpeg.exe --starfield "<Starfield>" --wwise --lips]

Writes --out\\guard_lines.json (per voice: the INFOs picked, the ones left out and why) and skyrim_voice.py's
lines.json / lines\\<voice type>\\<INFO>_<n>.wem beside it.
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

from fo4sf import bsa, sfplugin, skyrimdialog, skyrimnpc  # noqa: E402

QUESTS = ("DialogueGuardsGeneral", "DialogueWhiterun", "DialogueGuardsHBlocker")
# one NPC of each guard voice (Whiterun's LCharGuardImperial faces, docs/npc/guards.md)
VOICES = ("MaleGuard=EncGuardImperialM05MaleGuard", "MaleNordCommander=EncGuardImperialM01MaleNordCommander")
SPEAKER = "GuardWhiterunImperialPatrolDay1"
LOCATION = "WhiterunLocation"
KEEP_UNDECIDED = {"GetRandomPercent"}


def location_rule(parents, home):
    """f(location) -> True (home or one of its parents), None (a child of home: where in town, left to chance),
    False (elsewhere). parents: {LCTN FormID: parent FormID}."""
    up, cur = set(), home
    while cur and cur not in up:
        up.add(cur)
        cur = parents.get(cur)

    def rule(loc):
        if loc in up:
            return True
        cur, seen = loc, set()
        while cur and cur not in seen:
            if cur == home:
                return None
            seen.add(cur)
            cur = parents.get(cur)
        return False
    return rule


def place_rule(parents, home, cell_edid, cell_prefix):
    """World.place for a speaker in `home` (skyrimdialog.evaluate): GetInCurrentLoc by location_rule, GetInCell by the
    cell's EditorID (the town's cells left to chance, others false)."""
    loc = location_rule(parents, home)

    def place(f, p1):
        if f == skyrimdialog.F["GetInCurrentLoc"]:
            return loc(p1)
        if f == skyrimdialog.F["GetInCell"]:
            e = (cell_edid(p1) or "").lower()
            return None if e.startswith(cell_prefix.lower()) else False
        return None
    return place


def undecided(why):
    """The function names verdict left open ('GetCurrentTime ambient' -> GetCurrentTime)."""
    return {w.split(" ")[0].split("(")[0] for w in why if w.endswith((" ambient", " player_sex", " player"))}


def pick(topics, texts, files, speaker, voice_edid, world, quests, quest_names):
    """([{info, topic, quest, text, start, why}], {reason: count}) of the greetings `speaker` (an NPC row, its voice
    set) says in `world`."""
    out, skipped = [], {}

    def skip(reason):
        skipped[reason] = skipped.get(reason, 0) + 1
    for t in topics:
        q = quest_names.get(t.get("quest"))
        if t["subtype_code"] != "HELO" or q not in quests:
            continue
        for info in t["infos"]:
            if skyrimdialog.speaks(info, speaker["form_id"], speaker.get("voice")) is None:
                continue
            start, why = skyrimdialog.verdict(info, speaker, world, t.get("quest"), {"ambient", "player_sex"})
            if start == "drop":
                skip("not at the start of a game: " + (why[0].split("(")[0] if why else "?"))
                continue
            left = undecided(why) - KEEP_UNDECIDED
            if left:
                skip("needs a Starfield condition: " + ", ".join(sorted(left)))
                continue
            rs = info["responses"]
            if not rs or any((voice_edid.lower(), info["form_id"] & 0xFFFFFF, r["number"]) not in files for r in rs):
                skip(f"no audio in {voice_edid}")
                continue
            text = " ".join((r["text"] if r["text"] is not None else texts.get(r["text_id"] or -1, "")) for r in rs)
            out.append({"info": f"{info['form_id'] & 0xFFFFFF:08X}", "topic": t["edid"], "quest": q, "text": text,
                        "start": start, "why": why})
    return out, skipped


def npc_with_voice(npcs, vfid):
    """EditorID of a Skyrim NPC with this voice type, a guard face (EncGuard...) first: skyrim_voice.py converts a line
    in the voice of the NPC it is given (2026-12-08, the other cities' guards: FemaleNord, MaleCommander, MaleSoldier,
    MaleCommoner besides Whiterun's two)."""
    found = sorted((n["edid"] for n in npcs.values() if n.get("voice") == vfid and n.get("edid")),
                   key=lambda e: (not e.lower().startswith("encguard"), e.lower()))
    return found[0] if found else None


def guard_speaker(npcs, by_edid, edid):
    """The placed guard base as a speaker, with the factions it really has: its template's (down the chain) while it
    uses the template's factions (Use Factions, skyrimnpc.TEMPLATE_FACTIONS), else its own (verified, Skyrim.esm:
    GuardWhiterunImperialPatrolDay1 takes GuardWhiterunImperialTemplate's, with GuardFactionWhiterun;
    GuardRiverwoodImperial01 keeps its own, without it, so no Whiterun shop tips in Riverwood)."""
    n = dict(by_edid[edid.lower()])
    cur, seen = n, set()
    while (cur.get("template") and cur.get("template_flags", 0) & skyrimnpc.TEMPLATE_FACTIONS
           and cur["template"] in npcs and cur["template"] not in seen):
        seen.add(cur["template"])
        cur = npcs[cur["template"]]
    n["factions"] = list(cur["factions"])
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--out", required=True, help="a folder outside the repository")
    ap.add_argument("--voice", action="append", default=[],  # VOICE=NPC, or VOICE alone (an NPC with it is found)
                    help=f"VOICE=NPC: a Skyrim voice type and one NPC that has it (default {', '.join(VOICES)})")
    ap.add_argument("--speaker", default=SPEAKER, help="a placed guard base (its factions decide the lines)")
    ap.add_argument("--guards-from", default="", help="town_npcs.py's town_npcs.json: the pick for each of its guards "
                                                      "(status 'guard') too")
    ap.add_argument("--location", default=LOCATION)
    ap.add_argument("--cell-prefix", default="", help="the town's cells' EditorID prefix (default: --location's "
                                                      "name without 'Location')")
    ap.add_argument("--quest", action="append", default=[], help=f"dialogue quests (default {', '.join(QUESTS)})")
    ap.add_argument("--select-only", action="store_true", help="write guard_lines.json, convert nothing")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--starfield")
    ap.add_argument("--wwise", nargs="?", const="default")
    ap.add_argument("--lips", action="store_true")
    a = ap.parse_args(argv)
    esm = os.path.join(a.skyrim_data, "Skyrim.esm")
    quests = set(a.quest or QUESTS)
    names = {}
    parents, npc_subs = {}, []
    for t, _h, s, fid in sfplugin.records(esm, [b"QUST", b"LCTN", b"VTYP", b"CELL"]):
        names[fid] = sfplugin.edid(s)
        if t == b"LCTN":
            p = next((bytes(d) for sig, d in s if sig == b"PNAM" and len(d) >= 4), None)
            if p:
                parents[fid] = struct.unpack_from("<I", p)[0]
    by_name = {}
    for fid, e in names.items():
        by_name.setdefault((e or "").lower(), fid)
    home = by_name.get(a.location.lower())
    if home is None:
        sys.exit(f"no location {a.location} in Skyrim.esm")
    npcs = {fid: skyrimnpc.parse_npc(s, fid) for _t, _h, s, fid in sfplugin.records(esm, [b"NPC_"])}
    by_edid = {n["edid"].lower(): n for n in npcs.values()}
    if a.speaker.lower() not in by_edid:
        sys.exit(f"no NPC {a.speaker} in Skyrim.esm")
    world = skyrimdialog.world_from(esm, npcs)
    prefix = a.cell_prefix or a.location.replace("Location", "")
    world.place = place_rule(parents, home, names.get, prefix)
    arc = bsa.SkyrimArchives(a.skyrim_data)
    texts = skyrimdialog.response_texts(arc)
    files = skyrimdialog.voice_index([n for x in arc.archives for n in x.names if n.startswith("sound\\voice\\")])
    topics = skyrimdialog.topics(esm)
    base = guard_speaker(npcs, by_edid, a.speaker)
    guards = []
    if a.guards_from:
        with open(a.guards_from, encoding="utf-8") as fh:
            guards = [r["edid"] for r in json.load(fh).get("npcs", []) if r.get("status") == "guard"
                      and r["edid"].lower() in by_edid]
    report = {"speaker": a.speaker, "location": a.location, "quests": sorted(quests), "voices": {}}
    conv = []
    for v in a.voice or VOICES:
        vt, _sep, who = v.partition("=")
        vfid = by_name.get(vt.lower())
        if vfid is not None and not who:
            who = npc_with_voice(npcs, vfid) or ""
        if vfid is None or who.lower() not in by_edid:
            sys.exit(f"--voice {v}: no voice type {vt} or NPC {who} in Skyrim.esm")
        sp = dict(base, voice=vfid)
        lines, skipped = pick(topics, texts, files, sp, vt, world, quests, names)
        report["voices"][vt] = {"npc": who, "lines": lines, "skipped": skipped}
        print(f"{vt}: {len(lines)} greetings ({sum(skipped.values())} left out)")
        for k, n in sorted(skipped.items(), key=lambda kv: -kv[1]):
            print(f"    {n:4} {k}")
        infos = [ln["info"] for ln in lines]
        if guards:
            by_guard = {}
            for g in guards:
                gl, _gs = pick(topics, texts, files, dict(guard_speaker(npcs, by_edid, g), voice=vfid), vt, world,
                               quests, names)
                by_guard[g] = [ln["info"] for ln in gl]
                for ln in gl:
                    if ln["info"] not in infos:
                        infos.append(ln["info"])
                        lines.append(ln)
            report["voices"][vt]["by_guard"] = by_guard
            fewer = {g: len(v) for g, v in by_guard.items() if len(v) != len(infos)}
            print(f"    per guard ({len(guards)}): all {len(infos)} lines, except {fewer or 'none'}")
        conv += ["--npc", who] + [x for i in infos for x in ("--info", f"{who}:{i}")]
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "guard_lines.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    if a.select_only:
        return 0
    import skyrim_voice
    args = ["--skyrim-data", a.skyrim_data, "--out", a.out] + conv
    if a.ffmpeg:
        args += ["--ffmpeg", a.ffmpeg]
    if a.starfield:
        args += ["--starfield", a.starfield]
    if a.wwise:
        args += ["--wwise"] + ([] if a.wwise == "default" else [a.wwise])
    if a.lips:
        args += ["--lips"]
    return skyrim_voice.main(args)


if __name__ == "__main__":
    sys.exit(main())
