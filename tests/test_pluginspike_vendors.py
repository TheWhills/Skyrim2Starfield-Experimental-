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
        self.assertIn("VendorContainer(src, vch)", self.cs[i:i + 600])
        self.assertIn("else if (vendorChestRefs.ContainsKey(src)) { obj.MajorRecordFlagsRaw |= 0x400; cell.Persistent.Add(obj); }", self.cs)
        j = self.cs.index("FormKey VendorContainer(string chest, JsonElement v)")
        self.assertIn("TryResolve<IContainerGetter>", self.cs[j:j + 800])

    def test_faction_is_vendor_with_the_chest(self):
        b = self.block
        self.assertIn("FactionFor(shop.faction)", b)        # S2S_<Skyrim faction>: the NPC joins it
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
        self.assertIn("CopyVoice(vendorVoice, skyVt, skyInfo, 1, vtEdid, soundId)", b)   # 2026-12-04: shared with small talk
        self.assertIn('Path.Combine(outDir, "sound", "voice"', self.cs)
        self.assertIn("resp.WEMFile = soundId", b)
        self.assertIn("ninfo.FormKey.ID & 0xFFFFFF", b)                   # as npc_voice.py names the greetings' files
        self.assertIn("Flags = 0x22", b)                                  # the last answer: Random End, as vanilla


class VendorStockCsTest(unittest.TestCase):
    """2026-12-04 (owner: "Yes, stock next"): items.json "stock" -> Starfield leveled lists in the vendor's container."""

    def setUp(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            self.cs = fh.read()

    def test_lists_rebuilt(self):
        i = self.cs.index("FormKey? StockList(string key, JsonElement lj)")
        body = self.cs[i:i + 1800]
        self.assertIn('Id("LVLI:" + key)', body)
        self.assertIn('& 0x7', body)                                      # Skyrim's 0x8 (special loot) dropped
        self.assertIn('if (entries.Count == 0) return null;', body)       # an emptied list is left out
        self.assertIn('stockLists[key] = null;', body)                    # a list inside itself does not loop

    def test_gold_is_credits_and_items_are_ours(self):
        i = self.cs.index("FormKey? StockRef(string key)")
        body = self.cs[i:i + 1200]
        self.assertIn('StartsWith("Gold0"', body)
        self.assertIn("new FormKey(sfEsm, 0x00000F)", self.cs)            # Starfield's Credits
        self.assertIn("ItemBase(key)", body)

    def test_container_takes_the_chest(self):
        self.assertIn('StockContainer(c, chest);', self.cs)
        i = self.cs.index("void StockContainer(Container c, string chestKey)")
        self.assertIn("c.Items = new ExtendedList<ContainerEntry>();", self.cs[i:i + 800])

    def test_items_take_skyrims_price_and_weight(self):
        # 2026-12-04 (owner: "Yes, Skyrim prices"): placed and stock items alike, Skyrim's gold 1:1 as credits
        i = self.cs.index("(FormKey key, P3Float offset)? ItemBase(string key)")
        body = self.cs[i:i + 4000]
        self.assertIn('b.TryGetProperty("skyrim_value"', body)
        self.assertIn('b.TryGetProperty("skyrim_weight"', body)
        self.assertIn("misc.Value = Math.Max(0, mv);", body)
        self.assertIn("misc.Weight = mw;", body)
        self.assertIn("ing.Value = (uint)Math.Max(0, iv);", body)
        self.assertIn("ing.Weight = iw;", body)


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
        self.assertIn('if ($Vendors -and $Items) { $args1 += @("--stock-from"', ps)


if __name__ == "__main__":
    unittest.main()
