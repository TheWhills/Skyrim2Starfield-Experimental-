"""scripts/npc/small_talk.py (2026-12-04, owner: generic NPC dialogue, "Yes, one NPC first") on synthetic Skyrim records,
and PluginSpike's TALK block / riverwood_doors.ps1's -TalkNpc."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))

import small_talk as T  # noqa: E402
from fo4sf import skyrimdialog as D  # noqa: E402

TOWN, STORY, ADRIANNE, OTHER = 0x270A4, 0x264D7, 0x13BB9, 0x13B9F


def cond(function, param1=0, value=1.0):
    return {"function": function, "name": str(function), "param1": param1, "param2": 0, "op": 0, "value": value,
            "run_on": 0, "reference": 0, "or": False, "use_global": False}


def topic(fid, edid, prompt, quest, *infos):
    return fid, {"form_id": fid, "edid": edid, "text": prompt, "text_id": None, "quest": quest, "infos": list(infos)}


def info(fid, who, *texts):
    # responses out of order, as Skyrim stores Adrianne's (1, 3, 2, 4)
    rs = [{"number": n, "text": t, "text_id": None} for n, t in texts]
    return {"form_id": fid, "conditions": [cond(D.GET_IS_ID, who)], "responses": rs}


def branch(edid, start, flags=T.TOP_LEVEL):
    subs = [(b"EDID", edid.encode() + b"\0"), (b"DNAM", struct.pack("<I", flags)), (b"SNAM", struct.pack("<I", start))]
    return T.parse_branch(subs)


class TopicsTests(unittest.TestCase):
    def setUp(self):
        self.topics = dict([
            topic(0x100, "AdrianneWhiterun", "What can you tell me about Whiterun?", TOWN,
                  info(0x200, ADRIANNE, (1, "Hmph. Plenty."), (3, "Third."), (2, "Second."))),
            topic(0x101, "AdrianneSword", "Do you work the forge all day?", TOWN, info(0x201, ADRIANNE, (1, "Aye."))),
            topic(0x102, "AdrianneQuest", "Any work?", STORY, info(0x202, ADRIANNE, (1, "Go see Farengar."))),
            topic(0x103, "UlfberthOnly", "Who forges your arms?", TOWN, info(0x203, OTHER, (1, "I do."))),
            topic(0x104, "NoPrompt", "", TOWN, info(0x204, ADRIANNE, (1, "Hm."))),
            topic(0x105, "SubTopic", "Not top level", TOWN, info(0x205, ADRIANNE, (1, "Hidden."))),
            topic(0x106, "AdrianneGem", "Only smith here?", TOWN,
                  dict(info(0x206, ADRIANNE, (1, "Speaking of which ...")),
                       conditions=[cond(D.GET_IS_ID, ADRIANNE), cond(D.F["GetVMQuestVariable"], TOWN, 0.0)])),
        ])
        self.branches = [branch("B0", 0x100), branch("B1", 0x101), branch("B2", 0x102), branch("B3", 0x103),
                         branch("B4", 0x104), branch("B5", 0x105, flags=0), branch("B6", 0x106)]
        self.npc = {"form_id": ADRIANNE, "edid": "AdrianneAvenicci", "voice": 0x50, "factions": [], "female": True}
        self.world = D.World(quests={TOWN: 0x1, STORY: 0x1}, npcs={ADRIANNE: self.npc})
        self.files = {("femalecommander", 0x200, 1): "a", ("femalecommander", 0x200, 2): "b"}

    def run_for(self, only=None):
        return T.topics_for(self.npc, "FemaleCommander", self.branches, self.topics, {TOWN}, {0x201: [0x300]},
                            self.world, {}, {}, self.files, D, only)

    def test_plain_questions_only(self):
        out, notes = self.run_for()
        self.assertEqual([t["skyrim_topic"] for t in out], ["AdrianneWhiterun"])
        t = out[0]
        self.assertEqual(t["player_line"], "What can you tell me about Whiterun?")
        an = t["answers"][0]
        self.assertEqual(an["skyrim_info"], "00000200")
        self.assertEqual([ln["number"] for ln in an["lines"]], [1, 2, 3])            # Skyrim's number order
        self.assertEqual([ln["voiced"] for ln in an["lines"]], [True, True, False])
        joined = " ".join(notes)
        self.assertIn("AdrianneSword left out: its answer leads to further choices", joined)
        self.assertIn("AdrianneQuest left out: quest", joined)                       # a story quest
        self.assertIn("NoPrompt left out: no player line", joined)
        self.assertIn("AdrianneGem left out: its answer reads a quest script's variable", joined)   # Farengar's gem
        self.assertNotIn("UlfberthOnly", joined)                                     # someone else's line: silent
        self.assertNotIn("SubTopic", joined)                                         # not a top-level branch

    def test_only_named_topics(self):
        out, _ = self.run_for({"AdrianneSword"})
        self.assertEqual(out, [])


class FactionRankTests(unittest.TestCase):
    """2026-12-04 (owner: "start small talk"): GetInFaction at Skyrim's start, from Skyrim.esm's ranks (verified)."""
    JARL, STEWARD, MERCHANT = 0x50920, 0x50922, 0x900   # Skyrim.esm's two jobs; a synthetic merchant faction

    def in_faction(self, factions, faction):
        npc = {"form_id": 0x500, "edid": "X", "voice": None, "factions": factions, "female": False}
        got, _ = D.evaluate(cond(D.F["GetInFaction"], faction), npc, D.World(npcs={0x500: npc}))
        return got

    def test_civil_war_jobs_go_to_the_ruling_side(self):
        self.assertTrue(self.in_faction([(self.JARL, -1), (D.GOV_RULING, 0)], self.JARL))          # Balgruuf
        self.assertFalse(self.in_faction([(self.JARL, -1), (D.GOV_RULING, -1)], self.JARL))        # Vignar: "new Jarl"
        self.assertFalse(self.in_faction([(self.STEWARD, -1), (D.GOV_RULING, -1)], self.STEWARD))  # Brill
        self.assertFalse(self.in_faction([(D.GOV_EXILED, -1), (D.GOV_RULING, 0)], D.GOV_EXILED))   # Balgruuf's children
        self.assertTrue(self.in_faction([(self.JARL, 0)], self.JARL))                              # Skald

    def test_other_factions_count_at_any_rank(self):
        self.assertTrue(self.in_faction([(self.MERCHANT, -1)], self.MERCHANT))                     # Belethor trades
        self.assertFalse(self.in_faction([], self.MERCHANT))


class AroundTests(unittest.TestCase):
    def test_pluginspike_talk(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        i = cs.index('var talkPath = Environment.GetEnvironmentVariable("TALK");')
        body = cs[i:i + 6500]
        self.assertIn('"S2S_Talk_" + Path.GetFileNameWithoutExtension', body)        # one quest per plugin
        self.assertIn("(Scene.Flag)0x2814", body)
        self.assertIn("GetIsAliasRefConditionData", body)
        self.assertNotIn("VendorInfoScript", body)                                   # an answer, no barter
        # each line its own sound ID: the INFO's for the first, a FormID of ours for the rest
        self.assertIn('li++ == 0 ? ninfo.FormKey.ID & 0xFFFFFF : Id($"VOICE:talk:{npc}:{skyInfo}:{n}").ID & 0xFFFFFF', body)
        self.assertIn("CopyVoice(talkVoice, skyVt, skyInfo, n, vtEdid, soundId)", body)
        j = cs.index("bool CopyVoice(string? folder, string? skyVt, string? skyInfo, int number, string? vtEdid, uint soundId)")
        self.assertIn('$"{Convert.ToUInt32(skyInfo, 16):X8}_{number}.wem"', cs[j:j + 800])
        self.assertIn("CopyVoice(vendorVoice, skyVt, skyInfo, 1, vtEdid, soundId)", cs)   # vendors: the same copy

    def test_build_script(self):
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertIn("[string[]]$TalkNpc = @()", ps)
        # 2026-12-04 (owner: "start small talk"): every NPC of the build by default, -NoTalk for none
        self.assertIn("if ($TalkNpc.Count -eq 0 -and -not $NoTalk -and -not $NoActors) { $TalkNpc = $Actors }", ps)
        self.assertIn("Run python -I scripts\\npc\\small_talk.py @ta", ps)
        self.assertIn("$env:TALK = $talkJson", ps)
        self.assertIn("Env:TALK, Env:TALK_VOICE", ps)


if __name__ == "__main__":
    unittest.main()
