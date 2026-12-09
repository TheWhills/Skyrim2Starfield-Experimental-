"""town_npcs.py: who lives in a town and what each still needs (2026-11-30, owner: Whiterun's NPCs with their
schedules; outfits converted before are reused, only the missing ones converted)."""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import town_npcs as T  # noqa: E402


def row(edid, **kw):
    r = {"edid": edid, "leveled": False, "disabled": False, "enable_parent": False, "unique": True, "child": False,
         "race": "NordRace", "outfit": None, "items": [], "outfit_converted": None, "cell": "WhiterunX",
         "face_fitted": False}
    r.update(kw)
    r["status"] = T.classify(r)
    return r


class ClassifyTests(unittest.TestCase):
    def test_status(self):
        self.assertEqual(row("Ysolda")["status"], "place")
        self.assertEqual(row("Lars", child=True, race="NordRaceChild")["status"], "child")
        self.assertEqual(row("GuardWhiterun", leveled=True, unique=False)["status"], "leveled")
        self.assertEqual(row("HousecarlWhiterun", disabled=True)["status"], "quest")       # Lydia: with her quest
        self.assertEqual(row("GuardGate", enable_parent=True)["status"], "quest")
        self.assertEqual(row("EncCow", unique=False)["status"], "not unique")
        self.assertTrue(T.is_child_race("ImperialRaceChild"))
        self.assertFalse(T.is_child_race("ElderRace"))


class OutfitTests(unittest.TestCase):
    def test_status_against_ids(self):
        have = {"s2s_clothesfarmclothes04", "s2s_clothesfarmboots04", "s2s_farmclothesoutfit04"}
        items, done = T.outfit_status({"edid": "FarmClothesOutfit04",
                                       "items": ["ClothesFarmClothes04", "ClothesFarmBoots04"]}, have)
        self.assertTrue(done)
        self.assertTrue(all(i["converted"] for i in items))
        items, done = T.outfit_status({"edid": "MonkOutfit", "items": ["ClothesMonkRobes", "ClothesFarmBoots04"]},
                                      have)
        self.assertFalse(done)
        self.assertEqual([i["converted"] for i in items], [False, True])
        self.assertEqual(T.outfit_status(None, have), ([], None))
        items, done = T.outfit_status({"edid": "X", "items": ["A"]}, None)            # no ids file: unknown
        self.assertIsNone(done)
        self.assertIsNone(items[0]["converted"])

    def test_converted_ids(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(T.converted_ids(d))
            with open(os.path.join(d, T.IDS), "w", encoding="utf-8") as fh:
                json.dump({"ids": {"S2S_ClothesMonkRobes": "000801"}}, fh)
            self.assertEqual(T.converted_ids(d), {"s2s_clothesmonkrobes"})


class PlanTests(unittest.TestCase):
    def test_only_what_is_missing(self):
        rows = [
            row("Ysolda", outfit={"edid": "FarmClothesOutfit04"}, outfit_converted=True,
                items=[{"edid": "ClothesFarmClothes04", "converted": True}]),
            row("Danica", outfit={"edid": "MonkOutfit"}, outfit_converted=False,
                items=[{"edid": "ClothesMonkRobesHooded", "converted": False},
                       {"edid": "ClothesMonkBoots", "converted": False}]),
            row("Heimskr", outfit={"edid": "MonkOutfit"}, outfit_converted=False,          # the same outfit: once
                items=[{"edid": "ClothesMonkRobesHooded", "converted": False},
                       {"edid": "ClothesMonkBoots", "converted": False}]),
            row("Hulda", outfit={"edid": "FarmClothesOutfit02"}, outfit_converted=False,   # items done, OTFT not
                items=[{"edid": "ClothesFarmClothes02", "converted": True}]),
            row("Lars", child=True, race="NordRaceChild", outfit={"edid": "ChildOutfit03"}, outfit_converted=False,
                items=[{"edid": "ClothesChild03", "converted": False}]),
            row("GuardGate", enable_parent=True, outfit={"edid": "GuardOutfit"}, outfit_converted=False,
                items=[{"edid": "ArmorGuardCuirassWhiterun", "converted": False}]),
        ]
        p = T.plan(rows, ["Ralof", "Ysolda", "Dorthe"])
        self.assertEqual(p["item_convert_npcs"], ["Danica", "Heimskr", "Hulda"])          # not Ysolda, not the guard
        self.assertEqual(p["item_convert_child_npcs"], {"NordRaceChild": ["Lars"]})
        self.assertEqual(p["new_items"], ["ClothesChild03", "ClothesMonkBoots", "ClothesMonkRobesHooded"])
        self.assertEqual(p["reused_items"], ["ClothesFarmClothes02"])
        # face_fit: the NPCs it has first, in its order (its record ids stay), then the new ones
        self.assertEqual(p["face_fit_npcs"], ["Ralof", "Ysolda", "Dorthe", "Danica", "Heimskr", "Hulda", "Lars"])
        self.assertEqual(p["actors"], ["Ysolda", "Danica", "Heimskr", "Hulda", "Lars"])
        md = T.report_md(rows, p, ["a note"])
        self.assertIn("| Danica | place |", md)
        self.assertIn("-Actors (5)", md)


class TownCellTests(unittest.TestCase):
    def test_built_batch_wins_else_the_world_doors(self):
        # 2026-12-08: another city's people are listed before its interiors are built (riverwood_doors -FromWorld)
        calls = []
        orig = T.world_cell_names
        T.world_cell_names = lambda esm, world, depth=1: calls.append((world, depth)) or {"SolitudeBluePalace"}
        try:
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(T.town_cell_names(d, "Skyrim.esm", "SolitudeWorld"), {"SolitudeBluePalace"})
                self.assertEqual(T.town_cell_names(d, "Skyrim.esm"), set())
                cell = os.path.join(d, "WhiterunBreezehome.json")
                with open(cell, "w", encoding="utf-8") as fh:
                    json.dump({"cell": "WhiterunBreezehome"}, fh)
                with open(os.path.join(d, "cells.txt"), "w", encoding="utf-8") as fh:
                    fh.write(cell + chr(10))
                self.assertEqual(T.town_cell_names(d, "Skyrim.esm", "SolitudeWorld"), {"WhiterunBreezehome"})
        finally:
            T.world_cell_names = orig
        self.assertEqual(calls, [("SolitudeWorld", 1)])

    def test_taken_by_another_town(self):
        # 2026-12-08: Rorikstead's guards are in Whiterun's list (outside guards): another town's placed NPCs only
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "town_npcs.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"npcs": [{"edid": "GuardRoriksteadImperial", "status": "guard"},
                                    {"edid": "Erik", "status": "elsewhere"}, {"edid": "Mralki", "status": "place"},
                                    {"edid": "MS10Pirate1", "status": "quest"}]}, fh)
            self.assertEqual(T.taken_npcs([p, os.path.join(d, "missing.json")]), {"guardroriksteadimperial", "mralki"})

    def test_open_map_town_by_name(self):
        # 2026-12-08 (Dawnstar): a town on the open map has no worldspace: its interiors by EditorID (-Find)
        orig = T.find_cell_names
        T.find_cell_names = lambda esm, find: {"DawnstarWindpeakInn"} if find == "^Dawnstar(?!Sanctuary)" else set()
        try:
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(T.town_cell_names(d, "Skyrim.esm", find="^Dawnstar(?!Sanctuary)"), {"DawnstarWindpeakInn"})
                self.assertEqual(T.town_cell_names(d, "Skyrim.esm"), set())
        finally:
            T.find_cell_names = orig


def _sub(sig, data):
    return (sig, data)


class FakeIndex:
    """packages.Index's shape: by_type, world_of_cell, cell_of, world_of, subs."""

    def __init__(self, recs, cell_of, world_of_cell):
        self.recs = recs                                     # fid -> (type, [(sig, data)])
        self.by_type = {}
        for f, (t, _s) in recs.items():
            self.by_type.setdefault(t, []).append(f)
        self.cell_of = cell_of
        self.world_of_cell = world_of_cell

    def subs(self, fid):
        return self.recs.get(fid, (None, []))[1]

    def world_of(self, ref):
        c = self.cell_of.get(ref)
        return self.world_of_cell.get(c) if c is not None else None


class LocationRefsTests(unittest.TestCase):
    def test_own_location_else_cell_else_the_cell_under_it(self):
        import struct
        u = lambda v: struct.pack("<I", v)                                          # noqa: E731
        town, inn, other, world, elsewhere = 0x100, 0x101, 0x102, 0x50, 0x51
        recs = {
            town: (b"LCTN", []), inn: (b"LCTN", [_sub(b"PNAM", u(town))]), other: (b"LCTN", []),
            0x10: (b"CELL", [_sub(b"XCLC", struct.pack("<ii", 7, 25)), _sub(b"XLCN", u(town))]),
            0x11: (b"CELL", [_sub(b"XCLC", struct.pack("<ii", 0, 0)), _sub(b"XLCN", u(other))]),
            0x12: (b"CELL", []),                                                    # the persistent cell
            0x13: (b"CELL", [_sub(b"XCLC", struct.pack("<ii", 7, 25)), _sub(b"XLCN", u(town))]),
            0x200: (b"ACHR", [_sub(b"XLCN", u(inn))]),                              # its own location, inside the town
            0x201: (b"ACHR", []),                                                   # its cell's
            0x202: (b"ACHR", [_sub(b"DATA", struct.pack("<6f", 7 * 4096 + 5, 25 * 4096 + 5, 0, 0, 0, 0))]),
            0x203: (b"ACHR", []),                                                   # another location's cell
            0x204: (b"ACHR", []),                                                   # another world
        }
        cell_of = {0x200: 0x11, 0x201: 0x10, 0x202: 0x12, 0x203: 0x11, 0x204: 0x13}
        sky = FakeIndex(recs, cell_of, {0x10: world, 0x11: world, 0x12: world, 0x13: elsewhere})
        self.assertEqual(T.location_refs(sky, world, town), {0x200, 0x201, 0x202})
        self.assertEqual(T.location_refs(sky, world, other), {0x203})


class BuildScriptTests(unittest.TestCase):
    def test_other_towns_keep_every_towns_guards_and_children(self):
        with open(os.path.join(ROOT, "tools", "owner", "whiterun_npcs.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertIn('[string]$Town = "Whiterun",', ps)
        # several towns per run (2026-12-08), each checked against the list
        self.assertIn('$Town.Split(",") | ForEach-Object { $_.Trim() }', ps)
        self.assertIn("if ($AllTowns -notcontains $t)", ps)
        self.assertIn('$AllTowns = @("Whiterun", "Solitude", "Windhelm", "Riften", "Markarth") + @($OpenTowns.Keys)', ps)
        # the other open-map towns (2026-12-08): each with its area, no two overlapping, Riverwood's (2..6, -14..-10) too
        import re as _re
        areas = {"Riverwood": (2, 6, -14, -10)}
        for m in _re.finditer(r'(\w+) = @\{ Find = "[^"]+"; Nav = "(-?\d+),(-?\d+)"; Radius = (\d+); Quest = "(\w*)" \}', ps):
            x, y, r = int(m.group(2)), int(m.group(3)), int(m.group(4))
            areas[m.group(1)] = (x - r, x + r, y - r, y + r)
        self.assertGreaterEqual(len(areas), 20)
        names = sorted(areas)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                A, B = areas[a], areas[b]
                self.assertFalse(A[0] <= B[1] and B[0] <= A[1] and A[2] <= B[3] and B[2] <= A[3], (a, b))
        self.assertIn('foreach ($other in $townListOf.Keys) { if ($other -ne $t -and (Test-Path $townListOf[$other])) { $from += @("--taken", $townListOf[$other]) } }', ps)
        self.assertIn('if ($d.Quest) { $ta += @("-TalkQuests", $d.Quest) }', ps)
        # 2026-12-08 (owner: "Yes start with dawnstar"): a town on the open map, Riverwood's way, into its own plugin
        self.assertIn('Dawnstar = @{ Find = "^Dawnstar(?!Sanctuary)"; Nav = "7,25"; Radius = 2; Quest = "DialogueDawnstar" }', ps)
        self.assertIn('@("--find", $d.Find, "--location", $d.Location, "--location-world", $d.World)', ps)
        self.assertIn('"-Plugin", "Skyrim$t.esm", "-Find", $d.Find, "-Exterior", $d.City', ps)
        self.assertIn("@ta -NoSpin -Furniture -Items -Navmesh", ps)
        # each town's small talk from its own dialogue quest (2026-12-08: the cities and Dawnstar had none)
        self.assertEqual(ps.count('"-TalkQuests", "Dialogue$t")'), 1)
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            rw = fh.read()
        self.assertIn('if ($TalkQuests) { $ta += @("--quests", $TalkQuests) }', rw)
        self.assertIn('foreach ($t in $townLists) { if (Test-Path $t) { $ga += @("--town-npcs", $t) } }', ps)
        self.assertIn("Where-Object { $_.child }", ps)                 # children fitted before keep their shape
        self.assertIn('"-Plugin", "Skyrim$t.esm", "-FromWorld", $d.World', ps)
        # -Town All (2026-12-08): every town's list, then ONE outfit / face_fit / guards run, then each town's build
        self.assertIn('$Towns = @(if ($Town -eq "All") { $AllTowns } else { $Town.Split(",")', ps)
        self.assertEqual(ps.count(r"scripts\npc\face_fit.py"), 1)
        self.assertEqual(ps.count(r"scripts\npc\guard_convert.py @ga"), 1)
        # 2026-12-08 (spacesuits, Starfield voices): after face_fit every town plugin built before takes the new face
        # records; the townsfolk's Skyrim lines are converted for every town's NPCs, the ones converted before kept
        self.assertIn(r'& python -I scripts\npc\refresh_town_npcs.py --face "$face\S2SFaceTest.esm" @gp @townPlugins', ps)
        self.assertLess(ps.index(r"scripts\npc\face_fit.py"), ps.index(r"scripts\npc\refresh_town_npcs.py"))
        # the voiced answers follow their speakers' voice types (2026-12-08: the cities' shopkeepers were silent)
        self.assertIn(r'& python -I scripts\npc\refresh_town_voices.py --face "$face\S2SFaceTest.esm" --mods $mods '
                      r'--starfield $SF @townPlugins', ps)
        self.assertLess(ps.index(r"scripts\npc\refresh_town_npcs.py"), ps.index(r"scripts\npc\refresh_town_voices.py"))
        # 2026-12-09: and again over the towns this run built (3c runs before 4b: the four rebuilt cities' voice files
        # stayed under older voice types)
        tail = ps[ps.index("$built += \"Skyrim$t.esm\""):]
        self.assertIn(r'& python -I scripts\npc\refresh_town_voices.py --face "$face\S2SFaceTest.esm" --mods $mods '
                      r'--starfield $SF @builtPlugins', tail)
        self.assertLess(ps.index(r"scripts\npc\skyrim_voice.py"), ps.index(r"scripts\npc\face_fit.py"))
        self.assertIn("(@($voiceDone) + $voiceNew | Select-Object -Unique)", ps)
        self.assertIn("--voice-lines $voiceDir", ps)
        # 2026-12-08 (owner: "other guards dont have voices?"): every town's guards get their own greetings pick
        self.assertIn('foreach ($q in @("DialogueGuardsGeneral", "Dialogue$tn", "DialogueGuardsHBlocker"))', ps)
        self.assertIn('if (Test-Path (Join-Path $gvOut "lines.json")) { $ga += @("--voice-lines", $gvOut) }', ps)
        self.assertNotIn("Skyrim greetings are Whiterun Hold's only for now", ps)
        # Whiterun's commander speaks MaleCommander: every town's pick takes its guards' face voices, Whiterun's too
        self.assertLess(ps.index('$vo = @("MaleGuard=EncGuardImperialM05MaleGuard"'), ps.index("guards' greetings: $tn"))
        self.assertNotIn('if ($tn -ne "Whiterun") {\n                $vo', ps)
        # PowerShell's names ignore case: $town (the list) once took -Town's ValidateSet and stopped the Solitude run
        import re
        spellings = {}
        for m in re.finditer(r"[$]([A-Za-z_][A-Za-z0-9_]*)", ps):
            spellings.setdefault(m.group(1).lower(), set()).add(m.group(1))
        self.assertEqual({k: v for k, v in spellings.items() if len(v) > 1}, {})

    def test_whiterun_build_places_npcs_and_the_city_navmesh(self):
        with open(os.path.join(ROOT, "tools", "owner", "whiterun_interiors.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertNotIn("-NoActors -NoSpin", ps)                    # the build no longer leaves the people out
        self.assertIn('$extra.NavWorld = "WhiterunWorld"', ps)
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            rw = fh.read()
        self.assertIn('[string]$NavWorld = "Tamriel"', rw)
        self.assertEqual(rw.count("--world-edid $NavWorld"), 2)        # export and compare


if __name__ == "__main__":
    unittest.main()
