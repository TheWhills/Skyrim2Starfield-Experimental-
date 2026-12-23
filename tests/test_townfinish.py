import os
import struct
import sys
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "interior"))
import finish_town  # noqa: E402
from fo4sf import esm_patch, fo4land, townfinish  # noqa: E402


def sub(sig, d):
    return sig + struct.pack("<H", len(d)) + d


def rec(typ, fid, flags=0, body=b""):
    return struct.pack("<4sIIIIHH", typ, len(body), flags, fid, 0, 581, 0) + body


def grp(label, kind, body):
    label = label if isinstance(label, bytes) else struct.pack("<I", label)
    return struct.pack("<4sI4siII", b"GRUP", 24 + len(body), label, kind, 0, 0) + body


def npc(fid, edid, flags):
    return rec(b"NPC_", fid, 0, sub(b"EDID", edid + b"\0") + sub(b"ACBS", struct.pack("<I", flags) + bytes(16)))


def plugin(count, *groups):
    hedr = sub(b"HEDR", struct.pack("<fII", 0.96, count, 0x900)) + sub(b"MAST", b"Starfield.esm\0")
    return rec(b"TES4", 0, 1, hedr) + b"".join(groups)


def cell(fid, *children):
    return rec(b"CELL", fid) + grp(fid, 6, b"".join(children))


def interiors(*cells):
    return grp(b"CELL", 0, grp(0, 2, grp(0, 3, b"".join(cells))))


def places(data):
    """{FormID: (group type, flags)} of every placed reference; every group's size is checked on the way."""
    out = {}

    def walk(a, b, kind):
        at = a
        for it in fo4land.iter_items(data, a, b):
            if it[0] == "GRUP":
                assert it[2] <= b
                walk(it[1] + 24, it[2], it[4])
                at = it[2]
            else:
                at = it[1] + 24 + struct.unpack_from("<I", data, it[1] + 4)[0]
                if it[0] in (b"REFR", b"ACHR"):
                    out[it[3]] = (kind, it[2])
        assert at == b
    walk(esm_patch.len_tes4(data), len(data), None)
    return out


A, B, C, D, E = (0x1000801 + i for i in range(5))


class KeepLoadedTests(unittest.TestCase):
    def test_a_wanted_reference_moves_and_nothing_else_changes(self):
        body = sub(b"NAME", b"\1\0\0\0")
        data = plugin(9, interiors(cell(0x1000900, grp(0x1000900, 8, rec(b"REFR", A, 0x400)),
                                        grp(0x1000900, 9, rec(b"REFR", B, 0x800, body) + rec(b"REFR", C)))))
        new, moved, outdoors = townfinish.keep_loaded(data, {B})
        self.assertEqual((moved, outdoors), (1, set()))
        self.assertEqual(places(new), {A: (8, 0x400), B: (8, 0xC00), C: (9, 0)})
        self.assertEqual((len(new), new.count(body)), (len(data), 1))
        self.assertEqual(esm_patch.header(new), esm_patch.header(data))
        self.assertEqual(townfinish.keep_loaded(new, {B})[:2], (new, 0))

    def test_a_group_that_comes_or_goes_is_counted(self):
        both = plugin(6, interiors(cell(0x1000900, grp(0x1000900, 9, rec(b"REFR", B) + rec(b"REFR", C)))))
        new = townfinish.keep_loaded(both, {B})[0]
        self.assertEqual(places(new), {B: (8, 0x400), C: (9, 0)})
        self.assertEqual(esm_patch.header(new)[0], 7)
        last = townfinish.keep_loaded(new, {C})[0]
        self.assertEqual(places(last), {B: (8, 0x400), C: (8, 0x400)})
        self.assertEqual(esm_patch.header(last)[0], 6)

    def test_outdoors_is_left_alone_and_said(self):
        data = plugin(6, grp(b"WRLD", 0, rec(b"WRLD", 0x1000700) + grp(0x1000700, 1, cell(
            0x1000900, grp(0x1000900, 9, rec(b"REFR", D))))))
        self.assertEqual(townfinish.keep_loaded(data, {D, E}), (data, 0, {D}))


class MarksTests(unittest.TestCase):
    def test_the_three_marks_are_skyrims_and_the_rest_stays(self):
        data = plugin(4, grp(b"NPC_", 0, npc(0x1000801, b"S2SFace_Aela", 0x5) + npc(0x1000802, b"S2SFace_Sven", 0x40000022)
                             + npc(0x1000803, b"S2S_Guard", 0x0)))
        new, n = townfinish.set_marks(data, {"aela": 0x102000B1 | 0x2, "sven": 0xB0, "s2s_guard": 0x20})
        flags = [struct.unpack_from("<I", new, i + 6)[0] for i in range(len(new)) if new[i:i + 4] == b"ACBS"]
        self.assertEqual((n, flags), (2, [0x23, 0x40000020, 0]))
        self.assertEqual(len(new), len(data))

    def test_a_compressed_person_is_written_plain(self):
        plain = npc(0x1000801, b"S2SFace_Aela", 0x5)
        packed = struct.pack("<I", len(plain) - 24) + zlib.compress(plain[24:])
        other = rec(b"NPC_", 0x1000802, 0x40000, struct.pack("<I", 10) + zlib.compress(sub(b"EDID", b"abc\0")))
        data = plugin(4, grp(b"NPC_", 0, rec(b"NPC_", 0x1000801, 0x40000, packed) + other))
        new, n = townfinish.set_marks(data, {"aela": 0x22})
        self.assertEqual((n, new), (1, plugin(4, grp(b"NPC_", 0, npc(0x1000801, b"S2SFace_Aela", 0x23) + other))))

    def test_skyrims_side_and_the_whole_step(self):
        sky = plugin(9, grp(b"NPC_", 0, npc(0x7, b"Aela", 0x22)), interiors(
            cell(0x10, grp(0x10, 8, rec(b"REFR", 0x11, 0x400)), grp(0x10, 9, rec(b"REFR", 0x12)))))
        held, marks = townfinish.skyrim(sky)
        self.assertEqual((held, marks), ({0x11}, {"aela": 0x22}))
        town = plugin(9, grp(b"NPC_", 0, npc(0x1000801, b"S2SFace_Aela", 1)), interiors(
            cell(0x1000900, grp(0x1000900, 9, rec(b"REFR", B) + rec(b"REFR", C)))))
        names = {"000011:Skyrim.esm": "%06X:Town.esm" % (B & 0xFFFFFF), "000012:Skyrim.esm": "%06X:Town.esm" % (C & 0xFFFFFF)}
        new, line = finish_town.finish(town, "Town.esm", held, marks, names)
        self.assertEqual(places(new), {B: (8, 0x400), C: (9, 0)})
        self.assertEqual(line, "Town.esm: 1 references kept loaded, 1 people marked")
        self.assertEqual(finish_town.finish(new, "Town.esm", held, marks, names)[0], new)


class RolesTests(unittest.TestCase):
    """Two copies of people of the master, one of the town's own people."""
    COPY = rec(b"NPC_", 0x801, 0, sub(b"EDID", b"S2SFace_Aela\0") + sub(b"SNAM", b"\x50\x08\0\1\0") + sub(b"SNAM", b"\x51\x08\0\1\xff")
               + sub(b"PKID", b"\x60\x08\0\1") + sub(b"PKID", b"\x61\x08\0\1"))

    def town(self, flags=0x400, quests=(), own=b""):
        who = rec(b"ACHR", A, flags, sub(b"NAME", struct.pack("<I", 0x801))) + rec(b"ACHR", B, 0x400, sub(b"NAME", struct.pack("<I", 0x1000803)))
        return plugin(20, grp(b"NPC_", 0, self.COPY + own), interiors(cell(0x1000900, grp(0x1000900, 8, who))), *quests)

    def quest(self, data):
        for top in fo4land.iter_items(data, esm_patch.len_tes4(data), len(data)):
            if top[3] == b"QUST":
                for _t, off, _f, fid in fo4land.iter_items(data, top[1] + 24, top[2]):
                    if fid == 0x1FFFF00:
                        return [(s, bytes(d)) for s, d in fo4land.iter_subrecords(fo4land.record_data(data, off))]
        return None

    def test_a_copy_becomes_a_role_with_its_packages_and_factions(self):
        new, n, left = townfinish.give_roles(self.town(), "Town.esm")
        self.assertEqual((n, left, new.count(b"NPC_")), (1, [], 0))
        subs = self.quest(new)
        self.assertEqual(subs[0], (b"EDID", b"S2S_Schedules_Town\0"))
        self.assertEqual(struct.unpack_from("<I", dict(subs)[b"DNAM"])[0] & 1, 1)               # starts with the game
        self.assertEqual([struct.unpack("<I", d)[0] for s, d in subs if s in (b"ALFR", b"ALFC", b"ALPC")],
                         [A, 0x1000850, 0x1000860, 0x1000861])                                  # rank -1 is no member
        self.assertEqual(places(new), {A: (8, 0x400), B: (8, 0x400)})
        self.assertEqual(esm_patch.header(new)[0], 20 - 2 + 2)                                  # NPC_ and its group; QUST and its
        self.assertEqual(townfinish.give_roles(new, "Town.esm"), (new, 0, []))

    def test_the_towns_own_people_and_quests_stay(self):
        own, vendors = npc(0x1000803, b"S2S_Own", 1), rec(b"QUST", 0x1000700)
        new, n, _left = townfinish.give_roles(self.town(quests=(grp(b"QUST", 0, vendors),), own=own), "Town.esm")
        self.assertEqual((n, new.count(own), new.count(vendors), new.count(b"QUST")), (1, 1, 1, 3))
        self.assertEqual(esm_patch.header(new)[0], 20)

    def test_who_is_not_always_loaded_is_said(self):
        self.assertEqual(townfinish.give_roles(self.town(flags=0), "Town.esm")[1:], (0, ["S2SFace_Aela"]))


if __name__ == "__main__":
    unittest.main()
