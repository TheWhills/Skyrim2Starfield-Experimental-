"""scripts/npc/vendors.py (2026-12-04, owner: "all vendors in riverwood and whiterun ... open and close hours") on
synthetic Skyrim records, and the pieces around it (skyrim_voice --info NPC:HEX, vendor_stock.vendor_chests,
PluginSpike's shops / outdoor chests / hours)."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "interior"))

import vendors as V  # noqa: E402
from fo4sf import skyrimdialog as D  # noqa: E402

QUEST, MERCHANT, INNKEEPER, SHOP, SHOP2, CLOSED, FOLLOW = 0x13EB3, 0x51596, 0x5091B, 0x100, 0x101, 0x102, 0x103
VOICES, VT_A, VT_B = 0x3B4A5, 0x200, 0x201


def cond(function, param1=0, value=1.0, run_on=0, or_=False):
    return {"function": function, "name": str(function), "param1": param1, "param2": 0, "op": 0, "value": value,
            "run_on": run_on, "reference": 0, "or": or_, "use_global": False}


def info(fid, text, *conds):
    return {"form_id": fid, "conditions": list(conds), "responses": [{"number": 1, "text": text, "text_id": None}]}


def faction(edid, flags, hours=None, chest=None):
    subs = [(b"EDID", edid.encode() + b"\0"), (b"DATA", struct.pack("<I", flags))]
    if hours is not None:
        subs.append((b"VENV", struct.pack("<HHIBBBB", hours[0], hours[1], 0, 0, 0, 0, 0)))
    if chest is not None:
        subs.append((b"VENC", struct.pack("<I", chest)))
    return V.parse_faction(subs)


def npc(fid, edid, voice, factions):
    return {"form_id": fid, "edid": edid, "voice": voice, "factions": factions, "female": False}


TOPIC = {"edid": "OfferServicesTopic", "quest": QUEST, "infos": [
    info(0x7F6BC, "Take a look.", cond(71, MERCHANT), cond(V.GET_OFFERS_SERVICES_NOW)),
    info(0x806A2, "Drink for the thirsty.", cond(71, MERCHANT), cond(71, INNKEEPER), cond(V.GET_OFFERS_SERVICES_NOW)),
    info(0x99999, "Only for B.", cond(72, 0x999)),                          # someone else's line (GetIsID)
]}


def world(npcs):
    return D.World(quests={QUEST: 0x1}, npcs={n["form_id"]: n for n in npcs}, lists={VOICES: [VT_A]},
                   quest_conditions={QUEST: [cond(700, value=0.0), cond(426, VOICES)]})


class FactionTests(unittest.TestCase):
    def test_parse_and_shops(self):
        facts = {SHOP: faction("ServicesShop", 0x4000 | 0x8000, (7, 20), 0x78C0B),
                 CLOSED: faction("BanneredMareFaction", 0x4000, (0, 0), 0x9CAF9),       # 0-0: no shop
                 FOLLOW: faction("CurrentFollowerFaction", 0x4000, (0, 24)),           # no chest
                 SHOP2: faction("Household", 0x0, (8, 20), 0x5)}                       # no vendor flag
        self.assertEqual((facts[SHOP]["hours"], facts[SHOP]["chest"]), ((7, 20), 0x78C0B))
        n = npc(1, "Lucan", VT_A, [(SHOP, 0), (CLOSED, 0), (FOLLOW, 0), (SHOP2, 0)])
        self.assertEqual([f for f, _ in V.vendor_factions(n, facts)], [SHOP])
        self.assertEqual(V.vendor_factions(npc(2, "Out", VT_A, [(SHOP, -1)]), facts), [])     # rank -1: not a member

    def test_open_hours(self):
        self.assertEqual(V.open_hours([(7, 20)]), [7, 20])
        self.assertEqual(V.open_hours([(8, 20), (6, 20)]), [6, 20])                  # Adrianne: shop + forge
        self.assertEqual(V.open_hours([(8, 12), (14, 20)]), [8, 12])                 # apart: the first
        self.assertEqual(V.open_hours([(22, 4), (8, 20)]), [22, 4])                  # past midnight kept


class AnswerTests(unittest.TestCase):
    def test_lines_by_job_voice_and_files(self):
        lucan = npc(1, "Lucan", VT_A, [(MERCHANT, 0), (SHOP, 0)])
        orgnar = npc(2, "Orgnar", VT_A, [(MERCHANT, 0), (INNKEEPER, 0), (SHOP, 0)])
        w = world([lucan, orgnar])
        files = {("vta", 0x7F6BC, 1): "x.fuz"}
        rows = V.answer_lines(lucan, "VTA", TOPIC, w, {}, files, D)
        # GetOffersServicesNow (255) and DialogueGeneric's function 700 left out; the hours are the scene's
        self.assertEqual([r["skyrim_info"] for r in rows], ["0007F6BC"])
        rows = V.answer_lines(orgnar, "VTA", TOPIC, w, {}, {}, D)                    # no file: every passing line
        self.assertEqual([r["skyrim_info"] for r in rows], ["0007F6BC", "000806A2"])
        rows = V.answer_lines(orgnar, "VTA", TOPIC, w, {}, files, D)                 # with files: the voiced ones
        self.assertEqual([r["skyrim_info"] for r in rows], ["0007F6BC"])

    def test_quest_voice_types_still_count(self):
        odd = npc(3, "Odd", VT_B, [(MERCHANT, 0)])                                    # not a default NPC voice
        self.assertEqual(V.answer_lines(odd, "VTB", TOPIC, world([odd]), {}, {}, D), [])

    def test_build(self):
        facts = {SHOP: faction("ServicesShop", 0x4000, (7, 20), 0x78C0B),
                 SHOP2: faction("ServicesForge", 0x4000, (6, 20), 0x78C0B)}
        lucan = npc(1, "Lucan", VT_A, [(MERCHANT, 0), (SHOP, 0), (SHOP2, 0)])
        ysolda = npc(4, "Ysolda", VT_A, [(SHOP, 0)])                                   # no job faction
        both = [lucan, ysolda]
        out, notes = V.build(["Lucan", "Ysolda", "Nobody"], {n["form_id"]: n for n in both}, facts,
                             {0x78C0B: "MerchantChest"}, TOPIC, world(both), {}, {}, {VT_A: "VTA"}, D)
        self.assertEqual(len(out), 1)
        v = out[0]
        self.assertEqual((v["npc"], v["hours"], v["skyrim_voice_type"]), ("Lucan", [6, 20], "VTA"))
        self.assertEqual(v["factions"][0], {"faction": "ServicesShop", "chest": "078C0B:Skyrim.esm",
                                            "chest_edid": "MerchantChest", "hours": [7, 20]})
        self.assertEqual(v["player_line"], "What have you got for trade?")
        self.assertTrue(any("Ysolda" in n and "no trade answer" in n for n in notes))
        self.assertTrue(any("Nobody" in n for n in notes))


class AroundTests(unittest.TestCase):
    def test_voice_info_per_npc(self):
        import skyrim_voice as SV
        self.assertIsNone(SV.info_filter([], "Lucan"))
        self.assertEqual(SV.info_filter(["7F6BC", "Lucan:806A4", "Hulda:806A2"], "lucan"), {0x7F6BC, 0x806A4})
        self.assertEqual(SV.info_filter(["Hulda:806A2"], "Lucan"), set())

    def test_stock_chests_both_formats(self):
        import vendor_stock as VS
        vs = [{"chest": "A"}, {"factions": [{"chest": "B"}, {"chest": "B"}]}, {"factions": [{"chest": "A"}]}]
        self.assertEqual(VS.vendor_chests(vs), ["A", "B"])

    def test_pluginspike_shops_chests_hours(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('v.TryGetProperty("factions", out var fl)', cs)                  # vendors.py's shops
        self.assertIn("vendorChests.TryAdd(shop.chest, v.Clone());", cs)               # one container per chest
        self.assertIn('Id("CONT:vendor:" + chest)', cs)
        i = cs.index("if (!vendorChestRefs.TryGetValue(shop.chest, out var chestRef))")
        body = cs[i:i + 1500]
        self.assertIn("placedActorAt[npc]", body)                                     # outdoor chests: with the vendor
        self.assertIn("|= 0x400", body)
        self.assertIn("acell.Persistent.Add(oref);", body)
        self.assertIn("sc.Conditions.AddRange(OpenHours(hrs[0].GetInt32(), hrs[1].GetInt32()));", cs)
        j = cs.index("static List<Condition> OpenHours(int start, int end)")
        oh = cs[j:j + 1200]
        self.assertIn("GetCurrentTimeConditionData", oh)
        self.assertIn("if (start == 0 && end >= 24) return cs;", oh)
        self.assertIn("Condition.Flag.OR", oh)                                        # past midnight

    def test_build_script_makes_the_vendors(self):
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertIn("[switch]$NoVendors", ps)
        self.assertIn("Run python -I scripts\\npc\\vendors.py @va", ps)
        self.assertLess(ps.index("scripts\\npc\\vendors.py @va"), ps.index("--stock-from"))   # before the batch


if __name__ == "__main__":
    unittest.main()
