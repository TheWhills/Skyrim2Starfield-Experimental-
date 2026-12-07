"""Guards go to their posts and patrols (2026-12-06, owner, first guard run: Whiterun's guards "all congrogate in one
area, dont seem to follow the actual routine, location and schedule"): scripts/npc/ref_links.py and make_schedule.py
carry Skyrim's linked references (XLKR) and patrol chains into actors.json, and PluginSpike places them. Synthetic
records only."""
import contextlib
import io
import json
import math
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_fo4land import grup, rec  # noqa: E402
from test_make_schedule import Z, pack  # noqa: E402
import make_schedule as M  # noqa: E402

u32 = lambda v: struct.pack("<I", v)                                  # noqa: E731
F = lambda v: struct.pack("<f", v)                                    # noqa: E731


def disabled(r: bytes) -> bytes:
    """A record with the Initially Disabled flag (0x800)."""
    return r[:8] + u32(0x800) + r[12:]


def ref(typ, fid, base, pos, links=(), xtel=None, yaw=0.0):
    f = [(b"NAME", u32(base)), (b"DATA", struct.pack("<6f", *pos, 0, 0, yaw))]
    f += [(b"XLKR", struct.pack("<II", kw, to)) for kw, to in links]
    if xtel:
        dest, apos, ayaw = xtel if len(xtel) == 3 else (*xtel, 1.5)
        f.append((b"XTEL", u32(dest) + struct.pack("<6f", *apos, 0, 0, ayaw) + u32(0)))
    return rec(typ, fid, f)


def npc(fid, edid, packs, unique=False, guard=True):
    f = [(b"EDID", Z(edid)), (b"ACBS", u32(0x20 if unique else 0) + bytes(20))]
    if guard:
        f.append((b"SNAM", u32(0x900) + b"\x00\x00\x00\x00"))
    f += [(b"PKID", u32(p)) for p in packs]
    return rec(b"NPC_", fid, f)


def build(d):
    tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
    loc = lambda t, v, r: ("Location", b"PLDT", struct.pack("<iIi", t, v, r))         # noqa: E731
    tgt = lambda t, v: ("SingleRef", b"PTDA", struct.pack("<iIi", t, v, 0))           # noqa: E731
    flt = lambda v: ("Float", b"CNAM", F(v))                                          # noqa: E731
    tpls = [pack(0x301, "CWPatrolAndGuardContestedHold", 19, 0, None, [tgt(3, 0), flt(128.0)], [12, 13],
                 [(12, "PathStart"), (13, "PointRadius")], [("Procedure", "Patrol")]),
            pack(0x311, "Patrol", 19, 0, None, [tgt(3, 0), flt(150.0)], [0, 1],
                 [(0, "Patrol Start"), (1, "Patrol Radius")], [("Procedure", "Patrol")]),
            pack(0x321, "Travel", 19, 0, None, [loc(3, 0, 0)], [0], [(0, "Place to Travel")],
                 [("Procedure", "Travel")]),
            pack(0x331, "ForceGreet", 19, 0, None, [loc(2, 0, 150)], [8], [(8, "NPC Wait Location")],
                 [("Procedure", "ForceGreet")])]
    packs = [pack(0x300, "GuardHoldPost", 18, 0x301, None, [tgt(3, 0), flt(128.0)], [12, 13]),
             pack(0x340, "PorchPatrol", 18, 0x311, None, [tgt(3, 0x920), flt(50.0)], [0, 1]),
             pack(0x310, "NazeemPatrol", 18, 0x311, (12, 0, 240), [tgt(0, 0x720), flt(150.0)], [0, 1]),
             pack(0x320, "GateGuardTravel", 18, 0x321, None, [loc(0, 0x800, 0)], [0]),
             pack(0x330, "GateGuardForcegreet", 18, 0x331, None, [loc(2, 0, 150)], [8])]
    bases = [rec(b"STAT", 0x34, [(b"EDID", Z("XMarkerHeading"))]), rec(b"STAT", 0x3B, [(b"EDID", Z("XMarker"))]),
             rec(b"IDLM", 0x40, [(b"EDID", Z("PatrolIdleMarker"))]), rec(b"DOOR", 0x50, [(b"EDID", Z("CityGate"))])]
    ours = [
        ref(b"ACHR", 0x600, 0x100, (0, 0, 0), [(0, 0x701)]),               # the post's guard, at the holding spot
        ref(b"ACHR", 0x601, 0x100, (10, 0, 0), [(0, 0x711)]),              # a second copy of him: a round
        ref(b"ACHR", 0x602, 0x100, (20, 0, 0), [(0, 0x850)]),              # a post far outside: left out
        disabled(ref(b"ACHR", 0x603, 0x100, (30, 0, 0), [(0, 0x701)])),    # not in a new game
        ref(b"ACHR", 0x605, 0x110, (40, 0, 0)),                            # the gate guard
        ref(b"ACHR", 0x606, 0x120, (50, 0, 0)),                            # Nazeem
        ref(b"ACHR", 0x607, 0x130, (60, 0, 0), [(0, 0x850)]),              # a guard whose only post is far out
        ref(b"ACHR", 0x608, 0x140, (70, 0, 0), [(0, 0x702), (0x920, 0x860)]),  # the porch guard
        ref(b"ACHR", 0x609, 0x150, (80, 0, 0), [(0, 0x701)]),              # a unique NPC in the guard faction
        ref(b"REFR", 0x701, 0x34, (500, 500, 0)),                          # a post
        ref(b"REFR", 0x702, 0x34, (400, -400, 0)),                         # the porch round's end, our side
        ref(b"REFR", 0x711, 0x40, (600, 0, 0), [(0, 0x712)]),              # a round: 711 > 712 > 713 > 711
        ref(b"REFR", 0x712, 0x40, (700, 0, 0), [(0, 0x713)]),
        ref(b"REFR", 0x713, 0x3B, (800, 0, 0), [(0x910, 0x701), (0, 0x711)]),
        ref(b"REFR", 0x720, 0x40, (300, 300, 0), [(0, 0x721)]),            # Nazeem's walk, leaving the area
        ref(b"REFR", 0x721, 0x40, (310, 300, 0), [(0, 0x730)]),
        # the city gate, inside: through it one arrives outside at 1250, facing out (east)
        ref(b"REFR", 0x740, 0x50, (1000, 0, 0), xtel=(0x840, (1250, 0, 0), math.pi / 2)),
        # the jail: Skyrim's JAIL is a PrisonMarker door whose XTEL leads to the spot in the cell (here: the same cell)
        ref(b"REFR", 0x750, 0x04, (2000, 0, 0), xtel=(0x751, (2500, 0, 0))),
        ref(b"REFR", 0x751, 0x04, (2500, 10, 0)),
        ref(b"REFR", 0x752, 0x34, (2100, 0, 0)),                           # the followers' wait marker
        ref(b"REFR", 0x753, 0x60, (2600, 0, 0)),                           # the stolen-goods chest
    ]
    outside = [
        ref(b"REFR", 0x730, 0x40, (320, 300, 0)),
        ref(b"REFR", 0x800, 0x34, (1350, 150, 0)),                         # the gate post, outside, north side
        # the gate, outside: one arrives inside at 950, facing into the city (west)
        ref(b"REFR", 0x840, 0x50, (1200, 0, 0), xtel=(0x740, (950, 0, 0), -math.pi / 2)),
        ref(b"REFR", 0x850, 0x34, (90000, 0, 0)),
        ref(b"REFR", 0x860, 0x40, (95000, 0, 0), [(0, 0x861)]),           # the porch round, out of the area,
        ref(b"REFR", 0x861, 0x40, (96000, 0, 0), [(0, 0x702)]),           # ending at our side's 0x702
    ]
    c1 = rec(b"CELL", 0x510, [(b"DATA", b"\x00\x00")])
    c2 = rec(b"CELL", 0x520, [(b"DATA", b"\x00\x00")])
    body = (grup(b"FACT", 0, [rec(b"FACT", 0x900, [(b"EDID", Z("IsGuardFaction"))]),
                              rec(b"FACT", 0x930, [(b"EDID", Z("CrimeFactionWhiterun")), (b"JAIL", u32(0x750)),
                                                   (b"WAIT", u32(0x752)), (b"STOL", u32(0x753))]),
                              rec(b"FACT", 0x940, [(b"EDID", Z("CrimeFactionImperial")), (b"JAIL", u32(0x850))])])
            + grup(b"KYWD", 0, [rec(b"KYWD", 0x910, [(b"EDID", Z("CWLinkGuardContested1"))]),
                                rec(b"KYWD", 0x920, [(b"EDID", Z("DragonsreachPorchPatrol"))])])
            + grup(b"STAT", 0, bases[:2]) + grup(b"IDLM", 0, bases[2:3]) + grup(b"DOOR", 0, bases[3:])
            + grup(b"NPC_", 0, [npc(0x100, "GuardPost", [0x300]), npc(0x110, "GateGuard", [0x330, 0x320]),
                                npc(0x120, "Nazeem", [0x310], unique=True, guard=False),
                                npc(0x130, "ExteriorGuard", [0x300]), npc(0x140, "PorchGuard", [0x340]),
                                npc(0x150, "Companion", [0x300], unique=True)])
            + grup(b"PACK", 0, tpls + packs)
            + grup(b"WRLD", 0, [rec(b"WRLD", 0x3C, [(b"EDID", Z("WhiterunWorld"))]), grup(0x3C, 1, [
                c1, grup(0x510, 6, [grup(0x510, 9, ours)]), c2, grup(0x520, 6, [grup(0x520, 9, outside)])])]))
    sky = os.path.join(d, "Skyrim.esm")
    with open(sky, "wb") as fh:
        fh.write(tes4 + body)
    sloc = lambda t: ("Location", b"PLDT", struct.pack("<iIfI", t, 0, 0, 0))          # noqa: E731
    sf_tpls = [pack(0x2CE0, "Patrol", 19, 0, None, [tgt(3, 0), flt(2.0), ("Bool", b"CNAM", b"\x01"),
                                                    ("Bool", b"CNAM", b"\x01")], [0, 1, 2, 3],
                    [(0, "Path Start"), (1, "Patrol Radius"), (2, "Repeatable?"), (3, "Start At Nearest?")],
                    [("Procedure", "Patrol")]),
               pack(0x2CB0, "Travel", 19, 0, None, [sloc(6)], [0], [(0, "Place to Travel")], [("Procedure", "Travel")]),
               pack(0x2CB1, "Sandbox", 19, 0, None, [sloc(3)], [2], [(2, "Location")], [("Procedure", "Sandbox")])]
    sf = os.path.join(d, "Starfield.esm")
    with open(sf, "wb") as fh:
        fh.write(tes4 + grup(b"PACK", 0, sf_tpls) + grup(b"STAT", 0, bases[:2])
                 + grup(b"IDLM", 0, [rec(b"IDLM", 0x2CE2, [(b"EDID", Z("PatrolIdleMarker"))])]))
    exterior = os.path.join(d, "city")
    os.makedirs(exterior)
    with open(os.path.join(exterior, "formids.json"), "w") as fh:
        json.dump({"refs": {"000701:Skyrim.esm": "00001234"}}, fh)                     # cell 0x510 is converted
    work = os.path.join(d, "work")
    os.makedirs(work)
    guards = os.path.join(d, "S2S Guards", "guards.json")
    os.makedirs(os.path.dirname(guards))
    with open(guards, "w") as fh:
        json.dump({"plugin": "S2SGuards.esm", "npcs": [], "crime_factions": [
            {"edid": "S2S_CrimeFactionWhiterun", "skyrim": "CrimeFactionWhiterun", "form_id": "08000802"},
            {"edid": "S2S_CrimeFactionImperial", "skyrim": "CrimeFactionImperial", "form_id": "08000800"}]}, fh)
    return sky, sf, exterior, work, guards


class GuardPatrolTests(unittest.TestCase):
    def test_links_chains_copies_and_stand_ins(self):
        with tempfile.TemporaryDirectory() as d:
            sky, sf, exterior, work, guards = build(d)
            args = ["--skyrim", sky, "--starfield", sf, "--work", work,
                    "--npc", "GuardPost,GateGuard,Nazeem,ExteriorGuard,PorchGuard,Companion",
                    "--template-npc", "0001ABCD", "--exterior", exterior, "--moment", "none", "--faces", guards]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(M.main(args), 0)
            with open(os.path.join(work, "actors.json")) as fh:
                r = json.load(fh)
            acts = {a["skyrim"]: a for a in r["actors"]}
            nodes = r["links"]
            self.assertEqual((r["patrol_marker"], r["xmarker_heading"]), ("00002CE2", "00000034"))

            # Skyrim's civil-war guard package outside the war: a Patrol along the linked reference, radius in metres
            g = acts["GuardPost"]
            pk = g["packages"][0]
            self.assertEqual((pk["skyrim_template"], pk["sf_template"]), ("CWPatrolAndGuardContestedHold", "Patrol"))
            self.assertEqual(pk["inputs"]["0"]["kind"], "linked_ref")
            self.assertEqual(pk["inputs"]["1"]["value"], round(128 / 70, 3))
            # his ACHR's link, his second copy with its own; the far one and the disabled one not placed
            self.assertEqual(g["links"], [{"keyword": None, "target": "000701:Skyrim.esm"}])
            self.assertEqual([(m["source"], m["links"]) for m in g["more"]],
                             [("000601:Skyrim.esm", [{"keyword": None, "target": "000711:Skyrim.esm"}])])
            self.assertTrue(any("its copy 000602 has no link inside the converted area" in n for n in r["notes"]))
            self.assertEqual(nodes["000701:Skyrim.esm"]["kind"], "heading")
            # the round: idle markers and an XMarker, looping back; the keyworded link (civil war) not followed
            self.assertEqual([nodes[k]["kind"] for k in ("000711:Skyrim.esm", "000712:Skyrim.esm", "000713:Skyrim.esm")],
                             ["patrol", "patrol", "marker"])
            self.assertEqual(nodes["000711:Skyrim.esm"]["links"], ["000712:Skyrim.esm"])
            self.assertEqual(nodes["000713:Skyrim.esm"]["links"], ["000711:Skyrim.esm"])
            self.assertEqual(nodes["000711:Skyrim.esm"]["pos"], [600.0, 0.0, 0.0])
            # owner, second run: "in skyrim they all already are usually at their spots": each starts at its post
            self.assertEqual((g["cell"], g["pos"]), ("exterior", [500.0, 500.0, 0.0]))
            self.assertEqual(g["editor"]["pos"], [0.0, 0.0, 0.0])
            self.assertEqual((g["more"][0]["cell"], g["more"][0]["pos"]), ("exterior", [600.0, 0.0, 0.0]))
            # a unique NPC in the guard faction (the Companions) stays where Skyrim places it
            self.assertEqual(acts["Companion"]["pos"], [80.0, 0.0, 0.0])
            self.assertNotIn("editor", acts["Companion"])
            # a guard whose post is far outside the walls (no stand-in) is not in the town
            self.assertNotIn("ExteriorGuard", acts)
            self.assertTrue(any("ExteriorGuard: left out: its post is outside" in n for n in r["notes"]))
            # a round of one keyword (Whiterun's porch): kept, its chain starting where it comes into the area
            pg = acts["PorchGuard"]
            self.assertEqual(pg["packages"][0]["inputs"]["0"],
                             {"kind": "linked_ref", "keyword": "DragonsreachPorchPatrol", "skyrim": "Patrol Start"})
            self.assertIn({"keyword": "DragonsreachPorchPatrol", "target": "000702:Skyrim.esm"}, pg["links"])
            self.assertTrue(any("its chain starts where it comes in, at" in n for n in r["notes"]))

            # a patrol starting at a named marker: that marker, its chain cut where it leaves the converted area
            nz = acts["Nazeem"]["packages"][0]
            self.assertEqual(nz["inputs"]["0"], {"kind": "chain_ref", "source": "000720:Skyrim.esm",
                                                 "skyrim": "Patrol Start"})
            self.assertEqual(nz["inputs"]["1"]["value"], round(150 / 70, 3))
            self.assertEqual(nodes["000720:Skyrim.esm"]["links"], ["000721:Skyrim.esm"])
            self.assertEqual(nodes["000721:Skyrim.esm"]["links"], [])
            self.assertNotIn("000730:Skyrim.esm", nodes)
            self.assertEqual(acts["Nazeem"]["more"], [])

            # the gate guard: his post outside the walls -> where one comes in through the gate; the force-greet
            # (its topic not converted) left out
            gate = acts["GateGuard"]["packages"]
            self.assertEqual([p["skyrim"] for p in gate], ["GateGuardTravel"])
            loc = gate[0]["inputs"]["0"]
            # owner, second run: the gate guards stood together, not "on both sides of the gate": the post keeps its
            # side and distance from the gate, mirrored through it (100 out, 150 north -> 100 in, 150 north), and
            # faces the same way relative to the gate (north)
            self.assertEqual((loc["type"], loc["source"], loc["pos"], loc["base"]),
                             ("near_exterior_reference", "standin:000800", [850.0, 150.0, 0.0], "XMarkerHeading"))
            self.assertEqual(nodes["standin:000800"]["stand_in_for"], ["000800:Skyrim.esm"])
            self.assertAlmostEqual(nodes["standin:000800"]["rot"][2], 0.0, places=4)
            self.assertEqual(acts["GateGuard"]["pos"], [850.0, 150.0, 0.0])
            self.assertTrue(any("GateGuardForcegreet: left out" in n for n in r["notes"]))

            # the jail (owner: "when they try to take me to jail they just keep entering dialogue"): the crime
            # faction's prison spot (JAIL's teleport destination), wait marker and stolen-goods chest; a prison outside
            # the converted area (the Imperial one) none
            self.assertEqual(len(r["jails"]), 1)
            j = r["jails"][0]
            self.assertEqual((j["faction"]["plugin"], j["faction"]["form_id"], j["faction"]["edid"]),
                             ("S2SGuards.esm", "08000802", "S2S_CrimeFactionWhiterun"))
            self.assertEqual(os.path.normcase(j["faction"]["path"]),
                             os.path.normcase(os.path.join(os.path.dirname(guards), "S2SGuards.esm")))
            self.assertEqual((j["prison"]["source"], j["prison"]["pos"], j["prison"]["cell"]),
                             ("000751:Skyrim.esm", [2500.0, 10.0, 0.0], "exterior"))
            self.assertEqual(j["wait"]["source"], "000752:Skyrim.esm")
            self.assertEqual(j["contraband"]["source"], "000753:Skyrim.esm")
            self.assertTrue(any("S2S_CrimeFactionImperial: its prison" in n and "outside the converted area" in n
                                for n in r["notes"]))

    def test_mirrored_through_a_door(self):
        import ref_links
        # outside arrival at (0, 0) facing east, inside arrival at (-100, 0) facing west: a post 50 out and 30 to the
        # right (south) outside -> 50 in, still south; facing out (east) -> facing in (west)
        pos, rot = ref_links.mirrored([50, -30, 5], [0, 0, math.pi / 2], [0, 0, 0], [0, 0, math.pi / 2],
                                      [-100, 0, 7], [0, 0, -math.pi / 2])
        self.assertEqual(pos, [-150.0, -30.0, 7.0])
        self.assertAlmostEqual(rot[2], -math.pi / 2, places=4)
        # a post far out stands at most STAND_IN_DEPTH in
        pos, _r = ref_links.mirrored([5000, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, math.pi / 2], [-100, 0, 0],
                                     [0, 0, -math.pi / 2])
        self.assertEqual(pos[0], -100 - ref_links.STAND_IN_DEPTH)

    def test_get_disabled_reads_the_reference_start_state(self):
        from fo4sf import skyrimdialog as SD
        w = SD.World()
        c = {"function": SD.F["GetDisabled"], "op": 0, "value": 0.0, "run_on": 2, "reference": 0x123, "param1": 0}
        self.assertEqual(SD.evaluate(c, {}, w), (None, "story"))           # nobody told: unknown, as before
        w.ref_shown = lambda r: {0x123: True}.get(r)
        self.assertEqual(SD.evaluate(c, {}, w), (True, "start"))            # MQDisableClutter: enabled -> runs
        self.assertEqual(SD.evaluate(dict(c, value=1.0), {}, w), (False, "start"))
        self.assertEqual(SD.evaluate(dict(c, reference=0x999), {}, w), (None, "story"))

    def test_plugin_spike_places_links(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('lnr.TryGetProperty("links", out var lnj)', cs)
        self.assertIn('new PlacedObject(Id($"LINKMARK:{src}"), release)', cs)
        self.assertIn('kind == "patrol" ? patrolMarkerBase : kind == "marker" ? xMarker : xMarkerHeading', cs)
        self.assertIn("linkFor[src] = m.FormKey;                                             // before its links", cs)
        self.assertIn('case "linked_ref" when d is PackageDataTarget lt:', cs)
        self.assertIn("var lref = new PackageTargetLinkedReference();", cs)
        self.assertIn("if (lkw != null) lref.Keyword.SetTo(LinkKeyword(lkw));", cs)
        self.assertIn('var kw = new Keyword(Id($"KYWD:link:{skyKeyword}"), release) { EditorID = "S2S_" + skyKeyword };', cs)
        self.assertIn("if (kwKey is FormKey kf) l.KeywordOrReference.SetTo(kf);", cs)
        # a copy starting at its post in another cell: now, when that cell is built, or with the outdoor NPCs
        self.assertIn("if (builtCells.TryGetValue(mcell!, out var mbuilt)) mbuilt.Persistent.Add(copy);", cs)
        self.assertIn("if (pendingActors.Remove(src4, out var heldActors))", cs)
        self.assertIn("foreach (var (ea, ep) in pendingExtActors) { ea.Position = ExtPos(ep); tco.Persistent.Add(ea); }", cs)
        self.assertIn('case "chain_ref" when d is PackageDataTarget ct:', cs)
        self.assertIn('new PlacedNpc(Id($"ACHR:{cellName}:{sk}:{msrc}"), release)', cs)
        self.assertIn("LinkActor(achr, ac);", cs)
        self.assertIn('r.GetProperty("persistent").GetBoolean() || linkFurniture.Contains(src)', cs)
        # the jail: Starfield's PrisonMarker door at the prison spot, the faction overridden with one PRIS entry;
        # placed before the outdoor markers go out (its wait marker is outdoors)
        self.assertIn('var prisonMarkerBase = SfMarkerBase("prison_marker", 0x000004);', cs)
        self.assertIn("pr.PrisonDoorMarker.SetTo(prison);", cs)
        self.assertIn("pr.CompanionWaitMarker.SetTo(wk);", cs)
        self.assertIn("pr.InventoryContraband.SetTo(ck); pr.CargoContraband.SetTo(ck);", cs)
        self.assertIn("fac.Prisons = new ExtendedList<FactionPrisons> { pr };", cs)
        i = cs.index("        PlaceJails();")
        self.assertLess(i, cs.index("foreach (var (em, ep) in extMarkers) { em.Position = ExtPos(ep); tco.Persistent.Add(em); }", i))
        # the same marker for a Travel to it and a link to it, not a second one
        self.assertLess(cs.index("if (linkNodes.ContainsKey(srcX) && LinkNode(srcX, notes) is FormKey lnk)"),
                        cs.index("if (!extMarkerFor.TryGetValue(srcX, out var mk))"))


if __name__ == "__main__":
    unittest.main()
