"""scripts/interior/make_furniture.py on a synthetic Skyrim batch: a chair (NIF marker -> SNAM offset in metres, z 0,
entry sides minus the record's disabled ones), the bar-lean marker (template markers, made persistent because an NPC
package names it), a sweeping idle marker, a crafting station left out; references outside the batch ignored."""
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
from test_fo4land import grup, rec  # noqa: E402
from test_furniture_survey import chair_nif  # noqa: E402
import furniture_survey as S  # noqa: E402
import make_furniture as M  # noqa: E402

Z = lambda s: s.encode() + b"\0"                                     # noqa: E731


def ref(fid, base, pos, rot=(0, 0, 0), scale=None):
    f = [(b"NAME", struct.pack("<I", base)), (b"DATA", struct.pack("<6f", *pos, *rot))]
    if scale:
        f.append((b"XSCL", struct.pack("<f", scale)))
    return rec(b"REFR", fid, f)


class MakeFurnitureTests(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            tes4 = rec(b"TES4", 0, [(b"HEDR", struct.pack("<fII", 1.7, 0, 0x800))])
            kws = [rec(b"KYWD", 0x10 + i, [(b"EDID", Z(n))]) for i, n in
                   enumerate(["FurnitureCounterLeanMarker", "isBarCounter", "WICraftingAlchemy"])]
            chair = rec(b"FURN", 0x20, [(b"EDID", Z("CommonChair01R")), (b"MODL", Z("Furniture\\CommonChair01.nif")),
                                        (b"MNAM", struct.pack("<I", 0x40000001)),
                                        (b"ENAM", struct.pack("<I", 0)), (b"NAM0", struct.pack("<2xH", 0b1000)),
                                        (b"FNMK", struct.pack("<I", 0)), (b"ENAM", struct.pack("<I", 1)),
                                        (b"NAM0", struct.pack("<2xH", 0)), (b"FNMK", struct.pack("<I", 0)),
                                        (b"FNPR", struct.pack("<HH", 1, 0b1001))])
            lean = rec(b"FURN", 0x21, [(b"EDID", Z("CounterBarLeanMarker")), (b"MODL", Z("Furniture\\CounterLeanMarker.nif")),
                                       (b"KWDA", struct.pack("<2I", 0x10, 0x11)), (b"FNPR", struct.pack("<HH", 1, 2))])
            lean_raw = bytearray(lean)
            struct.pack_into("<I", lean_raw, 8, S.IS_MARKER)
            alch = rec(b"FURN", 0x22, [(b"EDID", Z("CraftingAlchemyWorkbench")), (b"KWDA", struct.pack("<I", 0x12)),
                                       (b"FNPR", struct.pack("<HH", 1, 2))])
            # 2026-12-04: Skyrim's invisible sit marker (record flag Is Marker) -> Starfield's invisible chair, not the drawn one
            inv = rec(b"FURN", 0x23, [(b"EDID", Z("InvisibleChairMarker")), (b"MODL", Z("Furniture\\InvChair.nif")),
                                      (b"FNPR", struct.pack("<HH", 1, 1))])
            inv_raw = bytearray(inv)
            struct.pack_into("<I", inv_raw, 8, S.IS_MARKER)
            idle = rec(b"IDLE", 0x31, [(b"EDID", Z("IdleLooseSweepingStart"))])
            sweep = rec(b"IDLM", 0x30, [(b"EDID", Z("SweepIdleMarker")), (b"IDLA", struct.pack("<I", 0x31))])
            cell = rec(b"CELL", 0x500, [(b"EDID", Z("RiverwoodSleepingGiantInn"))])
            other = rec(b"CELL", 0x501, [(b"EDID", Z("Elsewhere"))])
            refs = [ref(0x600, 0x20, (700, 140, 0), (0, 0, 1.5), scale=1.1), ref(0x601, 0x21, (-1250, 40, 0)),
                    ref(0x602, 0x30, (0, 0, 0)), ref(0x603, 0x22, (10, 10, 0)),
                    ref(0x605, 0x23, (20, 20, 0))]
            body = (grup(b"KYWD", 0, kws) + grup(b"FURN", 0, [chair, bytes(lean_raw), alch, bytes(inv_raw)]) + grup(b"IDLE", 0, [idle])
                    + grup(b"IDLM", 0, [sweep])
                    + grup(b"CELL", 0, [grup(0, 2, [grup(0, 3, [cell, grup(0x500, 6, [grup(0x500, 8, refs)]), other,
                                                                grup(0x501, 6, [grup(0x501, 8, [ref(0x604, 0x20, (0, 0, 0))])])])])]))
            sky = os.path.join(d, "Skyrim.esm")
            with open(sky, "wb") as fh:
                fh.write(tes4 + body)
            data = os.path.join(d, "Data")
            os.makedirs(os.path.join(data, "meshes", "furniture"))
            with open(os.path.join(data, "meshes", "furniture", "commonchair01.nif"), "wb") as fh:
                fh.write(chair_nif())
            with open(os.path.join(data, "meshes", "furniture", "invchair.nif"), "wb") as fh:
                fh.write(chair_nif())
            work = os.path.join(d, "work")
            os.makedirs(work)
            cj = os.path.join(work, "cell.json")
            with open(cj, "w") as fh:
                json.dump({"cell": "RiverwoodSleepingGiantInn"}, fh)
            with open(os.path.join(work, "cells.txt"), "w") as fh:
                fh.write(cj + "\n")
            with open(os.path.join(work, "actors.json"), "w") as fh:
                json.dump({"actors": [{"packages": [{"inputs": {"2": {"type": "near_reference",
                                                                       "source": "000601:Skyrim.esm"}}}]}]}, fh)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(M.main(["--skyrim", sky, "--skyrim-data", data, "--work", work]), 0)
            with open(os.path.join(work, "furniture.json")) as fh:
                r = json.load(fh)
            b = r["bases"]
            ch = b["000020:Skyrim.esm"]
            self.assertEqual((ch["kind"], ch["template"], ch["model"]), ("chair", "001BF52D", "Furniture\\CommonChair01.nif"))
            # NIF marker 0: (1.5, -20, 0) units, heading pi, entry Front+Left minus the record's disabled Left
            self.assertEqual(ch["markers"][0], {"offset_m": [round(1.5 / 70, 3), round(-20 / 70, 3), 0.0],
                                                "rot_deg": 180.0, "entry": ["Front"]})
            self.assertEqual(ch["markers"][1]["entry"], ["Front"])
            iv = b["000023:Skyrim.esm"]
            self.assertEqual((iv["kind"], iv["template"], iv["template_edid"], iv["model"]),
                             ("chair", "0005B0A6", "NPCInvChairSit_Free", None))
            ln = b["000021:Skyrim.esm"]
            self.assertEqual((ln["kind"], ln["template_edid"], ln["model"], ln["markers"]),
                             ("bartender", "NPCBartender_Standing", None, []))
            self.assertEqual((b["000030:Skyrim.esm"]["kind"], b["000030:Skyrim.esm"]["template_edid"]),
                             ("sweep", "NPCSweeping"))
            self.assertNotIn("000022:Skyrim.esm", b)                  # crafting station: left as it is
            self.assertTrue(any("CraftingAlchemyWorkbench" in s for s in r["skipped"]))
            byref = {x["formkey"]: x for x in r["refs"]}
            self.assertEqual(sorted(byref), ["000600:Skyrim.esm", "000601:Skyrim.esm", "000602:Skyrim.esm",
                                           "000605:Skyrim.esm"])
            self.assertEqual((byref["000600:Skyrim.esm"]["scale"], byref["000600:Skyrim.esm"]["rot"][2]), (1.1, 1.5))
            self.assertEqual([k for k, v in byref.items() if v["persistent"]], ["000601:Skyrim.esm"])
            self.assertIn("chair -> FoundCanvasChair01_Free: CommonChair01R x1", buf.getvalue())
            self.assertEqual(ln["shift_m"], [0.0, 0.30, 0.0])          # measured default: onto the counter face

            with contextlib.redirect_stdout(io.StringIO()):
                M.main(["--skyrim", sky, "--skyrim-data", data, "--work", work, "--marker-z", "skyrim",
                        "--shift", "bartender=0,0.25,0", "--turn", "chair=90"])
            with open(os.path.join(work, "furniture.json")) as fh:
                r2 = json.load(fh)
            self.assertEqual(r2["bases"]["000020:Skyrim.esm"]["markers"][0]["offset_m"][2], 0.0)
            self.assertEqual(r2["bases"]["000021:Skyrim.esm"]["shift_m"], [0.0, 0.25, 0.0])
            self.assertNotIn("shift_m", r2["bases"]["000020:Skyrim.esm"])
            self.assertEqual(r2["bases"]["000020:Skyrim.esm"]["markers"][0]["rot_deg"], -90.0)   # 180 + 90
            self.assertEqual(r2["bases"]["000020:Skyrim.esm"]["turn_deg"], 90.0)
            self.assertNotIn("turn_deg", b["000020:Skyrim.esm"])                               # no default for chairs
            self.assertEqual(M.parse_turn([]), {"bed": -90.0})                                # beds: a quarter turn
            self.assertEqual(M.parse_turn(["bed=0"])["bed"], 0.0)
            # --skip-kind (2026-11-16 A/B: the tanning rack without the forge): that kind stays a static
            with contextlib.redirect_stdout(io.StringIO()):
                M.main(["--skyrim", sky, "--skyrim-data", data, "--work", work, "--skip-kind", "chair"])
            with open(os.path.join(work, "furniture.json")) as fh:
                r3 = json.load(fh)
            self.assertNotIn("000020:Skyrim.esm", r3["bases"])
            self.assertIn("000021:Skyrim.esm", r3["bases"])
            self.assertTrue(any("chair skipped" in x for x in r3["skipped"]))
            self.assertFalse(any(x["base"] == "000020:Skyrim.esm" for x in r3["refs"]))
            with self.assertRaises(ValueError):
                M.parse_turn(["nosuchkind=90"])
            self.assertEqual(M.parse_shift(["bartender=0,0,0"])["bartender"], [0.0, 0.0, 0.0])
            with self.assertRaises(ValueError):
                M.parse_shift(["nosuchkind=0,0,0"])

            # 2026-11-13: outdoor furniture (batch --exterior-furniture's exterior_furniture.json) joins as cell "exterior",
            # persistent; bases without a Starfield furniture and unknown bases are left out
            with open(os.path.join(work, "exterior_furniture.json"), "w") as fh:
                json.dump({"refs": [{"formkey": "000700:Skyrim.esm", "type": "Furniture", "base_formkey": "000020:Skyrim.esm",
                                     "pos": [4096.0, -8192.0, 50.0], "rot": [0, 0, 0.5], "scale": 1.0},
                                    {"formkey": "000701:Skyrim.esm", "type": "Furniture", "base_formkey": "000022:Skyrim.esm",
                                     "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0},
                                    {"formkey": "000702:Skyrim.esm", "type": "Static", "base_formkey": "000999:Skyrim.esm",
                                     "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": None}]}, fh)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                M.main(["--skyrim", sky, "--skyrim-data", data, "--work", work])
            with open(os.path.join(work, "furniture.json")) as fh:
                r3 = json.load(fh)
            out = [x for x in r3["refs"] if x["cell"] == M.EXTERIOR]
            self.assertEqual([(x["formkey"], x["base"], x["persistent"], x["pos"]) for x in out],
                             [("000700:Skyrim.esm", "000020:Skyrim.esm", True, [4096.0, -8192.0, 50.0])])
            self.assertIn("outdoors: 1 furniture references", buf.getvalue())
            self.assertEqual(len([x for x in r3["refs"] if x["cell"] != M.EXTERIOR]), 4)   # the interior ones unchanged
            with contextlib.redirect_stdout(io.StringIO()):
                M.main(["--skyrim", sky, "--skyrim-data", data, "--work", work, "--no-exterior"])
            with open(os.path.join(work, "furniture.json")) as fh:
                self.assertFalse(any(x["cell"] == M.EXTERIOR for x in json.load(fh)["refs"]))

    def test_kinds(self):
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "CommonBed01", "keywords": [],
                                    "mnam": {"flags": ["Must Exit to Talk", "Has Sleep Marker"]}}), "bed")
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "FarmTableBench01", "keywords": ["IsTable"],
                                    "entry_points": [{"type": "Sit"}]}), "bench")
        self.assertIsNone(M.kind_of({"type": "FURN", "edid": "MQ203_EsbernTable", "keywords": []}))
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "CounterLeanMarker", "keywords": ["FurnitureCounterLeanMarker"]}),
                         "lean_counter")
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "LeanTableMarker", "keywords": ["isLeanTable"]}), "lean_table")
        self.assertEqual(M.kind_of({"type": "IDLM", "edid": "X", "animations": ["IdleOffsetArmsCrossedStart"]}), "arms_crossed")
        self.assertEqual(M.kind_of({"type": "IDLM", "edid": "X", "animations": ["IdleSomething"]}), "stand")
        # 2026-12-14: a creature's hiding place has a sleep marker and is no bed; an Orc bed lacks the flag, not the keywords
        sleep = {"flags": ["Has Sleep Marker"]}
        for e in ("CreatureAlcoveMarker", "FrostSpiderAmbush01", "FalmerWallPod01"):
            self.assertIsNone(M.kind_of({"type": "FURN", "edid": e, "keywords": [], "mnam": sleep,
                                         "nif_markers": [{"anim": "Sleep"}]}), e)
        self.assertIsNone(M.kind_of({"type": "FURN", "edid": "DragonPriestCoffinMarker", "keywords": [],
                                     "mnam": {"flags": ["Disables Activation", "Has Sleep Marker"]}}))
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "OrcBedSingle01", "keywords": ["RaceToScale"], "mnam": sleep}), "bed")
        # 2026-11-13: Skyrim work / creature furniture with Sit markers is no chair (the owner's build made 16 dragon
        # perches, mining spots, chopping blocks ... Starfield canvas chairs)
        sit = [{"type": "Sit"}]
        for e in ("DragonPerchRockL02", "DragonPerchTower", "PickaxeMiningFloorMarker", "PickaxeMiningTableMarker",
                  "WoodChoppingBlock", "BucketCarryPourMarker", "BucketCarryFillMarker", "LeverPushAnimatingMetal",
                  "ResourceObjectSawmill", "WoodPile"):
            self.assertIsNone(M.kind_of({"type": "FURN", "edid": e, "keywords": [], "entry_points": sit}), e)
        for e in ("CommonChair01F", "WoodenChair01", "NobleChair01", "InvisibleChairMarker", "InvisibleChairMarkerChild"):
            self.assertEqual(M.kind_of({"type": "FURN", "edid": e, "keywords": [], "entry_points": sit}), "chair", e)
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "CraftingBlacksmithSharpeningWheel", "keywords": []}),
                         "grindstone")                         # a crafting station, not caught by the work rule
        # 2026-12-04: Skyrim's action markers (a plain Sit marker, the action in a keyword) are no chairs
        for e, kws, kind in (("KneelingMarker", ["isKneeling", "FurnitureSpecial"], "kneel"),
                             ("PrayCrouchedMarker", ["FurnitureSpecial", "isIdlePrayCrouched"], "pray"),
                             ("SitCrossLeggedMarkerNoSandbox", ["FurnitureForce3rdPerson", "isSitCrossLegged"], "sit_ground"),
                             ("SitLedgeMarker", ["FurnitureSpecial", "isSitLedge"], "sit_ledge"),
                             ("SoldierWallIdle", ["FurnitureSpecial", "isIdleSoldierWall"], "wall_lean"),
                             ("HammerWallMarker", ["FurnitureForce3rdPerson", "isHammerWall"], "hammer_wall")):
            self.assertEqual(M.kind_of({"type": "FURN", "edid": e, "keywords": kws, "entry_points": sit}), kind, e)
            self.assertIn(kind, M.SPECIAL)                     # the template's own marker, its own invisible model
            self.assertEqual(M.markers({"nif_markers": [{"offset": [0, 0, 0], "heading_deg": 0.0, "entry": ["Behind"]}]},
                                       kind, "floor"), [])
        self.assertEqual(M.TEMPLATES["kneel"], ("00019270", "NPCKneeling"))
        self.assertEqual(M.TEMPLATES["wall_lean"], ("00252327", "NPCWallLeanBack"))
        self.assertEqual(M.SANDBOX_KINDS, {"hammer_wall"})

    def test_crafting_kinds(self):
        pot = {"type": "FURN", "edid": "CraftingCookingPotSm", "bench_type": 1,
               "keywords": ["FurnitureSpecial", "isSmallCookingPot", "CraftingCookpot"]}
        self.assertEqual(M.kind_of(pot), "cook")
        self.assertIsNone(M.kind_of(pot, crafting=False))                       # --no-crafting: a static
        cases = {"CraftingAlchemyWorkbench": (["isAlchemy", "WICraftingAlchemy"], 5, "alchemy"),
                 "CraftingEnchantingWorkbenchTabletop": (["isEnchanting"], 3, "workbench"),
                 "CraftingSmithingForge": (["CraftingSmithingForge"], 1, "forge"),
                 "CraftingBlackSmithForge": (["isBlacksmithForge", "CraftingSmithingForge"], 1, "forge"),
                 "CraftingSmelterMarker1": (["isSmelter", "CraftingSmelter"], 1, "workbench"),
                 "CraftingBlacksmithAnvil": (["isBlacksmithAnvil", "CraftingSmithingForge"], 1, "hammer"),
                 "CraftingSmithingSharpeningWheel": (["CraftingSmithingSharpeningWheel"], 2, "grindstone"),
                 "CraftingSmithingArmorTable": (["CraftingSmithingArmorTable"], 7, "smith_table"),   # NPC work since 2026-11-16 (Workbench set)
                 "CraftingTanningRack": (["CraftingTanningRack"], 1, "scrape"),
                 "CraftingSmithingAnvil": ([], 1, "hammer"),
                 "CraftingSomethingNew": ([], 1, None)}                         # a bench we do not know: static
        for edid, (kw, bt, want) in cases.items():
            self.assertEqual(M.kind_of({"type": "FURN", "edid": edid, "keywords": kw, "bench_type": bt}), want, edid)
        for k in ("cook", "alchemy", "workbench", "weapon_bench", "armor_bench", "scrape", "forge", "grindstone"):
            self.assertIn(k, M.TEMPLATES)
        # 2026-11-16: the forge / wheel are NPC work furniture (the wall-wipe template: FurnitureClassWork)
        self.assertEqual(M.TEMPLATES["forge"][1], "NPCWelder")              # its own (not the tanning rack's)
        self.assertNotEqual(M.TEMPLATES["forge"][0], M.TEMPLATES["scrape"][0])
        self.assertIn("forge", M.SPECIAL)
        self.assertIn("scrape", M.SPECIAL)                                      # the wall-wipe marker's own offset
        # 2026-11-09: Skyrim's crafting markers sit at the origin (its animations stand off): the template's markers
        sky = {"type": "FURN", "edid": "CraftingAlchemyWorkbenchTabletop", "keywords": ["isAlchemy"], "bench_type": 5,
               "nif_markers": [{"offset": [0.0, 0.0, 0.0], "heading_deg": -0.0, "entry": ["Behind"]}]}
        for k in ("cook", "alchemy", "workbench", "weapon_bench", "armor_bench"):
            self.assertIn(k, M.SPECIAL)
            self.assertEqual(M.markers(sky, k, "floor"), [])
        self.assertEqual(M.kind_of({"type": "FURN", "edid": "HammerTableMarker", "keywords": ["isHammerTable"]}),
                         "hammer")


class BoundsTests(unittest.TestCase):
    def test_add_bounds_from_manifest(self):
        """2026-11-13: furniture gets its converted model's bounds (no bounds: the prompt only at the centre)."""
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "manifest.json"), "w") as fh:
                json.dump({"items": [{"source": "meshes\\Furniture\\Farm\\FarmBench01.nif",
                                      "model": "skyrim\\furniture\\farm\\farmbench01.nif"}]}, fh)
            out = {"bases": {"a": {"model": "Furniture\\Farm\\FarmBench01.nif"}, "b": {"model": None},
                             "c": {"model": "Furniture\\NotConverted.nif"}}}
            seen = []
            n = M.add_bounds(out, d, bounds_of=lambda m: seen.append(m) or [[-1, -0.2, 0], [1, 0.2, 0.45]])
            self.assertEqual(n, 1)
            self.assertEqual(seen, ["skyrim\\furniture\\farm\\farmbench01.nif"])
            self.assertEqual(out["bases"]["a"]["bounds"], [[-1, -0.2, 0], [1, 0.2, 0.45]])
            self.assertNotIn("bounds", out["bases"]["b"])
            self.assertNotIn("bounds", out["bases"]["c"])
            self.assertEqual(M.add_bounds(out, os.path.join(d, "nothing")), 0)


def _bed_nif(root_collision=False):
    """A converted-static-like bed: two shapes and one child collision body (sfnif.build_static_nif), 1 x 2 m."""
    from fo4sf import nif as nifmod, sfnif
    shapes = [sfnif.StaticShape(b"Frame", b"a" * 20 + b"\\" + b"b" * 20, 36, 8, "m.mat", (0, 0, 0.5, 1.2),
                                (0, 0, 0.5, 0.5, 1.0, 0.5)),
              sfnif.StaticShape(b"Pillow", b"c" * 20 + b"\\" + b"d" * 20, 36, 8, "m.mat", (0, 0.8, 0.6, 0.3),
                                (0, 0.8, 0.6, 0.3, 0.2, 0.1))]
    blob = b"\x01\x02\x03\x04"
    n = sfnif.build_static_nif(b"bed", shapes, collision_blob=blob if root_collision else None,
                               child_collision_blobs=[] if root_collision else [blob])
    return nifmod.serialize(n)


class BedAlongXTests(unittest.TestCase):
    """2026-11-30 (owner: NPCs still sleep sideways; nobody sleeps in the double-bed houses): beds laid out as
    Starfield's, running along x (model turned, reference turned back), double beds on Bed_Double01."""

    def test_turned_copy_turns_every_root_child(self):
        from fo4sf import nif as nifmod, sfnif
        data = _bed_nif()
        out = sfnif.turned_copy(data, -90.0)
        n = nifmod.parse(out)
        world = nifmod.world_transforms(n)
        kids = nifmod.node_children(n, 0)
        self.assertEqual(len(kids), 3)                                  # two shapes and the collision node
        for i in kids:
            _t, r, _s = world(i)
            # (0, 1) -> (1, 0): the bed's length (Skyrim's y) along x
            v = (r[0] * 0 + r[1] * 1, r[3] * 0 + r[4] * 1)
            self.assertAlmostEqual(v[0], 1.0, places=5)
            self.assertAlmostEqual(v[1], 0.0, places=5)
        self.assertEqual(nifmod._av_transform(n.blocks[0])[1], (1, 0, 0, 0, 1, 0, 0, 0, 1))   # root untouched
        self.assertEqual(len(out), len(data))
        with self.assertRaises(ValueError):                            # root collision: cannot turn its children
            sfnif.turned_copy(_bed_nif(root_collision=True), -90.0)

    def test_turned_bounds(self):
        from fo4sf import sfnif
        self.assertEqual(sfnif.turned_bounds([[-0.7, -1.3, 0.0], [0.75, 1.3, 1.0]], -90.0),
                         [[-1.3, -0.75, 0.0], [1.3, 0.7, 1.0]])

    def test_single_and_double_layout(self):
        single = {"edid": "CommonBed01L", "kind": "bed", "template": "001FEE01", "template_edid": "FoundCanvasCot01",
                  "model": "Furniture\\CommonBed01.nif",
                  "markers": [{"offset_m": [0.0, -0.16, 0.0], "rot_deg": 0.0, "entry": ["Left"]}]}
        M.bed_along_x(single, -90.0)
        self.assertEqual(single["frame_turn_deg"], -90.0)
        self.assertEqual(single["markers"][0]["offset_m"], [-0.16, 0.0, 0.0])
        self.assertEqual(single["markers"][0]["rot_deg"], 0.0)                 # Skyrim's heading, not turned
        self.assertEqual(single["markers"][0]["entry"], ["Right", "Left"])     # the cot's sides
        self.assertEqual(single["template_edid"], "FoundCanvasCot01")
        double = {"edid": "CommonBedDouble01", "kind": "bed", "template": "001FEE01",
                  "template_edid": "FoundCanvasCot01", "model": "Furniture\\CommonBedDouble01.nif",
                  "markers": [{"offset_m": [-0.457, -0.16, 0.0], "rot_deg": 0.0, "entry": ["Left"]},
                              {"offset_m": [0.457, -0.16, 0.0], "rot_deg": 0.0, "entry": ["Right"]}]}
        M.bed_along_x(double, -90.0)
        self.assertEqual((double["template"], double["template_edid"]), ("001E2800", "Bed_Double01"))
        self.assertEqual([m["offset_m"] for m in double["markers"]], [[-0.16, 0.457, 0.0], [-0.16, -0.457, 0.0]])
        self.assertEqual([m["entry"] for m in double["markers"]], [["Right"], ["Left"]])   # side by side along y

    def test_markers_from_the_nif_then_laid_out(self):
        rec_ = {"edid": "CommonBed01", "type": "FURN", "is_marker": False, "model": "Furniture\\CommonBed01.nif",
                "nif_markers": [{"offset": [0.0, -11.2, 37.0], "heading_deg": 0.0, "entry": ["Left", "Right"]}]}
        base = {"edid": "CommonBed01", "kind": "bed", "template": "001FEE01", "template_edid": "FoundCanvasCot01",
                "model": rec_["model"], "markers": M.markers(rec_, "bed", "floor")}
        M.bed_along_x(base, -90.0)
        self.assertEqual(base["markers"][0]["offset_m"], [-0.16, 0.0, 0.0])
        self.assertEqual(M.BED_LAYOUTS[0], "along_x")                  # the default

    def test_add_turned_models_writes_twins_and_falls_back(self):
        files = {"skyrim\\bed.nif": _bed_nif(), "skyrim\\rootcol.nif": _bed_nif(root_collision=True)}
        written = {}
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as fh:
                json.dump({"items": [{"source": "meshes\\Furniture\\Bed.nif", "model": "skyrim\\bed.nif"},
                                     {"source": "meshes\\Furniture\\RootCol.nif", "model": "skyrim\\rootcol.nif"}]}, fh)
            out = {"bases": {
                "a": M.bed_along_x({"edid": "Bed", "kind": "bed", "model": "Furniture\\Bed.nif",
                                    "bounds": [[-0.5, -1.0, 0.0], [0.5, 1.0, 1.0]],
                                    "markers": [{"offset_m": [0.0, -0.16, 0.0], "rot_deg": 0.0, "entry": []}]}, -90.0),
                "b": M.bed_along_x({"edid": "RootCol", "kind": "bed", "model": "Furniture\\RootCol.nif",
                                    "markers": [{"offset_m": [0.0, -0.16, 0.0], "rot_deg": 0.0, "entry": []}]}, -90.0),
                "c": {"edid": "Chair", "kind": "chair", "model": "Furniture\\Chair.nif", "markers": []}}}
            n, notes = M.add_turned_models(out, d, read=lambda rel: files[rel],
                                           write=lambda rel, data: written.__setitem__(rel, data))
        self.assertEqual(n, 1)
        self.assertEqual(out["bases"]["a"]["model_turned"], "skyrim\\bed_s2sbed.nif")
        self.assertIn("skyrim\\bed_s2sbed.nif", written)
        self.assertEqual(out["bases"]["a"]["bounds"], [[-1.0, -0.5, 0.0], [1.0, 0.5, 1.0]])
        b = out["bases"]["b"]                                           # back to the 2026-11-15 marker turn
        self.assertNotIn("frame_turn_deg", b)
        self.assertEqual(b["turn_deg"], -90.0)
        self.assertEqual(b["markers"][0]["offset_m"], [0.0, -0.16, 0.0])
        self.assertEqual(b["markers"][0]["rot_deg"], -90.0)
        self.assertEqual(len(notes), 1)
        self.assertNotIn("model_turned", out["bases"]["c"])

    def test_plugin_spike_turns_the_reference_and_uses_the_twin(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('b.TryGetProperty("model_turned"', cs)
        self.assertIn('TryGetProperty("frame_turn_deg"', cs)
        self.assertEqual(cs.count("Rotation = FurnRot("), 2)          # indoor and outdoor furniture


class OwnerTests(unittest.TestCase):
    """2026-11-30 (owner: Irileth sat on Balgruuf's throne): Skyrim's reference ownership carried over."""

    class Ix:
        def __init__(self, recs):
            self.recs = recs                                   # fid -> (kind, edid, subs)

        def subs(self, fid):
            return self.recs.get(fid, (None, None, []))[2]

        def kind(self, fid):
            return self.recs.get(fid, (None,))[0]

        def edid(self, fid):
            return self.recs.get(fid, (None, None))[1]

    def test_ref_owner(self):
        ix = self.Ix({
            0x10: ("REFR", None, [(b"XOWN", struct.pack("<I", 0x20)), (b"XRNK", struct.pack("<i", 2))]),
            0x11: ("REFR", None, [(b"XOWN", struct.pack("<I", 0x30))]),
            0x12: ("REFR", None, []),
            0x13: ("REFR", None, [(b"XOWN", struct.pack("<I", 0x40))]),                 # a global: not an owner
            0x20: ("FACT", "JobJarlFaction", []),
            0x30: ("NPC_", "Dagny", []),
            0x40: ("GLOB", "SomeGlobal", []),
        })
        self.assertEqual(M.ref_owner(ix, 0x10), {"edid": "JobJarlFaction", "type": "FACT", "rank": 2})
        self.assertEqual(M.ref_owner(ix, 0x11), {"edid": "Dagny", "type": "NPC_"})
        self.assertIsNone(M.ref_owner(ix, 0x12))
        self.assertIsNone(M.ref_owner(ix, 0x13))

    def test_plugin_spike_writes_ownership(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertEqual(cs.count("SetOwner(fo"), 1)                   # indoor furniture
        self.assertEqual(cs.count("SetOwner(fpo"), 1)                  # outdoor furniture
        self.assertIn("new Ownership { Owner = new FormLink<IOwnerGetter>(", cs)
        self.assertIn("placedNpc.Factions.Add(new RankPlacement", cs)

    def test_outdoor_furniture_world(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        # outdoor furniture, items and (2026-12-06) containers each pass the world
        self.assertEqual(ps.count('"--exterior-world", $NavWorld'), 3)
        with open(os.path.join(root, "tools", "owner", "whiterun_interiors.ps1"), encoding="utf-8") as fh:
            wr = fh.read()
        self.assertNotIn("-NoOutdoorFurniture", wr.split("param(")[1])     # Whiterun's stalls and forge are furniture
        self.assertNotIn("-NoOutdoorItems", wr.split("param(")[1])         # 2026-12-07: the market's cabbages, buckets
        import make_skyrim_interior as MSI
        import inspect
        self.assertIn("world", inspect.signature(MSI.exterior_furniture).parameters)


class ExtraKeywordsCsTest(unittest.TestCase):
    def test_plugin_spike_reads_extra_keywords(self):
        """2026-11-16: PluginSpike adds make_furniture's extra_keywords (Starfield EditorIDs) to the furniture copy."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            cs = fh.read()
        self.assertIn('b.TryGetProperty("extra_keywords"', cs)
        self.assertIn("TryResolve<IKeywordGetter>(xedid", cs)


if __name__ == "__main__":
    unittest.main()
