"""fo4sf.skyrim_breath: a race's breath from synthetic Skyrim records, and the program lines S2SBehavior reads."""
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from fo4sf import skyrim_breath as B  # noqa: E402


def sub(k, v):
    return (k, v)


def edid(s):
    return sub(b"EDID", s.encode() + b"\0")


def u32(v):
    return struct.pack("<I", v)


RACE, NPC1, NPC2, SHOU, SPEL, MGEF, PROJ, SHOU2, SPEL2 = 0x10, 0x20, 0x21, 0x30, 0x40, 0x50, 0x60, 0x31, 0x41


def spit(cast_type, duration):
    # cost, flags, type (voice 11), charge time, cast type, delivery, cast duration, range, perk
    return struct.pack("<IIIfIIffI", 5, 1, 11, 0.0, cast_type, 2, duration, 0.0, 0)


RECORDS = [
    (b"RACE", None, [edid("DragonRace")], RACE),
    (b"NPC_", None, [edid("Dragon1"), sub(b"RNAM", u32(RACE)), sub(b"SPLO", u32(SHOU)), sub(b"SPLO", u32(SHOU2))], NPC1),
    (b"NPC_", None, [edid("Dragon2"), sub(b"RNAM", u32(RACE)), sub(b"SPLO", u32(SHOU))], NPC2),
    # the common shout: a concentration breath with a flame projectile (range 2000 units = 28.57 m)
    (b"SHOU", None, [edid("FireBreathShout"), sub(b"SNAM", struct.pack("<IIf", 1, SPEL, 5.0))], SHOU),
    (b"SPEL", None, [edid("VoiceFire"), sub(b"SPIT", spit(2, 2.4)), sub(b"EFID", u32(MGEF))], SPEL),
    (b"MGEF", None, [edid("FireEffect"), sub(b"DATA", u32(0) * 4 + u32(PROJ) + u32(0) * 3)], MGEF),
    (b"PROJ", None, [edid("FireProj"), sub(b"DATA", struct.pack("<IIff", 0, 0, 1000.0, 2000.0))], PROJ),
    # a rarer fire-and-forget shout: not a breath
    (b"SHOU", None, [edid("Fireball"), sub(b"SNAM", struct.pack("<IIf", 1, SPEL2, 3.0))], SHOU2),
    (b"SPEL", None, [edid("VoiceBall"), sub(b"SPIT", spit(1, 0.0))], SPEL2),
]


class SkyrimBreath(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        open(os.path.join(self.dir, "Skyrim.esm"), "wb").close()

    def read(self, race="DragonRace", records=RECORDS):
        with mock.patch.object(B.sfplugin, "records", lambda _p, _t: iter(records)):
            return B.read(self.dir, race)

    def test_reads_the_races_concentration_shout(self):
        b = self.read()
        self.assertEqual(b, {"shout": "FireBreathShout", "spell": "VoiceFire", "stream": 2.4, "range": 28.57,
                             "recovery": 5.0})

    def test_no_breath(self):
        self.assertIsNone(self.read("WolfRace"))
        no_proj = [r for r in RECORDS if r[0] != b"PROJ"]
        self.assertIsNone(self.read(records=no_proj))
        self.assertIsNone(B.read(os.path.join(self.dir, "missing"), "DragonRace"))

    def test_lines(self):
        b = self.read()
        text = B.lines(b, "000297F6", "000297F4", 0.3, ["shoutStart", "shoutRelease", "shoutStop", "Other"])
        lines = text.splitlines()
        self.assertEqual(lines[0], "breath events shoutStart shoutRelease shoutStop")
        self.assertIn("breath flame Voice_SpellFire_Event", lines)
        self.assertIn("breath stream 2.4", lines)
        self.assertIn("breath range 28.57", lines)
        self.assertIn("breath hover_delay 3.1", lines)
        self.assertEqual(lines[-1], "breath weapon 000297F6 000297F4 0.3")
        # a graph without the shout events can't play it: nothing written
        self.assertEqual(B.lines(b, "000297F6", "000297F4", 0.3, ["Other"]), "")
        # ints (the profile reader's form ids) as 8-digit hex
        self.assertTrue(B.lines(b, 0x297F6, 0x297F4, 0.3, ["shoutStart", "shoutRelease"]).endswith(
            "breath weapon 000297F6 000297F4 0.3\n"))
        self.assertEqual(B.lines(None, "", "", 0.3, ["shoutStart", "shoutRelease"]), "")

    def test_into_program_before_end(self):
        prog = "S2SBehavior 1\nrace R\nmodifier M\nassign a #1\nend\n"
        out = B.into_program(prog, "breath stream 2.4\n")
        self.assertTrue(out.endswith("assign a #1\nbreath stream 2.4\nend\n"))
        self.assertEqual(B.into_program(prog, ""), prog)
        self.assertEqual(B.into_program("S2SBehavior 1\n", "breath x 1\n"), "S2SBehavior 1\nbreath x 1\n")


if __name__ == "__main__":
    unittest.main()
