"""Starfield's ClipGeneratorData tables (Meshes\\AnimTextData\\ClipGeneratorData\\<CRC of the graph path>.txt).

They fill the clip name map the game looks a clip up in, by graph (FUN_1422b5e20 / FUN_1422bd130, agent trace
report6, 2026-12-18): the AnimEventInfo result (a clip generator name) must be listed here before the set's
AnimationOffsets data is read; the first file loaded for a graph wins, so ours overrides the shipped one under its
own name. Layout (all 45 shipped files are V4, each read byte for byte with this, 2026-12-20): "V4\\n", the graph
(length byte + text + NUL), u32 count, then per clip: its name, its animation name (both length-prefixed), 14 bytes
(f32 speed, then 10 bytes: 971 of 1066 shipped entries 1.0 and zeros), u32 event count and per event its name
(length-prefixed) and 5 bytes (all 248 shipped: f32 0.0 and a byte 1 - Skyrim's relative-to-end trigger, supported:
AttackEnd on every melee attack clip, LadderEnd, Done ...). An entry's tail is everything after its two names. parse
refuses a file it cannot account for byte for byte instead of guessing."""
import struct
from typing import List, NamedTuple, Sequence, Tuple

DIR = "meshes/animtextdata/clipgeneratordata/"
PLAIN_TAIL = struct.pack("<f", 1.0) + bytes(14)


class Table(NamedTuple):
    graph: str
    clips: List[Tuple[str, str, bytes]]          # (name, animation name, tail: 18 bytes + its events)


def _text(d: bytes, o: int) -> Tuple[str, int]:
    n = d[o]
    return d[o + 1:o + n].rstrip(b"\0").decode("latin-1"), o + 1 + n


def _put(s: str) -> bytes:
    b = s.encode("latin-1") + b"\0"
    if len(b) > 255:
        raise ValueError(f"ClipGeneratorData: string too long for its length byte: {s}")
    return bytes([len(b)]) + b


def parse(data: bytes) -> Table:
    if not data.startswith(b"V4\n"):
        raise ValueError("ClipGeneratorData: not V4")
    graph, o = _text(data, 3)
    (n,) = struct.unpack_from("<I", data, o)
    o += 4
    clips = []
    try:
        for _ in range(n):
            name, o = _text(data, o)
            anim, o = _text(data, o)
            start = o
            (k,) = struct.unpack_from("<I", data, o + 14)
            o += 18
            for _e in range(k):
                _ev, o = _text(data, o)
                o += 5
            clips.append((name, anim, data[start:o]))
    except (IndexError, struct.error):
        o = -1
    if o != len(data):
        raise ValueError(f"ClipGeneratorData {graph}: entries this reader does not know (read to {o} of {len(data)} bytes)")
    return Table(graph, clips)


def to_bytes(t: Table) -> bytes:
    out = [b"V4\n", _put(t.graph), struct.pack("<I", len(t.clips))]
    for name, anim, tail in t.clips:
        out += [_put(name), _put(anim), tail]
    return b"".join(out)


def with_clips(t: Table, names: Sequence[str], tail: bytes = PLAIN_TAIL) -> Tuple[Table, List[str]]:
    """t with an entry (name = animation name, the given tail: plain = speed 1, no events) for each name it lacks;
    (table, added)."""
    have = {c[0].lower() for c in t.clips}
    added = [n for n in dict.fromkeys(names) if n.lower() not in have]
    return Table(t.graph, list(t.clips) + [(n, n, tail) for n in added]), added


def attack_tail(t: Table) -> bytes:
    """The tail of the table's first melee attack entry (one carrying an AttackEnd event: vanilla's attack clips),
    for clips of ours that serve as attacks; PLAIN_TAIL when it has none."""
    for name, _a, tail in t.clips:
        if name.lower().startswith("meleeattack") and b"AttackEnd\0" in tail:
            return tail
    return PLAIN_TAIL
