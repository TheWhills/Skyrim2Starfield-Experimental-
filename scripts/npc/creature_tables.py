"""The animation tables of our creature races, written from the template's shipped ones instead of by the Creation Kit's
GenerateAnimInfo run (src/fo4sf/animtables.py: format, set numbers, evidence). creature_build.py --own-race calls
write(); this tool does the same for a creature mod that is already built:

  python -I scripts\\npc\\creature_tables.py --mod "$mods\\S2S Creatures" --starfield-data "$sf\\Data" --calumi $calumi `
      --out C:\\Modding\\work\\s2s\\creature_tables

--out: where meshes\\animtextdata\\... goes (default: into --mod). --compare <folder>\\Meshes\\AnimTextData: a kit run's
output to check ours against, set by set (clips, tags, lengths, flags, events, movement keys).
A race whose subgraph names a graph of our own (--own-graph) has no shipped set to start from and still needs the kit.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (os.path.join(REPO, "src"), os.path.join(REPO, "scripts", "armor"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np  # noqa: E402

from fo4sf import af_writer, agx, animfiledata, animtables as AT, creature_profile as CP  # noqa: E402
from fo4sf.creature_auto import FLIGHT_STATE_EVENTS  # noqa: E402

PLUGIN = "S2SCreatures.esm"


def race_sets(plugin: str) -> dict:
    """{race EditorID: [(graph, [folders])]}: the subgraph entries of every race in the plugin, each set once."""
    from fo4sf import sfplugin, subgraph
    out = {}
    for _typ, _hdr, subs, _fid in sfplugin.records(plugin, [b"RACE"]):
        sets, seen = out.setdefault(sfplugin.edid(subs), []), set()
        for e in subgraph.parse(subs):
            if e["graph"] and e["paths"] and AT.set_id(e["graph"], e["paths"]) not in seen:
                seen.add(AT.set_id(e["graph"], e["paths"]))
                sets.append((e["graph"], e["paths"]))
    return out


def own_clips(mod: str, folder: str, root_of) -> dict:
    """{lower-case path without extension: animtables.OwnClip} for every clip (.af with its .afx) under
    <mod>\\meshes\\<folder>. root_of(path of the .af) gives its Root track function, or None."""
    base = os.path.join(mod, "meshes")
    out = {}
    for d, _dirs, names in os.walk(os.path.join(base, *folder.replace("/", "\\").split("\\"))):
        have = {n.lower() for n in names}
        for n in names:
            stem, ext = os.path.splitext(n)
            if ext.lower() != ".af" or stem.lower() + ".afx" not in have:
                continue
            path = os.path.join(d, n)
            with open(path, "rb") as fh:
                frames = af_writer.af_frames(fh.read(64))
            if frames is None:
                continue
            with open(os.path.join(d, stem + ".afx"), "rb") as fh:
                desc = agx.read_descriptor(fh.read())
            rel = AT.norm(os.path.relpath(os.path.join(d, stem), base))
            out[rel] = AT.OwnClip(stem, frames, desc["events"], root_of(path))
    return out


def dense(keys, frames: int, rest) -> np.ndarray:
    """A track per frame from (frame, value) keys: held before the first and after the last; rotations are close
    enough between neighbouring keys for a normalised line."""
    if not keys:
        return np.tile(np.asarray(rest, float), (frames, 1))
    v = np.array([k[1] for k in keys], float)
    if v.shape[1] == 4:
        for i in range(1, len(v)):
            if v[i] @ v[i - 1] < 0:
                v[i] = -v[i]
    out = np.stack([np.interp(np.arange(frames), [k[0] for k in keys], v[:, i]) for i in range(v.shape[1])], axis=1)
    return out / np.linalg.norm(out, axis=1)[:, None] if v.shape[1] == 4 else out


def calumi_roots(calumi: str, rig: str):
    """root_of for own_clips that reads the Root track back from the .af (only the clips a table holds are read)."""
    def root_of(path):
        def track():
            r = af_writer.read_back(calumi, path, rig)
            return (dense(r["translations"].get("Root"), r["frames"], (0, 0, 0)),
                    dense(r["rotations"].get("Root"), r["frames"], (0, 0, 0, 1)))
        return track
    return root_of


def shipped_sets(names) -> list:
    """The set ids of the AnimationFileData tables among archive keys."""
    head = AT.TABLE_DIR + AT.FILE_DATA + "/"
    return [int(n[len(head):-4]) for n in names if n.startswith(head) and n[len(head):-4].isdigit()]


def creature_tables(p: CP.Profile, sets, clips: dict, read, shipped, stand_ins=(), extra=(), timed=()) -> tuple:
    """({relative path: bytes}, [set reports], [graphs with no shipped set]) for one creature's sets. stand_ins: tags
    the build gave a stand-in clip (creature_build.stand_in_clips), listed like our own tags; extra: more tags of
    ours the build wrote (the clips of a Skyrim graph, creature_build.skyrim_graph: rep["table_clips"]); timed: tags
    of those listed in the offsets table too (rep["table_clips"]["timed"]: the clips of Skyrim's flight states)."""
    t = CP.TEMPLATES[p.template]
    files, reports, missing = {}, [], []
    for graph, folders in sets:
        try:
            out, rep = AT.retarget_set(graph, folders, t.plugin_prefix, p.plugin_folder, clips, read,
                                       also=p.table_tags() + sorted(set(extra) - set(p.table_tags()))
                                       + sorted(stand_ins), timed=([p.breath["tag"]] if p.breath else []) + list(timed),
                                       timed_events=tuple(FLIGHT_STATE_EVENTS) + AT.HIT_EVENTS,
                                       same_graph=AT.graph_stems(graph, shipped, read))
        except ValueError as e:
            missing.append(str(e))
            continue
        files.update(out)
        if out:
            reports.append(rep)
    return files, reports, missing


# The game keeps a clip event only if its name is in the animation event registry, which only anim_events.xtbl tables
# fill (the .afx parser drops unknown names; docs/spikes/dragon-flight.md, agent G). Vanilla's has none of the flight
# events, so the mod ships a fragment (read through SAM, as S2S Magic Nodes' S2SMagic one) naming the ones our clips
# carry, as "Both" like WeaponFire. Only names vanilla does not register belong here.
EVENT_FRAGMENT = AT.TABLE_DIR + "fragments/S2SCreatures/tables/anim_events.xtbl"
REGISTER_EVENTS = FLIGHT_STATE_EVENTS
SHIPPED_EVENT_TABLE = AT.TABLE_DIR + "tables/anim_events.xtbl"


def shipped_events(read) -> set:
    """Lower-case names in the game's own anim_events.xtbl (read: archive key -> bytes or None)."""
    data = read(SHIPPED_EVENT_TABLE)
    return {n.lower() for n in re.findall(r"<name0>([^<]+)</name0>", data.decode("utf-8", "replace"))} if data else set()


def event_fragment(names) -> bytes:
    """anim_events.xtbl naming `names` (sorted, each once) as Both, in the shipped table's layout."""
    rows = "".join(f"\t<entry><name0>{n}</name0><name1>Both</name1><name2></name2></entry>\n"
                   for n in sorted(set(names)))
    return ("<root>\n<table>\n" + rows + "</table>\n</root>\n").encode("utf-8")


def events_to_register(clips: dict) -> list:
    """The REGISTER_EVENTS our clips carry (clips: own_clips' values)."""
    want = {e.lower(): e for e in REGISTER_EVENTS}
    return sorted({want[n.lower()] for c in clips for _f, n, _p in c.events if n.lower() in want})


# A graph's animation node plays a TagName only if the game's tag registry holds it; the game fills the registry from
# its archive's anim_actions / anim_states.xtbl only, so a new name plays nothing (B1 run 2, 2026-12-16: Skyrim's
# CLIP_Flight_Default_Flap_Default gave the bind pose where Idle played; SAM test 2026-11-23). SAM declares the names a
# fragment's tables\anim_actions.xtbl lists before the first graph loads.
TAG_FRAGMENT = AT.TABLE_DIR + "fragments/S2SCreatures/tables/anim_actions.xtbl"
# A name's table says how its clip plays: anim_actions once, anim_states in a loop (verified 2026-12-21: Starfield.exe gives
# the names of the first a play-once byte, and none of the 9,760 shipped play-once descriptors is in the second). SAM gives
# every name that byte, so the plugin S2SAnimTags (native/combat/sfse/animtags) reads our anim_states and clears it.
STATE_FRAGMENT = AT.TABLE_DIR + "fragments/S2SCreatures/tables/anim_states.xtbl"
SHIPPED_TAG_TABLES = (AT.TABLE_DIR + "tables/anim_actions.xtbl", AT.TABLE_DIR + "tables/anim_states.xtbl")
_TAG = re.compile(r"<value>TagName</value> </prop>\s*<prop> <type>\d+</type> <value>([^<]+)</value>")


def graph_tags(data: bytes) -> set:
    """The TagNames of a graph file's animation nodes (embedded graphs included)."""
    return set(_TAG.findall(data.decode("utf-8", "replace")))


def shipped_tags(read) -> set:
    """Lower-case names in the game's own tag tables (read: archive key -> bytes or None)."""
    names = set()
    for key in SHIPPED_TAG_TABLES:
        data = read(key)
        if data:
            names.update(n.lower() for n in re.findall(r"<name>([^<]+)</name>", data.decode("utf-8", "replace")))
    return names


def looping_tags(mod: str, folder: str) -> set:
    """Lower-case tags of a creature's looping clips (is_state 1 in the .afx under <mod>\\meshes\\<folder>)."""
    out = set()
    for d, _dirs, names in os.walk(os.path.join(mod, "meshes", *folder.replace("/", "\\").split("\\"))):
        for n in names:
            if n.lower().endswith(".afx"):
                with open(os.path.join(d, n), "rb") as fh:
                    desc = agx.read_descriptor(fh.read())
                if desc["is_state"] == "1":
                    out.add(desc["tag"].lower())
    return out


def tag_fragment(names) -> bytes:
    """anim_actions.xtbl (or anim_states.xtbl) naming `names` (sorted, each once), in the layout SAM's own fragments use."""
    rows = "".join(f"\t<entry><name>{n}</name></entry>\r\n" for n in sorted(set(names)))
    return ("<root>\r\n<table>\r\n" + rows + "</table>\r\n</root>\r\n").encode("ascii")


def tags_to_declare(graphs, shipped: set) -> list:
    """The TagNames in `graphs` (an iterable of graph file bytes) the game does not register itself."""
    found = {}                                            # the registry ignores letter case: one spelling each
    for data in graphs:
        for t in sorted(graph_tags(data)):
            found.setdefault(t.lower(), t)
    return sorted(t for k, t in found.items() if k not in shipped and k != "none")   # "None": a node with no clip


def write(mod: str, profiles, sf_read, index, roots: dict, reps: dict, out: str = None, plugin: str = None,
          keep_events_from: str = None) -> list:
    """Write the tables of every creature in the mod's plugin into out (default: the mod). roots: {creature: {clip
    stem, lower case: (metres, quaternions) or None}} from the build, or {creature: a root_of function}. Adds "tables"
    (and notes) to each creature's report; returns the creatures that still need the Creation Kit. keep_events_from:
    an earlier build of the whole mod (creature_build --reuse): its event fragment's names stay registered, since the
    creatures not rebuilt here carry them too."""
    def read(key):
        return sf_read(key) if key in index else None
    races = race_sets(plugin or os.path.join(mod, PLUGIN))
    shipped = shipped_sets(index)
    need_kit, register = [], set()
    vanilla_events = None
    for p in profiles:
        rep = reps.setdefault(p.name, {})
        given = roots.get(p.name) or {}
        root_of = given if callable(given) else lambda path, r=given: (
            lambda v: None if v is None else lambda: v)(r.get(os.path.splitext(os.path.basename(path))[0].lower()))
        clips = own_clips(mod, p.plugin_folder, root_of)
        files, rep["tables"], missing = creature_tables(p, races.get(p.edid_prefix + "Race", []), clips, read, shipped,
                                                        [(rep.get("stand_in_files") or {}).get(t, t)
                                                         for t in rep.get("stand_in_clips") or {}],
                                                        (rep.get("table_clips") or {}).get("clips", []),
                                                        (rep.get("table_clips") or {}).get("timed", []))
        for rel, data in files.items():
            path = os.path.join(out or mod, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
            rep.setdefault("written", []).append(rel)
        if missing or not files:
            need_kit.append(p.name)
            rep.setdefault("notes", []).append("animation tables: " + ("; ".join(missing) or "no set holds our clips"))
        register.update(events_to_register(clips.values()))
        # the events Skyrim's flight idles send to the graph (rig_graph's state switch picks hover / flight by them)
        register.update(e for v in (rep.get("flight_idles") or {}).get("events", {}).values() for e in v)
        # a translated Skyrim graph's events that the game does not register already: the ones its states send on
        # entry / exit (FlightHovering, FlightLanded, S2SSt<n> ...) and the ones its transitions wait for (injureStart,
        # Flap, Feather ...). A transition on an unregistered name fired without its event in game (2026-12-17: the
        # dragon kept entering ST_Flight_Injure on "injureStart", which nothing sent, while the registered
        # "staggerStart" never fired)
        if vanilla_events is None:
            vanilla_events = shipped_events(read)
        sg = rep.get("skyrim_graph") or {}
        register.update(e for e in list(sg.get("sent_events", {})) + list(sg.get("events", []))
                        if e and e.lower() not in vanilla_events)
    write_event_info(profiles, reps, read, index, out or mod, keep_events_from)
    if keep_events_from:
        old = os.path.join(keep_events_from, *EVENT_FRAGMENT.split("/"))
        if os.path.isfile(old):
            with open(old, "rb") as fh:
                register.update(re.findall(r"<name0>([^<]+)</name0>", fh.read().decode("utf-8")))
    if register:
        path = os.path.join(out or mod, *EVENT_FRAGMENT.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(event_fragment(register))
    gdir = os.path.join(out or mod, *(AT.TABLE_DIR + "tables/graphs").split("/"))
    graphs = []
    if os.path.isdir(gdir):
        for fn in sorted(os.listdir(gdir)):
            if fn.lower().endswith(".agx"):
                with open(os.path.join(gdir, fn), "rb") as fh:
                    graphs.append(fh.read())
    declare = set(tags_to_declare(graphs, shipped_tags(read)))
    # looping clips of the complete translations go in anim_states; the dragon's hand-tuned graph keeps its names where
    # they were until its own session moves them
    loops = set()
    for p in profiles:
        if ((reps.get(p.name) or {}).get("skyrim_graph") or {}).get("complete"):
            loops |= looping_tags(mod, p.plugin_folder)
    if keep_events_from:
        def kept(fragment):
            old = os.path.join(keep_events_from, *fragment.split("/"))
            if not os.path.isfile(old):
                return []
            with open(old, "rb") as fh:
                return re.findall(r"<name>([^<]+)</name>", fh.read().decode("utf-8"))
        declare.update(kept(TAG_FRAGMENT))
        for t in kept(STATE_FRAGMENT):
            declare.add(t)
            loops.add(t.lower())
    states = {n for n in declare if n.lower() in loops}
    for fragment, names in ((TAG_FRAGMENT, declare - states), (STATE_FRAGMENT, states)):
        if not names:
            continue
        path = os.path.join(out or mod, *fragment.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(tag_fragment(names))
    if declare:
        for p in profiles:
            reps.setdefault(p.name, {})["declared_tags"] = len(declare)
            reps[p.name]["looping_tags"] = len(states)
    return need_kit


def compare_set(ours: str, kit: str, sid: str) -> list:
    """How our set differs from the kit's (empty: the same content; order and letter case do not count)."""
    def data(root, family):
        path = os.path.join(root, family, sid + ".txt")
        if not os.path.exists(path):
            return None
        with open(path, "rb") as fh:
            return fh.read()
    out = []
    for family in (AT.FILE_DATA, AT.OFFSETS, AT.IDLES):
        a, b = data(ours, family), data(kit, family)
        if a is None or b is None:
            if a is not b:
                out.append(f"{family}: only {'the kit' if a is None else 'we'} wrote it")
            continue
        if family != AT.OFFSETS:
            rows = animfiledata.parse if family == AT.FILE_DATA else AT.parse_idles
            a, b = (set(map(AT.norm, getattr(rows(x), "paths", None) or rows(x))) for x in (a, b))
            out += [f"{family}: only ours {x}" for x in sorted(a - b)] + [f"{family}: only the kit's {x}"
                                                                          for x in sorted(b - a)]
            continue
        a, b = AT.parse_offsets(a), AT.parse_offsets(b)
        if {(t.lower(), AT.norm(x)) for t, x in a.tags} != {(t.lower(), AT.norm(x)) for t, x in b.tags}:
            out.append(f"{family}: the tags differ")
        ca, cb = ({AT.norm(c.path): c for c in x.clips} for x in (a, b))
        out += [f"{family}: {x} in one only" for x in sorted(set(ca) ^ set(cb))]
        for x in sorted(set(ca) & set(cb)):
            va, vb = ca[x], cb[x]
            if abs(va.seconds - vb.seconds) > 1e-3:
                out.append(f"{family}: {x}: {va.seconds:.3f} s, the kit {vb.seconds:.3f}")
            if va.flags != vb.flags:
                out.append(f"{family}: {x}: flags {va.flags:x}, the kit {vb.flags:x}")
            if sorted((round(t * 30), n.lower()) for t, n in va.events) != sorted((round(t * 30), n.lower())
                                                                                for t, n in vb.events):
                out.append(f"{family}: {x}: the events differ")
            for what, ka, kb in (("movement", va.moves, vb.moves), ("turn", va.turns, vb.turns)):
                if [round(k[0] * 30) for k in ka] != [round(k[0] * 30) for k in kb]:
                    out.append(f"{family}: {x}: {what} keys at frames {[round(k[0] * 30) for k in ka]}, the kit "
                               f"{[round(k[0] * 30) for k in kb]}")
                elif ka and np.abs(np.array(ka) - np.array(kb)).max() > 2e-3:
                    out.append(f"{family}: {x}: {what} values differ")
    return out


def built_before(reuse: str, key: str):
    """The file an earlier build of the mod (creature_build --reuse) wrote under this archive key, or None."""
    path = os.path.join(reuse, *key.split("/")) if reuse else ""
    if not path or not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        return fh.read()


def write_event_info(profiles, reps: dict, read, index, out: str, reuse: str = None) -> None:
    """AnimEventInfo records for the events our flight idles send (rep["flight_idles"]["clips"], creature_build): the
    flight AI's path builders look an IDLE's event up there, by the graph its DNAM names, for the clip whose movement
    shapes the path, and build none without it (animeventinfo). The graph's shipped file is copied under its own name
    (a second file keyed by the same graph would compete with it) with our records added; the ones it has stay. A
    creature on a complete Skyrim graph (creature_build --skyrim-graph) adds to the file the reused build wrote, which
    holds the other creatures' records of that graph."""
    def kept(graph):
        return reuse if any((reps.get(p.name, {}).get("melee_clips") or {}).get("graph") == graph
                            and (reps[p.name].get("skyrim_graph") or {}).get("complete") for p in profiles) else None
    from fo4sf import animeventinfo as AEI
    by_graph, root_clips = {}, {}
    for p in profiles:
        mc = reps.get(p.name, {}).get("melee_clips") or {}   # the race's melee attacks (creature_melee): the attack
        for event, clip in (mc.get("clips") or {}).items():   # picker reads their hit data here (FUN_140632460)
            by_graph.setdefault(mc["graph"], {}).setdefault(event, clip)
        fi = reps.get(p.name, {}).get("flight_idles") or {}
        for g in [fi.get("graph"), fi.get("root_graph")]:
            for event, clip in (fi.get("clips") or {}).items() if g else ():
                by_graph.setdefault(g, {}).setdefault(event, clip)
        if fi.get("root_graph") and fi.get("clips"):
            root_clips.setdefault(fi["root_graph"], []).append((p, fi))
    for graph, clips in sorted(by_graph.items()):
        key, table = AEI.shipped_for(graph, index, read)
        earlier = built_before(kept(graph), key or f"{AEI.DIR}{AT.path_hash(graph)}.txt")
        table = AEI.parse(earlier) if earlier else table
        table, added = AEI.with_events(table, graph, clips)
        key = key or f"{AEI.DIR}{AT.path_hash(graph)}.txt"
        path = os.path.join(out, *key.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(AEI.to_bytes(table))
        for p in profiles:
            fi = reps.get(p.name, {}).get("flight_idles") or {}
            mg = (reps.get(p.name, {}).get("melee_clips") or {}).get("graph")
            if graph in (fi.get("graph"), fi.get("root_graph"), mg):
                reps[p.name].setdefault("event_info", []).append({"file": key, "graph": graph,
                                                                   "added": {e: clips[e] for e in added}})
    for root, users in sorted(root_clips.items()):
        write_root_offsets(root, users, reps, read, index, out)
        write_root_clip_names(root, users, reps, read, index, out)
    for p in profiles:
        mc = reps.get(p.name, {}).get("melee_clips") or {}
        if mc.get("clips"):
            write_attack_clip_names(mc["graph"], p, sorted(set(mc["clips"].values())), reps, read, index, out,
                                    kept(mc["graph"]))


def write_attack_clip_names(graph: str, p, names, reps: dict, read, index, out: str, reuse: str = None) -> None:
    """The race graph's ClipGeneratorData with our attack clips added (run 87: the attack picker ran 105 times with no
    attack's hit data, max reach +0x84 at -FLT_MAX, while the graph's shipped table listed only vanilla clip names;
    the clip data lookup finds a name there before it reads the set's AnimationOffsets - run 26, agent report6). Each
    entry copies the tail of the table's own melee attack entries (AttackEnd at the end, clipgendata.attack_tail). The
    shipped file is copied under its own name with ours added (a ValueError for a file this reader cannot account for)."""
    from fo4sf import clipgendata as CG
    key = f"{CG.DIR}{AT.path_hash(AT.norm(graph))}.txt"
    path = os.path.join(out, *key.split("/"))
    if os.path.isfile(path):                          # written by this run already (the root graph's, say)
        with open(path, "rb") as fh:
            t = CG.parse(fh.read())
    else:
        data = built_before(reuse, key) or (read(key) if key in index else None)
        t = CG.parse(data) if data else CG.Table(graph, [])
    t, added = CG.with_clips(t, names, CG.attack_tail(t))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(CG.to_bytes(t))
    reps[p.name]["attack_clip_names"] = {"file": key, "added": added}


def write_root_clip_names(root: str, users, reps: dict, read, index, out: str) -> None:
    """The root graph's ClipGeneratorData with the clip names our root-graph idles' events give: the clip data lookup
    finds a clip's name there (keyed by graph) before it reads the AnimationOffsets set (run 26: the set was found,
    the name was not; agent report6). The shipped file is copied under its own name (the first file per graph wins)
    with our names added; a shipped file this reader cannot account for is not touched (ValueError)."""
    from fo4sf import clipgendata as CG
    key = f"{CG.DIR}{AT.path_hash(AT.norm(root))}.txt"
    data = read(key) if key in index else None
    t = CG.parse(data) if data else CG.Table(root, [])
    names = [c for _p, fi in users for c in fi["clips"].values()]
    t, added = CG.with_clips(t, names)
    path = os.path.join(out, *key.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(CG.to_bytes(t))
    for p, _fi in users:
        reps[p.name]["root_clip_names"] = {"file": key, "added": added}


def write_root_offsets(root: str, users, reps: dict, read, index, out: str) -> None:
    """The clips our root-graph idles' events name, in the race's root-graph AnimationOffsets: the clip data lookup
    (FUN_1422b61e0) is keyed by AT.root_set_id(root graph, the race's animation folder) (run 22: the dragon searched
    3838532341; loaded on demand, FUN_1406c51b0). One table per creature; tags and clip data are copied from its own
    set of its flying graph (written by this run)."""
    for p, fi in users:
        folder = p.plugin_folder + "\\Animations"
        key = AT.table_key(AT.OFFSETS, AT.root_set_id(root, folder))
        data = read(key) if key in index else None
        t = AT.parse_offsets(data) if data else AT.Offsets(root, [], [])
        tags, clips = list(t.tags), list(t.clips)
        have = {c.path.lower() for c in clips}
        own = os.path.join(out, *AT.table_key(AT.OFFSETS, AT.set_id(fi["graph"], [folder])).split("/"))
        if os.path.isfile(own):
            with open(own, "rb") as fh:
                mine = AT.parse_offsets(fh.read())
            want = {c.lower() for c in fi["clips"].values()}
            for tag, path in mine.tags:
                if tag.lower() in want and path.lower() not in have:
                    tags.append((tag, path))
                    clips += [c for c in mine.clips if c.path.lower() == path.lower()]
                    have.add(path.lower())
        path = os.path.join(out, *key.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(AT.offsets_bytes(AT.Offsets(t.graph, tags, clips)))
        reps[p.name].setdefault("root_offsets", []).append({"file": key, "clips": len(clips)})
        # its AnimationFileData under the same number: every one of Starfield's 1889 clip tables that holds clips
        # has one (the 12 without are empty root tables); the clip data lookup ends at the clip's file there (run 23)
        sid = AT.root_set_id(root, folder)
        files = sorted({c.path + ".af" for c in clips}, key=str.lower)
        fkey = AT.table_key(AT.FILE_DATA, sid)
        fpath = os.path.join(out, *fkey.split("/"))
        os.makedirs(os.path.dirname(fpath), exist_ok=True)
        with open(fpath, "wb") as fh:
            fh.write(animfiledata.Table(["3", "1"], str(sid), files, "\n").to_bytes())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mod", required=True, help="the built creature mod (S2SCreatures.esm, meshes\\actors\\s2s)")
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--calumi", required=True, help="CALUMI.Animation.dll (reads the clips' movement)")
    ap.add_argument("--profiles", default=os.path.join(HERE, "creatures"))
    ap.add_argument("--out", help="write here instead of into --mod")
    ap.add_argument("--compare", help="a kit run's AnimTextData folder to check against")
    a = ap.parse_args(argv)
    import sf_anim_survey as SAS
    index = {}
    for _label, ar in SAS.archives(a.starfield_data):
        for i, n in enumerate(ar.names):
            index.setdefault(SAS.norm(n), (ar, i))
    races = race_sets(os.path.join(a.mod, PLUGIN))
    profiles = [p for p in CP.load_dir(a.profiles).values() if p.edid_prefix + "Race" in races]
    if not profiles:
        ap.error(f"no profile in {a.profiles} matches a race of {PLUGIN}")
    roots = {p.name: calumi_roots(a.calumi, os.path.join(
        a.mod, "meshes", *p.plugin_folder.split("\\"), "characterassets", "skeleton.rig")) for p in profiles}
    reps = {}
    need_kit = write(a.mod, profiles, lambda k: index[k][0].read(index[k][1]), index, roots, reps, a.out)
    differ = 0
    for p in profiles:
        for s in reps[p.name]["tables"]:
            print(f"{p.name}: set {s['set']} {s['graph']}: {s['clips']} clips (+ {len(s['clips_added'])} of ours, "
                  f"{len(s['clips_left_out'])} left out), {s.get('offset_clips', 0)} with offsets, "
                  f"{s.get('idles', 0)} idles")
            if a.compare:
                d = compare_set(os.path.join(a.out or a.mod, *AT.TABLE_DIR.strip("/").split("/")), a.compare, s["set"])
                differ += bool(d)
                print("   the same as the kit's" if not d else "\n".join("   " + x for x in d))
    for name in need_kit:
        print(f"{name}: needs the Creation Kit run ({reps[name]['notes'][-1]})")
    print(json.dumps({"creatures": len(profiles), "need_kit": need_kit, "sets_that_differ": differ}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
