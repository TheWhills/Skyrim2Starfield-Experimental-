"""scripts/npc/make_schedule.py on synthetic Skyrim / Starfield plugins: a SandboxWorking package -> Starfield Sandbox,
inputs matched by name, the near-reference location kept with its spot, the NPC's spot in the batch's cell."""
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
import make_schedule as M  # noqa: E402

Z = lambda s: s.encode() + b"\0"                                     # noqa: E731


def pack(fid, edid, kind, template, schedule, values, value_idx, names=(), tree=()):
    f = [(b"EDID", Z(edid)), (b"PKDT", struct.pack("<IBBBBHH", 0, kind, 0, 1, 0, 0, 0))]
    if schedule:
        f.append((b"PSDT", struct.pack("<5b3xI", -1, -1, 0, *schedule)))
    f.append((b"PKCU", struct.pack("<III", len(values), template, 0)))
    for typ, sig, val in values:
        f += [(b"ANAM", Z(typ)), (sig, val)]
    f += [(b"UNAM", struct.pack("<b", i)) for i in value_idx]
    f.append((b"XNAM", b"\x20"))
    for branch, proc in tree:
        f += [(b"ANAM", Z(branch)), (b"PNAM", Z(proc))]
    for i, n in names:
        f += [(b"UNAM", struct.pack("<b", i)), (b"BNAM", Z(n))]
    return rec(b"PACK", fid, f)


B = lambda v: (b"CNAM", bytes([v]))                                   # noqa: E731


class ScheduleTests(unittest.TestCase):
    def test_face_npc(self):
        faces = {"npcs": [{"edid": "Ralof", "test_npc": {"form_id": "03000805", "template_form_id": "0001ABCD"}},
                          {"edid": "Orgnar", "test_npc": "no vanilla template NPC of this sex"}]}
        p = os.path.join("C:", "Mods", "S2S Face Test", "faces.json")
        f = M.face_npc(faces, "ralof", p)
        self.assertEqual((f["plugin"], f["form_id"]), ("S2SFaceTest.esm", "03000805"))
        self.assertEqual(os.path.dirname(f["path"]), os.path.dirname(os.path.abspath(p)))
        self.assertIsNone(M.face_npc(faces, "Orgnar", p))
        self.assertEqual(M.face_npc(faces, "Ralof", p, "X/Other.esm")["plugin"], "Other.esm")

    def test_sf_schedule(self):
        s = {"month": -1, "day_of_week": -1, "date": 0, "hour": 6, "minute": 0, "duration_min": 60}
        self.assertEqual(M.sf_schedule(s), dict(s, month=0))
        self.assertEqual(M.sf_schedule(dict(s, month=0))["month"], 1)       # Skyrim January -> Starfield 1
        self.assertIsNone(M.sf_schedule(None))

    def test_orgnar(self):
        with tempfile.TemporaryDirectory() as d:
            tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
            npc = rec(b"NPC_", 0x100, [(b"EDID", Z("Orgnar")), (b"FULL", Z("Orgnar")), (b"ACBS", bytes(24)),
                                       (b"PKID", struct.pack("<I", 0x202)), (b"PKID", struct.pack("<I", 0x200)),
                                       (b"PKID", struct.pack("<I", 0x203)), (b"PKID", struct.pack("<I", 0x206))])
            quest = rec(b"PACK", 0x202, [(b"EDID", Z("MQSomething")), (b"PKDT", struct.pack("<IBBBBHH", 0, 18, 0, 0, 0, 0, 0)),
                                         (b"CTDA", bytes(32)), (b"PKCU", struct.pack("<III", 0, 0x201, 0))])
            eat_t = pack(0x204, "Eat", 19, 0, None, [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0))], [0],
                         [(0, "Location")])
            eat = pack(0x203, "OrgnarEat7x1", 18, 0x204, (7, 0, 60), [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 512))], [0])
            tpl = pack(0x201, "SandboxWorking", 19, 0, None,
                       [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0)), ("Bool", *B(0)), ("Bool", *B(0)),
                        ("Float", b"CNAM", struct.pack("<f", 50))],
                       [0, 14, 1, 7], [(0, "Location"), (1, "Allow Eating"), (14, "Unlock On Arrival?"),
                                       (25, "Prefered Path Only?"), (7, "Energy")],
                       [("Procedure", "Sandbox")])
            pk = pack(0x200, "OrgnarWorkInn0x24", 18, 0x201, (-1, -1, 0),
                      [("Location", b"PLDT", struct.pack("<iIi", 0, 0x601, 256)), ("Bool", *B(0)), ("Bool", *B(1)),
                       ("Float", b"CNAM", struct.pack("<f", 50))],
                      [0, 14, 1, 7])
            # Faendal's kind of work (2026-11-15): SandboxWorkingMultiLocation, no Starfield template -> Sandbox at its
            # first location; the second (a cell outside the batch) skipped, not a reason to drop the package
            multi_t = pack(0x205, "SandboxWorkingMultiLocation", 19, 0, None,
                           [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0)),
                            ("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0))],
                           [0, 3], [(0, "Location 1"), (3, "Location 2")], [("Procedure", "Sandbox")])
            multi = pack(0x206, "OrgnarWork7x12", 18, 0x205, (7, 0, 720),
                         [("Location", b"PLDT", struct.pack("<iIi", 0, 0x601, 300)),
                          ("Location", b"PLDT", struct.pack("<iIi", 1, 0x7777, 0))], [0, 3])
            cell = rec(b"CELL", 0x500, [(b"EDID", Z("RiverwoodSleepingGiantInn"))])
            achr = rec(b"ACHR", 0x600, [(b"NAME", struct.pack("<I", 0x100)), (b"DATA", struct.pack("<6f", -1312.8, 18.3, 0, 0, 0, 1.5))])
            marker = rec(b"REFR", 0x601, [(b"NAME", struct.pack("<I", 0x3B)), (b"DATA", struct.pack("<6f", -1250, 40, 0, 0, 0, 0))])
            xm = rec(b"STAT", 0x3B, [(b"EDID", Z("XMarker"))])
            body = (grup(b"STAT", 0, [xm]) + grup(b"NPC_", 0, [npc]) + grup(b"PACK", 0, [pk, tpl, quest, eat_t, eat, multi_t, multi])
                    + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [cell, grup(0x500, 6, [grup(0x500, 8, [achr, marker])])])])]))
            sky = os.path.join(d, "Skyrim.esm")
            with open(sky, "wb") as fh:
                fh.write(tes4 + body)
            sf = os.path.join(d, "Starfield.esm")
            with open(sf, "wb") as fh:
                fh.write(tes4 + grup(b"PACK", 0, [pack(
                    0x2CB1, "Sandbox", 19, 0, None,
                    [("Location", b"PLDT", struct.pack("<iIfI", 3, 0, 0, 0)), ("Bool", *B(0)), ("Bool", *B(0)),
                     ("Float", b"CNAM", struct.pack("<f", 0.5))],
                    [2, 12, 5, 18], [(0, "Location"), (2, "Location"), (5, "Allow Eating"), (12, "Unlock on Arrival?"),
                                     (18, "Energy")],
                    [("Procedure", "Sandbox")])]))
            work = os.path.join(d, "work")
            os.makedirs(work)
            cj = os.path.join(work, "cell.json")
            with open(cj, "w") as fh:
                json.dump({"cell": "RiverwoodSleepingGiantInn"}, fh)
            with open(os.path.join(work, "cells.txt"), "w") as fh:
                fh.write(cj + "\n")
            faces = os.path.join(d, "faces.json")
            with open(faces, "w") as fh:
                json.dump({"npcs": [{"edid": "Ralof", "female": False, "test_npc": {"template_form_id": "0001ABCD"}}]}, fh)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(M.main(["--skyrim", sky, "--starfield", sf, "--npc", "Orgnar", "--work", work,
                                         "--faces", faces]), 0)
            with open(os.path.join(work, "actors.json")) as fh:
                r = json.load(fh)
            ac = r["actors"][0]
            self.assertIsNone(r["xmarker"])                       # the synthetic Starfield.esm has none
            self.assertEqual((ac["cell"], ac["template_npc"], ac["pos"][0]), ("RiverwoodSleepingGiantInn", "0001ABCD", -1312.8))
            p = ac["packages"][0]
            self.assertEqual((p["sf_template"], p["sf_template_form"], p["edid"]), ("Sandbox", "00002CB1", "S2S_OrgnarWorkInn0x24"))
            self.assertEqual(p["schedule"]["hour"], -1)
            # Skyrim's month -1 ("any") is Starfield's 0 (form version >= 122 stores month + 1); the Skyrim one kept
            self.assertEqual((p["schedule"]["month"], p["skyrim_schedule"]["month"]), (0, -1))
            self.assertEqual(ac["packages"][1]["schedule"]["month"], 0)
            # Skyrim Energy 50 (0-100) -> Starfield 50: the same scale (2026-11-16, energy_survey on Starfield.esm)
            self.assertAlmostEqual(p["inputs"]["18"]["value"], 50.0)
            ins = p["inputs"]
            self.assertEqual(ins["2"]["type"], "near_reference")
            self.assertEqual(ins["2"]["source"], "000601:Skyrim.esm")
            self.assertAlmostEqual(ins["2"]["radius_m"], 256 / 70, places=3)
            self.assertEqual(ins["2"]["pos"], [-1250.0, 40.0, 0.0])
            self.assertEqual((ins["12"]["value"], ins["5"]["value"]), (False, True))
            self.assertIn("Orgnar in RiverwoodSleepingGiantInn", out.getvalue())
            # no face-test NPC of its own: generic copy, said so
            self.assertNotIn("face_npc", ac)
            self.assertTrue(any("Orgnar: no face-test NPC" in n for n in r["notes"]))
            # the quest-conditioned package is left out; Eat becomes Sandbox near the editor location, eating allowed
            self.assertEqual([q["skyrim"] for q in ac["packages"]], ["OrgnarWorkInn0x24", "OrgnarEat7x1",
                                                                     "OrgnarWork7x12"])
            w = ac["packages"][2]
            self.assertEqual((w["sf_template"], w["inputs"]["2"]["type"], w["inputs"]["2"]["source"]),
                             ("Sandbox", "near_reference", "000601:Skyrim.esm"))
            self.assertTrue(any("OrgnarWork7x12" in n and "only the first is kept" in n for n in r["notes"]))
            self.assertTrue(any("MQSomething: left out" in n for n in r["notes"]))
            e = ac["packages"][1]
            self.assertEqual((e["sf_template"], e["inputs"]["2"]["type"], e["inputs"]["5"]["value"]),
                             ("Sandbox", "near_editor_location", True))



class ExteriorTests(unittest.TestCase):
    def test_exterior_locations(self):
        """2026-11-12 (owner: NPCs walk around Riverwood, in and out): with --exterior, a package near a reference in
        a converted exterior cell is kept as near_exterior_reference (its Skyrim spot); a reference outside it is still
        left out; without --exterior both are left out, as before."""
        with tempfile.TemporaryDirectory() as d:
            tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
            npc = rec(b"NPC_", 0x100, [(b"EDID", Z("Alvor")), (b"ACBS", bytes(24)),
                                       (b"PKID", struct.pack("<I", 0x200)), (b"PKID", struct.pack("<I", 0x210))])
            tpl = pack(0x201, "Sandbox", 19, 0, None, [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0))], [0],
                       [(0, "Location")], [("Procedure", "Sandbox")])
            forge = pack(0x200, "AlvorWorkForge", 18, 0x201, (8, 0, 600),
                         [("Location", b"PLDT", struct.pack("<iIi", 0, 0x701, 512))], [0])
            far = pack(0x210, "AlvorVisitWhiterun", 18, 0x201, (20, 0, 60),
                       [("Location", b"PLDT", struct.pack("<iIi", 0, 0x801, 512))], [0])
            house = rec(b"CELL", 0x500, [(b"EDID", Z("AlvorAndSigridsHouse")), (b"DATA", b"\x01\x00")])
            achr = rec(b"ACHR", 0x600, [(b"NAME", struct.pack("<I", 0x100)), (b"DATA", struct.pack("<6f", 1, 2, 3, 0, 0, 0))])
            ext = rec(b"CELL", 0x510, [(b"DATA", b"\x00\x00")])
            forge_mk = rec(b"REFR", 0x701, [(b"NAME", struct.pack("<I", 0x3B)),
                                             (b"DATA", struct.pack("<6f", 2000, 3000, 100, 0, 0, 1))])
            anvil = rec(b"REFR", 0x702, [(b"NAME", struct.pack("<I", 0x3B)), (b"DATA", struct.pack("<6f", 2010, 3000, 100, 0, 0, 0))])
            ext2 = rec(b"CELL", 0x520, [(b"DATA", b"\x00\x00")])
            far_mk = rec(b"REFR", 0x801, [(b"NAME", struct.pack("<I", 0x3B)), (b"DATA", struct.pack("<6f", 9e4, 9e4, 0, 0, 0, 0))])
            wrld = rec(b"WRLD", 0x3C, [(b"EDID", Z("Tamriel"))])
            body = (grup(b"NPC_", 0, [npc]) + grup(b"PACK", 0, [forge, far, tpl])
                    + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [house, grup(0x500, 6, [grup(0x500, 8, [achr])])])])])
                    + grup(b"WRLD", 0, [wrld, grup(0x3C, 1, [
                        ext, grup(0x510, 6, [grup(0x510, 9, [forge_mk, anvil])]),
                        ext2, grup(0x520, 6, [grup(0x520, 9, [far_mk])])])]))
            sky = os.path.join(d, "Skyrim.esm")
            with open(sky, "wb") as fh:
                fh.write(tes4 + body)
            sf = os.path.join(d, "Starfield.esm")
            with open(sf, "wb") as fh:
                fh.write(tes4 + grup(b"PACK", 0, [pack(
                    0x2CB1, "Sandbox", 19, 0, None, [("Location", b"PLDT", struct.pack("<iIfI", 3, 0, 0, 0))], [2],
                    [(2, "Location")], [("Procedure", "Sandbox")])]))
            work = os.path.join(d, "work")
            os.makedirs(work)
            cj = os.path.join(work, "cell.json")
            with open(cj, "w") as fh:
                json.dump({"cell": "AlvorAndSigridsHouse"}, fh)
            with open(os.path.join(work, "cells.txt"), "w") as fh:
                fh.write(cj + "\n")
            exterior = os.path.join(d, "skyrim_all")
            os.makedirs(exterior)
            with open(os.path.join(exterior, "formids.json"), "w") as fh:
                json.dump({"plugin": "SkyrimAll.esm", "world": "Tamriel", "refs": {"000702:Skyrim.esm": "00001234"}}, fh)
            args = ["--skyrim", sky, "--starfield", sf, "--npc", "Alvor", "--work", work, "--template-npc", "0001ABCD"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(M.main(args + ["--exterior", exterior]), 0)
            with open(os.path.join(work, "actors.json")) as fh:
                r = json.load(fh)
            pk = r["actors"][0]["packages"]
            self.assertEqual([p["skyrim"] for p in pk], ["AlvorWorkForge", "AlvorVisitWhiterun"])
            loc = pk[0]["inputs"]["2"]
            self.assertEqual((loc["type"], loc["source"], loc["pos"], loc["cell"]),
                             ("near_exterior_reference", "000701:Skyrim.esm", [2000.0, 3000.0, 100.0], "exterior"))
            # 2026-12-04 (owner: Severio Pelagia slept all day): a place outside the batch is no longer left out (its
            # hours had only "sleep any time" left): near the NPC's editor location, the radius capped to a house's
            far_loc = pk[1]["inputs"]["2"]
            self.assertEqual((far_loc["type"], far_loc["radius_m"]), ("near_editor_location", 7.314))   # 512 units, under the cap
            self.assertIn("outside the batch", far_loc["stand_in"])
            self.assertTrue(any("AlvorVisitWhiterun: its location" in n and "editor location instead" in n
                                for n in r["notes"]))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(M.main(args), 0)
            with open(os.path.join(work, "actors.json")) as fh:
                # without --exterior both are stand-ins near home, each in its own hours
                self.assertEqual([(p["edid"], p["inputs"]["2"]["type"]) for p in json.load(fh)["actors"][0]["packages"]],
                                 [("S2S_AlvorWorkForge", "near_editor_location"),
                                  ("S2S_AlvorVisitWhiterun", "near_editor_location")])

            # 2026-11-15: an NPC Skyrim places outdoors (in a converted exterior cell) stands there; without
            # --exterior it is left out with a note
            elsewhere = rec(b"ACHR", 0x600, [(b"NAME", struct.pack("<I", 0x999)),       # Alvor not indoors
                                             (b"DATA", struct.pack("<6f", 1, 2, 3, 0, 0, 0))])
            outdoor = rec(b"ACHR", 0x650, [(b"NAME", struct.pack("<I", 0x100)),
                                           (b"DATA", struct.pack("<6f", 2100, 3050, 90, 0, 0, 0.5))])
            body = (grup(b"NPC_", 0, [npc]) + grup(b"PACK", 0, [forge, far, tpl])
                    + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [house, grup(0x500, 6, [grup(0x500, 8, [elsewhere])])])])])
                    + grup(b"WRLD", 0, [wrld, grup(0x3C, 1, [
                        ext, grup(0x510, 6, [grup(0x510, 9, [forge_mk, anvil, outdoor])]),
                        ext2, grup(0x520, 6, [grup(0x520, 9, [far_mk])])])]))
            with open(sky, "wb") as fh:
                fh.write(tes4 + body)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(M.main(args + ["--exterior", exterior]), 0)
            with open(os.path.join(work, "actors.json")) as fh:
                r = json.load(fh)
            ac = r["actors"][0]
            self.assertEqual((ac["cell"], ac["pos"], ac["source"]), ("exterior", [2100.0, 3050.0, 90.0],
                                                                     "000650:Skyrim.esm"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(M.main(args), 1)                                 # no actor placed
            with open(os.path.join(work, "actors.json")) as fh:
                r = json.load(fh)
            self.assertEqual(r["actors"], [])
            self.assertTrue(any("outdoors needs --exterior" in n for n in r["notes"]))



class AliasTests(unittest.TestCase):
    def test_eat_location_and_carry_start_become_the_sandbox_location(self):
        """2026-11-17 (owner's build log): Skyrim's Eat names its location "Eat Location" and CarryAndDropItem has a
        Carry Start reference; both are the Starfield Sandbox's Location (the stump / the woodpile), not left vanilla."""
        from fo4sf import packages
        with tempfile.TemporaryDirectory() as d:
            tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
            eat_t = pack(0x301, "Eat", 19, 0, None, [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0))], [0],
                         [(0, "Eat Location")], [("Procedure", "Eat")])
            carry_t = pack(0x311, "CarryAndDropItem", 19, 0, None,
                           [("SingleRef", b"PTDA", struct.pack("<iIi", 0, 0, 0)),
                            ("SingleRef", b"PTDA", struct.pack("<iIi", 0, 0, 0))], [0, 1],
                           [(0, "Carry Start"), (1, "Carry End")], [("Procedure", "Travel")])
            eat = pack(0x300, "FaendalEatStump12x1", 18, 0x301, (12, 0, 60),
                       [("Location", b"PLDT", struct.pack("<iIi", 0, 0x601, 256))], [0])
            carry = pack(0x310, "FaendalCarryFirewood7x2", 18, 0x311, (7, 0, 120),
                         [("SingleRef", b"PTDA", struct.pack("<iIi", 0, 0x602, 0)),
                          ("SingleRef", b"PTDA", struct.pack("<iIi", 0, 0x603, 0))], [0, 1])
            house = rec(b"CELL", 0x500, [(b"EDID", Z("FaendalsHouse")), (b"DATA", b"\x01\x00")])
            refs = [rec(b"REFR", f, [(b"NAME", struct.pack("<I", 0x3B)), (b"DATA", struct.pack("<6f", x, 0, 0, 0, 0, 0))])
                    for f, x in ((0x601, 100), (0x602, 200), (0x603, 300))]
            body = (grup(b"PACK", 0, [eat_t, carry_t, eat, carry])
                    + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [house, grup(0x500, 6, [grup(0x500, 8, refs)])])])]))
            sky_p = os.path.join(d, "Skyrim.esm")
            with open(sky_p, "wb") as fh:
                fh.write(tes4 + body)
            sf = os.path.join(d, "Starfield.esm")
            with open(sf, "wb") as fh:
                fh.write(tes4 + grup(b"PACK", 0, [pack(
                    0x2CB1, "Sandbox", 19, 0, None, [("Location", b"PLDT", struct.pack("<iIfI", 3, 0, 0, 0))], [2],
                    [(2, "Location")], [("Procedure", "Sandbox")])]))
            sf_tpls, _x = M.load_sf_templates(sf)
            sky = packages.Index(sky_p)
            try:
                notes = []
                e = M.convert_package(sky, sf_tpls, 0x300, {"FaendalsHouse"}, notes)
                c = M.convert_package(sky, sf_tpls, 0x310, {"FaendalsHouse"}, notes)
            finally:
                sky.close()
            self.assertEqual((e["inputs"]["2"]["type"], e["inputs"]["2"]["source"]), ("near_reference", "000601:Skyrim.esm"))
            self.assertEqual((c["inputs"]["2"]["type"], c["inputs"]["2"]["source"], c["inputs"]["2"]["radius_m"]),
                             ("near_reference", "000602:Skyrim.esm", M.CARRY_RADIUS_M))
            self.assertTrue(any("Carry End (SingleRef)" in n for n in notes))
            self.assertFalse(any("Eat Location" in n for n in notes))


class FurnitureTargetTests(unittest.TestCase):
    def test_sit_names_its_furniture(self):
        """2026-11-30 (owner: Whiterun's stall keepers never seen, Jenassa gone): Skyrim's Sit names its furniture as
        a specific reference (Search Criteria); it becomes Starfield's Sit Target. A Sit on furniture this build does
        not place, or on none of its own, is left out (its vanilla copy's target is a chair in Neon)."""
        from fo4sf import packages
        with tempfile.TemporaryDirectory() as d:
            tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
            sit_t = pack(0x321, "Sit", 19, 0, None,
                         [("Location", b"PLDT", struct.pack("<iIi", 3, 0, 0)),
                          ("TargetSelector", b"PTDA", struct.pack("<iIi", 0, 0, 0))], [0, 1],
                         [(0, "Sit Location"), (1, "Search Criteria")], [("Procedure", "Sit")])
            def sit(fid, edid, ttype, ref):
                return pack(fid, edid, 18, 0x321, (8, 0, 660),
                            [("Location", b"PLDT", struct.pack("<iIi", 0, ref, 256)),
                             ("TargetSelector", b"PTDA", struct.pack("<iIi", ttype, ref, 0))], [0, 1])
            pk = [sit_t, sit(0x330, "CarlottaStall", 0, 0x611), sit(0x331, "OnAStatic", 0, 0x612),
                  sit(0x332, "AnyChair", 1, 0x700)]
            furn = rec(b"FURN", 0x700, [(b"EDID", Z("CounterLeanMarker"))])
            stat = rec(b"STAT", 0x701, [(b"EDID", Z("Rock"))])
            house = rec(b"CELL", 0x500, [(b"EDID", Z("Market")), (b"DATA", b"\x01\x00")])
            refs = [rec(b"REFR", f, [(b"NAME", struct.pack("<I", base)), (b"DATA", struct.pack("<6f", 0, 0, 0, 0, 0, 0))])
                    for f, base in ((0x611, 0x700), (0x612, 0x701))]
            body = (grup(b"PACK", 0, pk) + grup(b"FURN", 0, [furn]) + grup(b"STAT", 0, [stat])
                    + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [house, grup(0x500, 6, [grup(0x500, 8, refs)])])])]))
            sky_p = os.path.join(d, "Skyrim.esm")
            with open(sky_p, "wb") as fh:
                fh.write(tes4 + body)
            sf = os.path.join(d, "Starfield.esm")
            with open(sf, "wb") as fh:
                fh.write(tes4 + grup(b"PACK", 0, [pack(
                    0x3896, "Sit", 19, 0, None, [("SingleRef", b"PTDA", struct.pack("<iIi", 0, 0x1DEA0C, 0)),
                                                 ("Float", b"CNAM", struct.pack("<f", 0))], [0, 1],
                    [(0, "Sit Target"), (1, "ActualSeconds")], [("Procedure", "Sit")])]))
            sf_tpls, _x = M.load_sf_templates(sf)
            sky = packages.Index(sky_p)
            try:
                notes = []
                got = M.convert_package(sky, sf_tpls, 0x330, {"Market"}, notes)
                static = M.convert_package(sky, sf_tpls, 0x331, {"Market"}, notes)
                by_type = M.convert_package(sky, sf_tpls, 0x332, {"Market"}, notes)
            finally:
                sky.close()
            self.assertEqual(got["inputs"]["0"], {"kind": "ref", "source": "000611:Skyrim.esm",
                                                  "skyrim": "Search Criteria"})
            self.assertIsNone(static)
            self.assertIsNone(by_type)
            self.assertTrue(any("OnAStatic" in n and "not furniture" in n for n in notes))
            self.assertTrue(any("AnyChair" in n and "names no furniture" in n for n in notes))

    def test_plugin_spike_leaves_out_unplaced_targets_and_sit_fallbacks(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8-sig") as fh:
            src = fh.read()
        self.assertIn("PlacedFurnitureKey(srcF)", src)
        self.assertIn("if (unplaced) continue;", src)
        self.assertIn('if (sft == "Sit" || sft == "UseIdleMarker") continue;', src)


class SettledConditionTests(unittest.TestCase):
    def test_quest_script_variables_and_the_clock(self):
        """2026-11-30 (owner: Saffir / Amren, Adrianne / Idolaf stand at one spot all day): in a settled game a quest
        script variable is the script's to answer (the intro scenes played), and GameHour is time of day; at the
        start both read as before (0, the start's hour)."""
        from fo4sf import skyrimdialog as SD
        var = {"function": SD.F["GetVMQuestVariable"], "op": 0, "value": 0.0, "param1": 0x270A4}
        hour = {"function": SD.F["GetGlobalValue"], "op": 3, "value": 8.0, "param1": 0x38}
        start = SD.World(globals_={0x38: 8.0})
        settled = SD.World(globals_={0x38: 8.0}, settled={0x123})
        self.assertEqual(SD.evaluate(var, {}, start), (True, "start"))
        self.assertEqual(SD.evaluate(var, {}, settled), (None, "script"))
        self.assertEqual(SD.evaluate(hour, {}, start), (True, "start"))
        self.assertEqual(SD.evaluate(hour, {}, settled), (None, "ambient"))
        self.assertEqual(SD.verdict({"conditions": [var, hour]}, {}, settled)[0], "drop")


class WhiterunRuleTests(unittest.TestCase):
    """2026-11-30 (Whiterun's NPCs): SandboxMultiLocation as a Sandbox at its first location (Kodlak, Hod at the inn),
    and a sandbox around its own spot for an NPC none of whose packages converted (Balgruuf, Irileth, Proventus)."""
    SANDBOX = {"form": 0x2CB1, "pack": {"inputs": [{"type": "Bool", "value": 0}, {"type": "Location", "value": None}],
                                        "input_names": [{"index": 12, "name": None}, {"index": 2, "name": None},
                                                        {"index": 12, "name": "Unlock"}, {"index": 2, "name": "Location"}]}}

    def test_multilocation_maps_to_sandbox(self):
        self.assertEqual(M.SKY_TO_SF["sandboxmultilocation"], "Sandbox")
        self.assertIn("sandboxmultilocation", M.FIRST_LOCATION_ONLY)

    def test_fallback_sandbox(self):
        p = M.fallback_sandbox("BalgruuftheGreater", self.SANDBOX)
        self.assertEqual(p["edid"], "S2S_BalgruuftheGreaterFallbackSandbox")
        self.assertEqual(p["sf_template_form"], "00002CB1")
        self.assertEqual((p["schedule"]["month"], p["schedule"]["hour"], p["schedule"]["duration_min"]), (0, -1, 0))
        self.assertEqual(p["inputs"]["2"]["type"], "near_editor_location")
        self.assertAlmostEqual(p["inputs"]["2"]["radius_m"], 7.314, places=3)
        self.assertIsNone(M.fallback_sandbox("X", {"form": 1, "pack": {"inputs": [], "input_names": []}}))


class SitAtTests(unittest.TestCase):
    """--sit-at: a Starfield Sit package naming one Skyrim furniture reference (2026-11-16, Alvor's forge)."""
    SIT = {"form": 0x123, "pack": {"inputs": [{"type": "Location", "value": None}, {"type": "SingleRef", "value": None}],
                                   "input_names": [{"index": 0, "name": None}, {"index": 5, "name": None},
                                                   {"index": 0, "name": "Place"}, {"index": 5, "name": "Furniture"}]}}

    def test_parse(self):
        self.assertEqual(M.parse_sit_at(["Alvor=0D6987:8:720", "alvor=1C785:12:60"]),
                         {"alvor": [("0D6987:Skyrim.esm", 8, 720), ("01C785:Skyrim.esm", 12, 60)]})
        with self.assertRaises(ValueError):
            M.parse_sit_at(["Alvor=0D6987"])

    def test_package(self):
        self.assertEqual(M.target_index(self.SIT), 5)
        p = M.sit_package("Alvor", "0D6987:Skyrim.esm", 8, 720, self.SIT)
        self.assertEqual(p["edid"], "S2S_AlvorSitAt0D6987")
        self.assertIsNone(p["skyrim"])                       # PluginSpike: no vanilla A/B fallback for it
        self.assertEqual(p["sf_template_form"], "00000123")
        self.assertEqual(p["schedule"]["hour"], 8)
        self.assertEqual(p["schedule"]["duration_min"], 720)
        self.assertEqual(p["schedule"]["month"], 0)
        self.assertEqual(p["inputs"], {"5": {"kind": "ref", "source": "0D6987:Skyrim.esm", "skyrim": "(--sit-at)"}})
        self.assertIsNone(M.sit_package("Alvor", "0D6987:Skyrim.esm", 8, 720,
                                        {"form": 1, "pack": {"inputs": [], "input_names": []}}))

    def test_place_fills_location_inputs(self):
        self.assertEqual(M.location_indexes(self.SIT), [0])
        place = {"kind": "location", "radius_m": 1.0, "type": "near_exterior_reference", "source": "0D6987:Skyrim.esm",
                 "pos": [1.0, 2.0, 3.0], "rot": [0, 0, 0], "cell": "exterior"}
        p = M.sit_package("Alvor", "0D6987:Skyrim.esm", 8, 720, self.SIT, place=place)
        self.assertEqual(p["inputs"]["0"]["type"], "near_exterior_reference")
        self.assertEqual(p["inputs"]["0"]["skyrim"], "(--sit-at place)")
        self.assertEqual(p["inputs"]["5"]["kind"], "ref")
        self.assertNotIn("0", M.sit_package("Alvor", "0D6987:Skyrim.esm", 8, 720, self.SIT)["inputs"])

    def test_plugin_spike_handles_ref_inputs(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('case "ref" when d is PackageDataTarget', cs)
        self.assertIn('IdFor("EXTFURN:" + src)', cs)                    # PlacedFurnitureKey (2026-11-30)
        self.assertIn("skj.ValueKind == JsonValueKind.Null) continue;", cs)

    def test_plugin_spike_package_location_near_an_npc_follows_it(self):
        """2026-11-17 (DorthePlay near Frodnar): the reserved key is PlaceActor's ACHR key, and both location kinds
        look it up before making a marker."""
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('var achr = new PlacedNpc(Id($"ACHR:{cellName}:{sk}")', cs)
        self.assertIn('IdFor($"ACHR:{atCellName}:{actorRow.GetProperty("skyrim").GetString()}")', cs)
        self.assertIn('atCell == "exterior" ? "exterior" : "FO4Port_" + atCell', cs)
        self.assertIn('var cellName = "FO4Port_" + src4;', cs)
        self.assertLess(cs.index("actorTargets.TryGetValue(srcRef"), cs.index("if (exterior && !placedBySource.ContainsKey(srcRef))"))
        self.assertLess(cs.index("actorTargets.TryGetValue(srcX"), cs.index("if (!extMarkerFor.TryGetValue(srcX"))

    def test_plugin_spike_targets_in_another_cell(self):
        """2026-12-04 (owner: Sven and Severio slept all day; "why isnt it just converting which cell to be in from
        skyrim"): a near_reference's stand-in marker goes into the target's Skyrim cell (held until that cell is
        built), once per Skyrim reference; in_cell points at Skyrim's cell, not the NPC's own."""
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        i = cs.index("FormKey CellMarker(string skyCell, string srcRef, JsonElement v)")
        body = cs[i:i + 1200]
        self.assertIn("if (markerFor.TryGetValue(srcRef, out var known)) return known;", body)     # one per reference
        self.assertIn('Id($"REFR:FO4Port_{skyCell}:{srcRef}:marker")', body)                      # the same key as before
        self.assertIn("if (builtCells.TryGetValue(skyCell, out var built)) built.Persistent.Add(m);", body)
        self.assertIn("pendingMarkers[skyCell] = list", body)
        self.assertIn("? cpo.FormKey : CellMarker(refCell, srcRef, v);", cs)
        self.assertIn('var inKey = IdFor("CELL:FO4Port_" + inCell);', cs)
        self.assertNotIn("new LocationCell { Link = new FormLink<ICellGetter>(cell.FormKey) }", cs)  # never the NPC's own
        j = cs.index('var cell = new Cell(Id("CELL:" + cellName), release)')
        self.assertIn("if (pendingMarkers.Remove(src4, out var heldMarkers))", cs[j:j + 400])


if __name__ == "__main__":
    unittest.main()
