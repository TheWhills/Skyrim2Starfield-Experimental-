"""refresh_town_voices.py on synthetic data: each voiced answer's file goes under its speaker's current voice type
(2026-12-08, owner: the other cities' shopkeepers spoke no trade lines - their answers were packed under the voice
type the NPCs had when the cities were built); and the install manifest follows a rewritten file."""
import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))

from fo4sf import sfplugin  # noqa: E402
import refresh_town_npcs as R  # noqa: E402
import refresh_town_voices as V  # noqa: E402

INFO = {"hedr_version": 0.96, "form_version": 555}


def hdr(t):
    return struct.pack("<4sIII", t, 0, 0, 0) + bytes(8)


class SpeakerTests(unittest.TestCase):
    def test_speaker_of(self):
        names = ["Bersi", "BersiHoneyHand", "Elda", "Talen"]
        self.assertEqual(V.speaker_of("S2S_Vendor_Bersi_Trade", names), "Bersi")
        self.assertEqual(V.speaker_of("S2S_Vendor_BersiHoneyHand_Player", names), "BersiHoneyHand")
        self.assertEqual(V.speaker_of("S2S_Talk_Elda_DialogueWindhelmEldaTopic", names), "Elda")
        self.assertEqual(V.speaker_of("S2S_Vendor_TalenJei_Trade", names), "")       # not Talen
        self.assertEqual(V.speaker_of("DialogueGeneric", names), "")

    def test_plan_moves_only_wrong_folders(self):
        names = ["sound/voice/skyrimriften.esm/genericmaleeventoned/000052ef.wem",
                 "sound/voice/skyrimriften.esm/genericmaleeventoned/000052ef.ffxanim",
                 "sound/voice/skyrimriften.esm/s2s_femalenord_drifa/000052f9.wem",
                 "sound/voice/skyrimriften.esm/genericmaleeventoned/00005400.wem"]   # no known speaker: stays
        said = {0x52EF: "Bersi", 0x52F9: "Drifa"}
        folder_of = {"Bersi": "s2s_femaleeventoned_bersi", "Drifa": "s2s_femalenord_drifa"}
        self.assertEqual(V.plan(names, said, folder_of, "SkyrimRiften.esm"), [
            (names[0], "sound/voice/skyrimriften.esm/s2s_femaleeventoned_bersi/000052ef.wem"),
            (names[1], "sound/voice/skyrimriften.esm/s2s_femaleeventoned_bersi/000052ef.ffxanim")])


class ReadTownTests(unittest.TestCase):
    def test_read_town(self):
        # a town (masters Starfield.esm, S2SFaceTest.esm) with Bersi's trade topic and her face NPC's override
        town_fid = lambda n: (2 << 24) | n                                          # noqa: E731
        dial = (b"DIAL", hdr(b"DIAL"), [(b"EDID", sfplugin.zs("S2S_Vendor_Bersi_Trade"))], town_fid(0x52EE))
        infos = [(b"INFO", hdr(b"INFO"), [(b"TRDA", struct.pack("<II", 0xC8670, n) + bytes(4))], town_fid(n))
                 for n in (0x52EF, 0x52F0)]
        player = (b"DIAL", hdr(b"DIAL"), [(b"EDID", sfplugin.zs("S2S_Vendor_Bersi_Player"))], town_fid(0x52EC))
        pinfo = [(b"INFO", hdr(b"INFO"), [(b"TRDA", bytes(12))], town_fid(0x52ED))]   # the player's line: no audio
        bersi = (b"NPC_", hdr(b"NPC_"), [(b"EDID", sfplugin.zs("S2SFace_Bersi")),
                                         (b"VTCK", struct.pack("<I", (1 << 24) | 0x9A0))], (1 << 24) | 0x900)
        data = sfplugin.build([bersi, dial, player], INFO, masters=("Starfield.esm", "S2SFaceTest.esm"),
                              children={dial[3]: (7, infos), player[3]: (7, pinfo)})
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "SkyrimRiften.esm")
            with open(p, "wb") as fh:
                fh.write(data)
            said, voice = V.read_town(p)
        self.assertEqual(said, {0x52EF: "Bersi", 0x52F0: "Bersi"})
        self.assertEqual(voice, {"Bersi": (1 << 24) | 0x9A0})


class RestampTests(unittest.TestCase):
    def test_manifest_follows_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "SkyrimRiften - Voices_en.ba2")
            with open(p, "wb") as fh:
                fh.write(b"BTDX new")
            man = os.path.join(d, "SkyrimRiften.deploy.json")
            with open(man, "w", encoding="utf-8") as fh:
                json.dump({"files": ["SkyrimRiften - Voices_en.ba2"], "artifacts": {
                    "SkyrimRiften - Voices_en.ba2": {"size": 3, "sha256": "old"}}}, fh)
            self.assertTrue(R.restamp(p))
            with open(man, encoding="utf-8") as fh:
                got = json.load(fh)["artifacts"]["SkyrimRiften - Voices_en.ba2"]
            self.assertEqual(got, {"size": 8, "sha256": hashlib.sha256(b"BTDX new").hexdigest()})
            self.assertFalse(R.restamp(p))                                      # already right
            self.assertFalse(R.restamp(os.path.join(d, "Other.esm")))           # no manifest of its own


if __name__ == "__main__":
    unittest.main()
