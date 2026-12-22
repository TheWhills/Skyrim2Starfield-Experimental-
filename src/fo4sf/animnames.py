"""The names an animation graph of ours needs the game to know (2026-12-22, docs/quests/README.md "Objects that move").

Starfield keeps lists of clip tags and animation events, filled from three tables in its own archive:
  tables\\anim_actions.xtbl  tags that play once
  tables\\anim_states.xtbl   tags that loop
  tables\\anim_events.xtbl   events (name0, kind, flag)
A graph node whose tag is on neither list plays nothing, and an event that is not listed is dropped from a clip and fires
no transition. Seen in the hidden game 2026-12-22 on Bleak Falls Barrow's objects: Skyrim's Turn01 / Trigger01 (pillars),
PlayDown / Pull (chain) and every lever tag did nothing; the portcullis, whose four tags and `Open` happen to be
Starfield's, rose, but its unlisted `Opening` never took it on to Opened, so it refused `Close` for good.
SAM (Starfield Animation Merger) adds the names of Meshes\\AnimTextData\\Fragments\\<mod>\\tables\\*.xtbl before the first
graph loads; S2SAnimTags lets those of an S2S fragment's anim_states loop. The creature builds use the same two.
"""
import re
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Set, Tuple

import numpy as np

TABLES = "meshes/animtextdata/tables/"
FRAGMENTS = "meshes/animtextdata/fragments/"
ACTIONS, STATES, EVENTS = "anim_actions.xtbl", "anim_states.xtbl", "anim_events.xtbl"
NOT_FOR_GRAPHS = {"game event", "special"}                  # kinds the engine sends or handles itself
# Skyrim's script events that Starfield lists as "Graph Event" only: our graphs take them, but PlayAnimationAndWait called
# them refused and returned at once, so a gate used twice quickly lost step with its script (measured in game; why is
# open: research log 2026-12-22). All there are in the 207 Skyrim object graphs that convert (Open in 90, Close in 57,
# Activate in 1). In our graphs they have a name of their own, "Both" like the rest, and the converted scripts ask
# Skyrim:Compat.Anim for it (papyrus.py).
SCRIPT_EVENTS = {"open": "S2SOpen", "close": "S2SClose", "activate": "S2SActivate"}


class Known(NamedTuple):
    actions: Set[str]                                       # lower case, as the lists ignore it
    states: Set[str]
    events: Dict[str, str]                                  # name -> kind ("Both", "Graph Event", ...)


def known(read: Callable[[str], Optional[bytes]]) -> Known:
    """The game's own lists (read: archive key -> bytes)."""
    def text(name):
        data = read(TABLES + name)
        if not data:
            raise ValueError(f"{TABLES + name} not found in the game's files")
        return data.decode("utf-8", "replace")

    def tags(name):
        return {n.lower() for n in re.findall(r"<name>([^<]+)</name>", text(name))}
    events = {n.lower(): k for n, k in re.findall(r"<name0>([^<]+)</name0>\s*<name1>([^<]*)</name1>", text(EVENTS))}
    return Known(tags(ACTIONS), tags(STATES), events)


def held(clip: Dict) -> bool:
    """Every frame the same pose: it does not matter whether it loops."""
    return bool(np.allclose(clip["t"], clip["t"][:1]) and np.allclose(clip["q"], clip["q"][:1]))


def settle(sf: Dict, k: Known) -> None:
    """Rename (in place) the tags the game would play the wrong way: a list is global and says how its tags play, so a
    moving loop is <tag>_Loop and a move played once whose name is one of Starfield's looping tags <tag>_Once. The events
    of SCRIPT_EVENTS get their own names on the links (one a clip of the object sends itself keeps its own as well)."""
    sent = {e.lower() for c in sf["clips"] for _f, e in c["events"]}
    links = []
    for a, b, p in sf["graph"]["links"]:
        own = SCRIPT_EVENTS.get(p["event"].lower())
        links += [(a, b, p)] if not own or p["event"].lower() in sent else []
        links += [(a, b, dict(p, event=own))] if own else []
    sf["graph"]["links"] = links
    used = {c["tag"].lower() for c in sf["clips"]}
    for c in sf["clips"]:
        if held(c):
            continue
        old, low = c["tag"], c["tag"].lower()
        suffix = "_Loop" if c["loop"] and low not in k.states else "_Once" if not c["loop"] and low in k.states else ""
        if not suffix:
            continue
        new, n = old + suffix, 2
        while new.lower() in used:
            new, n = f"{old}{suffix}{n}", n + 1
        used.add(new.lower())
        c["tag"] = new
        for node in sf["graph"]["nodes"]:
            if node.get("tag") == old:
                node["tag"] = new


def missing(sfs: Iterable[Dict], k: Known) -> Tuple[Dict[str, List[str]], List[str]]:
    """({table: names to add}, problems) for converted objects (skyrimobject.starfield, settled)."""
    add: Dict[str, Dict[str, str]] = {ACTIONS: {}, STATES: {}, EVENTS: {}}
    problems = []
    for sf in sfs:
        for c in sf["clips"]:
            if c["tag"].lower() not in k.actions | k.states:
                add[STATES if c["loop"] and not held(c) else ACTIONS].setdefault(c["tag"].lower(), c["tag"])
        names = [p["event"] for _a, _b, p in sf["graph"]["links"]] + [e for c in sf["clips"] for _f, e in c["events"]]
        names += [e for n in sf["graph"]["nodes"] for e in n.get("enter_events") or []]
        for e in names:
            kind = k.events.get(e.lower())
            if kind is None:
                add[EVENTS].setdefault(e.lower(), e)
            elif kind.lower() in NOT_FOR_GRAPHS:
                problems.append(f"{sf['graph']['name']}: Starfield keeps the event {e} for itself ({kind})")
            elif kind.lower() != "both" and e.lower() not in {x.lower() for c in sf["clips"] for _f, x in c["events"]}:
                problems.append(f"{sf['graph']['name']}: a script cannot wait for the event {e} ({kind}): it needs a name "
                                "in animnames.SCRIPT_EVENTS")
    return {t: sorted(v.values(), key=str.lower) for t, v in add.items()}, sorted(set(problems))


def fragment(mod: str, add: Dict[str, List[str]]) -> Dict[str, bytes]:
    """{path under Data: table} for SAM: Fragments\\<mod>\\tables, in the shipped tables' layout."""
    out = {}
    for table, names in add.items():
        if names:
            row = ("\t<entry><name0>{}</name0><name1>Both</name1><name2></name2></entry>\r\n" if table == EVENTS
                   else "\t<entry><name>{}</name></entry>\r\n")
            out[f"{FRAGMENTS}{mod}/tables/{table}"] = (
                "<root>\r\n<table>\r\n" + "".join(row.format(n) for n in names) + "</table>\r\n</root>\r\n").encode("ascii")
    return out
