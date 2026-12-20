"""Starfield's per-set animation tables (Meshes\\AnimTextData\\<family>\\<set id>.txt) written without the Creation Kit.

A set is one graph with one list of animation folders (a race's subgraph entry: SGNM + SAPT). The Creation Kit's
GenerateAnimInfo run writes a set's tables; the game finds them by the set id. Read 2026-12-14 from the owner's kit
output (S2SStances.esm, S2SCreatures.esm) and Starfield - Animations.ba2, all verified offline:

* set id = H(folders) << 32 | H(graph). H: CRC-32 (reflected 0xEDB88320, start 0, no final xor) of the lower-case,
  backslash path; several folders are joined with "|" in SAPT order. 786 of 786 multi-folder stance sets, 7 of 7
  creature sets; the graph half of all 996 sets.
* AnimationFileData (animfiledata.py): the .af files the set's graph plays.
* AnimationOffsets "V5": "V5\\n", the graph, u32 count of (tag, clip path without extension) pairs, u32 count of clips;
  a clip: path, f32 seconds ((frames - 1) / 30), u64 flags, then counted translation keys (f32 time, x, y, z),
  rotation keys (f32 time, x, y, z, w) and events (f32 time, name). Strings: a length byte counting the NUL.
  - keys: a subset of the Root track, the first frame left out, the last always in; a key is written where a straight
    line from the one before would leave the track by more than two game units (0.028575 m: 221 of 223 vanilla
    creature clips key for key) or 0.3 degrees (slerp: 41 of 42);
  - events: the descriptor's at frame / 30 by name; only AnimObj* and StartAnimatedCamera keep their payload
    ("AnimObjLoad.<object>", "(null)" for none), HitFrame, WeaponFire, AssignVariable ... do not;
  - flags follow the descriptor; taken here from the template's table, whose descriptors ours are copied from.
  All 1868 shipped tables but 32 (NPC_Gun_ZeroG_Wrapping's, a layout not read) come back byte for byte.
* DynamicIdleData: "Version 1", then clip paths without extension (idles played by name: threats, howls).

A converted creature keeps its template's graph and descriptors, so its tables are the template's shipped ones with the
folder moved and the clip data read from our files (retarget_set).
"""
import math
import struct
import zlib
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np

from . import animfiledata

TABLE_DIR = "meshes/animtextdata/"
FILE_DATA, OFFSETS, IDLES = "animationfiledata", "animationoffsets", "dynamicidledata"
FPS = 30.0
MOVE_TOLERANCE = 2 * 0.0142875        # metres: two of Bethesda's game units
TURN_TOLERANCE = 0.3                  # degrees


def norm(path: str) -> str:
    return path.replace("/", "\\").strip("\\").lower()


def path_hash(text: str) -> int:
    """CRC-32 with start 0 and no final xor (zlib's has both as 0xFFFFFFFF)."""
    return zlib.crc32(text.encode("latin-1"), 0xFFFFFFFF) ^ 0xFFFFFFFF


def set_id(graph: str, folders: Sequence[str]) -> int:
    """The number naming a set's tables; graph and folders as the race's SGNM / SAPT write them."""
    if not folders:
        raise ValueError(f"{graph}: a set needs an animation folder")
    return path_hash("|".join(norm(f) for f in folders)) << 32 | path_hash(norm(graph))


def root_set_id(graph: str, folder: str = "") -> int:
    """The number of a race's root-graph table: CRC of graph + "\\" + folder, no folder part in the high half
    (FUN_1422adad0; an empty folder gives CRC(graph), Starfield's 2256628916 = Creature_Root.agx). Verified in game
    2026-12-18: the dragon's hover clip lookup searched 3838532341 = root_set_id(Creature_Root.agx,
    Actors\\S2S\\Dragon\\Animations)."""
    return path_hash(norm(graph + "\\" + folder if folder else graph))


def table_key(family: str, sid: int) -> str:
    """The archive key / relative path of a set's table."""
    return f"{TABLE_DIR}{family}/{sid}.txt"


class ClipData(NamedTuple):
    path: str                                             # without extension
    seconds: float
    flags: int                                            # u64
    moves: Tuple[Tuple[float, ...], ...] = ()             # (time, x, y, z)
    turns: Tuple[Tuple[float, ...], ...] = ()             # (time, x, y, z, w)
    events: Tuple[Tuple[float, str], ...] = ()


class Offsets(NamedTuple):
    graph: str
    tags: List[Tuple[str, str]]                           # (tag, clip path without extension)
    clips: List[ClipData]


def parse_offsets(data: bytes) -> Offsets:
    """An AnimationOffsets table; raises ValueError when it is not a complete V5 one."""
    if data[:3] != b"V5\n":
        raise ValueError(f"not a V5 AnimationOffsets table (starts {data[:8]!r})")
    pos = 3

    def take(fmt):
        nonlocal pos
        v = struct.unpack_from("<" + fmt, data, pos)
        pos += struct.calcsize("<" + fmt)
        return v

    def text():
        nonlocal pos
        n = data[pos]
        s = data[pos + 1:pos + 1 + n]
        if n == 0 or len(s) != n or s[-1] != 0:
            raise ValueError(f"AnimationOffsets: no string at byte {pos}")
        pos += 1 + n
        return s[:-1].decode("latin-1")

    try:
        graph = text()
        tags = [(text(), text()) for _ in range(take("I")[0])]
        clips = []
        for _ in range(take("I")[0]):
            path = text()
            seconds, flags = take("fQ")
            moves = tuple(take("4f") for _ in range(take("I")[0]))
            turns = tuple(take("5f") for _ in range(take("I")[0]))
            events = tuple((take("f")[0], text()) for _ in range(take("I")[0]))
            clips.append(ClipData(path, seconds, flags, moves, turns, events))
    except (struct.error, IndexError) as e:
        raise ValueError(f"AnimationOffsets: ends early at byte {pos}") from e
    if pos != len(data):
        raise ValueError(f"AnimationOffsets: {len(data) - pos} bytes left over")
    return Offsets(graph, tags, clips)


def _text(s: str) -> bytes:
    b = s.encode("latin-1") + b"\0"
    if len(b) > 255:
        raise ValueError(f"AnimationOffsets: string too long for its length byte: {s}")
    return bytes([len(b)]) + b


def offsets_bytes(t: Offsets) -> bytes:
    out = [b"V5\n", _text(t.graph), struct.pack("<I", len(t.tags))]
    for tag, path in t.tags:
        out += [_text(tag), _text(path)]
    out.append(struct.pack("<I", len(t.clips)))
    for c in t.clips:
        out += [_text(c.path), struct.pack("<fQ", c.seconds, c.flags)]
        for keys, fmt in ((c.moves, "<4f"), (c.turns, "<5f")):
            out.append(struct.pack("<I", len(keys)))
            out += [struct.pack(fmt, *k) for k in keys]
        out.append(struct.pack("<I", len(c.events)))
        for time, name in c.events:
            out += [struct.pack("<f", time), _text(name)]
    return b"".join(out)


def parse_idles(data: bytes) -> List[str]:
    """The clip paths of a DynamicIdleData table."""
    lines = data.decode("latin-1").replace("\r\n", "\n").split("\n")
    if lines[0] != "Version 1":
        raise ValueError(f"not a DynamicIdleData table (starts {lines[0]!r})")
    return [ln for ln in lines[1:] if ln]


def idles_bytes(paths: Iterable[str]) -> bytes:
    return "".join(ln + "\n" for ln in ["Version 1", *paths]).encode("latin-1")


# ---- the Root track -> keys

def _move_error(track: np.ndarray, a: int, b: int) -> float:
    t = np.linspace(0.0, 1.0, b - a + 1)[:, None]
    return float(np.linalg.norm(track[a:b + 1] - (track[a] * (1 - t) + track[b] * t), axis=1).max())


def _slerp(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.99999:
        q = a + (b - a) * t[:, None]
    else:
        th = math.acos(min(1.0, d))
        q = (np.sin((1 - t) * th)[:, None] * a + np.sin(t * th)[:, None] * b) / math.sin(th)
    return q / np.linalg.norm(q, axis=1)[:, None]


def _turn_error(track: np.ndarray, a: int, b: int) -> float:
    line = _slerp(track[a], track[b], np.linspace(0.0, 1.0, b - a + 1))
    dot = np.clip(np.abs((track[a:b + 1] * line).sum(axis=1)), 0.0, 1.0)
    return float(np.degrees(2 * np.arccos(dot)).max())


def key_frames(track: np.ndarray, tolerance: float, error: Callable) -> List[int]:
    """The frames kept: from each key, as far as one straight line stays within tolerance; the last frame is in."""
    out, a, last = [], 0, len(track) - 1
    while a < last:
        b = a + 1
        while b < last and error(track, a, b + 1) <= tolerance:
            b += 1
        out.append(b)
        a = b
    return out


def root_keys(moves: Optional[np.ndarray], turns: Optional[np.ndarray]):
    """(translation keys, rotation keys) of a clip from its Root track per frame: metres, quaternions x y z w. A track
    that stays at rest gives none."""
    mk, tk = (), ()
    if moves is not None and len(moves) > 1:
        m = np.asarray(moves, float)
        if np.abs(m).max() > 1e-4:
            mk = tuple((f / FPS, *map(float, m[f])) for f in key_frames(m, MOVE_TOLERANCE, _move_error))
    if turns is not None and len(turns) > 1:
        q = np.asarray(turns, float)
        q = q / np.linalg.norm(q, axis=1)[:, None]
        if np.abs(q[:, :3]).max() > 1e-4:
            tk = tuple((f / FPS, *map(float, q[f])) for f in key_frames(q, TURN_TOLERANCE, _turn_error))
    return mk, tk


# ---- a creature's tables from its template's

class OwnClip(NamedTuple):
    """A clip of ours as the tables need it: the file stem as written, its frame count, its descriptor's events
    ((frame, name, payload), agx.read_descriptor) and what gives its Root track, (metres, quaternions) per frame,
    called only for the clips the offsets table holds (None: the clip stays in place)."""
    stem: str
    frames: int
    events: Sequence[Tuple[int, str, str]] = ()
    root: Optional[Callable[[], Tuple[Optional[np.ndarray], Optional[np.ndarray]]]] = None


PAYLOAD_EVENTS = ("animobjload", "animobjdraw", "animobjhide", "animobjunequip", "animobjunequipall",
                  "startanimatedcamera")


def clip_events(events, template: Sequence[Tuple[float, str]] = ()) -> Tuple[Tuple[float, str], ...]:
    """The table's events of a descriptor's, by time. template: the events of the template's clip, whose spelling
    (weaponSwing for the descriptor's WeaponSwing) and order within a frame are kept."""
    spelling = {}
    for _time, name in template:
        spelling.setdefault(name.lower(), (len(spelling), name))
    out = []
    for frame, name, payload in events:
        if name.lower() in PAYLOAD_EVENTS:
            name = f"{name}.{payload or '(null)'}"
        rank, name = spelling.get(name.lower(), (len(spelling), name))
        out.append((frame, rank, name))
    return tuple((frame / FPS, name) for frame, _rank, name in sorted(out, key=lambda e: e[:2]))


def _split(path: str) -> Tuple[str, str]:
    folder, _sep, name = path.replace("/", "\\").rpartition("\\")
    return folder, name


# the flags of a ranged clip's line in AnimationOffsets (SwimmerA / OctopedeA FireSingle_*: 0x400000, verified
# 2026-12-14; attacks add 0x10 - 0xB0)
NEW_CLIP_FLAGS = 0x400000
# a melee attack clip's line: FlyerA's MeleeAttack_Head01 / Claw01 0x400030 (power attacks 0x4000B0; what 0x10 / 0x20
# mean is unresolved). Given to a clip added for one of HIT_EVENTS: Starfield's attack picker reads its hit time and
# reach from the clip's HitFrame (FUN_141d3e850, agent M)
ATTACK_CLIP_FLAGS = 0x400030
HIT_EVENTS = ("HitFrame",)


def retarget_set(graph: str, folders: Sequence[str], old_prefix: str, new_prefix: str, own: Dict[str, OwnClip],
                 read: Callable[[str], Optional[bytes]], also: Iterable[str] = (),
                 same_graph: Iterable[str] = (), timed: Iterable[str] = (),
                 timed_events: Iterable[str] = ()) -> Tuple[Dict[str, bytes], Dict]:
    """({relative path: table bytes}, report) for one of our race's sets. graph / folders: its SGNM and SAPT (ours);
    old_prefix / new_prefix: the template's and our folder (Actors\\FlyerA, Actors\\S2S\\Dragon); own: our clips by
    lower-case path without extension; read: a shipped file by its key, None when there is none.

    A clip listed in the template's folder is ours at the same relative path, and left out when we have no such file.
    Added to the file list: our clips of `also` (tags only a graph of ours plays, which the kit does not follow) and of
    `same_graph` (stems the graph plays in other creatures' sets: the kit lists them when the folder has the file).
    ({}, report) when the set would hold none of our clips (a template's furniture, as the kit leaves it out); raises
    ValueError when the game ships no tables for the template's set (a graph of ours: the kit has to make them)."""
    old, new = norm(old_prefix) + "\\", norm(new_prefix) + "\\"

    def moved(path, back=False):
        p = norm(path)
        src, dst = (new, old) if back else (old, new)
        return dst + p[len(src):] if p.startswith(src) else p

    def ours(path):
        """(our path with the file's own spelling, clip) for a template path; (None, None) when we have no file."""
        p = moved(path)
        clip = own.get(p)
        if clip is not None:
            return _split(p)[0] + "\\" + clip.stem, clip
        return (None, None) if norm(path).startswith(old) else (path, None)

    sid = set_id(graph, folders)
    template = set_id(graph, [moved(f, back=True) for f in folders])
    rep = {"set": str(sid), "template_set": str(template), "graph": _split(graph)[1], "folders": list(folders)}
    shipped = read(table_key(FILE_DATA, template))
    if shipped is None:
        raise ValueError(f"the game ships no tables for {_split(graph)[1]} over "
                         f"{', '.join(moved(f, back=True) for f in folders)}")
    files, dropped, mine = [], [], 0
    for line in animfiledata.parse(shipped).paths:
        if not line.lower().endswith(".af"):
            files.append(line)
            continue
        path, clip = ours(line[:-3])
        mine += clip is not None
        if path is None:
            dropped.append(_split(line)[1])
        else:
            files.append(path + ".af")
    if not mine:
        rep["skipped"] = "none of our clips"
        return {}, rep
    have = {norm(f) for f in files}
    added, added_clips = [], []
    for stem in [*also, *sorted(same_graph)]:
        for folder in folders:
            clip = own.get(norm(folder) + "\\" + stem.lower())
            if clip is None:
                continue
            line = norm(folder) + "\\" + clip.stem + ".af"
            if norm(line) not in have:
                have.add(norm(line))
                files.append(line)
                added.append(clip.stem)
                added_clips.append((norm(folder) + "\\" + clip.stem, clip))
            break
    out = {table_key(FILE_DATA, sid): animfiledata.Table(["3", "1"], str(sid), files, "\n").to_bytes()}
    rep.update(clips=len(files), clips_added=added, clips_left_out=dropped)

    data = read(table_key(OFFSETS, template))
    if data is not None:
        t = parse_offsets(data)
        tags = [(tag, ours(path)[0]) for tag, path in t.tags]
        clips, lost = [], []
        for c in t.clips:
            path, clip = ours(c.path)
            if path is None:
                lost.append(_split(c.path)[1])
                continue
            if clip is not None:
                moves, turns = root_keys(*clip.root()) if clip.root else ((), ())
                c = ClipData(path, (clip.frames - 1) / FPS, c.flags, moves, turns,
                             clip_events(clip.events, c.events))
            clips.append(c)
        timed_added = []
        listed = {norm(c.path) for c in clips}
        want = {s.lower() for s in timed}
        by_event = {e.lower() for e in timed_events}
        for path, clip in added_clips:              # `timed`: clips of ours the template never listed whose events the
            # engine must read (the dragon's FireSingle_Mouth1): tag and timing, as vanilla lists SwimmerA's (0x400000,
            # WeaponFire); `timed_events`: also any such clip carrying one of these events (the flight-state events)
            named = clip.stem.lower() in want or any(n.lower() in by_event for _f, n, _p in clip.events)
            if not named or norm(path) in listed:
                continue
            tags.append((clip.stem, path))
            # its own travel too: Starfield's landing / hover path builders end the path the clip's travel short of
            # the point (FUN_140eb0340, FUN_140eac9a0), so a landing clip without move keys lands on the target itself
            moves, turns = root_keys(*clip.root()) if clip.root else ((), ())
            hits = any(n.lower() in {h.lower() for h in HIT_EVENTS} for _f, n, _p in clip.events)
            clips.append(ClipData(path, (clip.frames - 1) / FPS, ATTACK_CLIP_FLAGS if hits else NEW_CLIP_FLAGS,
                                  moves, turns, clip_events(clip.events)))
            timed_added.append(clip.stem)
        out[table_key(OFFSETS, sid)] = offsets_bytes(Offsets(t.graph, [x for x in tags if x[1]], clips))
        rep.update(offset_clips=len(clips), offset_clips_left_out=lost, offset_clips_added=timed_added)
    data = read(table_key(IDLES, template))
    if data is not None:
        idles = [p for p in (ours(x)[0] for x in parse_idles(data)) if p]
        if idles:
            out[table_key(IDLES, sid)] = idles_bytes(idles)
        rep["idles"] = len(idles)
    return out, rep


def graph_stems(graph: str, sets: Iterable[int], read: Callable[[str], Optional[bytes]]) -> set:
    """The clip stems (lower case) any shipped set of this graph lists; sets: every shipped set id."""
    low, out = path_hash(norm(graph)), set()
    for sid in sets:
        if sid & 0xFFFFFFFF != low:
            continue
        data = read(table_key(FILE_DATA, sid))
        if data is None:
            continue
        out |= {_split(p)[1][:-3].lower() for p in animfiledata.parse(data).paths if p.lower().endswith(".af")}
    return out
