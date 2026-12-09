"""Batch interior export: one read of Skyrim.esm for many cells, cells picked by name / regex / load-door distance,
load doors linked inside the batch, one shared model list (synthetic plugin, no game data)."""
import contextlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "interior"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fo4sf import fo4land, skyriminterior  # noqa: E402
from test_fo4land import grup, rec  # noqa: E402
from test_skyrim_interior import PERSISTENT, interior, ref, xtel, z  # noqa: E402
import test_skyrimnavmesh  # noqa: E402

WALL, BARREL, DOOR_B, NPC_B, AUTO_B = 0x100, 0x101, 0x120, 0x130, 0x121
INN, CELLAR, CRYPT, HOUSE = 0x2000, 0x2100, 0x2200, 0x2300
INN_OUT, INN_DOWN, CELLAR_UP, CELLAR_DOWN, CRYPT_UP, HOUSE_OUT, WORLD_INN, WORLD_HOUSE = (
    0x3001, 0x3002, 0x3101, 0x3102, 0x3201, 0x3301, 0x4001, 0x4002)


def door(fid, to, pos, flags=0, base=DOOR_B, rot=(0.0, 0.0, 0.0)):
    return ref(fid, base, pos, rot=rot, flags=PERSISTENT | flags, extra=[xtel(to, (pos[0] + 50.0, pos[1], pos[2]))])


def build(city=False, house_door_disabled=False, walk_in=False):
    """Riverwood-like: the inn (door out, door down to the cellar), the cellar (up, down to a crypt), the crypt (up),
    a house reached only from the worldspace. Inn and cellar navmeshes. city: the house's outside door stands in a
    second world, CityWorld (a walled city's own worldspace), not in Tamriel."""
    tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.71, 0, 0x800))])
    stat = grup(b"STAT", 0, [rec(b"STAT", WALL, [(b"EDID", z("WRInnWall01")), (b"MODL", z("Architecture\\WRInnWall01.nif"))]),
                             rec(b"STAT", BARREL, [(b"EDID", z("Barrel01")), (b"MODL", z("Clutter\\Barrel01.nif"))])])
    doors = grup(b"DOOR", 0, [rec(b"DOOR", DOOR_B, [(b"EDID", z("WRDoor01")), (b"MODL", z("Architecture\\WRDoor01.nif"))]),
                              rec(b"DOOR", AUTO_B, [(b"EDID", z("AutoLoadDoor01")), (b"MODL", z("AutoLoadMarker01.nif")),
                                                    (b"FNAM", b"\x02")])])
    nav = lambda fid, cell: rec(b"NAVM", fid, [(b"NVNM", test_skyrimnavmesh.skyrim_nvnm(cell=cell))])
    inn = interior(INN, "RiverwoodInn", [ref(0x2001, WALL, (0.0, 0.0, 0.0)), door(INN_OUT, WORLD_INN, (0.0, 0.0, 0.0)),
                                         door(INN_DOWN, CELLAR_UP, (300.0, 0.0, 0.0)), nav(0x2007, INN),
                                         rec(b"ACHR", 0x2005, [(b"NAME", struct.pack("<I", NPC_B)),
                                                               (b"DATA", struct.pack("<6f", 1, 2, 3, 0, 0, 0))])])
    cellar = interior(CELLAR, "RiverwoodInnCellar", [ref(0x2101, BARREL, (10.0, 0.0, 0.0)),
                                                     door(CELLAR_UP, INN_DOWN, (0.0, 0.0, -300.0)),
                                                     door(CELLAR_DOWN, CRYPT_UP, (200.0, 0.0, -300.0)),
                                                     nav(0x2107, CELLAR)])
    crypt = interior(CRYPT, "RiverwoodCrypt", [ref(0x2201, WALL, (0.0, 0.0, 0.0)), door(CRYPT_UP, CELLAR_DOWN, (0.0, 0.0, -900.0))])
    house = interior(HOUSE, "RiverwoodHouse", [ref(0x2301, BARREL, (0.0, 0.0, 0.0)), door(HOUSE_OUT, WORLD_HOUSE, (0.0, 0.0, 0.0))])
    cells = grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, inn + cellar + crypt + house)])])
    wrld = rec(b"WRLD", 0x3C, [(b"EDID", z("Tamriel"))])
    pcell = rec(b"CELL", 0x3D, [(b"DATA", b"\x02\x00")])
    house_door = door(WORLD_HOUSE, HOUSE_OUT, (5400.0, 6000.0, 700.0), 0x800 if house_door_disabled else 0)
    # walk_in: the inn's outside door is a walk-in load door (Skyrim's AutoLoadDoor01: a mine entrance)
    inn_door = (door(WORLD_INN, INN_OUT, (5000.0, 6000.0, 700.0), base=AUTO_B, rot=(0.0, 0.0, 1.25)) if walk_in
                else door(WORLD_INN, INN_OUT, (5000.0, 6000.0, 700.0)))
    tamriel = [inn_door] + ([] if city else [house_door])
    world = [wrld, grup(0x3C, 1, [pcell, grup(0x3D, 6, [grup(0x3D, 8, tamriel)])])]
    if city:
        world += [rec(b"WRLD", 0x50, [(b"EDID", z("CityWorld"))]),
                  grup(0x50, 1, [rec(b"CELL", 0x51, [(b"DATA", b"\x02\x00")]),
                                 grup(0x51, 6, [grup(0x51, 8, [house_door])])])]
    return tes4 + stat + doors + cells + grup(b"WRLD", 0, world)


def lighting_esm():
    """A lighting template (ambient 60,50,40, directional 200,180,150) and three cells using it: one inherits its
    ambient (own XCLL ambient 0,0,0), one sets its own colours, one has no XCLL at all."""
    from test_skyrim_interior import xcll
    tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.71, 0, 0x800))])
    lgtm = grup(b"LGTM", 0, [rec(b"LGTM", 0x5000, [(b"EDID", z("MorthalInteriorLT")),
                                                     (b"DATA", bytes([60, 50, 40, 0, 200, 180, 150, 0]) + bytes(84))])])
    ltmp = (b"LTMP", struct.pack("<I", 0x5000))
    inherit = interior(0x6000, "DarkHouse", [ref(0x6001, WALL, (0, 0, 0))], extra=[xcll((0, 0, 0)), ltmp])  # 0x1 set
    own = xcll((90, 70, 50))
    own = (own[0], own[1][:-4] + struct.pack("<I", 0))                       # inherits nothing
    mine = interior(0x6100, "OwnLight", [ref(0x6101, WALL, (0, 0, 0))], extra=[own, ltmp])
    bare = interior(0x6200, "TemplateOnly", [ref(0x6201, WALL, (0, 0, 0))], extra=[ltmp])
    stat = grup(b"STAT", 0, [rec(b"STAT", WALL, [(b"EDID", z("Wall")), (b"MODL", z("Wall.nif"))])])
    return tes4 + stat + lgtm + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, inherit + mine + bare)])])


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.esm = os.path.join(self.tmp.name, "Skyrim.esm")
        with open(self.esm, "wb") as f:
            f.write(build())

    def tearDown(self):
        self.tmp.cleanup()

    def source(self, p):
        return skyriminterior.Source(p)

    def test_door_index_and_connected(self):
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            doors = src.doors()
            self.assertEqual(doors[WORLD_INN][0], None)                     # a worldspace door
            self.assertEqual(doors[INN_DOWN][0], INN)
            self.assertEqual(doors[INN_DOWN][1][0], CELLAR_UP)
            self.assertEqual(src.connected("riverwoodinn", 0), ["RiverwoodInn"])
            self.assertEqual(src.connected("RiverwoodInn", 1), ["RiverwoodInn", "RiverwoodInnCellar"])
            self.assertEqual(src.connected("RiverwoodInn", 5), ["RiverwoodInn", "RiverwoodInnCellar", "RiverwoodCrypt"])
            with self.assertRaises(KeyError):
                src.connected("Nowhere", 1)

    def test_pick_cells(self):
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            self.assertEqual(skyriminterior.pick_cells(src, find="house|crypt"), ["RiverwoodCrypt", "RiverwoodHouse"])
            self.assertEqual(skyriminterior.pick_cells(src, names=["riverwoodhouse"], connected_from="RiverwoodInn"),
                             ["RiverwoodHouse", "RiverwoodInn", "RiverwoodInnCellar"])
            self.assertEqual(skyriminterior.pick_cells(src, find="^Riverwood", limit=2), ["RiverwoodCrypt", "RiverwoodHouse"])
            with self.assertRaises(KeyError):
                skyriminterior.pick_cells(src, names=["Nowhere"])

    def test_lighting_template_colours(self):
        path = os.path.join(self.tmp.name, "Lit.esm")
        with open(path, "wb") as f:
            f.write(lighting_esm())
        with fo4land.Plugin(path) as p:
            src = self.source(p)
            dark, own, bare = (src.export(n)["lighting"] for n in ("DarkHouse", "OwnLight", "TemplateOnly"))
        self.assertEqual((dark["ambient"], dark["directional"]), ([60, 50, 40], [200, 150, 100]))
        self.assertEqual(dark["from_template"], ["ambient"])                 # only the ambient is inherited
        self.assertEqual(own["ambient"], [90, 70, 50])
        self.assertNotIn("from_template", own)
        self.assertEqual((bare["ambient"], bare["directional"]), ([60, 50, 40], [200, 180, 150]))
        self.assertEqual(bare["template"], "005000:Skyrim.esm")
        # the one-cell path gives the same
        self.assertEqual(skyriminterior.export_interior(path, "DarkHouse")["lighting"], dark)

    def test_linked_pairs(self):
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            self.assertEqual(src.ref_count(INN), 4)                         # wall, two doors, the actor (not navmeshes)
            self.assertEqual(src.linked_pairs(min_refs=1),
                             [("RiverwoodCrypt", "RiverwoodInnCellar", 5), ("RiverwoodInn", "RiverwoodInnCellar", 7)])
            self.assertEqual(src.linked_pairs(min_refs=3), [("RiverwoodInn", "RiverwoodInnCellar", 7)])
            self.assertEqual(src.linked_pairs(), [])                         # default: real rooms only
            self.assertEqual(skyriminterior.pick_cells(src, names=["RiverwoodHouse"], smallest_pair=True),
                             ["RiverwoodHouse"])

    def test_export_marks_destination_cells(self):
        with fo4land.Plugin(self.esm) as p:
            exp = self.source(p).export("RiverwoodInn")
        dests = {r["formkey"]: r["teleport_destination"]["cell"] for r in exp["refs"] if "teleport_destination" in r}
        self.assertEqual(dests, {"003001:Skyrim.esm": "exterior", "003002:Skyrim.esm": "RiverwoodInnCellar"})
        self.assertIn("004001:Skyrim.esm", exp["arrival"]["source"])          # still the door that leads in
        # same answer as the one-cell path
        self.assertEqual(skyriminterior.export_interior(self.esm, "RiverwoodInn")["arrival"], exp["arrival"])

    def test_link_load_doors(self):
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            exports = [src.export(n) for n in ("RiverwoodInn", "RiverwoodInnCellar")]
        stats = skyriminterior.link_load_doors(exports)
        self.assertEqual(stats["linked"], 2)                                  # inn <-> cellar, both ways
        self.assertEqual(stats["unlinked"], {"to the worldspace (exterior plugin: not linked yet)": 1,
                                             "to a cell outside the batch (RiverwoodCrypt)": 1})
        down = next(r for r in exports[0]["refs"] if r["formkey"] == "003002:Skyrim.esm")
        self.assertEqual(down["teleport"]["door"], "003101:Skyrim.esm")
        self.assertEqual(down["teleport"]["cell"], "RiverwoodInnCellar")
        self.assertEqual(down["teleport"]["pos"], [350.0, 0.0, 0.0])          # the XTEL landing point, as written
        cell = skyriminterior.plugin_cell(exports[0], exports[0]["refs"])
        self.assertEqual([r["formkey"] for r in cell["refs"] if "teleport" in r], ["003002:Skyrim.esm"])
        # relinking a smaller batch drops a link that no longer has a target
        stats = skyriminterior.link_load_doors(exports[:1])
        self.assertEqual(stats["linked"], 0)
        self.assertNotIn("teleport", down)

    def test_exterior_links(self):
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            exports = [src.export(n) for n in ("RiverwoodInn", "RiverwoodInnCellar")]
            ext = skyriminterior.exterior_doors(src, exports)
        self.assertEqual([d["src"] for d in ext], ["004001:Skyrim.esm"])         # the world's inn door, not the house's
        self.assertEqual(ext[0]["teleport"]["door"], "003001:Skyrim.esm")
        self.assertEqual(ext[0]["teleport"]["cell"], "RiverwoodInn")
        stats = skyriminterior.link_load_doors(exports, exterior=True)
        self.assertEqual(stats["to_exterior"], 1)
        out = next(r for r in exports[0]["refs"] if r["formkey"] == "003001:Skyrim.esm")
        self.assertEqual(out["teleport"]["cell"], "exterior")
        self.assertEqual(out["teleport"]["door"], "004001:Skyrim.esm")
        self.assertEqual(out["teleport"]["pos"], [50.0, 0.0, 0.0])              # its XTEL landing point, as written

    def test_interiors_of_one_world(self):
        # a walled city's houses: the interiors whose doors open on its own world, and only that world's doors linked
        esm = os.path.join(self.tmp.name, "City.esm")
        with open(esm, "wb") as f:
            f.write(build(city=True))
        with fo4land.Plugin(esm) as p:
            src = self.source(p)
            self.assertEqual(src.from_world("cityworld", 1), ["RiverwoodHouse"])
            self.assertEqual(src.from_world("Tamriel", 0), ["RiverwoodInn"])
            self.assertEqual(src.from_world("Tamriel", 2), ["RiverwoodInn", "RiverwoodInnCellar", "RiverwoodCrypt"])
            self.assertEqual(skyriminterior.pick_cells(src, from_world="CityWorld"), ["RiverwoodHouse"])
            with self.assertRaises(KeyError):
                src.from_world("Nowhere")
            exports = [src.export(n) for n in ("RiverwoodInn", "RiverwoodHouse")]
            self.assertEqual([d["src"] for d in skyriminterior.exterior_doors(src, exports)],
                             ["004001:Skyrim.esm", "004002:Skyrim.esm"])
            self.assertEqual([d["src"] for d in skyriminterior.exterior_doors(src, exports, "CityWorld")],
                             ["004002:Skyrim.esm"])
            self.assertNotIn("disabled", skyriminterior.exterior_doors(src, exports, "CityWorld")[0])

    def test_exterior_door_skyrim_places_disabled(self):
        # 2026-12-08: Riften's Ratway porthole (02D2DD) is Initially Disabled in Skyrim.esm; the door list says so
        esm = os.path.join(self.tmp.name, "City.esm")
        with open(esm, "wb") as f:
            f.write(build(city=True, house_door_disabled=True))
        with fo4land.Plugin(esm) as p:
            src = self.source(p)
            exports = [src.export(n) for n in ("RiverwoodInn", "RiverwoodHouse")]
            ext = {d["src"]: d for d in skyriminterior.exterior_doors(src, exports)}
        self.assertTrue(ext["004002:Skyrim.esm"]["disabled"])
        self.assertNotIn("disabled", ext["004001:Skyrim.esm"])

    def test_walk_in_exterior_door(self):
        # 2026-12-08 (Dawnstar's mines): a walk-in load door outside (DOOR FNAM Automatic) carries its Skyrim spot, so
        # PluginSpike places Starfield's own walk-in door there; an ordinary one does not
        esm = os.path.join(self.tmp.name, "Mine.esm")
        with open(esm, "wb") as f:
            f.write(build(walk_in=True))
        with fo4land.Plugin(esm) as p:
            src = self.source(p)
            self.assertEqual(src.auto_door_bases(), {AUTO_B})
            exports = [src.export(n) for n in ("RiverwoodInn", "RiverwoodHouse")]
            ext = {d["src"]: d for d in skyriminterior.exterior_doors(src, exports)}
        self.assertEqual(ext["004001:Skyrim.esm"]["auto"], {"pos": [5000.0, 6000.0, 700.0], "rot": [0.0, 0.0, 1.25],
                                                            "scale": 1.0})
        self.assertNotIn("auto", ext["004002:Skyrim.esm"])
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            exports = [src.export("RiverwoodInn")]
            self.assertNotIn("auto", skyriminterior.exterior_doors(src, exports)[0])
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn("var autoloadDoorCave = new FormKey(sfEsm, 0x24F9CE);", cs)
        self.assertIn('else if (d.TryGetProperty("auto", out var au)) wantAuto.Add(', cs)

    def test_batch_navmesh_cut_uses_the_whole_batch(self):
        with fo4land.Plugin(self.esm) as p:
            src = self.source(p)
            inn = src.export("RiverwoodInn")
        geo = inn["navmeshes"][0]["geometry"]
        geo["edge_links"][0]["navmesh"] = "002107:Skyrim.esm"                  # the cellar's navmesh
        alone = skyriminterior.plugin_cell(inn, [])["navmeshes"][0]["geometry"]
        together = skyriminterior.plugin_cell(inn, [], batch_navmeshes={"002107:Skyrim.esm"})["navmeshes"][0]["geometry"]
        self.assertEqual(len(alone["edge_links"]), 0)
        self.assertEqual(len(together["edge_links"]), 1)

    def test_batch_exterior_furniture(self):
        """2026-11-13: --exterior-furniture adds Riverwood's outdoor furniture: its models converted with the batch
        (the forge's BlacksmithForgeMarker.nif too), idle markers listed but not converted, disabled ones left out."""
        from unittest import mock
        import make_skyrim_interior as mi
        refs = [{"formkey": "00A001:Skyrim.esm", "type": "Furniture", "model": "Furniture\\BlacksmithForgeMarker.nif",
                 "base_formkey": "00B001:Skyrim.esm", "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0},
                {"formkey": "00A002:Skyrim.esm", "type": "Furniture", "model": "Furniture\\FarmBench01.nif",
                 "base_formkey": "00B002:Skyrim.esm", "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0},
                {"formkey": "00A003:Skyrim.esm", "type": "IdleMarker", "model": "Markers\\IdleMarker.nif",
                 "base_formkey": "00B003:Skyrim.esm", "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0},
                {"formkey": "00A004:Skyrim.esm", "type": "Furniture", "model": "Furniture\\QuestChair.nif",
                 "base_formkey": "00B004:Skyrim.esm", "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0x800},
                {"formkey": "00A005:Skyrim.esm", "type": "Static", "model": "Architecture\\Wall.nif",
                 "base_formkey": "00B005:Skyrim.esm", "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0}]
        sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))
        import make_skyrim_objects
        with mock.patch.object(make_skyrim_objects, "around_cells", return_value=(4, 8, -12, -8)), \
                mock.patch.object(mi.skyrimrefs, "export_world", return_value={"refs": refs}) as ew:
            got = mi.exterior_furniture(self.esm, "Riverwood", 2)
        self.assertEqual(ew.call_args[0][1:], ("Tamriel", (4, 8, -12, -8)))
        self.assertEqual([r["formkey"] for r in got["refs"]], ["00A001:Skyrim.esm", "00A002:Skyrim.esm",
                                                               "00A003:Skyrim.esm"])
        work = os.path.join(self.tmp.name, "work_ext")
        with mock.patch.object(mi, "exterior_furniture", return_value=got), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            mi.main(["batch", "--skyrim", self.esm, "--cells", "RiverwoodHouse", "--work", work,
                     "--exterior-furniture", "Riverwood"])
        self.assertIn("outdoor furniture around Riverwood: 3 references", out.getvalue())
        conv = [m["model"] for m in json.load(open(os.path.join(work, "convert_input.json")))["refs"]]
        self.assertIn("Furniture\\BlacksmithForgeMarker.nif", conv)
        self.assertIn("Furniture\\FarmBench01.nif", conv)
        self.assertNotIn("Markers\\IdleMarker.nif", conv)
        self.assertEqual(len(json.load(open(os.path.join(work, "exterior_furniture.json")))["refs"]), 3)

    def test_batch_exterior_items(self):
        """2026-11-21 (owner: "lets add items to riverwood exterior too"): --exterior-items lists Riverwood's outdoor food,
        drink, ingredients and clutter (initially disabled ones and other types left out), converts their models and
        writes exterior_items.json for make_items.py."""
        from unittest import mock
        import make_skyrim_interior as mi
        refs = [{"formkey": "00A101:Skyrim.esm", "type": "Ingestible", "model": "Clutter\\Food\\Cabbage01.nif",
                 "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0},
                {"formkey": "00A102:Skyrim.esm", "type": "MiscItem", "model": "Clutter\\Bucket01.nif",
                 "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0},
                {"formkey": "00A103:Skyrim.esm", "type": "Ingredient", "model": "Plants\\Wheat01.nif",
                 "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0},
                {"formkey": "00A104:Skyrim.esm", "type": "MiscItem", "model": "Clutter\\QuestThing.nif",
                 "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0x800},
                {"formkey": "00A105:Skyrim.esm", "type": "Static", "model": "Architecture\\Wall.nif",
                 "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0, "disabled": 0}]
        sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))
        import make_skyrim_objects
        with mock.patch.object(make_skyrim_objects, "around_cells", return_value=(4, 8, -12, -8)), \
                mock.patch.object(mi.skyrimrefs, "export_world", return_value={"refs": refs}):
            got = mi.exterior_items(self.esm, "Riverwood", 2)
        self.assertEqual([r["formkey"] for r in got["refs"]], ["00A101:Skyrim.esm", "00A102:Skyrim.esm",
                                                               "00A103:Skyrim.esm"])
        work = os.path.join(self.tmp.name, "work_ext_items")
        with mock.patch.object(mi, "exterior_items", return_value=got), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            mi.main(["batch", "--skyrim", self.esm, "--cells", "RiverwoodHouse", "--work", work,
                     "--exterior-items", "Riverwood"])
        self.assertIn("outdoor items around Riverwood: 3 references", out.getvalue())
        conv = [m["model"] for m in json.load(open(os.path.join(work, "convert_input.json")))["refs"]]
        for m in ("Clutter\\Food\\Cabbage01.nif", "Clutter\\Bucket01.nif", "Plants\\Wheat01.nif"):
            self.assertIn(m, conv)
        self.assertEqual(len(json.load(open(os.path.join(work, "exterior_items.json")))["refs"]), 3)

    def test_script_batch_and_check(self):
        import make_skyrim_interior as mi
        work = os.path.join(self.tmp.name, "work")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            mi.main(["batch", "--skyrim", self.esm, "--connected-from", "RiverwoodInn", "--depth", "1",
                     "--cells", "RiverwoodHouse", "--work", work])
        self.assertIn("3 cells, 3 models", out.getvalue())
        rep = json.load(open(os.path.join(work, "batch.json")))
        self.assertEqual([c["cell"] for c in rep["cells"]], ["RiverwoodHouse", "RiverwoodInn", "RiverwoodInnCellar"])
        self.assertEqual(rep["load_doors"]["linked"], 2)
        self.assertEqual([c["linked_doors"] for c in rep["cells"]], [0, 1, 1])
        self.assertEqual(rep["cells"][1]["actors"], 1)
        conv = json.load(open(os.path.join(work, "convert_input.json")))
        self.assertEqual(sorted(m["model"] for m in conv["refs"]), ["Architecture\\WRDoor01.nif",
                                                                   "Architecture\\WRInnWall01.nif", "Clutter\\Barrel01.nif"])
        listed = open(os.path.join(work, "cells.txt")).read().split()
        self.assertEqual([os.path.basename(x) for x in listed],
                         ["RiverwoodHouse.json", "RiverwoodInn.json", "RiverwoodInnCellar.json"])
        self.assertTrue(json.load(open(listed[1]))["navmeshes"])
        self.assertEqual(sorted(json.load(open(os.path.join(work, "convert", "lighting.json")))),
                         ["RiverwoodHouse", "RiverwoodInn", "RiverwoodInnCellar"])
        # conversion: everything but the door model
        os.makedirs(os.path.join(work, "convert", "meshes", "skyrim"))
        items = []
        for name, src in (("wall", "architecture\\wrinnwall01.nif"), ("barrel", "clutter\\barrel01.nif")):
            open(os.path.join(work, "convert", "meshes", "skyrim", name + ".nif"), "wb").close()
            items.append({"editor_id": name, "model": f"skyrim\\{name}.nif", "source": "meshes\\" + src})
        json.dump({"items": items, "failures": [{"nif": "meshes\\architecture\\wrdoor01.nif", "reason": "bad"}]},
                  open(os.path.join(work, "convert", "manifest.json"), "w"))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = mi.main(["check", "--work", work])
        chk = json.load(open(os.path.join(work, "check.json")))
        inn = chk["cells"][1]
        self.assertEqual((inn["linked_doors"], inn["linked_doors_not_converted"]), (1, 1))
        self.assertIn("@" + os.path.join(work, "cells.txt"), out.getvalue())
        self.assertIn("no teleport", out.getvalue())
        self.assertEqual(code, 0)
        with self.assertRaises(SystemExit):
            mi.main(["batch", "--skyrim", self.esm, "--find", "nothing-matches", "--work", work])


if __name__ == "__main__":
    unittest.main()
