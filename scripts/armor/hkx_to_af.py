"""Convert Skyrim .hkx animations into Starfield .af clips: decode (skyrimhkx / hkxspline), retarget onto Starfield's
human skeleton (retarget, skeletonmap), write .af + .afx + events through CALUMI (af_writer), and read every file back
through CALUMI to check it (--no-verify skips that). Outputs go outside the repository.

    python -I scripts\\armor\\hkx_to_af.py --calumi "<CALUMI.Animation.dll>" --skyrim-data "$SKY" --starfield-data "$SF\\Data" ^
        --out C:\\Modding\\work\\af_test --clip "meshes\\actors\\character\\animations\\mt_idle.hkx" [--clip ...] [--tag Idle]

Sources (each either a file or read from the game's archives):
  clips             --clip <archive path inside Skyrim's BSAs or a .hkx file on disk> (repeatable), or --clip-dir
  Skyrim skeleton   --skyrim-skeleton <skeleton.hkx>, default meshes\\actors\\character\\character assets\\skeleton.hkx
  Starfield skeleton --starfield-skeleton <skeleton.nif>, default the human skeleton.nif from the Meshes BA2s
  Starfield rig     --starfield-rig <skeleton.rig>: save against the game's own rig (what the in-game test needs;
                    default: the human .rig found in Starfield - Animations.ba2, extracted next to the output);
                    --own-rig writes a rig built from the skeleton NIF instead
Writes <out>\\<clip>.af / .afx / .events.json and report.json (per clip: frames, keys, bytes, read-back error).

--replace "<clip>::<vanilla .afx>" (repeatable): replace a vanilla clip in place. The clip is written under the vanilla
path and file name (out\\meshes\\actors\\...\\Idle.af + .afx; copy out\\meshes into Starfield's Data as loose files), and
its .afx is the vanilla descriptor fitted to the new clip (af_writer.retime_descriptor: tag, flags, payloads kept,
frames scaled, HitFrame / footsteps taken from the Skyrim clip). The vanilla .afx is a file, or a path read from the
game's archives (--starfield-data). Reusing the vanilla path should keep the AnimTextData caches valid (unverified).
"<clip>::<vanilla .afx>::<NAME>" adds the clip beside that vanilla one under its own file name and <tag> NAME instead
(e.g. BFCO_Attack4 for a graph that plays tag BFCO_Attack4), the vanilla descriptor serving as the template.
"<clip>::<vanilla .afx>::tag:<NAME>" keeps the vanilla path and file name, sets <tag> NAME and removes <prefix>
(clips are found by (<prefix>, <tag>), verified on the vanilla sneak / zero-g descriptors; owner, in game 2026-10-19:
a new loose file under a new tag is not found - so existing paths are reused under new keys). Such a host's flags are
made a standing attack's (af_writer.ground_flags: zero-g "Motion Driven" off, "Allow Rotation" on; root motion did not
play on zero-g hosts, owner 2026-10-23).

--bfco: attack clips carrying BFCO / MCO markers (BFCO_NextWinStart, BFCO_DIY_recovery, ...) get their descriptor's
attack windows from those markers (fo4sf.bfco: bCanComboAttack, bDontAllowAttack / PowerAttack, bFreeMovement,
AttackStateNextAttack).

--osf PACK: write the clips as an OSF Animation content pack instead (a clipLibrary and one looping scene per clip) (Nexus 17457, github.com/ozooma10/osf-animation;
plays .af / .glb clips on actors from an in-game browser, F10): <out>\\OSF\\Animations\\<PACK>\\*.af plus
<out>\\OSF\\<pack>.osf.json (a "clipLibrary" catalog, per OSF's docs/GETTING_STARTED.md). Copy <out>\\OSF into
Starfield's Data folder, then in game: cgf "OSF.ReloadPacks", F10, pick the clip, play it on the player or an NPC.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))

import numpy as np  # noqa: E402

from fo4sf import (af_writer, animdata, ba2, bfco, bsa, retarget, rootmotion, skeletonmap,  # noqa: E402
                   skyrimbehavior, skyrimhkx)

SKY_SKELETON = r"meshes\actors\character\character assets\skeleton.hkx"
SF_SKELETON_RX = re.compile(r"meshes/actors/human/characterassets/skeleton\.nif$", re.I)
SF_RIG_RX = re.compile(r"actors/human/.*characterassets/skeleton\.rig$", re.I)
# --first-person: both games' 1st-person skeletons (Skyrim's skeletonfirst.hkx; Starfield's _1stperson skeleton NIF
# and rig, the bones its 1st-person clips index) and retarget.camera_anchor (the hands placed against the camera bone)
SKY_SKELETON_FP = r"meshes\actors\character\_1stperson\characterassets\skeletonfirst.hkx"
SF_SKELETON_FP_RX = re.compile(r"meshes/actors/human/_1stperson/characterassets/skeleton\.nif$", re.I)
SF_RIG_FP_RX = re.compile(r"meshes/actors/human/_1stperson/characterassets/skeleton\.rig$", re.I)


def skeleton_sources(first_person: bool):
    """(Skyrim skeleton path, Starfield skeleton NIF pattern, Starfield rig pattern) for the view."""
    if first_person:
        return SKY_SKELETON_FP, SF_SKELETON_FP_RX, SF_RIG_FP_RX
    return SKY_SKELETON, SF_SKELETON_RX, SF_RIG_RX


FPS = 30.0                                     # Starfield clip rate


def clip_parts(clip: str) -> list:
    """A clip argument's files: "dir\\a.hkx+b.hkx" -> ["dir\\a.hkx", "dir\\b.hkx"] (later parts without a folder
    take the first one's)."""
    parts = clip.split("+")
    cut = max(parts[0].rfind("\\"), parts[0].rfind("/"))
    d = parts[0][:cut + 1]
    return [parts[0]] + [p if ("\\" in p or "/" in p) else d + p for p in parts[1:]]


def read_any(path, skyrim=None):
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            return fh.read()
    if skyrim is None:
        raise SystemExit(f"not found: {path}")
    d = skyrim._read(bsa.norm(path))
    if d is None:
        raise SystemExit(f"not in Skyrim's archives: {path}")
    return d


_ARCHIVES = {}       # archive path -> opened Ba2 (its name table parsed once per run, not once per file read)


def _archives(data_dir, prefixes):
    """The game's .ba2 archives whose names start with one of prefixes, in name order, each opened once per run
    (2026-11-10: race_heads' face-part baking reads a few thousand files; reopening every archive per file made the
    run look stuck after the mouths)."""
    out = []
    for fn in sorted(os.listdir(data_dir)):
        if fn.lower().startswith(prefixes) and fn.lower().endswith(".ba2"):
            path = os.path.join(data_dir, fn)
            if path not in _ARCHIVES:
                _ARCHIVES[path] = ba2.Ba2(path)
            out.append(_ARCHIVES[path])
    return out


def starfield_find(data_dir, rx, prefixes=("starfield - meshes", "starfield - animations")):
    for arc in _archives(data_dir, prefixes):
        for i, n in enumerate(arc.names):
            if rx.search(n.replace("\\", "/")):
                return n, arc.read(i)
    return None, None


def vanilla_file(path, starfield_data):
    """(bytes, Data-relative path with forward slashes, lower case) of a vanilla file: a file on disk (its path from
    'meshes/' on is the Data path) or a path read from the game's archives."""
    p = path.replace("\\", "/")
    low = p.lower()
    rel = low[low.index("meshes/"):] if "meshes/" in low else low.lstrip("/")
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            return fh.read(), rel
    if not starfield_data:
        raise SystemExit(f"not a file and no --starfield-data to look in: {path}")
    data = None
    for arc in _archives(starfield_data, ("starfield - animations", "starfield - meshes", "shatteredspace", "sfbgs")):
        i = arc.find(rel)                 # exact name, any case or slash direction (the archive's own index)
        if i is not None:
            data = arc.read(i)
            break
    if data is None:
        raise SystemExit(f"not in the game's archives: {rel}")
    return data, rel


def vanilla_last_frame(lib, rig_path, vafx, starfield_data, out):
    """The vanilla clip's last frame (its .af beside the .afx, read through CALUMI), so the descriptor is scaled
    exactly rather than from its largest marker; None when the .af or a rig is not at hand."""
    if not rig_path:
        return None
    vaf = re.sub(r"\.afx$", ".af", vafx, flags=re.I)
    try:
        data, rel = vanilla_file(vaf, starfield_data)
    except SystemExit:
        return None
    tmp = os.path.join(out, "_vanilla_" + os.path.basename(rel))
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        return int(af_writer.read_back(lib, tmp, rig_path, absolute=False)["frames"]) - 1
    except af_writer.CalumiError:
        return None


def com_shift(lib, rig_path, game_rig, vafx, starfield_data, lt, lq, out):
    """Horizontal (x, y) offset that moves our clip's mean COM onto the vanilla clip's (COM hangs off Root at the
    origin, so its world position is its local translation)."""
    vaf = re.sub(r"\.afx$", ".af", vafx, flags=re.I)
    data, rel = vanilla_file(vaf, starfield_data)
    tmp = os.path.join(out, "_vanilla_" + os.path.basename(rel))
    with open(tmp, "wb") as fh:
        fh.write(data)
    rb = af_writer.read_back(lib, tmp, rig_path)                 # absolute locals
    keys = rb["translations"].get("COM") or [(0, tuple(game_rig.t[game_rig.index["COM"]]))]
    vanilla = np.mean([v for _f, v in keys], axis=0)
    ours = np.mean(lt[:, game_rig.index["COM"]], axis=0)
    return (vanilla - ours)[:2]


def compare(rb, res, sf_index):
    """Largest read-back error over every frame (sign-aligned nlerp between keys)."""
    def at(keys, f, quat):
        fr = [k for k, _ in keys]
        j = int(np.searchsorted(fr, f))
        if j < len(fr) and fr[j] == f:
            return np.array(keys[j][1])
        a, b = np.array(keys[j - 1][1]), np.array(keys[j][1])
        t = (f - keys[j - 1][0]) / (keys[j][0] - keys[j - 1][0])
        if quat and np.dot(a, b) < 0:
            b = -b
        v = a * (1 - t) + b * t
        return v / np.linalg.norm(v) if quat else v
    mq = mt = 0.0
    for n in rb["bones"]:
        i = sf_index[n]
        for f in range(res["frames"]):
            q, w = at(rb["rotations"][n], f, True), res["q"][f, i]
            mq = max(mq, min(np.max(np.abs(q - w)), np.max(np.abs(q + w))))
            mt = max(mt, float(np.max(np.abs(at(rb["translations"][n], f, False) - res["t"][f, i]))))
    return round(float(mq), 5), round(mt, 6)


def load_motion_data(paths, project, behaviors_dir=None):
    """({clip stem: motion block}, report) from animationdatasinglefile texts / fragment folders (animdata)."""
    sources = []
    for path in paths:
        if os.path.isdir(path):
            sources.append(animdata.read_fragments(path))
        else:
            with open(path, encoding="latin-1") as fh:
                sources.append(animdata.parse(fh.read()))
    merged = animdata.merge(*sources)
    proj = next((p for k, p in merged.items() if k.lower() == project.lower()), None)
    if proj is None:
        sys.exit(f"--motion-project {project}: not in --motion-data (projects: {', '.join(sorted(merged)[:12])} ...)")
    generators = {}
    if behaviors_dir:
        behaviors = []
        for root, _dirs, files in os.walk(behaviors_dir):
            for fn in files:
                if fn.lower().endswith(".hkx"):
                    with open(os.path.join(root, fn), "rb") as fh:
                        try:
                            behaviors.append(skyrimbehavior.read(fh.read()))
                        except Exception as e:                      # characters / skeletons are not behaviours
                            print(f"  {fn}: not read as a behaviour ({e})")
        generators = animdata.clip_generators(behaviors)
    report = {}
    return animdata.clip_motion(proj, generators, report), report


def parse_props(specs) -> dict:
    """--prop SKYRIM=STARFIELD (repeatable) -> {Skyrim bone: Starfield bone}."""
    out = {}
    for spec in specs or []:
        a, _, b = spec.partition("=")
        if not a.strip() or not b.strip():
            raise SystemExit(f"--prop wants SKYRIM=STARFIELD, got {spec}")
        out[a.strip()] = b.strip()
    return out


def parse_fit(specs):
    """--fit NAME=SECONDS -> {name lower: seconds}; NAME is the written clip (the vanilla target, e.g. MeleeBlock_Into)
    or the source clip's file name."""
    out = {}
    for spec in specs:
        name, _, sec = spec.partition("=")
        try:
            secs = float(sec)
        except ValueError:
            secs = 0.0
        if not name or secs <= 0:
            raise ValueError(f"--fit wants NAME=SECONDS (> 0), got {spec}")
        out[name.strip().lower()] = secs
    return out


def fit_clip(clip, seconds):
    """The clip played fast or slow enough to last `seconds` (Skyrim blends into its block pose in ~0.1 s where
    Starfield plays a 26-frame raise: the block clip played short stands in for the raise)."""
    fps = float(clip.get("fps") or 30.0)
    dur = float(clip.get("duration") or 0.0) or (int(clip["frames"]) - 1) / fps
    if dur <= 0 or seconds <= 0:
        return clip
    return retarget.play_speed(clip, dur / seconds)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--calumi", required=True, help="CALUMI.Animation.dll (Windows) or libcalumi.so (Linux build)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--clip", action="append", default=[])
    ap.add_argument("--clip-dir", help="convert every .hkx animation in this folder")
    ap.add_argument("--skyrim-data")
    ap.add_argument("--starfield-data")
    ap.add_argument("--skyrim-skeleton")
    ap.add_argument("--starfield-skeleton")
    ap.add_argument("--starfield-rig")
    ap.add_argument("--own-rig", action="store_true", help="write a rig from the skeleton NIF instead of the game's")
    ap.add_argument("--tag", help="the .afx tag (default: the clip's file name)")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--no-foot-plant", action="store_true", help="skip the foot-planting IK pass")
    ap.add_argument("--upright-body", action="store_true",
                    help="COM, pelvis, spine and legs at the rest pose, every other bone at its world rotation "
                         "(retarget.upright_body: casting clips for Starfield's upper-body layer)")
    ap.add_argument("--osf", metavar="PACK", help="write an OSF Animation content pack named PACK (see above)")
    ap.add_argument("--join-blend", type=float, default=0.0, metavar="SECONDS",
                    help="CLIP A.hkx+B.hkx: crossfade each join over this long (retarget.concat; 0 = cut)")
    ap.add_argument("--replace", action="append", default=[], metavar="CLIP::VANILLA_AFX",
                    help="replace a vanilla clip in place (see above); repeatable")
    ap.add_argument("--weapon-in-hand", action="store_true",
                    help="melee clips: turn the right hand so the weapon, held in the vanilla grip, points as Skyrim's "
                         "does (otherwise the hand follows Skyrim's and the blade is ~20-30 deg off), and animate "
                         "R_AnimObject3 on the weapon as vanilla combat clips do")
    ap.add_argument("--left-weapon", action="store_true",
                    help="dual wield: hold a weapon in the left fist (mirror of the right grip) and, with "
                         "--weapon-in-hand, turn the left hand so it points as Skyrim's left weapon does")
    ap.add_argument("--two-hand-grip", action="store_true",
                    help="two-handed weapons: keep the left hand where Skyrim has it on the weapon (IK on the left arm)")
    ap.add_argument("--ease-out", type=int, default=0, metavar="FRAMES",
                    help="with --replace, for attacks (the vanilla descriptor has a HitFrame): re-time the last FRAMES "
                         "frames so the clip settles on its last pose (Skyrim attacks end mid-step)")
    ap.add_argument("--bfco", action="store_true", help="descriptor windows from BFCO / MCO markers (see above)")
    ap.add_argument("--fit", action="append", default=[], metavar="NAME=SECONDS",
                    help="play the clip written as NAME (vanilla target or source clip name) in SECONDS")
    ap.add_argument("--no-root-motion", action="store_true",
                    help="ignore animmotion / animrotation annotations (root motion of animation packs such as BFCO)")
    ap.add_argument("--motion", action="append", default=[], metavar="CLIP=FILE:ID",
                    help="root motion for clip CLIP (file stem) from motion block ID of an animationdatasinglefile-style "
                         "text (Skyrim keeps vanilla and older packs' motion there, not in the clip); repeatable")
    ap.add_argument("--motion-data", action="append", default=[], metavar="PATH",
                    help="automatic root motion: Skyrim's animationdatasinglefile.txt, or a Nemesis / Pandora "
                         "'animationdatasinglefile' fragment folder (later ones override earlier ones); clips without "
                         "motion annotations of their own get the motion of the clip generators that play them")
    ap.add_argument("--motion-project", default="DefaultMale",
                    help="behaviour project of --motion-data (DefaultMale / DefaultFemale: third person, FirstPerson)")
    ap.add_argument("--motion-behaviors", metavar="DIR",
                    help="folder of the project's behaviour .hkx files (clip generator -> animation file); without it "
                         "a clip generator's name is taken as the clip's file name")
    ap.add_argument("--plugin-events", nargs="?", const="", default=None, metavar="HOST",
                    help="write the annotations the combat plugin reads (MCO / BFCO windows, PIE.@ commands, TKDR_, "
                         "TDM_, Collision_) into the .afx events; with HOST, all as events named HOST carrying the "
                         "Skyrim annotation as payload (the plugin's sPluginEventHost)")
    ap.add_argument("--into", metavar="DATA_FOLDER",
                    help="with --replace: write into this folder (relative to Data, e.g. meshes\\actors\\human\\"
                         "animations\\furniture\\s2s_sit) instead of the vanilla clip's own, keeping the vanilla file "
                         "name and tag: a set of our own that a keyword-picked animation entry puts first")
    ap.add_argument("--com-shift", metavar="X,Y",
                    help="shift every clip's COM by these metres (one seat offset for a whole furniture set, e.g. the "
                         "--align-com result of its Idle), instead of --align-com per clip")
    ap.add_argument("--body-profiles", metavar="JSON",
                    help="body_profiles.py's body_profiles.json: hands near the body keep their place relative to its "
                         "surface on Starfield's differently proportioned body (retarget.keep_contacts)")
    ap.add_argument("--prop", action="append", default=[], metavar="SKYRIM=STARFIELD",
                    help="a hand-held prop bone (e.g. AnimObjectR=R_AnimObject1): the Starfield bone takes Skyrim's prop "
                         "pose relative to the hand (retarget.place_props) and is written into the clip (not left out "
                         "as NOT_ANIMATED), so an animation object attached to it sits in the hand as in Skyrim")
    ap.add_argument("--shoulder-calibration", metavar="JSON",
                    help="af_pose.py --calibrate-shoulders' output: clavicles turned so the shoulders sit as in "
                         "Starfield's clips (retarget.apply_shoulder_offsets)")
    ap.add_argument("--hand-clearance", metavar="UP[,OUT]",
                    help="seated clips: lift a hand resting on its thigh to at least UP metres above the hip-knee line "
                         "(and OUT to the outside of it) by arm IK; Starfield's thighs are thicker than Skyrim's "
                         "(Starfield's chair Idle: about 0.13,0.03)")
    ap.add_argument("--look-ahead", type=float, default=0.0, metavar="DEG",
                    help="turn neck and head so the head faces the character's forward, at most DEG from the chest's "
                         "facing (what Skyrim's player head tracking does in game; retarget.look_ahead). 0 = off")
    ap.add_argument("--first-person", action="store_true",
                    help="1st-person clips: both games' 1st-person skeletons by default (skeleton_sources) and the "
                         "wrists placed against the camera bone as Skyrim has them (retarget.camera_anchor); no foot "
                         "planting")
    ap.add_argument("--hand-smooth", type=float, default=0.0, metavar="FRAMES",
                    help="first person: the hand's turn away from Skyrim's pose smoothed over this many frames "
                         "(retarget hand_smooth)")
    ap.add_argument("--fist-from", metavar="CLIP",
                    help="hold every clip's finger bones at this Skyrim clip's first frame (retarget.hold_pose)")
    ap.add_argument("--follow-forearm", action="store_true",
                    help="first person: camera_anchor puts the elbow so the forearm points as Skyrim's does")
    ap.add_argument("--wrist-roll-max", type=float, default=None, metavar="DEG",
                    help="first person: a wrist's roll about the forearm past DEG goes into the forearm (retarget."
                         "forearm_takes_roll; no clip keys Starfield's forearm twist bones)")
    ap.add_argument("--view-back", type=float, default=0.0, metavar="METRES",
                    help="--first-person: Skyrim's view point this far behind its camera bone; each wrist moves along "
                         "that line of sight at its own distance (retarget.camera_anchor; fp_dual_pack uses 0.33)")
    ap.add_argument("--wrist-hold", type=float, default=None,
                    help="--first-person: each wrist's joint stays within this many degrees of the clip's first frame "
                         "(retarget steady_wrist)")
    ap.add_argument("--wrist-rate", type=float, default=None,
                    help="--first-person: each wrist's joint turns at most this many degrees per frame")
    ap.add_argument("--fp-dual", action="store_true",
                    help="--first-person: the dual-wield hand rules too (retarget fp_dual; fp_dual_pack passes it). "
                         "Without it a first-person conversion is the one the casting clips were verified with")
    ap.add_argument("--view-up", type=float, default=0.0, metavar="METRES",
                    help="--first-person: Skyrim's view point this far above its camera bone (negative: below)")
    ap.add_argument("--view-fov", type=float, nargs=2, default=None, metavar=("SKYRIM_DEG", "STARFIELD_DEG"),
                    help="--first-person: horizontal FOVs (16:9); each wrist goes where Skyrim's shows on Starfield's "
                         "screen, seen from --view-back / --view-up (retarget.camera_anchor view_fov)")
    ap.add_argument("--align-com", action="store_true",
                    help="with --replace: shift the clip so its mean COM sits where the vanilla clip's does, "
                         "horizontally (seat / furniture position; reads the vanilla .af beside the .afx)")
    a = ap.parse_args(argv)
    shoulders = None
    if a.shoulder_calibration:
        with open(a.shoulder_calibration, encoding="utf-8") as fh:
            shoulders = {k: v for k, v in json.load(fh).items() if k in ("L", "R")}
    profiles = None
    if a.body_profiles:
        with open(a.body_profiles, encoding="utf-8") as fh:
            profiles = json.load(fh)
    hand_clear = None
    if a.hand_clearance:
        try:
            hand_clear = [float(x) for x in a.hand_clearance.split(",")]
            assert 1 <= len(hand_clear) <= 2
        except (ValueError, AssertionError):
            sys.exit(f"--hand-clearance wants UP[,OUT] in metres, got {a.hand_clearance}")
    fixed_shift = None
    if a.com_shift:
        try:
            fixed_shift = np.array([float(x) for x in a.com_shift.split(",")], dtype=np.float64)
            assert fixed_shift.shape == (2,)
        except (ValueError, AssertionError):
            sys.exit(f"--com-shift wants X,Y in metres, got {a.com_shift}")
    out = os.path.abspath(a.out)
    if out.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    os.makedirs(out, exist_ok=True)
    try:
        fits = parse_fit(a.fit)
    except ValueError as e:
        sys.exit(str(e))
    motion_data = {}
    for spec in a.motion:
        stem, _, src = spec.partition("=")
        path, _, ident = src.rpartition(":")
        if not (stem and path and ident):
            sys.exit(f"--motion {spec}: expected CLIP=FILE:ID")
        with open(path, encoding="latin-1") as fh:
            blocks = rootmotion.parse_motion_data(fh.read())
        if ident not in blocks:
            sys.exit(f"--motion {spec}: no motion block {ident} in {path}")
        motion_data[stem.lower()] = blocks[ident]
    auto_motion, auto_report = {}, {}
    if a.motion_data:
        auto_motion, auto_report = load_motion_data(a.motion_data, a.motion_project, a.motion_behaviors)
        print(f"motion data: {len(auto_motion)} clips with motion in {a.motion_project} "
              f"({auto_report.get('by_behavior', 0)} generators mapped by behaviour, {auto_report.get('by_name', 0)} "
              f"by name)")
    sky = bsa.SkyrimArchives(a.skyrim_data) if a.skyrim_data else None
    sky_skeleton, sf_skeleton_rx, sf_rig_rx = skeleton_sources(a.first_person)
    sk_desc = skyrimhkx.describe(read_any(a.skyrim_skeleton or sky_skeleton, sky))
    sk = retarget.rig_from_hkx_skeleton(next(s for s in sk_desc["skeletons"] if len(s["bones"]) > 20))
    if a.starfield_skeleton:
        sf_nif = read_any(a.starfield_skeleton)
    else:
        if not a.starfield_data:
            sys.exit("give --starfield-skeleton or --starfield-data")
        name, sf_nif = starfield_find(a.starfield_data, sf_skeleton_rx)
        if sf_nif is None:
            sys.exit("Starfield human skeleton.nif not found in the Meshes archives")
        print(f"Starfield skeleton: {name}")
    sf = retarget.rig_from_nif(sf_nif)
    rig_path = None
    if not a.own_rig:
        if a.starfield_rig:
            rig_path = a.starfield_rig
        elif a.starfield_data:
            name, data = starfield_find(a.starfield_data, sf_rig_rx, ("starfield - animations",))
            if data is not None:
                rig_path = os.path.join(out, "vanilla_skeleton.rig")
                with open(rig_path, "wb") as fh:
                    fh.write(data)
                print(f"Starfield rig: {name} (saved against it)")
        if rig_path is None:
            print("no game rig found: writing our own (--own-rig); the in-game test needs the game's rig")
    game_rig = None
    if rig_path is not None:                     # clips index the game rig's bones, in its order and hierarchy
        g = af_writer.load_rig(a.calumi, rig_path)
        game_rig = retarget.Rig(g["names"], g["parents"], g["t"], g["q"])
        if game_rig.names != g["names"]:
            sys.exit("the game rig does not list parents before children")
        missing = [n for n in game_rig.names if n.lower() not in {x.lower() for x in sf.names}]
        print(f"game rig: {len(game_rig.names)} bones ({g['animated']} animated); kept at rest (not in the skeleton "
              f"NIF): {missing}")
        # vanilla clips animate only the rig's Default-type bones (the twist bones, listed last, are procedural)
        animated = [i for i, t in enumerate(g["types"]) if t == "Default"]
        if animated != list(range(len(animated))):
            sys.exit("the game rig's animated bones are not listed first")
        n_anim = len(animated)
        save_rig = rig_path
        if n_anim < len(g["names"]):             # save against the animated prefix: the vanilla header bone count
            save_rig = af_writer.rig_prefix(a.calumi, rig_path, n_anim, os.path.join(out, "_animated_bones.rig"))
    clip_dir = out
    if a.osf:
        pack_id = re.sub(r"[^A-Za-z0-9_]+", "", a.osf) or "SkyrimPort"
        clip_dir = os.path.join(out, "OSF", "Animations", pack_id)
        os.makedirs(clip_dir, exist_ok=True)
    clips = [(c, None, None) for c in a.clip]
    for r in a.replace:
        parts = r.split("::")
        if len(parts) not in (2, 3) or not all(parts):
            sys.exit(f"--replace wants CLIP::VANILLA_AFX[::NAME], got {r}")
        clips.append((parts[0], parts[1], parts[2] if len(parts) == 3 else None))
    if a.clip_dir:
        for d, _ds, fns in os.walk(a.clip_dir):
            clips += [(os.path.join(d, f), None, None) for f in sorted(fns) if f.lower().endswith(".hkx")]
    props = parse_props(a.prop)
    fist = None
    if a.fist_from:                              # the fingers held as this clip's first frame has them
        fist = retarget.finger_pose(skyrimhkx.decode_clip(read_any(a.fist_from, sky), sk.names))
        print(f"fingers held at {a.fist_from} frame 0: {len(fist)} bones")
    omit = tuple(b for b in skeletonmap.NOT_ANIMATED if b not in props.values())
    if a.weapon_in_hand:                       # melee clips: these follow the weapon, as in vanilla combat clips
        omit = tuple(b for b in omit if b not in skeletonmap.WEAPON_FOLLOWERS)
    report = []
    for c, vafx, new_name in clips:
        name = os.path.splitext(os.path.basename(c.replace("\\", "/")))[0]
        row = {"clip": c, "name": name}
        target_dir, like, file_name, like_last = clip_dir, None, None, None
        try:
            if vafx:
                like, rel = vanilla_file(vafx, a.starfield_data)
                fn_m = re.search(rb"<filename>\s*([^<]+?)\s*</filename>", like)
                file_name = os.path.splitext((fn_m.group(1).decode() if fn_m else os.path.basename(rel)))[0]
                if new_name and not new_name.startswith("tag:"):
                    file_name = new_name
                target_dir = os.path.join(out, *os.path.dirname(rel).split("/"))
                row["replaces"] = f"{os.path.dirname(rel)}/{file_name}.af"
                if a.into:
                    target_dir = os.path.join(out, *[x for x in a.into.replace("/", "\\").split("\\") if x])
                    row["into"] = a.into
                    row["template"] = row.pop("replaces")
                like_last = vanilla_last_frame(a.calumi, rig_path, vafx, a.starfield_data, out)
                if like_last is not None:
                    row["vanilla_frames"] = like_last + 1
            try:
                # CLIP may be A.hkx+B.hkx: the clips one after another (retarget.concat; the forge's Discard + Pull)
                parts = [skyrimhkx.decode_clip(read_any(p, sky), sk.names) for p in clip_parts(c)]
                clip = parts[0] if len(parts) == 1 else retarget.concat(parts, FPS, a.join_blend)
                if len(parts) > 1:
                    row["concatenated_frames"] = clip["concatenated"]
                    row["part_starts"] = clip["part_starts"]                  # each part's first frame (30 fps)
                    row["blend_frames"] = clip["blend_frames"]
                    row["join_turn_deg"] = clip["join_turn_deg"]              # ~0: the clips chain without a jump
                    row["join_worst"] = clip["join_worst"]                    # body bones (AnimObject* left out)
            except skyrimhkx.HkxError as e:
                if "no hkaSplineCompressedAnimation" in str(e):  # skeletons, behaviours: not clips
                    row["skipped"] = "not an animation"
                    report.append(row)
                    continue
                raise
            if fist is not None:
                clip = retarget.hold_pose(clip, fist)
                row["fingers_held"] = len(fist)
            if a.upright_body:
                clip = retarget.upright_body(clip, sk)
                row["upright_body"] = len(clip["upright_bones"])
            if name.lower() in motion_data:                           # explicit --motion
                clip = dict(clip, annotations=[e for e in clip["annotations"]
                                               if not rootmotion.is_motion_annotation(e.get("text", ""))]
                            + rootmotion.motion_annotations(motion_data[name.lower()]))
                row["motion_data"] = True
            elif name.lower() in auto_motion and not any(rootmotion.is_motion_annotation(e.get("text", ""))
                                                         for e in clip["annotations"]):
                clip = dict(clip, annotations=clip["annotations"] + rootmotion.motion_annotations(auto_motion[name.lower()]))
                row["motion_data"] = "auto"
            if a.bfco:                                                # MCO_AttackSpeed baked into the clip
                spd = bfco.markers(clip["annotations"]).get("speed")
                if spd and spd > 0 and abs(spd - 1.0) > 1e-6:
                    clip = retarget.play_speed(clip, spd)
                    row["attack_speed"] = spd
            fit = fits.get((file_name or "").lower()) or fits.get(name.lower())
            if fit:
                clip = fit_clip(clip, fit)
                row["fit_seconds"] = fit
            if clip.get("fps") and abs(clip["fps"] - FPS) > 0.01:
                row["resampled_from_fps"] = clip["fps"]
                clip = retarget.resample(clip, FPS)                   # Starfield clips play at 30 fps
            motion = None if a.no_root_motion else rootmotion.from_annotations(clip["annotations"], clip["frames"], FPS)
            events = [e for e in clip["annotations"] if not rootmotion.is_motion_annotation(e.get("text", ""))]
            res = retarget.retarget(clip, sk, sf, weapon_in_hand=a.weapon_in_hand, left_weapon=a.left_weapon,
                                    two_hand_grip=a.two_hand_grip, body_profiles=profiles,
                                    shoulder_offsets=shoulders, props=props or None, look_ahead_deg=a.look_ahead,
                                    first_person=a.first_person, view_back=a.view_back, view_up=a.view_up,
                                    view_fov=tuple(a.view_fov) if a.view_fov else None,
                                    wrist_roll_max_deg=a.wrist_roll_max, follow_forearm=a.follow_forearm,
                                    hand_smooth=a.hand_smooth, fp_dual=a.fp_dual,
                                    wrist_hold_deg=a.wrist_hold, wrist_rate_deg=a.wrist_rate)
            if res.get("first_person"):
                row["first_person"] = res["first_person"]
            if res.get("props"):
                row["props"] = res["props"]
            if res.get("two_hand_grip"):
                row["two_hand_grip"] = res["two_hand_grip"]
            if res.get("contacts"):
                row["contacts"] = res["contacts"]
            if res.get("shoulders"):
                row["shoulders_turned_deg"] = res["shoulders"]
            if res.get("look_ahead"):
                row["look_ahead"] = res["look_ahead"]
            if not (a.no_foot_plant or a.first_person):
                res = retarget.plant_feet(clip, sk, sf, res)
            chk = retarget.check(clip, sk, sf, res)
            out_rig, out_t, out_q = sf, res["t"], res["q"]
            root_end = None
            if game_rig is not None:
                out_t, out_q = retarget.rehome(sf, res["t"], res["q"], game_rig.names, game_rig.parents,
                                               game_rig.t, game_rig.q)
                out_t, out_q = out_t[:, :n_anim], out_q[:, :n_anim]
                out_rig = retarget.Rig(game_rig.names[:n_anim], game_rig.parents[:n_anim], game_rig.t[:n_anim],
                                       game_rig.q[:n_anim])
                if motion is not None and "Root" in out_rig.index:
                    mt, mq = rootmotion.root_track(motion, retarget.SKYRIM_M_PER_UNIT, res.get("height_scale", 1.0))
                    if rootmotion.moves(mt, mq):
                        ri = out_rig.index["Root"]
                        out_t, out_q = out_t.copy(), out_q.copy()
                        out_t[:, ri] = out_rig.t[ri] + mt
                        out_q[:, ri] = retarget.qmul(mq, np.broadcast_to(out_rig.q[ri], mq.shape))
                        root_end = (mt[-1], mq[-1])
                        row["root_motion_m"] = [round(float(x), 3) for x in mt[-1]]
                        row["root_yaw_deg"] = round(rootmotion.yaw_degrees(mq[-1]), 2)
                if vafx and a.ease_out and b"<name>HitFrame</name>" in like:
                    out_t, out_q = retarget.ease_out(out_t, out_q, a.ease_out)
                    row["eased_frames"] = a.ease_out
                out_t, out_q = retarget.hold_rest_rotation(out_rig, out_t, out_q, skeletonmap.HOLD_REST_ROTATION)
                if a.weapon_in_hand:
                    out_t, out_q = retarget.copy_world(out_rig, out_t, out_q, skeletonmap.WEAPON_FOLLOWERS)
                if hand_clear:
                    out_t, out_q, lifted = retarget.lift_hands(out_rig, out_t, out_q, *hand_clear)
                    row["hands_lifted"] = lifted
                if fixed_shift is not None:
                    out_t = out_t.copy()
                    out_t[:, game_rig.index["COM"], :2] += fixed_shift
                    row["com_shift_m"] = [round(float(x), 3) for x in fixed_shift]
                elif vafx and a.align_com:
                    shift = com_shift(a.calumi, rig_path, game_rig, vafx, a.starfield_data, out_t, out_q, out)
                    out_t = out_t.copy()
                    out_t[:, game_rig.index["COM"], :2] += shift
                    row["com_shift_m"] = [round(float(x), 3) for x in shift]
            hit = retarget.blade_peak(out_rig, out_t, out_q) if vafx else None     # used if vanilla has HitFrame
            w = af_writer.write(a.calumi, target_dir, name, out_rig.names, out_rig.parents, out_rig.t, out_rig.q,
                                out_t, out_q, tag=a.tag or name, rig_path=save_rig if game_rig is not None
                                else rig_path, events=events,
                                like_afx=like, like_last=like_last, file_name=file_name,
                                omit=(tuple(b for b in omit if not (root_end is not None and b == "Root")) if game_rig is not None
                                      else ()), hit_frame=hit, plugin_event_host=a.plugin_events)
            if game_rig is not None and root_end is not None:            # the header repeats where Root ends
                rootmotion.patch_header(w["af"], *root_end)
            afx_path = os.path.splitext(w["af"])[0] + ".afx"
            if (new_name or a.bfco) and os.path.isfile(afx_path):
                with open(afx_path, "rb") as fh:
                    afx = fh.read()
                if new_name:
                    if new_name.startswith("tag:"):
                        afx = af_writer.set_tag(afx, new_name[4:], os.path.basename(w["af"]), prefix=None)
                        afx = af_writer.ground_flags(afx)       # a sneak / zero-g host now plays a standing attack
                    else:
                        afx = af_writer.set_tag(afx, new_name, os.path.basename(w["af"]))
                marks = bfco.markers(events) if a.bfco else None
                if marks and bfco.is_attack(marks):
                    afx = bfco.apply(afx, marks, w["frames"] - 1, FPS)
                    row["bfco"] = {k: v for k, v in marks.items() if v not in (None, [])}
                with open(afx_path, "wb") as fh:
                    fh.write(afx)
            if w.get("retime"):
                row["afx_retime"] = w["retime"]
            row.update(frames=w["frames"], keys=w["keys"], bytes=os.path.getsize(w["af"]), af=w["af"],
                       foot_lowest_m=chk["foot_lowest_m"], events=len(events))
            if not a.no_verify:
                rb = af_writer.read_back(a.calumi, w["af"], rig_path or w["rig"])     # the game's full rig
                missing = [n for n in rb["bones"] if n not in out_rig.index]
                row["readback_bones"] = len(rb["bones"])
                if missing:
                    row["readback_unknown_bones"] = missing[:10]
                else:
                    row["readback_max_rotation_err"], row["readback_max_translation_err_m"] = compare(
                        rb, {"frames": res["frames"], "t": out_t, "q": out_q}, out_rig.index)
        except Exception as e:                               # noqa: BLE001 - reported per clip
            row["error"] = f"{type(e).__name__}: {e}"
        report.append(row)
        print({k: v for k, v in row.items() if k not in ("clip", "af")})
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    if a.motion_data:
        with open(os.path.join(out, "motion_data.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(auto_report, project=a.motion_project, clips_with_motion=len(auto_motion),
                           applied=sorted(r["name"] for r in report if r.get("motion_data") == "auto")), fh, indent=1)
    if a.osf:
        done_rows = [r for r in report if "af" in r]
        # clipLibrary (OSF 1.4+) plus one single-stage scene per clip: released OSF builds hide clipLibrary-only packs
        # unless "Show author details" is on (fixed after 1.5.0, per its CHANGELOG); scenes show in every build
        pack = {"schema": 1, "pack": a.osf, "clipRoot": f"OSF/Animations/{pack_id}", "folder": "Skyrim",
                "clipLibrary": [{"file": os.path.basename(r["af"]), "name": r["name"].replace("_", " ")}
                                for r in done_rows],
                "scenes": [{"id": f"{pack_id.lower()}/{r['name'].lower()}", "name": f"Skyrim: {r['name']}",
                            "tags": ["skyrim"], "hideApparel": False,     # OSF strips actors by default
                            "stages": [{"name": r["name"], "loops": 0,
                                        "clips": [{"file": os.path.basename(r["af"]),
                                                   "sec": round(max(r["frames"] - 1, 1) / 30.0, 3)}]}]}
                           for r in done_rows]}
        pj = os.path.join(out, "OSF", f"{pack_id.lower()}.osf.json")
        with open(pj, "w", encoding="utf-8") as fh:
            json.dump(pack, fh, indent=1)
        print(f"OSF pack: {pj} ({len(done_rows)} clips); copy {os.path.join(out, 'OSF')} into Starfield's Data")
    done = sum("error" not in r and "skipped" not in r for r in report)
    print(f"{done} clips written, {sum('skipped' in r for r in report)} skipped (not animations), "
          f"{sum('error' in r for r in report)} failed; {os.path.join(out, 'report.json')}")
    return 0 if all("error" not in r for r in report) else 1


if __name__ == "__main__":
    sys.exit(main())
