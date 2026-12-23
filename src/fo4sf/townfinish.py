"""The last step of a town build, on the finished plugin (2026-12-23, docs/quests/README.md): what quests need of a town and
the town writer leaves out. Every FormID stays, nothing is converted again.

keep_loaded  Skyrim marks what a quest, script or package names as persistent (record flag 0x400, the cell's children group
             8): it exists while its cell is away. The town writer places it as a temporary reference (group 9), and in
             Starfield a script property that names it is then empty ("<nullptr form> ... is not the right type", 2026-12-22).
             The same references move into group 8 with the flag. Interior cells only: outdoors a persistent reference
             belongs in the world's own cell and changes the cell index.
set_marks    not a face preset (0x4 cleared, as the town writer does in its copies), and essential (0x2), unique (0x20) and protected (0x800) of our people, exactly as Skyrim has them. The three bits
             of ACBS mean the same in both games (Starfield.esm: Sarah Morgan 0x400000b3, 1,027 unique people).
give_roles   the town writer copies (overrides) each person it places from S2SFaceTest.esm, S2SGuards.esm ... to add their
             schedule and factions. Such a copy goes; the same packages and factions come from a role (alias) in a quest of
             the town's own that starts with the game, as Starfield's quests do it (ALFR, ALFC, ALPC). Why: loading a save
             reads changed records again file by file, in an order that differs at every start of the game; a person whose
             record is in two files can be set up before it is complete, and the game crashes (Starfield.exe+1921965,
             docs/ai/research-log.md, 2026-12-23).

HEDR counts records and groups: a group that comes or goes changes it.
"""
import struct
from typing import Dict, Iterable, List, Set, Tuple

from . import esm_patch, fo4land

PERSISTENT, COMPRESSED = 0x400, 0x40000
ESSENTIAL, UNIQUE, PROTECTED = 0x2, 0x20, 0x800
MARKS = ESSENTIAL | UNIQUE | PROTECTED
PRESET = 0x4                                                  # ACBS: one of the character creation's faces
FACE = "S2SFace_"                                             # face_fit's people: S2SFace_<Skyrim EditorID>
ROLES = 0xFFFF00                                              # the local FormID of a town's quest with the roles
START_WITH_GAME = 0x10011                                     # DNAM flags, as the towns' vendor quests have them
ALIAS = 0x2 | 0x10 | 0x80 | 0x200 | 0x1000                    # may be empty, dead, disabled, reserved elsewhere, destroyed
CHILDREN, HELD, LOOSE = 6, 8, 9                               # group types: a cell's children, persistent, temporary


def _group(head: bytes, body: bytes) -> bytes:
    return head[:4] + struct.pack("<I", 24 + len(body)) + head[8:24] + body


def keep_loaded(data: bytes, wanted: Set[int]) -> Tuple[bytes, int, Set[int]]:
    """(new plugin bytes, references moved, wanted ones placed outdoors and left alone). wanted: FormIDs as stored."""
    moved, outdoors, groups = [], set(), 0

    def children(start: int, end: int) -> bytes:
        """A cell's children group, its wanted temporary references among the persistent ones."""
        nonlocal groups
        parts, lifted = [], b""
        for it in fo4land.iter_items(data, start, end):
            if it[0] != "GRUP":
                raise esm_patch.PatchError("a record between a cell's children groups")
            head, body = data[it[1]:it[1] + 24], data[it[1] + 24:it[2]]
            kind = struct.unpack_from("<i", head, 12)[0]
            if kind == LOOSE:
                stay = b""
                for typ, off, flags, fid in fo4land.iter_items(data, it[1] + 24, it[2]):
                    rec = data[off:off + 24 + struct.unpack_from("<I", data, off + 4)[0]]
                    if fid in wanted and typ in (b"REFR", b"ACHR"):
                        lifted += rec[:8] + struct.pack("<I", flags | PERSISTENT) + rec[12:]
                        moved.append(fid)
                    else:
                        stay += rec
                body = stay
            parts.append((kind, head, body))
        if not lifted:
            return data[start:end]
        if not any(k == HELD for k, _h, _b in parts):
            of = next(h for k, h, _b in parts if k == LOOSE)
            parts.insert(0, (HELD, of[:12] + struct.pack("<i", HELD) + of[16:], b""))
            groups += 1
        out = b""
        for kind, head, body in parts:
            if kind == HELD:
                body, lifted = body + lifted, b""
            if kind == LOOSE and not body:
                groups -= 1
                continue
            out += _group(head, body)
        return out

    def walk(start: int, end: int, top: bytes) -> bytes:
        out = []
        for it in fo4land.iter_items(data, start, end):
            if it[0] != "GRUP":
                if top == b"WRLD" and it[3] in wanted and it[0] in (b"REFR", b"ACHR") and not it[2] & PERSISTENT:
                    outdoors.add(it[3])
                out.append(data[it[1]:it[1] + 24 + struct.unpack_from("<I", data, it[1] + 4)[0]])
                continue
            head = data[it[1]:it[1] + 24]
            kind = struct.unpack_from("<i", head, 12)[0]
            under = head[8:12] if kind == 0 else top
            inside = children if kind == CHILDREN and under == b"CELL" else lambda a, b: walk(a, b, under)
            out.append(_group(head, inside(it[1] + 24, it[2])))
        return b"".join(out)

    start = esm_patch.len_tes4(data)
    body = walk(start, len(data), b"")
    if not moved:
        return data, 0, outdoors
    new = bytearray(data[:start] + body)
    count, nxt, _masters = esm_patch.header(data)
    esm_patch._set_hedr(new, count + groups, nxt)
    return bytes(new), len(moved), outdoors


def set_marks(data: bytes, marks: Dict[str, int]) -> Tuple[bytes, int]:
    """(new plugin bytes, people changed). marks: {Skyrim EditorID, lower case: its ACBS flags}; people it does not name
    keep theirs."""
    start, out, changed = esm_patch.len_tes4(data), [], 0
    out.append(data[:start])
    for top in fo4land.iter_items(data, start, len(data)):
        end = top[2] if top[0] == "GRUP" else top[1] + 24 + struct.unpack_from("<I", data, top[1] + 4)[0]
        if top[0] != "GRUP" or top[3] != b"NPC_":
            out.append(data[top[1]:end])
            continue
        recs = []
        for _typ, off, flags, _fid in fo4land.iter_items(data, top[1] + 24, end):
            rec = data[off:off + 24 + struct.unpack_from("<I", data, off + 4)[0]]
            body = bytearray(fo4land.record_data(data, off))
            at, name, acbs = 0, "", None
            while at + 6 <= len(body):
                sig, n = body[at:at + 4], struct.unpack_from("<H", body, at + 4)[0]
                if sig == b"EDID":
                    name = fo4land.zstring(bytes(body[at + 6:at + 6 + n]))
                elif sig == b"ACBS":
                    acbs = at + 6
                    break
                at += 6 + n
            sky = marks.get(name[len(FACE):].lower()) if name.startswith(FACE) else None
            if sky is not None and acbs is not None:
                old = struct.unpack_from("<I", body, acbs)[0]
                new = old & ~(MARKS | PRESET) | sky & MARKS
                if new != old:                                # a compressed record is written plain
                    struct.pack_into("<I", body, acbs, new)
                    rec = rec[:4] + struct.pack("<II", len(body), flags & ~COMPRESSED) + rec[12:24] + bytes(body)
                    changed += 1
            recs.append(rec)
        out.append(_group(data[top[1]:top[1] + 24], b"".join(recs)))
    return b"".join(out), changed


def roles_quest(name: str, fid: int, version: bytes, people: List[Tuple[str, int, List[int], List[int]]]) -> bytes:
    """The QUST record; people: [(name, placed reference, factions, packages)]. Priority 0: what a quest wants of a person
    comes before their day."""
    subs = [(b"EDID", name.encode("latin-1") + b"\0"), (b"DNAM", struct.pack("<II4x", START_WITH_GAME, 0)),
            (b"NEXT", b""), (b"ANAM", struct.pack("<I", len(people)))]
    for i, (who, ref, factions, packages) in enumerate(people):
        subs += [(b"ALST", struct.pack("<I", i)), (b"ALID", who.encode("latin-1") + b"\0"), (b"FNAM", struct.pack("<I", ALIAS)),
                 (b"ALFG", bytes(4)), (b"ALFR", struct.pack("<I", ref))]
        subs += [(b"ALFC", struct.pack("<I", f)) for f in factions] + [(b"ALPC", struct.pack("<I", p)) for p in packages]
        subs += [(b"VTCK", bytes(4)), (b"ALED", b"")]
    body = esm_patch._pack_fields(subs)
    return b"QUST" + struct.pack("<III", len(body), 0, fid) + version + body


def give_roles(data: bytes, plugin: str) -> Tuple[bytes, int, List[str]]:
    """(the town with roles in place of its copies of others' people, how many roles, people left without one). A rank below
    0 means "not a member" and is left out."""
    count, nxt, masters = esm_patch.header(data)
    start, copies, placed, used, version = esm_patch.len_tes4(data), {}, [], set(), bytes(8)

    def look(a, b):
        nonlocal version
        for it in fo4land.iter_items(data, a, b):
            if it[0] == "GRUP":
                look(it[1] + 24, it[2])
                continue
            used.add(it[3])
            if it[0] == b"NPC_" and it[3] >> 24 < masters:
                version = data[it[1] + 16:it[1] + 24]
                subs = [(s, bytes(d)) for s, d in fo4land.iter_subrecords(fo4land.record_data(data, it[1]))]
                copies[it[3]] = (next((fo4land.zstring(d) for s, d in subs if s == b"EDID"), ""),
                                 [struct.unpack_from("<I", d)[0] for s, d in subs if s == b"SNAM" and d[4] < 0x80],
                                 [struct.unpack("<I", d)[0] for s, d in subs if s == b"PKID"])
            elif it[0] == b"ACHR":
                base = next((struct.unpack("<I", bytes(d))[0] for s, d in
                             fo4land.iter_subrecords(fo4land.record_data(data, it[1])) if s == b"NAME"), 0)
                placed.append((it[3], base, bool(it[2] & PERSISTENT)))
    look(start, len(data))
    if not copies:
        return data, 0, []
    fid = masters << 24 | ROLES
    if fid in used:
        raise esm_patch.PatchError(f"{plugin}: {ROLES:06X} is taken")
    people, left = [], []
    for ref, base, held in placed:
        if base in copies:
            name, factions, packages = copies[base]
            if held:
                people.append((f"{name}_{ref & 0xFFFFFF:06X}", ref, factions, packages))
            else:
                left.append(name)
    quest = roles_quest("S2S_Schedules_" + plugin.rpartition(".")[0], fid, version, people)
    out, change, done = [data[:start]], 1 - len(copies), False
    for top in fo4land.iter_items(data, start, len(data)):
        end = top[2] if top[0] == "GRUP" else top[1] + 24 + struct.unpack_from("<I", data, top[1] + 4)[0]
        body = data[top[1]:end]
        if top[0] == "GRUP" and top[3] == b"NPC_":
            stay = b"".join(data[off:off + 24 + struct.unpack_from("<I", data, off + 4)[0]]
                            for _t, off, _f, f in fo4land.iter_items(data, top[1] + 24, end) if f not in copies)
            body = _group(body[:24], stay) if stay else b""
            change -= not stay
        elif top[0] == "GRUP" and top[3] == b"QUST":
            body, done = _group(body[:24], body[24:] + quest), True
        out.append(body)
    if not done:
        out.append(_group(struct.pack("<4sI4siII", b"GRUP", 0, b"QUST", 0, 0, 0), quest))
        change += 1
    new = bytearray(b"".join(out))
    esm_patch._set_hedr(new, count + change, nxt)
    return bytes(new), len(people), left


def skyrim(esm: bytes) -> Tuple[Set[int], Dict[str, int]]:
    """({persistent references}, {person's EditorID, lower case: ACBS flags}) of Skyrim.esm."""
    held, marks = set(), {}

    def walk(start, end):
        for it in fo4land.iter_items(esm, start, end):
            typ, off = it[:2]
            if typ == "GRUP":
                if it[4] or it[3] in (b"CELL", b"WRLD", b"NPC_"):
                    walk(off + 24, it[2])
            elif typ in (b"REFR", b"ACHR"):
                if it[2] & PERSISTENT:
                    held.add(it[3])
            elif typ == b"NPC_":
                d = {}
                for s, v in fo4land.iter_subrecords(fo4land.record_data(esm, off)):
                    d.setdefault(s, v)
                if b"ACBS" in d and b"EDID" in d:
                    marks[fo4land.zstring(bytes(d[b"EDID"])).lower()] = struct.unpack_from("<I", d[b"ACBS"])[0]
    walk(esm_patch.len_tes4(esm), len(esm))
    return held, marks


def ours(source_map: Dict[str, str], plugin: str, masters: int, held: Iterable[int]) -> Set[int]:
    """The town's FormIDs (as stored) of the references Skyrim keeps loaded; source_map: the build's source_map.json."""
    held, out = set(held), set()
    for sky, to in source_map.items():
        fid, _, frm = sky.partition(":")
        local, _, at = to.partition(":")
        if frm.lower() == "skyrim.esm" and at.lower() == plugin.lower() and int(fid, 16) in held:
            out.add(masters << 24 | int(local, 16))
    return out
