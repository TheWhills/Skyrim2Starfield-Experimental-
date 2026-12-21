"""Our own copies of Starfield animation graphs (.agx): a chain of vanilla graphs copied under new names, the
references between them pointed at the copies, so one race can play a changed graph while every vanilla creature
keeps the original. First use: gate 1 of the dragon-flight spike (docs/spikes/dragon-flight.md), "does the game load
a graph of ours": the chicken's race on renamed copies of CritterRace's chain, with one visible change.

How graphs name each other (read from Starfield's .agx, 2026-11-30, verified on Critter_Root / Critter_NonStrafing /
Critter_NonStrafing_Pathing / Critter_NonStrafing_IdleLocomotion):
* <Name>Data\\Meshes\\AnimTextData\\Tables\\Graphs\\<file>.agx</Name> at the top of each file;
* an NT_GRAPH_REF's "Graph Ref" property: the file name without .agx (Critter_NonStrafing_Pathing);
* an NT_SWAP_GRAPH's "Graph Name" rows: the file name with .agx (Critter_NonStrafing.agx);
* the race: NAM6 (root graph) and SGNM (subgraph) as AnimTextData\\Tables\\Graphs\\<file>.agx.
Only whole <value> elements equal to a chain member's name (either form, any case) are rewritten, as text, so the
rest of the file stays byte-for-byte the vanilla one. A blend tree's own name ("Blend Tree Name" Critter_NonStrafing)
is a <value> too and is renamed with the file; it names nothing outside it (supported).
"""
import re
import uuid
from typing import Optional, Dict, Tuple

GRAPH_DIR = "meshes/animtextdata/tables/graphs/"           # archive keys (lower case)
RECORD_DIR = "AnimTextData\\Tables\\Graphs\\"                 # as RACE NAM6 / SGNM write it
NAME_DIR = "Data\\Meshes\\AnimTextData\\Tables\\Graphs\\"     # as <Name> writes it


def key_of(name: str) -> str:
    """Archive key of a graph name (Critter_Root, Critter_Root.agx or a record path)."""
    return GRAPH_DIR + stem(name).lower() + ".agx"


def stem(name: str) -> str:
    n = name.replace("/", "\\").rsplit("\\", 1)[-1]
    return n[:-4] if n.lower().endswith(".agx") else n


def renamed(data: bytes, mapping: Dict[str, str]) -> Tuple[bytes, int]:
    """(data, count) with <Name> and every <value> naming a key of mapping (stems, any case, with or without .agx)
    replaced by its new stem (keeping the .agx when it had one)."""
    low = {k.lower(): v for k, v in mapping.items()}
    text = data.decode("utf-8")
    count = 0

    def value(m):
        nonlocal count
        v = m.group(2)
        s = v[:-4] if v.lower().endswith(".agx") else v
        new = low.get(s.lower())
        if new is None:
            return m.group(0)
        count += 1
        return m.group(1) + new + v[len(s):] + m.group(3)
    text = re.sub(r"(<value>)([^<]*)(</value>)", value, text)

    def name(m):
        nonlocal count
        s = stem(m.group(2))
        new = low.get(s.lower())
        if new is None:
            return m.group(0)
        count += 1
        return m.group(1) + NAME_DIR + new + ".agx" + m.group(3)
    text = re.sub(r"(<Name>)([^<]*)(</Name>)", name, text, count=1)
    return text.encode("utf-8"), count


def swap_tags(data: bytes, a: str, b: str) -> Tuple[bytes, int]:
    """(data, count) with the animation nodes' TagName values a and b exchanged (the visible change of gate 1)."""
    text = data.decode("utf-8")
    rx = re.compile(r"(<value>TagName</value>\s*</prop>\s*<prop>\s*<type>\d+</type>\s*<value>)([^<]*)(</value>)")
    count = 0

    def sw(m):
        nonlocal count
        v = m.group(2)
        if v not in (a, b):
            return m.group(0)
        count += 1
        return m.group(1) + (b if v == a else a) + m.group(3)
    text = rx.sub(sw, text)
    return text.encode("utf-8"), count


def fork(graphs: Dict[str, bytes], prefix: str) -> Tuple[Dict[str, bytes], Dict[str, str], Dict[str, int]]:
    """({new stem: bytes}, {old stem: new stem}, {new stem: references rewritten}) for a chain of graphs
    ({stem: bytes}), each copied as prefix + its stem, every reference among them pointed at the copies.
    Raises ValueError when a copy names its own old file still (a reference form this module does not know)."""
    mapping = {old: prefix + old for old in graphs}
    out, counts = {}, {}
    for old, data in graphs.items():
        new_data, n = renamed(data, mapping)
        text = new_data.decode("utf-8").lower()
        for o in graphs:
            if re.search(r"[>\\]" + re.escape(o.lower()) + r"(\.agx)?<", text):
                raise ValueError(f"{prefix + old}: still names {o} after the rename")
        out[mapping[old]], counts[mapping[old]] = new_data, n
    return out, mapping, counts


def top_nodes(text: str):
    """[(start, end)] character spans of a graph's top-level <node> blocks (nodes of embedded graphs skipped).
    Links inside nodes write <node>N</node> on one line; a block starts and ends with <node> / </node> alone."""
    out, depth, pos, start = [], 0, 0, None
    for line in text.splitlines(keepends=True):
        s = line.rstrip("\r\n")
        if s.strip() == "<graph>":
            depth += 1
        elif s.strip() == "</graph>":
            depth -= 1
        elif depth == 0 and s == "<node>":
            start = pos
        elif depth == 0 and s == "</node>" and start is not None:
            out.append((start, pos + len(line)))
            start = None
        pos += len(line)
    return out


def node_of(data: bytes, node_type: str) -> str:
    """The first top-level node of node_type in a graph, as text; raises ValueError without one."""
    text = data.decode("utf-8")
    for s, e in top_nodes(text):
        if f"<node_type>{node_type}</node_type>" in text[s:e]:
            return text[s:e]
    raise ValueError(f"no top-level {node_type}")


def set_prop(node: str, prop: str, value: str) -> str:
    """node with its property row `prop` set to value; raises ValueError when the row is missing."""
    rx = re.compile(r"(<value>" + re.escape(prop) + r"</value> </prop>\s*<prop> <type>\d+</type> <value>)([^<]*)(</value>)")
    node, n = rx.subn(lambda m: m.group(1) + value + m.group(3), node, count=1)
    if n != 1:
        raise ValueError(f"no property {prop}")
    return node


def event_switch(name: str, inputs, guid: str, nl: str = "\n", blend: str = "0") -> str:
    """An NT_SWITCH_NODE (text) that picks its input by event, as vanilla's 174 event switches (1stPerson_Movement's
    OnGround / Jumping: Variable Type Event, no variable, Tag Alteration Do Nothing, a second sheet with one row per
    input: name, Def. (the input active at start), SM Evt, Param, Tag, Event List). inputs: [(input name, linked node
    index, default, comma-separated events that select it)]; blend: its Max Blend Time."""
    ins = "".join(f"\t<input> <name>{n}</name> <id>{i + 1}</id> <idx>{i}</idx>{nl}{nl}\t\t<link>{nl}"
                  f"\t\t\t<node>{node}</node> <output>0</output> <hidden>False</hidden>{nl}\t\t</link>{nl} </input>{nl}"
                  for i, (n, node, _d, _e) in enumerate(inputs))

    def row(*cells):
        return (f"\t\t<row>{nl}" + "".join(f"\t\t\t<prop> <type>{t}</type> <value>{v}</value>{li} </prop>{nl}"
                                         for t, v, li in cells) + f"\t\t</row>{nl}")

    sheet1 = (row((2, "Name", ""), (2, name, "")) + row((2, "Variable Name", ""), (0, "", ""))
              + row((2, "Variable Type", ""), (2, "Event", " <listindex>0</listindex>"))
              + row((2, "Max Blend Time", ""), (1, blend, "")) + row((2, "Randomize If Invalid", ""), (3, "False", ""))
              + row((2, "Tag Alteration", ""), (2, "Do Nothing", " <listindex>0</listindex>")))
    cols2 = "".join(f"\t\t<column> <header>{h}</header> <types>{t}</types> </column>{nl}"
                    for h, t in (("", 2), ("Def.", 3), ("SM Evt", 3), ("Param", 0), ("Tag", 2), ("Event List", 2)))
    sheet2 = "".join(row((2, n, ""), (3, str(bool(d)), ""), (3, "False", ""), (0, str(i), ""), (2, "", ""), (2, ev, ""))
                     for i, (n, _node, d, ev) in enumerate(inputs))
    head = "".join(f"\t<{k}>{v}</{k}>{nl}" for k, v in (
        ("node_type", "NT_SWITCH_NODE"), ("noninstanced", "False"), ("name", "Switch"), ("pos_x", 400), ("pos_y", 300),
        ("expanded_pos_x", 400), ("expanded_pos_y", 300), ("use_color_2", "False"), ("user_id", 0),
        ("collapsed", "True"), ("guid", guid)))
    out = f"\t<output> <name>Out</name> <id>{len(inputs) + 1}</id> <idx>0</idx>{nl} </output>{nl}"
    return (f"<node>{nl}{head}{ins}{out}"
            f"\t<property_sheet>{nl}\t\t<num_columns>2</num_columns>{nl}"
            f"\t\t<column> <header>Property</header> <types>5</types> </column>{nl}"
            f"\t\t<column> <header>Value</header> <types>5</types> </column>{nl}{sheet1}\t</property_sheet>{nl}"
            f"\t<property_sheet>{nl}\t\t<num_columns>6</num_columns>{nl}{cols2}{sheet2}\t</property_sheet>{nl}"
            f"</node>{nl}")


def embed_blend_tree(name: str, inner: str, guid: str, nl: str = "\n") -> str:
    """An NT_BLEND_TREE_EMBEDDED node (text) holding `inner` (top-level node texts) as its own graph, laid out as
    MiniBot's AdditiveWheelControl (verified, SFBGS050 - Main.ba2): the node's header, one output, a sheet with its
    Blend Tree Name, then <graph>, <Link_Style>0</Link_Style>, the inner nodes (links count within the inner graph,
    the last node its output), an empty Blend Tree Name sheet and an empty Swap Graph Events sheet, </graph>."""
    def sheet2(value):
        return (f"\t<property_sheet>{nl}\t\t<num_columns>2</num_columns>{nl}"
                f"\t\t<column> <header>Property</header> <types>5</types> </column>{nl}"
                f"\t\t<column> <header>Value</header> <types>5</types> </column>{nl}\t\t<row>{nl}"
                f"\t\t\t<prop> <type>2</type> <value>Blend Tree Name</value> </prop>{nl}"
                f"\t\t\t<prop> <type>2</type> <value>{value}</value> </prop>{nl}\t\t</row>{nl}\t</property_sheet>{nl}")
    head = "".join(f"\t<{k}>{v}</{k}>{nl}" for k, v in (
        ("node_type", "NT_BLEND_TREE_EMBEDDED"), ("noninstanced", "False"), ("name", "Blend Tree Embedded"),
        ("pos_x", 300), ("pos_y", 300), ("expanded_pos_x", 300), ("expanded_pos_y", 300), ("use_color_2", "True"),
        ("user_id", 0), ("collapsed", "False"), ("guid", guid)))
    swap = (f"\t<property_sheet>{nl}\t\t<num_columns>3</num_columns>{nl}"
            f"\t\t<column> <header></header> <types>2</types> </column>{nl}"
            f"\t\t<column> <header>Swap Graph Events</header> <types>2</types> </column>{nl}"
            f"\t\t<column> <header>Blend Time</header> <types>1</types> </column>{nl}\t</property_sheet>{nl}")
    if not inner.endswith("\n"):
        inner += nl
    return (f"<node>{nl}{head}\t<output> <name>Out</name> <id>1</id> <idx>0</idx>{nl} </output>{nl}{sheet2(name)}"
            f"<graph>{nl}<Link_Style>0</Link_Style>{nl}{inner}{sheet2('')}{swap}</graph>{nl}</node>{nl}")


def wrapper(template: bytes, new_stem: str, wrapped: str, output: str = "", keep_wrapped: bool = True,
            switch: bool = False, ours_last: bool = False) -> bytes:
    """A wrapping graph of ours from a vanilla one (Critter_Wrapping_FloaterA): <Name> set to new_stem, the graph ref
    marked "Wrapped Graph" True pointed at `wrapped` (a stem), the blend tree named new_stem.

    Why (verified, 2026-12-03): no Starfield or DLC race points NAM6 at a root graph of its own; new graphs come only
    as race subgraphs (SGNM) that wrap a vanilla one: FloaterARace (Critter_Root + Critter_Wrapping_FloaterA wrapping
    Critter_Strafing), SwimmerARace, SFBGS022_MiniBotARace (Creature_Root + Creature_Strafing_MinibotG_Wrapping).
    Our renamed root (gate 1, first form) left the chicken in its rest pose; a vanilla graph edited under its own name
    still played. Raises ValueError when the template has no wrapped graph ref.

    output: a node (text) of ours put before the template's output merge when that is its last node (FloaterA), else
    after its last node (SwimmerA's merge is node 1), and linked into
    the merge where the wrapped graph ref was (Input1), the wrapped ref moved to a new last merge input. Every vanilla
    wrapper keeps its wrapped ref on the path to the output (MiniBot's: merge -> switch -> wrapped ref, its own
    additive state machine and blend tree beside it; verified, SFBGS050 - Main.ba2); our first form left it unlinked and
    both test chickens froze (2026-12-03), but with stale / missing CK tables, so that is unresolved. Our ref first
    with the wrapped ref after it: our copy's gaits drive the chicken, the wrapped graph still blended in (supported,
    2026-12-06). keep_wrapped False leaves the wrapped ref out of the merge (take-over test): the chicken then walks
    like vanilla, our copy unseen (2026-12-06). switch: our node and the wrapped ref go into an event switch
    (event_switch) whose default input is ours and whose other input waits on an event nothing sends; the switch
    takes the merge's Input1 (the wrapped ref stays on the output path at zero weight). ours_last: the wrapped ref
    keeps Input1 and our node is merged as a new last input (SFBGS050_Player_Revolver_Wrapping's order). Used for
    gate 1's inline / reference tests (docs/spikes/dragon-flight.md)."""
    text = template.decode("utf-8")
    # renames first, on the template alone: our node may hold a graph ref or blend tree names of its own
    rx = re.compile(r"(<value>Graph Ref</value> </prop>\s*<prop> <type>\d+</type> <value>)([^<]*)(</value> </prop>\s*"
                    r"</row>\s*<row>\s*<prop> <type>\d+</type> <value>Wrapped Graph</value> </prop>\s*"
                    r"<prop> <type>\d+</type> <value>True</value>)")
    text, n = rx.subn(lambda m: m.group(1) + wrapped + m.group(3), text)
    if n != 1:
        raise ValueError(f"the template has {n} wrapped graph refs, not 1")
    text = re.sub(r"(<Name>)[^<]*(</Name>)", lambda m: m.group(1) + NAME_DIR + new_stem + ".agx" + m.group(2), text,
                  count=1)
    text = re.sub(r"(<value>Blend Tree Name</value> </prop>\s*<prop> <type>\d+</type> <value>)[^<]*(</value>)",
                  lambda m: m.group(1) + new_stem + m.group(2), text)
    if output:
        spans = top_nodes(text)
        ref = next((i + 1 for i, (s, e) in enumerate(spans)
                    if "NT_GRAPH_REF" in text[s:e] and "<value>Wrapped Graph</value>" in text[s:e]
                    and re.search(r"Wrapped Graph</value> </prop>\s*<prop> <type>\d+</type> <value>True", text[s:e])),
                   None)
        # the output merge: the merge node no other node links (FloaterA's is the last node, SwimmerA's the first)
        linked = {int(x) for s, e in spans for x in re.findall(r"<link>\s*<node>(\d+)</node>", text[s:e])}
        merges = [i for i, (s, e) in enumerate(spans) if "<node_type>NT_MERGE_NODE</node_type>" in text[s:e]
                  and i + 1 not in linked]
        if ref is None or len(merges) != 1:
            raise ValueError("the template is not a wrapped graph ref merged in an output merge node")
        ms, me = spans[merges[0]]
        if merges[0] == len(spans) - 1:
            new_index, at = len(spans), ms         # ours right before the last-node merge (its index moves up one)
        else:
            new_index, at = len(spans) + 1, spans[-1][1]   # ours after the last node: no index of the template moves
        first = new_index + 1 if switch else new_index      # what the merge's Input1 links: the switch, or our node
        if ours_last and not switch:                        # the wrapped ref keeps Input1, ours goes in last
            merge, appended = text[ms:me], new_index
            n = len(re.findall(r"<link>\s*<node>" + str(ref) + "</node>", merge))
        else:
            merge, n = re.subn(r"(<link>\s*<node>)" + str(ref) + r"(</node>)",
                               lambda m: m.group(1) + str(first) + m.group(2), text[ms:me], count=1)
            appended = ref
        if n != 1:
            raise ValueError(f"the merge does not link node {ref}")
        ids = [int(x) for x in re.findall(r"<(?:input|output)> <name>[^<]*</name> <id>(\d+)</id>", merge)]
        count = len(re.findall(r"<input> <name>", merge))
        last = merge.rindex("</input>") + len("</input>")
        nl = "\r\n" if "\r\n" in merge else "\n"
        extra = (f"{nl}\t<input> <name>input{count + 1}</name> <id>{max(ids) + 1}</id> <idx>{count}</idx>{nl}{nl}"
                 f"\t\t<link>{nl}\t\t\t<node>{appended}</node> <output>0</output> <hidden>False</hidden>{nl}"
                 f"\t\t</link>{nl} </input>")
        if (keep_wrapped or ours_last) and not switch:
            merge = merge[:last] + extra + merge[last:]
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "s2s/" + new_stem + "/output"))
        node = re.sub(r"<guid>[^<]*</guid>", f"<guid>{guid}</guid>", output, count=1)
        if not node.endswith("\n"):
            node += "\r\n"
        if switch:
            node += event_switch("S2SOwnGraphSwitch",
                                 [("S2SOwn", new_index, True, "S2S_OwnGraphStart"),
                                  ("S2SVanilla", ref, False, "S2S_VanillaGraphStart")],
                                 str(uuid.uuid5(uuid.NAMESPACE_URL, "s2s/" + new_stem + "/switch")), nl)
        if at == ms:
            text = text[:ms] + node + merge + text[me:]
        else:
            text = text[:ms] + merge + text[me:at] + node + text[at:]   # a span ends with its line end
    return text.encode("utf-8")


TOLINK = "_tolink.txt"


def tolink_key(name: str) -> str:
    """Archive key of a graph's link list: <graph>_tolink.txt beside the .agx."""
    return GRAPH_DIR + stem(name).lower() + TOLINK


def renamed_tolink(data: bytes, mapping: Dict[str, str]) -> Tuple[bytes, int]:
    """(data, count) of a <graph>_tolink.txt with every line naming a key of mapping pointed at its copy.

    The file lists, one per line as <file>.agx, the graphs a root links in at load: vanilla critter_root_tolink.txt is
    "Critter_NonStrafing.agx\\nFurniture.agx\\n", the race's SGNM list (verified, Starfield - Animations.ba2, 25 such
    files; the DLCs ship one with each wrapping graph they add). Gate 1's first copy of Critter_Root had none and the
    chicken stood still (2026-12-01): without it the root never loads its renamed subgraph (supported)."""
    low = {k.lower(): v for k, v in mapping.items()}
    out, count = [], 0
    for line in data.decode("utf-8").splitlines(keepends=True):
        body = line.rstrip("\r\n")
        new = low.get(stem(body).lower()) if body.strip() else None
        if new is not None:
            line = new + ".agx" + line[len(body):]
            count += 1
        out.append(line)
    return "".join(out).encode("utf-8"), count


def record_paths(mapping: Dict[str, str]) -> Dict[str, str]:
    """{old record path, lower case: new record path} for RACE NAM6 / SGNM."""
    return {(RECORD_DIR + old + ".agx").lower(): RECORD_DIR + new + ".agx" for old, new in mapping.items()}



# ---- a branch of our own behind a vanilla graph's rig switch (dragon-flight spike, steps 1 - 3) ---------------------

def add_rig_input(data: bytes, rig_name: str, graph_ref: str, guid: str) -> Tuple[bytes, int]:
    """(data, new node's 1-based index): the graph with one more input on its top-level NT_RIG_SWITCH, named rig_name
    (an animation folder as a race's DNAM / SAPT writes it, Actors\\S2S\\Dragon\\Animations), linked to a new top-level
    NT_GRAPH_REF naming graph_ref, and the matching "Rig Name" row. Every other byte stays the vanilla one, so the
    creatures whose folders the switch already names keep their branch.

    Read from Creature_Flying.agx (2026-12-09, verified): its last top-level node is an NT_RIG_SWITCH whose inputs are
    "" (default) and Actors\\FlyerA / MantaA / SwimmerA\\Animations; links are 1-based sibling indices; a graph ref's
    output 0 feeds its user. In game the dragon (folder Actors\\S2S\\Dragon\\Animations) played the graph behind its
    own input (supported hypothesis, owner's observation, 2026-12-09). Raises ValueError without a rig switch, or
    when rig_name is already an input."""
    text = data.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    spans = top_nodes(text)
    rig = [(s, e) for s, e in spans if "<node_type>NT_RIG_SWITCH</node_type>" in text[s:e]]
    if not rig:
        raise ValueError("no top-level NT_RIG_SWITCH")
    s, e = rig[0]
    node = text[s:e]
    if re.search(r"<input> <name>" + re.escape(rig_name) + r"</name>", node, re.I):
        raise ValueError(f"the rig switch already has an input {rig_name}")
    new_index = len(spans) + 1
    ids = [int(x) for x in re.findall(r"<id>(\d+)</id>", node)]
    idxs = [int(x) for x in re.findall(r"<input> <name>[^<]*</name> <id>\d+</id> <idx>(\d+)</idx>", node)]
    new_in = (f"\t<input> <name>{rig_name}</name> <id>{max(ids) + 1}</id> <idx>{max(idxs) + 1}</idx>{nl}{nl}"
              f"\t\t<link>{nl}\t\t\t<node>{new_index}</node> <output>0</output> <hidden>False</hidden>{nl}"
              f"\t\t</link>{nl} </input>{nl}")
    last_in = node.rfind(" </input>" + nl) + len(" </input>" + nl)
    node = node[:last_in] + new_in + node[last_in:]
    m = re.search(r"<header>Rig Name</header>.*?(\t</property_sheet>)", node, re.S)
    if not m:
        raise ValueError("the rig switch has no Rig Name sheet")
    row = (f"\t\t<row>{nl}\t\t\t<prop> <type>2</type> <value>{rig_name}</value> </prop>{nl}\t\t</row>{nl}")
    node = node[:m.start(1)] + row + node[m.start(1):]
    ref = graph_ref_node(graph_ref, guid, nl)
    last_end = spans[-1][1]
    text = text[:s] + node + text[e:last_end] + ref + text[last_end:] if (s, e) != spans[-1] else \
        text[:s] + node + ref + text[e:]
    return text.encode("utf-8"), new_index


def graph_ref_node(graph_ref: str, guid: str, nl: str = "\r\n") -> str:
    """A top-level NT_GRAPH_REF node naming graph_ref (add_rig_input's layout: two outputs, Graph Ref and Wrapped
    Graph rows), with a trailing newline."""
    return nl.join([
        "<node>", "\t<node_type>NT_GRAPH_REF</node_type>", "\t<noninstanced>False</noninstanced>",
        f"\t<name>{graph_ref}</name>", "\t<pos_x>0</pos_x>", "\t<pos_y>0</pos_y>", "\t<expanded_pos_x>0</expanded_pos_x>",
        "\t<expanded_pos_y>0</expanded_pos_y>", "\t<use_color_2>False</use_color_2>", "\t<user_id>0</user_id>",
        "\t<collapsed>False</collapsed>", f"\t<guid>{guid}</guid>",
        f"\t<output> <name>Out</name> <id>1</id> <idx>0</idx>{nl} </output>",
        f"\t<output> <name>Out</name> <id>2</id> <idx>1</idx>{nl} </output>",
        "\t<property_sheet>", "\t\t<num_columns>2</num_columns>",
        "\t\t<column> <header>Property</header> <types>5</types> </column>",
        "\t\t<column> <header>Value</header> <types>5</types> </column>",
        "\t\t<row>", "\t\t\t<prop> <type>2</type> <value>Graph Ref</value> </prop>",
        f"\t\t\t<prop> <type>2</type> <value>{graph_ref}</value> </prop>", "\t\t</row>",
        "\t\t<row>", "\t\t\t<prop> <type>2</type> <value>Wrapped Graph</value> </prop>",
        "\t\t\t<prop> <type>3</type> <value>False</value> </prop>", "\t\t</row>",
        "\t</property_sheet>", "</node>", ""])


def input_source(data: bytes, node: int, input_name: str) -> int:
    """The 0-based index of the top-level node linked into the input input_name of top-level node `node` (links name
    1-based sibling indices, agx_write's note). Raises ValueError when the input is missing or unlinked."""
    text = data.decode("utf-8")
    spans = top_nodes(text)
    block = text[spans[node][0]:spans[node][1]]
    m = re.search(r"<input> <name>" + re.escape(input_name) + r"</name>.*?</input>", block, re.S)
    if not m:
        raise ValueError(f"node {node} has no input {input_name}")
    link = re.search(r"<node>(\d+)</node>", m.group(0))
    if not link:
        raise ValueError(f"node {node}'s input {input_name} is not linked")
    return int(link.group(1)) - 1


def replace_node(data: bytes, index: int, new: str) -> bytes:
    """The graph with top-level node `index` (0-based) replaced by the node text `new`; every index stays, so every
    link stays valid. The replaced node's own inputs go with it."""
    text = data.decode("utf-8")
    s, e = top_nodes(text)[index]
    return (text[:s] + new + text[e:]).encode("utf-8")


def _own_parts(block: str):
    """(head, nested, tail) of a top-level node block: its embedded graph (from its <graph> line to the matching
    </graph> line) apart from the node's own lines, whose links name this graph's nodes."""
    lines = block.splitlines(keepends=True)
    opens = [i for i, l in enumerate(lines) if l.strip() == "<graph>"]
    if not opens:
        return block, "", ""
    closes = [i for i, l in enumerate(lines) if l.strip() == "</graph>"]
    a, b = opens[0], closes[-1] + 1
    return "".join(lines[:a]), "".join(lines[a:b]), "".join(lines[b:])


_LINK = re.compile(r"<node>(\d+)</node>( <output>)")


EQUIP_GRAPH = "Creature_EquipUnequip"


def equip_merge_body(data: bytes, merge: int) -> Optional[int]:
    """When top-level node `merge` is a Merge node one of whose inputs is a graph ref to Creature_EquipUnequip (the
    vanilla creature roots' "EquipMerge": Creature_Flying's node 3 merges the body, node 14, with that ref, node 2;
    verified, Starfield - Animations.ba2), the 0-based index of its other input - the body. Else None.
    Creature_EquipUnequip answers the draw / sheathe actions: on "Equip" it enters a state sending WeaponDraw and
    ReadyStart, on "Unequip" one sending WeaponSheathe and RelaxedStart. A creature graph without it never finishes a
    weapon draw, and Starfield's combat movement waits for the draw before any flight step (runs 72 / 73)."""
    text = data.decode("utf-8")
    spans = top_nodes(text)
    block = text[spans[merge][0]:spans[merge][1]]
    if "<node_type>NT_MERGE_NODE</node_type>" not in block:
        return None
    ins = links_from(block)
    def is_equip(i):
        b = text[spans[i][0]:spans[i][1]]
        return "<node_type>NT_GRAPH_REF</node_type>" in b and f"<value>{EQUIP_GRAPH}</value>" in b
    equip = [i for i in ins if is_equip(i)]
    body = [i for i in ins if not is_equip(i)]
    return body[0] if len(equip) == 1 and len(body) == 1 else None


def equip_body(data: bytes) -> int:
    """The 0-based index of the body node of a creature graph's one EquipMerge (equip_merge_body), wherever it stands:
    Creature_NonStrafing's merges node 23 under its death, bleed-out and stun switches (verified on the shipped
    Creature_NonStrafing, Creature_Strafing, Creature_Flying, Critter_NonStrafing and Critter_Strafing, 2026-12-21)."""
    found = [x for x in (equip_merge_body(data, i) for i in range(len(top_nodes(data.decode("utf-8")))))
             if x is not None]
    if len(found) != 1:
        raise ValueError(f"{len(found)} merges of a body with {EQUIP_GRAPH}, expected 1")
    return found[0]


def has_rig_input(data: bytes, rig_name: str) -> bool:
    """Whether the graph's rig switch already names this animation folder."""
    return bool(re.search(r"<input> <name>" + re.escape(rig_name) + r"</name>", data.decode("utf-8"), re.I))


def links_from(block: str):
    """0-based indices of the sibling nodes a top-level node block's inputs link to (its embedded graph's skipped)."""
    head, _nested, tail = _own_parts(block)
    return [int(m.group(1)) - 1 for m in _LINK.finditer(head + tail)]


def sinks(data: bytes):
    """0-based indices of the top-level nodes no sibling links to. A shipped blend tree has exactly one: its output
    (Creature_Flying: node 24, its Rig Switch)."""
    text = data.decode("utf-8")
    blocks = [text[s:e] for s, e in top_nodes(text)]
    used = {j for b in blocks for j in links_from(b)}
    return [i for i in range(len(blocks)) if i not in used]


def keep_reachable(data: bytes, output: int) -> Tuple[bytes, list]:
    """The graph with only the top-level nodes `output` reaches through its inputs, links renumbered; and the dropped
    indices. replace_node leaves the replaced node's inputs unlinked; the game then plays nothing for the whole graph
    (B1 bisect 2026-12-16: S2S_Dragon_Flying with EquipMerge swapped for a graph ref kept three nodes no one links to
    and stood in its bind pose with any graph, even Starfield's own Test_Fins, behind the ref)."""
    text = data.decode("utf-8")
    spans = top_nodes(text)
    blocks = [text[s:e] for s, e in spans]
    for (_s0, e0), (s1, _e1) in zip(spans, spans[1:]):
        if text[e0:s1].strip():
            raise ValueError("text between top-level nodes")
    seen, todo = set(), [output]
    while todo:
        i = todo.pop()
        if i in seen:
            continue
        if not 0 <= i < len(blocks):
            raise ValueError(f"link to node {i + 1} outside the graph")
        seen.add(i)
        todo += links_from(blocks[i])
    keep = sorted(seen)
    new_index = {old: k for k, old in enumerate(keep)}

    def relink(part):
        return _LINK.sub(lambda m: f"<node>{new_index[int(m.group(1)) - 1] + 1}</node>{m.group(2)}", part)

    out = []
    for i in keep:
        head, nested, tail = _own_parts(blocks[i])
        out.append(relink(head) + nested + relink(tail))
    gaps = [text[e0:s1] for (_s0, e0), (s1, _e1) in zip(spans, spans[1:])]
    body = (gaps[0] if gaps else "").join(out)
    dropped = [i for i in range(len(blocks)) if i not in seen]
    return (text[:spans[0][0]] + body + text[spans[-1][1]:]).encode("utf-8"), dropped


def self_named(data: bytes, new_stem: str) -> bytes:
    """The graph with its <Name> header naming new_stem's file. A new-named graph whose header still names the vanilla
    file froze in game; with its own name it loaded (dragon-flight spike, header test, 2026-12-09, verified)."""
    text = data.decode("utf-8")
    text, n = re.subn(r"<Name>[^<]*</Name>", lambda m: "<Name>" + NAME_DIR + stem(new_stem) + ".agx</Name>", text,
                      count=1)
    if n != 1:
        raise ValueError("no <Name> header")
    return text.encode("utf-8")


def _animation_nodes(text: str):
    """[(start, end)] spans of every NT_ANIMATION_NODE's property area at any depth (from its node_type line to its
    closing </node>; animation nodes hold no nested nodes)."""
    out = []
    for m in re.finditer(r"<node_type>NT_ANIMATION_NODE</node_type>", text):
        end = text.find("</node>", m.end())
        out.append((m.start(), end if end >= 0 else len(text)))
    return out


def _prop(block: str, prop: str):
    m = re.search(r"<value>" + re.escape(prop) + r"</value> </prop>\s*<prop> <type>\d+</type> <value>([^<]*)</value>",
                  block)
    return None if m is None else m.group(1)


def unmirror(data: bytes, tag: str, new_tag: str) -> Tuple[bytes, int]:
    """(data, count): every animation node playing tag mirrored (Mirror True) set to play new_tag unmirrored.

    Starfield's flyer graph makes its left turns from the right clips mirrored (Creature_Flying.agx, 2026-12-09,
    verified: TurnRight mirrored under the TurnLeft inputs of the NPCHeadingOffset blends, LeanRight under the
    TurnDeltaSmoothed blend's). Skyrim's dragon has its own left clips (MTFlightHoverTurnLeft90, MTBankLeft), which a
    mirrored right clip is not. The unmirrored nodes stay as they are."""
    text = data.decode("utf-8")
    out, pos, count = [], 0, 0
    for s, e in _animation_nodes(text):
        block = text[s:e]
        if (_prop(block, "TagName") or "").lower() == tag.lower() and (_prop(block, "Mirror") or "") == "True":
            block = set_prop(set_prop(block, "TagName", new_tag), "Mirror", "False")
            count += 1
        out.append(text[pos:s] + block)
        pos = e
    out.append(text[pos:])
    return "".join(out).encode("utf-8"), count
