"""NPCs' small talk from Skyrim.esm: the player's generic questions and the NPC's answers (2026-12-04, owner: "add the
actual dialogue menu to NPCs, nothing tied to quests but generic ones"; then "Yes, one NPC first"; docs/npc/
small-talk.md).

A topic is a top-level dialogue branch (DLBR DNAM flag 0x1) whose starting topic (DLBR SNAM) has an answer the NPC says
(skyrimdialog.speaks: its own GetIsID line, or its voice type's) that would play at the start of a new game
(skyrimdialog.verdict 'keep': the topic's quest runs from the start, every condition decided and passing). Only plain
questions for now:
  - in a town's dialogue quest (--quests, default DialogueWhiterun / DialogueRiverwood_Revised), not a story quest
    (C00, MS13, DA01Intro ...: they start quests);
  - the answer leads to no further choice (INFO TCLT): follow-up questions are a step of their own;
  - the player's line has text (some topics are spoken by the NPC alone);
  - the answer reads no quest script's variable (GetVMQuestVariable: Farengar's "Are you the only wizard in
    Whiterun?" leads into a delivery job; such state needs the quest's script, as the schedules' "needs its script").
--topic keeps only the topics named (DIAL EditorID; the one-NPC test).

Each answer is the INFO's responses in their number order (Adrianne's "What can you tell me about Whiterun?": four
lines); each line's voice file is Skyrim's <voice type>\\<INFO>_<n>, converted with skyrim_voice.py --info NPC:HEX
into --voice-out, as the vendors' answers.

Writes --out (PluginSpike's TALK):
  {"talk": [{npc, skyrim_voice_type, topics: [{skyrim_topic, player_line, answers: [{skyrim_info, lines:
     [{number, text, voiced}]}]}]}], "notes": [...]}

    python -I scripts\\npc\\small_talk.py --skyrim-data "<Skyrim>\\Data" --npc AdrianneAvenicci
        --topic DialogueWhiterunAdrianneTopicsBranch1Topic --out talk.json [--voice-out ... --ffmpeg ... --wwise --lips]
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

TOWN_QUESTS = ("DialogueWhiterun", "DialogueRiverwood_Revised")
TOP_LEVEL = 0x1


def parse_branch(subs):
    """{edid, flags, start (DIAL), quest} of a Skyrim DLBR."""
    d = {}
    for s, b in subs:
        d.setdefault(s, bytes(b))
    u = lambda k: struct.unpack_from("<I", d[k])[0] if len(d.get(k, b"")) >= 4 else None  # noqa: E731
    return {"edid": d.get(b"EDID", b"").rstrip(b"\0").decode("utf-8", "replace"), "flags": u(b"DNAM") or 0,
            "start": u(b"SNAM"), "quest": u(b"QNAM")}


def topics_for(npc, voice_edid, branches, topics, quests_ok, choices, world, texts, strings, files, skyrimdialog,
               only=None):
    """(topics, notes): the NPC's plain questions (see the module doc). choices: {INFO fid: [TCLT topic fids]}."""
    out, notes = [], []
    for b in branches:
        if not b["flags"] & TOP_LEVEL or b["start"] not in topics:
            continue
        t = topics[b["start"]]
        if only and t["edid"] not in only:
            continue
        quest = t.get("quest") or b.get("quest")
        answers = []
        for info in t["infos"]:
            if skyrimdialog.speaks(info, npc["form_id"], npc.get("voice")) not in ("own", "voice"):
                continue
            start, why = skyrimdialog.verdict(info, npc, world, quest)
            if start != "keep":
                continue
            if quest not in quests_ok:
                notes.append(f"{npc['edid']}: {t['edid']} left out: quest {quest:08X} is not a town dialogue quest")
                continue
            if any(c["function"] == skyrimdialog.F["GetVMQuestVariable"] for c in info["conditions"]):
                notes.append(f"{npc['edid']}: {t['edid']} left out: its answer reads a quest script's variable")
                continue
            if choices.get(info["form_id"]):
                notes.append(f"{npc['edid']}: {t['edid']} left out: its answer leads to further choices")
                continue
            lines = []
            for r in sorted(info["responses"], key=lambda r: r["number"]):
                text = r["text"] if r["text"] is not None else texts.get(r["text_id"] or -1, "")
                voiced = (voice_edid.lower(), info["form_id"] & 0xFFFFFF, r["number"]) in files
                lines.append({"number": r["number"], "text": text, "voiced": voiced})
            if lines and all(ln["text"] for ln in lines):
                answers.append({"skyrim_info": f"{info['form_id'] & 0xFFFFFF:08X}", "lines": lines})
        if not answers:
            continue
        prompt = t["text"] if t["text"] is not None else strings.get(t["text_id"] or -1, "")
        if not prompt:
            notes.append(f"{npc['edid']}: {t['edid']} left out: no player line")
            continue
        out.append({"skyrim_topic": t["edid"], "player_line": prompt, "answers": answers})
    return out, notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--npc", action="append", required=True, help="Skyrim NPC EditorID (repeatable; commas split)")
    ap.add_argument("--topic", action="append", default=[], help="only these topics (DIAL EditorID; repeatable)")
    ap.add_argument("--quests", default=",".join(TOWN_QUESTS), help="the town dialogue quests (EditorIDs, commas)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice-out")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--starfield")
    ap.add_argument("--wwise", nargs="?", const="")
    ap.add_argument("--lips", action="store_true")
    a = ap.parse_args(argv)
    from fo4sf import bsa, sfplugin, skyrimdialog, skyrimnpc
    esm = os.path.join(a.skyrim_data, "Skyrim.esm")
    names = [x.strip() for n in a.npc for x in n.split(",") if x.strip()]
    npcs = {fid: skyrimnpc.parse_npc(s, fid) for _t, _h, s, fid in sfplugin.records(esm, [b"NPC_"])}
    vtyp = {fid: sfplugin.edid(s) for _t, _h, s, fid in sfplugin.records(esm, [b"VTYP"])}
    qid = {sfplugin.edid(s): fid for _t, _h, s, fid in sfplugin.records(esm, [b"QUST"])}
    quests_ok = {qid[q] for q in a.quests.split(",") if q in qid}
    branches = [parse_branch(s) for _t, _h, s, _fid in sfplugin.records(esm, [b"DLBR"])]
    choices = {}
    for _t, _h, s, fid in sfplugin.records(esm, [b"INFO"]):
        tc = [struct.unpack_from("<I", bytes(d))[0] for sig, d in s if sig == b"TCLT" and len(d) >= 4]
        if tc:
            choices[fid] = tc
    world = skyrimdialog.world_from(esm, npcs)
    topics = {t["form_id"]: t for t in skyrimdialog.topics(esm)}
    sky = bsa.SkyrimArchives(a.skyrim_data)
    texts = skyrimdialog.response_texts(sky)
    strings = {}
    for arc in sky.archives:
        for n in arc.names:
            if n.endswith("skyrim_english.strings"):
                strings = skyrimdialog.read_lstrings(sky._read(n), False)
    files = skyrimdialog.voice_index([n for arc in sky.archives for n in arc.names if n.startswith("sound\\voice\\")])
    by_edid = {n["edid"].lower(): n for n in npcs.values()}
    talk, notes = [], []
    for name in names:
        n = by_edid.get(name.lower())
        if n is None:
            notes.append(f"{name}: not in Skyrim.esm")
            continue
        voice = vtyp.get(n.get("voice") or -1, "")
        tl, nn = topics_for(n, voice, branches, topics, quests_ok, choices, world, texts, strings, files,
                            skyrimdialog, set(a.topic) or None)
        notes += nn
        if tl:
            talk.append({"npc": n["edid"], "skyrim_voice_type": voice, "topics": tl})
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump({"_note": "scripts/npc/small_talk.py (docs/npc/small-talk.md)", "talk": talk, "notes": notes},
                  fh, indent=1)
    for t in talk:
        print(f"talk {t['npc']} ({t['skyrim_voice_type']}): " +
              "; ".join(f"\"{x['player_line']}\" ({sum(len(an['lines']) for an in x['answers'])} lines)"
                        for x in t["topics"]))
    for n in notes:
        print("  " + n)
    print(f"{sum(len(t['topics']) for t in talk)} topics for {len(talk)} NPCs -> {a.out}")
    if a.voice_out and talk:
        import skyrim_voice
        args = ["--skyrim-data", a.skyrim_data, "--out", a.voice_out]
        for t in talk:
            args += ["--npc", t["npc"]]
            for x in t["topics"]:
                for an in x["answers"]:
                    args += ["--info", f"{t['npc']}:{an['skyrim_info']}"]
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
