"""Skyrim containers as Starfield containers (2026-12-06, owner: "still need to get containers acting as such";
docs/interior/containers.md): scripts/interior/containers.py on a synthetic Skyrim index, the batch's wiring, and
PluginSpike's CONTAINERS (source checks, as the other PluginSpike tests: no compiler in the test run)."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "interior"))

import containers as C  # noqa: E402


class FakeIndex:
    """records {fid: (kind, subs)} with the packages.Index calls collect uses."""

    def __init__(self, recs):
        self.recs = recs
        self.records = {f: None for f in recs}

    def kind(self, fid):
        return self.recs[fid][0]

    def subs(self, fid):
        return self.recs[fid][1]

    def edid(self, fid):
        return next((d.split(b"\0")[0].decode() for s, d in self.recs[fid][1] if s == b"EDID"), None)


def u32(v):
    return struct.pack("<I", v)


def xloc(level, key=0, flags=0):
    return (b"XLOC", bytes([level, 0, 0, 0]) + u32(key) + bytes([flags, 0, 0, 0]) + bytes(8))


BARREL, CHEST, URN, LIST, SND_BARREL, SND_SACK, SACK = 0x845, 0x6B30E, 0xE4258, 0x100, 0x300, 0x301, 0x97F6C
R1, R2, R3, R4, R5, NPC, FACT, KEY = 0x10001, 0x10002, 0x10003, 0x10004, 0x10005, 0x500, 0x600, 0x700
OBND = struct.pack("<6h", -35, -35, 0, 35, 35, 70)


def fake():
    return FakeIndex({
        BARREL: ("CONT", [(b"EDID", b"BarrelFood01\0"), (b"OBND", OBND), (b"FULL", u32(77)),
                          (b"CNTO", struct.pack("<Ii", LIST, 1)), (b"DATA", bytes([2]) + bytes(4)),
                          (b"SNAM", u32(SND_BARREL)), (b"QNAM", u32(SND_BARREL))]),
        CHEST: ("CONT", [(b"EDID", b"NobleChest01\0"), (b"FULL", u32(78)), (b"CNTO", struct.pack("<Ii", LIST, 2)),
                         (b"DATA", bytes([1]) + bytes(4))]),
        URN: ("CONT", [(b"EDID", b"WRBurialUrn01\0"), (b"FULL", u32(999)), (b"DATA", bytes([4 | 0x80]) + bytes(4))]),
        SACK: ("CONT", [(b"EDID", b"MiscSackLargeFlat01\0"), (b"FULL", u32(79)), (b"SNAM", u32(SND_SACK))]),
        LIST: ("LVLI", [(b"EDID", b"LItemBarrelFoodSame70\0")]),
        SND_BARREL: ("SOUN", [(b"EDID", b"DRScBarrelOpenSD\0")]),
        SND_SACK: ("SOUN", [(b"EDID", b"DRScSackOpen\0")]),
        NPC: ("NPC_", [(b"EDID", b"Hulda\0")]),
        FACT: ("FACT", [(b"EDID", b"TownWhiterunFaction\0")]),
        KEY: ("KEYM", [(b"EDID", b"WhiterunKey\0")]),
        R1: ("REFR", [(b"NAME", u32(BARREL)), (b"XOWN", u32(NPC))]),
        R2: ("REFR", [(b"NAME", u32(BARREL)), (b"XOWN", u32(FACT)), (b"XRNK", struct.pack("<i", 1)), xloc(25, 0, 4)]),
        R3: ("REFR", [(b"NAME", u32(CHEST)), xloc(255, KEY)]),
        R4: ("REFR", [(b"NAME", u32(URN)), xloc(0, KEY)]),
        R5: ("REFR", [(b"NAME", u32(LIST))]),                 # not a container
    })


def k(fid):
    return C.key_of(fid)


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.c = C.collect(fake(), [k(R1), k(R2), k(R3), k(R4), k(R5), k(0x99999), k(R1)],
                           {77: "Barrel", 78: "Chest", 79: "Sack"})

    def test_bases(self):
        b = self.c["bases"]
        self.assertEqual(sorted(b), sorted([k(BARREL), k(CHEST), k(URN)]))
        barrel = b[k(BARREL)]
        self.assertEqual((barrel["edid"], barrel["name"], barrel["flags"], barrel["entries"]), ("BarrelFood01", "Barrel", 2, 1))
        self.assertEqual(barrel["bounds_m"], [[-0.5, -0.5, 0.0], [0.5, 0.5, 1.0]])      # 70 units a metre
        self.assertEqual((barrel["sound"], barrel["open_sound"]), ("box", "DRScBarrelOpenSD"))
        self.assertEqual(barrel["stock_ref"], k(R1))                                    # the first reference walks it
        self.assertEqual(b[k(CHEST)]["flags"], 1)
        self.assertIsNone(b[k(CHEST)]["sound"])                                         # silent in Skyrim too
        urn = b[k(URN)]
        self.assertEqual(urn["flags"], 4)                                               # only the three known bits
        self.assertEqual(urn["name"], "WRBurialUrn01")                                  # no string: the EditorID
        self.assertIsNone(urn["stock_ref"])                                             # empty in Skyrim
        self.assertIsNone(urn["bounds_m"])

    def test_refs_owner_and_lock(self):
        r = self.c["refs"]
        self.assertEqual(r[k(R1)], {"base": k(BARREL), "owner": {"edid": "Hulda", "type": "NPC_"}, "lock": None})
        self.assertEqual(r[k(R2)]["owner"], {"edid": "TownWhiterunFaction", "type": "FACT", "rank": 1})
        self.assertEqual(r[k(R2)]["lock"], {"level": 25, "leveled": True, "key": None})
        # a key lock: the key is not converted, so the lock is pickable as Master
        self.assertEqual(r[k(R3)]["lock"], {"level": 100, "leveled": False, "key": k(KEY), "skyrim_level": 255})
        self.assertIsNone(r[k(R4)]["lock"])                                             # level 0: no lock
        self.assertEqual(sorted(self.c["missing"]), sorted([k(R5), k(0x99999)]))

    def test_stock_refs_and_summary(self):
        self.assertEqual(C.stock_refs(self.c), [k(R1), k(R3)])      # one per base with contents, by base key
        s = C.summary(self.c)
        self.assertIn("4 container references of 3 bases (1 empty in Skyrim), 2 owned, 2 locked", s)

    def test_sound_kinds(self):
        self.assertEqual(C.sound_kind("DRScSackOpen"), "soft")
        self.assertEqual(C.sound_kind("DRScBodyNPCOpenSD"), "soft")
        self.assertEqual(C.sound_kind("DRScNobleGeneralOpen"), "box")
        self.assertEqual(C.sound_kind("DRScDrawerEndTableOpenSD"), "box")
        self.assertIsNone(C.sound_kind(None))

    def test_lock_levels(self):
        self.assertEqual(C.lock_of(xloc(50)[1])["level"], 50)
        self.assertEqual(C.lock_of(xloc(1)[1]), {"level": 1, "leveled": False, "key": None})
        self.assertEqual(C.lock_of(xloc(40)[1])["level"], 100)          # not a Skyrim level: Master, kept for review
        self.assertIsNone(C.lock_of(b"\x19"))                            # too short to read


class BatchWiringTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "scripts", "interior", "make_skyrim_interior.py"), encoding="utf-8") as fh:
            self.py = fh.read()

    def test_containers_json_and_stock(self):
        self.assertIn('container_refs += [r for r in sub["refs"] if r.get("type") == "Container"]', self.py)
        self.assertIn('save(os.path.join(work, "containers.json"), cont)', self.py)
        self.assertIn("stock = vendor_stock_models(a.skyrim, getattr(a, \"stock_from\", \"\"), by_model, extra)", self.py)
        for flag in ("--no-containers", "--container-stock", "--exterior-containers"):
            self.assertIn(f'"{flag}"', self.py)

    def test_parser_defaults(self):
        import make_skyrim_interior as M
        a = M.parser().parse_args(["batch", "--skyrim", "x.esm", "--work", "w"])
        self.assertFalse(a.no_containers)       # containers are the default
        self.assertFalse(a.container_stock)
        self.assertEqual(a.exterior_containers, "")


class PluginSpikeTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "dotnet", "PluginSpike", "Program.cs"), encoding="utf-8") as fh:
            self.cs = fh.read()
        i = self.cs.index("FormKey? ContainerBase(string baseKey, string srcModel)")
        self.base = self.cs[i:self.cs.index("void SetLock(", i)]

    def test_container_base_from_template(self):
        self.assertIn('Environment.GetEnvironmentVariable("CONTAINER_TEMPLATE") ?? "226AF5"', self.cs)
        b = self.base
        self.assertIn("TryResolve<IContainerGetter>(contTemplate", b)
        self.assertIn('Duplicate(Id("CONT:" + baseKey))', b)        # one CONT per Skyrim base, stable id
        self.assertIn("c.Model = new Model { File = mi.model }", b)  # our converted model
        self.assertIn("(Container.Flag)(", b)
        self.assertIn("c.ForcedLocations = null", b)
        self.assertIn("StockContainer(c, stj.GetString()!)", b)      # Skyrim's contents, as the vendors' stock
        self.assertIn("mod.Containers.Add(c)", b)
        self.assertIn("c.OpenSound = sdon.OpenSound?.DeepCopy()", b)

    def test_reference_keeps_its_id_and_place(self):
        i = self.cs.index("// a Skyrim container (CONTAINERS)")
        blk = self.cs[i:i + 1600]
        self.assertIn("contRefs.TryGetValue(src, out contRef)", blk)
        self.assertIn('new PlacedObject(Id($"REFR:{cellName}:{src}"), release)', blk)   # the same FormID as the static
        self.assertIn("SetOwner(obj, contRef); SetLock(obj, contRef)", blk)
        j = self.cs.index("void SetLock(PlacedObject o, JsonElement cref)")
        self.assertIn("LockData.Flag.LeveledLock", self.cs[j:j + 500])

    def test_outdoor_containers_hide_the_static(self):
        i = self.cs.index("// ---- outdoor containers")
        blk = self.cs[i:self.cs.index("// ---- NPCs that start outdoors", i)]
        self.assertIn('Id("EXTCONT:" + csrc)', blk)
        self.assertIn("HideExteriorStatic(toff)", blk)
        self.assertIn("tco.Persistent.Add(cpo)", blk)

    def test_build_script_sets_containers(self):
        with open(os.path.join(ROOT, "tools", "owner", "riverwood_doors.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertIn('$env:CONTAINERS = Join-Path $Work "containers.json"', ps)
        self.assertIn('$args1 += @("--container-stock")', ps)
        self.assertIn("Env:CONTAINERS", ps)


if __name__ == "__main__":
    unittest.main()
