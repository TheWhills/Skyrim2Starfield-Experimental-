"""Skyrim's hand magic nodes (NPC L/R MagicNode [LMag/RMag]) added to Starfield's human skeletons, so a hand's spell
starts in front of that palm instead of at the actor (docs/magic/README.md "Where the spell starts").

    python -I scripts\\magic\\magic_nodes.py --skyrim-data $sky --starfield-data "$sf\\Data" --out "$mods\\S2S Magic Nodes"

Writes a loose-file mod: each human skeleton.nif and skeleton_facebones.nif (3rd and 1st person, male and female, the
crowd's; faced actors such as the player use the _facebones ones) with the two nodes
under L_Wrist / R_Wrist, placed from Skyrim's skeleton of the same view (fo4sf.magicnodes), and magic_nodes.json
(each node's offset). Nothing else in the skeleton changes; the nodes are leaves no clip animates.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))

from fo4sf import magicnodes  # noqa: E402

SKY_3RD = "meshes/actors/character/character assets/skeleton.nif"
SKY_3RD_FEMALE = "meshes/actors/character/character assets female/skeleton_female.nif"
SKY_1ST = "meshes/actors/character/_1stperson/skeleton.nif"
# Starfield skeleton -> the Skyrim skeleton its nodes are placed from
SKELETONS = {
    "meshes/actors/human/characterassets/skeleton.nif": SKY_3RD,
    "meshes/actors/human/characterassets/female/skeleton.nif": SKY_3RD_FEMALE,
    "meshes/actors/human/_1stperson/characterassets/skeleton.nif": SKY_1ST,
    "meshes/actors/human/_1stperson/characterassets/female/skeleton.nif": SKY_1ST,
    "meshes/actors/human_crowd/characterassets/skeleton.nif": SKY_3RD,
    "meshes/actors/human_crowd/characterassets/female/skeleton.nif": SKY_3RD_FEMALE,
    # actors with a face (the player, named NPCs) are built from these: the exe makes "<skeleton>_faceBones.nif"
    # (owner's run 2026-12-08: in third person the player's 3D had no MagicNode with only skeleton.nif done)
    "meshes/actors/human/characterassets/skeleton_facebones.nif": SKY_3RD,
    "meshes/actors/human/characterassets/female/skeleton_facebones.nif": SKY_3RD_FEMALE,
    "meshes/actors/human_crowd/characterassets/skeleton_facebones.nif": SKY_3RD,
    "meshes/actors/human_crowd/characterassets/female/skeleton_facebones.nif": SKY_3RD_FEMALE,
}


def build(read_skyrim, read_starfield, out: str) -> dict:
    """Writes the skeletons under out; returns the report. read_*: archive path -> bytes (KeyError / OSError when
    missing). A Skyrim skeleton that is missing falls back to the male 3rd-person one (noted)."""
    rep = {"skeletons": {}, "notes": []}
    for sf_rel, sky_rel in SKELETONS.items():
        try:
            sf = read_starfield(sf_rel)
        except (KeyError, OSError, FileNotFoundError) as e:
            rep["notes"].append(f"{sf_rel}: not in the Starfield archives ({e}); left out")
            continue
        try:
            sky = read_skyrim(sky_rel)
        except (KeyError, OSError, FileNotFoundError):
            rep["notes"].append(f"{sky_rel}: not in the Skyrim archives; {sf_rel} placed from {SKY_3RD}")
            sky = read_skyrim(SKY_3RD)
        nodes = magicnodes.placements(sky, sf)
        data = magicnodes.add_nodes(sf, nodes)
        p = os.path.join(out, *sf_rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        rep["skeletons"][sf_rel] = {"from": sky_rel, "nodes": nodes, "bytes": [len(sf), len(data)]}
    with open(os.path.join(out, "magic_nodes.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--out", required=True, help="the mod's folder (loose files)")
    a = ap.parse_args(argv)
    from fo4sf import bsa
    import hkx_to_af
    sky = bsa.SkyrimArchives(a.skyrim_data, loose=False)

    def read_skyrim(rel):
        data = sky._read(rel)
        if data is None:
            raise KeyError(rel)
        return data

    def read_starfield(rel):
        try:
            return hkx_to_af.vanilla_file(rel, a.starfield_data)[0]
        except SystemExit as e:                     # vanilla_file's "not in the game's archives"
            raise KeyError(str(e)) from None

    rep = build(read_skyrim, read_starfield, os.path.abspath(a.out))
    for rel, r in rep["skeletons"].items():
        print(f"{rel}: " + ", ".join(f"{n['name']} under {n['bone']} at {n['offset_m']} m" for n in r["nodes"]))
    for n in rep["notes"]:
        print("note:", n)
    print(f"{len(rep['skeletons'])} skeletons written to {a.out}")
    return 0 if rep["skeletons"] else 1


if __name__ == "__main__":
    sys.exit(main())
