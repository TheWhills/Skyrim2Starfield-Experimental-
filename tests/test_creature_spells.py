"""fo4sf.creature_spells on synthetic records: a Skyrim shout becomes a spell Starfield's combat AI casts (a copy of a
Starborn power firing our projectile), its idle sends Skyrim's graph the inhale, and the exhale releases it; and
S2SBehavior's breath lines in follow mode."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from fo4sf import creature_spells as CS, sfplugin, skyrim_breath  # noqa: E402

H = b"\0" * 16
EFFECT_FID, SPELL_FID, PROJ_FID = 0x0022AC13, 0x00226A10, 0x01000500


def effect():
    data = bytearray(136)
    struct.pack_into("<I", data, CS.MGEF_PROJECTILE, 0x0022AC00)      # the template's beam projectile
    data[0] = 0x55
    return b"MGEF", H, [(b"EDID", sfplugin.zs("ArtifactPowerParticleBeam_AIUse")), (b"DATA", bytes(data)),
                        (b"DNAM", b"\0" * 4)], EFFECT_FID


def spell(etyp=CS.VOICE_SLOT, efids=(EFFECT_FID,)):
    # AIPower_ParticleBeam's SPIT (Starfield.esm): cost 5, flags 1, Spell, charge 0, fire-and-forget, aimed
    spit = bytes.fromhex("050000000100000000000000000102000000000000000000000000")
    subs = [(b"EDID", sfplugin.zs("AIPower_ParticleBeam")), (b"ETYP", struct.pack("<I", etyp)), (b"SPIT", spit)]
    subs += [(b"EFID", struct.pack("<I", f)) for f in efids] + [(b"EFIT", b"\0" * 12)]
    return b"SPEL", H, subs, SPELL_FID


def cast_target(prev=0):
    return b"IDLE", H, [(b"EDID", sfplugin.zs("Creature_Root_ArtifactPower_CastTarget")),
                        (b"CTDA", b"\1" + b"\0" * 31), (b"DNAM", b"x.agx\0"), (b"ENAM", b"CastTargetStart\0"),
                        (b"ANAM", struct.pack("<II", CS.ARTIFACT_POWER_ROOT, prev)), (b"FNAM", b"\0")], 0x0006A366


def sub(rec, sig):
    return next(bytes(d) for s, d in rec[2] if s == sig)


class TestCreatureSpells(unittest.TestCase):
    def test_form_ids_fixed_and_below_the_idles(self):
        a, b = CS.form_ids(5), CS.form_ids(6)
        self.assertEqual(a, CS.form_ids(5))
        self.assertEqual(len(set(a.values()) | set(b.values())), 6)
        self.assertLess(max(CS.form_ids(60).values()) & 0xFFFFFF, sfplugin.new_form_id(0x800) & 0xFFFFFF)

    def test_spell_records(self):
        fids = CS.form_ids(3)
        (eff, sp), changes = CS.spell_records(spell(), effect(), PROJ_FID, fids, "S2S_Dragon", "DragonFireBreathShout01")
        self.assertEqual((eff[3], sp[3]), (fids["effect"], fids["spell"]))
        self.assertEqual(struct.unpack_from("<I", sub(eff, b"DATA"), CS.MGEF_PROJECTILE)[0], PROJ_FID)
        self.assertEqual(sub(eff, b"DATA")[0], 0x55)                       # the rest of the effect is the template's
        cost, flags, typ, charge, cast, target, dur, rng, perk = CS.SPIT.unpack(sub(sp, b"SPIT"))
        self.assertEqual((cost, flags, typ, cast, target), (0, 1, CS.SPELL_TYPE_SPELL, CS.FIRE_AND_FORGET, CS.AIMED))
        self.assertEqual(struct.unpack("<I", sub(sp, b"EFID"))[0], fids["effect"])
        self.assertEqual(struct.unpack("<I", sub(sp, b"ETYP"))[0], CS.VOICE_SLOT)
        self.assertEqual(sfplugin.edid(sp[2]), "S2S_Dragon_BreathSpell")
        self.assertIn("DragonFireBreathShout01", changes[1])
        # the template is left alone
        self.assertEqual(CS.SPIT.unpack(sub(spell(), b"SPIT"))[0], 5)

    def test_spell_records_refuse_what_the_rule_does_not_cover(self):
        fids = CS.form_ids(0)
        with self.assertRaises(ValueError):             # not the Voice slot: no idle answers its cast
            CS.spell_records(spell(etyp=0x13F44), effect(), PROJ_FID, fids, "S2S_X")
        with self.assertRaises(ValueError):             # two effects: which one fires the breath is not known
            CS.spell_records(spell(efids=(EFFECT_FID, 0x1234)), effect(), PROJ_FID, fids, "S2S_X")

    def test_add_spells_after_rnam(self):
        subs = [(b"EDID", b"x\0"), (b"RNAM", b"\1\0\0\1"), (b"ECOR", b""), (b"AIDT", b"")]
        out, ch = CS.add_spells(subs, [0x01000701])
        self.assertEqual([s for s, _d in out], [b"EDID", b"RNAM", b"SPLO", b"ECOR", b"AIDT"])
        self.assertEqual(ch, ["SPLO + 01000701"])
        again, ch2 = CS.add_spells(out, [0x01000701, 0x01000702])
        self.assertEqual([struct.unpack("<I", d)[0] for s, d in again if s == b"SPLO"], [0x01000701, 0x01000702])
        self.assertEqual(ch2, ["SPLO + 01000702"])
        with self.assertRaises(ValueError):
            CS.add_spells([(b"EDID", b"x\0")], [1])

    def test_cast_idles(self):
        (ours, relinked), ch = CS.cast_idles(cast_target(), H, 0x01000702, "S2S_Dragon",
                                             "AnimTextData\\Tables\\Graphs\\Creature_Root.agx", 0x010000DC)
        self.assertEqual(sub(ours, b"ENAM"), b"shoutStart\0")
        self.assertEqual(struct.unpack("<II", sub(ours, b"ANAM")), (CS.ARTIFACT_POWER_ROOT, 0))
        ctda = sub(ours, b"CTDA")
        self.assertEqual(len(ctda), 32)
        self.assertEqual(struct.unpack_from("<H", ctda, 8)[0], CS.GET_IS_RACE)
        self.assertEqual(struct.unpack_from("<I", ctda, 12)[0], 0x010000DC)
        self.assertEqual(struct.unpack_from("<f", ctda, 4)[0], 1.0)
        self.assertEqual(struct.unpack_from("<i", ctda, 28)[0], -1)
        # the vanilla idle keeps everything but its previous sibling, now ours
        self.assertEqual(relinked[3], 0x0006A366)
        self.assertEqual(struct.unpack("<II", sub(relinked, b"ANAM")), (CS.ARTIFACT_POWER_ROOT, 0x01000702))
        self.assertEqual([s for s, _d in relinked[2]], [s for s, _d in cast_target()[2]])
        self.assertEqual(sub(relinked, b"ENAM"), b"CastTargetStart\0")
        with self.assertRaises(ValueError):             # not first any more: the order the rule relies on changed
            CS.cast_idles(cast_target(prev=0x1234), H, 1, "S", "g", 2)

    def test_condition_matches_the_vanilla_layout(self):
        # Creature_Root_ArtifactPower_CastTarget's first condition, Starfield.esm
        vanilla = bytes.fromhex("010000000000803f3c02000002000000000000000000000000000000ffffffff")
        self.assertEqual(CS.condition(572, 1.0, 2, op=1), vanilla)

    def test_cast_nodes(self):
        # the caster's names (FUN_1417455d0): a Voice spell fires from WeaponLeft, hand spells from the hand nodes
        self.assertEqual(CS.cast_nodes("NPC Head MagicNode [Hmag]"), [("WeaponLeft", "NPC Head MagicNode [Hmag]")])
        self.assertEqual(CS.CAST_NODE_BY_SOURCE[0], "NPC L MagicNode [LMag]")
        with self.assertRaises(ValueError):
            CS.cast_nodes("")

    def test_fire_event_aliases(self):
        kept = [(3, "FlapThrustBegin"), (12, "Voice_SpellFire_Event"), (20, "voice_spellfire_event")]
        self.assertEqual(CS.fire_event_aliases(kept), [(12, "SpellFireLeftHand"), (20, "SpellFireLeftHand")])
        self.assertEqual(CS.fire_event_aliases(kept + [(12, "SpellFireLeftHand")]), [(20, "SpellFireLeftHand")])
        self.assertEqual(CS.fire_event_aliases([(1, "HitFrame")]), [])


class TestBreathFollow(unittest.TestCase):
    PROGRAM = ("S2SBehavior 1\nrace R\nmachine BHR_Shout ST_Idle ST_Shout_Inhale_Firebreath\n"
               "state ST_Idle BHR_Shout S2SSt1\nstate ST_Shout_Inhale_Firebreath BHR_Shout S2SSt2\n"
               "state ST_Hover_Shout_Inhale_Fireball BHR_Shout S2SSt3\nstate ST_Shout_Exhale_Firebreath BHR_Shout S2SSt4\n"
               "end\n")
    BREATH = {"shout": "S", "spell": "s", "stream": 2.4, "range": 28.57, "recovery": 5.0}

    def test_inhale_states(self):
        self.assertEqual(skyrim_breath.inhale_states(self.PROGRAM),
                         ["ST_Shout_Inhale_Firebreath", "ST_Hover_Shout_Inhale_Fireball"])

    def test_follow_lines_fire_nothing(self):
        ev = ("shoutStart", "shoutRelease", "shoutStop")
        out = skyrim_breath.lines(self.BREATH, "000297F6", "000297F4", 0.3, ev,
                                  follow=skyrim_breath.inhale_states(self.PROGRAM))
        self.assertIn("breath follow ST_Shout_Inhale_Firebreath ST_Hover_Shout_Inhale_Fireball\n", out)
        self.assertNotIn("breath weapon", out)
        plain = skyrim_breath.lines(self.BREATH, "000297F6", "000297F4", 0.3, ev)
        self.assertIn("breath weapon 000297F6 000297F4 0.3", plain)
        self.assertNotIn("follow", plain)


if __name__ == "__main__":
    unittest.main()
