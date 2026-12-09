"""fo4sf.animfiledata and scripts/npc/animinfo_add_clips.py on synthetic tables shaped like the CK's output."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
from fo4sf import animfiledata as AF  # noqa: E402
import animinfo_add_clips as tool  # noqa: E402

DRAGON = b"3\n1\n145\n2\nactors\\s2s\\dragon\\animations\\Idle.af\nactors\\s2s\\dragon\\animations\\RunForward.af\n"
OTHER = b"3\n1\n99\n1\nactors\\s2s\\chicken\\animations\\Idle.af\n"
SUB = b"3\n1\n77\n1\nactors\\s2s\\dragon\\animations\\furniture\\Idle.af\n"


class AnimFileDataTests(unittest.TestCase):
    def test_parse_add(self):
        t = AF.parse(DRAGON)
        self.assertEqual((t.set_id, len(t.paths)), ("145", 2))
        self.assertEqual(t.to_bytes(), DRAGON)                         # round trip
        added = AF.add(t, [AF.clip_path("Actors/S2S/Dragon/Animations", "S2S_Dive"),
                           "ACTORS\\S2S\\DRAGON\\ANIMATIONS\\idle.af"])  # already there, other case
        self.assertEqual(added, ["actors\\s2s\\dragon\\animations\\S2S_Dive.af"])
        self.assertEqual(t.to_bytes(), b"3\n1\n145\n3\n" + DRAGON.split(b"\n", 4)[4]
                         + b"actors\\s2s\\dragon\\animations\\S2S_Dive.af\n")
        crlf = AF.parse(DRAGON.replace(b"\n", b"\r\n"))
        self.assertEqual(crlf.to_bytes(), DRAGON.replace(b"\n", b"\r\n"))
        with self.assertRaisesRegex(ValueError, "count 3, 2 paths"):
            AF.parse(DRAGON.replace(b"\n2\n", b"\n3\n"))
        with self.assertRaisesRegex(ValueError, "not an AnimationFileData"):
            AF.parse(b"hello\n")

    def test_tool(self):
        with tempfile.TemporaryDirectory() as d:
            tables, stale = os.path.join(d, "tables"), os.path.join(d, "stale")
            os.makedirs(tables)
            for name, data in (("145.txt", DRAGON), ("99.txt", OTHER), ("77.txt", SUB), ("x.bin", b"\0")):
                with open(os.path.join(tables, name), "wb") as fh:
                    fh.write(data)
            self.assertEqual(AF.find_set(tables, "actors\\s2s\\dragon\\animations")[1].set_id, "145")  # not 77
            report = os.path.join(d, "report.json")
            with open(report, "w", encoding="utf-8") as fh:
                json.dump({"creatures": [{"table_clips": {"folder": "actors\\s2s\\dragon\\animations",
                                                          "clips": ["S2S_Dive", "RunForward"]}}, {}]}, fh)
            with contextlib.redirect_stdout(io.StringIO()):
                tool.main(["--tables", tables, "--report", report, "--backup-dir", stale, "--dry-run"])
            self.assertFalse(os.path.exists(stale))
            with open(os.path.join(tables, "145.txt"), "rb") as fh:
                self.assertEqual(fh.read(), DRAGON)
            with contextlib.redirect_stdout(io.StringIO()):
                tool.main(["--tables", tables, "--report", report, "--backup-dir", stale])
            with open(os.path.join(stale, "145.txt"), "rb") as fh:
                self.assertEqual(fh.read(), DRAGON)                     # the original kept
            with open(os.path.join(tables, "145.txt"), "rb") as fh:
                self.assertEqual(AF.parse(fh.read()).paths[-1], "actors\\s2s\\dragon\\animations\\S2S_Dive.af")
            with contextlib.redirect_stdout(io.StringIO()):                # nothing new: no second backup needed
                tool.main(["--tables", tables, "--report", report, "--backup-dir", stale])
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
                tool.main(["--tables", tables, "--folder", "actors\\s2s\\dragon\\animations", "--clip", "S2S_Climb",
                           "--backup-dir", stale])                     # the backup would be overwritten
            with self.assertRaisesRegex(ValueError, "0 tables"):
                AF.find_set(tables, "actors\\s2s\\horse\\animations")


if __name__ == "__main__":
    unittest.main()
