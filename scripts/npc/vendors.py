"""Every vendor among a town's NPCs, from Skyrim.esm (2026-12-04, owner: "Can we add all of that for all vendors in
riverwood and whiterun, we'll need to adjust for open and close hours as well"; docs/npc/vendors.md "All vendors").

A vendor is an NPC (--npc, the town's placed people) in a vendor faction (FACT DATA flag 0x4000) at rank >= 0 whose
faction has a merchant chest (VENC) and opening hours (VENV start != end: WhiterunBanneredMareFaction's 0-0 is no
shop; the followers' CurrentFollowerFaction has no chest). Per NPC, the factions it trades for (Adrianne: Warmaiden's
in the shop and at the forge, one chest) and the hours they are open, merged.

The answers are Skyrim's own: OfferServicesTopic (DialogueGeneric), the shared merchant lines, conditioned on the job
factions (JobMerchantFaction + JobInnkeeperFaction / JobBlacksmithFaction ...) and GetOffersServicesNow (function 255:
the vendor's hours and place). The lines kept are those skyrimdialog.verdict passes for the NPC with function 255 left
out (the hours become the trade scene's time condition in PluginSpike) and with DialogueGeneric's quest conditions
(those skyrimdialog can decide: GetIsVoiceType DefaultNPCVoiceTypes; its function 700 is not modelled), and of those the ones with a voice file for
the NPC's voice type when any has one. An NPC with no answer is no vendor (Skyrim offers it no trade line).

Writes --out (PluginSpike's VENDORS: riverwood_doors.ps1 makes it on its own) and, with --voice-out, converts each
vendor's answers with skyrim_voice.py --info into that folder (riverwood_doors.ps1 -VendorVoice).

    python -I scripts\\npc\\vendors.py --skyrim-data "<Skyrim>\\Data" --npc LucanValerius --npc Alvor ... --out vendors.json
        [--voice-out C:\\Modding\\work\\voice_vendors --ffmpeg ffmpeg.exe --starfield "<Starfield>" --wwise --lips]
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

FACT_VENDOR = 0x4000
GET_OFFERS_SERVICES_NOW = 255
TRADE_TOPIC = "OfferServicesTopic"
PLAYER_LINE = "What have you got for trade?"         # the topic's player line in Skyrim
CONTAINER_TEMPLATE = "15D3C3"                         # Vendor_PD_GeneralGoodsContainer01: the invisible stock marker


def parse_faction(subs):
    """{edid, flags, hours (start, end) | None, chest (VENC ref FormID) | None} of a Skyrim FACT."""
    d = {}
    for s, b in subs:
        d.setdefault(s, bytes(b))
    out = {"edid": d.get(b"EDID", b"").rstrip(b"\0").decode("utf-8", "replace"),
           "flags": struct.unpack_from("<I", d[b"DATA"])[0] if len(d.get(b"DATA", b"")) >= 4 else 0,
           "hours": struct.unpack_from("<HH", d[b"VENV"]) if len(d.get(b"VENV", b"")) >= 4 else None,
           "chest": struct.unpack_from("<I", d[b"VENC"])[0] if len(d.get(b"VENC", b"")) >= 4 else None}
    return out


def vendor_factions(npc, factions):
    """The NPC's shops: [(faction fid, faction)] it trades for (vendor flag, rank >= 0, a chest, open some hours)."""
    out = []
    for fid, rank in npc.get("factions", []):
        f = factions.get(fid)
        if (f is None or not f["flags"] & FACT_VENDOR or rank < 0 or not f["chest"]
                or not f["hours"] or f["hours"][0] == f["hours"][1]):
            continue
        out.append((fid, f))
    return out


def open_hours(ranges):
    """One [start, end] for the scene's time condition from the shops' (start, end) hours: their union when they
    overlap or touch (Adrianne: 8-20 and 6-20 -> 6-20); otherwise the first (noted by the caller). start > end runs
    past midnight."""
    rs = [tuple(r) for r in ranges]
    if len(rs) == 1 or any(s > e for s, e in rs):
        return list(rs[0])
    rs.sort()
    s0, e0 = rs[0]
    for s, e in rs[1:]:
        if s > e0:
            return list(rs[0])
        e0 = max(e0, e)
    return [s0, min(e0, 24)]


def answer_lines(npc, voice_edid, topic, world, texts, files, skyrimdialog):
    """The NPC's trade answers: [{text, skyrim_info, voiced}] (see the module doc)."""
    rows = []
    quest = topic.get("quest")
    if quest is not None and not world.running(quest):
        return rows
    # the quest's dialogue conditions (DialogueGeneric: function 700 == 0, not modelled, and GetIsVoiceType
    # DefaultNPCVoiceTypes) with the INFO's: the ones skyrimdialog cannot decide at all ('unknown') left out
    qconds = [c for c in world.quest_conditions.get(quest, [])
              if skyrimdialog.evaluate(c, npc, world)[1] not in ("unknown", "fallback")]
    for info in topic["infos"]:
        if skyrimdialog.speaks(info, npc["form_id"], npc.get("voice")) is None:
            continue
        gated = dict(info, conditions=qconds + [c for c in info.get("conditions", [])
                                                if c.get("function") != GET_OFFERS_SERVICES_NOW])
        start, _why = skyrimdialog.verdict(gated, npc, world, None)
        if start == "drop":
            continue
        for r in info["responses"]:
            text = r["text"] if r["text"] is not None else texts.get(r["text_id"] or -1, "")
            if not text:
                continue
            voiced = (voice_edid.lower(), info["form_id"] & 0xFFFFFF, r["number"]) in files
            rows.append({"text": text, "skyrim_info": f"{info['form_id'] & 0xFFFFFF:08X}", "voiced": voiced})
    if any(r["voiced"] for r in rows):
        rows = [r for r in rows if r["voiced"]]
    return rows


def build(names, npcs, factions, refs, topic, world, texts, files, vtyp, skyrimdialog):
    """(vendors, notes): the VENDORS entries for the NPCs named (in that order), notes on those left out."""
    by_edid = {n["edid"].lower(): n for n in npcs.values()}
    vendors, notes = [], []
    for name in names:
        n = by_edid.get(name.lower())
        if n is None:
            notes.append(f"{name}: not in Skyrim.esm")
            continue
        shops = vendor_factions(n, factions)
        if not shops:
            continue
        voice = vtyp.get(n.get("voice") or -1, "")
        lines = answer_lines(n, voice, topic, world, texts, files, skyrimdialog)
        if not lines:
            notes.append(f"{n['edid']}: in {', '.join(f['edid'] for _x, f in shops)} but no trade answer passes "
                         "(no job faction): no trade line, as in Skyrim")
            continue
        hours = open_hours([f["hours"] for _x, f in shops])
        if len(shops) > 1 and any(list(f["hours"]) != hours for _x, f in shops) and \
                not all(hours[0] <= f["hours"][0] and f["hours"][1] <= hours[1] for _x, f in shops):
            notes.append(f"{n['edid']}: shops' hours {[list(f['hours']) for _x, f in shops]} not one span; {hours} used")
        vendors.append({
            "npc": n["edid"],
            "factions": [{"faction": f["edid"], "chest": f"{f['chest'] & 0xFFFFFF:06X}:Skyrim.esm",
                          "chest_edid": refs.get(f["chest"], ""), "hours": list(f["hours"])} for _x, f in shops],
            "hours": hours,
            "container_template": CONTAINER_TEMPLATE,
            "player_line": PLAYER_LINE,
            "response_lines": [{"text": r["text"], "skyrim_info": r["skyrim_info"]} for r in lines],
            "skyrim_voice_type": voice,
        })
    return vendors, notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--npc", action="append", required=True, help="Skyrim NPC EditorID (repeatable; commas split)")
    ap.add_argument("--out", required=True, help="the vendors JSON to write")
    ap.add_argument("--voice-out", help="skyrim_voice.py --out folder for the answers' audio (none: silent answers)")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--starfield")
    ap.add_argument("--wwise", nargs="?", const="")
    ap.add_argument("--lips", action="store_true")
    a = ap.parse_args(argv)
    from fo4sf import bsa, packages, sfplugin, skyrimdialog, skyrimnpc
    names = [x.strip() for n in a.npc for x in n.split(",") if x.strip()]
    esm = os.path.join(a.skyrim_data, "Skyrim.esm")
    npcs = {fid: skyrimnpc.parse_npc(s, fid) for _t, _h, s, fid in sfplugin.records(esm, [b"NPC_"])}
    vtyp = {fid: sfplugin.edid(s) for _t, _h, s, fid in sfplugin.records(esm, [b"VTYP"])}
    factions = {fid: parse_faction(s) for _t, _h, s, fid in sfplugin.records(esm, [b"FACT"])}
    world = skyrimdialog.world_from(esm, npcs)
    topic = next(t for t in skyrimdialog.topics(esm) if t["edid"] == TRADE_TOPIC)
    sky = bsa.SkyrimArchives(a.skyrim_data)
    texts = skyrimdialog.response_texts(sky)
    files = skyrimdialog.voice_index([n for arc in sky.archives for n in arc.names if n.startswith("sound\\voice\\")])
    ix = packages.Index(esm)
    try:
        chests = {f["chest"] for f in factions.values() if f["chest"]}
        refs = {c: (ix.name_of(c).get("base") or {}).get("edid") or "" for c in chests}
    finally:
        ix.close()
    vendors, notes = build(names, npcs, factions, refs, topic, world, texts, files, vtyp, skyrimdialog)
    out = {"_note": "scripts/npc/vendors.py (docs/npc/vendors.md 'All vendors'): the town's vendors from Skyrim.esm",
           "vendors": vendors, "notes": notes}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    for v in vendors:
        print(f"vendor {v['npc']} ({v['skyrim_voice_type']}): {', '.join(f['faction'] for f in v['factions'])}, "
              f"open {v['hours'][0]}-{v['hours'][1]}, {len(v['response_lines'])} answers")
    for n in notes:
        print("  " + n)
    print(f"{len(vendors)} vendors -> {a.out}")
    if a.voice_out:
        import skyrim_voice
        # one run for all (Skyrim.esm and the archives read once), each vendor's own answers (NPC:INFO)
        args = ["--skyrim-data", a.skyrim_data, "--out", a.voice_out]
        for v in vendors:
            args += ["--npc", v["npc"]]
            for r in v["response_lines"]:
                args += ["--info", f"{v['npc']}:{r['skyrim_info']}"]
        if vendors:
            if a.ffmpeg:
                args += ["--ffmpeg", a.ffmpeg]
            if a.starfield:
                args += ["--starfield", a.starfield]
            if a.wwise is not None:
                args += ["--wwise"] + ([a.wwise] if a.wwise else [])
            if a.lips:
                args += ["--lips"]
            skyrim_voice.main(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
