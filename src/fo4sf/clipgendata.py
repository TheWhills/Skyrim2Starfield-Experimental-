"""Starfield's ClipGeneratorData tables (Meshes\\AnimTextData\\ClipGeneratorData\\<CRC of the graph path>.txt).

They fill the clip name map the game looks a clip up in, by graph (FUN_1422b5e20 / FUN_1422bd130, agent trace
report6, 2026-12-18): the AnimEventInfo result (a clip generator name) must be listed here before the set's
AnimationOffsets data is read; the first file loaded for a graph wins, so ours overrides the shipped one under its
own name. Layout (all 45 shipped files are V4): "V4\\n", the graph (length byte + text + NUL), u32 count, then per
clip: its name, its animation name (both length-prefixed), f32 speed and 14 bytes (372 shipped entries: 1.0 and
zeros). Some shipped files hold entries with more data than that (not decoded): parse refuses a file it cannot
account for byte for byte instead of guessing."""
import struct
from typing import List, NamedTuple, Sequence, Tuple

DIR = "meshes/animtextdata/clipgeneratordata/"
PLAIN_TAIL = struct.pack("<f", 1.0) + bytes(14)


class Table(NamedTuple):
    graph: str
    clips: List[Tuple[str, str, bytes]]          # (name, animation name, 18-byte tail)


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
            clips.append((name, anim, data[o:o + 18]))
            o += 18
    except IndexError:
        o = -1
    if o != len(data):
        raise ValueError(f"ClipGeneratorData {graph}: entries this reader does not know (read to {o} of {len(data)} bytes)")
    return Table(graph, clips)


def to_bytes(t: Table) -> bytes:
    out = [b"V4\n", _put(t.graph), struct.pack("<I", len(t.clips))]
    for name, anim, tail in t.clips:
        out += [_put(name), _put(anim), tail]
    return b"".join(out)


def with_clips(t: Table, names: Sequence[str]) -> Tuple[Table, List[str]]:
    """t with a plain entry (name = animation name, speed 1) for each name it lacks; (table, added)."""
    have = {c[0].lower() for c in t.clips}
    added = [n for n in dict.fromkeys(names) if n.lower() not in have]
    return Table(t.graph, list(t.clips) + [(n, n, PLAIN_TAIL) for n in added]), added
