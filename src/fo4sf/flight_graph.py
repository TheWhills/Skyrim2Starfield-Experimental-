"""Skyrim's flight blends inside a copy of Starfield's flyer graph (dragon-flight spike, step 3).

Skyrim's DragonBehavior (BHR_Flight_Default_Cruise, read 2026-12-09, verified from dragonbehavior.hkx) flies on
full-pose blends: the flap (MTFastForward_Flap) blended with MTBankRight / MTBankLeft by TurnDeltaDamped, the climb and
dive sets the same way, and FlightPitchBlend choosing between level, climb and dive; the glide likewise.

Starfield's Creature_Flying (read 2026-12-09, verified) flies one forward clip (RunForward, or SoarForward while
bUseSoaring) and lays its turning, leaning and pitch over it as additive layers: LeanRight on TurnDeltaSmoothed,
PitchUp / PitchDown on VerticalDirection, merged onto the locomotion. The dragon's additive slots hold the rest pose
(a full Skyrim pose added broke the wings, owner, 2026-12-08), so those layers add nothing.

bank_pitch_tree builds Skyrim's form from vanilla nodes of the same graph: three bank blends (copies of the lean
blend, TurnDeltaSmoothed) for dive, level and climb, and a pitch blend over them (a copy of the "Up and Down" blend,
VerticalDirection), inside one embedded blend tree. replace_animation_nodes puts that tree where the forward clip was,
so no node index of the graph changes. Which variable the flight AI drives how is read from the vanilla graph, not
known from the game's code: the result is to be judged in game.
"""
import math
import re
import uuid
from typing import Callable, Dict, List, Sequence, Tuple

from fo4sf import graph_fork as G


def _graph_body(node: str) -> Tuple[int, int]:
    """(start, end) of the text between a node's own <graph> line and its matching </graph>."""
    m = re.search(r"^<graph>\r?\n", node, re.M)
    if not m:
        raise ValueError("node has no embedded graph")
    depth, pos = 0, m.start()
    for line in node[m.start():].splitlines(keepends=True):
        s = line.strip()
        if s == "<graph>":
            depth += 1
        elif s == "</graph>":
            depth -= 1
            if depth == 0:
                return m.end(), pos
        pos += len(line)
    raise ValueError("unclosed <graph>")


def node_at(data: bytes, path: Sequence[int]) -> str:
    """The text of the node at path: 0-based indices, the first among the top-level nodes, each next one among the
    nodes of the previous node's embedded graph (Creature_Flying [20, 24]: Pathing's lean blend)."""
    text = data.decode("utf-8")
    for depth, k in enumerate(path):
        spans = G.top_nodes(text)
        if not 0 <= k < len(spans):
            raise ValueError(f"path {list(path)}: no node {k} at depth {depth} ({len(spans)} there)")
        text = text[spans[k][0]:spans[k][1]]
        if depth < len(path) - 1:
            s, e = _graph_body(text)
            text = text[s:e]
    return text


def _with_guid(node: str, guid: str) -> str:
    return re.sub(r"<guid>[^<]*</guid>", "<guid>" + guid + "</guid>", node, count=1)


def relinked(node: str, targets: Sequence[int]) -> str:
    """node with its inputs' links pointed, in order, at targets (1-based node indices of its graph)."""
    links = list(re.finditer(r"(<link>\s*<node>)(\d+)(</node>)", node))
    if len(links) != len(targets):
        raise ValueError(f"node has {len(links)} links, {len(targets)} targets given")
    out, pos = [], 0
    for m, t in zip(links, targets):
        out.append(node[pos:m.start(2)] + str(int(t)))
        pos = m.end(2)
    return "".join(out) + node[pos:]


def with_curves(node: str, curves: Sequence[Sequence[Tuple[float, float]]]) -> str:
    """A blend node with its inputs' weight curves replaced: per input, (range 0..1, weight) points in order."""
    blocks = list(re.finditer(r"([ \t]*)<blendInput>.*?</blendInput>(\r?\n)", node, re.S))
    if len(blocks) != len(curves):
        raise ValueError(f"node has {len(blocks)} blend curves, {len(curves)} given")
    out, pos = [], 0
    for m, points in zip(blocks, curves):
        ind, nl = m.group(1), m.group(2)
        out.append(node[pos:m.start()] + f"{ind}<blendInput>{nl}" + "".join(
            f"{ind}\t<point><Range>{x:.8g}</Range><Weight>{w:.8g}</Weight></point>{nl}" for x, w in points)
            + f"{ind}</blendInput>{nl}")
        pos = m.end()
    return "".join(out) + node[pos:]


def pitch_curves(steps: int = 8) -> List[List[Tuple[float, float]]]:
    """Skyrim's pitch blend as curves over VerticalDirection (-1..1) for the inputs dive / level / climb.

    Skyrim (dragonbehavior.hkx, verified 2026-12-14): FlightPitchBlendTarget = fabs(MoveDirZ), the sine of the path's
    angle, and its flap / glide blends go straight from level (weight 0) to climb / dive (weight 1). Starfield's
    AnimationVerticalDirectionChannel (Starfield.exe +0xB959D0, verified) gives clamp(angle * -2 / pi, -1, 1), the
    angle over 90 degrees. So the weight is sin(90 deg * |VerticalDirection|). The vanilla "Up and Down" blend, which
    step 3 copied as it was, only switches at -0.854 and 0.6875 (77 degrees down, 62 up)."""
    xs = [k / (2 * steps) for k in range(2 * steps + 1)]
    s = [math.sin(math.pi / 2 * (2 * x - 1)) for x in xs]
    r = lambda v: round(v, 6)  # noqa: E731
    return [[(x, r(max(0.0, -v))) for x, v in zip(xs, s)], [(x, r(1 - abs(v))) for x, v in zip(xs, s)],
            [(x, r(max(0.0, v))) for x, v in zip(xs, s)]]


def edit_at(data: bytes, path: Sequence[int], edit: Callable[[str], str]) -> bytes:
    """data with the node at path (node_at) replaced by edit(its text)."""
    text = data.decode("utf-8")
    at, part = 0, text
    for depth, k in enumerate(path):
        spans = G.top_nodes(part)
        if not 0 <= k < len(spans):
            raise ValueError(f"path {list(path)}: no node {k} at depth {depth} ({len(spans)} there)")
        at, part = at + spans[k][0], part[spans[k][0]:spans[k][1]]
        if depth < len(path) - 1:
            s, e = _graph_body(part)
            at, part = at + s, part[s:e]
    return (text[:at] + edit(part) + text[at + len(part):]).encode("utf-8")


def animation(template: str, tag: str, guid: str) -> str:
    """An animation node playing tag unmirrored, every other property the template's (Sync System, crops...)."""
    return _with_guid(G.set_prop(G.set_prop(template, "TagName", tag), "Mirror", "False"), guid)


def bank_pitch_tree(anim: str, bank: str, pitch: str, sets: Sequence[Sequence[str]], name: str, seed: str,
                    nl: str = "\r\n") -> str:
    """An NT_BLEND_TREE_EMBEDDED node: for each of sets ((right, centre, left) tags for the pitch blend's inputs in
    order, dive / level / climb for Creature_Flying's DownFull / Middle / UpFull) three animation nodes (copies of
    anim) and a bank blend (a copy of bank, three inputs in the same right / centre / left order), then the pitch blend
    (a copy of pitch, one input per set, on Skyrim's curves: pitch_curves) last, as the tree's output. guids are uuid5
    of seed, so a rebuild is byte-stable."""
    n_bank = len(re.findall(r"<link>", bank))
    n_pitch = len(re.findall(r"<link>", pitch))
    if n_bank != 3:
        raise ValueError(f"the bank blend has {n_bank} inputs, not 3 (right, centre, left)")
    if n_pitch != len(sets):
        raise ValueError(f"the pitch blend has {n_pitch} inputs, {len(sets)} sets given")
    gid = iter(str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{seed}/{i}")) for i in range(10 ** 6))
    nodes: List[str] = []
    outs = []
    for tags in sets:
        if len(tags) != 3:
            raise ValueError(f"set {tags!r} is not (right, centre, left)")
        first = len(nodes) + 1
        nodes += [animation(anim, t, next(gid)) for t in tags]
        nodes.append(_with_guid(relinked(bank, [first, first + 1, first + 2]), next(gid)))
        outs.append(len(nodes))
    nodes.append(_with_guid(with_curves(relinked(pitch, outs), pitch_curves()), next(gid)))
    inner = "".join(n if n.endswith("\n") else n + nl for n in nodes)
    return G.embed_blend_tree(name, inner, next(gid), nl)


def leaning_tree(tree: str, parts: Sequence[str], name: str, seed: str, nl: str = "\r\n") -> str:
    """tree with Starfield's additive pitch over it, as Locomotion has it: parts = copies of the PitchDown and PitchUp
    clips, their blend (Down, Up) and the merge node (base, additive)."""
    down, up, blend, merge = parts
    for node, n, what in ((blend, 2, "additive pitch blend"), (merge, 2, "merge")):
        if len(re.findall(r"<link>", node)) != n:
            raise ValueError(f"the {what} node has not {n} inputs")
    gid = iter(str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{seed}/{i}")) for i in range(10))
    nodes = [tree, _with_guid(down, next(gid)), _with_guid(up, next(gid)), _with_guid(relinked(blend, [2, 3]), next(gid)),
             _with_guid(relinked(merge, [1, 4]), next(gid))]
    return G.embed_blend_tree(name, "".join(n if n.endswith("\n") else n + nl for n in nodes), next(gid), nl)


def _animation_spans(text: str):
    """[(start, end)] of every NT_ANIMATION_NODE block at any depth (they hold no nested nodes)."""
    out = []
    for m in re.finditer(r"<node_type>NT_ANIMATION_NODE</node_type>", text):
        s = max(text.rfind("\n<node>\r\n", 0, m.start()), text.rfind("\n<node>\n", 0, m.start())) + 1
        e = text.find("</node>", m.end())
        e = text.find("\n", e) + 1
        out.append((s, e))
    return out


def replace_animation_nodes(data: bytes, tag: str, make: Callable[[str], str]) -> Tuple[bytes, int]:
    """(data, count): every animation node (any depth) playing tag unmirrored replaced by make(its text), so the
    graph's node indices and links stay as they are."""
    text = data.decode("utf-8")
    out, pos, count = [], 0, 0
    for s, e in _animation_spans(text):
        block = text[s:e]
        tg = re.search(r"<value>TagName</value> </prop>\s*<prop> <type>\d+</type> <value>([^<]*)<", block)
        mi = re.search(r"<value>Mirror</value> </prop>\s*<prop> <type>\d+</type> <value>([^<]*)<", block)
        if tg and tg.group(1).lower() == tag.lower() and not (mi and mi.group(1) == "True"):
            out.append(text[pos:s] + make(block))
            pos = e
            count += 1
    out.append(text[pos:])
    return "".join(out).encode("utf-8"), count


def blend_tree(anim: str, blend: str, tags: Sequence[str], name: str, seed: str, nl: str = "\r\n") -> str:
    """An NT_BLEND_TREE_EMBEDDED node: one animation node per tag (copies of anim) and a copy of blend over them, in
    order, last (the tree's output). Dragon-flight step 3b: the hover idle as a blend on NPCHeadingOffset of Skyrim's
    MTFlightHoverTurnLeft90 / MTIdle_Hover / MTFlightHoverTurnRight90, in the order of the vanilla turn blend's inputs
    (TurnLeft, Idle, TurnRight)."""
    n = len(re.findall(r"<link>", blend))
    if n != len(tags):
        raise ValueError(f"the blend has {n} inputs, {len(tags)} tags given")
    gid = iter(str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{seed}/{i}")) for i in range(10 ** 6))
    nodes = [animation(anim, t, next(gid)) for t in tags]
    nodes.append(_with_guid(relinked(blend, range(1, len(tags) + 1)), next(gid)))
    inner = "".join(x if x.endswith("\n") else x + nl for x in nodes)
    return G.embed_blend_tree(name, inner, next(gid), nl)


def blend_inputs(blend: str) -> List[Tuple[str, int]]:
    """[(input name, linked node index)] of a node's inputs, in order (one link each)."""
    out = []
    for m in re.finditer(r"<input>(.*?)</input>", blend, re.S):
        name = re.search(r"<name>(.*?)</name>", m.group(1), re.S)
        link = re.search(r"<node>(\d+)</node>", m.group(1))
        if name is None or link is None:
            raise ValueError("an input without a name or a link")
        out.append((name.group(1), int(link.group(1))))
    return out


def state_switch(blend: str, events: Dict[str, Sequence[str]], default: str, guid: str, nl: str = "\n") -> str:
    """An event switch (graph_fork.event_switch) in place of a blend that picks a state by a variable: the same inputs
    linked to the same nodes, each picked by its events ({input name: [events]}), `default` active at start, the
    blend's own Max Blend Time. Skyrim's dragon switches flight and hover by the events its idles send
    (flight_idles); Creature_Flying's Pathing picks them by Speed, so the hover idle announcing FlightHovering kept
    the dragon hovering with nothing to end it (2026-12-15)."""
    ins = blend_inputs(blend)
    names = [n for n, _k in ins]
    if default not in names or set(events) - set(names):
        raise ValueError(f"inputs {names}: default {default!r} / events for {sorted(events)}")
    empty = [n for n in names if not events.get(n)]
    if empty:
        raise ValueError(f"no events select {empty}")
    t = re.search(r"Max Blend Time</value> </prop>\s*<prop> <type>\d</type> <value>([^<]*)</value>", blend)
    return G.event_switch("S2S_FlightStates", [(n, k, n == default, ",".join(events[n])) for n, k in ins], guid, nl,
                          blend=t.group(1) if t else "0")


def flight_graph(vanilla: bytes, new_stem: str, spec: Dict, state_events: Dict[str, Sequence[str]] = None
                 ) -> Tuple[bytes, Dict[str, int]]:
    """(our graph, {tag: animation nodes replaced}): vanilla renamed to new_stem (graph_fork.self_named), then
    * each forward clip named in spec["flight"] ({tag: [[right, centre, left] per pitch input]}) replaced by its
      bank_pitch_tree, the bank and pitch blends copied from the vanilla nodes at spec["bank_blend"] and
      spec["pitch_blend"] (node_at paths);
    * each graph ref at spec["walk_refs"] ({tag: [node paths]}: Creature_Flying_Walk, the flight below 2 m/s and the
      combat walk, which knows no pitch) replaced by the same tree of that tag;
      A walk outside Locomotion (the combat walk) gets no additive pitch there, so spec["additive_pitch"] (the node
      paths of the vanilla PitchDown / PitchUp clips, their blend and the merge that adds it) is put over its tree;
    * the vanilla pitch blend itself kept on its middle input (spec["middle_only"]): beyond 62 degrees up or 77 down it
      leaves the trees for the walk, so a steep climb never showed the climb clip;
    * each clip named in spec["blends"] ({tag: {"blend": node path, "tags": [...]}}) replaced by its blend_tree;
    * spec["states"] ({"switch": node path, "default": input, "inputs": {input name: state}}): the node there (the
      blend picking hover or flight by Speed) becomes a state_switch, each input picked by state_events[state] (the
      events of Skyrim's idles asking for that state, flight_idles.state_events).
    The flight trees are made first; a tag may be replaced once (a key of both is refused), so a tree's own centre
    clip (RunForward in its flap tree, Idle in the hover-turn tree) is not replaced again. Raises ValueError when a
    tag is found nowhere."""
    nl = "\r\n" if b"\r\n" in vanilla else "\n"
    flight, blends = spec.get("flight") or {}, spec.get("blends") or {}
    both = {t.lower() for t in flight} & {t.lower() for t in blends}
    if both:
        raise ValueError(f"{sorted(both)} in both flight and blends")
    data = G.self_named(vanilla, new_stem)
    counts = {}
    jobs, walk = [], []
    if flight:
        bank, pitch = node_at(vanilla, spec["bank_blend"]), node_at(vanilla, spec["pitch_blend"])
        jobs += [(tag, lambda block, k, tag=tag, sets=sets: bank_pitch_tree(
            block, bank, pitch, sets, f"S2S_Flight_{tag}", f"{new_stem}/{tag}/{k}", nl)) for tag, sets in flight.items()]
        for tag, paths in (spec.get("walk_refs") or {}).items():
            anim = next((b for b in (data.decode("utf-8")[s:e] for s, e in _animation_spans(data.decode("utf-8")))
                         if f"<value>{tag}</value>" in b), None)
            if anim is None or tag not in flight:
                raise ValueError(f"walk_refs: {tag} is no flight clip of the graph")
            for k, path in enumerate(paths, 1):
                if "<node_type>NT_GRAPH_REF</node_type>" not in node_at(data, path):
                    raise ValueError(f"walk_refs: the node at {list(path)} is no graph ref")
                tree = bank_pitch_tree(anim, bank, pitch, flight[tag], f"S2S_Flight_Walk_{tag}", f"{new_stem}/walk/{tag}/{k}", nl)
                add = spec.get("additive_pitch")
                if add and list(path[:len(spec["pitch_blend"]) - 1]) != list(spec["pitch_blend"][:-1]):
                    tree = leaning_tree(tree, [node_at(vanilla, q) for q in add], f"S2S_Flight_Lean_{tag}",
                                        f"{new_stem}/lean/{tag}/{k}", nl)
                walk.append((path, tree))
        if spec.get("middle_only"):
            data = edit_at(data, spec["pitch_blend"], lambda n: with_curves(
                n, [[(0.0, float(k == 1)), (1.0, float(k == 1))] for k in range(3)]))
    for tag, b in blends.items():
        blend = node_at(vanilla, b["blend"])
        jobs.append((tag, lambda block, k, tag=tag, blend=blend, tags=b["tags"]: blend_tree(
            block, blend, tags, f"S2S_Blend_{tag}", f"{new_stem}/blend/{tag}/{k}", nl)))
    for tag, build in jobs:
        seen = [0]

        def make(block, build=build, seen=seen):
            seen[0] += 1                               # each copy its own guids
            return build(block, seen[0])
        data, counts[tag] = replace_animation_nodes(data, tag, make)
        if counts[tag] == 0:
            raise ValueError(f"no unmirrored animation node plays {tag}")
    for path, tree in walk:                            # last: their centre clips are the flight tags themselves
        data = edit_at(data, path, lambda _n, tree=tree: tree)
    if walk:
        counts["walk_refs"] = len(walk)
    st = spec.get("states")
    if st:
        ev = {name: list((state_events or {}).get(state) or ()) for name, state in st["inputs"].items()}
        data = edit_at(data, st["switch"], lambda n: state_switch(
            n, ev, st["default"], str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{new_stem}/states")), nl))
        counts["states"] = sum(len(v) for v in ev.values())
    return data, counts


def tags_of(spec: Dict) -> List[str]:
    """Every tag the flight and blend trees of spec play, in order, each once."""
    seen = []
    groups = [t for sets in (spec.get("flight") or {}).values() for t in sets]
    groups += [b["tags"] for b in (spec.get("blends") or {}).values()]
    for tags in groups:
        for t in tags:
            if t not in seen:
                seen.append(t)
    return seen
