"""scripts/armor/item_convert.py and os_export.item_records: clothing per item with a male and a female version
(MOD2 + NAM4 / MOD3 + NAM6), outfits of converted items, ids kept across runs, test NPCs, and face_fit's
--items-plugin lookup (synthetic plugins, gear_fit's fit stubbed)."""
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fo4sf import sfplugin  # noqa: E402
import face_fit  # noqa: E402
import gear_fit  # noqa: E402
import item_convert as IC  # noqa: E402
import os_export as E  # noqa: E402
import test_os_convert  # noqa: E402

z = sfplugin.zs
u32 = lambda v: struct.pack("<I", v)       # noqa: E731
HDR = lambda t: struct.pack("<4sIII", t, 0, 0, 0) + bytes(8)       # noqa: E731
TCMP = struct.pack("<H", 12) + b"Meshes\\NW\\M" + b"\0"


def sf_esm(path):
    """Starfield.esm stand-in: the nightwear armor / addons (with a morph record) and the two body NPCs."""
    recs = [(b"ARMA", HDR(b"ARMA"), [(b"EDID", z("Nightwear_AA")), (b"BO64", (1 << 3).to_bytes(8, "little")),
                                     (b"MOD2", z("Clothes\\nw_m.nif")), (b"MOD3", z("Clothes\\nw_f.nif")),
                                     (b"MOD4", z("Clothes\\nw_1st.nif")), (b"NAM4", u32(0x4000)),
                                     (b"NAM6", u32(0x4000))], 0x1000),
            (b"ARMO", HDR(b"ARMO"), [(b"EDID", z(E.TEMPLATE_ARMOR)), (b"FULL", z("Nightwear")),
                                     (b"BO64", (1 << 3).to_bytes(8, "little")),
                                     (b"INDX", b"\0\0"), (b"MODL", u32(0x1000))], 0x2000),
            (b"OTFT", HDR(b"OTFT"), [(b"EDID", z("SomeOutfit")), (b"INAM", u32(0x2000))], 0x3000),
            (b"ARMA", HDR(b"ARMA"), [(b"EDID", z(E.SKIN_TEMPLATE_ADDON)), (b"BO64", (1 << 13).to_bytes(8, "little")),
                                     (b"MOD2", z("Clothes\\skin_m.nif")), (b"MOD3", z("Clothes\\skin_f.nif"))],
             0x1001),
            (b"MRPH", HDR(b"MRPH"), [(b"EDID", z("MORPH_NW")), (b"TCMP", TCMP), (b"MOBC", struct.pack("<II", 7, 2792))],
             0x4000)]
    for i, e in enumerate(face_fit.BODY_NPC):
        recs.append((b"NPC_", HDR(b"NPC_"), [(b"EDID", z(e)), (b"FULL", z(e)), (b"ACBS", bytes(14) + b"\x13\x6c" + bytes(4)),
                                             (b"TPLT", u32(0x5555)), (b"DOFT", u32(0x3000)), (b"CNTO", bytes(8))],
                     0x6000 + i))
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}))


def row(shape, sex, slots=(3, 5), skin=False, n=100, item="Cuirass"):
    nif = f"S2S\\Items\\{item}_{IC.TAG[sex]}\\{E.part_slug(shape)}.nif"
    return {"shape": shape, "nif": nif, "vertices": n, "slots": None if skin else list(slots), "skin": skin,
            "morph_folder": E.morph_folder(nif, shape)}


class IdMapTests(unittest.TestCase):
    def test_ids_kept_and_never_reused(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, IC.IDS)
            ids = IC.IdMap(p)
            a, b = ids("S2S_A"), ids("S2S_B")
            self.assertEqual((a, b), (0x01000800, 0x01000801))
            self.assertEqual(ids("S2S_A"), a)
            ids.save()
            again = IC.IdMap(p)
            self.assertEqual((again("S2S_B"), again("S2S_C")), (b, 0x01000802))
            seeded = IC.IdMap(os.path.join(d, "none.json"), seed=[("S2S_X", 0x01000900)])
            self.assertEqual((seeded("S2S_X"), seeded("S2S_Y")), (0x01000900, 0x01000901))   # plugin without map


class PairTests(unittest.TestCase):
    def test_pairs_by_skin_name_then_slots(self):
        male = [row("Cuirass", "male"), row("Boots", "male", (7,)), row("Cape", "male", (10,)),
                row("S2S_Skin", "male", skin=True)]
        female = [row("CUIRASS", "female"), row("BootsF", "female", (7,)), row("Belt", "female", (10,)),
                  row("S2S_Skin", "female", skin=True)]
        pairs, notes = IC.pair_parts(male, female)
        by = {p["key"]: p for p in pairs}
        self.assertTrue(by["S2S_Skin"]["skin"])
        self.assertEqual((by["S2S_Skin"]["male"]["shape"], by["S2S_Skin"]["female"]["shape"]), ("S2S_Skin",) * 2)
        self.assertEqual(by["Cuirass"]["female"]["shape"], "CUIRASS")                 # same name, any case
        self.assertEqual(by["Boots"]["female"]["shape"], "BootsF")                    # same slots
        self.assertEqual(by["Cape"]["female"]["shape"], "Belt")                       # same (spare) slot
        self.assertEqual(sorted(by), ["Boots", "Cape", "Cuirass", "S2S_Skin"])
        pairs, notes = IC.pair_parts([row("Cuirass", "male"), row("Cape", "male", (3, 5))],
                                     [row("Cuirass", "female"), row("Belt", "female", (11,))])
        by = {p["key"]: p for p in pairs}
        self.assertEqual((by["Cape_M"]["female"], by["Belt_F"]["male"]), (None, None))   # one sex each
        self.assertEqual(by["Cuirass"]["slots"], [3, 5])
        self.assertNotEqual(by["Cape_M"]["slots"], [3, 5])                            # moved off the cuirass' slots
        self.assertTrue(notes)


class RecordTests(unittest.TestCase):
    def records(self, d, ids=None):
        p = os.path.join(d, "Starfield.esm")
        sf_esm(p)
        ids = ids or IC.IdMap(os.path.join(d, IC.IDS))
        pairs, _n = IC.pair_parts([row("Cuirass", "male", n=120), row("S2S_Skin", "male", skin=True, n=50)],
                                  [row("Cuirass", "female", n=130), row("Belt", "female", (10,), n=20)])
        items = [{"edid": "Cuirass", "full": "Iron Cuirass", "pairs": pairs},
                 {"edid": "Boots", "full": "Boots", "pairs": IC.pair_parts([row("Boots", "male", (7,), item="Boots")],
                                                                           [row("Boots", "female", (7,),
                                                                                item="Boots")])[0]}]
        return E.item_records(p, items, [{"edid": "RalofOutfit", "items": ["Cuirass", "Boots", "Helmet"]}], ids,
                              template_vertices=2792), ids

    def test_both_sexes_in_one_addon(self):
        with tempfile.TemporaryDirectory() as d:
            recs, rep = self.records(d)[0]
        by = {sfplugin.edid(r[2]): r for r in recs}
        a = dict(by["S2S_Cuirass_Cuirass_AA"][2])
        self.assertEqual(a[b"MOD2"], z("S2S\\Items\\Cuirass_M\\Cuirass.nif"))       # male model
        self.assertEqual(a[b"MOD3"], z("S2S\\Items\\Cuirass_F\\Cuirass.nif"))       # female model
        self.assertEqual(a[b"MOD4"], z("Clothes\\nw_1st.nif"))                      # first person kept
        m, f = by["S2S_Cuirass_Cuirass_M_Morph"], by["S2S_Cuirass_Cuirass_F_Morph"]
        self.assertEqual((a[b"NAM4"], a[b"NAM6"]), (u32(m[3]), u32(f[3])))           # a morph per sex
        path = E.morph_folder("S2S\\Items\\Cuirass_F\\Cuirass.nif", "Cuirass").encode()
        self.assertEqual(dict(f[2])[b"TCMP"], struct.pack("<H", len(path) + 1) + path + b"\0")
        self.assertEqual((dict(m[2])[b"MOBC"], dict(f[2])[b"MOBC"]), (struct.pack("<II", 7, 120), struct.pack("<II", 7, 130)))
        belt = dict(by["S2S_Cuirass_Belt_F_AA"][2])
        self.assertNotIn(b"MOD2", belt)                                              # female only
        self.assertNotIn(b"NAM4", belt)
        self.assertEqual(belt[b"MOD3"], z("S2S\\Items\\Cuirass_F\\Belt.nif"))
        skin = dict(by["S2S_Cuirass_S2S_Skin_AA"][2])
        self.assertEqual(skin[b"MOD2"], z("S2S\\Items\\Cuirass_M\\S2S_Skin.nif"))
        self.assertNotIn(b"MOD3", skin)
        armo = by["S2S_Cuirass"][2]
        self.assertEqual(dict(armo)[b"FULL"], z("Iron Cuirass"))
        self.assertEqual([bytes(d_)[:4] for s, d_ in armo if s == b"MODL"],
                         [u32(by[k][3]) for k in ("S2S_Cuirass_S2S_Skin_AA", "S2S_Cuirass_Cuirass_AA",
                                                  "S2S_Cuirass_Belt_F_AA")])
        otft = dict(by["S2S_RalofOutfit"][2])
        self.assertEqual(otft[b"INAM"], u32(by["S2S_Cuirass"][3]) + u32(by["S2S_Boots"][3]))   # both items
        self.assertEqual(rep["outfits"][0]["missing"], ["Helmet"])
        part = next(p for p in rep["items"][0]["parts"] if p["key"] == "Belt_F")
        self.assertEqual(part["one_sex"], "female")

    def test_skin_piece_of_shoes_keeps_their_slot(self):
        """2026-11-09 (Orgnar): a skin piece on an item that does not cover the body takes the item's slots, not the
        vanilla skin addon's 13, which the shirt's skin piece holds."""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Starfield.esm")
            sf_esm(p)
            ids = IC.IdMap(os.path.join(d, IC.IDS))
            shoes = IC.pair_parts([row("Shoes", "male", (7,), item="Shoes"),
                                   row("S2S_Skin", "male", skin=True, item="Shoes")], [])[0]
            shirt = IC.pair_parts([row("Shirt", "male", (3, 5), item="Shirt"),
                                   row("S2S_Skin", "male", skin=True, item="Shirt")], [])[0]
            recs, rep = E.item_records(p, [{"edid": "Shoes", "pairs": shoes}, {"edid": "Shirt", "pairs": shirt}],
                                       [], ids, template_vertices=2792)
        by = {i["edid"]: i for i in rep["items"]}
        self.assertEqual(by["Shoes"]["slots"], [7])
        self.assertEqual(next(p_ for p_ in by["Shoes"]["parts"] if p_["key"] == "S2S_Skin")["slots"], [7])
        skin = next(p_ for p_ in by["Shirt"]["parts"] if p_["key"] == "S2S_Skin")
        self.assertNotEqual(skin["slots"], [3, 5])                    # the body item's skin keeps the skin addon's
        self.assertFalse(set(by["Shoes"]["slots"]) & set(by["Shirt"]["slots"]))

    def test_ids_stable_across_runs(self):
        with tempfile.TemporaryDirectory() as d:
            (recs, _r), ids = self.records(d)
            ids.save()
            (recs2, _r2), _ids = self.records(d, IC.IdMap(os.path.join(d, IC.IDS)))
        self.assertEqual({sfplugin.edid(r[2]): r[3] for r in recs}, {sfplugin.edid(r[2]): r[3] for r in recs2})


def stub_fit(rows_by):
    def fit(a, edid, sex, fit_args):
        rows = rows_by.get((edid, sex))
        return {"rows": rows} if rows is not None else {"error": "no worn armor meshes"}
    return fit


class MainTests(unittest.TestCase):
    def run_main(self, d, argv, rows_by):
        sky, sf = os.path.join(d, "Skyrim"), os.path.join(d, "SF")
        os.makedirs(sky, exist_ok=True)
        os.makedirs(os.path.join(sf, "Data"), exist_ok=True)
        if not os.path.isfile(os.path.join(sky, "Skyrim.esm")):
            test_os_convert.esm(os.path.join(sky, "Skyrim.esm"))
            sf_esm(os.path.join(sf, "Data", "Starfield.esm"))
        out = os.path.join(d, "out")
        with mock.patch.object(IC, "fit_item", stub_fit(rows_by)), \
                mock.patch.object(E, "template_model", lambda sf_data: ("mat", 2792)), \
                mock.patch.object(IC.bsa, "SkyrimArchives", lambda p: object()), \
                mock.patch("npc_records.skyrim_names", lambda sky: {}), mock.patch("builtins.print"):
            code = IC.main(["--skyrim-data", sky, "--starfield", sf, "--out", out, "--jobs", "1"] + argv)
        self.assertEqual(code, 0)
        recs = sfplugin.records(os.path.join(out, IC.PLUGIN), [b"ARMA", b"MRPH", b"ARMO", b"OTFT", b"NPC_"])
        return {sfplugin.edid(r[2]): r for r in recs}, out

    def test_outfit_items_and_test_npcs_then_rebuilds(self):
        rows_by = {("Cuirass", "male"): [row("Cuirass", "male"), row("S2S_Skin", "male", skin=True)],
                   ("Cuirass", "female"): [row("Cuirass", "female"), row("S2S_Skin", "female", skin=True)],
                   ("Boots", "male"): [row("Boots", "male", (7,), item="Boots")],
                   ("Boots", "female"): [row("Boots", "female", (7,), item="Boots")]}
        with tempfile.TemporaryDirectory() as d:
            by, out = self.run_main(d, ["--npc", "Ralof", "--test-npcs"], rows_by)
            otft = by["S2S_RalofOutfit"]
            self.assertEqual(dict(otft[2])[b"INAM"], u32(by["S2S_Cuirass"][3]) + u32(by["S2S_Boots"][3]))
            for tag in "MF":
                npc = dict(by[f"{IC.TEST_NPC}_{tag}"][2])
                self.assertEqual((npc[b"DOFT"], npc[b"SOFT"]), (u32(otft[3]),) * 2)    # wears the converted outfit
                self.assertNotIn(b"TPLT", npc)
                self.assertNotIn(b"CNTO", npc)
            first = {k: r[3] for k, r in by.items()}
            # the boots again, the cuirass now without its skin piece: the cuirass stays, the ids do not move
            rows_by[("Boots", "male")] = [row("Boots", "male", (7,), n=300, item="Boots")]
            by2, _o = self.run_main(d, ["--armor", "Boots"], rows_by)
            self.assertEqual({k: r[3] for k, r in by2.items()}, first)
            rows_by[("Cuirass", "male")] = [row("Cuirass", "male")]
            rows_by[("Cuirass", "female")] = [row("Cuirass", "female")]
            by3, _o = self.run_main(d, ["--armor", "Cuirass"], rows_by)
            self.assertNotIn("S2S_Cuirass_S2S_Skin_AA", by3)                          # its old part dropped
            self.assertEqual(by3["S2S_Cuirass"][3], first["S2S_Cuirass"])
            self.assertIn("S2S_RalofOutfit", by3)
            with open(os.path.join(out, IC.IDS), encoding="utf-8") as fh:
                ids = json.load(fh)
            self.assertIn("S2S_Cuirass_S2S_Skin_AA", ids["ids"])                        # id stays reserved
            by4, _o = self.run_main(d, ["--armor", "Boots", "--replace-all"], rows_by)
            self.assertNotIn("S2S_Cuirass", by4)

    def test_one_sex_failing_leaves_the_other(self):
        rows_by = {("Boots", "male"): [row("Boots", "male", (7,), item="Boots")]}
        with tempfile.TemporaryDirectory() as d:
            by, out = self.run_main(d, ["--armor", "Boots"], rows_by)
            with open(os.path.join(out, "item_convert.json"), encoding="utf-8") as fh:
                rep = json.load(fh)
        a = dict(by["S2S_Boots_Boots_M_AA"][2])
        self.assertIn(b"MOD2", a)
        self.assertNotIn(b"MOD3", a)
        self.assertEqual(rep["items"]["Boots"]["fits"]["female"]["error"], "no worn armor meshes")


class ReuseTests(unittest.TestCase):
    def test_unchanged_fits_reused_shared_outfit_once(self):
        """2026-11-12 (owner: one conversion per outfit, whoever wears it; done steps not redone): two NPCs with the
        same Skyrim outfit fit its items once per sex; a later run reuses those fits (same records and ids), --refit
        or other --fit-args fit again."""
        rows_by = {("Cuirass", s): [row("Cuirass", s)] for s in IC.SEXES}
        rows_by.update({("Boots", s): [row("Boots", s, (7,), item="Boots")] for s in IC.SEXES})
        calls = []

        def fit(a, edid, sex, fit_args):
            calls.append((edid, sex))
            name = f"Items\\{edid}_{IC.TAG[sex]}"
            os.makedirs(os.path.join(a.out, "_staging"), exist_ok=True)
            with open(IC.stage_report(a.out, name), "w", encoding="utf-8") as fh:
                json.dump({"records": {"stage": rows_by[(edid, sex)]}, "meshes": []}, fh)
            return {"rows": rows_by[(edid, sex)]}

        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(IC, "fit_item", fit):
                run = lambda argv: self.run_plain(d, argv)                              # noqa: E731
                by, _o = run(["--npc", "Ralof", "--npc", "Ralof"])
                self.assertEqual(sorted(calls), sorted((e, s) for e in ("Cuirass", "Boots") for s in IC.SEXES))
                first = {k: r[3] for k, r in by.items()}
                calls.clear()
                by2, _o = run(["--npc", "Ralof"])
                self.assertEqual(calls, [])                                           # nothing fitted again
                self.assertEqual({k: r[3] for k, r in by2.items()}, first)
                # 2026-11-20 (owner: male outfits do not change): --refit and other --fit-args refit the female
                # versions; the staged male ones are kept unless --refit-male
                run(["--npc", "Ralof", "--refit"])
                self.assertEqual(sorted(calls), [("Boots", "female"), ("Cuirass", "female")])
                calls.clear()
                run(["--npc", "Ralof", "--refit", "--refit-male"])
                self.assertEqual(len(calls), 4)
                calls.clear()
                run(["--armor", "Boots", "--fit-args=--conform"])
                self.assertEqual(calls, [("Boots", "female")])
                calls.clear()
                run(["--armor", "Boots", "--fit-args=--conform", "--refit-male"])
                self.assertEqual(calls, [("Boots", "male")])            # the female one already fitted with it

    def test_reuse_staged_and_stopped_runs(self):
        """2026-11-12 (owner: hours of refitting outfits converted before): each finished fit is saved as it ends,
        so a stopped run keeps it; --reuse-staged takes finished stage reports on disk without the cache, but not a
        fit whose files are newer than its report (stopped part-way)."""
        rows_by = {("Cuirass", s): [row("Cuirass", s)] for s in IC.SEXES}
        rows_by.update({("Boots", s): [row("Boots", s, (7,), item="Boots")] for s in IC.SEXES})
        calls = []

        def fit(a, edid, sex, fit_args):
            if edid == "Boots" and stop[0]:
                raise KeyboardInterrupt
            calls.append((edid, sex))
            os.makedirs(os.path.join(a.out, "_staging"), exist_ok=True)
            with open(IC.stage_report(a.out, f"Items\\{edid}_{IC.TAG[sex]}"), "w", encoding="utf-8") as fh:
                json.dump({"records": {"stage": rows_by[(edid, sex)]}, "meshes": []}, fh)
            return {"rows": rows_by[(edid, sex)]}
        stop = [True]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(IC, "fit_item", fit):
            with self.assertRaises(KeyboardInterrupt):
                self.run_plain(d, ["--npc", "Ralof"])                     # stopped at the boots
            with open(os.path.join(d, "out", IC.FIT_CACHE), encoding="utf-8") as fh:
                self.assertEqual(sorted(json.load(fh)), ["Items\\Cuirass_F", "Items\\Cuirass_M"])
            stop[0] = False
            calls.clear()
            self.run_plain(d, ["--npc", "Ralof"])
            self.assertEqual(sorted(calls), [("Boots", "female"), ("Boots", "male")])
            # no cache (fits from before it existed): --reuse-staged takes the reports; one stopped part-way is fitted
            os.remove(os.path.join(d, "out", IC.FIT_CACHE))
            part = os.path.join(d, "out", "meshes", "S2S", "Items", "Boots_M")
            os.makedirs(part, exist_ok=True)
            newer = os.path.join(part, "Boots.nif")
            with open(newer, "wb") as fh:
                fh.write(b"half")
            t = os.path.getmtime(IC.stage_report(os.path.join(d, "out"), "Items\\Boots_M")) + 60
            os.utime(newer, (t, t))
            calls.clear()
            self.run_plain(d, ["--npc", "Ralof", "--reuse-staged"])
            self.assertEqual(calls, [("Boots", "male")])

    def run_plain(self, d, argv):
        sky, sf = os.path.join(d, "Skyrim"), os.path.join(d, "SF")
        os.makedirs(sky, exist_ok=True)
        os.makedirs(os.path.join(sf, "Data"), exist_ok=True)
        if not os.path.isfile(os.path.join(sky, "Skyrim.esm")):
            test_os_convert.esm(os.path.join(sky, "Skyrim.esm"))
            sf_esm(os.path.join(sf, "Data", "Starfield.esm"))
        out = os.path.join(d, "out")
        with mock.patch.object(E, "template_model", lambda sf_data: ("mat", 2792)), \
                mock.patch.object(IC.bsa, "SkyrimArchives", lambda p: object()), \
                mock.patch("npc_records.skyrim_names", lambda sky: {}), mock.patch("builtins.print"), \
                mock.patch("hair_pack.pack", lambda *x, **k: None):
            if "--jobs" not in argv:
                argv = ["--jobs", "1"] + list(argv)        # the stubs here live in this process only
            self.assertEqual(IC.main(["--skyrim-data", sky, "--starfield", sf, "--out", out] + argv), 0)
        recs = sfplugin.records(os.path.join(out, IC.PLUGIN), [b"ARMA", b"MRPH", b"ARMO", b"OTFT", b"NPC_"])
        return {sfplugin.edid(r[2]): r for r in recs}, out


def parallel_fit(a, edid, sex, fit_args):
    """A fit stub child processes can import (ParallelTests): rows from _stub_rows.json in --out, a stage report and
    a staged texture every fit of the item writes (the male and female versions share their textures)."""
    import time
    with open(os.path.join(a.out, "_stub_rows.json"), encoding="utf-8") as fh:
        rows = json.load(fh).get(f"{edid}|{sex}")
    if rows is None:
        return {"error": "no worn armor meshes"}
    print(f"fitting {edid} ({sex})")                    # into the fit's own log
    from fo4sf import pipeline
    tex = os.path.join(a.out, "_staging", "textures", "s2s", f"{edid}_color.dds")
    os.makedirs(os.path.dirname(tex), exist_ok=True)
    for _ in range(20):
        pipeline.publish(tex, edid.encode() * 1000)
    time.sleep(0.05)
    with open(IC.stage_report(a.out, f"Items\\{edid}_{IC.TAG[sex]}"), "w", encoding="utf-8") as fh:
        json.dump({"records": {"stage": rows}, "meshes": []}, fh)
    return {"rows": rows}


class ParallelTests(unittest.TestCase):
    """2026-11-30 (owner: a city's outfits took 1.5 hours, one fit after another): --jobs fits in separate processes;
    the plugin, ids and cache come out the same as one after another."""

    def run_jobs(self, d, jobs, extra=()):
        rows_by = {f"Cuirass|{s}": [row("Cuirass", s), row("S2S_Skin", s, skin=True)] for s in IC.SEXES}
        rows_by.update({f"Boots|{s}": [row("Boots", s, (7,), item="Boots")] for s in IC.SEXES})
        out = os.path.join(d, "out")
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "_stub_rows.json"), "w", encoding="utf-8") as fh:
            json.dump(rows_by, fh)
        with mock.patch.object(IC, "fit_item", parallel_fit):
            by, out = ReuseTests.run_plain(self, d, ["--npc", "Ralof", "--jobs", str(jobs)] + list(extra))
        with open(os.path.join(out, IC.PLUGIN), "rb") as fh:
            plugin = fh.read()
        with open(os.path.join(out, IC.FIT_CACHE), encoding="utf-8") as fh:
            cache = json.load(fh)
        return by, plugin, cache, out

    def test_parallel_same_as_one_after_another(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            by1, plugin1, cache1, _o = self.run_jobs(d1, 1)
            by2, plugin2, cache2, out2 = self.run_jobs(d2, 2)
            self.assertEqual(plugin1, plugin2)                       # same records, same ids, same order
            self.assertEqual(cache1, cache2)
            self.assertEqual(sorted(os.listdir(os.path.join(out2, "_logs"))),
                             sorted(f"{e}_{t}.log" for e in ("Cuirass", "Boots") for t in "MF"))
            with open(os.path.join(out2, "_logs", "Boots_F.log"), encoding="utf-8") as fh:
                self.assertIn("fitting Boots (female)", fh.read())
            tex = os.path.join(out2, "_staging", "textures", "s2s", "Cuirass_color.dds")
            with open(tex, "rb") as fh:
                self.assertEqual(fh.read(), b"Cuirass" * 1000)      # written whole by both sexes' fits
            self.assertEqual([f for f in os.listdir(os.path.dirname(tex)) if f.endswith(".tmp")], [])
            # a second parallel run reuses all four
            calls = []
            with mock.patch.object(IC, "fit_parallel", lambda *x, **k: calls.append(x) or {}):
                self.run_jobs(d2, 2)
            self.assertEqual(calls, [])

    def test_auto_jobs(self):
        self.assertEqual(IC.auto_jobs(1), 1)
        self.assertEqual(IC.auto_jobs(4), 1)
        self.assertEqual(IC.auto_jobs(12), 3)
        self.assertEqual(IC.auto_jobs(32), IC.JOBS_MAX)


class PublishTests(unittest.TestCase):
    def test_whole_files_and_retry(self):
        from fo4sf import pipeline
        with tempfile.TemporaryDirectory() as d:
            dst = os.path.join(d, "a.dds")
            pipeline.publish(dst, b"one")
            src = os.path.join(d, "src.dds")
            with open(src, "wb") as fh:
                fh.write(b"two")
            os.utime(src, (1_000_000_000, 1_000_000_000))
            pipeline.publish(dst, src=src)                             # as shutil.copy2: times kept
            with open(dst, "rb") as fh:
                self.assertEqual(fh.read(), b"two")
            self.assertEqual(int(os.path.getmtime(dst)), 1_000_000_000)
            real, fails = os.replace, [2]

            def flaky(a_, b_):
                if fails[0]:
                    fails[0] -= 1
                    raise PermissionError("in use")
                real(a_, b_)
            with mock.patch("os.replace", flaky):
                pipeline.publish_text(dst, "three\n")
            with open(dst, "rb") as fh:
                self.assertEqual(fh.read(), b"three\n")
            self.assertEqual(sorted(os.listdir(d)), ["a.dds", "src.dds"])


class FaceFitLookupTests(unittest.TestCase):
    def test_npc_wears_its_converted_skyrim_outfit(self):
        sky_otft = {0x930: "RalofOutfit"}
        items = {"s2s_ralofoutfit": 0x02000805}
        self.assertEqual(face_fit.npc_item_outfit({"edid": "Ralof", "outfit": 0x930}, sky_otft, items),
                         (0x02000805, "RalofOutfit"))
        fid, why = face_fit.npc_item_outfit({"edid": "Hadvar", "outfit": 0x931}, sky_otft, items)
        self.assertIsNone(fid)
        self.assertIn("no default outfit", why)
        fid, why = face_fit.npc_item_outfit({"edid": "Ralof", "outfit": 0x930}, sky_otft, {})
        self.assertIn("item_convert.py --npc Ralof", why)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, IC.PLUGIN)
            with open(p, "wb") as fh:
                fh.write(sfplugin.build([(b"OTFT", HDR(b"OTFT"), [(b"EDID", z("S2S_RalofOutfit")), (b"INAM", b"")],
                                          0x01000805)], {"hedr_version": 0.96, "form_version": 555}))
            self.assertEqual(face_fit.item_outfits(p, 3), {"s2s_ralofoutfit": 0x03000805})


class GearFitStageTests(unittest.TestCase):
    def test_stage_writes_parts_and_no_plugin(self):
        import numpy as np
        from fo4sf import skyrimhair
        import test_os_export
        sh = skyrimhair.HairShape(b"Dress", np.array([[0, 0, 1.0], [0.1, 0, 1.0], [0, 0.1, 1.0]]),
                                  np.tile([0, 0, 1.0], (3, 1)), np.tile([1.0, 0, 0], (3, 1)), [(0.0, 0.0)] * 3,
                                  [(0, 1, 2)], [[("C_Chest", 1.0)]] * 3, -1, -1, -1, colors=[(255, 255, 255, 255)] * 3)
        rep = {"_body_pts": np.zeros((3, 3)), "joint_rms_m": 0.01, "global_scale": 1.0, "body": {},
               "shapes": {"Dress": {"not_finite": 0, "far_outside": 0, "vertices": 3, "skin_piece": False,
                                    "pushed_out": 0, "max_body_shift_mm": 0.0, "bones": ["C_Chest"],
                                    "box_m": [[0, 0, 1], [0.1, 0.1, 1]], "unweighted": 0}}}
        mesh = {"armor": "ClothesFarmClothes03", "addon": "AA", "slots": [32], "mesh": "meshes\\dress_1.nif"}
        fake = mock.Mock()
        fake._read = lambda p: b"nif"
        with tempfile.TemporaryDirectory() as d:
            sf_esm(os.path.join(d, "Starfield.esm"))
            out = os.path.join(d, "out")
            with mock.patch.object(gear_fit.skyrimarmor, "read_armor", lambda esm: {"armo": {}, "arma": {}}), \
                    mock.patch.object(gear_fit, "armor_by_edid", lambda inv, e: ([1], [])), \
                    mock.patch.object(gear_fit.os_convert, "worn_meshes",
                                      lambda inv, fids, race, female: [dict(mesh, female=female)]), \
                    mock.patch.object(gear_fit.bsa, "SkyrimArchives", lambda p: fake), \
                    mock.patch.object(gear_fit, "shape_textures", lambda gb: {}), \
                    mock.patch.object(gear_fit, "double_sided_shapes", lambda gb: set()), \
                    mock.patch.object(gear_fit, "slots_by_shape", lambda gb, m: {"Dress": [3, 5]}), \
                    mock.patch.object(gear_fit, "run", lambda *a_, **k: ([sh], {"C_Chest": test_os_export.SKIN["binds"][0]},
                                                                         dict(rep))), \
                    mock.patch.object(gear_fit.os_export, "template_model", lambda sf_data: ("mat", None)), \
                    mock.patch("builtins.print"):
                code = gear_fit.main(["--skyrim-data", d, "--starfield", d, "--armor", "ClothesFarmClothes03",
                                      "--sex", "female", "--name", "Items\\ClothesFarmClothes03_F", "--out", out,
                                      "--stage", "--no-textures", "--no-morphs"])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.isfile(os.path.join(out, "meshes", "S2S", "Items", "ClothesFarmClothes03_F",
                                                        "Dress.nif")))
            self.assertFalse(os.path.exists(os.path.join(out, E.PLUGIN)))                  # no records
            with open(IC.stage_report(out, "Items\\ClothesFarmClothes03_F"), encoding="utf-8") as fh:
                got = json.load(fh)
        self.assertEqual((got["sex"], got["race"]), ("female", "NordRace"))
        st = got["records"]["stage"]
        self.assertEqual([(r["shape"], r["nif"], r["slots"]) for r in st],
                         [("Dress", "S2S\\Items\\ClothesFarmClothes03_F\\Dress.nif", [3, 5])])
        self.assertEqual(st[0]["morph_folder"], E.morph_folder(st[0]["nif"], "Dress"))


class GearFitArgsTests(unittest.TestCase):
    def test_sex_mode_needs_armor_and_stage_refuses_record_tests(self):
        base = ["--skyrim-data", "x", "--starfield", "y", "--name", "n", "--out", tempfile.gettempdir()]
        with mock.patch("sys.stderr"):
            with self.assertRaises(SystemExit):
                gear_fit.main(base + ["--sex", "male"])                                   # no --armor
            with self.assertRaises(SystemExit):
                gear_fit.main(base)                                                        # neither --npc nor --sex
            with self.assertRaises(SystemExit):
                gear_fit.main(base + ["--sex", "male", "--armor", "A", "--stage", "--one-nif"])
        self.assertEqual(os.path.basename(IC.stage_report("o", "Items\\Boots_M")), "gear_fit_Items_Boots_M.json")




class FemaleOnlyVersionTests(unittest.TestCase):
    def test_female_change_keeps_male_fits(self):
        """2026-11-19 (owner: male outfits are not to change at all): a female-only fit change (the 12 mm shoulder gap)
        bumps gearfit.FEMALE_FIT_VERSION, which only the female key carries; the male key is the one cached before."""
        import hashlib
        import types
        from fo4sf import gearfit
        a = types.SimpleNamespace(race="NordRace", helmets=False)
        before = hashlib.sha1(repr(("clothesfarmclothes02", "male", "NordRace", False, [], IC.FIT_VERSION,
                                    gearfit.FIT_VERSION, gear_fit.FIT_VERSION)).encode()).hexdigest()
        self.assertEqual(IC.fit_key(a, "ClothesFarmClothes02", "male", []), before)
        f = IC.fit_key(a, "ClothesFarmClothes02", "female", [])
        with mock.patch.object(gearfit, "FEMALE_FIT_VERSION", gearfit.FEMALE_FIT_VERSION + 1):
            self.assertNotEqual(IC.fit_key(a, "ClothesFarmClothes02", "female", []), f)
            self.assertEqual(IC.fit_key(a, "ClothesFarmClothes02", "male", []), before)

if __name__ == "__main__":
    unittest.main()


def esm_with_helmet(path):
    """test_os_convert's Skyrim.esm with an iron helmet (slots 30 + 31, both sexes' models) in Ralof's outfit."""
    test_os_convert.esm(path)
    recs = [(t, HDR(t), list(s), fid) for t, _h, s, fid in sfplugin.records(path, [b"RACE", b"ARMA", b"ARMO", b"LVLI",
                                                                                    b"OTFT", b"NPC_"])]
    recs = [(t, h, sfplugin.edit(s, {b"INAM": u32(0x910) + u32(0x920) + u32(0x913)}) if sfplugin.edid(s) ==
             "RalofOutfit" else s, fid) for t, h, s, fid in recs]
    recs += [(b"ARMA", HDR(b"ARMA"), [(b"EDID", z("HelmetAA")), (b"BODT", u32(0b11) + bytes(4) + u32(0)),
                                      (b"RNAM", u32(0x13746)), (b"MOD2", z("armor\\helmet_m.nif")),
                                      (b"MOD3", z("armor\\helmet_f.nif"))], 0x903),
             (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("IronHelmet")), (b"BODT", u32(0b11) + bytes(4) + u32(0)),
                                      (b"MODL", u32(0x903))], 0x913)]
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(recs, {"hedr_version": 1.7, "form_version": 44}))


def esm_with_hood(path):
    """test_os_convert's Skyrim.esm with a Nord hood addon (slots 30 + 31) on the cuirass (a hooded robe's two
    addons) and an iron helmet in Ralof's inventory only (CNTO), not his outfit."""
    test_os_convert.esm(path)
    recs = [(t, HDR(t), list(s), fid) for t, _h, s, fid in sfplugin.records(path, [b"RACE", b"ARMA", b"ARMO", b"LVLI",
                                                                                    b"OTFT", b"NPC_"])]
    out = []
    for t, h, s_, fid in recs:
        if sfplugin.edid(s_) == "Cuirass":
            s_ = s_ + [(b"MODL", u32(0x904))]
        if sfplugin.edid(s_) == "Ralof":
            s_ = s_ + [(b"CNTO", u32(0x913) + struct.pack("<i", 1))]
        out.append((t, h, s_, fid))
    out += [(b"ARMA", HDR(b"ARMA"), [(b"EDID", z("HoodAA")), (b"BODT", u32(0b11) + bytes(4) + u32(0)),
                                     (b"RNAM", u32(0x13746)), (b"MOD2", z("clothes\\hood_m.nif")),
                                     (b"MOD3", z("clothes\\hood_f.nif"))], 0x904),
            (b"ARMA", HDR(b"ARMA"), [(b"EDID", z("HelmetAA")), (b"BODT", u32(0b11) + bytes(4) + u32(0)),
                                     (b"RNAM", u32(0x13746)), (b"MOD2", z("armor\\helmet_m.nif"))], 0x903),
            (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("IronHelmet")), (b"BODT", u32(0b11) + bytes(4) + u32(0)),
                                     (b"MODL", u32(0x903))], 0x913)]
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(out, {"hedr_version": 1.7, "form_version": 44}))


class HeadGearTests(unittest.TestCase):
    """Owner 2026-12-06: "give the converted NPCs their helmets and hats, if they have one in their Skyrim outfit"."""

    skyrim_esm = staticmethod(esm_with_helmet)

    def run_main(self, d, argv, rows_by, made, printed=None):
        import helmet_pack
        import test_helmet_pack

        class FakeHeadGear(helmet_pack.HeadGear):           # the records are real, the models stand-ins
            def __init__(self, *a_, **k):
                self.armo_t, self.arma_t = test_helmet_pack.template_records()
                made.append(k.get("out_dir"))

            def convert(self, inv, fid, addon=None):
                item = inv["armo"][fid]
                return ({"skyrim": item["edid"], "slots": item["slots"], "hair": "hide",
                         **({"addon": inv["arma"][addon]["edid"]} if addon is not None else {}),
                         "sexes": {"male": {"ok": True}, "female": {"ok": True}}},
                        {False: f"{IC.HEAD_DIR}\\x_m.nif", True: f"{IC.HEAD_DIR}\\x_f.nif"})
        sky, sf = os.path.join(d, "Skyrim"), os.path.join(d, "SF")
        os.makedirs(os.path.join(sf, "Data"), exist_ok=True)
        os.makedirs(sky, exist_ok=True)
        if not os.path.isfile(os.path.join(sky, "Skyrim.esm")):
            self.skyrim_esm(os.path.join(sky, "Skyrim.esm"))
            sf_esm(os.path.join(sf, "Data", "Starfield.esm"))
        out = os.path.join(d, "out")
        with mock.patch.object(IC, "fit_item", stub_fit(rows_by)), \
                mock.patch.object(helmet_pack, "HeadGear", FakeHeadGear), \
                mock.patch.object(E, "template_model", lambda sf_data: ("mat", 2792)), \
                mock.patch.object(IC.bsa, "SkyrimArchives", lambda p: object()), \
                mock.patch("npc_records.skyrim_names", lambda sky: {}), \
                mock.patch("builtins.print", lambda *x, **k: (printed if printed is not None else []).append(
                    " ".join(map(str, x)))):
            self.assertEqual(IC.main(["--skyrim-data", sky, "--starfield", sf, "--out", out, "--jobs", "1"] + argv),
                             0)
        recs = sfplugin.records(os.path.join(out, IC.PLUGIN), [b"ARMA", b"ARMO", b"OTFT"])
        return {sfplugin.edid(r[2]): r for r in recs}

    def test_outfits_get_their_helmet(self):
        rows_by = {("Cuirass", s): [row("Cuirass", s)] for s in IC.SEXES}
        rows_by.update({("Boots", s): [row("Boots", s, (7,), item="Boots")] for s in IC.SEXES})
        made = []
        with tempfile.TemporaryDirectory() as d:
            before = self.run_main(d, ["--npc", "Ralof", "--no-head-gear"], rows_by, made)
            self.assertNotIn("S2S_IronHelmet", before)              # as the outfits so far: no head gear
            self.assertEqual(made, [])
            # the owner's next run: every outfit already converted, rebuilt with its head gear
            after = self.run_main(d, ["--all-outfits"], rows_by, made)
            self.assertEqual(made, [IC.HEAD_DIR])
            otft = after["S2S_RalofOutfit"]
            self.assertEqual(otft[3], before["S2S_RalofOutfit"][3])                     # the NPCs' outfit id kept
            helmet, addon = after["S2S_IronHelmet"], after["S2S_IronHelmet_Head_AA"]
            inam = dict(otft[2])[b"INAM"]
            self.assertIn(u32(helmet[3]), [inam[i:i + 4] for i in range(0, len(inam), 4)])
            self.assertIn((b"MODL", u32(addon[3])), [(s_, bytes(v)) for s_, v in helmet[2]])
            a = dict(addon[2])
            self.assertEqual((a[b"MOD2"], a[b"MOD3"]), (z(f"{IC.HEAD_DIR}\\x_m.nif"), z(f"{IC.HEAD_DIR}\\x_f.nif")))
            self.assertEqual(struct.unpack_from("<Q", bytes(a[b"BO64"]))[0], 0x11)       # Hat + Hide Hair
            again = self.run_main(d, ["--all-outfits"], rows_by, made)
            self.assertEqual({k: r[3] for k, r in again.items()}, {k: r[3] for k, r in after.items()})

    def test_converted_outfits_adults_and_children_apart(self):
        child_race = 0x2AABCD
        with tempfile.TemporaryDirectory() as d:
            sf = os.path.join(d, "Starfield.esm")
            with open(sf, "wb") as fh:
                fh.write(sfplugin.build([(b"RACE", HDR(b"RACE"), [(b"EDID", z("ChildRace"))], child_race)],
                                        {"hedr_version": 0.96, "form_version": 555}))
            p = os.path.join(d, IC.PLUGIN)
            recs = [(b"ARMA", HDR(b"ARMA"), [(b"EDID", z("S2S_Kid_AA")), (b"RNAM", u32(child_race))], 0x1000800),
                    (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("S2S_Kid")), (b"MODL", u32(0x1000800))], 0x1000801),
                    (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("S2S_Coat")), (b"RNAM", u32(0x13746))], 0x1000802),
                    (b"OTFT", HDR(b"OTFT"), [(b"EDID", z("S2S_KidOutfit")), (b"INAM", u32(0x1000801))], 0x1000803),
                    (b"OTFT", HDR(b"OTFT"), [(b"EDID", z("S2S_GuardOutfit")), (b"INAM", u32(0x1000802))], 0x1000804),
                    (b"OTFT", HDR(b"OTFT"), [(b"EDID", z(f"{IC.TEST_NPC}_Outfit")), (b"INAM", u32(0x1000802))],
                     0x1000805)]
            with open(p, "wb") as fh:
                fh.write(sfplugin.build(recs, {"hedr_version": 0.96, "form_version": 555}, masters=["Starfield.esm"]))
            self.assertEqual(IC.converted_outfits(p, sf, child=False), ["GuardOutfit"])
            self.assertEqual(IC.converted_outfits(p, sf, child=True), ["KidOutfit"])
            self.assertEqual(IC.converted_outfits(os.path.join(d, "none.esm"), sf, child=False), [])


class HoodTests(HeadGearTests):
    """Owner 2026-12-06: "farengar and heimskr arent wearing their hoods" (Balgruuf's circlet was there)."""
    skyrim_esm = staticmethod(esm_with_hood)
    test_outfits_get_their_helmet = None
    test_converted_outfits_adults_and_children_apart = None

    def test_hooded_robe_keeps_its_hood_and_inventory_head_gear_is_named(self):
        rows_by = {("Cuirass", s): [row("Cuirass", s)] for s in IC.SEXES}
        rows_by.update({("Boots", s): [row("Boots", s, (7,), item="Boots")] for s in IC.SEXES})
        made, printed = [], []
        with tempfile.TemporaryDirectory() as d:
            by = self.run_main(d, ["--npc", "Ralof"], rows_by, made, printed)
        hood = by["S2S_Cuirass_Head_AA"]
        a = dict(hood[2])
        self.assertEqual((a[b"MOD2"], a[b"MOD3"]), (z(f"{IC.HEAD_DIR}\\x_m.nif"), z(f"{IC.HEAD_DIR}\\x_f.nif")))
        self.assertEqual(struct.unpack_from("<Q", bytes(a[b"BO64"]))[0], 0x11)
        armo = by["S2S_Cuirass"]
        modl = [bytes(v)[:4] for s_, v in armo[2] if s_ == b"MODL"]
        self.assertIn(u32(hood[3]), modl)                                   # the robe's own item carries its hood
        self.assertIn(u32(by["S2S_Cuirass_Cuirass_AA"][3]), modl)           # and its fitted part
        bits = struct.unpack_from("<Q", bytes(dict(armo[2])[b"BO64"]))[0]
        self.assertTrue(bits & 0x11 == 0x11 and bits & (1 << 3))            # hat + hide hair + its body slot
        self.assertNotIn("S2S_IronHelmet", by)                              # not in the outfit: not converted...
        self.assertTrue(any("Ralof: carries head gear IronHelmet" in p for p in printed))     # ...but named


def esm_with_hidden_hats(path):
    """test_os_convert's Skyrim.esm with a hat (slot 31) that no outfit gives directly: Hadvar's outfit gets a list
    of boots-or-hat (boots taken), Ralof carries a list holding the hat in his inventory (CNTO)."""
    test_os_convert.esm(path)
    recs = [(t, HDR(t), list(s), fid) for t, _h, s, fid in sfplugin.records(path, [b"RACE", b"ARMA", b"ARMO", b"LVLI",
                                                                                    b"OTFT", b"NPC_"])]
    out = []
    for t, h, s_, fid in recs:
        if sfplugin.edid(s_) == "HadvarOutfit":
            s_ = sfplugin.edit(s_, {b"INAM": u32(0x910) + u32(0x922)})
        if sfplugin.edid(s_) == "Ralof":
            s_ = s_ + [(b"CNTO", u32(0x923) + struct.pack("<i", 1))]
        out.append((t, h, s_, fid))
    out += [(b"ARMA", HDR(b"ARMA"), [(b"EDID", z("HatAA")), (b"BODT", u32(1 << 1) + bytes(4) + u32(0)),
                                     (b"RNAM", u32(0x13746)), (b"MOD2", z("clothes\\hat.nif"))], 0x905),
            (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("FarmHat")), (b"BODT", u32(1 << 1) + bytes(4) + u32(0)),
                                     (b"MODL", u32(0x905))], 0x914),
            (b"LVLI", HDR(b"LVLI"), [(b"EDID", z("LItemBootsOrHat")),
                                     (b"LVLO", struct.pack("<HHIHH", 1, 0, 0x911, 1, 0)),
                                     (b"LVLO", struct.pack("<HHIHH", 1, 0, 0x914, 1, 0))], 0x922),
            (b"LVLI", HDR(b"LVLI"), [(b"EDID", z("LItemHat")),
                                     (b"LVLO", struct.pack("<HHIHH", 1, 0, 0x914, 1, 0))], 0x923)]
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(out, {"hedr_version": 1.7, "form_version": 44}))


class HiddenHeadGearTests(unittest.TestCase):
    """Owner 2026-12-06: "i know olava and Fralia wear something on their head that isn't showing": the run names
    head gear an outfit conversion leaves out, and suggests EditorIDs for a mistyped --npc."""

    def test_dry_run_names_the_hats_it_leaves_out(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            sky = os.path.join(d, "sky")
            os.makedirs(sky)
            esm_with_hidden_hats(os.path.join(sky, "Skyrim.esm"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                IC.main(["--skyrim-data", sky, "--starfield", os.path.join(d, "sf"), "--out", os.path.join(d, "out"),
                         "--npc", "Hadvar", "--npc", "Ralof", "--npc", "Hadvr", "--dry-run"])
        text = buf.getvalue()
        self.assertIn("Hadvr: no NPC with this EditorID (like it: Hadvar)", text)
        self.assertIn("Ralof: carries head gear FarmHat (slots [31]) in its inventory", text)       # through a list
        self.assertIn("outfit HadvarOutfit: its leveled list LItemBootsOrHat may also give head gear FarmHat", text)
        self.assertNotIn("outfit RalofOutfit: its leveled list", text)
        self.assertIn("outfit HadvarOutfit: 2 items, worn by Hadvar: Cuirass (slots [32]), Boots (slots [37])", text)
        self.assertIn("Ralof: 1 armor items in its inventory, head gear: FarmHat (slots [31])", text)
        self.assertFalse(os.path.exists(os.path.join(d, "out")))

    def test_near_edids(self):
        import os_convert
        names = ["FarengarSecretFire", "Farkas", "OlavaTheFeeble", "FraliaGrayMane", "Hadvar"]
        self.assertEqual(os_convert.near_edids(names, "Farengar"), ["FarengarSecretFire"])
        self.assertEqual(os_convert.near_edids(names, "olava"), ["OlavaTheFeeble"])
        self.assertIn("FraliaGrayMane", os_convert.near_edids(names, "FraliaGreyMane"))     # a close spelling
        self.assertEqual(os_convert.near_edids(names, "Nobody"), [])


class SitLinesTests(unittest.TestCase):
    """Owner 2026-12-14: thighs through the armour of seated NPCs; the run lists each fit's sitting check."""

    def test_worst_first_and_old_fits_counted(self):
        reps = {("Skirt", "female"): {"sit_check": {"pose": "seated", "checked": 900, "through": 120, "on_top": 80,
                                                   "deepest_mm": 21.0, "where": {"L_Thigh": 100}}},
                ("Boots", "female"): {"sit_check": {"pose": "seated", "checked": 50, "through": 3, "on_top": 0,
                                                   "deepest_mm": 1.0, "where": {"L_Calf": 3}}},
                ("Gloves", "female"): {"sit_check": None},
                ("Skirt", "male"): {}}
        with tempfile.TemporaryDirectory() as d:
            for (e, sex), r in reps.items():
                with open(IC.stage_report(d, f"Items\\{e}_{IC.TAG[sex]}"), "w", encoding="utf-8") as fh:
                    json.dump(r, fh)
            lines = IC.sit_lines(d, ["Boots", "Skirt", "Gloves", "Missing"], ["male", "female"])
        self.assertTrue(lines[0].startswith("Skirt (female): sitting check"))
        self.assertIn("80 on top of the thighs", lines[0])
        self.assertTrue(lines[1].startswith("Boots (female)"))
        self.assertEqual(lines[-1], "1 fits made before the sitting check (--refit, --refit-male to check them)")
        self.assertEqual(len(lines), 3)
