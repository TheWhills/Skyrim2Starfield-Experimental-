"""dotnet/PluginSpike VENDORS (2026-12-04, owner: "Test one vendor first"; docs/npc/vendors.md): a vendor gets the
pieces Starfield's own vendors have. Source checks, as the other PluginSpike tests (no compiler in the test run), plus
the test config tools/owner/vendor_test_lucan.json and the build script's switch."""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class VendorsCsTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            self.cs = fh.read()
        i = self.cs.index("if (vendorsRoot is JsonElement vr1)")
        self.block = self.cs[i:self.cs.index("// owner factions' members", i)]

    def test_chest_becomes_persistent_container(self):
        i = self.cs.index("else if (vendorChests.TryGetValue(src, out var vch))")
        self.assertIn("VendorContainer(vch)", self.cs[i:i + 600])
        self.assertIn("else if (vendorChestRefs.ContainsKey(src)) { obj.MajorRecordFlagsRaw |= 0x400; cell.Persistent.Add(obj); }", self.cs)
        j = self.cs.index("FormKey VendorContainer(JsonElement v)")
        self.assertIn("TryResolve<IContainerGetter>", self.cs[j:j + 800])

    def test_faction_is_vendor_with_the_chest(self):
        b = self.block
        self.assertIn("FactionFor(v.GetProperty(\"faction\")", b)        # S2S_<Skyrim faction>: the NPC joins it
        self.assertIn("Faction.FactionFlag.Vendor", b)
        self.assertIn("MerchantContainer.SetTo(chestRef)", b)
        self.assertIn("BuySellEverythingNotInList = true", b)
        # the faction exists before the members are added (the join loop below only joins factions of ours)
        self.assertLess(self.cs.index("if (vendorsRoot is JsonElement vr1)"), self.cs.index("if (actorsRoot is JsonElement actorsForFactions"))

    def test_scene_as_starfields_vendor_scenes(self):
        b = self.block
        self.assertIn("(Scene.Flag)0x2814", b)                           # AkilaCity_Aggie_TL01_Vendor's flags
        self.assertIn("AliasID = -2", b)                                  # the player's line first
        self.assertIn("GetIsAliasRefConditionData", b)
        self.assertIn('Name = "VendorInfoScript"', b)                     # the vanilla script opens the barter menu
        self.assertIn("DialogTopic.SubtypeEnum.CustomScene", b)
        self.assertIn("(Quest.Flag)0x10011", b)                           # start game enabled, as the dialogue quests

    def test_answers_carry_the_skyrim_voice(self):
        """2026-12-04 (owner: "he doesn't actually say 'take a look'"): an answer with skyrim_info gets its converted
        audio under sound/voice/<our plugin>/<the NPC's voice type>, its id in the response (TRDA)."""
        b = self.block
        self.assertIn('Environment.GetEnvironmentVariable("VENDOR_VOICE")', b)
        self.assertIn('Path.Combine(outDir, "sound", "voice"', b)
        self.assertIn("resp.WEMFile = soundId", b)
        self.assertIn("ninfo.FormKey.ID & 0xFFFFFF", b)                   # as npc_voice.py names the greetings' files
        self.assertIn("Flags = 0x22", b)                                  # the last answer: Random End, as vanilla


class VendorConfigTest(unittest.TestCase):
    def test_lucan_config(self):
        with open(os.path.join(ROOT, "tools", "owner", "vendor_test_lucan.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        (v,) = cfg["vendors"]
        self.assertEqual(v["npc"], "LucanValerius")
        self.assertEqual(v["faction"], "ServicesRiverwoodRiverwoodTrader")     # Skyrim.esm 0005A665, VENC 00078C0B
        self.assertEqual(v["chest"], "078C0B:Skyrim.esm")
        for k in ("hours", "container_template", "player_line", "response_lines"):
            self.assertIn(k, v)
        self.assertTrue(v["response_lines"])
        self.assertEqual(v["skyrim_voice_type"], "MaleSlyCynical")
        # his OfferServicesTopic answers (Skyrim.esm): the shared merchant line and the general-goods ones
        self.assertEqual({x["skyrim_info"] for x in v["response_lines"]}, {"0007F6BC", "000806A4", "000A963D", "000A963E"})

    def test_build_script_switch(self):
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8-sig") as fh:
            ps = fh.read()
        self.assertIn("[string]$Vendors", ps.split("param(")[1])
        self.assertIn("$env:VENDORS", ps)
        self.assertIn("Env:VENDORS", ps)                                 # cleared after the build
        self.assertIn("$env:VENDOR_VOICE", ps)
        self.assertIn("Env:VENDOR_VOICE", ps)


if __name__ == "__main__":
    unittest.main()
