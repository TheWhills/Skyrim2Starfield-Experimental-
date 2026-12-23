"""Skyrim quests -> SkyrimQuests.esm, with their scripts and voices (2026-12-14, docs/quests/README.md).

    python scripts\\quests\\convert_quest.py --skyrim-data "<Skyrim>\\Data" --starfield "<Starfield>" --face <S2SFaceTest.esm>
        --town "<Data>\\FO4Port.esm|<build>\\convert" --quest FreeformRiverwood01 --work <work folder> --out <mod folder>
        [--ffmpeg ffmpeg.exe --wwise WwiseConsole.exe --lips]

1. reads the quests and finds the people and things they need in the plugins already built (--town, repeatable: the
   INSTALLED plugin | its build folder with source_map.json; --face: the plugin with the people's faces and voice types);
2. converts and compiles the scripts they attach (build_scripts.py);
3. converts the voiced lines (skyrim_voice.py; lines already converted are reused);
4. writes the plugin, plays it offline (fo4sf.questwalk) and writes <work>\\report.json.
--out gets SkyrimQuests.esm, Scripts\\Skyrim\\ and sound\\voice\\. Nothing goes there when a quest is not playable
(--force: anyway).
"""
import argparse
import json
import os
import re
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

import build_scripts  # noqa: E402
from fo4sf import bsa, fo4land, papyrus, questconv, questobjects, questwalk, sfplugin, skyrimdialog  # noqa: E402

PLUGIN = "SkyrimQuests.esm"
PERSISTENT = 0x400


def scan(path, types):
    """(masters, {local FormID: (type, flags, {sig: first data})}) of a plugin's own records of those types."""
    with fo4land.Plugin(path) as p:
        b, n = p.buf, struct.unpack_from("<I", p.buf, 4)[0]
        masters = [fo4land.zstring(d) for s, d in fo4land.iter_subrecords(b[24:24 + n]) if s == b"MAST"]
        out, todo = {}, [(p.body, len(b))]
        while todo:
            for it in fo4land.iter_items(b, *todo.pop()):
                if it[0] == "GRUP":
                    todo.append((it[1] + 24, it[2]))
                elif it[0] in types and it[3] >> 24 == len(masters):
                    first = {}
                    for s, d in fo4land.iter_subrecords(fo4land.record_data(b, it[1])):
                        first.setdefault(s, bytes(d))
                    out[it[3] & 0xFFFFFF] = (it[0], it[2], first)
    return masters, out


def items(plugins):
    """{Skyrim item EditorID, lower case: (plugin, local, record type)}: the first plugin that has it wins."""
    out = {}
    for path in plugins:
        for local, (typ, _f, d) in scan(path, set(questconv.ITEMS.values()) - {None})[1].items():
            m = re.match(r"S2S_(?:Item_|Weapon_)?(\w+)$", fo4land.zstring(d.get(b"EDID", b"")))
            if m:
                out.setdefault(m[1].lower(), (os.path.basename(path), local, typ))
    return out


def targets(face, towns):
    """questconv.Targets from the installed plugins (the maps only say which Skyrim reference became which)."""
    t = questconv.Targets()
    _m, rows = scan(face, {b"NPC_", b"VTYP"})
    face_name, people = os.path.basename(face), {}
    for local, (typ, _f, d) in rows.items():
        if typ == b"NPC_" and fo4land.zstring(d.get(b"EDID", b"")).startswith("S2SFace_"):
            npc = fo4land.zstring(d[b"EDID"])[8:]
            people[local] = npc
            t.bases[npc] = (face_name, local)
            vt = rows.get(struct.unpack("<I", d[b"VTCK"])[0] & 0xFFFFFF) if b"VTCK" in d else None
            if vt and vt[0] == b"VTYP":
                t.voices[npc] = fo4land.zstring(vt[2][b"EDID"])
    for plugin, build in towns:
        name = os.path.basename(plugin)
        masters, rows = scan(plugin, {b"ACHR", b"REFR"})
        for local, (typ, flags, d) in rows.items():
            if flags & PERSISTENT:
                t.persistent.add((name, local))
            base, = struct.unpack("<I", d.get(b"NAME", bytes(4))[:4])
            if typ == b"ACHR" and base >> 24 < len(masters) and masters[base >> 24].lower() == face_name.lower():
                npc = people.get(base & 0xFFFFFF)
                if npc:
                    t.actors.setdefault(npc, (name, local))
        with open(os.path.join(build, "source_map.json"), encoding="utf-8") as fh:
            for k, v in json.load(fh).items():
                sky, _, frm = k.partition(":")
                local, _, at = v.partition(":")
                if frm.lower() == "skyrim.esm" and at.lower() == name.lower() and int(local, 16) in rows:
                    t.refs.setdefault(int(sky, 16), (name, int(local, 16)))
    return t


def load_order(face, towns, more=()):
    """Every plugin that may be a master, each after its own masters."""
    out = []
    for p in [x for x, _b in towns] + [face, *more]:
        with open(p, "rb") as fh:
            n = struct.unpack_from("<I", fh.read(24), 4)[0]
            mine = [fo4land.zstring(d) for s, d in fo4land.iter_subrecords(fh.read(n)) if s == b"MAST"]
        for m in mine + [os.path.basename(p)]:
            if m.lower() not in [x.lower() for x in out]:
                out.append(m)
    return sorted(out, key=lambda m: m.lower() != "starfield.esm")


def convert(src, t, masters, quests, names=None, town=None, mesh=None, files=None, form_version=None, asleep=False,
            renamed=None):
    """(converter, quests, objects or None, their CELL groups). town: the plugin whose gates and levers are to move;
    files(objects) -> (bounds, model paths) by base: their models, made (or None: only names)."""
    c = questconv.Converter(src, t, masters, names)
    c.asleep = asleep
    c.renamed = renamed or c.renamed
    if asleep:
        c.marker()
    ids = {src.edid(f).lower(): f for f, (ty, _o) in src.where.items() if ty == b"QUST"}
    for q in quests:
        if q.lower() not in ids:
            raise SystemExit(f"no quest {q} in Skyrim.esm")
    for q in quests:
        c.done[ids[q.lower()]] = True
    behind = questconv.controllers(src, [ids[q.lower()] for q in quests])
    c.done.update({f: True for f in behind})
    objects, tail = None, (b"", 0, [])
    if town is not None:
        objects = questobjects.Objects(c, town, mesh)
        objects.form_version = form_version or objects.form_version
        c.done.update({f: True for f in objects.bases()})
        bounds, paths = files(objects) if files else ({}, {b: "" for b in objects.bases()})
        objects.keep(paths)
        tail = objects.build(bounds, paths)
    built = [questconv.Quest(c, ids[q.lower()]).build() for q in quests]
    for f in behind:
        questconv.Quest(c, f, controller=True).build()
    return c, built, objects, tail


def plugin_bytes(c, starfield_esm, tail=(b"", 0, [])):
    info = sfplugin.header_info(starfield_esm)
    head = bytes(20) + struct.pack("<HH", info["form_version"], 0)
    note, plain = None, {}

    def finish(typ, fid, subs):
        nonlocal note
        head_, subs_ = head, subs
        for s, d in subs:
            if s == "note":
                if note is None:
                    note = next(r for r in sfplugin.records(starfield_esm, [b"BOOK"]) if r[3] == questconv.NOTE_TEMPLATE)
                name, text = c.book_text(d)
                subs_ = sfplugin.edit(note[2], {b"EDID": subs[0][1], b"FULL": questconv.z(name), b"DESC": questconv.z(text)})
            elif s == "item":
                if typ not in plain:
                    plain[typ] = next(r for r in sfplugin.records(starfield_esm, [typ])
                                      if r[3] == questconv.ITEM_TEMPLATES[typ])[2]
                new = {b"EDID": subs[0][1], **c.item_fields(d)}
                if b"ENIT" in new:                        # only its first field, the value, is Skyrim's
                    new[b"ENIT"] += next(x for y, x in plain[typ] if y == b"ENIT")[4:]
                    new[b"DESC"] = b"\0"
                subs_ = sfplugin.edit(plain[typ], new)
        return typ, head_, subs_, fid
    recs = sorted(c.records, key=lambda r: r[0] == b"QUST")
    kids = {f: (g, [finish(x, i, s) for x, i, s in rows]) for f, (g, rows) in c.children.items()}
    return sfplugin.build([finish(*r) for r in recs], info, masters=tuple(c.masters), children=kids,
                          tail=tail[0], tail_records=tail[1], tail_fids=tail[2])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--skyrim-source", help="default: <Skyrim Data>\\Source\\Scripts")
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--face", required=True)
    ap.add_argument("--town", action="append", default=[], required=True)
    ap.add_argument("--items", action="append", default=[], help="a plugin with Skyrim items (weapons, clothes) besides the towns")
    ap.add_argument("--quest", action="append", default=[])
    ap.add_argument("--every-quest", action="store_true", help="every quest with objectives, for quest_check.py")
    ap.add_argument("--asleep", action="store_true", help="a test build: no quest starts by itself")
    ap.add_argument("--objects", help="a --town plugin's name: its gates, levers and puzzles move (needs --calumi)")
    ap.add_argument("--calumi", help="CALUMI.Animation.dll (writes .rig / .af)")
    ap.add_argument("--texconv", default=r"C:\Modding\tools\texconv.exe")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice-cache", help="skyrim_voice.py --out folder (default: <work>\\voice)")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--wwise")
    ap.add_argument("--lips", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.work, exist_ok=True)
    towns = [tuple(x.rsplit("|", 1)) for x in a.town]
    sky = bsa.SkyrimArchives(a.skyrim_data)
    strings = {k: skyrimdialog.read_lstrings(sky._read(f"strings\\skyrim_english.{k}"), k != "strings")
               for k in ("strings", "dlstrings", "ilstrings")}
    src = questconv.Source(os.path.join(a.skyrim_data, "Skyrim.esm"), strings)
    if a.every_quest:
        a.quest = src.with_objectives()
    t = targets(a.face, towns)
    t.items = items([p for p, _b in towns] + a.items)
    order = load_order(a.face, towns, a.items)
    print(f"people placed: {len(t.actors)}, references known: {len(t.refs)}, items known: {len(t.items)}")

    town = None
    if a.objects:
        at = [p for p, _b in towns if os.path.basename(p).lower() == a.objects.lower()]
        if not at or not a.calumi:
            ap.error("--objects needs that plugin as a --town, and --calumi")
        town = questobjects.Town(at[0])
    # which scripts and masters it takes
    first, _q, _o, _t = convert(src, t, order, a.quest, town=town, mesh=sky.mesh)
    lib = papyrus.Library(a.skyrim_source or os.path.join(a.skyrim_data, "Source", "Scripts"),
                          os.path.join(a.starfield, "Data", "Scripts", "Source"))
    source = os.path.join(a.work, "src")
    os.makedirs(source, exist_ok=True)
    helpers = [os.path.join(HERE, "papyrus", f"{n}.psc") for n in (questobjects.PARENTS, questobjects.PLAY)] if town else []
    wanted, script_notes = build_scripts.write_sources(first.scripts, lib, source, helpers)
    errors, log = build_scripts.compile_all(a.starfield, source, os.path.join(a.work, "pex"))
    pex = os.path.join(a.work, "pex", papyrus.NAMESPACE)
    built = {f[:-4].lower() for f in os.listdir(pex)} if os.path.isdir(pex) else set()
    failed = sorted(set(wanted) - built)
    print(f"scripts: {len(first.scripts)} attached, {len(wanted)} with what they need, {len(failed)} failed")

    stage, problems = os.path.join(a.work, "mod"), []
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)

    def files(objects):
        import build_objects
        bounds, paths, bad = build_objects.build(objects, build_objects.converter(sky, stage, a.starfield, a.texconv),
                                                 stage, a.calumi, build_objects.shipped_names(a.starfield))
        problems.extend(bad)
        return bounds, paths
    c, quests, objects, tail = convert(src, t, [m for m in order if m in first.used], a.quest,
                                       {n: set(lib.header("sky", n).functions) for n in built if lib.header("sky", n)},
                                       town, sky.mesh, files,
                                       sfplugin.header_info(os.path.join(a.starfield, "Data", "Starfield.esm"))["form_version"],
                                       a.asleep, lib.taken)
    data = plugin_bytes(c, os.path.join(a.starfield, "Data", "Starfield.esm"), tail)
    if objects:
        print(f"objects that move: {len(objects.refs)} placed, {len(objects.bases())} kinds; "
              f"{len(objects.left_out)} stay out" + (f"; PROBLEMS: {'; '.join(problems)}" if problems else ""))
    os.makedirs(os.path.join(stage, "Scripts", papyrus.NAMESPACE))
    with open(os.path.join(stage, PLUGIN), "wb") as fh:
        fh.write(data)
    for f in os.listdir(pex) if os.path.isdir(pex) else []:
        shutil.copyfile(os.path.join(pex, f), os.path.join(stage, "Scripts", papyrus.NAMESPACE, f))

    voice = a.voice_cache or os.path.join(a.work, "voice")
    if a.ffmpeg and a.wwise and c.voices:
        sys.path.insert(0, os.path.join(REPO, "scripts", "npc"))
        import skyrim_voice
        args = ["--skyrim-data", a.skyrim_data, "--out", voice, "--any-state", "--ffmpeg", a.ffmpeg, "--wwise", a.wwise,
                "--starfield", a.starfield] + (["--lips"] if a.lips else [])
        for n in sorted({v["npc"] for v in c.voices}):
            args += ["--npc", n]
        for n, i in sorted({(v["npc"], v["info"]) for v in c.voices}):
            args += ["--info", f"{n}:{i:08X}"]
        skyrim_voice.main(args)
    silent = []
    for v in c.voices:
        wem = os.path.join(voice, "lines", v["skyrim_voice"], f"{v['info']:08X}_{v['number']}.wem")
        if not os.path.isfile(wem):
            silent.append(f"{v['npc']} {v['info']:08X}_{v['number']}")
            continue
        folder = os.path.join(stage, "sound", "voice", PLUGIN.lower(), v["voice"].lower())
        os.makedirs(folder, exist_ok=True)
        for ext in (".wem", ".ffxanim"):
            if os.path.isfile(wem[:-4] + ext):
                shutil.copyfile(wem[:-4] + ext, os.path.join(folder, f"{v['sound']:08x}{ext}"))
    print(f"voice: {len(c.voices) - len(silent)} of {len(c.voices)} lines" + (f"; silent: {', '.join(silent[:6])}" if silent else ""))

    plugin = questwalk.read(os.path.join(stage, PLUGIN))

    def code(name):
        p = lib.sky.get(name.split(":")[-1].lower())
        return papyrus.Library.read(os.path.join(source, papyrus.NAMESPACE, os.path.basename(p))) if p else ""
    report, good = {"masters": c.masters, "notes": c.notes, "script_notes": script_notes,
                    "scripts_failed": {n: errors.get(n, []) for n in failed}, "silent": silent, "quests": {}}, True
    for q in quests:
        w = questwalk.Walk(plugin, q.id, code).play()
        ok = q.ready and bool(w["endings"]) and not w["dead_ends"] and not w["problems"]
        good &= ok
        report["quests"][q.edid] = {"playable_offline": ok, **w}
        print(f"{q.edid}: {'OK' if ok else 'NOT PLAYABLE'}: {len(q.scenes)} dialogue scenes, {w['states']} states, "
              f"{len(w['endings'])} endings, {len(w['dead_ends'])} dead ends; stages not reached by dialogue: {w['not_reached']}")
        for p, st in w["dead_ends"][:5]:
            print(f"  dead end after {p}: stages {st}")
        for p in w["problems"]:
            print(f"  {p}")
    for n in c.notes + script_notes:
        print("  - " + n)
    with open(os.path.join(a.work, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    if not good and not a.force:
        print(f"nothing copied to {a.out} (see {os.path.join(a.work, 'report.json')})")
        return 1
    for part in ("Scripts", "sound"):                     # ours alone: whole folders, so no stale file stays
        shutil.rmtree(os.path.join(a.out, part), ignore_errors=True)
    shutil.copytree(stage, a.out, dirs_exist_ok=True)
    print(f"written: {a.out} ({len(data):,} byte plugin, masters {', '.join(c.masters)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
