"""An armor addon's texture swaps (ARMA MO2S / MO3S) reach the fitted item (2026-12-06, owner: the Whiterun guards wore
the blue Stormcloak cuirass, no yellow; Skyrim's hold guard armour is the Stormcloak mesh with the hold's texture set
swapped in by the addon). Synthetic records and shapes only."""
import json
import os
import struct
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "armor"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
from fo4sf import sfplugin, skyrimarmor  # noqa: E402
import gear_fit  # noqa: E402
import item_convert as IC  # noqa: E402
import os_convert  # noqa: E402

z = sfplugin.zs
u32 = lambda v: struct.pack("<I", v)       # noqa: E731
HDR = lambda t: struct.pack("<4sIII", t, 0, 0, 0) + bytes(8)       # noqa: E731


def mods(*entries) -> bytes:
    """A MODS / MO2S field: count, then per entry name length, name, texture set FormID, 3D index."""
    out = u32(len(entries))
    for name, fid, index in entries:
        out += u32(len(name)) + name.encode() + struct.pack("<II", fid, index)
    return out


def esm(path):
    recs = [
        (b"RACE", HDR(b"RACE"), [(b"EDID", z("NordRace"))], 0x13746),
        (b"TXST", HDR(b"TXST"), [(b"EDID", z("CloakWhiterun")), (b"TX00", z("Armor\\Cloak\\Whiterun.dds")),
                                 (b"TX01", z("Armor\\Cloak\\Whiterun_n.dds"))], 0x5A3),
        (b"TXST", HDR(b"TXST"), [(b"EDID", z("CloakWhiterunF")), (b"TX00", z("Armor\\Cloak\\WhiterunF.dds"))], 0x50E),
        (b"ARMA", HDR(b"ARMA"), [(b"EDID", z("CuirassWhiterunAA")), (b"BODT", u32(1 << 2) + bytes(4) + u32(0)),
                                 (b"RNAM", u32(0x13746)), (b"MOD2", z("armor\\cuirassm_1.nif")),
                                 (b"MO2S", mods(("Cloak", 0x5A3, 1))), (b"MOD3", z("armor\\cuirassf_1.nif")),
                                 (b"MO3S", mods(("CloakF", 0x50E, 0)))], 0x900),
        (b"ARMA", HDR(b"ARMA"), [(b"EDID", z("CuirassAA")), (b"BODT", u32(1 << 2) + bytes(4) + u32(0)),
                                 (b"RNAM", u32(0x13746)), (b"MOD2", z("armor\\cuirassm_1.nif"))], 0x901),
        (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("CuirassWhiterun")), (b"BODT", u32(1 << 2) + bytes(4) + u32(0)),
                                 (b"MODL", u32(0x900))], 0x910),
        (b"ARMO", HDR(b"ARMO"), [(b"EDID", z("Cuirass")), (b"BODT", u32(1 << 2) + bytes(4) + u32(0)),
                                 (b"MODL", u32(0x901))], 0x911)]
    with open(path, "wb") as fh:
        fh.write(sfplugin.build(recs, {"hedr_version": 1.7, "form_version": 44}))


class AddonSwapTests(unittest.TestCase):
    def test_swaps_read_per_sex_and_carried_by_worn_meshes(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "Skyrim.esm")
            esm(path)
            inv = skyrimarmor.read_armor(path)
            self.assertEqual(inv["arma"][0x900]["male_alt"], [["Cloak", 0x5A3, 1]])
            self.assertEqual(inv["arma"][0x900]["female_alt"], [["CloakF", 0x50E, 0]])
            male = os_convert.worn_meshes(inv, [0x910], "NordRace", False)
            female = os_convert.worn_meshes(inv, [0x910], "NordRace", True)
            plain = os_convert.worn_meshes(inv, [0x911], "NordRace", True)     # no female model: the male one
            self.assertEqual(male[0]["alt"], [["Cloak", 0x5A3, 1]])
            self.assertEqual(female[0]["alt"], [["CloakF", 0x50E, 0]])
            self.assertNotIn("alt", plain[0])
            self.assertEqual(os_convert.alt_signature(plain), "")
            self.assertNotEqual(os_convert.alt_signature(male), os_convert.alt_signature(female))
            self.assertEqual(os_convert.alt_signature(json.loads(json.dumps(male))), os_convert.alt_signature(male))

            sets = gear_fit.texture_sets(path, {0x5A3, 0x50E})
            self.assertEqual(sets[0x5A3][:2], ["textures\\Armor\\Cloak\\Whiterun.dds",
                                               "textures\\Armor\\Cloak\\Whiterun_n.dds"])
            alts = gear_fit.mesh_alts(male + plain, sets)
            self.assertEqual(alts[0], [{"name": "Cloak", "index": 1, "textures": sets[0x5A3]}])
            self.assertEqual(alts[1], [])

    def test_swapped_shape_takes_the_set_others_keep_theirs(self):
        shapes = [types.SimpleNamespace(name=b"Body", block=3, shader_ref=10),
                  types.SimpleNamespace(name=b"cloak", block=7, shader_ref=11)]
        own = {10: ["textures\\body.dds", "textures\\body_n.dds"], 11: ["textures\\blue.dds", "textures\\blue_n.dds"]}
        alt = [{"name": "Cloak", "index": 1, "textures": ["textures\\yellow.dds", ""] + [""] * 6}]
        with mock.patch.object(gear_fit.nifmod, "parse", lambda b: object()), \
                mock.patch.object(gear_fit.skyrimskin, "skinned_shapes", lambda n: shapes), \
                mock.patch("fo4sf.skyrimnif.texture_set", lambda n, ref: list(own[ref])):
            got = gear_fit.shape_textures(b"", alt)
            self.assertEqual(got["Body"], own[10])
            self.assertEqual(got["cloak"][:2], ["textures\\yellow.dds", "textures\\blue_n.dds"])   # own normal kept
            self.assertEqual(gear_fit.shape_textures(b"")["cloak"], own[11])

            seen = {}
            conv = types.SimpleNamespace(neutral="neutral", material_errors={})
            conv._shape_material = lambda n, s, **k: seen.setdefault(s.name, dict(conv._alt_by_block).get(s.block))
            gear_fit.shape_materials(conv, b"", None, alt)
            self.assertIsNone(seen[b"Body"])
            self.assertEqual(seen[b"cloak"][0], "textures\\yellow.dds")
            self.assertEqual(conv._alt_by_block, {})                       # not left on the converter


class RefitTests(unittest.TestCase):
    def test_fits_made_without_the_swaps_are_fitted_again(self):
        """A stage report without the item's swaps (fits from before 2026-12-06) is fitted again, the male one and
        --reuse-staged included; one made with them is reused; items without swaps keep their old reports."""
        calls = []

        def fit(a, edid, sex, fit_args):
            calls.append((edid, sex))
            return {"rows": [{"shape": "x"}]}

        def report(out, edid, sex, meshes):
            with open(IC.stage_report(out, f"Items\\{edid}_{IC.TAG[sex]}"), "w", encoding="utf-8") as fh:
                json.dump({"records": {"stage": [{"shape": "x"}]}, "meshes": meshes}, fh)

        swapped = [{"mesh": "meshes\\armor\\cuirassm_1.nif", "alt": [["Cloak", 0x5A3, 1]]}]
        sig = os_convert.alt_signature(swapped)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(IC, "fit_item", fit), \
                mock.patch("builtins.print"):
            os.makedirs(os.path.join(d, "_staging"))
            a = types.SimpleNamespace(out=d, race="NordRace", helmets=False, refit=False, reuse_staged=True)
            for edid in ("CuirassWhiterun", "Cuirass"):
                report(d, edid, "male", [{"mesh": "meshes\\armor\\cuirassm_1.nif"}])     # old report: no "alt"
            IC.fit_or_reuse(a, "CuirassWhiterun", "male", [], {}, alt=sig)
            IC.fit_or_reuse(a, "Cuirass", "male", [], {}, alt="")
            self.assertEqual(calls, [("CuirassWhiterun", "male")])
            calls.clear()
            report(d, "CuirassWhiterun", "male", swapped)                 # what gear_fit now writes
            IC.fit_or_reuse(a, "CuirassWhiterun", "male", [], {}, alt=sig)
            self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
