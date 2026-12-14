"""The stair-ramp code out of the model checkpoint signature (2026-12-10, owner: "will this rebuild ANYTHING else ... I
don't want to get stuck in a hours long process"): a per-model ramp digest instead, so a stair change reconverts only
the models whose ramps it changes; and signature migrations, so checkpoints made before a no-effect code move stay."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "terrain"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from fo4sf import checkpoints, skyrimconvert, stairramp  # noqa: E402
from test_stairramp import stairs  # noqa: E402
import make_skyrim_objects as MSO  # noqa: E402


def sig(**content):
    base = {"src/fo4sf/nif.py": "n1", "src/fo4sf/skyrimconvert.py": "c1", "src/fo4sf/stairramp.py": "s1",
            "make_skyrim_objects convert": "m1"}
    base.update(content)
    return {"version": 1, "kind": "skyrim", "archives": [["a.bsa", 1, 2]],
            "content": {k: v for k, v in base.items() if v is not None}, "stair_layer": 31}


MOVE = {"dropped": ["src/fo4sf/stairramp.py"],
        "changed": {"src/fo4sf/skyrimconvert.py": ["c1", "c2"], "make_skyrim_objects convert": ["m1", "m2"]}}


class SignatureMigrationTests(unittest.TestCase):
    def test_a_migration_keeps_checkpoints_made_before_it(self):
        old = sig()
        now = sig(**{"src/fo4sf/stairramp.py": None, "src/fo4sf/skyrimconvert.py": "c2",
                     "make_skyrim_objects convert": "m2"})
        self.assertTrue(checkpoints.signature_matches(now, now))
        self.assertFalse(checkpoints.signature_matches(old, now))                  # no migration: rebuilt
        self.assertTrue(checkpoints.signature_matches(old, now, [MOVE]))
        self.assertTrue(checkpoints.signature_matches(old, now, [{"dropped": ["x"]}, MOVE]))

    def test_only_the_files_it_names_and_only_between_its_digests(self):
        old = sig()
        now = dict(sig(**{"src/fo4sf/stairramp.py": None, "src/fo4sf/skyrimconvert.py": "c2",
                          "make_skyrim_objects convert": "m2"}))
        later = sig(**{"src/fo4sf/stairramp.py": None, "src/fo4sf/skyrimconvert.py": "c3",
                       "make_skyrim_objects convert": "m2"})
        self.assertFalse(checkpoints.signature_matches(old, later, [MOVE]))         # changed again since: rebuilt
        other = sig(**{"src/fo4sf/nif.py": "n2"})
        self.assertFalse(checkpoints.signature_matches(other, now, [MOVE]))         # another file changed
        older = sig(**{"src/fo4sf/skyrimconvert.py": "c0"})
        self.assertFalse(checkpoints.signature_matches(older, now, [MOVE]))         # made before an earlier change
        kept = sig(**{"src/fo4sf/skyrimconvert.py": "c2", "make_skyrim_objects convert": "m2"})
        self.assertFalse(checkpoints.signature_matches(old, kept, [MOVE]))          # the dropped file still hashed
        boxes = dict(now, stair_layer=None)
        self.assertFalse(checkpoints.signature_matches(old, boxes, [MOVE]))         # not code: never migrated
        self.assertFalse(checkpoints.signature_matches(None, now, [MOVE]))

    def test_load_takes_a_migrated_checkpoint_and_update_rewrites_it_without_rehashing(self):
        old = sig()
        now = sig(**{"src/fo4sf/stairramp.py": None, "src/fo4sf/skyrimconvert.py": "c2",
                     "make_skyrim_objects convert": "m2"})
        result = {"ok": True, "out_name": "skyrim/a", "shapes": 1, "fallback_materials": 0}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(checkpoints, "output_inventory", return_value={"meshes/skyrim/a.nif": "d"}) as inv:
            checkpoints.Checkpoints(tmp, old).save("meshes\\a.nif", result)
            self.assertIsNone(checkpoints.Checkpoints(tmp, now).load("meshes\\a.nif"))
            cache = checkpoints.Checkpoints(tmp, now, migrations=[MOVE])
            r = cache.load("meshes\\a.nif")
            self.assertEqual(r, result)
            calls = inv.call_count
            cache.update("meshes\\a.nif", dict(r, stair={"key": "k", "digest": "none"}))
            self.assertEqual(inv.call_count, calls)                                 # outputs from load, not hashed again
            again = checkpoints.Checkpoints(tmp, now).load("meshes\\a.nif")       # now under the current signature
            self.assertEqual(again["stair"], {"key": "k", "digest": "none"})

    def test_the_migrations_file(self):
        moves = json.loads(Path(MSO.CHECKPOINT_MIGRATIONS).read_text(encoding="utf-8"))
        self.assertIsInstance(moves, list)
        for m in moves:
            self.assertTrue(set(m) <= {"date", "why", "dropped", "changed"}, m)
            for k, v in m.get("changed", {}).items():
                self.assertEqual(len(v), 2, k)
        self.assertEqual(MSO.checkpoint_migrations(), moves)


class RampDigestTests(unittest.TestCase):
    def test_digest(self):
        m = stairs()
        p, t, _r = stairramp.stair_ramps(m.P, m.T)
        self.assertTrue(t)
        d = stairramp.ramp_digest(p, t)
        self.assertEqual(d, stairramp.ramp_digest(list(p), list(t)))
        self.assertEqual(stairramp.ramp_digest([], []), "none")
        moved = [(x, y, z + 0.001) for x, y, z in p]
        self.assertNotEqual(stairramp.ramp_digest(moved, t), d)
        self.assertEqual(stairramp.ramp_digest([(0.0, -0.0, 1e-9)], [(0, 0, 0)]),
                         stairramp.ramp_digest([(0.0, 0.0, 0.0)], [(0, 0, 0)]))


class StairInputTests(unittest.TestCase):
    """skyrimconvert.stair_ramps_for: what native_collision adds, from Skyrim collision bodies (game units)."""

    def bodies(self, layer=1):
        m = stairs()
        return [(layer, [(x / skyrimconvert.UNIT, y / skyrimconvert.UNIT, z / skyrimconvert.UNIT) for x, y, z in m.P],
                 m.T)], m

    def test_same_ramps_as_the_stair_code(self):
        b, m = self.bodies()
        p, t, r = skyrimconvert.stair_ramps_for(b)
        want = stairramp.stair_ramps(m.P, m.T)
        self.assertEqual(stairramp.ramp_digest(p, t), stairramp.ramp_digest(want[0], want[1]))
        self.assertEqual(r, want[2])

    def test_none(self):
        b, _m = self.bodies()
        self.assertEqual(skyrimconvert.stair_ramps_for(b, None), ([], [], []))           # --stair-ramp-layer 0
        helper = [(skyrimconvert.STAIR_HELPER_LAYER, [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)])]
        self.assertEqual(skyrimconvert.stair_ramps_for(b + helper), ([], [], []))        # its own stair helpers
        trigger, _m = self.bodies(layer=12)
        self.assertEqual(skyrimconvert.stair_ramps_for(trigger), ([], [], []))           # not solid
        self.assertEqual(skyrimconvert.stair_ramps_for([]), ([], [], []))


class StairKeyTests(unittest.TestCase):
    def test_the_stair_code_is_not_in_the_global_signature(self):
        real = [p.stem for p in MSO.converter_modules(Path(ROOT, "src", "fo4sf"))]
        self.assertIn("skyrimconvert", real)
        self.assertNotIn("stairramp", real)
        self.assertEqual(len(MSO.stair_key()), 16)

    def test_relevant_and_previous_digest(self):
        native = {"collision_report": {"source": "skyrim-native"}}
        self.assertTrue(MSO.stair_relevant(native))
        self.assertTrue(MSO.stair_relevant({"collision_report": {"source": "skyrim-columns", "native_error": "X"}}))
        self.assertFalse(MSO.stair_relevant({"collision_report": {"source": "skyrim-columns"}}))
        self.assertFalse(MSO.stair_relevant({}))
        self.assertEqual(MSO.previous_stair_digest(native), "none")                        # before the key, no ramps
        self.assertIsNone(MSO.previous_stair_digest(
            {"collision_report": {"source": "skyrim-native", "stair_ramps": [{"steps": 4}]}}))  # had ramps: unknown
        self.assertIsNone(MSO.previous_stair_digest({"collision_report": {"native_error": "X"}}))
        self.assertEqual(MSO.previous_stair_digest(dict(native, stair={"key": "k", "digest": "abc"})), "abc")

    def test_stair_check(self):
        b, m = StairInputTests().bodies()
        memo = {}
        with mock.patch.object(skyrimconvert, "placed_stair_ramps",
                               side_effect=lambda arc, nif, layer: skyrimconvert.stair_ramps_for(b, layer)) as f:
            d = MSO.stair_check(None, "meshes\\s.nif", 31, memo)
            self.assertEqual(MSO.stair_check(None, "meshes\\s.nif", 31, memo), d)       # alt-texture copy: memo
            self.assertEqual(f.call_count, 1)
        want = stairramp.stair_ramps(m.P, m.T)
        self.assertEqual(d, stairramp.ramp_digest(want[0], want[1]))
        with mock.patch.object(skyrimconvert, "placed_stair_ramps", side_effect=FileNotFoundError("x")):
            self.assertIsNone(MSO.stair_check(None, "meshes\\gone.nif", 31, {}))        # unknown: reconverted


if __name__ == "__main__":
    unittest.main()
