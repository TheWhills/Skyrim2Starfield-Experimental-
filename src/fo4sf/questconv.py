"""A Skyrim quest as Starfield records: stages, objectives, aliases, scripts, dialogue (docs/quests/README.md).

What differs between the games, and the rule for it:

* Dialogue. Skyrim has a tree (branch -> topic -> answers -> next topics), Starfield has scenes. Each top-level branch
  becomes a scene: the player's line, the NPC's answer, then (when the answer offers topics) a player-choice action
  with one entry per topic. An answer reached by a choice that offers topics itself starts a scene of its own (TSCE).
* Conditions. CTDA is the same 32 bytes and most functions keep their number (skyrim_conditions.json: the numbers
  that do the same job in both). A number that means something else in Starfield is never copied: the condition is
  rewritten, or the line it guards is left out and reported.
* References. A converted record keeps its Skyrim.esm local FormID, so a rebuild never moves it; records Skyrim does
  not have (player lines, scenes) get one from a hash of their key, above Skyrim.esm's range. What other plugins of
  ours already hold (people, containers) is found through the town builds' maps (Targets).
* Anything that cannot be carried over is written down in `notes`, never dropped silently.
"""
import json
import os
import re
import struct
import zlib
from typing import Dict, Iterator, List, Optional, Tuple

from . import fo4land, papyrus, skyrimdialog, vmad

SF = "Starfield.esm"
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "skyrim_conditions.json"), encoding="utf-8") as _fh:
    CONDITIONS = {int(k): v for k, v in json.load(_fh).items()}
# records both games' engines know by the same number: player, player reference, gold / credits, the clock
SAME = {0x7, 0x14, 0xF, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A}
PLAYER, PLAYER_REF = 0x7, 0x14
NEW_FIRST, NEW_LAST = 0x200000, 0xFFEFFF                 # Skyrim.esm ends below 0x110000
GET_IS_ID, GET_IS_ALIAS, GET_IS_VOICE, ITEM_COUNT, IN_CONTAINER = 72, 566, 426, 47, 624
WHO_SPEAKS = {GET_IS_ID, GET_IS_ALIAS, GET_IS_VOICE}
# Skyrim actor value number -> Starfield's record (verified in Starfield.esm: names Health 2D4, CarryWeight 2DC ...)
ACTOR_VALUES = {24: 0x2D4, 26: 0x2D5, 32: 0x2DC}
# a player condition of its own in Skyrim, the plain function run on the player in Starfield
ON_PLAYER = {131: 70, 130: 69, 132: 71}                  # GetPCIsSex, GetPCIsRace, GetPCInFaction
QUEST_TYPES = {1: 0x475FA, 2: 0x475FD, 3: 0x475FD, 4: 0x475FD, 5: 0x475FD, 10: 0x475FD, 6: 0x475F8}
SIDE_QUEST = 0x47600
START_ENABLED = 0x11                                     # Start Game Enabled + Starts Enabled
OPTIONAL, REF_IN = 0x2, 0x8000
MARKER = "S2SCheckMarker"                                # an empty quest of test builds: quest_check.py tells by it that
                                                          # a save was really loaded
NOTE_TEMPLATE = 0x06A028                                 # NH_NathanielLetter: a readable paper note
# what an item becomes in Starfield, which has no INGR, SLGM or SCRL (counted: 0 in Starfield.esm)
ITEMS = {b"MISC": b"MISC", b"KEYM": b"KEYM", b"SLGM": b"MISC", b"ALCH": b"ALCH", b"INGR": b"ALCH", b"WEAP": b"WEAP",
         b"ARMO": b"ARMO", b"AMMO": b"AMMO", b"SCRL": None}
# a plain item of Starfield's to copy where no plugin built has the item yet: its looks stay, name / value / weight change
ITEM_TEMPLATES = {b"MISC": 0x00000A, b"KEYM": 0x005ED6, b"ALCH": 0x003A1F}  # Digipick, a keycard, an onion
BASE_ITEM = {b"WEAP": b"CNAM", b"ARMO": b"TNAM"}         # an enchanted item names the plain one it is made from


def z(text: str) -> bytes:
    return text.encode("utf-8", "replace") + b"\0"


def u32(v: int) -> bytes:
    return struct.pack("<I", v & 0xFFFFFFFF)


class Source:
    """Skyrim.esm, indexed once: records by FormID, a topic's answers, a quest's branches and topics, its strings."""
    TYPES = {b"QUST", b"DLBR", b"DIAL", b"INFO", b"NPC_", b"VTYP", b"BOOK", b"GLOB", b"KYWD", b"FACT", b"REFR", b"ACHR",
             b"ACTI", b"FURN", b"LVLI"} | set(ITEMS)

    def __init__(self, esm: str, strings: Optional[Dict[str, Dict[int, str]]] = None):
        self.plugin = fo4land.Plugin(esm)
        self.strings = strings or {}
        self.where: Dict[int, Tuple[bytes, int]] = {}
        self.infos: Dict[int, List[int]] = {}
        self.branches: Dict[int, List[int]] = {}
        self.topics: Dict[int, List[int]] = {}
        self._cache: Dict[int, List] = {}
        b = self.plugin.buf

        def walk(start, end, topic):
            for it in fo4land.iter_items(b, start, end):
                if it[0] == "GRUP":
                    walk(it[1] + 24, it[2], struct.unpack("<I", it[3])[0] if it[4] == 7 else topic)
                elif it[0] in self.TYPES:
                    self.where[it[3]] = (it[0], it[1])
                    if it[0] == b"INFO":
                        self.infos.setdefault(topic, []).append(it[3])
        walk(self.plugin.body, len(b), 0)
        for fid, (t, _o) in self.where.items():
            if t in (b"DLBR", b"DIAL"):
                q = self.field(fid, b"QNAM")
                if q:
                    (self.branches if t == b"DLBR" else self.topics).setdefault(
                        struct.unpack("<I", q[:4])[0], []).append(fid)

    def subs(self, fid: int) -> List[Tuple[bytes, bytes]]:
        if fid not in self._cache:
            t = self.where.get(fid)
            self._cache[fid] = [] if t is None else [
                (s, bytes(d)) for s, d in fo4land.iter_subrecords(fo4land.record_data(self.plugin.buf, t[1]))]
        return self._cache[fid]

    def field(self, fid: int, sig: bytes) -> Optional[bytes]:
        return next((d for s, d in self.subs(fid) if s == sig), None)

    def link(self, fid: int, sig: bytes) -> int:
        d = self.field(fid, sig)
        return struct.unpack("<I", d[:4])[0] if d and len(d) >= 4 else 0

    def type(self, fid: int) -> bytes:
        return self.where.get(fid, (b"", 0))[0]

    def edid(self, fid: int) -> str:
        d = self.field(fid, b"EDID")
        return fo4land.zstring(d) if d else ""

    def with_objectives(self) -> List[str]:
        """The editor IDs of every quest the player's journal can show."""
        return [self.edid(f) for f, (t, _o) in self.where.items() if t == b"QUST" and self.field(f, b"QOBJ") is not None]

    def text(self, table: str, d: Optional[bytes]) -> str:
        """A localized field: table "strings" (names), "dlstrings" (books, journal), "ilstrings" (spoken lines)."""
        if not d:
            return ""
        if len(d) == 4 and table in self.strings:
            return self.strings[table].get(struct.unpack("<I", d)[0], "")
        return fo4land.zstring(d)


class Targets:
    """Where Skyrim's people and things are in the plugins already built. refs: {Skyrim local FormID: (plugin, local)}
    of placed references; actors: {NPC EditorID: (plugin, local)} of placed people; bases: {NPC EditorID: (plugin,
    local)} of their NPC_; voices: {NPC EditorID: Starfield voice type}; persistent: the placed (plugin, local) that are
    always loaded; items: {item EditorID, lower case: (plugin, local, Starfield record type)}."""

    def __init__(self, refs=None, actors=None, bases=None, voices=None, persistent=None, items=None):
        self.refs, self.actors, self.bases = refs or {}, actors or {}, bases or {}
        self.voices, self.persistent, self.items = voices or {}, persistent or set(), items or {}


class Converter:
    """One plugin. masters: every plugin that may be referred to, in load order; `used` says which were."""

    def __init__(self, src: Source, targets: Targets, masters: List[str],
                 script_names: Optional[Dict[str, set]] = None):
        self.src, self.targets, self.masters = src, targets, masters
        self.script_names = script_names                  # {script that compiled: its functions}, lower case; None: all
        self.used = {SF}
        self.renamed = lambda script: set()               # properties whose name changes (papyrus.Library.taken)
        self.asleep = False                               # a test build: no quest starts by itself
        self.notes: List[str] = []
        self.records: List[Tuple[bytes, int, list]] = []  # (type, FormID, subs)
        self.children: Dict[int, Tuple[int, list]] = {}
        self.scripts: set = set()                         # Skyrim script names the records attach
        self.voices: List[Dict] = []                      # {npc, voice_type, info, number, sound}
        self.ids: Dict[int, str] = {}
        self.done: Dict[int, bool] = {}
        self.placed_refs: Dict[int, int] = {}             # Skyrim references this plugin places itself (questobjects)

    # --- FormIDs ---
    def note(self, text: str):
        if text not in self.notes:
            self.notes.append(text)

    def own(self, local: int) -> int:
        return len(self.masters) << 24 | local

    def other(self, at: Tuple[str, int]) -> int:
        self.used.add(at[0])
        return self.masters.index(at[0]) << 24 | at[1]

    def new_id(self, key: str) -> int:
        n = NEW_FIRST + zlib.crc32(key.encode("utf-8")) % (NEW_LAST - NEW_FIRST + 1)
        while self.ids.get(n, key) != key:
            n = n + 1 if n < NEW_LAST else NEW_FIRST
        self.ids[n] = key
        return self.own(n)

    def ref(self, fid: int, quests: set = frozenset()) -> Optional[int]:
        """The Starfield FormID for a Skyrim one, converting a simple record on the way; None: nothing there yet."""
        if fid == 0:
            return 0
        if fid in SAME:
            return fid
        t = self.src.type(fid)
        if fid in self.placed_refs:
            return self.placed_refs[fid]
        if t in (b"REFR", b"ACHR"):
            if fid in self.targets.refs:
                return self.other(self.targets.refs[fid])
            npc = self.src.edid(self.src.link(fid, b"NAME")) if t == b"ACHR" else ""
            return self.other(self.targets.actors[npc]) if npc in self.targets.actors else None
        if t == b"NPC_":
            at = self.targets.bases.get(self.src.edid(fid))
            return self.other(at) if at else None
        if t == b"QUST":
            return self.own(fid) if fid in quests or fid in self.done else None
        if t in ITEMS:
            return self.item(fid)
        return self.own(fid) if self.simple(fid) else None

    def marker(self):
        self.records.append((b"QUST", self.new_id(MARKER), [
            (b"EDID", z(MARKER)), (b"DNAM", bytes(12)), (b"NEXT", b""), (b"ANAM", bytes(4))]))

    def item(self, fid: int, listed: bool = False) -> Optional[int]:
        """An item: the one a plugin already built has (its model, its body), an enchanted one's plain form, else a
        copy of a plain Starfield item under Skyrim's name. listed: in a levelled list any record type will do; a
        script's property only takes its own (the first bows were made MISC)."""
        t, e = self.src.type(fid), self.src.edid(fid)
        at = self.targets.items.get(e.lower())
        if at and (listed or at[2] == ITEMS[t]):
            return self.other(at[:2])
        base = self.src.link(fid, BASE_ITEM[t]) if t in BASE_ITEM else 0
        if base and base != fid and self.src.type(base) == t:
            got = self.item(base, listed)
            if got:
                self.note(f"item {self.src.edid(base)}: also stands for its enchanted forms, enchantments are not converted yet")
            return got
        made = ITEMS[t]
        if made not in ITEM_TEMPLATES:
            return None
        if fid not in self.done:
            self.done[fid] = True
            self.records.append((made, self.own(fid), [(b"EDID", z("Skyrim_" + e)), ("item", fid)]))
            self.note(f"item {e}: no plugin built has it; it looks like a plain Starfield item for now")
        return self.own(fid)

    def item_fields(self, fid: int) -> Dict[bytes, bytes]:
        """What a copied template takes from Skyrim's item: name, value, weight."""
        t, data = self.src.type(fid), self.src.field(fid, b"DATA") or b""
        name = z(self.src.text("strings", self.src.field(fid, b"FULL")))
        if ITEMS[t] == b"ALCH":                           # weight and value lie apart there
            if t == b"INGR":
                value, weight = data[:4], data[4:8]
            else:
                value, weight = (self.src.field(fid, b"ENIT") or b"")[:4], data[:4]
            return {b"FULL": name, b"DATA": weight.ljust(4, b"\0"), b"ENIT": value.ljust(4, b"\0")}
        return {b"FULL": name, b"DATA": data[:8].ljust(8, b"\0")}

    def levelled(self, fid: int) -> bool:
        """A levelled list with every entry there is something for; False when that is none."""
        e, subs = self.src.edid(fid), self.src.subs(fid)
        self.done[fid] = True                             # a list may come back to itself
        rows, lost = [], 0
        for s, d in subs:
            if s != b"LVLO":
                continue
            level, what, count = struct.unpack("<HxxIHxx", d[:12])
            new = self.item(what, True) if self.src.type(what) in ITEMS and what not in SAME else self.ref(what)
            if new:
                rows.append((b"LVLO", struct.pack("<HxxIHBx", level, new, count, 0)))
            else:
                lost += 1
        if lost:
            self.note(f"list {e}: {lost} of its {lost + len(rows)} entries are not converted yet")
        if lost and not rows:                             # some are empty in Skyrim too: those stay so
            self.done[fid] = False
            return False
        chance = (self.src.field(fid, b"LVLD") or b"\0")[0]
        flags = (self.src.field(fid, b"LVLF") or b"\0")[0] & 0x7
        glob = self.ref(self.src.link(fid, b"LVLG"))
        self.records.append((b"LVLI", self.own(fid), [
            (b"EDID", z("Skyrim_" + e)), (b"OBND", bytes(24)), (b"ODTY", bytes(4)), (b"LVLD", struct.pack("<f", chance)),
            (b"LVLM", b"\0"), (b"LVLF", struct.pack("<H", flags))] + ([(b"LVLG", u32(glob))] if glob else [])
            + [(b"LLCT", bytes([len(rows)]))] + rows + [(b"FLLD", u32(1))]))
        return True

    def simple(self, fid: int) -> bool:
        """Records with nothing but a name and a number, made on demand under their own FormID."""
        if fid in self.done:
            return self.done[fid]
        t, e = self.src.type(fid), self.src.edid(fid)
        if t == b"LVLI":
            return self.levelled(fid)
        name = [(b"EDID", z("Skyrim_" + e))]
        if t == b"GLOB":
            self.records.append((t, self.own(fid), name + [(b"FLTV", self.src.field(fid, b"FLTV") or bytes(4))]))
        elif t == b"KYWD":
            self.records.append((t, self.own(fid), name + [(b"CNAM", b"\xff\xff\xff\xff"), (b"TNAM", bytes(4)),
                                                           (b"FNAM", bytes(4))]))
        elif t == b"FACT":
            self.records.append((t, self.own(fid), name + [
                (b"DATA", bytes(4)), (b"CRVA", b"\1\1" + bytes(22)), (b"VENV", bytes.fromhex("000018000000000001000100"))]))
            self.note(f"faction {e}: membership works, its relations to other factions are not converted")
        elif t == b"BOOK":
            self.records.append((t, self.own(fid), name + [("note", fid)]))
        else:
            self.done[fid] = False
            return False
        self.done[fid] = True
        return True

    def book_text(self, fid: int) -> Tuple[str, str]:
        text = self.src.text("dlstrings", self.src.field(fid, b"DESC"))
        text = re.sub(r"\[pagebreak\]", "\n", text, flags=re.I)
        text = re.sub(r"<br\s*/?>|</p>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", "", text).replace("\r\n", "\n").replace("\r", "\n")
        return self.src.text("strings", self.src.field(fid, b"FULL")), re.sub(r"\n{3,}", "\n\n", text).strip()

    # --- conditions ---
    def conditions(self, subs, quest: "Quest", what: str, player_line: bool = False) -> Optional[List[Tuple[bytes, bytes]]]:
        """The record's CTDA (and CIS1 / CIS2) for Starfield; None when one that must hold cannot be asked there.
        player_line: the conditions of the same answer as seen from the player's line (the player is the subject
        there: who speaks is left out, subject and target change places)."""
        rows: List[List] = []
        for s, d in subs:
            if s == b"CTDA":
                rows.append([bytes(d)])
            elif s in (b"CIS1", b"CIS2") and rows:
                rows[-1].append((s, d))
        out, group, lost = [], [], []
        for row in rows:
            is_or = bool(row[0][0] & 1)
            c, why = self.condition(row[0], quest, player_line)
            if c is None and why:
                lost.append(why)
            elif c is not None:
                group.append([(b"CTDA", c)] + row[1:])
            if is_or:
                continue
            if lost and not group:
                self.note(f"{what}: left out, its condition cannot be asked in Starfield yet: {'; '.join(lost)}")
                return None
            for w in lost:
                self.note(f"{what}: one way to meet its conditions is missing: {w}")
            if group:                                     # the last of an OR group ends it
                last = group[-1][0][1]
                group[-1][0] = (b"CTDA", bytes([last[0] & ~1]) + last[1:])
            out += [x for g in group for x in g]
            group, lost = [], []
        for w in lost:
            self.note(f"{what}: one way to meet its conditions is missing: {w}")
        if lost and not group:
            return None
        return out + [x for g in group for x in g]

    def condition(self, d: bytes, quest: "Quest", player_line: bool) -> Tuple[Optional[bytes], str]:
        d = d + b"\xff" * max(0, 32 - len(d)) if len(d) < 32 else d
        op, = struct.unpack_from("<B", d)
        value, = struct.unpack_from("<I", d, 4)
        func, pad, p1, p2, run_on, ref, p3 = struct.unpack_from("<HHIIIIi", d, 8)
        if player_line and func in WHO_SPEAKS and run_on == 0:
            return None, ""
        if func in ON_PLAYER:
            func, run_on, ref, p3 = ON_PLAYER[func], 2, PLAYER_REF, -1
        if func == IN_CONTAINER and run_on == 5 and p1 == PLAYER_REF:
            # "this alias's item is on the player": GetInContainer is asked nowhere in Starfield.esm; its item count is
            item = quest.created.get(p3)
            if item:
                new = self.ref(item)
                if new is None:
                    return None, f"the item {self.src.edid(item)} is not converted"
                if op >> 5 == 0 and not op & 4:           # == 1 -> > 0, == 0 stays
                    op = (op & 0x1F) | (0x40 if struct.unpack("<f", u32(value))[0] else 0)
                    value = 0
                return struct.pack("<B3xIHHIIIIi", op, value, ITEM_COUNT, pad, new, 0, 2, PLAYER_REF, -1), ""
        if func == GET_IS_ID and run_on == 0 and p1 in quest.unique:
            func, p1, p2 = GET_IS_ALIAS, quest.unique[p1], 0
        row = CONDITIONS.get(func)
        if row is None:
            return None, f"function {func} means something else in Starfield"
        args = []
        for kind, p in zip(row[1:], (p1, p2)):
            if kind == "form":
                new = self.ref(p, {quest.fid})
                if new is None:
                    return None, f"{row[0]}({self.src.edid(p) or format(p, '06X')}): not converted"
                args.append(new)
            elif kind == "av":
                if p not in ACTOR_VALUES:
                    return None, f"{row[0]}: actor value {p} has no twin yet"
                args.append(ACTOR_VALUES[p])
            elif kind == "formtype":
                return None, f"{row[0]}: the games number record types differently"
            else:
                args.append(p)
        if op & 4:
            new = self.ref(value)
            if new is None:
                return None, f"{row[0]} against {self.src.edid(value)}: not converted"
            value = new
        if run_on == 2:
            new = self.ref(ref)
            if new is None:
                return None, f"{row[0]} run on {ref:06X}: not converted"
            ref = new
        if player_line and run_on in (0, 1):
            run_on = 1 - run_on
        return struct.pack("<B3xIHHIIIIi", op, value, func, pad, args[0], args[1], run_on, ref, p3), ""

    # --- scripts ---
    def attach(self, s: Dict, quest: "Quest", what: str) -> Optional[Dict]:
        """A script entry under its Starfield name, its properties pointing at converted records."""
        if self.script_names is not None and s["name"].lower() not in self.script_names:
            self.note(f"{what}: script {s['name']} did not compile, left out")
            return None
        self.scripts.add(s["name"])
        props = []
        for p in s["properties"]:
            v = p["value"]
            if p["type"] == vmad.OBJECT:
                v = self.object(v, quest)
            elif p["type"] == vmad.OBJECT + 10:
                v = [x for x in (self.object(x, quest) for x in v) if x]
            if v and p["type"] == vmad.OBJECT:
                there = self.targets.refs.get(p["value"][0])
                if there and there not in self.targets.persistent and p["value"][0] not in self.placed_refs:
                    self.note(f"{what}: {s['name']}.{p['name']} is empty in game unless its cell is loaded: {there[0]} "
                              f"{there[1]:06X} is not persistent")
            if v is None:
                self.note(f"{what}: {s['name']}.{p['name']} is empty: {self.src.type(p['value'][0]).decode() or '?'} "
                          f"{self.src.edid(p['value'][0]) or format(p['value'][0], '06X')} is not converted")
                continue
            name = ("S2S_" if p["name"].lower() in self.renamed(s["name"]) else "") + p["name"]
            props.append({**p, "name": name, "value": v})
        return {"name": f"{papyrus.NAMESPACE}:{s['name']}", "flags": s["flags"], "properties": props}

    def fragments(self, script: str, rows: List[Tuple], what: str) -> List[Tuple]:
        """Fragments the script really has: Skyrim's data names some that were deleted (INFO 05C835's Fragment_1); the
        game skips those."""
        have = None if self.script_names is None else self.script_names.get(script.lower(), set())
        for r in rows:
            if have is not None and r[-1].lower() not in have:
                self.note(f"{what}: {script}.{r[-1]} does not exist in Skyrim either, left out")
        return [r for r in rows if have is None or r[-1].lower() in have]

    def object(self, v, quest) -> Optional[Tuple[int, int]]:
        new = self.ref(v[0], {quest.fid})
        return (new, v[1]) if new else None


def controllers(src: Source, quests: List[int]) -> List[int]:
    """The quests behind these that the journal never shows (the Dark Brotherhood's, the civil war's ...): named by
    their scripts or conditions, or by those of a quest so found. Only their own stages, roles and scripts come along,
    so what their dialogue names does not count."""
    asks = {f for f, row in CONDITIONS.items() if row[1] == "form"}
    found, todo, given = [], list(quests), set(quests)

    def named(fid: int, sig: bytes) -> Iterator[int]:
        raw = src.field(fid, b"VMAD")
        if raw:
            v = vmad.parse(raw, sig)
            for s in list(v["scripts"]) + [s for _i, ss in v.get("aliases", []) for s in ss]:
                for p in s["properties"]:
                    if p["type"] == vmad.OBJECT:
                        yield p["value"][0]
                    elif p["type"] == vmad.OBJECT + 10:
                        yield from (x[0] for x in p["value"])
        for s, d in src.subs(fid):
            if s == b"CTDA" and struct.unpack_from("<H", d, 8)[0] in asks:
                yield struct.unpack_from("<I", d, 12)[0]
    while todo:
        q = todo.pop(0)
        names = list(named(q, b"QUST"))
        if q in given:
            names += [x for t in src.topics.get(q, []) for i in src.infos.get(t, []) for x in named(i, b"INFO")]
        for x in names:
            if x not in given and x not in found and src.type(x) == b"QUST":
                found.append(x)
                todo.append(x)
    return found


class Quest:
    """One quest's conversion into a Converter. controller: one that only works behind others (controllers())."""

    def __init__(self, conv: Converter, fid: int, controller: bool = False):
        self.c, self.src, self.fid, self.controller = conv, conv.src, fid, controller
        self.edid = self.src.edid(fid)
        conv.done[fid] = True
        self.id = conv.own(fid)
        self.aliases = self._aliases()
        self.created = {a["id"]: a["create"] for a in self.aliases if a.get("create")}
        self.unique = {a["unique"]: a["id"] for a in self.aliases if a.get("unique")}
        self.folded: set = set()
        self.ready = True
        self.scenes: List[Dict] = []

    def need(self, text: str):
        """Something without which the quest cannot be played through."""
        self.ready = False
        self.c.note(f"{self.edid}: {'(behind the scenes) ' if self.controller else 'NOT PLAYABLE: '}{text}")

    # --- aliases ---
    def _aliases(self) -> List[Dict]:
        out, cur = [], None
        for s, d in self.src.subs(self.fid):
            if s in (b"ALST", b"ALLS"):
                cur = {"id": struct.unpack("<I", d)[0], "location": s == b"ALLS", "name": "", "flags": 0, "fill": []}
                out.append(cur)
            elif cur is None:
                continue
            elif s == b"ALED":
                cur = None
            elif s == b"ALID":
                cur["name"] = fo4land.zstring(d)
            elif s == b"FNAM":
                cur["flags"], = struct.unpack("<I", d)
            elif s == b"ALUA":
                cur["unique"], = struct.unpack("<I", d)
            elif s == b"ALFR":
                cur["forced"], = struct.unpack("<I", d)
            elif s == b"ALCO":
                cur["create"], = struct.unpack("<I", d)
            elif s == b"ALCA":
                cur["at"], = struct.unpack("<I", d)
            elif s == b"ALCL":
                cur["level"], = struct.unpack("<I", d)
            elif s not in (b"VTCK", b"CTDA"):
                cur["fill"].append(s.decode("latin-1"))
        for a in out:
            if a.get("unique") == PLAYER:                 # one person in both games, placed as 000014
                del a["unique"]
                a["forced"] = PLAYER_REF
        return out

    def alias_subs(self) -> List[Tuple[bytes, bytes]]:
        c, out, held = self.c, [], set()
        someone = None                                    # the first alias that is always in the world
        for a in self.aliases:
            # bit 0 reserves the person for this quest alone: the town plugins' small talk and trade quests need the
            # same people all the time, and their aliases do not ask for reserved ones
            flags, fill, what = a["flags"] & ~1, [], f"{self.edid}: alias {a['name']}"
            if a.get("unique") or a.get("forced"):
                npc = self.src.edid(a["unique"]) if a.get("unique") else ""
                at = c.targets.actors.get(npc) if npc else c.targets.refs.get(a["forced"])
                if a.get("forced") in SAME:
                    fill = [(b"ALFR", u32(a["forced"]))]
                elif at is None:
                    if not flags & OPTIONAL:
                        self.need(f"alias {a['name']}: {npc or format(a['forced'], '06X')} is in none of the plugins built")
                    flags |= OPTIONAL
                elif at not in c.targets.persistent:
                    c.note(f"{what}: its reference is only there while its cell is loaded; the alias may stay empty")
                    flags |= OPTIONAL
                    fill = [(b"ALFR", u32(c.other(at)))]
                else:
                    fill = [(b"ALFR", u32(c.other(at)))]
                    someone = a["id"] if someone is None else someone
                    held.add(a["id"])
            elif a.get("create"):
                base = c.ref(a["create"])
                at = a.get("at", 0)
                if base is None:
                    self.need(f"alias {a['name']}: {self.src.type(a['create']).decode()} "
                              f"{self.src.edid(a['create'])} is not converted")
                    flags |= OPTIONAL
                else:
                    if at & 0xFFFF not in held and someone is None:
                        # the game does not start a quest whose needed thing has nowhere to be (seen 2026-12-22: 17)
                        self.need(f"alias {a['name']}: to be made at {self.alias_name(at & 0xFFFF)}, who is not there yet")
                        flags |= OPTIONAL
                    elif at & 0xFFFF not in held:
                        c.note(f"{what}: starts on {self.alias_name(someone)}, not in "
                               f"{self.alias_name(at & 0xFFFF)}, which is not always loaded")
                        at = someone | REF_IN << 16
                    fill = [(b"ALCO", u32(base)), (b"ALCA", u32(at)), (b"ALCL", u32(a.get("level", 0)))]
            elif not flags & OPTIONAL or a["fill"]:
                if not (a["location"] and set(a["fill"]) <= {"ALFE", "ALFD"}):
                    (c.note if flags & OPTIONAL else self.need)(
                        f"alias {a['name']}: filled by {', '.join(a['fill']) or 'nothing'}, not converted yet")
                else:
                    c.note(f"{what}: stays empty (the start event's location)")
                flags |= OPTIONAL
            out += [(b"ALLS" if a["location"] else b"ALST", u32(a["id"])), (b"ALID", z(a["name"])), (b"FNAM", u32(flags)),
                    (b"ALFG", bytes(4))] + fill + ([] if a["location"] else [(b"VTCK", bytes(4))]) + [(b"ALED", b"")]
        return out

    def alias_name(self, i: int) -> str:
        return next((a["name"] for a in self.aliases if a["id"] == i), str(i))

    # --- the quest record ---
    def starts_with_game(self, flags: int) -> bool:
        """Skyrim's story manager starts a quest on an event. One that only waits for the player to reach a place
        (CLOC) may as well be there from the start: its first line of dialogue or trigger is what begins it. The
        places themselves are no Locations yet (docs/quests/README.md, "Start")."""
        ev = self.src.field(self.fid, b"ENAM")
        if flags & 1:
            return True
        if ev is None:
            self.c.note(f"{self.edid}: started by another quest or script")
            return False
        if ev[:4] == b"CLOC" and not self.controller:
            self.c.note(f"{self.edid}: starts with the game (in Skyrim: when the player reaches its location)")
            return True
        self.need(f"started by the story event {ev[:4].decode('latin-1')}, not converted yet")
        return False

    def build(self) -> "Quest":
        c, src = self.c, self.src
        subs = src.subs(self.fid)
        dnam = src.field(self.fid, b"DNAM") or bytes(12)
        flags, priority = struct.unpack_from("<HB", dnam)
        kind, = struct.unpack_from("<I", dnam, 8)
        flags &= 0x1 | 0x4 | 0x8 | 0x100                  # the bits with one meaning in both games
        if self.starts_with_game(flags):
            flags |= START_ENABLED
        if c.asleep and not self.controller:
            flags &= ~START_ENABLED
        rec = [(b"EDID", z("Skyrim_" + self.edid))]
        v = self.vmad()
        if v:
            rec.append((b"VMAD", v))
        name = src.text("strings", src.field(self.fid, b"FULL"))
        if name:
            rec.append((b"FULL", z(name)))
        rec.append((b"DNAM", struct.pack("<IB7x", flags, priority)))
        if kind:
            rec.append((b"QTYP", u32(QUEST_TYPES.get(kind, SIDE_QUEST))))
        rec.append((b"NEXT", b""))
        rec += self.stages(subs) + self.objectives(subs)
        al = self.alias_subs()
        rec.append((b"ANAM", src.field(self.fid, b"ANAM") or bytes(4)))
        rec += al
        c.records.append((b"QUST", self.id, rec))
        if self.controller:
            lines = sum(len(src.infos.get(t, [])) for t in src.topics.get(self.fid, []))
            if lines:
                c.note(f"{self.edid}: (behind the scenes) its {lines} lines of dialogue are not converted yet")
        else:
            self.dialogue()
        return self

    def stages(self, subs) -> List[Tuple[bytes, bytes]]:
        out, logs = [], False
        for s, d in subs:
            if s == b"INDX":
                if logs:
                    out += [(b"QSRD", bytes(4)), (b"QSRD", b"")]
                stage, fl = struct.unpack_from("<HB", d)
                out.append((b"INDX", struct.pack("<HBB", stage, fl & 0xE, 0)))
                logs = False
            elif s == b"QSDT":
                if logs:
                    out += [(b"QSRD", bytes(4)), (b"QSRD", b"")]
                out.append((s, d[:1]))
                logs = True
            elif s == b"CNAM" and logs:
                text = self.src.text("dlstrings", d)
                if text:
                    out.append((b"CNAM", z(text)))
            elif s in (b"QOBJ", b"ANAM"):
                break
        return out + ([(b"QSRD", bytes(4)), (b"QSRD", b"")] if logs else [])

    def objectives(self, subs) -> List[Tuple[bytes, bytes]]:
        out, inside = [], False
        for s, d in subs:
            if s == b"QOBJ":
                inside = True
                out.append((s, d[:2]))
            elif s == b"ANAM":
                break
            elif inside and s == b"FNAM":
                out.append((s, d))
            elif inside and s == b"NNAM":
                out.append((s, z(self.src.text("strings", d))))
            elif inside and s == b"QSTA":
                alias, fl = struct.unpack("<iI", d[:8])
                out.append((s, struct.pack("<iII", alias, fl & 1, 0)))
            elif inside and s == b"CTDA":
                got = self.c.conditions([(s, d)], self, f"{self.edid}: an objective's target")
                out += got or []
        return out

    def vmad(self) -> Optional[bytes]:
        raw = self.src.field(self.fid, b"VMAD")
        if not raw:
            return None
        v, what = vmad.parse(raw, b"QUST"), self.edid
        frag = next((s for s in v["scripts"] if s["name"].lower() == v["file"].lower()), None)
        rest = [self.c.attach(s, self, what) for s in v["scripts"] if s is not frag]
        frag = self.c.attach(frag or {"name": v["file"], "flags": 0, "properties": []}, self, what) if v["file"] else None
        if v["file"] and frag is None:
            self.need(f"its stage script {v['file']} did not compile")
        aliases = [(i, [x for x in (self.c.attach(s, self, f"{what}: alias {self.alias_name(i)}") for s in ss) if x])
                   for i, ss in v["aliases"]]
        return vmad.write(b"QUST", [s for s in rest if s], frag,
                          self.c.fragments(v["file"], v["fragments"], what) if frag else [],
                          [a for a in aliases if a[1]], self.id)

    # --- dialogue ---
    def info(self, fid: int) -> Dict:
        """An answer ready to write: its lines (a shared answer's are read there, an invisible continue's follow),
        conditions, script, the topics it offers."""
        subs = self.src.subs(fid)
        one = lambda s: next((d for x, d in subs if x == s), None)                                # noqa: E731
        enam = one(b"ENAM") or bytes(4)
        flags, hours = struct.unpack("<HH", enam[:4])
        shared = struct.unpack("<I", one(b"DNAM"))[0] if one(b"DNAM") else 0
        said_by = shared or fid
        lines = [{"info": said_by, "number": r["number"],
                  "text": self.src.text("ilstrings", u32(r["text_id"])) if r["text_id"] is not None else r["text"] or ""}
                 for r in skyrimdialog.parse_info(self.src.subs(said_by), said_by)["responses"]]
        links = [struct.unpack("<I", d)[0] for s, d in subs if s == b"TCLT"]
        links = [t for t in links if self.src.type(t) == b"DIAL"]
        out = {"fid": fid, "flags": flags, "hours": hours, "lines": lines, "subs": subs, "links": links,
               "vmad": one(b"VMAD"), "prompt": self.src.text("strings", one(b"RNAM"))}
        if flags & 0x40 and len(links) == 1 and len(self.src.infos.get(links[0], [])) == 1:
            # "invisible continue": the next topic's answer follows without the player saying anything
            nxt = self.info(self.src.infos[links[0]][0])
            self.folded.add(links[0])
            out["lines"] = lines + nxt["lines"]
            out["links"] = nxt["links"]
            if nxt["vmad"] and out["vmad"]:
                self.need(f"answers {fid:06X} and {nxt['fid']:06X} both run a script and are one answer in Starfield")
            out["vmad"] = out["vmad"] or nxt["vmad"]
        return out

    def speaker(self, infos: List[Dict]) -> Optional[int]:
        """The NPC who gives the answer (Skyrim FormID), from the conditions on who speaks."""
        for i in infos:
            for s, d in i["subs"]:
                if s == b"CTDA":
                    c = skyrimdialog.parse_condition(d)
                    if c["run_on"] == 0 and c["value"] == 1.0:
                        if c["function"] == GET_IS_ID and self.src.type(c["param1"]) == b"NPC_":
                            return c["param1"]
                        if c["function"] == GET_IS_ALIAS:
                            a = next((a for a in self.aliases if a["id"] == c["param1"]), {})
                            npc = a.get("unique") or (self.src.link(a["forced"], b"NAME") if a.get("forced") else 0)
                            if npc:
                                return npc
        return None

    def topic_subs(self, edid: str, subtype: bytes = b"SCEN", data: bytes = bytes.fromhex("00021100"), infos=()):
        return [(b"EDID", z(edid)), (b"PNAM", struct.pack("<f", 50.0)), (b"QNAM", u32(self.id)), (b"DATA", data),
                (b"SNAM", subtype), (b"TIFL", b"".join(u32(i) for i in infos)), (b"TIFC", u32(len(infos)))]

    @staticmethod
    def line(text: str, sound: int) -> List[Tuple[bytes, bytes]]:
        return [(b"TRDA", struct.pack("<IIf", 0xFFFFFFFF, sound, 0.0)), (b"NAM1", z(text)), (b"NAM2", b"\0"),
                (b"NAM3", b"\0"), (b"NAM4", b"\0"), (b"NAM9", bytes(8))]

    def answers(self, topic: int, infos: List[Dict], npc: Optional[int], follow=None) -> List[Tuple[int, list]]:
        """The NPC's INFO records of a topic: [(FormID, subs)]."""
        out = []
        for n, i in enumerate(infos):
            what = f"{self.edid}: {self.src.edid(topic) or format(topic, '06X')} {i['fid']:06X}"
            cond = self.c.conditions(i["subs"], self, what)
            if cond is None:
                continue
            rec, i["id"] = [], self.c.own(i["fid"])
            if i["vmad"]:
                v = vmad.parse(i["vmad"], b"INFO")
                if v["file"]:
                    entry = next((s for s in v["scripts"] if s["name"].lower() == v["file"].lower()),
                                 {"name": v["file"], "flags": 0, "properties": []})
                    frag = self.c.attach(entry, self, what)
                    if frag is None:
                        self.need(f"the script of answer {i['fid']:06X} did not compile")
                    else:
                        rec.append((b"VMAD", vmad.write(
                            b"INFO", [], frag, self.c.fragments(v["file"], v["fragments"], what))))
            scene = follow(i) if follow and i["links"] else 0
            flags = i["flags"] & (0x2 | 0x4 | 0x20) | (1 if scene else 0)
            rec.append((b"ENAM", struct.pack("<HH", flags, i["hours"])))
            for k, ln in enumerate(i["lines"]):
                sound = i["id"] if k == 0 else self.c.new_id(f"VOICE:{i['fid']:06X}:{k}")
                who = self.src.edid(npc) if npc else ""
                if who in self.c.targets.voices:
                    vt = self.src.edid(self.src.link(npc, b"VTCK"))
                    self.c.voices.append({"npc": who, "skyrim_voice": vt, "voice": self.c.targets.voices[who],
                                          "info": ln["info"], "number": ln["number"], "sound": sound & 0xFFFFFF})
                else:
                    self.c.note(f"{what}: no voice, the speaker is unknown or not converted")
                    sound = 0
                rec += self.line(ln["text"], sound & 0xFFFFFF)
            rec += cond
            if scene:
                rec += [(b"TSCE", u32(scene)), (b"INTV", u32(0))]
            out.append((i["id"], rec + [(b"NAM0", b"\0"), (b"INAM", u32(1))]))
        return out

    def dialogue(self):
        self.dials: List[Tuple[int, list, list]] = []
        self.made: Dict[int, Optional[Tuple[int, int]]] = {}
        used = set()
        for b in sorted(self.src.branches.get(self.fid, [])):
            if not self.src.link(b, b"DNAM") & 1:
                continue                                  # a normal branch: only reached through another topic
            if self.src.link(b, b"DNAM") & 2:
                self.c.note(f"{self.edid}: branch {self.src.edid(b)}: in Skyrim it comes before all others")
            topic = self.src.link(b, b"SNAM")
            self.scene(topic, b)
            used.add(topic)
        for t in sorted(self.src.topics.get(self.fid, [])):
            code = (self.src.field(t, b"SNAM") or b"")[:4]
            if code == b"HELO":
                infos = [self.info(i) for i in self.src.infos.get(t, [])]
                got = []
                for i in infos:
                    got += self.answers(t, [i], self.speaker([i]))
                if got:
                    self.dials.append((self.c.own(t), self.topic_subs(f"Skyrim_{self.edid}_Hello", b"HELO",
                                                                      bytes.fromhex("00077d00"), [g[0] for g in got]), got))
            elif code not in (b"CUST", b"IDAT", b"SCEN") and self.src.infos.get(t):
                self.c.note(f"{self.edid}: {len(self.src.infos[t])} lines of kind {code.decode('latin-1')} not converted")
        kids = []
        for fid, rec, infos in self.dials:
            kids.append((b"DIAL", fid, rec))
            self.c.children[fid] = (7, [(b"INFO", i, r) for i, r in infos])
        kids += [(b"SCEN", s["id"], s["subs"]) for s in self.scenes]
        if kids:
            self.c.children[self.id] = (10, kids)

    def player_topic(self, topic: int, infos: List[Dict]) -> int:
        """What the player says to open a topic: a line per answer that has a prompt of its own, else the topic's."""
        key = f"PLAYER:{topic:06X}"
        fid, text = self.c.new_id(key), self.src.text("strings", self.src.field(topic, b"FULL"))
        got = []
        for n, i in enumerate(infos):
            cond = self.c.conditions(i["subs"], self, f"{self.edid}: player line {topic:06X}", player_line=True)
            if cond is not None and (i["prompt"] or text):
                got.append((self.c.new_id(f"{key}:{i['fid']:06X}"),
                            [(b"ENAM", bytes(4))] + self.line(i["prompt"] or text, 0) + cond
                            + [(b"NAM0", b"\0"), (b"INAM", u32(1))]))
        self.dials.append((fid, self.topic_subs(f"Skyrim_{self.edid}_{topic:06X}_Player", infos=[g[0] for g in got]), got))
        return fid

    def choice(self, topic: int, npc: Optional[int]) -> Optional[Tuple[int, int]]:
        """(player's topic, NPC's topic) of a follow-up, made once however many answers offer it."""
        if topic not in self.made:
            self.made[topic] = (self.c.new_id(f"PLAYER:{topic:06X}"), self.c.own(topic))
            infos = [self.info(i) for i in self.src.infos.get(topic, [])]
            npc = self.speaker(infos) or npc
            got = self.answers(topic, infos, npc, lambda i: self.choices_scene(i, npc))
            if got:
                self.player_topic(topic, infos)
                self.dials.append((self.c.own(topic), self.topic_subs(
                    f"Skyrim_{self.edid}_{topic:06X}_Answer", infos=[g[0] for g in got]), got))
            else:
                self.made[topic] = None
        return self.made[topic]

    def alias_of(self, npc: Optional[int]) -> Optional[int]:
        for a in self.aliases:
            if npc and (a.get("unique") == npc or (a.get("forced") and self.src.link(a["forced"], b"NAME") == npc)):
                return a["id"]
        return None

    def scene(self, topic: int, branch: int):
        infos = [self.info(i) for i in self.src.infos.get(topic, [])]
        npc = self.speaker(infos)
        alias = self.alias_of(npc)
        what = f"{self.edid}: {self.src.edid(branch)}"
        if alias is None:
            self.need(f"{self.src.edid(branch)}: the speaker is no alias of the quest")
            return
        if len(infos) > 1:
            self.c.note(f"{what}: {len(infos)} answers: the line shows while the conditions they share hold")
        got = self.answers(topic, infos, npc)
        if not got:
            self.need(f"{self.src.edid(branch)}: no answer could be converted")
            return
        player = self.player_topic(topic, infos)
        self.dials.append((self.c.own(topic), self.topic_subs(
            f"Skyrim_{self.edid}_{topic:06X}_Answer", infos=[g[0] for g in got]), got))
        offers = [t for i in infos for t in i["links"]]
        if len(infos) > 1 and any(i["links"] != infos[0]["links"] for i in infos):
            self.c.note(f"{what}: its answers offer different topics; all are offered")
        choices = [x for x in (self.choice(t, npc) for t in dict.fromkeys(offers)) if x]
        conds = [[(s, d) for s, d in g[1] if s in (b"CTDA", b"CIS1", b"CIS2")] for g in got]
        shared = conds[0] if len(conds) == 1 else [x for x in conds[0] if not x[1][0] & 1 and all(x in o for o in conds)]
        if not any(s == b"CTDA" and struct.unpack_from("<H", d, 8)[0] == GET_IS_ALIAS for s, d in shared):
            shared = shared + [(b"CTDA", struct.pack("<B3xfHHIIIIi", 0, 1.0, GET_IS_ALIAS, 0, alias, 0, 0, 0, -1))]
        self.add_scene(f"SCEN:{branch:06X}", self.src.edid(branch), alias, player, self.c.own(topic), choices, shared)

    def choices_scene(self, info: Dict, npc) -> int:
        """The scene an answer deeper in the tree starts: only the next choices."""
        key = f"SCEN:AFTER:{info['fid']:06X}"
        if not any(s["key"] == key for s in self.scenes):
            slot = {"key": key}
            self.scenes.append(slot)                      # before its choices: a tree may come back to itself
            choices = [x for x in (self.choice(t, npc) for t in info["links"]) if x]
            alias = self.alias_of(npc)
            self.scenes.remove(slot)
            if not choices or alias is None:
                return 0
            self.add_scene(key, f"After{info['fid']:06X}", alias, None, None, choices, [])
            self.c.note(f"{self.edid}: deeper choices ({key}) start by a scene of their own: unproven in game")
        return self.c.new_id(key)

    def add_scene(self, key, name, alias, player, answer, choices, conditions):
        npc, you = u32(alias), b"\xfe\xff\xff\xff"
        phases = (1 if player else 0) + (1 if answer else 0) + (1 if choices else 0)
        rec = [(b"EDID", z(f"Skyrim_{self.edid}_{name}")), (b"FNAM", u32(0x2814))]
        for _ in range(phases):
            rec += [(b"HNAM", b""), (b"NAM0", b"\0"), (b"NEXT", b""), (b"NEXT", b""), (b"WNAM", u32(500)), (b"HNAM", b"")]
        for who in (npc, you):
            rec += [(b"ALID", who), (b"LNAM", u32(8)), (b"DNAM", u32(0x10A))]
        n = 0
        for who, topic, looks_at in ((you, player, npc), (npc, answer, you)):
            if topic:
                rec += [(b"ANAM", b"\0\0"), (b"NAM0", b"\0"), (b"ALID", who), (b"INAM", u32(n + 1)), (b"FNAM", bytes(4)),
                        (b"SNAM", u32(n)), (b"ENAM", u32(n)), (b"DATA", u32(topic)), (b"DMAX", struct.pack("<f", 10.0)),
                        (b"DMIN", struct.pack("<f", 1.0)), (b"HNAM", b""), (b"HTID", looks_at), (b"HNAM", b""),
                        (b"ANAM", b"")]
                n += 1
        if choices:
            rec += [(b"ANAM", b"\3\0"), (b"NAM0", b"\0"), (b"ALID", npc), (b"INAM", u32(n + 1)), (b"FNAM", bytes(4)),
                    (b"SNAM", u32(n)), (b"ENAM", u32(n)), (b"HNAM", b""), (b"HTID", you), (b"HNAM", b""), (b"DTGT", npc)]
            for p, a in choices:
                rec += [(b"ESCE", u32(p)), (b"ESCS", u32(a))]
            rec.append((b"ANAM", b""))
            n += 1
        rec += [(b"PNAM", u32(self.id)), (b"INAM", u32(n))]
        if choices:
            rec.append((b"VNAM", u32(phases) * 5))
        rec += conditions
        if choices:
            rec += [(b"BOLV", b""), (b"XNAM", bytes(4))]
        self.scenes.append({"key": key, "id": self.c.new_id(key), "subs": rec})
