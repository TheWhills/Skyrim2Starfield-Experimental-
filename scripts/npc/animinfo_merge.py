"""Check (and merge) two Creation Kit animation caches: "S2S AnimInfo" (GenerateAnimInfo over S2SStances.esm: stances,
furniture sets) and "S2S Creature AnimInfo" (over S2SCreatures.esm: our creature races). Both are loose files under
Meshes\\AnimTextData named by a hash per table, so MO2 shows only one copy of a file both runs wrote.

Read from the owner's two mods (2026-11-30, verified): 1589 and 357 files, 347 names in both. Those 347 are vanilla
tables (none names an s2s folder) that each run rewrote: AnimationFileData lists the same clips (one file's lines
differ in order and case only); AnimationOffsets files hold the same entries in another order (same size, the same
graph / tag / path strings, e.g. FurnitureHeadTracking_Wrapping's EnterFromStand / ExitToStand swapped; in 8 the
vanilla turret / ModelA / ModelS FireAuto paths are written in another case, Actors\\LaserTurret vs
actors\\laserturret). Every table naming our folders is in one cache only (617 stance files, 2 creature files): the two caches can be loaded
together (both mods enabled; which one wins the 347 shared names does not matter).

Equivalence is judged without decoding AnimationOffsets fully (supported hypothesis, not a format proof):
AnimationFileData = the same lines, lower case, as a multiset; other files, lower case = the same size, the same byte
multiset and the same multiset of strings (NUL / newline separated). A file that differs beyond that is a conflict.

  python -I scripts\\npc\\animinfo_merge.py "$mods\\S2S AnimInfo" "$mods\\S2S Creature AnimInfo"
  python -I scripts\\npc\\animinfo_merge.py "$mods\\S2S AnimInfo" "$mods\\S2S Creature AnimInfo" --merge "$mods\\S2S AnimInfo (all)"
"""
import argparse
import collections
import os
import re
import shutil
import sys

SUBDIR = os.path.join("Meshes", "AnimTextData")


def files_of(root: str) -> dict:
    """{relative path, lower case: absolute path} of every file under root\\Meshes\\AnimTextData."""
    out = {}
    base = os.path.join(root, SUBDIR)
    for d, _dirs, fns in os.walk(base):
        for fn in fns:
            p = os.path.join(d, fn)
            out[os.path.relpath(p, root).replace("/", "\\").lower()] = p
    return out


def _read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _strings(data: bytes):
    return collections.Counter(s for s in re.split(rb"[\x00\n\r]", data) if len(s) >= 4)


def canonical(rel: str, data: bytes):
    """A form two equivalent tables share (see the module docstring)."""
    if "\\animationfiledata\\" in rel:
        return ("lines", collections.Counter(l.strip().lower() for l in data.splitlines() if l.strip()))
    low = data.lower()                       # paths in either case (the 8 turret / ModelA / ModelS tables: FireAuto)
    return ("bytes", len(low), collections.Counter(low), _strings(low))


def compare(a_root: str, b_root: str) -> dict:
    """{"only_a", "only_b", "identical", "equivalent", "conflict"}: lists of relative paths."""
    a, b = files_of(a_root), files_of(b_root)
    rep = {"only_a": sorted(set(a) - set(b)), "only_b": sorted(set(b) - set(a)), "identical": [], "equivalent": [],
           "conflict": []}
    for rel in sorted(set(a) & set(b)):
        da, db = _read(a[rel]), _read(b[rel])
        if da == db:
            rep["identical"].append(rel)
        elif canonical(rel, da) == canonical(rel, db):
            rep["equivalent"].append(rel)
        else:
            rep["conflict"].append(rel)
    return rep


def merge(a_root: str, b_root: str, out: str, rep: dict) -> int:
    """Copy both caches into out (a fresh folder): A's files, then B's that A lacks. Refuses on a conflict."""
    if rep["conflict"]:
        raise ValueError(f"{len(rep['conflict'])} tables differ beyond order (first {rep['conflict'][0]}); "
                         "a single Creation Kit run over both plugins is needed")
    if os.path.exists(out) and os.listdir(out):
        raise ValueError(f"{out} is not empty")
    a, b = files_of(a_root), files_of(b_root)
    n = 0
    for files, root in ((a, a_root), ({k: v for k, v in b.items() if k not in a}, b_root)):
        for p in files.values():
            dst = os.path.join(out, os.path.relpath(p, root))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(p, dst)
            n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("a", help="the first cache (mod folder), e.g. S2S AnimInfo")
    ap.add_argument("b", help="the second, e.g. S2S Creature AnimInfo")
    ap.add_argument("--merge", help="write both into this new mod folder")
    a = ap.parse_args(argv)
    rep = compare(a.a, a.b)
    for k in ("only_a", "only_b", "identical", "equivalent", "conflict"):
        print(f"{k}: {len(rep[k])}")
    for rel in rep["conflict"][:20]:
        print("  conflict", rel)
    print("verdict:", "the two caches can be loaded together" if not rep["conflict"]
          else "conflicting tables: one Creation Kit run over both plugins is needed")
    if a.merge:
        print(f"merged {merge(a.a, a.b, a.merge, rep)} files into {a.merge}")
    return 1 if rep["conflict"] else 0


if __name__ == "__main__":
    sys.exit(main())
