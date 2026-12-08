"""guard_convert.py (2026-12-06, owner: "get guards working for our converter", stage 1 of docs/npc/guards.md) and the
guard parts of town_npcs.py / make_schedule.py, on synthetic plugins."""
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
import make_schedule as MS  # noqa: E402
import town_npcs as T  # noqa: E402
from fo4sf import packages, sfplugin, skyrimnpc  # noqa: E402

INFO = {"hedr_version": 0.96, "form_version": 581}


def hdr(typ, flags=0):
    return struct.pack("<4sIII", typ, 0, flags, 0) + bytes(8)


def u32(v):
    return struct.pack("<I", v)


def sigs(subs):
    return [s for s, _d in subs]


class PutTests(unittest.TestCase):
    def test_replace_in_place_and_insert_by_order(self):
        subs = [(b"EDID", b"a\0"), (b"DOFT", u32(1)), (b"ACBS", b"x"), (b"VTCK", u32(2)), (b"DPLT", u32(3)),
                (b"EDCT", b"\1")]
        out = G.put(subs, b"DOFT", [u32(9)])                       # where it was (face_fit writes it near the top)
        self.assertEqual(sigs(out), sigs(subs))
        self.assertEqual(out[1][1], u32(9))
        out = G.put(subs, b"SNAM", [b"1", b"2"])                   # after ACBS, before VTCK: as vanilla guards
        self.assertEqual(sigs(out), [b"EDID", b"DOFT", b"ACBS", b"SNAM", b"SNAM", b"VTCK", b"DPLT", b"EDCT"])
        out = G.put(subs, b"CRIF", [u32(5)])                       # after DPLT, before EDCT
        self.assertEqual(sigs(out)[-2:], [b"CRIF", b"EDCT"])
        out = G.put(G.put(subs, b"SNAM", [b"1", b"2"]), b"SNAM", [b"3"])     # replaced, not added to
        self.assertEqual(sigs(out).count(b"SNAM"), 1)

    def test_keyword_added_once(self):
        subs = [(b"EDID", b"a\0"), (b"KSIZ", u32(1)), (b"KWDA", u32(0x30774)), (b"CNAM", u32(1))]
        out = G.with_keyword(subs, 0x20FF65)
        self.assertEqual(sfplugin.keywords(out), [0x30774, 0x20FF65])
        self.assertEqual(dict(out)[b"KSIZ"], u32(2))
        self.assertEqual(G.with_keyword(out, 0x20FF65), out)
        out = G.with_keyword([(b"EDID", b"a\0"), (b"AIDT", b"x"), (b"CNAM", u32(1))], 7)
        self.assertEqual(sigs(out), [b"EDID", b"AIDT", b"KSIZ", b"KWDA", b"CNAM"])


class GuardRecordTests(unittest.TestCase):
    def test_guard_subs(self):
        face = [(b"EDID", b"S2SFace_EncGuard\0"), (b"DOFT", u32(0x03000900)), (b"SOFT", u32(0x03000900)),
                (b"FULL", b"Guard face\0"),
                (b"ACBS", bytes(16)), (b"VTCK", u32(0x13AD2)), (b"RNAM", u32(0x347D)), (b"PRPS", b"own"),
                (b"AIDT", b"own"), (b"KSIZ", u32(1)), (b"KWDA", u32(0x30774)), (b"CNAM", u32(0x111)),
                (b"DNAM", b"d"), (b"PNAM", u32(1)), (b"NAM5", b"\xff\0"), (b"DPLT", u32(2)), (b"EDCT", b"\1"),
                (b"FMSI", b"face"), (b"TPLT", u32(4))]
        tpl = [(b"EDID", b"UC_NA_GuardMale01\0"), (b"SNAM", b"\x93\xbd\x05\0\0"), (b"VTCK", u32(0x52C15)),
               (b"PRPS", b"guard"), (b"AIDT", b"guardai"), (b"CNAM", u32(0x10B2F)), (b"ZNAM", u32(0x2C5F7D)),
               (b"CRIF", u32(0x5BD93))]
        out = G.guard_subs(face, tpl, "S2SGuard_X", "Whiterun Guard", [(0xA179C, 0), (0x08000802, 0)], 0x08000802,
                           outfit=0x03000A00, weapon=0x07000801, keyword=0x20FF65, voice=0x13AD2)
        d = {}
        for s, v in out:
            d.setdefault(s, []).append(v)
        self.assertEqual(d[b"EDID"], [b"S2SGuard_X\0"])
        self.assertEqual(d[b"FULL"], [b"Whiterun Guard\0"])
        self.assertEqual(d[b"SNAM"], [struct.pack("<Ib", 0xA179C, 0), struct.pack("<Ib", 0x08000802, 0)])
        self.assertEqual(d[b"CRIF"], [u32(0x08000802)])
        self.assertEqual(d[b"DOFT"], [u32(0x03000A00)])
        # not the face NPC's own outfit (2026-12-08: Markarth's guards wore EncGuardImperial's Imperial light armour)
        self.assertEqual(d[b"SOFT"], [u32(0x03000A00)])
        self.assertEqual(d[b"CNTO"], [struct.pack("<Ii", 0x07000801, 1)])
        self.assertEqual(d[b"COCT"], [u32(1)])
        # not the template's UC voice (2026-12-06, owner: "they all have UC lines"): the generic one given
        for sig, want in ((b"VTCK", u32(0x13AD2)), (b"PRPS", b"guard"), (b"AIDT", b"guardai"), (b"CNAM", u32(0x10B2F)),
                          (b"ZNAM", u32(0x2C5F7D))):
            self.assertEqual(d[sig], [want], sig)
        self.assertEqual(sfplugin.keywords(out), [0x30774, 0x20FF65])
        self.assertNotIn(b"TPLT", d)
        self.assertEqual(d[b"FMSI"], [b"face"])                    # the face stays
        self.assertEqual(d[b"RNAM"], [u32(0x347D)])
        order = sigs(out)                                          # where vanilla guards have them
        self.assertLess(order.index(b"ACBS"), order.index(b"SNAM"))
        self.assertLess(order.index(b"SNAM"), order.index(b"VTCK"))
        self.assertLess(order.index(b"PNAM"), order.index(b"ZNAM"))
        self.assertLess(order.index(b"ZNAM"), order.index(b"NAM5"))
        self.assertEqual(order.index(b"CRIF") + 1, order.index(b"EDCT"))

    def test_crime_values(self):
        sky = struct.pack("<BBHHHHHfHH", 1, 1, 1000, 40, 5, 25, 0, 0.5, 100, 1000)
        sf = struct.pack("<BBHHHHHfHHf", 1, 1, 15000, 650, 350, 500, 0, 0.5, 1500, 1500, 0.0045)
        self.assertEqual(len(sky), 20)
        self.assertEqual(len(sf), 24)
        out = G.crime_crva(sky, sf)
        self.assertEqual(out[:20], sky)
        self.assertEqual(out[20:], sf[20:])
        self.assertEqual(G.crime_crva(sky, sf, "starfield"), sf)
        self.assertEqual(G.crime_crva(b"", sf), sf)
        tpl = [(b"EDID", b"CrimeFactionUC\0"), (b"FULL", u32(0x6CFC)), (b"XNAM", b"x"), (b"DNAM", u32(1)),
               (b"DATA", u32(0x9041)), (b"CRGR", u32(2)), (b"CRVA", sf), (b"PRIS", b"p" * 8), (b"VENV", b"v")]
        subs = G.crime_subs(tpl, "S2S_CrimeFactionWhiterun", "Whiterun", sky)
        self.assertEqual(sigs(subs), [b"EDID", b"FULL", b"DATA", b"CRVA", b"VENV"])
        self.assertEqual(dict(subs)[b"FULL"], b"Whiterun\0")
        self.assertEqual(dict(subs)[b"DATA"], u32(0x9041))          # Starfield's flags: track crime

    def test_town_guards_from_several_towns(self):
        whiterun = {"npcs": [{"edid": "GuardWhiterunGate", "status": "guard"}, {"edid": "Ysolda", "status": "place"}]}
        solitude = {"npcs": [{"edid": "GuardSolitudeJail", "status": "guard"},
                             {"edid": "guardwhiterungate", "status": "guard"}]}
        self.assertEqual([r["edid"] for r in G.town_guards([whiterun, solitude])],
                         ["GuardWhiterunGate", "GuardSolitudeJail"])
        self.assertEqual(G.town_guards([{"npcs": []}]), [])

    def test_assign_faces(self):
        faces = ["M01", "M02", "M03"]
        guards = [{"edid": e, "guard_faces": faces} for e in ("PostB", "PostA", "Gate", "PostC")]
        guards.append({"edid": "Captain", "guard_faces": ["Captain"]})
        guards.append({"edid": "NoFace", "guard_faces": []})
        got = G.assign_faces(guards)
        self.assertEqual(got, {"Captain": "Captain", "Gate": "M01", "PostA": "M02", "PostB": "M03", "PostC": "M01"})
        self.assertEqual(G.assign_faces(list(reversed(guards))), got)          # the same every run

    def test_masters(self):
        m = G.masters_for(["Starfield.esm", "S2SClothes.esm"], ["s2sclothes.esm", "S2SWeapons.esm", None])
        self.assertEqual(m, ["Starfield.esm", "S2SClothes.esm", "S2SFaceTest.esm", "S2SWeapons.esm"])
        self.assertEqual(G.index_of(m, "s2sweapons.esm"), 3)


def write(path, recs, masters=("Starfield.esm",)):
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(recs, INFO, masters=masters))


class EndToEndTests(unittest.TestCase):
    def test_main_writes_guards_and_crime_faction(self):
        with tempfile.TemporaryDirectory() as d:
            sky_dir, sf_dir, face_dir, out = (os.path.join(d, x) for x in ("sky", "sf", "face", "out"))
            for x in (sky_dir, os.path.join(sf_dir, "Data"), face_dir):
                os.makedirs(x)
            # Skyrim: the placed guard (no CRIF, factions and name from its template), the template, the crime faction
            sky_crva = struct.pack("<BBHHHHHfHH", 1, 1, 1000, 40, 5, 25, 0, 0.5, 100, 1000)
            acbs = lambda tflags: struct.pack("<IhhHHHHhHhH", 0, 0, 0, 1, 0, 0, 100, 35, tflags, 0, 0)   # noqa: E731
            write(os.path.join(sky_dir, "Skyrim.esm"), [
                (b"FACT", hdr(b"FACT"), [(b"EDID", b"CrimeFactionWhiterun\0"), (b"FULL", b"Whiterun\0"),
                                         (b"CRVA", sky_crva)], 0x267EA),
                (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"GuardTemplate\0"), (b"ACBS", acbs(0)),
                                         (b"FULL", b"Whiterun Guard\0"), (b"CRIF", u32(0x267EA))], 0xEA0A2),
                (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"GuardPost\0"),
                                         (b"ACBS", acbs(skyrimnpc.TEMPLATE_TRAITS | skyrimnpc.TEMPLATE_FACTIONS | 0x80)),
                                         (b"TPLT", u32(0xEA0A2))], 0xD314C)], masters=())
            # Starfield: the guard template, the crime template, GuardFaction, GuardKeyword
            write(os.path.join(sf_dir, "Data", "Starfield.esm"), [
                (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"UC_NA_GuardMale01\0"), (b"VTCK", u32(0x52C15)),
                                         (b"AIDT", b"guardai"), (b"CNAM", u32(0x10B2F)), (b"ZNAM", u32(0x2C5F7D))],
                 0x52C14),
                (b"FACT", hdr(b"FACT"), [(b"EDID", b"CrimeFactionUC\0"), (b"DATA", u32(0x9041)),
                                         (b"CRVA", bytes(20) + b"tail"), (b"PRIS", u32(1))], 0x5BD93),
                (b"FACT", hdr(b"FACT"), [(b"EDID", b"GuardFaction\0")], 0xA179C),
                (b"KYWD", hdr(b"KYWD"), [(b"EDID", b"GuardKeyword\0")], 0x20FF65),
                (b"VTYP", hdr(b"VTYP"), [(b"EDID", b"GenericMaleEvenToned\0")], 0x13AD2),
                (b"VTYP", hdr(b"VTYP"), [(b"EDID", b"GenericFemaleEvenToned\0")], 0x13ADD)], masters=())
            # the face plugin: one fitted face, its baked colour texture loose
            face_fid = sfplugin.new_form_id(0, 1)
            write(os.path.join(face_dir, "S2SFaceTest.esm"), [
                (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"S2SFace_EncGuardM01\0"), (b"ACBS", bytes(16)),
                                         (b"RNAM", u32(0x347D)), (b"PNAM", u32(1))], face_fid)])
            tex = os.path.join(face_dir, "textures", "actors", "character", "facecustomization", "S2SFaceTest.esm")
            os.makedirs(tex)
            with open(os.path.join(tex, f"{face_fid & 0xFFFFFF:08x}_color.dds"), "wb") as fh:
                fh.write(b"DDS colour")
            with open(os.path.join(face_dir, "faces.json"), "w", encoding="utf-8") as fh:
                json.dump({"npcs": [{"edid": "EncGuardM01", "female": False,
                                     "test_npc": {"form_id": f"{face_fid:08X}"}}]}, fh)
            town = os.path.join(d, "town_npcs.json")
            with open(town, "w", encoding="utf-8") as fh:
                json.dump({"npcs": [{"edid": "GuardPost", "base": "000D314C", "status": "guard",
                                     "guard_faces": ["EncGuardM01"], "outfit": {"edid": "GuardWhiterunOutfit"}},
                                    {"edid": "Ysolda", "status": "place"}]}, fh)
            rc = G.main(["--skyrim-data", sky_dir, "--starfield", sf_dir, "--town-npcs", town,
                         "--faces", os.path.join(face_dir, "faces.json"), "--out", out])
            self.assertEqual(rc, 0)
            rep = json.load(open(os.path.join(out, "guards.json"), encoding="utf-8"))
            recs = sfplugin.records(os.path.join(out, "S2SGuards.esm"), [b"NPC_", b"FACT"])
            texs = os.listdir(os.path.join(out, "textures", "actors", "character", "facecustomization", G.PLUGIN))
        self.assertEqual(rep["masters"], ["Starfield.esm", "S2SFaceTest.esm"])
        self.assertEqual([r["edid"] for r in rep["npcs"]], ["GuardPost"])
        row = rep["npcs"][0]
        self.assertEqual((row["face"], row["name"], row["crime_faction"]),
                         ("EncGuardM01", "Whiterun Guard", "S2S_CrimeFactionWhiterun"))
        self.assertEqual(row["test_npc"]["template_form_id"], "00052C14")
        by = {sfplugin.edid(s): (t, s, f) for t, _h, s, f in recs}
        _t, fact, cf = by["S2S_CrimeFactionWhiterun"]
        self.assertEqual(cf >> 24, 2)                                       # our own record
        self.assertEqual(dict(fact)[b"CRVA"], sky_crva + b"tail")
        self.assertNotIn(b"PRIS", dict(fact))
        _t, npc, nf = by["S2SGuard_GuardPost"]
        self.assertEqual(row["test_npc"]["form_id"], f"{nf:08X}")
        self.assertEqual([d for s, d in npc if s == b"SNAM"], [struct.pack("<Ib", 0xA179C, 0), struct.pack("<Ib", cf, 0)])
        self.assertEqual(dict(npc)[b"CRIF"], u32(cf))
        self.assertEqual(dict(npc)[b"PNAM"], u32(1))                        # the face's own head part
        self.assertIn(0x20FF65, sfplugin.keywords(npc))
        self.assertEqual(dict(npc)[b"VTCK"], u32(0x13AD2))                 # generic voice, not UCSecurityMale01
        self.assertEqual(texs, [f"{nf & 0xFFFFFF:08x}_color.dds"])
        self.assertTrue(any("no S2SClothes_ids.json" in n for n in rep["notes"]))


class TownGuardTests(unittest.TestCase):
    def test_shown_at_start(self):
        self.assertTrue(T.shown_at_start(False))
        self.assertFalse(T.shown_at_start(True))
        self.assertTrue(T.shown_at_start(False, parent_disabled=False))            # Imperial set: parent enabled
        self.assertFalse(T.shown_at_start(False, parent_disabled=True))            # Sons set: parent disabled
        self.assertTrue(T.shown_at_start(False, parent_disabled=True, opposite=True))
        self.assertFalse(T.shown_at_start(False, parent_disabled=False, opposite=True))

    def test_classify_guards(self):
        base = {"edid": "G", "leveled": False, "disabled": False, "enable_parent": True, "unique": False,
                "child": False, "guard": True, "shown_at_start": True}
        self.assertEqual(T.classify(base), "guard")
        self.assertEqual(T.classify(dict(base, shown_at_start=False)), "quest")       # Sons until the civil war
        self.assertEqual(T.classify(dict(base, unique=True, enable_parent=False)), "place")   # Kodlak, Caius
        self.assertEqual(T.classify(dict(base, guard=False)), "quest")

    def test_plan_guards(self):
        rows = [{"edid": "Ysolda", "status": "place", "child": False, "outfit": None, "outfit_converted": None,
                 "items": []},
                {"edid": "GuardPost", "status": "guard", "child": False, "guard_faces": ["M01", "M02"],
                 "outfit": {"edid": "GuardOutfit"}, "outfit_converted": False,
                 "items": [{"edid": "ArmorGuardShield", "converted": False}]},
                {"edid": "GuardGate", "status": "guard", "child": False, "guard_faces": ["GuardGate"],
                 "outfit": {"edid": "GuardOutfit"}, "outfit_converted": False,
                 "items": [{"edid": "ArmorGuardShield", "converted": False}]}]
        p = T.plan(rows, ["Ralof", "M02"])
        self.assertEqual(p["guards"], ["GuardPost", "GuardGate"])
        self.assertEqual(p["guard_faces"], ["M01", "M02", "GuardGate"])
        self.assertEqual(p["face_fit_npcs"], ["Ralof", "M02", "Ysolda", "M01", "GuardGate"])   # not the guard bases
        self.assertEqual(p["actors"], ["Ysolda", "GuardPost", "GuardGate"])
        self.assertEqual(p["item_convert_npcs"], ["GuardPost", "GuardGate"])
        self.assertEqual(p["new_items"], ["ArmorGuardShield"])

    def test_faces_and_factions_through_templates(self):
        acbs = lambda tflags: struct.pack("<IhhHHHHhHhH", 0, 0, 0, 1, 0, 0, 100, 35, tflags, 0, 0)   # noqa: E731
        lvlo = lambda fid: struct.pack("<HHIHH", 1, 0, fid, 1, 0)                                      # noqa: E731
        traits = skyrimnpc.TEMPLATE_TRAITS | skyrimnpc.TEMPLATE_FACTIONS
        recs = [
            (b"FACT", hdr(b"FACT"), [(b"EDID", b"IsGuardFaction\0")], 0x86EEE),
            (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"EncGuardM01\0"), (b"ACBS", acbs(0))], 0xAA8D4),
            (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"EncGuardM02\0"), (b"ACBS", acbs(0))], 0xAA8D5),
            (b"LVLN", hdr(b"LVLN"), [(b"EDID", b"LCharInner\0"), (b"LVLO", lvlo(0xAA8D5))], 0xE7B2D),
            (b"LVLN", hdr(b"LVLN"), [(b"EDID", b"LCharGuard\0"), (b"LVLO", lvlo(0xAA8D4)), (b"LVLO", lvlo(0xE7B2D)),
                                     (b"LVLO", lvlo(0xAA8D4))], 0xE7B2C),
            (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"GuardTemplate\0"), (b"ACBS", acbs(skyrimnpc.TEMPLATE_TRAITS)),
                                     (b"SNAM", struct.pack("<Ib", 0x86EEE, 0)), (b"TPLT", u32(0xE7B2C))], 0xEA0A2),
            (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"GuardPost\0"), (b"ACBS", acbs(traits)), (b"TPLT", u32(0xEA0A2))],
             0xD314C),
            (b"NPC_", hdr(b"NPC_"), [(b"EDID", b"GuardGate\0"), (b"ACBS", acbs(skyrimnpc.TEMPLATE_FACTIONS)),
                                     (b"TPLT", u32(0xEA0A2))], 0xD1985)]
        with tempfile.TemporaryDirectory() as d:
            esm = os.path.join(d, "Skyrim.esm")
            write(esm, recs, masters=())
            sky = packages.Index(esm)
            try:
                self.assertEqual(T.face_npcs(sky, 0xD314C), ["EncGuardM01", "EncGuardM02"])   # nested, no repeats
                self.assertEqual(T.face_npcs(sky, 0xD1985), ["GuardGate"])                    # its own face
                self.assertEqual([f for f, _r in T.own_factions(sky, 0xD314C)], [0x86EEE])     # the template's
                self.assertEqual(T.own_factions(sky, 0xAA8D4), [])
            finally:
                sky.close()

    def test_template_flags(self):
        # Skyrim's order: Traits, Stats, Factions, Spell List, AI Data, AI Packages (GuardWhiterunImperialPatrolDay1:
        # 0x0FDF and its own packages)
        self.assertEqual(skyrimnpc.TEMPLATE_AI_PACKAGES, 0x20)
        self.assertEqual(skyrimnpc.TEMPLATE_AI_DATA, 0x10)
        self.assertFalse(0x0FDF & skyrimnpc.TEMPLATE_AI_PACKAGES)


class MakeScheduleFacesTests(unittest.TestCase):
    def test_load_faces_from_two_files(self):
        with tempfile.TemporaryDirectory() as d:
            fa, gu = os.path.join(d, "face", "faces.json"), os.path.join(d, "guards", "guards.json")
            os.makedirs(os.path.dirname(fa))
            os.makedirs(os.path.dirname(gu))
            with open(fa, "w", encoding="utf-8") as fh:
                json.dump({"npcs": [{"edid": "Ysolda", "test_npc": {"form_id": "06000801"}}]}, fh)
            with open(gu, "w", encoding="utf-8") as fh:
                json.dump({"plugin": "S2SGuards.esm", "npcs": [
                    {"edid": "GuardPost", "test_npc": {"form_id": "08000803", "template_form_id": "00052C14"}},
                    {"edid": "Ysolda", "test_npc": {"form_id": "08000999"}}]}, fh)
            faces = MS.load_faces([fa, gu])
            y = MS.face_npc(faces, "Ysolda", fa)
            g = MS.face_npc(faces, "guardpost", fa)
            # 2026-12-07: a file naming its own plugin (guards.json) wins: Whiterun's gate guards have faces of their
            # own, and were placed as their face NPCs (no guard faction, crime faction or greetings)
            self.assertEqual((y["plugin"], y["form_id"]), ("S2SGuards.esm", "08000999"))
            self.assertEqual((g["plugin"], g["form_id"]), ("S2SGuards.esm", "08000803"))
            self.assertEqual(os.path.dirname(g["path"]), os.path.dirname(os.path.abspath(gu)))
            self.assertEqual(MS.pick_template(faces, "GuardPost", False)[0], "00052C14")
            self.assertEqual(MS.load_faces([fa], "X/Other.esm")["npcs"][0]["_plugin_path"], "X/Other.esm")


if __name__ == "__main__":
    unittest.main()
