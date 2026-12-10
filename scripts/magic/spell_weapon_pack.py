"""The spell weapon's clips: Skyrim's magic draw, sheathe, magic-ready stance and magic walk / run converted under
Starfield's unarmed player tags into the hand's own folder (docs/magic/README.md, "Spell weapon").

S2SStances.esm (scripts/armor/stance_plugin.py, MAGIC_HANDS) gives the spell weapon (S2S_SpellWeapon<Hand>) the
keyword S2S_AnimMagic<Hand> and, per third-person player AnimUnarmed row of the generated table, a HumanRace entry with
that keyword added and stance_plugin.magic_folder(hand) first. So while it is drawn, Player_Melee.agx looks a tag up in
that folder first and falls back to the unarmed folders for anything this pack leaves out (start / stop steps, turns,
jumps, attacks, hit reactions). Skyrim's own flow (magicbehavior.hkx): MRh_Equip -> mrh_equip, then MRh_Ready_State
(mrh_idle) until a cast; the mag_* clips are its magic-drawn locomotion, magic_sprintforward its sprint.

Only the Ready_ tags: the Relaxed_ ones are also the sheathed weapon's (S2SCombat keeps the drawn spell weapon
Ready, Skyrim's way). Every clip goes through scripts/armor/hkx_to_af.py --replace "<Skyrim clip>::<vanilla .afx>" --into <the folder>: the
vanilla descriptor (player folder first, else melee\\unarmed) fitted to the Skyrim clip under the vanilla file name and
tag. No root motion: Starfield moves the player itself (the vanilla loops are in place). Needs the Creation Kit's
GenerateAnimInfo run over S2SStances.esm afterwards (a new folder; OWNER-SETUP, as for the stances).

The casting moves (scripts/magic/cast_pack.py's S2S_MRh_* states in MeleeActions.agx) get their own copies here too,
from Skyrim's clips as they are: cast_pack converts them with --upright-body (hips, spine and legs at rest) for
Starfield's straight-legged idle, but standing, the cast layer shows the clip's legs too (game test 2026-12-10: after
a cast the spell weapon's stance turned into the upright clip's straight legs). Under the spell weapon the idle is
Skyrim's own stance, so its own casting clips fit it, as in Skyrim; the tag lookup takes this folder first.
The Creation Kit's index
does not list our S2S_ tags (verified 2026-12-10: none of cast_pack's clips are in it), so the pack rewrites cast_pack's
SAM fragment (S2SMagic) with these copies added to its clip list: install it after cast_pack's, into the same mod.

    python -I scripts\\magic\\spell_weapon_pack.py --calumi "<CALUMI.Animation.dll>" --skyrim-data "<Skyrim>\\Data"
        --starfield-data "<Starfield>\\Data" --out "<MO2 mods>\\S2S Spell Weapons" [--hand Right]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))

import stance_plugin  # noqa: E402

sys.path.insert(0, HERE)
import cast_pack  # noqa: E402

SKY_ANIMS = "meshes\\actors\\character\\animations"
SF_ANIMS = "meshes\\actors\\human\\animations\\melee\\unarmed"
VANILLA_FOLDERS = (SF_ANIMS + "\\player", SF_ANIMS)      # the unarmed player row's own order

# Skyrim's magic-drawn locomotion by direction (mag_<gait><direction>.hkx)
DIRECTIONS = ("forward", "backward", "left", "right", "forwardleft", "backwardleft", "backwardright")
# Starfield gait <- Skyrim gait: jog is the drawn player's default pace, run the faster one; Skyrim has walk and run
GAITS = (("walk", "walk"), ("jog", "run"), ("run", "run"))
# Starfield's moods (ActorStateController.agx, iSyncRelaxReadySneak): Ready on the draw, attacks and casts; Relaxed on
# RelaxedStart and on sheathing. The Relaxed_ clips are the sheathed weapon's too (game test 2026-12-10: the magic pose
# showed sheathed), so only Ready_ gets Skyrim's magic clips and S2SCombat keeps the drawn spell weapon Ready.
MOODS = ("ready",)


def clip_map(hand: str = "Right") -> list:
    """[(Starfield file stem, Skyrim clip stem)] for one hand: draw, sheathe, stance, locomotion, sprint."""
    h = {"Right": "mrh", "Left": "mlh"}[hand]
    out = [("equip", f"{h}_equip")]
    out += [(stem, f"{h}_unequip") for stem in ("unequip", "ready_unequip")]
    out += [(f"{m}_idle", f"{h}_idle") for m in MOODS]
    out += [(f"ready_idle_taunt0{k}", f"{h}_idle") for k in (1, 2)]   # the ready idle's flavours: the stance too
    for m in MOODS:
        for sf_gait, sky_gait in GAITS:
            for d in DIRECTIONS:
                out.append((f"{m}_{sf_gait}{d}", f"mag_{sky_gait}{d}"))
    out.append(("sprint", "magic_sprintforward"))
    return out


def cast_args(hand: str = "Right") -> list:
    """hkx_to_af --replace values for the hand's casting moves: Skyrim's clip, CastTarget's descriptor, our tag."""
    clips = cast_pack.HANDS[hand]["clips"]
    return [f"{SKY_ANIMS}\\{clips[st]}.hkx::{cast_pack.VANILLA_AFX}::{cast_pack.tag(hand, st)}"
            for st in cast_pack.STATES]


def cast_descriptors(src: str, dst: str, report_rows, hand: str) -> list:
    """Copies the hand's converted casting clips from src to dst with cast_pack's descriptors (the hand's fire event
    and casting variable); returns the tags written."""
    # hkx_to_af's report row: the written file under "af" (with --into), the replaced vanilla path under "replaces"
    frames = {os.path.splitext(os.path.basename(r.get("af") or r["replaces"]).replace("\\", "/").split("/")[-1])[0]:
              int(r["frames"]) for r in report_rows if r.get("frames") and (r.get("af") or r.get("replaces"))}
    done = []
    for st in cast_pack.STATES:
        t = cast_pack.tag(hand, st)
        if t not in frames:
            sys.exit(f"{t}: not converted (see the work folder's report.json)")
        shutil.copyfile(os.path.join(src, t + ".af"), os.path.join(dst, t + ".af"))
        with open(os.path.join(src, t + ".afx"), "rb") as fh:
            afx = cast_pack.hand_descriptor(fh.read(), hand, frames[t] - 1, st == "Release", casting=st != "Idle")
        with open(os.path.join(dst, t + ".afx"), "wb") as fh:
            fh.write(afx)
        done.append(t)
    return done


def replace_args(pairs, vanilla_names, folder: str):
    """(hkx_to_af --replace values, [Starfield stems with no vanilla descriptor]): each stem's descriptor from the first
    of VANILLA_FOLDERS that holds it (vanilla_names: lower-case archive paths with backslashes)."""
    have = {n.lower().replace("/", "\\") for n in vanilla_names}
    args, missing = [], []
    for stem, sky in pairs:
        afx = next((f"{d}\\{stem}.afx" for d in VANILLA_FOLDERS if f"{d}\\{stem}.afx".lower() in have), None)
        if afx is None:
            missing.append(stem)
            continue
        args.append(f"{SKY_ANIMS}\\{sky}.hkx::{afx}")
    return args, missing


def archive_names(starfield_data: str) -> set:
    from fo4sf.ba2 import Ba2
    return {n.lower().replace("/", "\\") for n in Ba2(os.path.join(starfield_data, "Starfield - Animations.ba2")).names}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="the MO2 mod folder to write (meshes\\...)")
    ap.add_argument("--calumi", required=True)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--hand", action="append", choices=("Right", "Left"), help="default: Right")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    if out.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    names = archive_names(a.starfield_data)
    report = {"hands": {}}
    for hand in a.hand or ["Right"]:
        folder = "meshes\\" + stance_plugin.magic_folder(hand)
        pairs = clip_map(hand)
        reps, missing = replace_args(pairs, names, folder)
        work = out + f"_{hand.lower()}_work"
        cmd = [sys.executable, "-I", os.path.join(REPO, "scripts", "armor", "hkx_to_af.py"), "--calumi", a.calumi,
               "--skyrim-data", a.skyrim_data, "--starfield-data", a.starfield_data, "--out", work,
               "--no-root-motion", "--into", folder]
        for r in reps:
            cmd += ["--replace", r]
        subprocess.run(cmd, check=True)
        src = os.path.join(work, *folder.split("\\"))
        dst = os.path.join(out, *folder.split("\\"))
        os.makedirs(dst, exist_ok=True)
        with open(os.path.join(work, "report.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        failed = [r["clip"] for r in rows if r.get("error")]
        copied = 0
        for fn in os.listdir(src):
            if fn.lower().endswith((".af", ".afx")):
                shutil.copyfile(os.path.join(src, fn), os.path.join(dst, fn))
                copied += 1
        cwork = out + f"_{hand.lower()}_cast_work"
        cmd = [sys.executable, "-I", os.path.join(REPO, "scripts", "armor", "hkx_to_af.py"), "--calumi", a.calumi,
               "--skyrim-data", a.skyrim_data, "--starfield-data", a.starfield_data, "--out", cwork,
               "--no-root-motion", "--into", folder]            # no --upright-body: see the module doc
        for r in cast_args(hand):
            cmd += ["--replace", r]
        subprocess.run(cmd, check=True)
        with open(os.path.join(cwork, "report.json"), encoding="utf-8") as fh:
            crows = json.load(fh)
        cast_tags = cast_descriptors(os.path.join(cwork, *folder.split("\\")), dst, crows, hand)
        report["hands"][hand] = {"folder": folder, "clips": dict(pairs), "no_vanilla_descriptor": missing,
                                 "failed": failed + [r["clip"] for r in crows if r.get("error")],
                                 "files": copied + 2 * len(cast_tags), "cast_clips": cast_tags, "work": work}
    hands = tuple(a.hand or ["Right"])
    for rel, blob in cast_pack.fragment_files(hands, [stance_plugin.magic_folder(h) for h in hands]).items():
        p = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(blob)
    report["fragment"] = cast_pack.FRAGMENT
    with open(os.path.join(out, "spell_weapon_pack.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps({h: {k: v for k, v in r.items() if k != "clips"} for h, r in report["hands"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
