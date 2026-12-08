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


class BuildScriptTests(unittest.TestCase):
    def test_other_towns_keep_every_towns_guards_and_children(self):
        with open(os.path.join(ROOT, "tools", "owner", "whiterun_npcs.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertIn('[ValidateSet("Whiterun", "Solitude", "Windhelm", "Riften", "Markarth", "All")][string]$Town = "Whiterun"', ps)
        self.assertIn('foreach ($t in $townLists) { if (Test-Path $t) { $ga += @("--town-npcs", $t) } }', ps)
        self.assertIn("Where-Object { $_.child }", ps)                 # children fitted before keep their shape
        self.assertIn('"-Plugin", "Skyrim$t.esm", "-FromWorld", $d.World', ps)
        # -Town All (2026-12-08): every town's list, then ONE outfit / face_fit / guards run, then each town's build
        self.assertIn('$Towns = @(if ($Town -eq "All") { $AllTowns } else { $Town })', ps)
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
