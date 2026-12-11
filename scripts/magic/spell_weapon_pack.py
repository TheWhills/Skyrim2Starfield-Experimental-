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
tag. Root motion: Starfield's third-person walk / jog / run / sprint loops move the player through their Root track
(verified 2026-12-11 with CALUMI: Ready_WalkForward 2.91 m in 81 frames, Ready_JogForward 6.01 m, Ready_WalkLeft
-2.59 m sideways); our copies had none, and moving with the spell weapon drawn the legs went wrong and the player did not
keep going (owner, game 17). Skyrim keeps the mag_* clips' motion in animationdatasinglefile.txt, so the moving clips
(is_moving) are converted with --sky-motion's motion data (scripts/armor/skyrim_anim_extract.py's output: hkx_to_af
--motion-data / --motion-behaviors); the draw, stance and casting clips stay in place, and so do the 1st-person ones
(the vanilla 1st-person loops have no Root track). Needs the Creation Kit's GenerateAnimInfo run over S2SStances.esm
afterwards (a new folder; OWNER-SETUP, as for the stances).

The casting moves (scripts/magic/cast_pack.py's S2S_MRh_* states in MeleeActions.agx) get their own copies here too,
from Skyrim's clips as they are: cast_pack converts them with --upright-body (hips, spine and legs at rest) for
Starfield's straight-legged idle, but standing, the cast layer shows the clip's legs too (game test 2026-12-10: after
a cast the spell weapon's stance turned into the upright clip's straight legs). Under the spell weapon the idle is
Skyrim's own stance, so its own casting clips fit it, as in Skyrim; the tag lookup takes this folder first.
The Creation Kit's index
does not list our S2S_ tags (verified 2026-12-10: none of cast_pack's clips are in it), so the pack rewrites cast_pack's
SAM fragment (S2SMagic) with these copies added to its clip list: install it after cast_pack's, into the same mod.
Each spell weapon's folder holds the casting clips of every hand built (folder_cast_hands), not only its own: the drawn
set follows the right-hand weapon only, so with the right spell weapon drawn a left cast looked its S2S_MLh_* tags up
in s2s_magic\\right, missed them and fell back to cast_pack's upright set (game 16, owner: "the left cast isnt from
the magic scombag stance and is just standing").

First person (--first-person, 2026-12-10): the 1st-person arms take their clips from the 1st-person rows'
folders (stance_plugin.magic_folder(hand, first_person=True) first, then _1stperson\\animations\\melee\\unarmed,
melee\\common, common), under the 1st-person unarmed tags, which have no Ready_ prefix (idle, idle_flavor01..07,
walk / run forward / backward / left / right, equip, unequip, sprint). Skyrim's own 1st-person clips
(_1stperson\\mrh_equip, mrh_idle, mag_walk*, mag_run*, magic_sprintforward, and the five casting clips) go there through
hkx_to_af --first-person (the 1st-person skeletons; the wrists put against the camera bone as Skyrim has them). Use it
with cast_pack --first-person in the same mod: the rewritten fragment then lists both views' clips.

    python -I scripts\\magic\\spell_weapon_pack.py --calumi "<CALUMI.Animation.dll>" --skyrim-data "<Skyrim>\\Data"
        --starfield-data "<Starfield>\\Data" --out "<MO2 mods>\\S2S Spell Weapons" [--hand Right] [--first-person]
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

# First person: Skyrim's 1st-person clips, the 1st-person unarmed row's folders (verified 2026-12-10 on the generated
# table and Starfield - Animations.ba2: 1st-person unarmed tags have no mood prefix, four directions, no jog)
SKY_ANIMS_FP = cast_pack.FP_SKY_ANIMS
SF_ANIMS_FP = "meshes\\actors\\human\\_1stperson\\animations\\melee\\unarmed"
VANILLA_FOLDERS_FP = (SF_ANIMS_FP, "meshes\\actors\\human\\_1stperson\\animations\\melee\\common",
                      "meshes\\actors\\human\\_1stperson\\animations\\common")
DIRECTIONS_FP = ("forward", "backward", "left", "right")


def clip_map(hand: str = "Right", first_person: bool = False) -> list:
    """[(Starfield file stem, Skyrim clip stem)] for one hand: draw, sheathe, stance, locomotion, sprint."""
    h = {"Right": "mrh", "Left": "mlh"}[hand]
    if first_person:
        out = [("equip", f"{h}_equip"), ("unequip", f"{h}_unequip"), ("idle", f"{h}_idle")]
        out += [(f"idle_flavor0{k}", f"{h}_idle") for k in range(1, 8)]     # the fists' fidgets: the stance too
        for gait in ("walk", "run"):
            out += [(f"{gait}{d}", f"mag_{gait}{d}") for d in DIRECTIONS_FP]
        out.append(("sprint", "magic_sprintforward"))
        return out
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


def cast_args(hand: str = "Right", first_person: bool = False) -> list:
    """hkx_to_af --replace values for the hand's casting moves: Skyrim's clip, CastTarget's descriptor, our tag."""
    clips = cast_pack.HANDS[hand]["clips"]
    sky, tpl = (SKY_ANIMS_FP, cast_pack.FP_VANILLA_AFX) if first_person else (SKY_ANIMS, cast_pack.VANILLA_AFX)
    return [f"{sky}\\{clips[st]}.hkx::{tpl}::{cast_pack.tag(hand, st)}" for st in cast_pack.STATES]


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


def folder_cast_hands(hand: str, hands) -> tuple:
    """The hands whose casting clips go into `hand`'s folder: every hand built, its own first."""
    return (hand,) + tuple(h for h in hands if h != hand)


def replace_args(pairs, vanilla_names, folder: str, first_person: bool = False):
    """(hkx_to_af --replace values, [Starfield stems with no vanilla descriptor]): each stem's descriptor from the first
    of VANILLA_FOLDERS (VANILLA_FOLDERS_FP in first person) that holds it (vanilla_names: lower-case archive paths
    with backslashes)."""
    folders, sky_dir = (VANILLA_FOLDERS_FP, SKY_ANIMS_FP) if first_person else (VANILLA_FOLDERS, SKY_ANIMS)
    have = {n.lower().replace("/", "\\") for n in vanilla_names}
    args, missing = [], []
    for stem, sky in pairs:
        afx = next((f"{d}\\{stem}.afx" for d in folders if f"{d}\\{stem}.afx".lower() in have), None)
        if afx is None:
            missing.append(stem)
            continue
        args.append(f"{sky_dir}\\{sky}.hkx::{afx}")
    return args, missing


def archive_names(starfield_data: str) -> set:
    from fo4sf.ba2 import Ba2
    return {n.lower().replace("/", "\\") for n in Ba2(os.path.join(starfield_data, "Starfield - Animations.ba2")).names}


MOVING = ("walk", "jog", "run", "sprint")


def is_moving(stem: str) -> bool:
    """A locomotion clip (walk / jog / run / sprint): Starfield's third-person ones carry root motion."""
    s = stem.lower()
    return any(g in s for g in MOVING)


def motion_args(sky_motion: str) -> list:
    """hkx_to_af options that take Skyrim's root motion from skyrim_anim_extract's output folder (third person)."""
    m = os.path.join(sky_motion, "meshes")
    return ["--motion-data", os.path.join(m, "animationdatasinglefile.txt"), "--motion-project", "DefaultMale",
            "--motion-behaviors", os.path.join(m, "actors", "character", "behaviors")]


def run_hkx_to_af(a, work: str, folder: str, replaces, first_person: bool, motion: bool = False):
    cmd = [sys.executable, "-I", os.path.join(REPO, "scripts", "armor", "hkx_to_af.py"), "--calumi", a.calumi,
           "--skyrim-data", a.skyrim_data, "--starfield-data", a.starfield_data, "--out", work,
           "--into", folder] + (motion_args(a.sky_motion) if motion else ["--no-root-motion"])
    cmd += ["--first-person"] if first_person else []
    for r in replaces:
        cmd += ["--replace", r]
    subprocess.run(cmd, check=True)
    with open(os.path.join(work, "report.json"), encoding="utf-8") as fh:
        return json.load(fh)


def hand_pass(a, out: str, names, hand: str, first_person: bool = False, cast_hands=None) -> dict:
    """One hand in one view: the draw / stance / locomotion clips, then the casting moves (no --upright-body: see the
    module doc) of cast_hands (default: this hand), into the hand's folder of that view."""
    folder = "meshes\\" + stance_plugin.magic_folder(hand, first_person)
    pairs = clip_map(hand, first_person)
    view = "_fp" if first_person else ""
    work = out + f"_{hand.lower()}{view}_work"
    dst = os.path.join(out, *folder.split("\\"))
    os.makedirs(dst, exist_ok=True)
    # third person: the moving clips with Skyrim's root motion (a run of their own), the rest in place
    groups = [(pairs, False, work)] if first_person else [
        ([p for p in pairs if not is_moving(p[0])], False, work),
        ([p for p in pairs if is_moving(p[0])], True, work + "_moving")]
    failed, missing, copied, moving = [], [], 0, {}
    for group, motion, gwork in groups:
        reps, miss = replace_args(group, names, folder, first_person)
        missing += miss
        if not reps:
            continue
        rows = run_hkx_to_af(a, gwork, folder, reps, first_person, motion=motion)
        failed += [r["clip"] for r in rows if r.get("error")]
        if motion:
            moving.update({os.path.basename(r.get("af", "")): r.get("root_motion_m") for r in rows})
        src = os.path.join(gwork, *folder.split("\\"))
        for fn in os.listdir(src):
            if fn.lower().endswith((".af", ".afx")):
                shutil.copyfile(os.path.join(src, fn), os.path.join(dst, fn))
                copied += 1
    cast_tags, cast_failed = [], []
    for ch in cast_hands or (hand,):
        own = "" if ch == hand else "_" + ch.lower()
        cwork = out + f"_{hand.lower()}{view}_cast{own}_work"
        crows = run_hkx_to_af(a, cwork, folder, cast_args(ch, first_person), first_person)
        cast_tags += cast_descriptors(os.path.join(cwork, *folder.split("\\")), dst, crows, ch)
        cast_failed += [r["clip"] for r in crows if r.get("error")]
    return {"folder": folder, "clips": dict(pairs), "no_vanilla_descriptor": missing,
            "failed": failed + cast_failed, "root_motion_m": moving,
            "files": copied + 2 * len(cast_tags), "cast_clips": cast_tags, "work": work}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="the MO2 mod folder to write (meshes\\...)")
    ap.add_argument("--calumi", required=True)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--hand", action="append", choices=("Right", "Left"), help="default: Right")
    ap.add_argument("--first-person", action="store_true", help="the 1st-person clips too (see the module doc)")
    ap.add_argument("--sky-motion", required=True, metavar="DIR",
                    help="scripts/armor/skyrim_anim_extract.py's output (animationdatasinglefile.txt, behaviours): "
                         "the root motion of the third-person walk / run / sprint clips")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    if out.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    names = archive_names(a.starfield_data)
    report = {"hands": {}}
    hands = tuple(a.hand or ["Right"])
    for hand in hands:
        both = folder_cast_hands(hand, hands)
        report["hands"][hand] = hand_pass(a, out, names, hand, cast_hands=both)
        if a.first_person:
            report["hands"][hand + " (first person)"] = hand_pass(a, out, names, hand, first_person=True,
                                                                  cast_hands=both)
    folders = [stance_plugin.magic_folder(h) for h in hands]
    folders += [stance_plugin.magic_folder(h, first_person=True) for h in hands] if a.first_person else []
    for rel, blob in cast_pack.fragment_files(hands, folders, first_person=a.first_person).items():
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
