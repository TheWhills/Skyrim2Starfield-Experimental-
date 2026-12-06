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
from typing import Dict, Tuple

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


def wrapper(template: bytes, new_stem: str, wrapped: str, output: str = "", keep_wrapped: bool = True) -> bytes:
    """A wrapping graph of ours from a vanilla one (Critter_Wrapping_FloaterA): <Name> set to new_stem, the graph ref
    marked "Wrapped Graph" True pointed at `wrapped` (a stem), the blend tree named new_stem.

    Why (verified, 2026-12-03): no Starfield or DLC race points NAM6 at a root graph of its own; new graphs come only
    as race subgraphs (SGNM) that wrap a vanilla one: FloaterARace (Critter_Root + Critter_Wrapping_FloaterA wrapping
    Critter_Strafing), SwimmerARace, SFBGS022_MiniBotARace (Creature_Root + Creature_Strafing_MinibotG_Wrapping).
    Our renamed root (gate 1, first form) left the chicken in its rest pose; a vanilla graph edited under its own name
    still played. Raises ValueError when the template has no wrapped graph ref.

    output: a node (text) of ours put before the template's last node (its merge, the graph's output) and linked into
    the merge where the wrapped graph ref was (Input1), the wrapped ref moved to a new last merge input. Every vanilla
    wrapper keeps its wrapped ref on the path to the output (MiniBot's: merge -> switch -> wrapped ref, its own
    additive state machine and blend tree beside it; verified, SFBGS050 - Main.ba2); our first form left it unlinked and
    both test chickens froze (2026-12-03), but with stale / missing CK tables, so that is unresolved. Our ref first
    with the wrapped ref after it: our copy's gaits drive the chicken, the wrapped graph still blended in (supported,
    2026-12-06). keep_wrapped False leaves the wrapped ref out of the merge (take-over test). Used for gate 1's
    inline / reference tests (docs/spikes/dragon-flight.md)."""
    text = template.decode("utf-8")
    if output:
        spans = top_nodes(text)
        ref = next((i + 1 for i, (s, e) in enumerate(spans)
                    if "NT_GRAPH_REF" in text[s:e] and "<value>Wrapped Graph</value>" in text[s:e]
                    and re.search(r"Wrapped Graph</value> </prop>\s*<prop> <type>\d+</type> <value>True", text[s:e])),
                   None)
        ms, me = spans[-1]
        if ref is None or "NT_MERGE_NODE" not in text[ms:me]:
            raise ValueError("the template is not a wrapped graph ref merged in a last merge node")
        new_index = len(spans)                     # 1-based index of the inserted node: right before the merge
        merge, n = re.subn(r"(<link>\s*<node>)" + str(ref) + r"(</node>)",
                           lambda m: m.group(1) + str(new_index) + m.group(2), text[ms:me], count=1)
        if n != 1:
            raise ValueError(f"the merge does not link node {ref}")
        ids = [int(x) for x in re.findall(r"<(?:input|output)> <name>[^<]*</name> <id>(\d+)</id>", merge)]
        count = len(re.findall(r"<input> <name>", merge))
        last = merge.rindex("</input>") + len("</input>")
        nl = "\r\n" if "\r\n" in merge else "\n"
        extra = (f"{nl}\t<input> <name>input{count + 1}</name> <id>{max(ids) + 1}</id> <idx>{count}</idx>{nl}{nl}"
                 f"\t\t<link>{nl}\t\t\t<node>{ref}</node> <output>0</output> <hidden>False</hidden>{nl}"
                 f"\t\t</link>{nl} </input>")
        if keep_wrapped:
            merge = merge[:last] + extra + merge[last:]
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "s2s/" + new_stem + "/output"))
        node = re.sub(r"<guid>[^<]*</guid>", f"<guid>{guid}</guid>", output, count=1)
        if not node.endswith("\n"):
            node += "\r\n"
        text = text[:ms] + node + merge + text[me:]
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

