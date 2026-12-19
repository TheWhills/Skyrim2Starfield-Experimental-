"""fo4sf.flight_idles on synthetic Skyrim IDLE records shaped like Skyrim.esm's dragon trees (FlyStartRootDragon,
HoverStartRootDragon, HoverStopRootDragon, FlyStopRootDragon under the four flight actions; read 2026-12-15)."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import flight_idles as I  # noqa: E402

GRAPH = b"Actors\\Dragon\\Behaviors\\DragonBehavior.hkx\0"


def ctda(function, value, op=0):
    """A 32-byte condition: operator in the top 3 bits of byte 0, value at 4, function index at 8."""
    return bytes([op << 5, 0, 0, 0]) + struct.pack("<fHH", value, function, 0) + bytes(20)


def idle(fid, edid, parent, prev=0, event="", conds=(), graph=GRAPH):
    subs = [(b"EDID", edid.encode() + b"\0")] + [(b"CTDA", c) for c in conds]
    subs += [(b"DNAM", graph)] if graph else []
    subs += [(b"ENAM", event.encode() + b"\0")] if event else []
    subs += [(b"ANAM", struct.pack("<II", parent, prev)), (b"DATA", b"\0" * 6)]
    return (b"IDLE", b"\0" * 24, subs, fid)


FS, FT, HS, HT = (I.ACTIONS[k] for k in ("ActionFlyStart", "ActionFlyStop", "ActionHoverStart", "ActionHoverStop"))
RECS = [
    idle(0x100, "FlyStartRootDragon", FS),
    idle(0x102, "FlyStartCruise", 0x100, 0x101, "FlyStartCruise", [ctda(633, 2.0)]),   # after FlyStartHover
    idle(0x101, "FlyStartHover", 0x100, 0, "FlyStartHover", [ctda(633, 3.0)]),
    idle(0x103, "FlyStartTakeOff", 0x100, 0x102, "TakeOff", [ctda(633, 5.0, 1)], graph=b""),
    idle(0x110, "HoverStartRootDragon", HS),
    idle(0x111, "HoverStart", 0x110, 0, "HoverStart"),
    idle(0x120, "HoverStopRootDragon", HT),
    idle(0x121, "HoverStop", 0x120, 0, "HoverStop"),
    idle(0x130, "FlyStopRootDragon", FT),
    idle(0x131, "FlyStopDefault", 0x130, 0, "FlyStopDefault", [ctda(372, 0.0)]),
    idle(0x140, "WolfRoot", HS, graph=b"Actors\\Canine\\Behaviors\\WolfBehavior.hkx\0"),
    idle(0x200, "SomethingElse", 0x999, 0, "Nope"),                                     # not under a flight action
]


class FlightIdles(unittest.TestCase):
    def test_read_trees(self):
        roots = I.read_trees(RECS)
        self.assertEqual(sorted(r.edid for r in roots), ["FlyStartRootDragon", "FlyStopRootDragon",
                                                         "HoverStartRootDragon", "HoverStopRootDragon", "WolfRoot"])
        fs = next(r for r in roots if r.edid == "FlyStartRootDragon")
        # children in their previous-sibling order, whatever the record order
        self.assertEqual([c.edid for c in fs.children], ["FlyStartHover", "FlyStartCruise", "FlyStartTakeOff"])
        self.assertEqual(fs.action, "ActionFlyStart")
        self.assertEqual(fs.children[2].graph, "")
        dragon = I.for_folder(roots, "actors\\dragon")
        self.assertEqual(len(dragon), 4)
        self.assertEqual([r.edid for r in I.for_folder(roots, "Actors/Canine/")], ["WolfRoot"])

    def test_state_events(self):
        ev = I.state_events(I.for_folder(I.read_trees(RECS), "actors\\dragon"))
        # GetFlyingState == 3 / == 2 pick hover / cruise; HoverStart / HoverStop by their action; TakeOff (!= 5) and
        # the landings ask for states the graph does not have yet
        self.assertEqual(ev, {"hover": ["FlyStartHover", "HoverStart"], "flight": ["FlyStartCruise", "HoverStop"]})

    def test_records(self):
        roots = I.for_folder(I.read_trees(RECS), "actors\\dragon")
        head = b"IDLE" + bytes(20)
        recs, notes = I.records(roots, ["FlyStartHover", "FlyStartCruise", "HoverStart", "HoverStop"],
                                "AnimTextData\\Tables\\Graphs\\Creature_Flying.agx", head, 0x01000900, "S2S_Dragon_")
        self.assertEqual(notes, [])
        by = {dict(s)[b"EDID"].rstrip(b"\0").decode(): (dict(s), s, f) for _t, _h, s, f in recs}
        # the take-off and the landing are left out, and so is the landing tree's root (nothing under it is kept)
        self.assertEqual(list(by), ["S2S_Dragon_FlyStartRootDragon", "S2S_Dragon_FlyStartHover",
                                    "S2S_Dragon_FlyStartCruise", "S2S_Dragon_HoverStartRootDragon",
                                    "S2S_Dragon_HoverStart", "S2S_Dragon_HoverStopRootDragon", "S2S_Dragon_HoverStop"])
        self.assertEqual([f for _d, _s, f in by.values()], list(range(0x01000900, 0x01000907)))
        root, hover, cruise = (by["S2S_Dragon_" + k][0] for k in ("FlyStartRootDragon", "FlyStartHover",
                                                                   "FlyStartCruise"))
        self.assertEqual(struct.unpack("<II", root[b"ANAM"]), (FS, 0))                   # the action is the parent
        self.assertEqual(struct.unpack("<II", hover[b"ANAM"]), (0x01000900, 0))
        self.assertEqual(struct.unpack("<II", cruise[b"ANAM"]), (0x01000900, 0x01000901))  # previous kept sibling
        self.assertEqual(cruise[b"ENAM"], b"FlyStartCruise\0")
        self.assertEqual(cruise[b"CTDA"], ctda(633, 2.0))                                # conditions as they are
        self.assertEqual(cruise[b"DNAM"], b"AnimTextData\\Tables\\Graphs\\Creature_Flying.agx\0")
        self.assertEqual(cruise[b"FNAM"], b"\0")
        self.assertNotIn(b"ENAM", root)
        self.assertTrue(all(h == head for _t, h, _s, _f in recs))
        # sub-record order: EDID, CTDA, DNAM, ENAM, ANAM, FNAM (vanilla Creature_Flying_Resurrect)
        self.assertEqual([k for k, _d in by["S2S_Dragon_FlyStartCruise"][1]],
                         [b"EDID", b"CTDA", b"DNAM", b"ENAM", b"ANAM", b"FNAM"])

    def test_unknown_condition_left_out(self):
        roots = I.for_folder(I.read_trees(RECS), "actors\\dragon")
        recs, notes = I.records(roots, ["FlyStopDefault"], "g.agx", bytes(24), 0x01000900, "X_")
        self.assertEqual(recs, [])                       # GetIsUsedItem-style 372 is not known to carry over
        self.assertTrue(notes and "FlyStopDefault" in notes[0])

    def test_settled_conditions(self):
        """Skyrim's landing idles: IsInList(always-lands list) == 0 and IsFurnitureAnimType == 0 are true for a
        creature converted from a race; GetIsID(perch) == 1 ORed is never true, so the perch tree is left out."""
        def c(function, value, param=0, op=0, flags=0):
            return bytes([op << 5 | flags, 0, 0, 0]) + struct.pack("<fHHI", value, function, 0, param) + bytes(16)
        lists = {0xE4CA3: [0x1CA05, 0x32B94]}
        recs = [idle(0x130, "FlyStopRootDragon", FT),
                idle(0x131, "FlyStopDefault", 0x130, 0, "FlyStopDefault",
                     [c(372, 0.0, 0xE4CA3), c(613, 0.0, 1), c(645, 0.0)]),
                idle(0x132, "FlyStopHastyAlways", 0x130, 0x131, "FlyStopHasty", [c(372, 1.0, 0xE4CA3)]),
                idle(0x133, "FlyStopPerchRoot", 0x130, 0x132, "",
                     [c(72, 1.0, 0x6CF46, flags=1), c(72, 1.0, 0x1E595)]),
                idle(0x134, "FlyStopPerchTower", 0x133, 0, "FlyStopPerchTower")]
        roots = I.for_folder(I.read_trees(recs), "actors\\dragon")
        out, notes = I.records(roots, ["FlyStopDefault", "FlyStopHasty", "FlyStopPerchTower"], "g.agx", bytes(24),
                               0x01000900, "X_", lists=lists)
        by = {r[2][0][1].rstrip(b"\0").decode(): [d for s, d in r[2] if s == b"CTDA"] for r in out}
        self.assertEqual(list(by), ["X_FlyStopRootDragon", "X_FlyStopDefault"])
        self.assertEqual([I.condition_function(d) for d in by["X_FlyStopDefault"]], [645])   # the settled two dropped
        self.assertTrue(any("FlyStopHastyAlways" in n for n in notes))
        self.assertTrue(any("FlyStopPerchRoot" in n for n in notes))
        # one of the creature's own forms in the list: the always-lands idle is written, the default one left out
        out2, _ = I.records(roots, ["FlyStopDefault", "FlyStopHasty"], "g.agx", bytes(24), 0x01000900, "X_",
                            lists=lists, own=[0x1CA05])
        self.assertEqual([r[2][0][1] for r in out2][1:], [b"X_FlyStopHastyAlways\0"])

    def test_resolve_or_groups(self):
        def c(function, value, param=0, flags=0):
            return bytes([flags, 0, 0, 0]) + struct.pack("<fHHI", value, function, 0, param) + bytes(16)
        # (GetIsID(x) == 1 OR GetFlyingState == 2) AND GetIsInjured == 0: the unknown OR member stays, its OR flag off
        never, rest = I.resolve([c(72, 1.0, 5, flags=1), c(633, 2.0), c(645, 0.0)])
        self.assertIsNone(never)
        self.assertEqual([(I.condition_function(x), x[0] & 1) for x in rest], [(633, 0), (645, 0)])
        self.assertEqual(I.settle(c(72, 1.0, 5, flags=4)), None)                           # value from a global


if __name__ == "__main__":
    unittest.main()
