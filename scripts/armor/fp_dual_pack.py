"""First-person dual wield (2026-12-11, owner: "first person dual wield to work like skyrim"): Skyrim's own
1st-person dual-wield clips (_1stperson\\dw*, 1hm_attackright) under the vanilla 1st-person one-handed file names and
tags, in the Dual stance's 1st-person folder (stance_plugin.stance_folder("Dual", first_person=True)). S2SStances.esm's
1st-person Dual entries list that folder first, so while S2S_StanceDual is on the player (the left blade worn) the
1st-person graph plays these; anything the folder lacks comes from the vanilla folders (the replace route: no graph
edit, the 1st-person combo A -> B -> C and the power attacks take the plugin's MeleeAttackStart / MeleeAttackPowerStart
as they are).

Converted with hkx_to_af --first-person (both games' 1st-person skeletons, the wrists placed against the camera bone as
Skyrim has them) --weapon-in-hand --left-weapon (WeaponLeft held in the left fist, aimed as Skyrim's SHIELD node).

Which Skyrim clip plays in which slot (DUAL_FP) is a choice, from Skyrim's 1st-person behaviour (1hm_behavior.hkx,
research log 2026-12-11): attack A the right hand (AttackRight_State), B the left (LeftHandAttack_State plays
DW1HM1HM_AttackRight), C both (attackStartDualWield: DW1HM1HM_PowerAttack), the power attacks the player's dual power
attacks (forward, then stab).

    python -I scripts\\armor\\fp_dual_pack.py --calumi <CALUMI.Animation.dll> --skyrim-data <Skyrim SE Data>
        --starfield-data <Starfield Data> --out <mod folder> [--list] [hkx_to_af options ...]
"""
import argparse
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

import stance_plugin  # noqa: E402

SKY_FP = "meshes\\actors\\character\\_1stperson\\animations"
# Both hands always hold a weapon: every clip's fingers are held at this clip's first frame (two fists). Owner, game
# 24 ("Look at the grip"): 1hm_attackright's empty Skyrim left hand left the left fist half open round the axe.
FIST_FROM = "dw1hm1hmidle"
# The most roll a wrist keeps about its forearm (degrees); the rest turns the forearm (retarget.forearm_takes_roll).
# Owner, game 22: the left wrist looked twisted (-70 deg roll in the idle, -97 in the left swing; vanilla left -15..+18).
# 60 since game 25 ("the right arm is like bending when it swings"): at 30 the right forearm turned up to 96 deg about
# its length in the right swing; vanilla first person rolls a right wrist up to 65. With the elbow following Skyrim's
# bend plane (retarget.FOLLOW_PLANE) most clips now need a forearm turn of 0-22 deg.
WRIST_ROLL_MAX = 60.0
# The hand's turn away from Skyrim's pose in the forearm is smoothed over this many frames (retarget hand_smooth):
# the aim is kept where it moves slowly, the grip follows Skyrim's where the aim would snap it. Owner, game 25: the
# left grip "changes" mid swing (its fastest change 70 -> 47 deg per frame, the aim 6 deg off on the median; the rest
# is Skyrim's own strike, the hand turning the axe 61 deg in one frame).
HAND_SMOOTH = 2.0
# Skyrim's view against its 1st-person camera bone and the two games' FOVs (retarget.camera_anchor view_back / view_up
# / view_fov). Fitted 2026-12-11 on Skyrim SE filmed in slow motion (sgtm 0.1; owner: "Load into Skyrim and see"):
# the room turns with Camera1st's keys (1 px), the left fist over dw1hm1hm_attackright f7-f11 and the right over
# 1hm_attackrightdiagonal fit a view point at Camera1st (+-0.08 m), 0.08 m lower, at ~71 deg (the room's shift gave
# 71.4 deg for the world); Starfield 85 deg (fFPWorldFOV). The earlier 0.33 m back at 85 deg (fitted to the owner's
# modded Skyrim shot) put the left fist ~20 deg low through the sweep (136 px rms on a 960-wide screen, now ~40).
# The owner after game 29 (2026-12-11): "I think I did like it better before we changed the fov and position, but I
# like this wrist better": the 0.33 m view at 85 deg again (VIEW_UP 0, no FOV remap); the measured fit stays
# available (view_up -0.08, view_fov 71.4 / 85) but is not used.
# The wrist steady, the arm swinging (retarget.steady_wrist; owner, game 28: "it just needs to follow through on that
# swing without tilting the wrist weird"): each wrist's joint within 20 deg of the clip's first frame, turning at most
# 6 deg a frame (the left swing turned it 39 deg in one frame on screen, the power attack 33)
# Owner after game 30 (20 / 6): "the sword isn't really swing it's mostly the arm now": 45 / 10 lets the wrist take
# part in the swing (left swing blade turn on screen 354 -> 412 deg, game 27 499) without game 27's snap (43 deg in a
# frame -> 11) or bend-back (85 deg -> 50)
WRIST_HOLD = 45.0
WRIST_RATE = 10.0
VIEW_BACK = 0.33
VIEW_UP = 0.0
VIEW_FOV = None
VANILLA_FP = "meshes\\actors\\human\\_1stperson\\animations\\melee\\onehanded"

# (vanilla 1st-person one-handed file, Skyrim 1st-person clip). Unequip, walking and the block reactions stay vanilla
# (Skyrim has no 1st-person dual equip, unequip or block-intro clip; its walk cycles are the one-handed ones). The
# relaxed idle and the idle fidgets play the Dual idle (owner, game 19: before the first attack the arms were
# Starfield's own one-handed pose with the left weapon loose under the open hand); the draw is Skyrim's one-handed
# 1st-person draw, the left fist holding its weapon.
DUAL_FP = (
    ("idle", "dw1hm1hmidle"),
    ("turnleft", "dw_1stp_turnleft"),
    ("turnright", "dw_1stp_turnright"),
    ("meleeattack_a", "1hm_attackright"),
    ("meleeattack_b", "dw1hm1hm_attackright"),
    ("meleeattack_c", "dw1hm1hm_powerattack"),
    ("meleeattackpower", "dw_attackpowerforward"),
    ("meleeattackpower_a", "dw_attackpowerforward"),
    ("meleeattackpower_b", "dw_attackpowerstab"),
    ("meleeattacksprint", "dw1hm1hm_specialattackpower"),
    ("meleeblock_idle", "dw1hm1hmblockidle"),
    ("sprint", "dw_sprintforwardsword"),
    ("relaxed_idle", "dw1hm1hmidle"),
) + tuple((f"idle_flavor{n:02d}", "dw1hm1hmidle") for n in range(1, 8)) + (
    ("equip", "1hm_equip"),
)


def dest_folder() -> str:
    return "meshes\\" + stance_plugin.stance_folder(stance_plugin.DUAL, first_person=True)


def replace_specs(sky_names=None):
    """(hkx_to_af --replace specs, missing Skyrim clips). sky_names: the Skyrim clip paths present (lower case,
    backslashes); None = take every clip as present."""
    have = None if sky_names is None else {n.lower().replace("/", "\\") for n in sky_names}
    specs, missing = [], []
    for vanilla, clip in DUAL_FP:
        src = f"{SKY_FP}\\{clip}.hkx"
        if have is not None and src.lower() not in have:
            missing.append(clip)
            continue
        specs.append(f"{src}::{VANILLA_FP}\\{vanilla}.afx")
    return specs, missing


def move_into_stance(tmp: str, out: str) -> list:
    """Moves the clips hkx_to_af wrote under the vanilla folder into the Dual stance's 1st-person folder (flat: the
    Creation Kit lists only files directly in a listed folder); returns the file names."""
    src = os.path.join(tmp, *VANILLA_FP.split("\\"))
    dst = os.path.join(out, *dest_folder().split("\\"))
    os.makedirs(dst, exist_ok=True)
    moved = []
    for fn in sorted(os.listdir(src)) if os.path.isdir(src) else []:
        if fn.lower().endswith((".af", ".afx")):
            shutil.move(os.path.join(src, fn), os.path.join(dst, fn))
            moved.append(fn)
    return moved


def skyrim_names(skyrim_data: str):
    """Clip paths in Skyrim's animation archives (+ loose files), lower case."""
    from fo4sf import bsa
    names = set()
    for fn in os.listdir(skyrim_data):
        if fn.lower().endswith(".bsa") and "animation" in fn.lower():
            names.update(n.lower().replace("/", "\\") for n in bsa.Bsa(os.path.join(skyrim_data, fn)).names)
    loose = os.path.join(skyrim_data, *SKY_FP.split("\\"))
    if os.path.isdir(loose):
        names.update(f"{SKY_FP}\\{f}".lower() for f in os.listdir(loose))
    return names


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--calumi", required=True)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--list", action="store_true", help="print the slots and the clips found, convert nothing")
    a, rest = ap.parse_known_args(argv)
    out = os.path.abspath(a.out)
    if out.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    os.makedirs(out, exist_ok=True)
    specs, missing = replace_specs(skyrim_names(a.skyrim_data))
    for vanilla, clip in DUAL_FP:
        print(f"  {vanilla:20s} <- {clip}" + ("   (NOT FOUND: vanilla kept)" if clip in missing else ""))
    if a.list or not specs:
        return 0 if specs else 1
    import hkx_to_af
    with tempfile.TemporaryDirectory() as tmp:
        rc = hkx_to_af.main(rest + ["--calumi", a.calumi, "--skyrim-data", a.skyrim_data, "--starfield-data",
                                    a.starfield_data, "--out", tmp, "--first-person", "--fp-dual", "--weapon-in-hand",
                                    "--left-weapon", "--no-root-motion", "--view-back", str(VIEW_BACK),
                                    "--view-up", str(VIEW_UP)] + (["--view-fov", str(VIEW_FOV[0]), str(VIEW_FOV[1])]
                                                                  if VIEW_FOV else []) + [
                                    "--wrist-roll-max", str(WRIST_ROLL_MAX), "--follow-forearm",
                                    "--hand-smooth", str(HAND_SMOOTH),
                                    "--wrist-hold", str(WRIST_HOLD), "--wrist-rate", str(WRIST_RATE),
                                    "--fist-from", f"{SKY_FP}\\{FIST_FROM}.hkx"] + [x for s in specs for x in ("--replace", s)])
        for fn in ("report.json",):
            if os.path.exists(os.path.join(tmp, fn)):
                shutil.copy(os.path.join(tmp, fn), os.path.join(out, "fp_dual_report.json"))
        moved = move_into_stance(tmp, out)
    print(f"{len(moved)} files in {dest_folder()}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
