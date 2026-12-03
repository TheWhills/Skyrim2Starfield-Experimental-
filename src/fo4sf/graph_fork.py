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


def wrapper(template: bytes, new_stem: str, wrapped: str) -> bytes:
    """A wrapping graph of ours from a vanilla one (Critter_Wrapping_FloaterA): <Name> set to new_stem, the graph ref
    marked "Wrapped Graph" True pointed at `wrapped` (a stem), the blend tree named new_stem.

    Why (verified, 2026-12-03): no Starfield or DLC race points NAM6 at a root graph of its own; new graphs come only
    as race subgraphs (SGNM) that wrap a vanilla one: FloaterARace (Critter_Root + Critter_Wrapping_FloaterA wrapping
    Critter_Strafing), SwimmerARace, SFBGS022_MiniBotARace (Creature_Root + Creature_Strafing_MinibotG_Wrapping).
    Our renamed root (gate 1, first form) left the chicken in its rest pose; a vanilla graph edited under its own name
    still played. Raises ValueError when the template has no wrapped graph ref."""
    text = template.decode("utf-8")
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

