"""Starfield's AnimationFileData tables (Meshes\\AnimTextData\\AnimationFileData\\<set id>.txt), read and extended.

Format (read 2026-12-09 from the Creation Kit's GenerateAnimInfo output for S2SCreatures.esm, verified): lines
"3", "1", the set id (the file's name), the clip count, then one clip path per line (.af, relative to Meshes, the
folder lower case: actors\\s2s\\dragon\\animations\\CriticalHit_Arms.af), "\\n" line ends. The tag a clip answers to
is the <tag> in the .afx beside it, not part of the table.

The CK writes a set's lines only for tags it found in the graphs it follows; it does not follow a graph behind a rig
switch input (dragon-flight spike, step 2, verified), so clips only such a graph plays are added here. A line added
this way (count raised by one, the path appended) played its clip in game (supported hypothesis, step 2).
"""
import os
from typing import List, Sequence, Tuple


class Table:
    def __init__(self, head: List[str], set_id: str, paths: List[str], nl: str):
        self.head, self.set_id, self.paths, self.nl = head, set_id, paths, nl

    def to_bytes(self) -> bytes:
        lines = self.head + [self.set_id, str(len(self.paths))] + self.paths
        return (self.nl.join(lines) + self.nl).encode("utf-8")


def parse(data: bytes) -> Table:
    """A table from its bytes; raises ValueError when the count line does not match the paths."""
    text = data.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = [ln for ln in text.split(nl)]
    while lines and lines[-1] == "":
        lines.pop()
    if len(lines) < 4 or lines[:2] != ["3", "1"] or not lines[3].isdigit():
        raise ValueError(f"not an AnimationFileData table (starts {lines[:4]!r})")
    paths = lines[4:]
    if int(lines[3]) != len(paths):
        raise ValueError(f"set {lines[2]}: count {lines[3]}, {len(paths)} paths")
    return Table(lines[:2], lines[2], paths, nl)


def add(table: Table, paths: Sequence[str]) -> List[str]:
    """Append each path the table does not list yet (compared case-blind, either slash); returns those added."""
    have = {p.lower().replace("/", "\\") for p in table.paths}
    added = []
    for p in paths:
        p = p.replace("/", "\\")
        if p.lower() not in have:
            table.paths.append(p)
            have.add(p.lower())
            added.append(p)
    return added


def clip_path(folder: str, stem: str) -> str:
    """A table line for a clip: the folder lower case, as the CK writes it, the file name as written."""
    return folder.replace("/", "\\").strip("\\").lower() + "\\" + stem + ".af"


def find_set(table_dir: str, folder: str) -> Tuple[str, Table]:
    """(path, table) of the one table listing clips of folder (actors\\s2s\\dragon\\animations); raises ValueError
    when none or more than one does."""
    want = folder.replace("/", "\\").strip("\\").lower() + "\\"
    hits = []
    for fn in sorted(os.listdir(table_dir)):
        if not fn.lower().endswith(".txt"):
            continue
        p = os.path.join(table_dir, fn)
        with open(p, "rb") as fh:
            try:
                t = parse(fh.read())
            except (ValueError, UnicodeDecodeError):
                continue
        if any(x.lower().startswith(want) and "\\" not in x[len(want):] for x in t.paths):
            hits.append((p, t))
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} tables list clips of {folder} in {table_dir}: {[h[0] for h in hits]}")
    return hits[0]
