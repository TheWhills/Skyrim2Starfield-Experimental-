"""fo4sf.creature_weapons on synthetic records: a creature's own attack copies give Starfield's combat AI Skyrim's
breath range and unarmed reach, and leave the vanilla records alone."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import creature_weapons as CW, sfplugin  # noqa: E402

PROJ_FID, AMMO_FID, WEAP_FID, UNARMED_FID = 0x3CC1E9, 0x297F4, 0x297F6, 0x1E4235
H = b"\0" * 16


def proj(gravity=0.0, rng=12.0):
    prod = struct.pack("<I3f", 0, gravity, 10.0, rng) + b"\x11" * 20
    return b"PROJ", H, [(b"EDID", sfplugin.zs("Creature_Flamethrower_Projectile")), (b"PROD", prod)], PROJ_FID


def ammo():
    return b"AMMO", H, [(b"EDID", sfplugin.zs("AmmoCreatureFire")),
                        (b"DNAM", struct.pack("<I", PROJ_FID) + b"\x02" + b"\0" * 11)], AMMO_FID


def weapon(out_of_range=0.5):
    # the vanilla flamethrower's WDMG: damage 18, falloff 1 - 10 m, out-of-range multiplier 0.5 (Starfield.esm 000297F6)
    wdmg = bytearray(b"\x07" * 0x3e)
    struct.pack_into("<4f", wdmg, 0, 18.0, 1.0, 10.0, out_of_range)
    return b"WEAP", H, [(b"EDID", sfplugin.zs("CreatureRangedAttack_Mouth1_Fire")),
                        (b"WAM2", struct.pack("<I", AMMO_FID) + b"\0" * 19), (b"WDMG", bytes(wdmg)),
                        (b"WMEL", bytes.fromhex("020000c0400000803f01000000"))], WEAP_FID


def unarmed():
    return b"WEAP", H, [(b"EDID", sfplugin.zs("UnarmedFlyerA_Base")),
                        (b"WMEL", bytes.fromhex("02cccccccc0000803f01000000"))], UNARMED_FID


def sub(rec, sig):
    return next(d for s, d in rec[2] if s == sig)


class TestCreatureWeapons(unittest.TestCase):
    def test_form_ids_are_fixed_per_slot_and_distinct(self):
        a, b = CW.form_ids(7), CW.form_ids(8)
        self.assertEqual(a, CW.form_ids(7))
        self.assertEqual(len(set(a.values()) | set(b.values())), 8)
        self.assertEqual(a["projectile"], sfplugin.new_form_id(CW.WEAPON_OBJECTS + 7 * CW.WEAPONS_PER_CREATURE))

    def test_ranged_copies_reach_skyrims_range(self):
        fids = CW.form_ids(3)
        w, a, p = weapon(), ammo(), proj()
        (np, na, nw), changes = CW.ranged_records(w, a, p, 28.57, fids, "S2S_Dragon")
        # the AI's range is 0.9 x the projectile's range (FUN_141c246f0)
        self.assertAlmostEqual(struct.unpack_from("<f", sub(np, b"PROD"), 12)[0] * 0.9, 28.57, places=3)
        self.assertEqual(sub(np, b"PROD")[16:], sub(p, b"PROD")[16:])
        self.assertEqual(struct.unpack_from("<I", sub(na, b"DNAM"))[0], fids["projectile"])
        self.assertEqual(sub(na, b"DNAM")[4:], sub(a, b"DNAM")[4:])
        self.assertEqual(struct.unpack_from("<I", sub(nw, b"WAM2"))[0], fids["ammo"])
        self.assertEqual([r[3] for r in (np, na, nw)], [fids["projectile"], fids["ammo"], fids["weapon"]])
        self.assertEqual(sfplugin.edid(nw[2]), "S2S_Dragon_Attack")
        # the falloff covers the whole range, so the AI's optimal range is its half-way point (FUN_141bb5350)
        wd, old = sub(nw, b"WDMG"), sub(w, b"WDMG")
        self.assertEqual(struct.unpack_from("<4f", wd, 0), (18.0, *struct.unpack("<2f", struct.pack("<2f", 28.57, 28.57)), 0.5))
        self.assertEqual(len(wd), len(old))
        self.assertEqual(wd[:4] + wd[0x0C:], old[:4] + old[0x0C:])
        self.assertEqual(struct.unpack_from("<2f", old, 4), (1.0, 10.0))   # the vanilla weapon is left alone
        self.assertIn("1.00 - 10.00 -> 28.57 - 28.57 m (AI optimal range 14.29 m)", changes[2])
        # the vanilla records are left alone
        self.assertEqual(struct.unpack_from("<f", sub(p, b"PROD"), 12)[0], 12.0)
        self.assertEqual(struct.unpack_from("<I", sub(w, b"WAM2"))[0], AMMO_FID)
        self.assertEqual(len(changes), 3)

    def test_ranged_refuses_what_the_rule_does_not_cover(self):
        fids = CW.form_ids(0)
        with self.assertRaises(ValueError):    # a falling projectile's range is ballistic
            CW.ranged_records(weapon(), ammo(), proj(gravity=1.0), 28.57, fids, "S2S_X")
        with self.assertRaises(ValueError):    # then the weapon's own max range counts too
            CW.ranged_records(weapon(out_of_range=0.0), ammo(), proj(), 28.57, fids, "S2S_X")
        other = (b"AMMO", H, [(b"EDID", sfplugin.zs("A")), (b"DNAM", struct.pack("<I", 0x1234) + b"\0" * 12)], AMMO_FID)
        with self.assertRaises(ValueError):
            CW.ranged_records(weapon(), other, proj(), 28.57, fids, "S2S_X")

    def test_unarmed_reach_from_skyrim(self):
        data = bytearray(164)
        struct.pack_into("<f", data, 100, 256.0)
        reach = CW.skyrim_unarmed_reach(bytes(data))
        self.assertAlmostEqual(reach, 256 / 70)
        self.assertIsNone(CW.skyrim_unarmed_reach(b"\0" * 20))
        rec, change = CW.unarmed_record(unarmed(), reach, 1.0, 0x01000505, "S2S_Dragon")
        wmel = sub(rec, b"WMEL")
        # reach in metres = fCombatDistance (2.0) x WMEL float at 5 x height (FUN_141c172f0)
        self.assertAlmostEqual(2.0 * struct.unpack_from("<f", wmel, 5)[0], reach, places=5)
        self.assertEqual(wmel[:5] + wmel[9:], bytes.fromhex("02cccccccc01000000"))
        self.assertEqual(rec[3], 0x01000505)
        self.assertIn("reach 1.000 ->", change)
        tall, _c = CW.unarmed_record(unarmed(), reach, 2.0, 0x01000505, "S2S_Dragon")
        self.assertAlmostEqual(struct.unpack_from("<f", sub(tall, b"WMEL"), 5)[0] * 2.0 * 2.0, reach, places=5)

    def test_set_unarmed(self):
        subs = [(b"EDID", sfplugin.zs("R")), (b"UNWP", struct.pack("<I", UNARMED_FID)), (b"UNAM", struct.pack("<f", 3))]
        out, ch = CW.set_unarmed(subs, 0x01000505)
        self.assertEqual(out[1], (b"UNWP", struct.pack("<I", 0x01000505)))
        self.assertEqual(out[2], subs[2])
        self.assertEqual(ch, ["UNWP 001E4235 -> 01000505"])
        with self.assertRaises(ValueError):
            CW.set_unarmed(subs[:1], 1)


if __name__ == "__main__":
    unittest.main()
