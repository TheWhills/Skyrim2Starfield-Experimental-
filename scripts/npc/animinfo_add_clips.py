"""Add clips to the Creation Kit's AnimationFileData table of one animation folder, for tags only a graph of ours plays
(the CK does not index a graph behind a rig switch input: docs/spikes/dragon-flight.md, step 2). See
src/fo4sf/animfiledata.py for the format and its evidence.

The table is the one file under --tables listing clips of --folder; the clips are given by stem (--clip) or read from
a creature_build report (--report: its "table_clips"). The original table is copied into --backup-dir first (a stale
folder; nothing is deleted). Run after every GenerateAnimInfo run, which rewrites the table without these lines.

  python -I scripts\\npc\\animinfo_add_clips.py --tables "$mods\\S2S Creature AnimInfo\\Meshes\\AnimTextData\\AnimationFileData" `
      --report C:\\Modding\\work\\s2s\\creatures\\report.json --backup-dir C:\\Modding\\work\\s2s\\animinfo_stale\\<date>
"""
import argparse
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src"))
from fo4sf import animfiledata as AF  # noqa: E402


def wanted(a) -> list:
    """[(folder, [stems])] from the arguments."""
    out = []
    if a.clip:
        if not a.folder:
            raise SystemExit("--clip needs --folder")
        out.append((a.folder, list(a.clip)))
    if a.report:
        with open(a.report, encoding="utf-8") as fh:
            rep = json.load(fh)
        reps = rep if isinstance(rep, list) else rep.get("creatures", [rep])
        for r in reps:
            tc = r.get("table_clips") if isinstance(r, dict) else None
            if tc and tc.get("clips"):
                out.append((tc["folder"], list(tc["clips"])))
    if not out:
        raise SystemExit("no clips given (--clip with --folder, or a --report with table_clips)")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tables", required=True, help="the AnimationFileData folder of the CK's output")
    ap.add_argument("--folder", help="the clips' folder as the table writes it (actors\\s2s\\dragon\\animations)")
    ap.add_argument("--clip", action="append", default=[], help="a clip stem (repeatable)")
    ap.add_argument("--report", help="a creature_build report with table_clips")
    ap.add_argument("--backup-dir", required=True, help="where the original table is copied before the change")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    for folder, stems in wanted(a):
        path, table = AF.find_set(a.tables, folder)
        added = AF.add(table, [AF.clip_path(folder, s) for s in stems])
        print(f"{os.path.basename(path)} (set {table.set_id}, {folder}): {len(added)} added, "
              f"{len(table.paths)} clips{' (dry run)' if a.dry_run else ''}")
        for p in added:
            print("  +", p)
        if added and not a.dry_run:
            os.makedirs(a.backup_dir, exist_ok=True)
            backup = os.path.join(a.backup_dir, os.path.basename(path))
            if os.path.exists(backup):
                raise SystemExit(f"{backup} exists already; give another --backup-dir")
            shutil.copy2(path, backup)
            with open(path, "wb") as fh:
                fh.write(table.to_bytes())
    return 0


if __name__ == "__main__":
    sys.exit(main())
