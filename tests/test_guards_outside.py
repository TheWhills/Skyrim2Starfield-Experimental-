"""Guards outside the city (2026-12-07, owner: "theyre contained to whiterun, i know theres other ones by tht exterior
gate, riverwood, etc."): town_npcs picks the hold's guards Skyrim places in Tamriel, make_schedule --posts-elsewhere
leaves a guard to the build of the world its post is in (Whiterun's gate guards: stored in WhiterunWorld, posted
outside the gate in Tamriel), guard_convert keeps last run's FormIDs and faces when guards are added, guard_voice reads
a guard's factions from its template when it uses them. Synthetic records only."""
import contextlib
import io
import json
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
from test_guard_patrols import F, disabled, npc, ref, u32  # noqa: E402
import guard_convert as G  # noqa: E402
import guard_voice as GV  # noqa: E402
import make_schedule as M  # noqa: E402
import ref_links  # noqa: E402
import town_npcs as T  # noqa: E402
from fo4sf import packages  # noqa: E402

WHITERUN_WORLD, TAMRIEL = 0x3C, 0x3D


def xesp(r: bytes, parent: int, opposite=False) -> bytes:
    """A REFR / ACHR record with an enable parent (XESP) appended."""
    sub = b"XESP" + struct.pack("<H", 8) + u32(parent) + bytes([1 if opposite else 0]) + bytes(3)
    size = struct.unpack_from("<I", r, 4)[0]
    return r[:4] + struct.pack("<I", size + len(sub)) + r[8:] + sub


def with_xlcn(r: bytes, loc: int) -> bytes:
    sub = b"XLCN" + struct.pack("<H", 4) + u32(loc)
    size = struct.unpack_from("<I", r, 4)[0]
    return r[:4] + struct.pack("<I", size + len(sub)) + r[8:] + sub


def build(d):
    """Skyrim.esm: the city (WhiterunWorld, cell 0x510) holds the post guard (link to 0x701, inside) and the gate guard
    (a Travel to 0x800, outside the gate in Tamriel); Tamriel's cell 0x530 holds Riverwood's guard (link to 0x801)."""
    tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
    loc = lambda t, v, r: ("Location", b"PLDT", struct.pack("<iIi", t, v, r))         # noqa: E731
    tgt = lambda t, v: ("SingleRef", b"PTDA", struct.pack("<iIi", t, v, 0))           # noqa: E731
    flt = lambda v: ("Float", b"CNAM", F(v))                                          # noqa: E731
    tpls = [pack(0x301, "CWPatrolAndGuardContestedHold", 19, 0, None, [tgt(3, 0), flt(128.0)], [12, 13],
                 [(12, "PathStart"), (13, "PointRadius")], [("Procedure", "Patrol")]),
            pack(0x321, "Travel", 19, 0, None, [loc(3, 0, 0)], [0], [(0, "Place to Travel")],
                 [("Procedure", "Travel")])]
    packs = [pack(0x300, "GuardHoldPost", 18, 0x301, None, [tgt(3, 0), flt(128.0)], [12, 13]),
             pack(0x320, "GateGuardTravel", 18, 0x321, None, [loc(0, 0x800, 0)], [0])]
    marker = rec(b"STAT", 0x34, [(b"EDID", Z("XMarkerHeading"))])
    city = [ref(b"ACHR", 0x600, 0x100, (0, 0, 0), [(0, 0x701)]),
            ref(b"ACHR", 0x605, 0x110, (40, 0, 0)),
            ref(b"REFR", 0x701, 0x34, (500, 500, 0))]
    tamriel = [ref(b"REFR", 0x800, 0x34, (1350, 150, 0)),
               ref(b"ACHR", 0x610, 0x160, (5000, 0, 0), [(0, 0x801)]),
               ref(b"REFR", 0x801, 0x34, (5100, 0, 0))]
    c1 = rec(b"CELL", 0x510, [(b"DATA", b"\x00\x00")])
    c3 = rec(b"CELL", 0x530, [(b"DATA", b"\x00\x00")])
    body = (grup(b"FACT", 0, [rec(b"FACT", 0x900, [(b"EDID", Z("IsGuardFaction"))])])
            + grup(b"STAT", 0, [marker])
            + grup(b"NPC_", 0, [npc(0x100, "GuardPost", [0x300]), npc(0x110, "GateGuard", [0x320]),
                                npc(0x160, "RiverGuard", [0x300])])
            + grup(b"PACK", 0, tpls + packs)
            + grup(b"WRLD", 0, [rec(b"WRLD", WHITERUN_WORLD, [(b"EDID", Z("WhiterunWorld"))]),
                                grup(WHITERUN_WORLD, 1, [c1, grup(0x510, 6, [grup(0x510, 9, city)])]),
                                rec(b"WRLD", TAMRIEL, [(b"EDID", Z("Tamriel"))]),
                                grup(TAMRIEL, 1, [c3, grup(0x530, 6, [grup(0x530, 9, tamriel)])])]))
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
        fh.write(tes4 + grup(b"PACK", 0, sf_tpls) + grup(b"STAT", 0, [marker])
                 + grup(b"IDLM", 0, [rec(b"IDLM", 0x2CE2, [(b"EDID", Z("PatrolIdleMarker"))])]))
    for name, refs in (("city", ["000701:Skyrim.esm"]), ("outside", ["000800:Skyrim.esm", "000801:Skyrim.esm"])):
        os.makedirs(os.path.join(d, name))
        with open(os.path.join(d, name, "formids.json"), "w") as fh:
            json.dump({"refs": {k: "00001234" for k in refs}}, fh)
    return sky, sf


def run(d, sky, sf, name, npcs, elsewhere):
    work = os.path.join(d, "work_" + name)
    os.makedirs(work)
    args = ["--skyrim", sky, "--starfield", sf, "--work", work, "--npc", npcs, "--template-npc", "0001ABCD",
            "--exterior", os.path.join(d, name), "--moment", "none", "--posts-elsewhere", elsewhere]
    with contextlib.redirect_stdout(io.StringIO()):
        assert M.main(args) == 0
    with open(os.path.join(work, "actors.json")) as fh:
        r = json.load(fh)
    return {a["skyrim"]: a for a in r["actors"]}, r["notes"]


class PostsElsewhereTests(unittest.TestCase):
    def test_each_build_places_the_guards_whose_post_is_there(self):
        with tempfile.TemporaryDirectory() as d:
            sky, sf = build(d)
            # the city's build: the post guard as before; the gate guard's post is in Tamriel, whose build places him
            # (before: a stand-in inside the gate)
            acts, notes = run(d, sky, sf, "city", "GuardPost,GateGuard", "Tamriel")
            self.assertEqual(sorted(acts), ["GuardPost"])
            self.assertEqual(acts["GuardPost"]["pos"], [500.0, 500.0, 0.0])
            self.assertTrue(any(n.startswith("GateGuard: left out here: its post") and "is in Tamriel" in n
                                for n in notes), notes)

            # the outside build: the gate guard at his post outside the gate (Skyrim stores him in WhiterunWorld),
            # Riverwood's guard at his; the city's post guard not here (his post is in the city)
            acts, notes = run(d, sky, sf, "outside", "GuardPost,GateGuard,RiverGuard", "WhiterunWorld")
            self.assertEqual(sorted(acts), ["GateGuard", "RiverGuard"])
            gate = acts["GateGuard"]
            self.assertEqual((gate["cell"], gate["pos"]), ("exterior", [1350.0, 150.0, 0.0]))
            self.assertEqual([p["skyrim"] for p in gate["packages"] if p], ["GateGuardTravel"])
            self.assertEqual(gate["packages"][0]["inputs"]["0"]["source"], "000800:Skyrim.esm")
            self.assertTrue(any("GateGuard: Skyrim stores it in WhiterunWorld; its post is here" in n for n in notes))
            self.assertEqual((acts["RiverGuard"]["cell"], acts["RiverGuard"]["pos"]), ("exterior", [5100.0, 0.0, 0.0]))
            self.assertTrue(any(n.startswith("GuardPost: not placed in any cell of the batch") for n in notes))

    def test_world_of_and_links(self):
        with tempfile.TemporaryDirectory() as d:
            sky_path, _sf = build(d)
            sky = packages.Index(sky_path)
            try:
                self.assertEqual((sky.world_of(0x605), sky.world_of(0x800)), (WHITERUN_WORLD, TAMRIEL))
                self.assertIsNone(sky.world_of(0x900))
                links = ref_links.Links(sky, (), {0x530}, {WHITERUN_WORLD})
                self.assertEqual(links.placed_elsewhere(0x701), "WhiterunWorld")
                self.assertIsNone(links.placed_elsewhere(0x800))
                self.assertTrue(links.reaches(0x800))
                self.assertFalse(links.reaches(0x701))
                # the post: the place the package goes to, not the guard's own (missing) link
                self.assertEqual(M.post_of(sky, 0x605, [0x320]), 0x800)
                self.assertEqual(M.post_of(sky, 0x600, [0x300]), 0x701)
                self.assertIsNone(M.post_of(sky, 0x605, [0x320], runs=lambda pf: False))
            finally:
                sky.close()


class ShownAtStartTests(unittest.TestCase):
    def test_enable_parents_followed_up(self):
        # Whitewatch Tower: the Stormcloaks' marker (shown) hangs on the Imperial camp's marker (disabled): hidden
        with tempfile.TemporaryDirectory() as d:
            refs = [disabled(ref(b"REFR", 0x700, 0x34, (0, 0, 0))),                  # the camp's marker
                    xesp(ref(b"REFR", 0x701, 0x34, (0, 0, 0)), 0x700),               # the tower's marker
                    xesp(ref(b"ACHR", 0x702, 0x100, (0, 0, 0)), 0x701),              # a Stormcloak guard
                    xesp(ref(b"ACHR", 0x703, 0x100, (0, 0, 0)), 0x701, opposite=True),
                    ref(b"REFR", 0x704, 0x34, (0, 0, 0)),
                    xesp(ref(b"ACHR", 0x705, 0x100, (0, 0, 0)), 0x704)]
            path = os.path.join(d, "Skyrim.esm")
            with open(path, "wb") as fh:
                fh.write(rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
                         + grup(b"CELL", 0, [rec(b"CELL", 0x510, [(b"DATA", b"\x00\x00")]),
                                             grup(0x510, 6, [grup(0x510, 9, refs)])]))
            sky = packages.Index(path)
            try:
                self.assertFalse(ref_links.shown_at_start(sky, 0x701))
                self.assertFalse(ref_links.shown_at_start(sky, 0x702))
                self.assertTrue(ref_links.shown_at_start(sky, 0x703))
                self.assertTrue(ref_links.shown_at_start(sky, 0x705))
            finally:
                sky.close()


class TownOutsideGuardsTests(unittest.TestCase):
    def test_outside_guard_refs(self):
        with tempfile.TemporaryDirectory() as d:
            lctn = lambda f, e, p=0: rec(b"LCTN", f, [(b"EDID", Z(e))] + ([(b"PNAM", u32(p))] if p else []))  # noqa
            cells = [with_xlcn(rec(b"CELL", 0x530, [(b"DATA", b"\x00\x00")]), 0x402),      # Riverwood
                     grup(0x530, 6, [grup(0x530, 9, [
                         ref(b"ACHR", 0x610, 0x160, (0, 0, 0)),                              # Riverwood's guard
                         ref(b"ACHR", 0x611, 0x170, (0, 0, 0)),                              # a unique guard
                         ref(b"ACHR", 0x612, 0x180, (0, 0, 0)),                              # not a guard
                         with_xlcn(ref(b"ACHR", 0x613, 0x160, (0, 0, 0)), 0x403),            # a war camp's
                         with_xlcn(ref(b"ACHR", 0x614, 0x160, (0, 0, 0)), 0x404)])]),       # another hold's
                     rec(b"CELL", 0x510, [(b"DATA", b"\x00\x00")]),
                     grup(0x510, 6, [grup(0x510, 9, [with_xlcn(ref(b"ACHR", 0x620, 0x160, (0, 0, 0)), 0x402)])])]
            path = os.path.join(d, "Skyrim.esm")
            with open(path, "wb") as fh:
                fh.write(rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
                         + grup(b"FACT", 0, [rec(b"FACT", 0x900, [(b"EDID", Z("IsGuardFaction"))])])
                         + grup(b"LCTN", 0, [lctn(0x401, "WhiterunHoldLocation"),
                                             lctn(0x402, "RiverwoodLocation", 0x401),
                                             lctn(0x403, "MilitaryCampWhiterunImperialLocation", 0x401),
                                             lctn(0x404, "FalkreathHoldLocation")])
                         + grup(b"NPC_", 0, [npc(0x160, "GuardRiverwood", []),
                                             npc(0x170, "Aela", [], unique=True),
                                             npc(0x180, "Faendal", [], guard=False)])
                         + grup(b"WRLD", 0, [rec(b"WRLD", TAMRIEL, [(b"EDID", Z("Tamriel"))]),
                                             grup(TAMRIEL, 1, cells[:2]),
                                             rec(b"WRLD", WHITERUN_WORLD, [(b"EDID", Z("WhiterunWorld"))]),
                                             grup(WHITERUN_WORLD, 1, cells[2:])]))
            sky = packages.Index(path)
            try:
                self.assertEqual(T.outside_guard_refs(sky, TAMRIEL, 0x401), {0x610})
            finally:
                sky.close()

    def test_plan_outside_actors(self):
        base = {"leveled": False, "disabled": False, "enable_parent": False, "unique": False, "child": False,
                "race": "NordRace", "outfit": None, "items": [], "outfit_converted": None, "face_fitted": False,
                "status": "guard"}
        rows = [dict(base, edid="GuardCity", cell="WhiterunX"),
                dict(base, edid="GuardRiverwood", cell=None, world="Tamriel", outside_references=1),
                dict(base, edid="GuardGate", cell="WhiterunX"),
                dict(base, edid="Legate", cell=None, world="Tamriel", unpicked_outside_references=1)]
        p = T.plan(rows, [])
        self.assertEqual(p["actors"], ["GuardCity", "GuardGate"])           # the city's build: no outside-only guard
        self.assertEqual(p["outside_actors"], ["GuardCity", "GuardRiverwood", "GuardGate"])   # not the war camp's


class GuardConvertKeepsTests(unittest.TestCase):
    def test_faces_kept_new_ones_least_used(self):
        faces = ["FaceA", "FaceB", "FaceC"]
        gs = [{"edid": e, "guard_faces": faces} for e in ("G1", "G2", "G3", "G0")]
        first = G.assign_faces(gs[:3])
        self.assertEqual(first, {"G1": "FaceA", "G2": "FaceB", "G3": "FaceC"})
        # G0 sorts first: without keep every face shifts; with last run's faces kept, G0 takes the least used
        self.assertEqual(G.assign_faces(gs)["G1"], "FaceB")
        kept = G.assign_faces(gs, first)
        self.assertEqual({k: kept[k] for k in ("G1", "G2", "G3")}, first)
        self.assertEqual(kept["G0"], "FaceA")
        # a kept face no longer in the guard's list is not kept
        self.assertEqual(G.assign_faces([{"edid": "G1", "guard_faces": ["FaceC"]}], first), {"G1": "FaceC"})

    def test_previous_run(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(G.previous_run(d), ({}, {}, {}))
            with open(os.path.join(d, "guards.json"), "w") as fh:
                json.dump({"npcs": [{"edid": "G1", "face": "FaceA", "test_npc": {"form_id": "08000805"}}],
                           "crime_factions": [{"edid": "S2S_CrimeFactionWhiterun", "form_id": "08000802"}]}, fh)
            self.assertEqual(G.previous_run(d), ({"G1": "FaceA"}, {"G1": 0x805},
                                                 {"S2S_CrimeFactionWhiterun": 0x802}))


class GuardSpeakerTests(unittest.TestCase):
    def test_template_factions_only_with_use_factions(self):
        npcs = {0x1: {"edid": "GuardTemplate", "factions": [(0x900, 0)], "template": None},
                0x2: {"edid": "GuardRiverwood", "factions": [(0x901, 1)], "template": 0x1, "template_flags": 0xFDB},
                0x3: {"edid": "GuardFarm", "factions": [(0x901, 1)], "template": 0x1, "template_flags": 0x4}}
        by = {n["edid"].lower(): n for n in npcs.values()}
        self.assertEqual(GV.guard_speaker(npcs, by, "GuardRiverwood")["factions"], [(0x901, 1)])
        self.assertEqual(GV.guard_speaker(npcs, by, "GuardFarm")["factions"], [(0x900, 0)])


class LoadFacesTests(unittest.TestCase):
    def test_guards_json_wins_over_face_fit(self):
        with tempfile.TemporaryDirectory() as d:
            faces, guards = os.path.join(d, "faces.json"), os.path.join(d, "g", "guards.json")
            os.makedirs(os.path.dirname(guards))
            with open(faces, "w") as fh:
                json.dump({"npcs": [{"edid": "GateGuard", "test_npc": {"form_id": "0600086C"}},
                                    {"edid": "Ysolda", "test_npc": {"form_id": "06000801"}}]}, fh)
            with open(guards, "w") as fh:
                json.dump({"plugin": "S2SGuards.esm", "npcs": [{"edid": "GateGuard",
                                                                "test_npc": {"form_id": "08000808"}}]}, fh)
            out = {r["edid"]: r for r in M.load_faces([faces, guards])["npcs"]}
            self.assertEqual(out["GateGuard"]["test_npc"]["form_id"], "08000808")
            self.assertEqual(os.path.basename(out["GateGuard"]["_plugin_path"]), "S2SGuards.esm")
            self.assertEqual(out["Ysolda"]["test_npc"]["form_id"], "06000801")


if __name__ == "__main__":
    unittest.main()
