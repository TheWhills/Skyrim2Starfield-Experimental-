"""fo4sf.questconv / questwalk / vmad: a Skyrim quest as Starfield records (2026-12-14), on a made-up quest."""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "quests"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "harness"))

from fo4sf import questconv as Q, questwalk as W, sfplugin, vmad  # noqa: E402

QUEST, BRANCH, ASK, YES, NO, MORE = 0x100, 0x101, 0x110, 0x111, 0x112, 0x113
GIVER, LETTER, CHEST, STRANGER = 0x200, 0x201, 0x202, 0x203
TOWN = "Town.esm"
u32 = Q.u32


def ctda(func, p1=0, p2=0, value=1.0, op=0, run_on=0, ref=0, p3=-1):
    return b"CTDA", struct.pack("<B3xfHHIIIIi", op, value, func, 0, p1, p2, run_on, ref, p3)


def sky_vmad(script, kind, prop=None, extra=b""):
    """Skyrim's (version 5, object format 2): the fragment script listed, then named by the fragments."""
    t = vmad._text
    out = struct.pack("<HHH", 5, 2, 1) + t(script) + struct.pack("<BH", 0, 1 if prop else 0)
    if prop:
        out += t(prop[0]) + struct.pack("<BBHhI", 1, 1, 0, prop[1], QUEST)
    if kind == b"INFO":
        return out + struct.pack("<bB", 2, 2) + t(script) + struct.pack("<b", 1) + t(script) + t("Fragment_0")
    return out + struct.pack("<bH", 2, 1) + t(script) + struct.pack("<HhiB", 10, 0, 0, 1) + t(script) + t("Fragment_9") \
        + struct.pack("<H", 0)


def info(fid, text, who=2, extra=(), flags=0, links=()):
    return b"INFO", bytes(24), [x for x in extra if x[0] == b"VMAD"] + [(b"ENAM", struct.pack("<HH", flags, 0))] + [
        (b"TCLT", u32(t)) for t in links] + [(b"TRDT", struct.pack("<IIIB3xII", 0, 0, 0, 1, 0, 0)), (b"NAM1", Q.z(text)),
                                             ctda(Q.GET_IS_ALIAS, who)] + [x for x in extra if x[0] != b"VMAD"], fid


def dial(fid, text):
    return b"DIAL", bytes(24), [(b"EDID", b"T%X\0" % fid), (b"FULL", Q.z(text)), (b"QNAM", u32(QUEST)), (b"DATA", bytes(4)),
                                (b"SNAM", b"CUST")], fid


def skyrim(path, start=b"CLOC", extra_condition=()):
    give = (b"VMAD", sky_vmad("TIF_Give", b"INFO", ("Alias_Letter", 3)))
    quest = [(b"EDID", b"Letter\0"), (b"VMAD", sky_vmad("QF_Letter", b"QUST")), (b"FULL", b"A Letter\0"),
             (b"DNAM", struct.pack("<HBBII", 0x100, 45, 0, 0, 6)), (b"ENAM", start), (b"NEXT", b"")]
    for stage in (10, 20):
        quest += [(b"INDX", struct.pack("<HBB", stage, 0, 0)), (b"QSDT", b"\0")]
    quest += [(b"QOBJ", b"\x0a\0"), (b"FNAM", bytes(4)), (b"NNAM", b"Deliver it\0"), (b"QSTA", u32(2) + bytes(4)),
              (b"ANAM", u32(4)),
              (b"ALST", u32(1)), (b"ALID", b"Chest\0"), (b"FNAM", bytes(4)), (b"ALFR", u32(CHEST)), (b"ALED", b""),
              (b"ALST", u32(2)), (b"ALID", b"Giver\0"), (b"FNAM", u32(0x201)), (b"ALUA", u32(GIVER)), (b"ALED", b""),
              (b"ALST", u32(3)), (b"ALID", b"Letter\0"), (b"FNAM", u32(4)), (b"ALCO", u32(LETTER)),
              (b"ALCA", u32(0x80000001)), (b"ALCL", u32(0)), (b"ALED", b"")]
    kids = {
        ASK: (7, [info(0x120, "Take it?", extra=(ctda(59, QUEST, 10, 0.0),) + tuple(extra_condition), links=(YES, NO))]),
        YES: (7, [info(0x121, "Good...", flags=0x40, links=(MORE,))]),
        MORE: (7, [info(0x123, "Here.", extra=(give,))]),
        NO: (7, [info(0x122, "Pity.")]),
    }
    recs = [(b"QUST", bytes(24), quest, QUEST),
            (b"DLBR", bytes(24), [(b"EDID", b"AskBranch\0"), (b"QNAM", u32(QUEST)), (b"DNAM", u32(1)), (b"SNAM", u32(ASK))], BRANCH),
            dial(ASK, "What is it?"), dial(YES, "Yes."), dial(NO, "No."), dial(MORE, ""),
            (b"NPC_", bytes(24), [(b"EDID", b"Giver\0"), (b"VTCK", u32(0x210))], GIVER),
            (b"NPC_", bytes(24), [(b"EDID", b"Stranger\0")], STRANGER),
            (b"VTYP", bytes(24), [(b"EDID", b"MaleNord\0")], 0x210),
            (b"BOOK", bytes(24), [(b"EDID", b"LetterBook\0"), (b"FULL", b"Letter\0"),
                                  (b"DESC", b"<font size='1'>Dear</font><br>You[pagebreak]Me\0")], LETTER)]
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(recs, {"hedr_version": 1.7, "form_version": 44}, masters=(), children=kids))


SCRIPTS = {"QF_Letter": "Function Fragment_9()\nSetObjectiveDisplayed(10)\nEndFunction\n",
           "TIF_Give": "Function Fragment_0(ObjectReference akSpeakerRef)\n;old: GetOwningQuest().SetStage(20)\n"
                       "Game.GetPlayer().AddItem(Alias_Letter.GetRef())\nGetOwningQuest().SetStage(10)\nEndFunction\n"}


class QuestTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def convert(self, names=None, persistent=((TOWN, 0x901),), **kw):
        self.n = getattr(self, "n", 0) + 1                # Windows keeps a mapped file: a new one each time
        esm = os.path.join(self.dir, f"sky{self.n}.esm")
        skyrim(esm, **kw)
        src = Q.Source(esm)
        self.addCleanup(src.plugin.close)
        t = Q.Targets(refs={CHEST: (TOWN, 0x900)}, actors={"Giver": (TOWN, 0x901)}, voices={"Giver": "S2S_MaleNord_Giver"},
                      persistent=set(persistent))
        c = Q.Converter(src, t, ["Starfield.esm", TOWN], names)
        return c, Q.Quest(c, QUEST).build()

    def subs(self, c, typ):
        return next(s for t, _f, s in c.records if t == typ)

    def written(self, c):
        recs = [(t, bytes(24), [(a, b) for a, b in s if a != "note"], f) for t, f, s in c.records]
        kids = {f: (g, [(t, bytes(24), s, i) for t, i, s in rows]) for f, (g, rows) in c.children.items()}
        out = os.path.join(self.dir, "out.esm")
        with open(out, "wb") as fh:
            fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 576}, masters=tuple(c.masters), children=kids))
        return W.read(out)

    def test_records_keep_skyrims_number_and_new_ones_stay_above(self):
        c, q = self.convert()
        self.assertEqual(q.id, 0x02000100)
        topics = [f for _t, f, _s in c.children[q.id][1]]
        self.assertIn(0x02000110, topics)
        new = [f & 0xFFFFFF for f in topics if f & 0xFFFFFF not in (ASK, YES, NO)]
        self.assertTrue(new and all(f >= Q.NEW_FIRST for f in new))
        self.assertEqual(new, [f & 0xFFFFFF for f in [x for _t, x, _s in self.convert()[0].children[q.id][1]]
                               if f & 0xFFFFFF not in (ASK, YES, NO)])          # the same on every run

    def test_the_tree_is_a_scene_with_choices(self):
        c, q = self.convert()
        self.assertEqual(len(q.scenes), 1)
        s = q.scenes[0]["subs"]
        self.assertEqual(sum(1 for a, _d in s if a == b"WNAM"), 3)
        self.assertEqual([d for a, d in s if a == b"ESCS"], [u32(0x02000000 | YES), u32(0x02000000 | NO)])
        self.assertTrue(q.ready)
        answer = c.children[0x02000000 | YES][1][0][2]                          # "Good..." then "Here.": one answer
        self.assertEqual([d for a, d in answer if a == b"NAM1"], [b"Good...\0", b"Here.\0"])
        self.assertIn(b"Skyrim:TIF_Give", dict(answer)[b"VMAD"])

    def test_the_letter_starts_on_someone_always_there(self):
        c, _q = self.convert()
        rec = self.subs(c, b"QUST")
        self.assertEqual(dict(rec)[b"ALCA"], u32(0x80000002))
        flags = [struct.unpack("<I", d)[0] for a, d in rec if a == b"FNAM"][1:]  # after the objective's
        self.assertEqual(flags, [0x2, 0x200, 0x4])                              # chest may be empty, nobody is reserved
        self.assertTrue(any("not always loaded" in n for n in c.notes))

    def test_start(self):
        c, q = self.convert()
        self.assertEqual(struct.unpack("<IB", dict(self.subs(c, b"QUST"))[b"DNAM"][:5]), (0x111, 45))
        c, q = self.convert(start=b"KILL")
        self.assertFalse(q.ready)
        self.assertTrue(any("KILL" in n for n in c.notes))

    def test_conditions(self):
        c, q = self.convert()
        ask = lambda row, me=False: c.condition(row[1], q, me)[0]                # noqa: E731
        got = struct.unpack("<B3xfHHIIIIi", ask(ctda(Q.IN_CONTAINER, 0x14, run_on=5, p3=3)))
        self.assertEqual(got, (0x40, 0.0, Q.ITEM_COUNT, 0, 0x02000000 | LETTER, 0, 2, 0x14, -1))
        self.assertEqual(struct.unpack_from("<HHI", ask(ctda(Q.GET_IS_ID, GIVER)), 8), (Q.GET_IS_ALIAS, 0, 2))
        self.assertEqual(struct.unpack_from("<HHIIII", ask(ctda(131, 1)), 8), (70, 0, 1, 0, 2, 0x14))
        self.assertIsNone(ask(ctda(79)))                                        # GetQuestVariable: WouldBeStealing there
        self.assertIsNone(ask(ctda(Q.GET_IS_ID, STRANGER)))
        self.assertIsNone(ask(ctda(Q.GET_IS_ALIAS, 2), True))                   # who speaks is no question to the player
        self.assertEqual(struct.unpack_from("<I", ask(ctda(59, QUEST, 10), True), 20)[0], 1)

    def test_a_line_whose_condition_cannot_be_asked_is_reported(self):
        c, q = self.convert(extra_condition=(ctda(79),))
        self.assertFalse(q.ready)
        self.assertTrue(any("function 79" in n for n in c.notes))

    def test_an_or_keeps_the_ways_that_work(self):
        c, q = self.convert()
        rows = [ctda(79, op=1), ctda(59, QUEST, 10, op=1), ctda(59, QUEST, 20, op=1)]
        got = [d[0] & 1 for _s, d in c.conditions(rows, q, "x")]
        self.assertEqual(got, [1, 1])
        self.assertTrue(any("one way" in n for n in c.notes))

    def test_a_fragment_skyrim_lacks_is_left_out(self):
        c, _q = self.convert(names={"tif_give": {"fragment_0"}, "qf_letter": set()})
        self.assertTrue(any("Fragment_9 does not exist" in n for n in c.notes))

    def test_note_text(self):
        c, _q = self.convert()
        self.assertEqual(c.book_text(LETTER), ("Letter", "Dear\nYou\nMe"))

    def test_walk(self):
        c, q = self.convert()
        w = W.Walk(self.written(c), q.id, lambda n: SCRIPTS[n.split(":")[1]]).play()
        self.assertEqual((w["reached"], w["not_reached"], w["problems"]), ([10], [20], []))
        self.assertEqual(w["dead_ends"][0][0], ["Skyrim_Letter_AskBranch > 1"])  # nothing ever stops this quest
        # the letter really changed hands: an answer asking for it holds afterwards only
        walk = W.Walk(self.written(c), q.id, lambda n: SCRIPTS[n.split(":")[1]])
        has = [c.condition(ctda(Q.IN_CONTAINER, 0x14, run_on=5, p3=3)[1], q, False)[0]]
        state = (frozenset(), tuple(walk.holder.items()), True)
        self.assertFalse(walk.holds(has, state, 2))
        _f, after, _n = walk.say(0x02000000 | YES, state, 2)
        self.assertTrue(walk.holds(has, after, 2))


    def test_a_thing_made_where_nobody_is_does_not_stop_the_quest_from_starting(self):
        """Starfield starts no quest whose needed alias stays empty (17 of Skyrim's, seen in game 2026-12-22)."""
        letter = lambda c: self.subs(c, b"QUST")[[x[0] for x in self.subs(c, b"QUST")].index(b"ALCO") - 2:][:3]   # noqa: E731
        c, q = self.convert()
        self.assertEqual(struct.unpack("<I", dict(letter(c))[b"FNAM"])[0] & Q.OPTIONAL, 0)
        c, q = self.convert(persistent=())
        self.assertEqual(struct.unpack("<I", dict(letter(c))[b"FNAM"])[0] & Q.OPTIONAL, Q.OPTIONAL)
        self.assertFalse(q.ready)
        self.assertTrue(any("alias Letter: to be made at Chest" in n for n in c.notes))

    def rewards(self):
        """A converter over a made-up Skyrim of items, lists and quests that name one another."""
        self.n = getattr(self, "n", 0) + 1
        esm = os.path.join(self.dir, f"items{self.n}.esm")
        rec = lambda t, f, e, *s: (t, bytes(24), [(b"EDID", Q.z(e)), *s], f)                       # noqa: E731
        lvlo = lambda level, what, n: (b"LVLO", struct.pack("<HxxIHxx", level, what, n))           # noqa: E731
        names = lambda q: (b"VMAD", vmad.write(b"QUST", [{"name": "S", "flags": 0, "properties": [   # noqa: E731
            {"name": "Q", "type": 1, "flags": 1, "value": (q, -1)}]}], None, [], [], 0))
        recs = [rec(b"MISC", 0x301, "Claw", (b"FULL", b"Claw\0"), (b"DATA", struct.pack("<If", 200, 0.5))),
                rec(b"KEYM", 0x302, "HouseKey", (b"FULL", b"Key\0"), (b"DATA", bytes(8))),
                rec(b"INGR", 0x303, "Root", (b"FULL", b"Root\0"), (b"DATA", struct.pack("<If", 30, 0.25))),
                rec(b"WEAP", 0x304, "Sword"), rec(b"WEAP", 0x305, "EnchSword", (b"CNAM", u32(0x304))),
                rec(b"WEAP", 0x306, "Bow"), rec(b"ARMO", 0x307, "Boots"),
                rec(b"LVLI", 0x310, "Gold", (b"LVLD", b"\x19"), (b"LVLF", b"\x0b"), lvlo(1, 0xF, 500), lvlo(20, 0xF, 1000)),
                rec(b"LVLI", 0x311, "Arms", (b"LVLD", b"\0"), (b"LVLF", b"\0"), lvlo(1, 0x305, 1), lvlo(1, 0x306, 1),
                    lvlo(1, 0x307, 1), lvlo(1, 0x311, 1)),
                rec(b"LVLI", 0x312, "Shoes", (b"LVLD", b"\0"), (b"LVLF", b"\0"), lvlo(1, 0x307, 1)),
                rec(b"QUST", 0x320, "Shown", (b"DNAM", bytes(12)), (b"QOBJ", bytes(2)), names(0x321),
                    (b"ALST", u32(0)), (b"ALID", b"You\0"), (b"FNAM", bytes(4)), (b"ALUA", u32(7)), (b"ALED", b"")),
                rec(b"QUST", 0x321, "Behind", (b"DNAM", struct.pack("<H", 1) + bytes(10)), names(0x322)),
                rec(b"QUST", 0x322, "Deeper", (b"DNAM", bytes(12)), (b"ENAM", b"CLOC"), names(0x320)),
                rec(b"QUST", 0x323, "Apart", (b"DNAM", bytes(12)))]
        with open(esm, "wb") as fh:
            fh.write(sfplugin.build(recs, {"hedr_version": 1.7, "form_version": 44}, masters=()))
        src = Q.Source(esm)
        self.addCleanup(src.plugin.close)
        return Q.Converter(src, Q.Targets(items={"sword": (TOWN, 0x50, b"WEAP"), "bow": (TOWN, 0x51, b"MISC")}),
                           ["Starfield.esm", TOWN])

    def test_items(self):
        c, own = self.rewards(), 2 << 24
        self.assertEqual(c.ref(0xF), 0xF)                                     # gold: Starfield's credits
        self.assertEqual(c.ref(0x304), 1 << 24 | 0x50)                        # a plugin built has it
        self.assertEqual(c.ref(0x305), 1 << 24 | 0x50)                        # enchanted: the plain one
        self.assertIsNone(c.ref(0x306))                                       # a script's Weapon cannot be a MISC
        self.assertIsNone(c.ref(0x307))
        self.assertEqual([c.ref(f) for f in (0x301, 0x302, 0x303, 0x301)], [own | 0x301, own | 0x302, own | 0x303, own | 0x301])
        self.assertEqual([(t, s[1]) for t, _f, s in c.records],
                         [(b"MISC", ("item", 0x301)), (b"KEYM", ("item", 0x302)), (b"ALCH", ("item", 0x303))])
        self.assertEqual(c.item_fields(0x301), {b"FULL": b"Claw\0", b"DATA": struct.pack("<If", 200, 0.5)})
        self.assertEqual(c.item_fields(0x303), {b"FULL": b"Root\0", b"DATA": struct.pack("<f", 0.25), b"ENIT": u32(30)})

    def test_reward_lists(self):
        c = self.rewards()
        self.assertEqual(c.ref(0x310), 2 << 24 | 0x310)
        gold = self.subs(c, b"LVLI")
        self.assertEqual([d for s, d in gold if s == b"LVLO"], [struct.pack("<HxxIHBx", 1, 0xF, 500, 0),
                                                                struct.pack("<HxxIHBx", 20, 0xF, 1000, 0)])
        self.assertEqual((dict(gold)[b"LVLD"], dict(gold)[b"LVLF"], dict(gold)[b"LLCT"]), (struct.pack("<f", 25), b"\3\0", b"\2"))
        c = self.rewards()
        c.ref(0x311)                                      # a list that names itself; what is missing is left out
        self.assertEqual([struct.unpack_from("<I", d, 4)[0] for s, d in self.subs(c, b"LVLI") if s == b"LVLO"],
                         [1 << 24 | 0x50, 1 << 24 | 0x51, 2 << 24 | 0x311])
        self.assertIn("list Arms: 1 of its 4 entries are not converted yet", c.notes)
        self.assertIsNone(c.ref(0x312))                   # nothing left of it

    def test_the_quests_behind_a_quest_come_along(self):
        c = self.rewards()
        self.assertEqual(Q.controllers(c.src, [0x320]), [0x321, 0x322])
        c.done.update({0x320: True, 0x321: True, 0x322: True})
        c.asleep = True
        Q.Quest(c, 0x320).build()
        for f in (0x321, 0x322):
            Q.Quest(c, f, controller=True).build()
        flags = {f & 0xFFF: struct.unpack_from("<H", dict(s)[b"DNAM"])[0] & Q.START_ENABLED for _t, f, s in c.records}
        self.assertEqual(flags, {0x320: 0, 0x321: Q.START_ENABLED, 0x322: 0})   # those that start with the game do
        self.assertIn((b"ALFR", u32(Q.PLAYER_REF)), self.subs(c, b"QUST"))      # the player as a unique person
        self.assertFalse(any("is empty" in n for n in c.notes))

    def test_a_test_build_starts_no_quest_by_itself(self):
        c, _q = self.convert()
        flags = lambda c: struct.unpack_from("<I", dict(self.subs(c, b"QUST"))[b"DNAM"])[0]      # noqa: E731
        self.assertEqual(flags(c) & Q.START_ENABLED, Q.START_ENABLED)
        c.asleep, c.records, c.children = True, [], {}
        Q.Quest(c, QUEST).build()
        self.assertEqual(flags(c) & Q.START_ENABLED, 0)
        self.assertEqual(c.src.with_objectives(), ["Letter"])

    def test_the_case_of_a_quest_that_ends(self):
        """scripts/harness/quest_case.py: who to speak to, what to say and the stage it must reach."""
        import quest_case
        c, q = self.convert()
        plugin = self.written(c)
        ends = dict(SCRIPTS, QF_Letter="Function Fragment_9()\nStop()\nEndFunction\n")
        source = lambda n: ends[n.split(":")[1]]                                # noqa: E731
        self.assertEqual(W.Walk(plugin, q.id, source).play()["routes"], [[(["Skyrim_Letter_AskBranch > 1"], [10])]])
        order = c.masters + ["Quests.esm"]
        text = quest_case.case(plugin, order, q.id, source, "Somewhere")
        steps = [s.split("  #")[0].rstrip() for s in text.split("case ending 1: Giver 10\n")[1].splitlines()]
        self.assertEqual(steps, ["load s2s_start", "unreached {Quests.esm:000100} 10",
                                 "talk {%s:000901} within 60" % TOWN, "say What is it?", "say Yes.",
                                 "reached {Quests.esm:000100} 10 within 10", "ended {Quests.esm:000100} within 10"])
        import game_case
        self.assertTrue(game_case.parse_case(text))


class VmadTests(unittest.TestCase):
    def test_round_trip(self):
        for kind, frags in ((b"INFO", [(1, "Fragment_0")]), (b"QUST", [(10, 0, "Fragment_9")])):
            v = vmad.parse(sky_vmad("S", kind, ("Alias_A", 3)), kind)
            self.assertEqual((v["file"], v["fragments"]), ("S", frags))
            self.assertEqual(v["scripts"][0]["properties"][0]["value"], (QUEST, 3))
            out = vmad.write(kind, [], {**v["scripts"][0], "name": "Skyrim:S"}, v["fragments"], quest=QUEST)
            self.assertEqual(struct.unpack("<HHH", out[:6]), (6, 2, 0))
            script, props, got = W.fragments(out, kind == b"QUST")
            self.assertEqual((script, props, got), ("Skyrim:S", {"alias_a": 3}, [(f[0], f[-1]) for f in frags]))


if __name__ == "__main__":
    unittest.main()
