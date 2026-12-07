"""Skyrim's linked references (XLKR) of placed NPCs and the patrol / post markers they chain to, for make_schedule.py
(2026-12-06, owner, first guard run: Whiterun's guards "all congrogate in one area, dont seem to follow the actual
routine, location and schedule"; docs/npc/guards.md).

Skyrim places its guards at a holding spot north of Dragonsreach and sends each to its post or round through a linked
reference on the placed ACHR: a patrol package's "Patrol Start" / CWPatrolAndGuardContestedHold's "PathStart" is
"Linked reference", and the markers chain on, each with its own keyword-less XLKR to the next (WhiterunGuardPatrolMarker1
> 5b > 6 > ... back to 1). Starfield does the same (verified, Starfield.esm: Patrol [00002CE0] "Path Start" defaults to
Linked reference, DefaultPatrolLinkedRef [00035ACC]; Travel's "Place to Travel" to Near linked reference). Our
Whiterun had no XLKR at all, so every guard stayed where Skyrim stores them.

Links collects, from the references an NPC's packages or ACHR start at, every marker on the way, keyword-less links
only (keyworded ones are the civil war's: CWLinkGuardContested1 ...), as nodes PluginSpike places with their links:
    {source: {"kind": patrol | heading | marker | furniture, "base", "cell": "exterior" | Skyrim cell, "pos", "rot",
              "links": [next source]}}
A chain stops at the first marker outside the converted area (noted). A post outside it (Whiterun's gate guards stand
outside the walls, in Tamriel) gets a stand-in: the spot inside the area where one arrives through the load door
nearest to it (that door's destination's XTEL), when within STAND_IN_MAX units.

2026-12-06 (owner, second guard run: the gate guards stood together in the middle of the gate, not "on both sides of
the gate"): a stand-in keeps its post's place relative to the door, mirrored through it: the post's distance out from
the door (at most STAND_IN_DEPTH) and its side, turned the same way, on Skyrim's navmesh there (else drawn in towards the
arrival spot). A post farther than STAND_IN_MAX has none. A chain that starts outside the area but comes back into it
(Whiterun's lower porch round ends at the night post below Dragonsreach) starts where it comes back. Keyworded links
are kept when a converted package reads them (actor_links' keywords: DragonsreachPorchPatrol).

2026-12-07 (owner, third guard run: "theyre contained to whiterun, i know theres other ones by that exterior gate,
riverwood, etc."): a post in a world another build places (Links' elsewhere: worldspace FormIDs; make_schedule
--posts-elsewhere) gets no stand-in: that world's build places the guard at it. Whiterun's gate guards stand outside
the gate in Tamriel again (the Riverwood build), not mirrored inside the city.
"""
import math
import struct

try:
    from fo4sf import skyrimnavmesh
except ImportError:                                                     # pragma: no cover
    skyrimnavmesh = None

U = 70.0
MAX_CHAIN = 64                        # Whiterun's longest patrol: 21 markers
STAND_IN_MAX = 1024.0                 # units (14.6 m): a post farther from any door has no stand-in (Whiterun's gate
                                      # guards stand 300 from the gate; Exterior post A, by the stables, 2800)
STAND_IN_DEPTH = 384.0                # units: how far in from the arrival spot a mirrored post may stand
NAV_Z = 100.0                         # units: navmesh this close in height counts as under a point
INITIALLY_DISABLED = 0x800            # placed reference record flag (as town_npcs.py)
XESP_OPPOSITE = 0x1


def links_of(sky, ref):
    """[(keyword FormID or 0, reference FormID)] of a placed reference's XLKR."""
    out = []
    for s, d in sky.subs(ref):
        if s == b"XLKR" and len(d) >= 8:
            out.append(struct.unpack_from("<II", d))
    return out


def next_of(sky, ref):
    """The reference's keyword-less linked reference, or None."""
    return next((r for kw, r in links_of(sky, ref) if kw == 0 and r), None)


def place_of(sky, ref):
    """(position units, rotation radians) of a placed reference, or (None, None)."""
    d = next((d for s, d in sky.subs(ref) if s == b"DATA" and len(d) >= 24), None)
    if d is None:
        return None, None
    v = struct.unpack_from("<6f", d)
    return [round(c, 3) for c in v[:3]], [round(c, 5) for c in v[3:]]


def shown_at_start(sky, ref, _depth=0):
    """Whether a placed reference is there in a new game: not initially disabled, its enable parent in the state that
    shows it (as town_npcs.enable_state). 2026-12-07: the parent's own parents are followed (Whitewatch Tower's
    Stormcloak guards hang on dunTundraWatchtowerPOISonsEnableMarker, itself parented to the disabled
    CWGarrisonEnableMarkerImperialCampWhiterun: hidden at the start; one level showed them)."""
    rec = sky.records.get(ref)
    if rec is None or rec[2] & INITIALLY_DISABLED:
        return False
    xesp = next((d for s, d in sky.subs(ref) if s == b"XESP" and len(d) >= 4), None)
    if xesp is None:
        return True
    parent, = struct.unpack_from("<I", xesp, 0)
    opp = len(xesp) >= 5 and bool(xesp[4] & XESP_OPPOSITE)
    prec = sky.records.get(parent)
    if prec is None:
        parent_on = True
    elif _depth >= 8:
        parent_on = not prec[2] & INITIALLY_DISABLED
    else:
        parent_on = shown_at_start(sky, parent, _depth + 1)
    return parent_on != opp


def marker_kind(sky, ref):
    """What PluginSpike places for a chain point: 'patrol' (an idle marker: Starfield's PatrolIdleMarker), 'furniture'
    (the furniture this build places, else a heading marker), 'heading' (XMarkerHeading: a post faces its way) or
    'marker'."""
    base = sky.name_of(ref).get("base") or {}
    t, e = base.get("type"), (base.get("edid") or "").lower()
    if t == "IDLM":
        return "patrol"
    if t == "FURN":
        return "furniture"
    return "marker" if e == "xmarker" else "heading"


class Links:
    def __init__(self, sky, cell_names, ext_cells, elsewhere=()):
        self.sky = sky
        self.elsewhere = set(elsewhere or ())
        self.cell_names = set(cell_names or ())
        self.ext_cells = set(ext_cells or ())
        self.nodes = {}
        self.notes = []
        self._doors = None
        self._tris = None

    def key(self, ref):
        return f"{ref:06X}:Skyrim.esm"

    def area(self, ref):
        """'exterior' / the Skyrim cell EditorID when the reference is in the converted area, else None."""
        c = self.sky.cell_of.get(ref)
        if c is None:
            return None
        if c in self.ext_cells:
            return "exterior"
        e = self.sky.edid(c)
        return e if e in self.cell_names else None

    def where(self, ref):
        c = self.sky.cell_of.get(ref)
        return (self.sky.edid(c) if c else None) or (f"{c:08X}" if c else "?")

    def doors(self):
        """[(destination position, arrival position, arrival rotation, door FormID, outside arrival position, outside
        arrival rotation)]: load doors in the converted exterior whose destination is outside the area; the arrival
        spot is the destination door's own XTEL (where one comes out on our side), the outside one the door's XTEL."""
        if self._doors is None:
            self._doors = []
            for r in self.sky.by_type.get(b"REFR", []):
                if self.sky.cell_of.get(r) not in self.ext_cells:
                    continue
                xtel = next((d for s, d in self.sky.subs(r) if s == b"XTEL" and len(d) >= 28), None)
                if xtel is None:
                    continue
                dest, = struct.unpack_from("<I", xtel, 0)
                if self.area(dest) is not None:
                    continue                                    # into a converted interior: not a way out
                dpos, _r = place_of(self.sky, dest)
                v = struct.unpack_from("<6f", xtel, 4)
                opos, orot = [round(c, 3) for c in v[:3]], [round(c, 5) for c in v[3:]]
                back = next((d for s, d in self.sky.subs(dest) if s == b"XTEL" and len(d) >= 28), None)
                if back is not None:
                    v = struct.unpack_from("<6f", back, 4)
                    apos, arot = [round(c, 3) for c in v[:3]], [round(c, 5) for c in v[3:]]
                else:
                    apos, arot = place_of(self.sky, r)
                if dpos is not None and apos is not None:
                    self._doors.append((dpos, apos, arot, r, opos, orot))
        return self._doors

    def triangles(self):
        """Skyrim's navmesh triangles of the converted exterior cells [(a, b, c)] (units), for stand-ins."""
        if self._tris is None:
            self._tris = []
            for n in self.sky.by_type.get(b"NAVM", []) if skyrimnavmesh else []:
                if self.sky.cell_of.get(n) not in self.ext_cells:
                    continue
                d = next((bytes(d) for s, d in self.sky.subs(n) if s == b"NVNM"), None)
                try:
                    nm = skyrimnavmesh.parse_skyrim(d) if d else None
                except Exception:                                   # noqa: BLE001 (a navmesh we cannot read)
                    nm = None
                if not nm:
                    continue
                vs = nm["vertices"]
                self._tris += [tuple(vs[i] for i in t["v"]) for t in nm["triangles"]]
        return self._tris

    def ground(self, x, y, z):
        """The navmesh's height under (x, y) near z, or None (also None when there is no navmesh at all)."""
        for a, b, c in self.triangles():
            if min(abs(a[2] - z), abs(b[2] - z), abs(c[2] - z)) > NAV_Z * 3:
                continue
            h = _tri_height(x, y, a, b, c)
            if h is not None and abs(h - z) <= NAV_Z:
                return h
        return None

    def stand_in(self, ref):
        """The source key of a stand-in node for a reference outside the area, or None: its place relative to the
        nearest load door out (within STAND_IN_MAX units), mirrored through the door to our side (module doc). None
        for a reference in a world placed elsewhere (that world's build places what goes there)."""
        if self.placed_elsewhere(ref):
            return None
        pos, rot = place_of(self.sky, ref)
        if pos is None:
            return None
        best = None
        for door in self.doors():
            dist = math.dist(door[0][:2], pos[:2])
            if dist <= STAND_IN_MAX and (best is None or dist < best[0]):
                best = (dist, door)
        if best is None:
            return None
        _dpos, apos, arot, door, opos, orot = best[1]
        k = f"standin:{ref:06X}"
        if k not in self.nodes:
            spos, srot = mirrored(pos, rot or [0.0, 0.0, 0.0], opos, orot, apos, arot)
            spos = self.on_navmesh(spos, apos)
            self.nodes[k] = {"kind": "heading", "base": "XMarkerHeading", "cell": "exterior", "pos": spos,
                             "rot": srot, "links": [], "stand_in_for": [self.key(ref)], "door": self.key(door),
                             "skyrim": self.sky.edid(ref)}
        return k

    def placed_elsewhere(self, ref):
        """The EditorID of the world `ref` is in when another build places that world (elsewhere), else None."""
        w = self.sky.world_of(ref) if hasattr(self.sky, "world_of") else None
        return (self.sky.edid(w) or f"{w:08X}") if w is not None and w in self.elsewhere else None

    def reaches(self, ref):
        """Whether `ref` is in the converted area, or a chain from it (its links on) comes into it."""
        cur, seen = ref, set()
        while cur is not None and cur not in seen and len(seen) < MAX_CHAIN:
            if self.area(cur) is not None:
                return True
            seen.add(cur)
            cur = next_of(self.sky, cur)
        return False

    def on_navmesh(self, p, home):
        """p, or the first point on Skyrim's navmesh drawn from p towards home (the arrival spot), with the navmesh's
        height; p as it is when this area has no navmesh to read."""
        if not self.triangles():
            return p
        for i in range(11):
            t = i / 10.0
            x, y, z = (p[j] + (home[j] - p[j]) * t for j in range(3))
            h = self.ground(x, y, z)
            if h is not None:
                return [round(x, 3), round(y, 3), round(h, 3)]
        return list(home)

    def route(self, start, who=""):
        """The source key a link / package input to `start` resolves to, with every marker after it added as nodes
        (truncated at the first one outside the area). A start outside the area: where its chain comes into the area,
        else its stand-in, else None."""
        if self.area(start) is None:
            what = self.sky.edid(start) or self.key(start)
            cur, seen = next_of(self.sky, start), {start}
            while cur is not None and cur not in seen and len(seen) < MAX_CHAIN:
                if self.area(cur) is not None:
                    self.notes.append(f"{who}: {what} is in {self.where(start)}, outside the converted area: its chain "
                                      f"starts where it comes in, at {self.sky.edid(cur) or self.key(cur)}")
                    return self.route(cur, who)
                seen.add(cur)
                cur = next_of(self.sky, cur)
            k = self.stand_in(start)
            self.notes.append(f"{who}: {what} is in {self.where(start)}, outside the converted area: "
                              + (f"stand-in by the load door {self.nodes[k]['door']}, mirrored to our side" if k
                                 else "no load door near it; no link"))
            return k
        cur, prev, n = start, None, 0
        while cur is not None and n < MAX_CHAIN:
            n += 1
            k = self.key(cur)
            if k in self.nodes:                                 # a loop closed, or a chain met an earlier one
                if prev is not None and k not in self.nodes[prev]["links"]:
                    self.nodes[prev]["links"].append(k)
                break
            pos, rot = place_of(self.sky, cur)
            if pos is None:
                break
            base = self.sky.name_of(cur).get("base") or {}
            self.nodes[k] = {"kind": marker_kind(self.sky, cur), "base": base.get("edid"), "cell": self.area(cur),
                             "pos": pos, "rot": rot, "links": [], "skyrim": self.sky.edid(cur)}
            if prev is not None:
                self.nodes[prev]["links"].append(k)
            nxt = next_of(self.sky, cur)
            if nxt is not None and self.area(nxt) is None:
                self.notes.append(f"{who}: the chain from {self.sky.edid(start) or self.key(start)} leaves the "
                                  f"converted area after {self.sky.edid(cur) or k} (to {self.where(nxt)}); cut there")
                break
            prev, cur = k, nxt
        return self.key(start) if self.key(start) in self.nodes else None

    def actor_links(self, achr, who="", keywords=()):
        """[{"keyword": None | Skyrim keyword EditorID, "target": source key}] of a placed NPC's links: keyword-less
        ones, and keyworded ones whose keyword (EditorID) is in `keywords` (a converted package reads them); the rest
        noted."""
        out = []
        for kw, ref in links_of(self.sky, achr):
            kname = self.sky.edid(kw) if kw else None
            if kw and kname not in set(keywords or ()):
                self.notes.append(f"{who}: link {kname or f'{kw:08X}'} -> "
                                  f"{self.sky.edid(ref) or self.key(ref)} left out (keyworded, and no converted package "
                                  f"reads it: civil war / quests)")
                continue
            k = self.route(ref, who)
            if k:
                out.append({"keyword": kname, "target": k})
        return out


def mirrored(pos, rot, opos, orot, apos, arot):
    """A spot outside a door (pos, rot), relative to where one arrives outside (opos, orot), as the same spot on our
    side relative to where one arrives inside (apos, arot): the same distance out from the door (at most
    STAND_IN_DEPTH, at least 0) and the same side of it - through the door left and right swap, as one turns round -
    facing the same way relative to the door. Skyrim's heading: clockwise from +Y, forward = (sin, cos)."""
    def axes(yaw):
        return (math.sin(yaw), math.cos(yaw)), (math.cos(yaw), -math.sin(yaw))
    (ofx, ofy), (orx, ory) = axes(orot[2])
    dx, dy = pos[0] - opos[0], pos[1] - opos[1]
    out_, side = dx * ofx + dy * ofy, dx * orx + dy * ory
    out_ = min(max(out_, 0.0), STAND_IN_DEPTH)
    (ifx, ify), (irx, iry) = axes(arot[2])
    x = apos[0] + out_ * ifx - side * irx
    y = apos[1] + out_ * ify - side * iry
    yaw = arot[2] - (rot[2] - orot[2])
    yaw = math.atan2(math.sin(yaw), math.cos(yaw))
    return [round(x, 3), round(y, 3), round(apos[2], 3)], [0.0, 0.0, round(yaw, 5)]


def _tri_height(x, y, a, b, c):
    """The triangle's height under (x, y) if (x, y) is inside it (2D), else None."""
    (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = a[:3], b[:3], c[:3]
    d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(d) < 1e-9:
        return None
    l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / d
    l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / d
    l3 = 1.0 - l1 - l2
    if min(l1, l2, l3) < -1e-6:
        return None
    return l1 * z1 + l2 * z2 + l3 * z3
