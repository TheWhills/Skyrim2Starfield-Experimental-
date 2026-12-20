import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "game"))
import actor_probe as A  # noqa: E402
from fo4sf import sfplugin  # noqa: E402

z = sfplugin.zs
HDR = struct.pack("<4sIII", b"NPC_", 0, 0, 0x0100081B) + bytes(8)


class ActorProbeTests(unittest.TestCase):
    def test_vmad(self):
        # Starfield.esm NPC_ COM_CoraCoe's VMAD (eliteCrewDebugScript) has this layout byte for byte
        want = bytes.fromhex("0600020001001400656c697465637265776465627567736372697074000000")
        self.assertEqual(A.vmad("elitecrewdebugscript"), want)

    def test_probe_records(self):
        recs = [(b"NPC_", HDR, [(b"EDID", z("S2S_Dragon")), (b"VMAD", b"old"), (b"OBND", bytes(12))], 0x0100081B),
                (b"NPC_", HDR, [(b"EDID", z("S2S_Wolf")), (b"OBND", bytes(12))], 0x0100081C),
                (b"RACE", HDR, [(b"EDID", z("S2S_Dragon"))], 0x01000818)]
        out = A.probe_records(recs, ["s2s_dragon"])
        self.assertEqual(len(out), 1)
        self.assertEqual([s for s, _d in out[0][2]], [b"EDID", b"VMAD", b"OBND"])
        self.assertEqual(out[0][2][1][1], A.vmad(A.SCRIPT))
        self.assertEqual(out[0][3], 0x0100081B)
        with self.assertRaises(ValueError):
            A.probe_records(recs, ["S2S_Bear"])

    def test_race_records(self):
        dat2 = bytes(range(32)) + struct.pack("<Q", 1 << 8 | 1 << 2) + b"tail"
        recs = [(b"RACE", HDR, [(b"EDID", z("S2S_DragonRace")), (b"DAT2", dat2), (b"FULL", b"x")], 0x01000818),
                (b"RACE", HDR, [(b"EDID", z("S2S_WolfRace")), (b"DAT2", dat2)], 0x01000819)]
        out = A.race_records(recs, ["s2s_dragonrace:Flies", "S2S_DragonRace:-walks"])
        self.assertEqual(len(out), 1)
        d = dict(out[0][2])[b"DAT2"]
        self.assertEqual(struct.unpack_from("<Q", d, 32)[0], 1 << 7 | 1 << 2)
        self.assertEqual(d[:32] + d[40:], dat2[:32] + dat2[40:])
        self.assertEqual([s for s, _d in out[0][2]], [b"EDID", b"DAT2", b"FULL"])
        with self.assertRaises(ValueError):
            A.race_records(recs, ["S2S_DragonRace:Wings"])
        with self.assertRaises(ValueError):
            A.race_records(recs, ["S2S_BearRace:Flies"])

    def test_idle_records(self):
        hdr = b"IDLE" + bytes(20)
        recs = [(b"IDLE", hdr, [(b"EDID", b"X\0"), (b"DNAM", b"Graphs\\Flyer.agx\0"), (b"ENAM", b"HoverStart\0")], 0x01000900)]
        out = A.idle_records(recs, ["AttackEnd", "FlyStartCruise"], 2)
        self.assertEqual([f for _t, _h, _s, f in out], [0x02000800, 0x02000801])
        subs = dict(out[1][2])
        self.assertEqual(subs[b"ENAM"], b"FlyStartCruise\0")
        self.assertEqual(subs[b"DNAM"], b"Graphs\\Flyer.agx\0")
        self.assertEqual(subs[b"ANAM"], bytes(8))
        self.assertEqual(sfplugin.edid(out[0][2]), "S2SProbe_SendAttackEnd")
        with self.assertRaises(ValueError):
            A.idle_records([], ["AttackEnd"], 2)

    def test_stale(self):
        info = {"hedr_version": 0.96, "form_version": 555}
        dat2 = bytes(32) + struct.pack("<Q", 0x2420400108819) + struct.pack("<f", 5.71)
        race = (b"RACE", HDR, [(b"EDID", z("S2S_DragonRace")), (b"DAT2", dat2), (b"UNWP", struct.pack("<I", 0x01000D1B))],
                0x01000818)
        npc = (b"NPC_", HDR, [(b"EDID", z("S2S_Dragon")), (b"CNTO", struct.pack("<Ii", 0x01000D1A, 1))], 0x0100081B)
        with tempfile.TemporaryDirectory() as d:
            plugin, probe = os.path.join(d, "S2SCreatures.esm"), os.path.join(d, "S2SProbe.esm")

            def write(path, recs):
                with open(path, "wb") as fh:
                    fh.write(sfplugin.build(recs, info))
            write(plugin, [race, npc])
            # a fresh probe: the NPC with the probe's VMAD, the race with Flies set - matches
            write(probe, A.race_records([race], ["S2S_DragonRace:Flies"]) + A.probe_records([npc], ["S2S_Dragon"]))
            self.assertEqual(A.stale(probe, plugin), [])
            # the plugin rebuilt since: new inventory, new flight radius - the probe masks both
            npc2 = npc[:2] + ([(b"EDID", z("S2S_Dragon")), (b"CNTO", struct.pack("<Ii", 0x000297F6, 1))],) + npc[3:]
            race2 = race[:2] + ([(s, dat2[:40] + struct.pack("<f", 20.0) if s == b"DAT2" else v)
                                 for s, v in race[2]],) + race[3:]
            write(probe, A.race_records([race2], ["S2S_DragonRace:Flies"]) + A.probe_records([npc2], ["S2S_Dragon"]))
            bad = A.stale(probe, plugin)
            self.assertEqual(len(bad), 2)
            self.assertIn("DAT2", bad[0])
            self.assertIn("CNTO", bad[1])

    def test_read_log(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Papyrus.0.log")
            with open(p, "w") as fh:
                fh.write("[08:01:02] other\n[08:01:03] S2SProbe 1.25 anim WeaponFire\n"
                         "[08:01:03] S2SProbe 1.5 pos 1 2 3 dist 4\n")
            self.assertEqual(A.read_log(p), [(1.25, "anim WeaponFire"), (1.5, "pos 1 2 3 dist 4")])


if __name__ == "__main__":
    unittest.main()
