"""The last step of a town build (src/fo4sf/townfinish.py): what Skyrim keeps loaded stays loaded, and our people are
unique / essential / protected as in Skyrim. The town's copies of people from other plugins go; a quest of the town gives them
the same schedules and factions. Existing FormIDs stay.

    python scripts\\interior\\finish_town.py --skyrim <Skyrim.esm> --plugin "<plugin>|<its source_map.json>" [--plugin ...]
        [--out <folder>]

A plugin without "|map" (S2SFaceTest.esm) gets the marks only. Without --out each is written in place, else into the folder
under its own name. Running it again changes nothing."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from fo4sf import esm_patch, townfinish  # noqa: E402


def finish(data, name, held, marks, source_map):
    """(new bytes, one line about it)."""
    new, moved, outdoors = data, 0, set()
    if source_map is not None:
        new, moved, outdoors = townfinish.keep_loaded(
            data, townfinish.ours(source_map, name, esm_patch.header(data)[2], held))
    new, people = townfinish.set_marks(new, marks)
    roles, left = 0, []
    if source_map is not None:
        new, roles, left = townfinish.give_roles(new, name)
    return new, (f"{name}: {moved} references kept loaded, {people} people marked"
                 + (f", {roles} people with their schedule from a role" if roles else "")
                 + (f", NO SCHEDULE for {', '.join(left)} (not always loaded)" if left else "")
                 + (f", {len(outdoors)} outdoors left as they are" if outdoors else ""))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--skyrim", required=True)
    p.add_argument("--plugin", action="append", required=True)
    p.add_argument("--out")
    a = p.parse_args()
    with open(a.skyrim, "rb") as fh:
        held, marks = townfinish.skyrim(fh.read())
    for it in a.plugin:
        path, _, at = it.partition("|")
        with open(path, "rb") as fh:
            data = fh.read()
        source_map = None
        if at:
            with open(at, encoding="utf-8") as fh:
                source_map = json.load(fh)
        name = os.path.basename(path)
        new, line = finish(data, name, held, marks, source_map)
        to = os.path.join(a.out, name) if a.out else path
        if a.out:
            os.makedirs(a.out, exist_ok=True)
        if a.out or new != data:
            with open(to + ".tmp", "wb") as fh:
                fh.write(new)
            os.replace(to + ".tmp", to)
        print(line)


if __name__ == "__main__":
    main()
