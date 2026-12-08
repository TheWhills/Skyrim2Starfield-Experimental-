"""Move a built town's voiced answers to the voice type their speaker has now, without rebuilding the town.

2026-12-08 (owner: "i also am not hearing shopkeeper dialogue when i talk to them in the other cities, i hear their
generic lines"): a town build (PluginSpike) copies each vendor's trade answers and each small-talk answer into
sound\\voice\\<plugin>\\<the speaker's voice type>\\<id>.wem (+ .ffxanim), packed into "<plugin> - Voices_en.ba2" -
the voice type the NPC had at build time. The four cities were built before their people had their own voice types
(S2S_<Skyrim voice>_<NPC>, face_fit --voice-lines); refresh_town_npcs.py then gave the towns' NPC records the new
ones, and the game looks for an answer's audio under its speaker's current voice type: verified 2026-12-08, the
installed archives held SkyrimSolitude.esm 88 files all under genericmaleeventoned, Windhelm 96 (genericmale07,
genericmaleeventoned), Riften 136 (also ucsecuritymale01), Markarth 104; Whiterun's and Riverwood's (built after the
voice step) under s2s_<voice>_<npc>.

Each answer's file is named by its INFO's id (TRDA's second u32, verified: S2S_Vendor_Bersi_Trade's INFO 080052EF ->
0x52EF). Its speaker is in the topic's EditorID (S2S_Vendor_<NPC>_..., S2S_Talk_<NPC>_...: the NPC's Skyrim EditorID,
whose record in the town is S2SFace_<NPC>); the speaker's voice type is that record's VTCK, resolved through the town's
masters (S2SFaceTest.esm's own S2S_ voice types, Starfield.esm's generic ones). Files whose folder is already right,
and files with no known speaker, stay as they are. When something moves, the archive is rebuilt with Archive2 as
deploy_starfield.py does (General, uncompressed) and replaces the installed one; the install manifest
(<stem>.deploy.json) takes the new archive's size / sha256, so uninstalling it later still removes it.

    python -I scripts\\npc\\refresh_town_voices.py --face "<mods>\\S2S Face Test\\S2SFaceTest.esm" --mods <mods>
        --starfield <Starfield> <Data\\town.esm> ... [--check]   (report only)
"""
import argparse
import glob
import os
import shutil
import struct
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, HERE)

from fo4sf import fo4land, sfplugin  # noqa: E402
from fo4sf.ba2 import Ba2  # noqa: E402
import refresh_town_npcs as R  # noqa: E402

SPEAKER_PREFIXES = ("S2S_Vendor_", "S2S_Talk_")
FACE_PREFIX = "S2SFace_"


def speaker_of(topic_edid: str, names) -> str:
    """The NPC (Skyrim EditorID) whose topic this is: the longest name n with the topic starting S2S_Vendor_<n>_ or
    S2S_Talk_<n>_; '' for another topic."""
    best = ""
    for pre in SPEAKER_PREFIXES:
        if topic_edid.startswith(pre):
            rest = topic_edid[len(pre):]
            for n in names:
                if len(n) > len(best) and rest.startswith(n + "_"):
                    best = n
    return best


def read_town(path):
    """({wem id: speaker}, {speaker: VTCK FormID as in the town}): the town's voiced INFOs (TRDA's second u32) by
    their topic's speaker, and its face NPCs' voice types."""
    with fo4land.Plugin(path) as p:
        buf = p.buf
        recs = []
        stack = [(0, len(buf), None)]
        while stack:
            s, e, label = stack.pop()
            for it in fo4land.iter_items(buf, s, e):
                if it[0] == "GRUP":
                    stack.append((it[1] + 24, it[2], bytes(it[3])))
                elif it[0] in (b"DIAL", b"INFO", b"NPC_"):
                    subs = [(t, bytes(d)) for t, d in fo4land.iter_subrecords(fo4land.record_data(buf, it[1]))]
                    recs.append((it[0], it[3], subs, label))
    voice = {}
    for t, _fid, subs, _label in recs:
        e = sfplugin.edid(subs)
        if t == b"NPC_" and e.startswith(FACE_PREFIX):
            v = [d for s, d in subs if s == b"VTCK"]
            if v and len(v[0]) >= 4:
                voice[e[len(FACE_PREFIX):]] = struct.unpack_from("<I", v[0])[0]
    topics = {fid & 0xFFFFFF: sfplugin.edid(subs) for t, fid, subs, _l in recs if t == b"DIAL"}
    said = {}
    for t, _fid, subs, label in recs:
        if t != b"INFO" or label is None:
            continue
        who = speaker_of(topics.get(struct.unpack_from("<I", label)[0] & 0xFFFFFF, ""), voice)
        for s, d in subs:
            if s == b"TRDA" and len(d) >= 8 and who:
                wem = struct.unpack_from("<I", d, 4)[0]
                if wem:
                    said[wem] = who
    return said, voice


def voice_type_names(path):
    """{object id: EditorID} of a plugin's own VTYP records."""
    own = len(R.masters(path))
    return {fid & 0xFFFFFF: sfplugin.edid(subs) for _t, _h, subs, fid in sfplugin.records(path, [b"VTYP"])
            if fid >> 24 == own}


def find_master(name, data_dir, face, mods):
    if face and os.path.basename(face).lower() == name.lower():
        return face
    for c in [os.path.join(data_dir, name)] + (glob.glob(os.path.join(mods, "*", name)) if mods else []):
        if os.path.isfile(c):
            return c
    return None


def plan(entries, said, folder_of, plugin):
    """[(old name, new name)] for the archive's files under sound/voice/<plugin>/ whose id's speaker now has another
    voice type folder (folder_of: speaker -> folder name, lower case)."""
    moves = []
    root = f"sound/voice/{plugin.lower()}/"
    for name in entries:
        n = name.replace("\\", "/")
        if not n.lower().startswith(root):
            continue
        folder, _sep, file = n[len(root):].partition("/")
        stem = os.path.splitext(file)[0]
        try:
            wem = int(stem, 16)
        except ValueError:
            continue
        want = folder_of.get(said.get(wem, ""))
        if want and want != folder.lower():
            moves.append((name, f"{root}{want}/{file.lower()}"))
    return moves


def refresh(town, face, mods, starfield, write=True, vt_cache=None):
    """{"plugin", "files", "moves": [(old, new)], "unknown": [speakers whose voice type is not found], "written"}."""
    plugin = os.path.basename(town)
    stem = os.path.splitext(plugin)[0]
    data_dir = os.path.dirname(os.path.abspath(town))
    arch = os.path.join(data_dir, f"{stem} - Voices_en.ba2")
    rep = {"plugin": plugin, "files": 0, "moves": [], "unknown": [], "written": False}
    if not os.path.isfile(arch):
        rep["note"] = "no voices archive"
        return rep
    said, voice = read_town(town)
    ms = R.masters(town)
    vt_cache = {} if vt_cache is None else vt_cache
    folder_of = {}
    for who in set(said.values()):
        v = voice.get(who)
        name = ms[v >> 24] if v is not None and (v >> 24) < len(ms) else None
        if name and name not in vt_cache:
            mp = find_master(name, data_dir, face, mods)
            vt_cache[name] = voice_type_names(mp) if mp else {}
        e = vt_cache.get(name, {}).get(v & 0xFFFFFF) if name else None
        if e:
            folder_of[who] = e.lower()
        else:
            rep["unknown"].append(who)
    ba = Ba2(arch)
    names = [e.name for e in ba.entries]
    rep["files"] = len(names)
    rep["moves"] = plan(names, said, folder_of, plugin)
    if not (write and rep["moves"]):
        return rep
    to = dict(rep["moves"])
    with tempfile.TemporaryDirectory(prefix=".s2s-voices-", dir=data_dir) as tmp:
        for n in names:
            dst = os.path.join(tmp, *to.get(n, n).replace("\\", "/").split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as fh:
                fh.write(ba.read(n))
        del ba
        import deploy_starfield
        deploy_starfield.build_archive(types.SimpleNamespace(starfield=starfield, staging=tmp), arch, ["sound"],
                                       "General", "None")
    rep["written"] = True
    rep["restamped"] = R.restamp(arch)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--face", required=True, help="S2SFaceTest.esm (the speakers' S2S_ voice types)")
    ap.add_argument("--mods", default="", help="MO2's mods folder: the towns' other masters (<mods>\\*\\<name>)")
    ap.add_argument("--starfield", required=True, help="the Starfield folder (Tools\\Archive2\\Archive2.exe)")
    ap.add_argument("town", nargs="+", help="installed town plugins (Data\\FO4Port.esm, Data\\Skyrim<Town>.esm)")
    ap.add_argument("--check", action="store_true", help="report only; write nothing")
    a = ap.parse_args(argv)
    cache = {}
    for t in a.town:
        if not os.path.isfile(t):
            print(f"{t}: not there, skipped")
            continue
        r = refresh(t, a.face, a.mods, a.starfield, write=not a.check, vt_cache=cache)
        if r.get("note"):
            print(f"{r['plugin']}: {r['note']}")
            continue
        moved = {new.split("/")[3] for _o, new in r["moves"]}
        what = ("moved" if r["written"] else "to move") if r["moves"] else ""
        print(f"{r['plugin']}: {r['files']} voice files, " + (f"{len(r['moves'])} {what} (into {', '.join(sorted(moved)[:6])}"
              f"{' ...' if len(moved) > 6 else ''})" if r["moves"] else "all under their speakers' voice types")
              + (f"; speakers with no known voice type: {', '.join(sorted(r['unknown']))}" if r["unknown"] else "")
              + ("; install manifest updated" if r.get("restamped") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
