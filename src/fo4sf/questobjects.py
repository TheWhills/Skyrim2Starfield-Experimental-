"""Skyrim's gates, levers, chains and puzzle stones in the plugin of the quests: placed, animated, with their scripts
(docs/quests/README.md "Objects that move").

The town builds place what a cell holds as still objects and leave gates out (skyriminterior.is_gate: nothing opened
them). Here every placed activator (or lever kept as furniture) whose model has an animation graph this converter reads
(skyrimobject) becomes a Starfield activator with that graph, under its Skyrim FormID, and its reference

* that a town plugin already holds is overridden: same place, the new activator, Skyrim's scripts and links;
* that was left out (a gate) is placed where Skyrim has it, unless something its scripts need is not converted: then it
  stays out, with everything tied to it, so that no way is shut that nothing can open.

Skyrim's activate parents (XAPR: "activated when that lever is, after so many seconds") do not exist in Starfield: the
script S2SActivateParents does it. Traps (models under Traps\\) are left as they are: nothing hits with them yet.
"""
import os
import re
import struct
from collections import Counter
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from . import fo4land, papyrus, skyrimobject, vmad
from .questconv import u32, z

UNIT = skyrimobject.UNIT
PERSISTENT, DISABLED = 0x400, 0x800
XMARKERS = {0x3B, 0x34}                                      # XMarker, XMarkerHeading: the same FormID in both games
PARENTS, PLAY = "S2SActivateParents", "S2SPlayOnActivate"
CELL_LINKS = {b"LTMP", b"XLCN", b"XCIM", b"XCWT", b"XCAS", b"XCMO", b"XEZN", b"XILW", b"XOWN"}
TYPES = {b"ACTI", b"FURN"}
TRAPS = re.compile(r"(^|[\\/])traps[\\/]", re.I)


class Town:
    """A town plugin's cells and references by local FormID."""

    def __init__(self, path: str):
        self.name = os.path.basename(path)
        self.plugin = fo4land.Plugin(path)
        b = self.plugin.buf
        n, = struct.unpack_from("<I", b, 4)
        self.masters = [fo4land.zstring(d) for s, d in fo4land.iter_subrecords(b[24:24 + n]) if s == b"MAST"]
        self.refs: Dict[int, Tuple[int, int, int]] = {}      # local: (cell local, flags, offset)
        self.cells: Dict[int, Tuple[int, int]] = {}          # interior cells: local: (flags, offset)
        mine = len(self.masters)

        def walk(start, end, cell, inside):
            for it in fo4land.iter_items(b, start, end):
                if it[0] == "GRUP":
                    walk(it[1] + 24, it[2], struct.unpack("<I", it[3])[0] if it[4] == 6 else cell,
                         inside or (it[4] == 0 and it[3] == b"CELL"))
                elif inside and it[3] >> 24 == mine:
                    if it[0] == b"CELL":
                        self.cells[it[3] & 0xFFFFFF] = (it[2], it[1])
                    elif it[0] == b"REFR":
                        self.refs[it[3] & 0xFFFFFF] = (cell & 0xFFFFFF, it[2], it[1])
        walk(self.plugin.body, len(b), 0, False)

    def subs(self, offset: int) -> List[Tuple[bytes, bytes]]:
        return [(s, bytes(d)) for s, d in fo4land.iter_subrecords(fo4land.record_data(self.plugin.buf, offset))]


def cell_refs(plugin, cells: Iterable[int]) -> Dict[int, Tuple[int, int]]:
    """{FormID: (cell, flags)} of the references in those cells of Skyrim.esm."""
    out, want, b = {}, set(cells), plugin.buf

    def walk(start, end, cell):
        for it in fo4land.iter_items(b, start, end):
            if it[0] == "GRUP":
                walk(it[1] + 24, it[2], struct.unpack("<I", it[3])[0] if it[4] == 6 else cell)
            elif it[0] == b"REFR" and cell in want:
                out[it[3]] = (cell, it[2])
    walk(plugin.body, len(b), 0)
    return out


def skyrim_cells(plugin, refs: Dict[int, int], town: Town) -> Dict[int, int]:
    """{Skyrim cell: the town's cell}: where most of its references went. refs: {Skyrim FormID: town local}."""
    votes: Dict[int, Counter] = {}
    b = plugin.buf

    def walk(start, end, cell):
        for it in fo4land.iter_items(b, start, end):
            if it[0] == "GRUP":
                if it[4] == 0 and it[3] != b"CELL":
                    continue
                walk(it[1] + 24, it[2], struct.unpack("<I", it[3])[0] if it[4] == 6 else cell)
            elif it[3] in refs and refs[it[3]] in town.refs:
                votes.setdefault(cell, Counter())[town.refs[refs[it[3]]][0]] += 1
    walk(plugin.body, len(b), 0)
    return {c: v.most_common(1)[0][0] for c, v in votes.items()}


class Model:
    """One animated base object: its graph read and turned into Starfield's, or why not (`reason`)."""

    def __init__(self, src, base: int, mesh: Callable[[str], Optional[bytes]]):
        self.base, self.edid = base, src.edid(base)
        m = src.field(base, b"MODL")
        self.path = fo4land.zstring(m) if m else ""
        self.reason, self.starfield, self.model = "", None, None
        data = mesh(self.path) if self.path else None
        project = skyrimobject.project_path(data) if data else None
        if TRAPS.search(self.path):
            self.reason = "trap"
        elif not project:
            self.reason = "no graph"
        else:
            self.name = re.sub(r"[^0-9A-Za-z_]", "_", self.path.replace("/", "\\").rsplit("\\", 1)[-1].rsplit(".", 1)[0])
            try:
                self.model = skyrimobject.load(mesh, project)
                self.starfield = skyrimobject.starfield(self.model, self.graph_file())
            except (skyrimobject.ObjectError, ValueError) as e:
                self.reason = str(e)

    # where the files go (paths under Data\Meshes, as the records name them)
    def folder(self) -> str:
        return f"skyrim\\animated\\{self.name}".lower()

    def graph(self) -> str:
        return f"AnimTextData\\Tables\\Graphs\\S2S_{self.name}.agx"

    def graph_file(self) -> str:
        return "Data\\Meshes\\" + self.graph()

    def rig(self) -> str:
        return self.folder() + "\\characterassets\\skeleton.rig"

    def animations(self) -> str:
        return self.folder() + "\\animations"


class Objects:
    def __init__(self, conv, town: Town, mesh: Callable[[str], Optional[bytes]]):
        self.form_version = FORM_VERSION
        self.c, self.src, self.town, self.mesh = conv, conv.src, town, mesh
        self.models: Dict[int, Model] = {}
        self.left_out: Dict[int, str] = {}
        mine = {f: at[1] for f, at in conv.targets.refs.items() if at[0].lower() == town.name.lower()}
        self.cells = skyrim_cells(self.src.plugin, mine, town)
        self.placed = {f: (c, fl) for f, (c, fl) in cell_refs(self.src.plugin, self.cells).items() if not fl & 0x20}
        self.mine = mine
        self.refs = [f for f in sorted(self.placed) if self._model(self.src.link(f, b"NAME")).starfield]
        self.markers: Set[int] = set()
        self._drop_unopenable()

    def _model(self, base: int) -> Model:
        if base not in self.models:
            self.models[base] = Model(self.src, base, self.mesh) if self.src.type(base) in TYPES else _Still()
        return self.models[base]

    # --- what belongs together ---
    def scripts(self, fid: int) -> List[Dict]:
        d = self.src.field(fid, b"VMAD")
        return vmad.parse(d, self.src.type(fid))["scripts"] if d else []

    def parents(self, fid: int) -> List[Tuple[int, float]]:
        return [struct.unpack("<If", d[:8]) for s, d in self.src.subs(fid) if s == b"XAPR"]

    def links(self, fid: int) -> List[Tuple[int, int]]:
        return [struct.unpack("<II", d[:8]) for s, d in self.src.subs(fid) if s == b"XLKR" and len(d) >= 8]

    def _needs(self, fid: int) -> Set[int]:
        out = {r for _k, r in self.links(fid)} | {p for p, _d in self.parents(fid)}
        for s in self.scripts(fid):
            for p in s["properties"]:
                vals = [p["value"]] if p["type"] == vmad.OBJECT else p["value"] if p["type"] == vmad.OBJECT + 10 else []
                out |= {v[0] for v in vals}
        return out - {0}

    def _there(self, fid: int, mine: Set[int]) -> bool:
        if fid in mine or fid in self.markers:
            return True
        if self.src.type(fid) == b"REFR" and fid not in self.c.targets.refs:
            if fid in self.placed and self.src.link(fid, b"NAME") in XMARKERS:
                self.markers.add(fid)
                return True
            return False
        return self.c.ref(fid) is not None

    def _drop_unopenable(self):
        """A reference the town left out comes back only when all it hangs on is there; what it hangs on goes with it."""
        needs = {f: self._needs(f) for f in self.refs}
        self.left_out = unopenable(needs, set(self.mine), lambda n, kept: self._there(n, kept), self._name)
        self.refs = [f for f in self.refs if f not in self.left_out]
        for f, why in sorted(self.left_out.items()):
            self.c.note(f"{self.src.edid(self.src.link(f, b'NAME'))} {f:06X} stays out (not converted: {why})")

    def _name(self, fid: int) -> str:
        return f"{self.src.type(fid).decode() or '?'} {self.src.edid(fid) or format(fid, '06X')}"

    # --- records ---
    def bases(self) -> List[int]:
        return sorted({self.src.link(f, b"NAME") for f in self.refs})

    def keep(self, models: Iterable[int]):
        """Only what has a model: the rest stays as the town plugin has it."""
        for f in [f for f in self.refs if self.src.link(f, b"NAME") not in models]:
            self.refs.remove(f)
            self.left_out[f] = "its model did not convert"
            self.c.note(f"{self.src.edid(self.src.link(f, b'NAME'))} {f:06X} does not move: its model did not convert")

    def build(self, bounds: Dict[int, list], model_paths: Dict[int, str]) -> Tuple[bytes, int, List[int]]:
        """Adds the activators to the converter's records; returns the CELL groups holding the references, how many
        records they are and their own FormIDs (sfplugin.build's tail). bounds / model_paths by base."""
        new = {f for f in list(self.refs) + sorted(self.markers) if f not in self.mine}
        self.c.placed_refs.update({f: self.c.own(f) for f in new})
        for base in self.bases():
            self.c.records.append((b"ACTI", self.c.own(base), self._activator(base, bounds.get(base), model_paths[base])))
        cells: Dict[int, List[Tuple[int, int, list]]] = {}
        for f in list(self.refs) + sorted(self.markers):
            cell = self.cells[self.placed[f][0]]
            cells.setdefault(cell, []).append(self._reference(f))
        return self._groups(cells)

    def _activator(self, base: int, bounds, model_path: str) -> list:
        m, what = self.models[base], self.src.edid(base)
        scripts = [a for a in (self.c.attach(s, _NoQuest, what) for s in self.scripts(base)) if a]
        if self.src.type(base) == b"FURN":
            ev = play_event(m.model)
            if ev:
                scripts.append({"name": f"{papyrus.NAMESPACE}:{PLAY}", "flags": 0, "properties": [
                    {"name": "Animation", "type": vmad.STRING, "flags": 1, "value": ev}]})
        full = self.src.text("strings", self.src.field(base, b"FULL"))
        lo, hi = bounds or ([0.0] * 3, [0.0] * 3)
        return ([(b"EDID", z("Skyrim_" + what))] + ([(b"VMAD", vmad.write(b"ACTI", scripts))] if scripts else [])
                + [(b"OBND", struct.pack("<6f", *lo, *hi)), (b"ODTY", bytes(4)),
                   (b"BFCB", z("BGSAnimationGraph_Component")), (b"ANAM", z(m.graph())), (b"BNAM", z(m.rig())),
                   (b"CNAM", z(m.animations())), (b"BFCE", b"")]
                + ([(b"FULL", z(full))] if full else [])
                + [(b"MODL", z(model_path)), (b"FNAM", bytes(2)), (b"JNAM", b"\x68\x01")])

    def _reference(self, f: int) -> Tuple[int, int, list]:
        """(FormID, flags, subs), always persistent: other scripts hold these references while their cell is away."""
        what = f"{self.src.edid(self.src.link(f, b'NAME'))} {f:06X}"
        scripts = [a for a in (self.c.attach(s, _NoQuest, what) for s in self.scripts(f)) if a]
        heard = [(self.c.ref(p), d) for p, d in self.parents(f)]
        if any(p is None for p, _d in heard):
            self.c.note(f"{what}: one of the things that activate it is not converted")
        heard = [(p, d) for p, d in heard if p]
        if heard:
            scripts.append({"name": f"{papyrus.NAMESPACE}:{PARENTS}", "flags": 0, "properties": [
                {"name": "Parents", "type": vmad.OBJECT + 10, "flags": 1, "value": [(p, -1) for p, _d in heard]},
                {"name": "Delays", "type": vmad.FLOAT + 10, "flags": 1, "value": [d for _p, d in heard]}]})
        subs = [(b"VMAD", vmad.write(b"REFR", scripts))] if scripts else []
        base = self.src.link(f, b"NAME")
        subs.append((b"NAME", u32(base if f in self.markers else self.c.own(base))))
        for kw, to in self.links(f):
            k, t = (self.c.ref(kw) if kw else 0), self.c.ref(to)
            if t is None or k is None:
                self.c.note(f"{what}: its link to {self.src.edid(to) or format(to, '06X')} is not converted")
            else:
                subs.append((b"XLKR", u32(k) + u32(t)))
        if f in self.mine:                                   # where the town put it
            _cell, flags, offset = self.town.refs[self.mine[f]]
            subs += [(s, d) for s, d in self.town.subs(offset) if s in (b"XSCL", b"DATA")]
            return self.c.other((self.town.name, self.mine[f])), flags | PERSISTENT, subs
        x, y, zz, *rot = struct.unpack("<6f", self.src.field(f, b"DATA"))
        scale = self.src.field(f, b"XSCL")
        subs += ([(b"XSCL", scale)] if scale else []) + [
            (b"DATA", struct.pack("<6f", x * UNIT, y * UNIT, zz * UNIT, *rot))]
        return self.c.own(f), PERSISTENT | self.placed[f][1] & DISABLED, subs

    def _groups(self, cells):
        def rec(typ, fid, flags, subs):
            data = b"".join(s + struct.pack("<H", len(d)) + d for s, d in subs)
            return struct.pack("<4sIIIIHH", typ, len(data), flags, fid, 0, self.form_version, 0) + data

        def group(label: bytes, kind: int, body: bytes):
            return struct.pack("<4sI4si", b"GRUP", 24 + len(body), label, kind) + bytes(8) + body
        blocks, count, own = {}, 0, []
        for cell, refs in cells.items():
            flags, offset = self.town.cells[cell]
            fid = self.c.other((self.town.name, cell))
            subs = [(s, self._remap(d) if s in CELL_LINKS else d) for s, d in self.town.subs(offset)]
            body = group(u32(fid), 8, b"".join(rec(b"REFR", f, fl, ss) for f, fl, ss in sorted(refs)))
            blocks.setdefault(cell % 10, {}).setdefault(cell // 10 % 10, []).append(
                rec(b"CELL", fid, flags & ~0x40000, subs) + group(u32(fid), 6, body))
            count += 1 + len(refs)
            own += [f for f, _fl, _s in refs if f >> 24 == len(self.c.masters)]
        body = b"".join(group(u32(b), 2, b"".join(group(u32(s), 3, b"".join(x)) for s, x in sorted(sub.items())))
                        for b, sub in sorted(blocks.items()))
        return (group(b"CELL", 0, body) if body else b""), count, own

    def _remap(self, d: bytes) -> bytes:
        """A FormID of the town plugin in our master order; 0 when its plugin is not one of our masters."""
        fid, = struct.unpack("<I", d[:4])
        names = self.town.masters + [self.town.name]
        name = names[min(fid >> 24, len(names) - 1)]
        at = {m.lower(): m for m in self.c.masters}.get(name.lower())
        return (u32(self.c.other((at, fid & 0xFFFFFF))) if at and fid else bytes(4)) + d[4:]


FORM_VERSION = 555                  # Starfield.esm's on the owner's PC; convert_quest sets it from the file


def unopenable(needs: Dict[int, Set[int]], placed: Set[int], there: Callable[[int, Set[int]], bool],
               name: Callable[[int], str] = str) -> Dict[int, str]:
    """{reference: why} of the references (needs: {reference: what it hangs on}) that must stay out: one the town left
    out (not in `placed`) whose scripts, links or parents name something that is not there (there(fid, kept)), or that
    one of those needs. Repeated until nothing changes: leaving one out can leave its neighbours without it."""
    kept, out = set(needs), {}
    while True:
        lacking = {f: [n for n in needs[f] if not there(n, kept)] for f in kept}
        new = {}
        for f in kept - placed:
            if lacking[f]:
                new[f] = ", ".join(name(n) for n in lacking[f])
            elif any(f in needs[g] and lacking[g] for g in kept - placed):
                new[f] = "needed by one that stays out"
        if not new:
            return out
        kept -= set(new)
        out.update(new)


class _Still:
    starfield, model, reason = None, None, "not an activator"


class _NoQuest:
    fid = 0


def play_event(model: Dict) -> Optional[str]:
    """What moves a lever from rest: the event out of its start state, the player's own when it has one."""
    outs = [e for e, _i in model["states"][model["start"]]["go"]]
    return next((e for e in outs if "player" in e.lower()), outs[0] if outs else None)
