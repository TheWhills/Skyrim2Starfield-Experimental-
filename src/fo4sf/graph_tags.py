"""The clip tags a creature's animation graphs can ask for, and a stand-in clip for each one the creature lacks.

A graph that switches into a branch whose clip tag the creature has no clip for plays nothing and never leaves: the
branch's way out (FlinchEnd, ActionEnd, AttackEnd ...) is sent when its clip ends. Verified 2026-12-15 on the dragon
(docs/spikes/dragon-flight.md): Creature_Flinches picks Flinch_* tags by body part and direction, FlyerA has no such
clips, the dragon froze in the air until `sae FlinchEnd` freed it. So every tag a creature's graphs can reach must
answer to a clip: the creature's own nearest clip of the same kind stands in (a flinch borrows a hit or a stagger).

Tags are read from an .agx (fo4sf.agx_write's layout): animation nodes (TagName), random animation and impact
selector tables (Tag Name, Forward / Left / Right / Back Tag Name), ragdoll get-ups (Anim Tag). Graph references
(NT_GRAPH_REF, Graph Ref) are followed by the caller. A switch's "Prefix" tag alteration (Relaxed_ / Ready_) is a
descriptor <prefix> the engine falls back from, so tags are compared without it; an "Enumerate Tag" random node asks
for <tag>01, <tag>02 ..., so any tag starting with it answers.
"""
import re
import xml.etree.ElementTree as ET
from typing import Dict, Iterable, List, Optional, Set, Tuple

TAG_PROPS = ("TagName", "Tag Name", "Anim Tag")
NOT_CLIPS = {"none", ""}                   # an empty tag cell the kit writes as "None"
TAG_COLUMNS = ("Tag Name", "Anim Tag")          # a column header ending in one of these names a tag


def _rows(sheet):
    for row in sheet.findall("row"):
        yield [p.findtext("value") for p in row.findall("prop")]


def requested(data: bytes) -> Tuple[Set[str], Set[str], Set[str]]:
    """(tags, enumerated tag stems, referenced graphs) of one graph file."""
    root = ET.fromstring(data.decode("utf-8-sig", "replace"))
    tags, enum, refs = set(), set(), set()
    for node in root.iter("node"):
        sheets = node.findall("property_sheet")
        if not sheets:
            continue
        props = {}
        for vals in _rows(sheets[0]):
            if len(vals) >= 2 and vals[0]:
                props[vals[0]] = vals[1] or ""
        if props.get("Graph Ref"):
            refs.add(props["Graph Ref"])
        enumerate_tag = props.get("Enumerate Tag") == "True"
        for k in TAG_PROPS:
            if props.get(k):
                tags.add(props[k])
        for sheet in sheets[1:]:
            heads = [c.findtext("header") or "" for c in sheet.findall("column")]
            cols = [i for i, h in enumerate(heads) if h.endswith(TAG_COLUMNS)]
            for vals in _rows(sheet):
                for i in cols:
                    if i < len(vals) and vals[i]:
                        (enum if enumerate_tag else tags).add(vals[i])
    return tags, enum, refs


def reachable(start: Iterable[str], read) -> Tuple[Set[str], Set[str], List[str]]:
    """(tags, enumerated stems, graphs read) from the named graphs and every graph they reference. read(graph name)
    gives the file's bytes or None (a graph the game does not ship is skipped)."""
    tags, enum, seen, todo = set(), set(), [], list(start)
    done = set()
    while todo:
        name = todo.pop(0)
        if name.lower() in done:
            continue
        done.add(name.lower())
        data = read(name)
        if data is None:
            continue
        seen.append(name)
        t, e, refs = requested(data)
        tags |= t
        enum |= e
        todo += sorted(refs)
    return tags, enum, seen


_PART = {"head": "head", "leftarm": "arms", "rightarm": "arms", "leftleg": "legs", "rightleg": "legs",
         "torso": "torso"}


def _side(tag: str) -> Optional[str]:
    t = tag.lower()
    for word, side in (("left", "left"), ("right", "right"), ("back", "backward"), ("forward", "forward")):
        if word in t:
            return side
    return None


def candidates(tag: str) -> List[str]:
    """Stand-in tags for `tag`, best first, as lower-case names or "<prefix>*" for any tag starting with it."""
    t = tag.lower()
    m = re.match(r"flinch_([a-z]+?)(\d*)$", t)
    if m or t.startswith("flinch"):
        part = _PART.get(m.group(1)) if m else None
        return (["recoil01", "recoil02"] + ([f"criticalhit_{part}"] if part else [])
                + ["criticalhit_torso", "criticalhit*", "staggerbackwardsmall", "staggerforward", "stagger*"])
    if "dodge" in t or "evade" in t:
        side = _side(t)
        return ([f"stagger{side}"] if side else []) + ["staggerbackwardsmall", "stagger*"]
    if t.startswith("meleeattackpower"):
        return ["meleeattackpower*", "meleeattack*"]
    if t.startswith("meleeattack"):
        return ["meleeattack*"]
    if t.startswith("firesingle"):
        return ["firesingle*"]
    if t.startswith("death"):
        return ["death*"]
    if t.startswith("getup"):
        return ["getup*"]
    if t.startswith("stagger"):
        side = _side(t)
        return ([f"stagger{side}*"] if side else []) + ["stagger*"]
    if t.startswith("criticalhit"):
        return ["criticalhit*", "stagger*"]
    m = re.match(r"run(forward|backward|left|right)(_start|_stop)?$", t)
    if m:                                   # running a way it only walks
        return ["walk" + m.group(1) + (m.group(2) or ""), "walk" + m.group(1), "runforward" + (m.group(2) or ""),
                "runforward"]
    m = re.match(r"(.+?)_?(start|stop|end|enter|exit)$", t)
    if m:                                   # a start / stop of a move: the move itself
        return [m.group(1), m.group(1) + "*"]
    return []


def stand_ins(wanted: Iterable[str], enum: Iterable[str], have: Iterable[str]) -> Tuple[Dict[str, str], List[str]]:
    """({missing tag: the creature's tag standing in}, [missing tags with none]). have: the creature's tags."""
    real = {}
    for h in have:
        real.setdefault(h.lower(), h)
    stems = sorted(real)
    out, none = {}, []
    for tag in sorted(set(wanted), key=str.lower):
        if tag.lower() in real or tag.lower() in NOT_CLIPS:
            continue
        pick = None
        for c in candidates(tag):
            if c.endswith("*"):
                pick = next((real[s] for s in stems if s.startswith(c[:-1])), None)
            else:
                pick = real.get(c)
            if pick:
                break
        if pick:
            out[tag] = pick
        else:
            none.append(tag)
    for stem in sorted(set(enum), key=str.lower):
        if not any(s.startswith(stem.lower()) for s in stems):
            pick = next((v for c in candidates(stem) for v in
                         ([real[s] for s in stems if s.startswith(c[:-1])][:1] if c.endswith("*")
                          else [real[c]] if c in real else [])), None)
            if pick:
                out[stem + "01"] = pick
            else:
                none.append(stem + "01")
    return out, none
