"""Skyrim interior cells (houses, inns, caves, barrows, ruins) -> the schema-v2 placement export, plus what the upstream
plugin writer (dotnet/PluginSpike) needs to build one Starfield interior cell from it. Read-only.

Skyrim.esm layout (same record walker as skyrimrefs): top group CELL -> interior cell blocks (group type 2) ->
sub-blocks (3) -> CELL record (interior: DATA flag 0x1) followed by its children group (6, label = cell FormID) ->
persistent (8) and temporary (9) children holding REFR / ACHR / placed hazards. References as in skyrimrefs.

Arrival: `coc <cell>` in Starfield needs a COCMarkerHeading reference in the cell (PluginSpike places Starfield's own
marker wherever the export has a ref whose base EditorID is COCMarkerHeading). Order of preference:
1. the cell's own COCMarkerHeading reference (Skyrim's coc target);
2. else where a load door elsewhere sends the player INTO this cell: the XTEL (teleport destination: door FormID,
   position 3f, rotation 3f, no-alarm u32; xEdit wbDefinitionsTES5) of a persistent reference whose destination door is
   one of this cell's references;
3. else the cell's own door references' positions (flagged: may face a wall).

Names (2026-12-06, owner: "saves just say you're in nirn but not which interior you're in"): the export carries the
cell's own name ("name", CELL FULL) and its location ("location": XLCN -> LCTN EditorID / FULL). Skyrim.esm is
localized (TES4 flag 0x80, verified on the owner's Skyrim.esm): FULL is a u32 id into Strings\\Skyrim_<language>.STRINGS
(loose or in the archives), read once per Source; an unlocalized plugin's FULL is the text itself. A cell without a FULL
takes its location's name. PluginSpike writes the name as the Starfield cell's FULL and the location as a location of
its own (docs/interior/cell-names.md).
"""
import os
import re
import struct

from fo4sf import fo4land, skyrimrefs

INTERIOR = 0x1                     # CELL DATA flag
COC_MARKER = "COCMarkerHeading"
# an activator that is a gate (is_gate); ImpButton01 only lies in a folder named Door
GATE_MODEL = re.compile(r"door|portcullis|gate", re.I)
NOT_GATE_FILE = re.compile(r"button|lever", re.I)
# A light reference's XRDS is an offset to its base's radius (2026-11-29, supported hypothesis: 124 of the 346 light
# references in the Riverwood and Whiterun batches carry a negative XRDS, which no radius can be; per base the values
# centre on 0, not on the base radius (WRFireLightShadow01, base 768: -460 .. -47; WRCandleFlickerNS, base 128:
# -57 .. +316; WRWindowFill, base 200: -69 .. +306), and base + XRDS is never below 0. Read as an absolute radius (the
# build until now; values under 64 ignored) it gave Whiterun's hearths 11 m where Skyrim draws 2.7 - 9 m.) UESP / xEdit
# call the field "Radius"; the CK's own meaning is unresolved. MIN_LIGHT_RADIUS: the CK's own minimum (20 units).
MIN_LIGHT_RADIUS = 20.0
LIGHT_FLICKER, LIGHT_PULSE, LIGHT_OFF_BY_DEFAULT = 0x8, 0x80, 0x20      # LIGH DATA flags (xEdit wbDefinitionsTES5)
LOCALIZED = 0x80                   # TES4 record flag: FULL / DESC are string-table ids


def read_strings(raw: bytes) -> dict:
    """A .STRINGS table: u32 count, u32 data size, count x (id u32, offset u32), then zero-terminated strings. Skyrim's
    English tables are Windows-1252 text where they are not plain ASCII."""
    if not raw or len(raw) < 8:
        return {}
    count, _size = struct.unpack_from("<II", raw, 0)
    base = 8 + 8 * count
    out = {}
    for i in range(count):
        sid, off = struct.unpack_from("<II", raw, 8 + 8 * i)
        p = base + off
        if p >= len(raw):
            continue
        end = raw.find(b"\0", p)
        b = raw[p:end if end >= 0 else len(raw)]
        try:
            out[sid] = b.decode("utf-8")
        except UnicodeDecodeError:
            out[sid] = b.decode("cp1252", "replace")
    return out


def _field(fields, want):
    return next((d for sig, d in fields if sig == want), None)


def _rgb(d, off):
    return list(d[off:off + 3])


def read_lights(p) -> dict:
    """{LIGH form id: light data} from the LIGH top group. DATA (SSE, 48 bytes; xEdit wbDefinitionsTES5): time i32,
    radius u32 (units), colour RGBx, flags u32, falloff exponent, FOV, near clip, flicker period, flicker intensity
    amplitude, flicker movement amplitude (f32), value u32, weight f32. FNAM: fade (brightness multiplier)."""
    rng = p.top_group(b"LIGH")
    out = {}
    if rng is None:
        return out
    for typ, off, flags, fid in fo4land.iter_items(p.buf, *rng):
        if typ == "GRUP" or flags & skyrimrefs.DELETED:
            continue
        light = {"radius": 0.0, "color": [255, 255, 255], "flags": 0, "fade": 1.0}
        for sig, d in fo4land.iter_subrecords(fo4land.record_data(p.buf, off)):
            if sig == b"DATA" and len(d) >= 40:
                _t, radius = struct.unpack_from("<iI", d, 0)
                fl, fexp, fov, near, period, amp, move = struct.unpack_from("<I6f", d, 12)
                light.update(radius=float(radius), color=_rgb(d, 8), flags=fl, falloff_exponent=round(fexp, 4),
                             fov=round(fov, 2), flicker=bool(fl & (LIGHT_FLICKER | LIGHT_PULSE)),
                             flicker_period=round(period, 4), flicker_intensity=round(amp, 4),
                             flicker_movement=round(move, 4), off_by_default=bool(fl & LIGHT_OFF_BY_DEFAULT))
            elif sig == b"FNAM" and len(d) >= 4:
                light["fade"] = round(struct.unpack_from("<f", d)[0], 4)
        out[fid] = light
    return out


def cell_lighting(fields, plugin_name="Skyrim.esm"):
    """The Skyrim cell's own lighting: XCLL (ambient, directional, fog near colours, fog near / far, ..., directional
    ambient x6, specular, fresnel, fog far colour, fog max, light fade begin / end, inherit flags), LTMP lighting
    template, XCIM image space. None when the cell has none of them."""
    out = {}
    for sig, d in fields:
        if sig == b"XCLL" and len(d) >= 12:
            out.update(ambient=_rgb(d, 0), directional=_rgb(d, 4), fog_near_color=_rgb(d, 8))
            if len(d) >= 64:
                # verified layout (xEdit wbDefinitionsTES5 XCLL + wbDefinitionsCommon wbAmbientColors): directional
                # rotation XY / Z (s32 degrees) at 20 / 24, directional fade at 28, the six directional ambient colours
                # X+ X- Y+ Y- Z+ Z- at 40 .. 60, specular 64, fresnel power 68
                rxy, rz = struct.unpack_from("<ii", d, 20)
                out.update(directional_rotation=[rxy, rz],
                           directional_fade=round(struct.unpack_from("<f", d, 28)[0], 4),
                           directional_ambient=_ambient6(d, 40))
            if len(d) >= 92:
                out.update(fog_far_color=_rgb(d, 72), light_fade_begin=round(struct.unpack_from("<f", d, 80)[0], 1),
                           light_fade_end=round(struct.unpack_from("<f", d, 84)[0], 1),
                           inherits=struct.unpack_from("<I", d, 88)[0])
        elif sig == b"LTMP" and len(d) >= 4 and struct.unpack_from("<I", d)[0]:
            out["template"] = skyrimrefs.formkey(struct.unpack_from("<I", d)[0], plugin_name)
        elif sig == b"XCIM" and len(d) >= 4 and struct.unpack_from("<I", d)[0]:
            out["image_space"] = skyrimrefs.formkey(struct.unpack_from("<I", d)[0], plugin_name)
    return out or None


AMBIENT_AXES = ("x+", "x-", "y+", "y-", "z+", "z-")


def _ambient6(d, off) -> dict:
    """The six directional ambient colours (wbAmbientColors: X+ X- Y+ Y- Z+ Z-, RGBx each) from offset `off`."""
    return {k: _rgb(d, off + 4 * i) for i, k in enumerate(AMBIENT_AXES)}


def _xlig(data):
    """REFR XLIG (xEdit wbDefinitionsTES5, verified): FOV offset, fade offset ("Fade 1.35+/-"), end distance cap,
    shadow depth bias (f32 each). None when the reference has none."""
    for sig, d in fo4land.iter_subrecords(data):
        if sig == b"XLIG" and len(d) >= 8:
            fov, fade = struct.unpack_from("<ff", d)
            return {"fov_delta": round(fov, 4), "fade_delta": round(fade, 4)}
    return None


def _xrds(data):
    for sig, d in fo4land.iter_subrecords(data):
        if sig == b"XRDS" and len(d) >= 4:
            return struct.unpack_from("<f", d)[0]
    return None


def _cells(p):
    """Yield (cell fid, cell fields, children group (start, end) or None) for every CELL in the CELL top group."""
    rng = p.top_group(b"CELL")
    if rng is None:
        return
    for blk in fo4land.iter_items(p.buf, *rng):
        if blk[0] != "GRUP" or blk[4] != 2:
            continue
        for sub in fo4land.iter_items(p.buf, blk[1] + 24, blk[2]):
            if sub[0] != "GRUP" or sub[4] != 3:
                continue
            pending = None                                   # a CELL waiting for its children group
            for item in fo4land.iter_items(p.buf, sub[1] + 24, sub[2]):
                if item[0] == "GRUP":
                    if item[4] == 6 and pending and struct.unpack("<I", item[3])[0] == pending[0]:
                        yield pending[0], pending[1], (item[1] + 24, item[2])
                        pending = None
                    continue
                if pending:
                    yield pending[0], pending[1], None
                typ, off, flags, fid = item
                pending = ((fid, list(fo4land.iter_subrecords(fo4land.record_data(p.buf, off))))
                           if typ == b"CELL" and not flags & skyrimrefs.DELETED else None)
            if pending:
                yield pending[0], pending[1], None


def _is_interior(fields):
    for sig, d in fields:
        if sig == b"DATA" and len(d) >= 1:
            return bool(d[0] & INTERIOR)
    return False


def _edid(fields):
    for sig, d in fields:
        if sig == b"EDID":
            return fo4land.zstring(d)
    return ""


def _children(p, rng):
    """Yield (type, record flags, fid, persistent group?, fields) for the placed records under a cell children group."""
    for item in fo4land.iter_items(p.buf, *rng):
        if item[0] != "GRUP":
            continue
        _g, off, gend, _label, gtype = item
        if gtype not in (8, 9):
            continue
        for typ, roff, flags, fid in fo4land.iter_items(p.buf, off + 24, gend):
            if typ == "GRUP" or typ not in skyrimrefs.PLACED:
                continue
            yield typ, flags, fid, gtype == 8, fo4land.record_data(p.buf, roff)


def _navmeshes(p, rng, plugin_name="Skyrim.esm", defaults=None):
    """The cell's navmeshes (NAVM records in its children groups) as Starfield-ready data (skyrimnavmesh.to_starfield,
    Skyrim units) with FormIDs as form keys: parent cell, linked navmeshes and doors stay Skyrim's for the writer to
    map. Navmeshes that do not read are reported, not raised."""
    from . import skyrimnavmesh
    out, bad = [], []
    for item in fo4land.iter_items(p.buf, *rng):
        if item[0] != "GRUP" or item[4] not in (8, 9):
            continue
        for typ, roff, flags, fid in fo4land.iter_items(p.buf, item[1] + 24, item[2]):
            if typ != b"NAVM" or flags & skyrimrefs.DELETED:
                continue
            fields = skyrimnavmesh.navm_fields(fo4land.iter_subrecords(fo4land.record_data(p.buf, roff)))
            key = skyrimrefs.formkey(fid, plugin_name)
            try:
                nm = skyrimnavmesh.parse_skyrim(fields["nvnm"] or b"")
            except skyrimnavmesh.NavmeshError as e:
                bad.append({"formkey": key, "reason": str(e)})
                continue
            sf = skyrimnavmesh.to_starfield(nm, defaults)
            fk = lambda f: skyrimrefs.formkey(f, plugin_name) if f else None     # noqa: E731
            sf["parent"] = {"cell": fk(nm["parent"]["cell"])} if "cell" in nm["parent"] else \
                {"world": fk(nm["parent"]["world"]), "grid": list(nm["parent"]["grid"])}
            for l in sf["edge_links"]:
                l["navmesh"] = fk(l["navmesh"])
            for d in sf["door_links"]:
                d["door"] = fk(d["door"])
            out.append({"formkey": key, "record_flags": flags, "problems": skyrimnavmesh.check(nm),
                        "geometry": sf})
    return out, bad


def list_interiors(esm: str) -> list:
    """[{edid, form_id, refs, lights, doors, actors, coc}] of every interior cell, sorted by EditorID."""
    out = []
    with fo4land.Plugin(esm) as p:
        bases = skyrimrefs.read_bases(p, ("STAT", "LIGH", "DOOR"))
        for fid, fields, rng in _cells(p):
            if not _is_interior(fields):
                continue
            c = {"edid": _edid(fields), "form_id": "%08X" % fid, "refs": 0, "lights": 0, "doors": 0, "actors": 0,
                 "coc": False}
            for typ, flags, _rf, _pers, data in (_children(p, rng) if rng else ()):
                if flags & skyrimrefs.DELETED:
                    continue
                if typ == b"ACHR":
                    c["actors"] += 1
                    continue
                c["refs"] += 1
                base = skyrimrefs._parse_ref(data)["base"]
                btype, bedid, _m = bases.get(base, (None, "", ""))
                c["lights"] += btype == "Light"
                c["doors"] += btype == "Door"
                c["coc"] |= bedid == COC_MARKER
            out.append(c)
    return sorted(out, key=lambda c: c["edid"].lower())


AUTOMATIC_DOOR = 0x02                     # DOOR FNAM flag: a walk-in load door (Skyrim and Starfield, xEdit)


def _xtel(data):
    """(destination door fid, position, rotation, flags) of a reference's XTEL, or None. Skyrim and Starfield share
    the layout (door, pos 3f, rot 3f, flags u32: no alarm / no load screen / relative position; xEdit)."""
    for sig, d in fo4land.iter_subrecords(data):
        if sig == b"XTEL" and len(d) >= 28:
            door, *pr = struct.unpack_from("<I6f", d)
            flags = struct.unpack_from("<I", d, 28)[0] if len(d) >= 32 else 0
            return door, list(pr[:3]), list(pr[3:]), flags
    return None


class Source:
    """One open Skyrim plugin, read once for any number of interior cells: bases, lights, the interior cells by
    EditorID and (on first use) an index of every persistent load door, interior or exterior."""

    def __init__(self, p, plugin_name="Skyrim.esm", navmesh_defaults=None, strings=None, language="english"):
        self.p, self.plugin_name, self.navmesh_defaults = p, plugin_name, navmesh_defaults
        self._strings, self.language = strings, language    # strings: {id: text} (tests), else read on first use
        self._locations = None
        self.bases = skyrimrefs.read_bases(p)
        self.obstacles = skyrimrefs.obstacle_bases(p)
        self.lights = read_lights(p)
        self.cells, self.names = {}, {}           # lower EditorID -> (fid, fields, children range); fid -> EditorID
        for fid, fields, rng in _cells(p):
            if _is_interior(fields):
                self.cells.setdefault(_edid(fields).lower(), (fid, fields, rng))
                self.names[fid] = _edid(fields)
        self._doors = None
        self.door_world = {}                      # worldspace door fid -> its world's fid (filled by doors())
        self.door_disabled = set()                # worldspace doors Skyrim places Initially Disabled (filled by doors())
        self.door_ref = {}                        # worldspace door fid -> (base fid, pos, rot, scale) (filled by doors())
        self._auto_bases = None
        self.worlds = {}                          # lower world EditorID -> world fid (filled by doors())
        self._templates = None
        self._imgs = None

    def localized(self) -> bool:
        return bool(struct.unpack_from("<I", self.p.buf, 8)[0] & LOCALIZED)

    def strings(self) -> dict:
        """{string id: text} of the plugin's .STRINGS table (Data\\Strings, loose or in the Skyrim archives); {} when
        missing (names are then left out, with a warning)."""
        if self._strings is None:
            self._strings = {}
            path = getattr(self.p, "path", None)
            if path:
                from . import bsa
                stem = os.path.splitext(os.path.basename(path))[0].lower()
                raw = bsa.SkyrimArchives(os.path.dirname(os.path.abspath(path)))._read(
                    f"strings\\{stem}_{self.language}.strings")
                self._strings = read_strings(raw) if raw else {}
                if not self._strings:
                    print(f"WARNING: strings\\{stem}_{self.language}.strings not found: interior cells stay unnamed")
        return self._strings

    def text(self, d):
        """A FULL field's text: a string-table id in a localized plugin, else the zero-terminated text."""
        if d is None:
            return None
        if self.localized():
            return self.strings().get(struct.unpack_from("<I", d)[0]) if len(d) >= 4 else None
        return fo4land.zstring(d) or None

    def locations(self) -> dict:
        """{LCTN fid: {"editor_id", "full" (raw FULL or None), "parent" (PNAM fid or None)}}."""
        if self._locations is None:
            self._locations = {}
            rng = self.p.top_group(b"LCTN")
            for typ, off, flags, fid in (fo4land.iter_items(self.p.buf, *rng) if rng else ()):
                if typ == "GRUP" or flags & skyrimrefs.DELETED:
                    continue
                f = list(fo4land.iter_subrecords(fo4land.record_data(self.p.buf, off)))
                pn = _field(f, b"PNAM")
                self._locations[fid] = {"editor_id": _edid(f), "full": _field(f, b"FULL"),
                                        "parent": struct.unpack_from("<I", pn)[0] if pn and len(pn) >= 4 else None}
        return self._locations

    def cell_names(self, fields) -> dict:
        """{"name": the cell's FULL text, else its location's, else None; "location": {"formkey", "editor_id", "name"}
        of the cell's XLCN, or None}."""
        name = self.text(_field(fields, b"FULL"))
        xl = _field(fields, b"XLCN")
        loc = None
        if xl and len(xl) >= 4:
            lfid = struct.unpack_from("<I", xl)[0]
            L = self.locations().get(lfid)
            if L:
                loc = {"formkey": skyrimrefs.formkey(lfid, self.plugin_name), "editor_id": L["editor_id"],
                       "name": self.text(L["full"])}
        return {"name": name or (loc or {}).get("name"), "location": loc}

    def lighting_templates(self) -> dict:
        """{LGTM fid: {"ambient", "directional", "directional_rotation", "directional_fade", "directional_ambient"}}
        (LGTM DATA as XCLL up to the fog power, its own ambient colours "Unused"; DALC = the template's directional
        ambient; xEdit wbDefinitionsTES5, verified)."""
        if self._templates is None:
            self._templates = {}
            rng = self.p.top_group(b"LGTM")
            for typ, off, flags, fid in (fo4land.iter_items(self.p.buf, *rng) if rng else ()):
                if typ == "GRUP" or flags & skyrimrefs.DELETED:
                    continue
                for sig, d in fo4land.iter_subrecords(fo4land.record_data(self.p.buf, off)):
                    if sig == b"DATA" and len(d) >= 8:
                        t = self._templates.setdefault(fid, {})
                        t.update(ambient=_rgb(d, 0), directional=_rgb(d, 4))
                        if len(d) >= 32:
                            t.update(directional_rotation=list(struct.unpack_from("<ii", d, 20)),
                                     directional_fade=round(struct.unpack_from("<f", d, 28)[0], 4))
                    elif sig == b"DALC" and len(d) >= 24:    # the template's directional ambient (its DATA copy unused)
                        self._templates.setdefault(fid, {})["directional_ambient"] = _ambient6(d, 0)
        return self._templates

    def image_spaces(self) -> dict:
        """{IMGS fid: {"editor_id", "hdr", "cinematic", "tint"}} (xEdit wbDefinitionsTES5 IMGS, verified: HNAM eye adapt
        speed, bloom blur radius / threshold / scale, receive bloom threshold, white, sunlight scale, sky scale, eye
        adapt strength; CNAM saturation, brightness, contrast; TNAM tint amount + RGB floats)."""
        if getattr(self, "_imgs", None) is None:
            self._imgs = {}
            rng = self.p.top_group(b"IMGS")
            for typ, off, flags, fid in (fo4land.iter_items(self.p.buf, *rng) if rng else ()):
                if typ == "GRUP" or flags & skyrimrefs.DELETED:
                    continue
                e = {"editor_id": ""}
                for sig, d in fo4land.iter_subrecords(fo4land.record_data(self.p.buf, off)):
                    if sig == b"EDID":
                        e["editor_id"] = d.rstrip(b"\0").decode("cp1252", "replace")
                    elif sig == b"HNAM" and len(d) >= 36:
                        v = struct.unpack_from("<9f", d)
                        e["hdr"] = {"eye_adapt_speed": round(v[0], 3), "bloom_scale": round(v[3], 3),
                                    "white": round(v[5], 3), "eye_adapt_strength": round(v[8], 3)}
                    elif sig == b"CNAM" and len(d) >= 12:
                        sat, bri, con = struct.unpack_from("<3f", d)
                        e["cinematic"] = {"saturation": round(sat, 3), "brightness": round(bri, 3),
                                          "contrast": round(con, 3)}
                    elif sig == b"TNAM" and len(d) >= 16:
                        t = struct.unpack_from("<4f", d)
                        e["tint"] = [round(x, 3) for x in t]
                self._imgs[fid] = e
        return self._imgs

    def cell_lighting(self, fields) -> dict:
        """cell_lighting, with the colours the cell takes from its lighting template filled in: an XCLL inherit flag
        (0x1 ambient, 0x2 directional) means the cell's own colour field is unused (owner's MorthalAlvasHouse: ambient
        0,0,0 written, house dark); a cell with a template and no XCLL takes both. Listed in "from_template"."""
        lt = cell_lighting(fields, self.plugin_name)
        ltmp = next((struct.unpack_from("<I", d)[0] for sig, d in fields if sig == b"LTMP" and len(d) >= 4), 0)
        tpl = self.lighting_templates().get(ltmp) if ltmp else None
        from . import lightoverlay
        return lightoverlay.merge_template(lt, tpl)

    def doors(self) -> dict:
        """{door fid: (cell fid, or None for a worldspace door, (dest fid, pos, rot, flags))} of every persistent
        reference with a teleport (XTEL): worldspace doors first, then interior ones (Skyrim pairs them both ways)."""
        if self._doors is not None:
            return self._doors
        found = {}
        p = self.p

        def walk(s, e, world):
            for item in fo4land.iter_items(p.buf, s, e):
                if item[0] == "GRUP":
                    # a world's children group (type 1) is labelled with the world's FormID
                    walk(item[1] + 24, item[2], struct.unpack("<I", item[3])[0] if item[4] == 1 else world)
                    continue
                typ, off, flags, fid = item
                if typ == b"WRLD" and not flags & skyrimrefs.DELETED:
                    self.worlds.setdefault(_edid(list(fo4land.iter_subrecords(fo4land.record_data(p.buf, off)))).lower(), fid)
                elif typ == b"REFR" and flags & skyrimrefs.PERSISTENT and not flags & skyrimrefs.DELETED:
                    x = _xtel(fo4land.record_data(p.buf, off))
                    if x:
                        found[fid] = (None, x)
                        self.door_world[fid] = world
                        r = skyrimrefs._parse_ref(fo4land.record_data(p.buf, off))
                        self.door_ref[fid] = (r["base"], r["pos"], r["rot"], r["scale"])
                        if flags & skyrimrefs.DISABLED:
                            self.door_disabled.add(fid)
        rng = p.top_group(b"WRLD")
        if rng:
            walk(*rng, None)
        for cfid, _fields, crng in self.cells.values():
            for typ, flags, fid, pers, data in (_children(p, crng) if crng else ()):
                if typ == b"REFR" and (pers or flags & skyrimrefs.PERSISTENT) and not flags & skyrimrefs.DELETED:
                    x = _xtel(data)
                    if x:
                        found[fid] = (cfid, x)
        self._doors = found
        return found

    def auto_door_bases(self) -> set:
        """{DOOR fid} of the walk-in load doors: DOOR records with FNAM's Automatic flag (0x02; Skyrim's
        AutoLoadDoor01, verified: FNAM 02, model AutoLoadMarker01.nif)."""
        if self._auto_bases is None:
            self._auto_bases = set()
            rng = self.p.top_group(b"DOOR")
            for typ, off, flags, fid in (fo4land.iter_items(self.p.buf, *rng) if rng else ()):
                if typ == "GRUP" or flags & skyrimrefs.DELETED:
                    continue
                fn = next((d for sig, d in fo4land.iter_subrecords(fo4land.record_data(self.p.buf, off))
                           if sig == b"FNAM" and len(d) >= 1), None)
                if fn is not None and fn[0] & AUTOMATIC_DOOR:
                    self._auto_bases.add(fid)
        return self._auto_bases

    def connected(self, start: str, depth: int) -> list:
        """EditorIDs of the interior cells reachable from `start` through at most `depth` interior-to-interior load
        doors (breadth first, `start` first). Doors to the worldspace end a path."""
        first = self.cells.get(start.lower())
        if first is None:
            raise KeyError(f"interior cell {start!r} not found")
        doors = self.doors()
        by_cell = {}
        for fid, (cfid, x) in doors.items():
            if cfid is not None:
                by_cell.setdefault(cfid, []).append(x[0])
        seen, frontier = [first[0]], [first[0]]
        for _ in range(max(depth, 0)):
            nxt = []
            for cfid in frontier:
                for dest in by_cell.get(cfid, ()):
                    there = doors.get(dest, (None,))[0]
                    if there is not None and there not in seen:
                        seen.append(there)
                        nxt.append(there)
            frontier = nxt
        return [self.names[c] for c in seen]

    def from_world(self, world: str, depth: int = 1) -> list:
        """EditorIDs of the interior cells with a load door into the worldspace `world` (EditorID, e.g. WhiterunWorld:
        a city's houses), sorted, then those `depth` interior-to-interior doors further on (a cellar, catacombs), ring by
        ring. KeyError if no such world."""
        doors = self.doors()
        wfid = self.worlds.get(world.lower())
        if wfid is None:
            raise KeyError(f"worldspace {world!r} not found")
        first = {cfid for cfid, x in doors.values() if cfid is not None and self.door_world.get(x[0]) == wfid}
        out = sorted(first, key=lambda c: self.names[c].lower())
        seen, frontier = set(first), first
        for _ in range(max(depth, 0)):
            nxt = set()
            for cfid, x in doors.values():
                if cfid in frontier:
                    there = doors.get(x[0], (None,))[0]
                    if there is not None and there not in seen:
                        nxt.add(there)
            out += sorted(nxt, key=lambda c: self.names[c].lower())
            seen |= nxt
            frontier = nxt
        return [self.names[c] for c in out]

    def ref_count(self, cfid: int) -> int:
        """Placed records in an interior cell (cheap: headers only)."""
        rng = next((r for f, _x, r in self.cells.values() if f == cfid), None)
        return sum(1 for _ in _children(self.p, rng)) if rng else 0

    def linked_pairs(self, min_refs: int = 30) -> list:
        """[(cell A, cell B, total placed records)] of interior cells joined by a load door both ways, each with at
        least `min_refs` placed records (a real room, not a stub), smallest first: the cheapest door test."""
        doors = self.doors()
        pairs = set()
        for fid, (cfid, x) in doors.items():
            there = doors.get(x[0])
            if cfid is not None and there and there[0] is not None and there[0] != cfid and there[1][0] == fid:
                pairs.add(tuple(sorted((cfid, there[0]))))
        counts = {}
        out = []
        for a, b in pairs:
            for c in (a, b):
                if c not in counts:
                    counts[c] = self.ref_count(c)
            if counts[a] >= min_refs and counts[b] >= min_refs:
                x, y = sorted((self.names[a], self.names[b]), key=str.lower)
                out.append((x, y, counts[a] + counts[b]))
        return sorted(out, key=lambda t: (t[2], t[0].lower()))

    def export(self, edid: str) -> dict:
        """Schema-v2 export of one interior cell (by EditorID, case-insensitive): refs (with type / model / transform),
        deferred_refs (actors, placed hazards, unknown bases), "arrival" {pos, rot, source}, per-door teleport links
        (with the destination door's cell: an interior EditorID or "exterior") and the cell's navmeshes."""
        p, plugin_name, bases, lights = self.p, self.plugin_name, self.bases, self.lights
        hit = self.cells.get(edid.lower())
        if hit is None:
            raise KeyError(f"interior cell {edid!r} not found")
        cfid, fields, rng = hit
        name = _edid(fields)
        refs, deferred, doors, cocs = [], [], [], []
        for typ, flags, fid, pers, data in (_children(p, rng) if rng else ()):
            if flags & skyrimrefs.DELETED:
                continue
            r = skyrimrefs._parse_ref(data)
            if r["pos"] is None:
                continue
            btype, bedid, model = bases.get(r["base"], (None, "", ""))
            entry = {"formkey": skyrimrefs.formkey(fid, plugin_name), "type": btype or "?", "base_editor_id": bedid,
                     "base_formkey": skyrimrefs.formkey(r["base"], plugin_name) if r["base"] else None,
                     "model": model, "pos": r["pos"], "rot": r["rot"], "scale": r["scale"],
                     "disabled": flags & skyrimrefs.DISABLED, "record_flags": flags,
                     "persistent": bool(pers or flags & skyrimrefs.PERSISTENT),
                     "enable_parent": None if r["xesp"] is None else
                     {"reference": skyrimrefs.formkey(r["xesp"][0], plugin_name), "flags": r["xesp"][1]}}
            if r["base"] in self.obstacles:
                entry["obstacle"] = True
            if r["xapr"]:
                entry["activate_parents"] = [{"reference": skyrimrefs.formkey(f, plugin_name), "delay": round(s, 3)}
                                             for f, s in r["xapr"]]
                entry["parent_activate_only"] = bool(r["xapd"] & 1)
            if btype == "Light" and r["base"] in lights:
                light = dict(lights[r["base"]])
                xr = _xrds(data)
                if xr is not None:
                    light["ref_radius"] = round(xr, 2)
                    light["base_radius"] = light["radius"]
                    # the reference's offset to its base's radius (MIN_LIGHT_RADIUS above)
                    light["radius"] = round(max(MIN_LIGHT_RADIUS, light["radius"] + xr), 2)
                xl = _xlig(data)
                if xl:
                    light["ref_fade_delta"] = xl["fade_delta"]     # recorded only; the build does not use it yet
                # 2026-12-04 (owner, Sven and Hilde's house washed out): a shadow spotlight (LIGH flag 0x400) is a cone,
                # as a lighting mod's already were (lightoverlay.spot_data). Without "spot", Sven's FarmSpotlight01
                # (45 degrees, 80 m, fade 1 + 2) passed lightmodel.fill_split as a light over the whole room and became
                # a near-white environment ambient of 1.36 (other houses 0 - 0.013): the room went flat and grey-white.
                from . import lightoverlay
                sp = lightoverlay.spot_data(light, r["rot"], xl["fov_delta"] if xl else None)
                if sp:
                    light["spot"] = sp
                entry["light"] = light
            x = _xtel(data)
            if x:
                there = self.doors().get(x[0])
                entry["teleport_destination"] = {
                    "door": skyrimrefs.formkey(x[0], plugin_name), "pos": x[1], "rot": x[2], "flags": x[3],
                    "cell": None if there is None else "exterior" if there[0] is None else self.names[there[0]]}
            if typ == b"ACHR":
                entry["reason"] = "placed actor: NPCs are not translated"
                deferred.append(entry)
            elif btype is None:
                entry["reason"] = f"base {entry['base_formkey']} is not a placeable record read here"
                deferred.append(entry)
            elif typ != b"REFR":
                entry["reason"] = f"{typ.decode()} (placed hazard / projectile / beam): not translated"
                deferred.append(entry)
            else:
                refs.append(entry)
                if btype == "Door":
                    doors.append((fid, entry))
                if bedid == COC_MARKER:
                    cocs.append(entry)
        navmeshes, bad_navmeshes = (_navmeshes(p, rng, plugin_name, self.navmesh_defaults) if rng else ([], []))
        if cocs:
            arrival = {"pos": cocs[0]["pos"], "rot": cocs[0]["rot"], "source": "COCMarkerHeading in the cell"}
        else:
            mine = {fid for fid, _e in doors}
            ins = [(x[1], x[2], fid) for fid, (_c, x) in self.doors().items() if x[0] in mine]
            if ins:
                pos, rot, via = ins[0]
                arrival = {"pos": pos, "rot": rot,
                           "source": f"teleport destination of door {skyrimrefs.formkey(via, plugin_name)}"}
            elif doors:
                arrival = {"pos": doors[0][1]["pos"], "rot": doors[0][1]["rot"],
                           "source": "position of the cell's first door (no teleport into it found)"}
            else:
                arrival = None
        names = self.cell_names(fields)
        return {"schema_version": 2, "cell": name, "cell_formkey": skyrimrefs.formkey(cfid, plugin_name),
                "name": names["name"], "location": names["location"],
                "interior": True, "source": plugin_name, "lighting": self.cell_lighting(fields), "refs": refs,
                "deferred_refs": deferred, "arrival": arrival,
                "load_doors": [e["formkey"] for _f, e in doors if "teleport_destination" in e],
                "navmeshes": navmeshes, "unreadable_navmeshes": bad_navmeshes}


def export_interior(esm: str, edid: str, plugin_name: str = "Skyrim.esm", navmesh_defaults=None) -> dict:
    """Schema-v2 export of one interior cell (Source.export)."""
    with fo4land.Plugin(esm) as p:
        return Source(p, plugin_name, navmesh_defaults).export(edid)


def pick_cells(src: Source, names=(), find="", connected_from="", depth=1, limit=0, smallest_pair=False,
               from_world="") -> list:
    """The batch's interior EditorIDs, in order, without repeats: `names`, then cells whose EditorID matches the regex
    `find`, then the cells `depth` load doors from `connected_from`, then the cells opening on the worldspace
    `from_world` and those `depth` doors further (Source.from_world), then (`smallest_pair`) the smallest two rooms
    Skyrim joins by a load door (linked_pairs). Unknown names raise KeyError. `limit` > 0 caps."""
    out, seen = [], set()

    def add(n):
        hit = src.cells.get(n.lower())
        if hit is None:
            raise KeyError(f"interior cell {n!r} not found")
        if n.lower() not in seen:
            seen.add(n.lower())
            out.append(src.names[hit[0]])
    for n in names:
        add(n)
    if find:
        rx = re.compile(find, re.I)
        for n in sorted(src.names.values(), key=str.lower):
            if rx.search(n):
                add(n)
    if connected_from:
        for n in src.connected(connected_from, depth):
            add(n)
    if from_world:
        for n in src.from_world(from_world, depth):
            add(n)
    if smallest_pair:
        pairs = src.linked_pairs()
        if pairs:
            add(pairs[0][0])
            add(pairs[0][1])
    return out[:limit] if limit > 0 else out


def link_load_doors(exports: list, exterior: bool = False) -> dict:
    """Pair the batch's load doors: a door whose Skyrim teleport lands at a door placed in another cell of the batch
    gets "teleport" {door, cell, pos, rot, flags} (Skyrim form key and units; PluginSpike maps them). Returns counts:
    linked, and unlinked by reason (to the worldspace, to a cell outside the batch, destination door unknown). exterior:
    doors to the worldspace get "teleport" with cell "exterior" too (counted as to_exterior)."""
    linked_out = 0
    where = {}
    for e in exports:
        for r in e["refs"]:
            if r["type"] == "Door":
                where[r["formkey"]] = e["cell"]
    linked, unlinked = 0, {}
    for e in exports:
        for r in e["refs"]:
            t = r.get("teleport_destination")
            if not t or r["type"] != "Door":
                continue
            dest = where.get(t["door"])
            if dest is None and t.get("cell") == "exterior" and exterior:
                # to the worldspace: PluginSpike links it to the exterior plugin's door (EXTERIOR_DIR) when that door
                # was placed there as a load door (make_skyrim_objects.py stage --interiors)
                r["teleport"] = {"door": t["door"], "cell": "exterior", "pos": t["pos"], "rot": t["rot"],
                                 "flags": t.get("flags", 0)}
                linked_out += 1
                continue
            if dest is not None:
                r["teleport"] = {"door": t["door"], "cell": dest, "pos": t["pos"], "rot": t["rot"],
                                 "flags": t.get("flags", 0)}
                linked += 1
                continue
            r.pop("teleport", None)
            why = ("to the worldspace (exterior plugin: not linked yet)" if t.get("cell") == "exterior" else
                   "destination door not found" if t.get("cell") is None else
                   f"to a cell outside the batch ({t['cell']})")
            unlinked[why] = unlinked.get(why, 0) + 1
    return {"linked": linked, "to_exterior": linked_out, "unlinked": unlinked}


def exterior_doors(src, exports: list, world: str = "") -> list:
    """The worldspace's load doors that lead into a door placed in the batch: [{"src": exterior door form key,
    "teleport": {"door", "cell", "pos", "rot", "flags"}}] (Skyrim form keys and units). make_skyrim_objects.py stage
    --interiors places these as load doors; PluginSpike (EXTERIOR_DOORS) sets their teleports. `world` (an EditorID):
    only that worldspace's doors (a city's interiors: not the Tamriel doors that lead into the same cells).
    "disabled": True when Skyrim places the door Initially Disabled (2026-12-08: Riften's Ratway porthole into the
    Thieves Guild, 02D2DD, opened by a quest); PluginSpike leaves it closed, as a new game shows it.
    "auto": {"pos", "rot", "scale"} (Skyrim units, radians) when the door is a walk-in load door (Source.auto_door_bases;
    2026-12-08: Dawnstar's two mines, AutoLoadDoor01 at their entrances): an invisible marker the exterior conversion
    leaves out, so PluginSpike places Starfield's own walk-in door at this spot instead of overriding one."""
    where = {r["formkey"]: e["cell"] for e in exports for r in e["refs"] if r["type"] == "Door"}
    doors = src.doors()
    wfid = src.worlds.get(world.lower()) if world else None
    if world and wfid is None:
        raise KeyError(f"worldspace {world!r} not found")
    out = []
    for fid, (cfid, x) in sorted(doors.items()):
        if cfid is not None or (wfid is not None and src.door_world.get(fid) != wfid):
            continue
        dest = skyrimrefs.formkey(x[0], src.plugin_name)
        if dest in where:
            out.append({"src": skyrimrefs.formkey(fid, src.plugin_name),
                        "teleport": {"door": dest, "cell": where[dest], "pos": x[1], "rot": x[2], "flags": x[3]}})
            if fid in src.door_disabled:
                out[-1]["disabled"] = True
            ref = src.door_ref.get(fid)
            if ref and ref[0] in src.auto_door_bases():
                out[-1]["auto"] = {"pos": ref[1], "rot": ref[2], "scale": ref[3]}
    return out


def mark_auto_doors(exports: list, auto_bases: set, plugin: str = "Skyrim.esm") -> int:
    """Mark the batch's walk-in load doors (a DOOR base with the Automatic flag, Source.auto_door_bases: Skyrim's
    AutoLoadDoor01, an invisible marker that loads when walked into) "auto_door": True; PluginSpike places Starfield's
    own walk-in door there (2026-12-14, Bleak Falls' back exit: as a plain door with the invisible marker it could
    neither be walked into nor pressed). Returns how many."""
    keys = {skyrimrefs.formkey(fid, plugin) for fid in auto_bases}
    n = 0
    for e in exports:
        for r in e["refs"]:
            if r.get("type") == "Door" and r.get("base_formkey") in keys:
                r["auto_door"] = True
                n += 1
    return n


def is_gate(r) -> bool:
    """A reference that shuts a way and that Skyrim opens by script: an activator with a door's, gate's or portcullis's
    model (portcullises, the claw door's parts, rotating and secret doors; docs/interior/skyrim-interiors.md "Gates").
    Nothing opens it here yet, so PluginSpike leaves it out like a room door (INNER_DOORS)."""
    model = r.get("model") or ""
    return (r.get("type") == "Activator" and bool(GATE_MODEL.search(model))
            and not NOT_GATE_FILE.search(model.replace("/", "\\").rsplit("\\", 1)[-1]))


def plugin_cell(export: dict, selected_refs: list, batch_navmeshes=None, geometry=None, light_rig=False,
               rig_light_scale=None, rig_fill=False, rig_shadow_clear_m=0.0,
               rig_tone_exp=None, rig_fill_without_daylight=False) -> dict:
    """The cell JSON PluginSpike reads (`cell`, `refs` with formkey / type / base_editor_id / model / pos / rot / scale /
    disabled): the references selected for conversion, every light (with its Skyrim "light" data: PluginSpike makes a
    Starfield light per distinct Skyrim light), the cell's "skyrim_lighting", and one COCMarkerHeading at the arrival
    point when the cell has none of its own. Linked load doors (link_load_doors) carry "teleport"; edge links to
    navmeshes outside `batch_navmeshes` (default: this cell's) are cut."""
    keep = {r["formkey"] for r in selected_refs}
    refs = []
    for r in export["refs"]:
        if r["formkey"] in keep or r["type"] == "Light" or r["base_editor_id"] == COC_MARKER:
            refs.append({k: r.get(k) for k in ("formkey", "type", "base_editor_id", "model", "pos", "rot", "scale",
                                               "disabled")})
            if "light" in r:
                refs[-1]["light"] = r["light"]
            if "teleport" in r:
                refs[-1]["teleport"] = r["teleport"]
            if r.get("obstacle"):
                refs[-1]["obstacle"] = True
            if is_gate(r):
                refs[-1]["gate"] = True
            if r.get("auto_door"):
                refs[-1]["auto_door"] = True
    arr = export.get("arrival")
    if arr and not any(r["base_editor_id"] == COC_MARKER for r in refs):
        z_up = [arr["pos"][0], arr["pos"][1], arr["pos"][2] + 10.0]     # 10 units up: spawn above the floor, not in it
        refs.append({"formkey": "ARRIVAL:" + export["cell"], "type": "Static", "base_editor_id": COC_MARKER,
                     "model": "", "pos": z_up, "rot": arr["rot"], "scale": 1.0, "disabled": 0})
    out = {"schema_version": 2, "cell": export["cell"], "cell_formkey": export.get("cell_formkey"), "refs": refs}
    # the cell's Skyrim name and location: PluginSpike writes them as the cell's FULL and XLCN (save / load screen)
    if export.get("name"):
        out["name"] = export["name"]
    if export.get("location"):
        out["location"] = export["location"]
    if export.get("navmeshes"):
        # edge links to navmeshes outside this cell cannot be written yet (no target): cut cleanly
        from . import skyrimnavmesh
        here = set(batch_navmeshes or ()) | {n["formkey"] for n in export["navmeshes"]}
        out["navmeshes"] = []
        for n in export["navmeshes"]:
            geo = skyrimnavmesh.cut_links(n["geometry"], here)
            # what PluginSpike copies into Mutagen as is (its grid is a flat Int16 run, see grid_shorts)
            geo["grid_raw"], geo["tail_int32"] = skyrimnavmesh.grid_shorts(geo), skyrimnavmesh.tail_int32(geo)
            out["navmeshes"].append({"formkey": n["formkey"], "geometry": geo})
    if export.get("lighting"):
        out["skyrim_lighting"] = export["lighting"]
    # Skyrim's eye adaptation for this room (fo4sf.lightmodel; PluginSpike multiplies the room's lumens by it unless
    # LIGHT_ADAPT is 0): measured over every reference of the cell, selected or not
    from . import lightmodel
    # each light's lumens fitted at the distance its light lands (lightmodel.distance_fit; PluginSpike multiplies by
    # "fit_scale" unless LIGHT_DISTANCE_FIT is 0)
    pts = lightmodel.sample_points(export["refs"])
    # 2026-11-29: lights right against a surface move into open space (lightmodel.clear_of_surfaces; geometry =
    # collision_geometry of the cell), before their lumens are fitted where their light lands
    # 2026-12-01: Starfield's own rig (lightmodel.starfield_rig) from the Skyrim lights as exported, before anything
    # below moves or splits them; PluginSpike places it in place of the converted lights when LIGHT_RIG is "starfield"
    if light_rig and geometry is not None:
        mean0 = lightmodel.room_mean_linear(export.get("lighting") or {}, export["refs"])
        scale0 = rig_light_scale if rig_light_scale is not None else (
            lightmodel.adaptation_scale(mean0) if mean0 is not None else 1.0)
        out["sf_rig"] = lightmodel.starfield_rig(export["refs"], export.get("lighting") or {}, *geometry,
                                                  light_scale=scale0, fill=rig_fill,
                                                  shadow_clear_m=rig_shadow_clear_m, tone_exp=rig_tone_exp,
                                                  fill_without_daylight=rig_fill_without_daylight)
    if geometry is not None:
        for r in refs:
            if r.get("type") == "Light" and isinstance(r.get("light"), dict):
                rad = float(r["light"].get("radius") or 0.0) / lightmodel.UNITS_PER_M
                new, moved, c0, c1 = lightmodel.clear_of_surfaces(r["pos"], rad, *geometry)
                if moved > 0:
                    r["light"] = dict(r["light"], moved_m=moved, clearance_m=[c0, c1], skyrim_pos=r["pos"])
                    r["pos"] = [round(v, 2) for v in new]
        # 2026-11-30: Skyrim's shadow-casting lights as Starfield shadow spotlights, aimed away from the nearer of
        # floor and ceiling (lightmodel.shadow_aim; PluginSpike places them)
        for r in refs:
            if r.get("type") == "Light" and isinstance(r.get("light"), dict) and not r.get("disabled"):
                aim = lightmodel.shadow_aim(r["pos"], r["light"], *geometry)
                if aim:
                    r["light"] = dict(r["light"], shadow_spot=aim["aim"], floor_m=aim["floor_m"],
                                      ceiling_m=aim["ceiling_m"])
    # 2026-11-29: a light that lights the whole room (lightmodel.fill_split) leaves its even part to the cell's
    # environment cube ("fill_ambient", make_skyrim_interior.write_ambient_cube) and stays a smaller light; not for
    # lights the game switches (initially disabled), whose ambient could not follow them
    fill = [0.0, 0.0, 0.0]
    for r in refs:
        if r.get("type") == "Light" and isinstance(r.get("light"), dict) and not r.get("disabled"):
            sp = lightmodel.fill_split(r["light"], r["pos"], pts)
            if sp:
                fill = [a + b for a, b in zip(fill, sp["ambient"])]
                r["light"] = dict(r["light"], radius=sp["radius"], fade=sp["fade"], ref_fade_delta=0.0,
                                  fill={k: sp[k] for k in ("cover", "far_m", "ambient", "match_m")},
                                  skyrim_radius=r["light"].get("radius"), skyrim_fade=r["light"].get("fade"),
                                  skyrim_ref_fade_delta=r["light"].get("ref_fade_delta", 0.0))
    if any(fill):
        out["fill_ambient"] = [round(v, 5) for v in fill]
    for r in refs:
        if r.get("type") == "Light" and isinstance(r.get("light"), dict):
            f, dm = lightmodel.distance_fit(r["light"], r["pos"], pts)
            if r["light"].get("fill"):              # a room fill's smaller light: matched nearer (FILL_MATCH_Q)
                dm = r["light"]["fill"]["match_m"]
            # 2026-11-29: the matched rule (lightmodel.match_scale; PluginSpike LIGHT_RULE "match", the default); the old
            # fit stays in the JSON for LIGHT_RULE "area"
            r["light"] = dict(r["light"], fit_scale=round(f, 2), fit_distance_m=None if dm is None else round(dm, 2),
                              match_scale=round(lightmodel.match_scale(r["light"], dm), 4))
            # 2026-12-01: window daylight / hearth (lightmodel.light_role; PluginSpike DAYLIGHT_*, HEARTH_POWER)
            role = lightmodel.light_role(r)
            if role:
                r["light"]["role"] = role
            # 2026-12-01: a window light's tilted shadow spot (lightmodel.window_aim; PluginSpike WINDOW_SPOTS)
            if role == "daylight" and geometry is not None:
                aim = lightmodel.window_aim(r["pos"], *geometry)
                if aim:
                    r["light"]["window_aim"] = aim
    mean = lightmodel.room_mean_linear(export.get("lighting") or {}, export["refs"])
    if mean is not None:
        out["skyrim_mean_light"] = round(mean, 4)
        out["light_scale"] = round(lightmodel.adaptation_scale(mean), 4)
    return out


def activation_links(exports: list, placed) -> list:
    """Skyrim's activate parents (XAPR) of a batch, one entry per link: what wires a pull chain to its gate and blades, a
    pressure plate to its trap, a trigger box to the draugr it wakes. placed: formkeys the build places. "missing" names
    the ends it does not ("parent", "child"; "parent unknown": in no cell of the batch).

    Starfield has no such field (2026-12-14: none of Starfield.esm's 3,291,860 references has an XAPR, nor does Mutagen's
    PlacedObject): there the parent carries the script DefaultActivateLinkedRefOnActivate and links to the child (XLKR).
    That needs both ends to be activators, and the build still places them as statics, so the links are kept as data."""
    entries = {r["formkey"]: r for e in exports for r in e["refs"] + e["deferred_refs"]}
    out = []
    for e in exports:
        for r in e["refs"] + e["deferred_refs"]:
            for link in r.get("activate_parents") or ():
                parent = entries.get(link["reference"])
                missing = ["parent unknown"] if parent is None else [] if link["reference"] in placed else ["parent"]
                missing += [] if r["formkey"] in placed else ["child"]
                out.append({"cell": e["cell"], "parent": link["reference"],
                            "parent_base": parent["base_editor_id"] if parent else None,
                            "parent_type": parent["type"] if parent else None, "child": r["formkey"],
                            "child_base": r["base_editor_id"], "child_type": r["type"], "delay_s": link["delay"],
                            "parent_activate_only": r["parent_activate_only"], "missing": missing})
    return out


def collision_geometry(refs, archives, cache=None):
    """(points in metres (N x 3), triangles (M x 3)) of the Skyrim collision of every enabled, modelled, non-light
    reference (2026-11-29, lightmodel.clear_of_surfaces), in world space; None when nothing has collision. archives:
    bsa.SkyrimArchives; cache: model -> (points, triangles) or None, shared across cells."""
    import numpy as np
    from fo4sf import exterior, lightmodel, nif as nifmod, skyrimnif
    cache = {} if cache is None else cache
    pts, tris, n = [], [], 0
    for r in refs:
        m = r.get("model")
        if not m or r.get("type") == "Light" or r.get("disabled"):
            continue
        if m not in cache:
            cache[m] = None
            data = archives.mesh(m)
            if data:
                try:
                    p, t = skyrimnif.collision_triangles(nifmod.parse(data))
                    if t:
                        cache[m] = (np.asarray(p, float), np.asarray(t, int))
                except Exception:              # noqa: BLE001  (a model we cannot read gives no collision)
                    pass
        g = cache[m]
        if g is None:
            continue
        rot = np.asarray(exterior.ref_matrix(r.get("rot") or (0, 0, 0))).reshape(3, 3)
        w = np.asarray(r["pos"], float) + float(r.get("scale") or 1.0) * g[0] @ rot.T
        tris.append(g[1] + n)
        pts.append(w / lightmodel.UNITS_PER_M)
        n += len(w)
    if not tris:
        return None
    return np.vstack(pts), np.vstack(tris)

