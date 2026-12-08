"""Stage 3 of docs/npc/guards.md (2026-12-07, owner: "none of them have voicelines"): guard_voice.py picks Skyrim's
guard greetings, guard_convert.add_greetings writes them into S2SGuards.esm; on synthetic data."""
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
import guard_convert as G  # noqa: E402
import guard_voice as GV  # noqa: E402
import npc_voice  # noqa: E402
from fo4sf import skyrimdialog as SD  # noqa: E402

TAMRIEL, HOLD, TOWN, DRAGONSREACH, PALE, DAWNSTAR = 0x10, 0x11, 0x12, 0x13, 0x14, 0x15
PARENTS = {HOLD: TAMRIEL, TOWN: HOLD, DRAGONSREACH: TOWN, PALE: TAMRIEL, DAWNSTAR: PALE}
CELLS = {0x30: "WhiterunBanneredMare", 0x31: "DawnstarWindpeakInn"}
QUEST, GUARD_FACTION, VOICE = 0x100, 0x900, 0x5


def cond(name, p1=0, value=1.0, op=0, run_on=0):
    return {"function": SD.F[name], "param1": p1, "value": value, "op": op, "run_on": run_on, "or": False,
            "use_global": False, "reference": 0}


class PlaceTests(unittest.TestCase):
    def test_location_rule(self):
        rule = GV.location_rule(PARENTS, TOWN)
        self.assertTrue(rule(TOWN))
        self.assertTrue(rule(HOLD))
        self.assertTrue(rule(TAMRIEL))
        self.assertIsNone(rule(DRAGONSREACH))            # somewhere in town: left to chance
        self.assertFalse(rule(DAWNSTAR))
        self.assertFalse(rule(PALE))

    def test_place_hook_in_evaluate(self):
        world = SD.World()
        guard = {"form_id": 0x50, "factions": [], "race": 0, "female": False, "voice": VOICE}
        ev = lambda c: SD.evaluate(c, guard, world)[0]  # noqa: E731
        before = ev(cond("GetInCurrentLoc", DAWNSTAR))
        world.place = GV.place_rule(PARENTS, TOWN, CELLS.get, "Whiterun")
        self.assertIs(ev(cond("GetInCurrentLoc", DAWNSTAR)), False)
        self.assertIs(ev(cond("GetInCurrentLoc", TOWN)), True)
        self.assertIs(ev(cond("GetInCurrentLoc", DAWNSTAR, value=0.0)), True)       # == 0: not in Dawnstar
        self.assertEqual(ev(cond("GetInCurrentLoc", DRAGONSREACH)), before)          # undecided: as without the hook
        self.assertIs(ev(cond("GetInCell", 0x31)), False)
        self.assertEqual(ev(cond("GetInCell", 0x30)), before)
        world.place = None
        self.assertEqual(ev(cond("GetInCurrentLoc", DAWNSTAR)), before)

    def test_undecided(self):
        self.assertEqual(GV.undecided(["GetCurrentTime ambient", "GetRandomPercent ambient", "GetIsID keep"]),
                         {"GetCurrentTime", "GetRandomPercent"})


class PickTests(unittest.TestCase):
    def setUp(self):
        self.world = SD.World(quests={QUEST: 1})
        self.world.place = GV.place_rule(PARENTS, TOWN, CELLS.get, "Whiterun")
        self.guard = {"form_id": 0x50, "factions": [(GUARD_FACTION, 0)], "race": 0, "female": False, "voice": VOICE}

    def info(self, fid, conds, text="Hm?"):
        return {"form_id": fid, "conditions": conds, "responses": [{"number": 1, "text": text, "text_id": None}]}

    def test_pick(self):
        guard_line = [cond("GetInFaction", GUARD_FACTION)]
        infos = [
            self.info(0xA01, guard_line, "I used to be an adventurer like you."),
            self.info(0xA02, guard_line + [cond("GetRandomPercent", 0, 50.0, op=4)], "No lollygaggin'."),
            self.info(0xA03, guard_line + [cond("GetCurrentTime", 0, 20.0, op=3)], "Bit late to be wandering."),
            self.info(0xA04, guard_line + [cond("GetInCurrentLoc", DAWNSTAR)], "Nightmares."),
            self.info(0xA05, guard_line + [cond("GetIsID", 0x77)], "Someone else's line."),
            self.info(0xA06, guard_line, "No audio for this one."),
            self.info(0xA07, guard_line + [cond("GetInCurrentLoc", DRAGONSREACH)], "The Jarl's busy."),
        ]
        topics = [{"subtype_code": "HELO", "quest": QUEST, "edid": "GuardHello", "infos": infos},
                  {"subtype_code": "IDAT", "quest": QUEST, "edid": "Idle", "infos": [self.info(0xB01, guard_line)]},
                  {"subtype_code": "HELO", "quest": 0x101, "edid": "OtherQuest", "infos": [self.info(0xC01, [])]}]
        files = {("maleguard", f, 1) for f in (0xA01, 0xA02, 0xA03, 0xA04, 0xA05, 0xA07, 0xB01, 0xC01)}
        lines, skipped = GV.pick(topics, {}, files, self.guard, "MaleGuard", self.world, {"DialogueGuardsGeneral"},
                                 {QUEST: "DialogueGuardsGeneral", 0x101: "DialogueWindhelm"})
        self.assertEqual([ln["info"] for ln in lines], ["00000A01", "00000A02"])
        self.assertEqual(lines[0]["text"], "I used to be an adventurer like you.")
        self.assertEqual(lines[0]["quest"], "DialogueGuardsGeneral")
        self.assertEqual(skipped.get("needs a Starfield condition: GetCurrentTime"), 1)
        self.assertEqual(skipped.get("no audio in MaleGuard"), 1)
        self.assertEqual(skipped.get("needs a Starfield condition: GetInCurrentLoc"), 1)   # in Dragonsreach only
        self.assertEqual(sum(v for k, v in skipped.items() if k.startswith("not at the start")), 1)   # Dawnstar

    def test_not_a_guard(self):
        topics = [{"subtype_code": "HELO", "quest": QUEST, "edid": "GuardHello",
                   "infos": [self.info(0xA01, [cond("GetInFaction", GUARD_FACTION)])]}]
        farmer = dict(self.guard, factions=[])
        lines, _ = GV.pick(topics, {}, {("maleguard", 0xA01, 1)}, farmer, "MaleGuard", self.world,
                           {"DialogueGuardsGeneral"}, {QUEST: "DialogueGuardsGeneral"})
        self.assertEqual(lines, [])

    def test_guard_speaker_takes_template_factions(self):
        npcs = {0x1: {"edid": "GuardTemplate", "factions": [(GUARD_FACTION, 0)], "template": None},
                0x2: {"edid": "GuardPatrol", "factions": [(0x901, 1)], "template": 0x1, "template_flags": 0x4}}
        sp = GV.guard_speaker(npcs, {n["edid"].lower(): n for n in npcs.values()}, "GuardPatrol")
        # 2026-12-07: Use Factions (0x4) means the template's factions, not its own (Skyrim ignores those)
        self.assertEqual(dict(sp["factions"]), {GUARD_FACTION: 0})
        self.assertEqual(npcs[0x2]["factions"], [(0x901, 1)])            # the record itself unchanged


class AddGreetingsTests(unittest.TestCase):
    def test_add_greetings(self):
        with tempfile.TemporaryDirectory() as d:
            voice, out = os.path.join(d, "voice"), os.path.join(d, "out")
            os.makedirs(os.path.join(voice, "lines", "MaleGuard"))
            lines = []
            for info in ("00000A01", "00000A02"):
                stem = os.path.join(voice, "lines", "MaleGuard", info + "_1")
                with open(stem + ".wem", "wb") as fh:
                    fh.write(b"RIFF" + info.encode())
                with open(stem + ".ffxanim", "wb") as fh:
                    fh.write(b"LIP")
                lines.append({"info": info, "number": 1, "text": "Line " + info, "result": "wem"})
            lines.append({"info": "00000A03", "number": 1, "text": "not converted", "result": "no audio"})
            with open(os.path.join(voice, "lines.json"), "w", encoding="utf-8") as fh:
                json.dump({"npcs": [{"npc": "EncGuardM05", "voice_type": "MaleGuard", "lines": lines}]}, fh)
            rows = [{"edid": "S2SGuard_A", "skyrim_voice": "MaleGuard", "voice": "GenericMaleEvenToned",
                     "test_npc": {"form_id": "08000803"}},
                    {"edid": "S2SGuard_B", "skyrim_voice": "maleguard", "voice": "GenericMaleEvenToned",
                     "test_npc": {"form_id": "08000804"}},
                    {"edid": "S2SGuard_C", "skyrim_voice": "MaleCommander", "voice": "GenericMaleEvenToned",
                     "test_npc": {"form_id": "08000805"}}]
            header = bytes(24)
            tpl = (b"QUST", header, [(b"EDID", b"DialogueGeneric\0"), (b"CTDA", bytes(32)), (b"DNAM", bytes(4))], 0x1)
            fids = iter(range(0x08000900, 0x08000A00))
            notes = []
            quests, children = G.add_greetings(rows, voice, out, tpl, lambda: next(fids), notes)

            self.assertEqual(len(quests), 1)
            q = quests[0]
            self.assertEqual(dict(q[2])[b"EDID"], b"S2S_SkyrimGuardGreetings\0")
            self.assertNotIn(b"CTDA", [s for s, _ in q[2]])
            gq, [topic] = children[q[3]]
            gd, infos = children[topic[3]]
            self.assertEqual((gq, gd), (10, 7))
            self.assertEqual(dict(topic[2])[b"SNAM"], b"HELO")
            self.assertEqual(struct.unpack("<I", dict(topic[2])[b"TIFC"])[0], 2)
            self.assertEqual(len(infos), 2)
            for k, (t, _h, subs, fid) in enumerate(infos):
                ctdas = [d for s, d in subs if s == b"CTDA"]
                self.assertEqual([struct.unpack_from("<I", c, 12)[0] for c in ctdas], [0x08000803, 0x08000804])
                self.assertEqual([c[0] for c in ctdas], [1, 0])          # A OR B
                self.assertEqual(struct.unpack_from("<I", dict(subs)[b"TRDA"], 4)[0], fid & 0xFFFFFF)
                flags = struct.unpack_from("<H", dict(subs)[b"ENAM"])[0]
                self.assertEqual(bool(flags & npc_voice.RANDOM_END), k == 1)
                folder = os.path.join(out, "Sound", "Voice", G.PLUGIN, "GenericMaleEvenToned")
                self.assertTrue(os.path.isfile(os.path.join(folder, f"{fid & 0xFFFFFF:08x}.wem")))
                self.assertTrue(os.path.isfile(os.path.join(folder, f"{fid & 0xFFFFFF:08x}.ffxanim")))
            self.assertEqual(rows[0]["greetings"]["lines"], 2)
            self.assertNotIn("greetings", rows[2])
            self.assertTrue(any("S2SGuard_C: no greetings" in n for n in notes))

    def test_add_greetings_per_guard(self):
        # 2026-12-07: guard_voice --guards-from's pick per guard (guard_lines.json by_guard): Riverwood's guards are
        # not in GuardFactionWhiterun, so the town's tips are not theirs. 2026-12-08: a guard the pick does not name
        # (another city's) says none of them - the lines were picked for Whiterun Hold
        with tempfile.TemporaryDirectory() as d:
            voice, out = os.path.join(d, "voice"), os.path.join(d, "out")
            os.makedirs(os.path.join(voice, "lines", "MaleGuard"))
            lines = []
            for info in ("00000A01", "00000A02"):
                stem = os.path.join(voice, "lines", "MaleGuard", info + "_1")
                with open(stem + ".wem", "wb") as fh:
                    fh.write(b"RIFF")
                lines.append({"info": info, "number": 1, "text": "Line " + info, "result": "wem"})
            with open(os.path.join(voice, "lines.json"), "w", encoding="utf-8") as fh:
                json.dump({"npcs": [{"npc": "EncGuardM05", "voice_type": "MaleGuard", "lines": lines}]}, fh)
            with open(os.path.join(voice, "guard_lines.json"), "w", encoding="utf-8") as fh:
                json.dump({"voices": {"MaleGuard": {"by_guard": {"GuardCity": ["00000A01", "00000A02"],
                                                                 "GuardRiverwood": ["00000A01"]}}}}, fh)
            rows = [{"edid": e, "skyrim_voice": "MaleGuard", "voice": "GenericMaleEvenToned",
                     "test_npc": {"form_id": f}}
                    for e, f in (("GuardCity", "08000803"), ("GuardRiverwood", "08000804"), ("GuardNew", "08000805"))]
            tpl = (b"QUST", bytes(24), [(b"EDID", b"DialogueGeneric\0"), (b"DNAM", bytes(4))], 0x1)
            fids = iter(range(0x08000900, 0x08000A00))
            quests, children = G.add_greetings(rows, voice, out, tpl, lambda: next(fids), [])
            _gq, [topic] = children[quests[0][3]]
            _gd, infos = children[topic[3]]
            said = [[struct.unpack_from("<I", d, 12)[0] for s, d in subs if s == b"CTDA"] for _t, _h, subs, _f in infos]
            self.assertEqual(said, [[0x08000803, 0x08000804], [0x08000803]])
            self.assertEqual([r["greetings"]["lines"] for r in rows], [2, 1, 0])


    def test_add_greetings_from_several_towns(self):
        # 2026-12-08 (owner: "other guards dont have voices?"): one guard_voice folder per town, each picked for its own
        # guards; a line both towns picked (same voice, same INFO) is one response said by the guards of both
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out")
            dirs = []
            for town, voice, infos, guards in (("whiterun", "MaleGuard", ("00000A01", "00000A02"), {"GuardW": ["00000A01", "00000A02"]}),
                                               ("riften", "MaleGuard", ("00000A01", "00000A03"), {"GuardR": ["00000A01", "00000A03"]}),
                                               ("riften2", "FemaleNord", ("00000B01",), {"GuardRF": ["00000B01"]})):
                vd = os.path.join(d, town)
                os.makedirs(os.path.join(vd, "lines", voice))
                lines = []
                for info in infos:
                    with open(os.path.join(vd, "lines", voice, info + "_1.wem"), "wb") as fh:
                        fh.write(b"RIFF" + town.encode())
                    lines.append({"info": info, "number": 1, "text": "Line " + info, "result": "wem"})
                with open(os.path.join(vd, "lines.json"), "w", encoding="utf-8") as fh:
                    json.dump({"npcs": [{"npc": "X", "voice_type": voice, "lines": lines}]}, fh)
                with open(os.path.join(vd, "guard_lines.json"), "w", encoding="utf-8") as fh:
                    json.dump({"voices": {voice: {"by_guard": guards}}}, fh)
                dirs.append(vd)
            rows = [{"edid": e, "skyrim_voice": v, "voice": "GenericMaleEvenToned" if v == "MaleGuard" else
                     "GenericFemaleEvenToned", "test_npc": {"form_id": f}}
                    for e, v, f in (("GuardW", "MaleGuard", "08000803"), ("GuardR", "MaleGuard", "08000804"),
                                    ("GuardRF", "FemaleNord", "08000805"))]
            tpl = (b"QUST", bytes(24), [(b"EDID", b"DialogueGeneric\0"), (b"DNAM", bytes(4))], 0x1)
            fids = iter(range(0x08000900, 0x08000A00))
            notes = []
            quests, children = G.add_greetings(rows, dirs, out, tpl, lambda: next(fids), notes)
            _gq, [topic] = children[quests[0][3]]
            _gd, infos = children[topic[3]]
            said = sorted(sorted(struct.unpack_from("<I", dd, 12)[0] for s, dd in subs if s == b"CTDA")
                          for _t, _h, subs, _f in infos)
            self.assertEqual(said, [[0x08000803], [0x08000803, 0x08000804], [0x08000804], [0x08000805]])
            self.assertEqual([r["greetings"]["lines"] for r in rows], [2, 2, 1])
            self.assertEqual(notes, [])

    def test_npc_with_voice_prefers_a_guard_face(self):
        npcs = {1: {"edid": "Ysolda", "voice": 7}, 2: {"edid": "EncGuardSonsF03FemaleNord", "voice": 7},
                3: {"edid": "Hod", "voice": 8}}
        self.assertEqual(GV.npc_with_voice(npcs, 7), "EncGuardSonsF03FemaleNord")
        self.assertIsNone(GV.npc_with_voice(npcs, 9))


if __name__ == "__main__":
    unittest.main()
