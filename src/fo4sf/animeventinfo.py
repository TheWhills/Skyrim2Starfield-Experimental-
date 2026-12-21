"""Starfield's AnimEventInfo tables (Meshes\\AnimTextData\\AnimEventInfo\\<n>.txt): which clip an animation event
starts, per graph. Written without the Creation Kit.

The engine reads every file in that folder (FUN_14030be50 -> FUN_14030c530, 1.15.216 exe; the file name is not the
key) into a table keyed by graph name. FUN_14030bbb0(graph, event, &clip) finds the graph's records, matches the
event, and returns the record's first clip name, or 0 when the graph or the event has no record or the record lists
no clip (verified 2026-12-18, decompiled). The flight AI's path builders take an IDLE's DNAM (the graph) and ENAM (the
event) through it to the clip whose movement shapes the path: PathBuilderFlyHoverPath (FUN_140eac9a0) builds no
hover path, and HoverStart never runs, when the lookup fails (verified: the call chain; supported: that this lookup is
what failed for our dragon, which shipped no record for HoverStart; vanilla's Creature_Flying.agx file lists only
attacks, dodges and fire).

Layout (verified on the 45 shipped files, e.g. 1848208465.txt for Creature_Flying.agx):

    V2
    <graph>                         AnimTextData\\Tables\\Graphs\\Creature_Flying.agx
    <wrapped graph>                 V2 only; empty, or the graph a wrapping graph wraps
    <record count>
    per record: <event>, <flag> (0 in every record of the flyer files; meaning unresolved), <clip count>, that many
    clip names (a tag of the graph's clip, as AnimationOffsets lists it)
"""
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

DIR = "meshes/animtextdata/animeventinfo/"


class Record(NamedTuple):
    event: str
    flag: str
    clips: Tuple[str, ...]


class Table(NamedTuple):
    version: str
    graph: str
    wrapped: Optional[str]               # None for V1 (no line)
    records: List[Record]
    newline: str = "\r\n"


def parse(data: bytes) -> Table:
    text = data.decode("utf-8", "replace")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    if not lines or not lines[0].startswith("V"):
        raise ValueError(f"not an AnimEventInfo table (starts {lines[:1]!r})")
    version, graph = lines[0].strip(), lines[1].strip()
    i = 2
    wrapped = None
    if version != "V1":
        wrapped, i = lines[2].strip(), 3
    count = int(lines[i])
    i += 1
    records = []
    for _ in range(count):
        event, flag, n = lines[i].strip(), lines[i + 1].strip(), int(lines[i + 2])
        records.append(Record(event, flag, tuple(x.strip() for x in lines[i + 3:i + 3 + n])))
        i += 3 + n
    if any(x.strip() for x in lines[i:]):
        raise ValueError(f"AnimEventInfo {graph}: {len(lines) - i} unread lines")
    return Table(version, graph, wrapped, records, nl)


def to_bytes(t: Table) -> bytes:
    out = [t.version, t.graph]
    if t.wrapped is not None:
        out.append(t.wrapped)
    out.append(str(len(t.records)))
    for r in t.records:
        out += [r.event, r.flag, str(len(r.clips)), *r.clips]
    return (t.newline.join(out) + t.newline).encode("utf-8")


def with_events(t: Optional[Table], graph: str, event_clips: Dict[str, str]) -> Tuple[Table, List[str]]:
    """The graph's table (a copy of the shipped one, or a new V2 one) with a record for each event that has none yet,
    listing its one clip. Returns (table, events added). Records already there are kept as they are."""
    if t is None:
        t = Table("V2", graph, "", [])
    have = {r.event.lower() for r in t.records}
    added = [e for e in sorted(event_clips) if e.lower() not in have and event_clips[e]]
    records = list(t.records) + [Record(e, "0", (event_clips[e],)) for e in added]
    return t._replace(records=records), added


def shipped_for(graph: str, keys: Iterable[str], read) -> Tuple[Optional[str], Optional[Table]]:
    """(archive key, table) of the shipped file keyed by graph (its graph line, case-blind), or (None, None).
    keys: the archive's lower-case keys; read(key) -> bytes."""
    want = graph.replace("/", "\\").lower()
    for k in sorted(k for k in keys if k.startswith(DIR) and k.endswith(".txt")):
        try:
            t = parse(read(k))
        except Exception:                                   # noqa: BLE001
            continue
        if t.graph.replace("/", "\\").lower() == want:
            return k, t
    return None, None


# ---- which clip an event starts, read from a Skyrim behaviour graph (skyrimbehavior.read)

def first_clip(b: Dict, node, seen=None) -> Optional[str]:
    """The clip generator name a generator plays first: a state machine's start state, a blend's first child that
    has one, a modifier's or reference's child."""
    nodes = b["nodes"]
    seen = set() if seen is None else seen
    if node is None or node in seen or node not in nodes:
        return None
    seen.add(node)
    n = nodes[node]
    c = n["class"]
    if c == "hkbClipGenerator":
        return n.get("name")
    if c == "hkbStateMachine":
        states = {nodes[s]["state_id"]: s for s in n.get("states", []) if s in nodes}
        s = states.get(n.get("start_state")) or (n["states"][0] if n.get("states") else None)
        return first_clip(b, nodes[s]["generator"], seen) if s in nodes else None
    if c == "hkbStateMachineStateInfo":
        return first_clip(b, n.get("generator"), seen)
    if c == "hkbBlenderGenerator":
        for ch in n.get("blend_children", []):
            r = first_clip(b, nodes[ch].get("generator") if ch in nodes else None, seen)
            if r:
                return r
        return None
    for ch in n.get("children", []):
        r = first_clip(b, ch, seen)
        if r:
            return r
    return None


NESTED_TARGET = 0x2000                                  # behavior_to_agx.T_TO_NESTED


def _nested_clip(b: Dict, state: Dict, t: Dict) -> Optional[str]:
    """The first clip of the nested state a transition names, inside the machine its target state plays; None when it
    names none (then the machine's own start plays)."""
    nodes, g = b["nodes"], state.get("generator")
    while t.get("flags", 0) & NESTED_TARGET and g in nodes and nodes[g]["class"] != "hkbStateMachine":
        g = next((c for c in nodes[g].get("children", []) if "Generator" in nodes[c]["class"]
                  or nodes[c]["class"] == "hkbStateMachine"), None)
    if g not in nodes or nodes[g]["class"] != "hkbStateMachine" or not t.get("flags", 0) & NESTED_TARGET:
        return None
    s = next((x for x in nodes[g].get("states", []) if x in nodes and nodes[x]["state_id"] == t.get("to_nested")), None)
    return first_clip(b, nodes[s].get("generator")) if s is not None else None


def event_clips(b: Dict, events: Sequence[str], nested: bool = False) -> Dict[str, str]:
    """{event: the first clip of the state the event switches to} for each named event a transition of the graph
    waits for (a state's own or a machine's wildcard). Several transitions on one event: the first found in node
    order. The dragon's HoverStart -> ST_Hover -> CLIP_Hover_Enter_Default, FlyStopHasty -> ST_Land ->
    CLIP_Land_Default_Approach, TakeOff_Vertical -> ST_TakeOff -> CLIP_TakeOff_Default_Ground. nested: follow the nested
    state a transition starts its target in (the troll's attackStartRightD -> the right attacks' state D, not their
    usual start A); off, as the dragon's tables were built."""
    nodes, names = b["nodes"], b.get("events", [])
    want = {e.lower(): e for e in events}
    out: Dict[str, str] = {}
    for _o, n in sorted(nodes.items(), key=lambda kv: kv[0]):
        if n["class"] != "hkbStateMachine":
            continue
        states = {nodes[s]["state_id"]: s for s in n.get("states", []) if s in nodes}
        arrays = [n.get("wildcard")] + [nodes[s].get("transitions") for s in n.get("states", []) if s in nodes]
        for a in arrays:
            if a not in nodes:
                continue
            for t in nodes[a].get("transitions", []):
                ev = names[t["event"]] if 0 <= t["event"] < len(names) else None
                if ev is None or ev.lower() not in want or want[ev.lower()] in out:
                    continue
                s = states.get(t["to_state"])
                clip = first_clip(b, nodes[s].get("generator")) if s in nodes else None
                if nested and s in nodes:
                    clip = _nested_clip(b, nodes[s], t) or clip
                if clip:
                    out[want[ev.lower()]] = clip
    return out
