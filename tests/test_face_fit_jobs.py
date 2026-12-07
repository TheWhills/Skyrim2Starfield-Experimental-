"""face_fit --jobs (2026-12-07, owner: "get faces done not one at a time"): NPC fits in worker processes."""
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "npc"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import face_fit as S  # noqa: E402

_SEEN = {}


def fake_init(argv):
    """A worker's setup: what it was given (module level, so a spawned worker finds it)."""
    _SEEN["argv"] = argv


def fake_work(n):
    return ({"edid": n["edid"], "pid": os.getpid(), "argv": _SEEN.get("argv"),
             "blas": os.environ.get("OPENBLAS_NUM_THREADS")}, {"male" if not n["female"] else "female": {"set": 1}})


def npc(edid, female=False):
    return {"edid": edid, "female": female, "form_id": 1, "race": 0}


class FitJobsTests(unittest.TestCase):
    def test_how_many_at_once(self):
        with mock.patch.object(S.os, "cpu_count", return_value=16):
            self.assertEqual(S.fit_jobs(0, 81), 8)          # auto: half the threads
            self.assertEqual(S.fit_jobs(0, 3), 3)           # never more than there are NPCs
            self.assertEqual(S.fit_jobs(4, 81), 4)
            self.assertEqual(S.fit_jobs(4, 0), 1)
        with mock.patch.object(S.os, "cpu_count", return_value=64):
            self.assertEqual(S.fit_jobs(0, 81), 8)          # at most 8 (about 1 GB each)
        with mock.patch.object(S.os, "cpu_count", return_value=None):
            self.assertEqual(S.fit_jobs(0, 81), 1)

    def test_one_at_a_time_in_this_process(self):
        st = types.SimpleNamespace(sexes={})
        with mock.patch.object(S, "fit_one", lambda n, s: {"edid": n["edid"], "pid": os.getpid()}):
            got = list(S.fit_rows([npc("A"), npc("B")], st, 1, []))
        self.assertEqual([n["edid"] for n, _r in got], ["A", "B"])
        self.assertEqual({r["pid"] for _n, r in got}, {os.getpid()})

    def test_worker_processes(self):
        st = types.SimpleNamespace(sexes={"male": {"old": 1}})
        before = os.environ.get("OPENBLAS_NUM_THREADS")
        todo = [npc("A"), npc("B", True), npc("C")]
        with mock.patch.object(S.os, "cpu_count", return_value=16):
            got = list(S.fit_rows(todo, st, 2, ["--npc", "A"], init=fake_init, work=fake_work))
        self.assertEqual(sorted(n["edid"] for n, _r in got), ["A", "B", "C"])
        for n, row in got:
            self.assertEqual(row["edid"], n["edid"])        # each row with its own NPC
            self.assertNotEqual(row["pid"], os.getpid())    # fitted in a worker
            self.assertEqual(row["argv"], ["--npc", "A"])   # set up from main's arguments
            self.assertEqual(row["blas"], "8")              # 16 threads over 2 workers
        self.assertEqual(st.sexes, {"male": {"set": 1}, "female": {"set": 1}})
        self.assertEqual(os.environ.get("OPENBLAS_NUM_THREADS"), before)    # put back

    def test_fit_cache_saved_whole_after_each_fit(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as out:
            cache = {"_sexes": {"female": {"f": 1}}, "hod": {"key": [1], "row": {"edid": "Hod"}}}
            S.save_fit_cache(out, cache, {"male": {"m": 1}})
            self.assertEqual(os.listdir(out), [S.FIT_CACHE])               # no temp file left
            got = S.load_fit_cache(out)
            self.assertEqual(got["_sexes"], {"female": {"f": 1}, "male": {"m": 1}})
            self.assertEqual(got["hod"]["row"], {"edid": "Hod"})
            cache["alvor"] = {"key": [2], "row": {"edid": "Alvor"}}
            S.save_fit_cache(out, cache, {})
            with open(os.path.join(out, S.FIT_CACHE), encoding="utf-8") as fh:
                self.assertIn("alvor", json.load(fh))

    def test_command_line_defaults_to_auto(self):
        a = S.arg_parser().parse_args(["--skyrim-data", "s", "--starfield", "f", "--out", "o"])
        self.assertIsNone(a.jobs)                           # main: auto from the command line, 1 from main(argv)
        a = S.arg_parser().parse_args(["--skyrim-data", "s", "--starfield", "f", "--out", "o", "--jobs", "3"])
        self.assertEqual(a.jobs, 3)


if __name__ == "__main__":
    unittest.main()
