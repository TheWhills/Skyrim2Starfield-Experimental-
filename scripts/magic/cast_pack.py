"""Hand-casting moves for the player (docs/magic/README.md "Casting moves"; decision 2026-12-09): Skyrim's per-hand
casting clips as new states in Starfield's MeleeActions.agx, on new tags and events declared through a SAM fragment.

Per hand (right first; LEFT is the same table with mlh_ clips and SpellFireLeftHand):
  Charge     S2S_CastRightCharge  -> mrh_precharge (plays once) -> at its end ChargeLoop
  ChargeLoop                       mrh_chargeloop (loops while the spell charges)
  Ready      S2S_CastRightReady   -> mrh_readyloop (loops until let go)
  Release    S2S_CastRightRelease -> mrh_release; SpellFireRightHand at frame 5 (Skyrim's MRh_SpellFire_Event at
                                     0.167 s is a graph trigger, not in the clip); at its end Idle
  Idle       S2S_CastRightStop    -> mrh_idle, the magic-ready stance (loops): after a release, or a cast let go before
                                     it was ready / interrupted
Skyrim's magicbehavior.hkx does the same (read 2026-12-10): the release clip's MRh_Equipped_Event (at its end) goes to
MRh_Ready_State (mrh_idle), and CastStop (NotCasting) to the magic-ready state; the character stays in that stance
until the spells are put away. Here the stance is left by the graph's own any-state links (Unequip when sheathing,
Equip, BlockStart, CastTargetStart, the throws, IdleStop, ActionInterrupt) or the next Charge. It is a copy of
CastTarget without its "Should Pivot to Camera", "Is Attack Not Ready" and "Block POV Switch" flags (the stance must
not turn the body to the camera or hold off attacks) and without the hand's casting variable.
S2SCombat sends the events from the hand's key and caster state (the plugin's [Casting] section).

Each state is a copy of the vanilla CastTarget (Starfield's upper-body power cast: same layer, flags) with its enter
event BeginCastLeft removed (it would start the left hand's caster), its sync system cleared (CastTarget and CastSelf
share SyncCastPower; our states are not phase-locked to them) and CastEnd kept on Release only. The clips are written
by scripts/armor/hkx_to_af.py beside the vanilla casttarget.af (melee\\unarmed\\player) with CastTarget's descriptor
as the template; their descriptors here lose CastTarget's left-hand fire and variables and get the hand's own.

New tags (anim_actions.xtbl), events (anim_events.xtbl) and the clip list (animations.txt) go in one SAM fragment,
Meshes\\AnimTextData\\Fragments\\S2SMagic (verified 2026-12-09: SAM-declared events are taken by the graph; undeclared
ones are refused and make their transitions fire unprompted).

Skyrim's casting stance is a whole-body pose (the body turned ~60 degrees, lowered and leaning over bent knees); on
Starfield's upper-body layer over straight legs it showed as a deep hunch (research log 2026-12-09). The clips are
converted with hkx_to_af --upright-body: the torso, neck and head upright at rest (the head facing forward), the arms
keeping their world rotation turned back by the chest's side-on twist, so the hand is cocked by the head and thrown
forward on the release where Skyrim's is (retarget.upright_body).

First person (2026-12-10, research log "First person: the 1st-person graph"): the player's 1st-person arms run a
graph of their own, Human_1stPersonRoot.agx -> 1stPerson_Melee.agx -> 1stPerson_MeleeActions.agx (the generated table's
"Weapon 1st" rows: AnimUnarmed -> _1stperson\\animations\\melee\\unarmed, melee\\common, common), and in first person
the plugin's events reach that graph only (game 14: S2S_CastRightCharge "not taken"). --first-person adds the same five
states to 1stPerson_MeleeActions.agx (its CastTarget as the template, its idle state "None") and Skyrim's own
1st-person clips (_1stperson\\mrh_*), converted with hkx_to_af --first-person (the 1st-person skeletons, the wrists
placed against the camera bone as Skyrim has them), beside the vanilla 1st-person casttarget (common).

    python -I scripts\\magic\\cast_pack.py --calumi "<CALUMI.Animation.dll>" --skyrim-data "$sky" ^
        --starfield-data "$sf\\Data" --out <mod folder> [--first-person]
    (--clips DIR / --fp-clips DIR: use clips hkx_to_af already wrote there; --graph FILE / --fp-graph FILE:
     MeleeActions.agx / 1stPerson_MeleeActions.agx instead of the BA2's)
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))

from fo4sf import af_writer, agx_edit  # noqa: E402

FRAGMENT = "S2SMagic"
CLIP_DIR = ("meshes", "actors", "human", "animations", "melee", "unarmed", "player")
GRAPH_REL = ("meshes", "animtextdata", "tables", "graphs", "meleeactions.agx")
VANILLA_AFX = "meshes\\actors\\human\\animations\\melee\\unarmed\\player\\casttarget.afx"
SKY_ANIMS = "meshes\\actors\\character\\animations"
TEMPLATE, IDLE = "CastTarget", "IdleTimer"
RELEASE_FIRE_FRAME = 5                       # 0.167 s at 30 fps (Skyrim's MRh/MLh_SpellFire_Event)
# Variables CastTarget's descriptor sets for the left hand; ours set the casting hand's own.
TEMPLATE_VARIABLES = ("bLeftHandCasting", "bWeaponLeftToLAnimObject")
TEMPLATE_EVENTS = ("SpellFireLeftHand", "SpellFireRightHand")
# CastTarget's flags the resting stance drops (they belong to a cast under way)
IDLE_DROPPED_FLAGS = ("Should Pivot to Camera", "Is Attack Not Ready", "Block POV Switch")

# First person: the graph, the clips' folder (the 1st-person unarmed row's first), CastTarget's 1st-person descriptor
FP_CLIP_DIR = ("meshes", "actors", "human", "_1stperson", "animations", "melee", "unarmed")
FP_GRAPH_REL = ("meshes", "animtextdata", "tables", "graphs", "1stperson_meleeactions.agx")
FP_VANILLA_AFX = "meshes\\actors\\human\\_1stperson\\animations\\common\\casttarget.afx"
FP_SKY_ANIMS = "meshes\\actors\\character\\_1stperson\\animations"
FP_IDLE = "None"                      # 1stPerson_MeleeActions' idle state (an empty Animation; CastTarget ends there)

# Per view: (clips' folder, graph, template descriptor, Skyrim clips' folder, idle state, hkx_to_af options)
VIEWS = {
    "third": (CLIP_DIR, GRAPH_REL, VANILLA_AFX, SKY_ANIMS, IDLE, ("--upright-body",)),
    "first": (FP_CLIP_DIR, FP_GRAPH_REL, FP_VANILLA_AFX, FP_SKY_ANIMS, FP_IDLE, ("--first-person",)),
}

HANDS = {
    "Right": {"prefix": "MRh", "fire": "SpellFireRightHand", "casting": "bRightHandCasting",
              "clips": {"Charge": "mrh_precharge", "ChargeLoop": "mrh_chargeloop", "Ready": "mrh_readyloop",
                        "Release": "mrh_release", "Idle": "mrh_idle"}},
    "Left": {"prefix": "MLh", "fire": "SpellFireLeftHand", "casting": "bLeftHandCasting",
             "clips": {"Charge": "mlh_precharge", "ChargeLoop": "mlh_chargeloop", "Ready": "mlh_readyloop",
                       "Release": "mlh_release", "Idle": "mlh_idle"}},
}
STATES = ("Charge", "ChargeLoop", "Ready", "Release", "Idle")
CLIP_NAMES = {"Charge": "PreCharge", "ChargeLoop": "ChargeLoop", "Ready": "ReadyLoop", "Release": "Release",
              "Idle": "Idle"}


def tag(hand: str, state: str) -> str:
    """The clip tag (and file name) of a hand's state: S2S_MRh_PreCharge, ..."""
    return f"S2S_{HANDS[hand]['prefix']}_{CLIP_NAMES[state]}"


def event(hand: str, what: str) -> str:
    """The graph event S2SCombat sends: S2S_CastRightCharge / Ready / Release / Stop."""
    return f"S2S_Cast{hand}{what}"


def hand_events(hand: str):
    return [event(hand, w) for w in ("Charge", "Ready", "Release", "Stop")]


def hand_descriptor(afx: bytes, hand: str, last_frame: int, release: bool, casting: bool = True) -> bytes:
    """CastTarget's descriptor fitted to one of our clips: its fire events and left-hand variables out; the hand's
    casting variable over the whole clip (not on the resting stance: casting=False); on the release clip the hand's
    SpellFire at RELEASE_FIRE_FRAME."""
    root = ET.fromstring(afx.decode("utf-8-sig"))
    evs = root.find("events")
    if evs is not None:
        for e in list(evs):
            if e.findtext("name") in TEMPLATE_EVENTS:
                evs.remove(e)
        if not list(evs):
            root.remove(evs)
    out = af_writer._afx_out(root, afx)
    out, _dropped = af_writer.drop_variables(out, TEMPLATE_VARIABLES)
    if casting:
        out = af_writer.set_variable_window(out, HANDS[hand]["casting"], 0, last_frame)
    else:
        out = re.sub(rb"[ \t]*<variables>\s*</variables>\r?\n", b"", out)    # none left: no empty block
    if release:
        out = af_writer.add_event(out, min(RELEASE_FIRE_FRAME, last_frame), HANDS[hand]["fire"])
    return out


def build_graph(raw: bytes, hands=("Right",), blend_in=0.15, blend_out=0.3, idle_state=IDLE):
    """(graph bytes, report): the hands' casting states in MeleeActions.agx's top machine (see the module doc);
    idle_state FP_IDLE for 1stPerson_MeleeActions.agx."""
    root = agx_edit.load(raw)
    g = agx_edit.machine(root)
    nodes = g.findall("node")
    tpl, idle = agx_edit.state(g, TEMPLATE), agx_edit.state(g, idle_state)
    enter = next((l for l in agx_edit._links_into(nodes[tpl])
                  if int(l.findtext("node")) - 1 == tpl and agx_edit._rows(l).get("Event")), None)
    leave = next((l for l in agx_edit._links_into(nodes[idle])
                  if int(l.findtext("node")) - 1 == tpl and not agx_edit._rows(l).get("Event")), None)
    if enter is None or leave is None:
        raise agx_edit.AgxEditError(f"{TEMPLATE}: no any-state start link or no event-less link into {idle_state}")
    existing = {e for _s, _d, e, _c in agx_edit.transitions(g)}
    report = {"hands": {}}
    for hand in hands:
        for ev in hand_events(hand):
            if ev in existing:
                raise agx_edit.AgxEditError(f"{ev} is already used in this graph")
        made = {}
        for st in STATES:
            i = agx_edit.clone_state(g.findall("node")[tpl], g, root)
            n = g.findall("node")[i]
            agx_edit.set_tag(n, tag(hand, st))
            agx_edit.set_row(n, "Sync System", "")
            agx_edit.remove_state_events(n, ["BeginCastLeft"] + ([] if st == "Release" else ["CastEnd"]))
            if st == "Idle":
                for f in IDLE_DROPPED_FLAGS:
                    agx_edit.remove_flag(n, f)
            made[st] = i
        for st, what in (("Charge", "Charge"), ("Ready", "Ready"), ("Release", "Release")):
            i = made[st]
            agx_edit.add_transition(root, g, i, i, event(hand, what), blend_in, template=enter)
        agx_edit.add_transition(root, g, made["Charge"], made["ChargeLoop"], "", 0.2, template=leave)
        agx_edit.add_transition(root, g, made["Release"], made["Idle"], "", blend_out, template=leave)
        agx_edit.add_transition(root, g, made["Idle"], made["Idle"], event(hand, "Stop"), blend_out, template=enter)
        report["hands"][hand] = {"states": {st: {"index": i, "tag": tag(hand, st)} for st, i in made.items()},
                                 "events": hand_events(hand)}
    return agx_edit.dump(root, raw), report


def fragment_files(hands=("Right",), extra_dirs=(), first_person=False):
    """{relative path: bytes}: the SAM fragment (clip list, tags, events). extra_dirs: more folders holding copies of
    the hands' clips under the same tags (Meshes-relative, e.g. the spell weapon's: scripts/magic/spell_weapon_pack.py);
    the Creation Kit's animation index does not list our tags, so a copy is found only when the fragment lists it.
    first_person: the 1st-person clips' folder (FP_CLIP_DIR) too. Tags and events are the same in both views."""
    base = "Meshes\\" + "\\".join(CLIP_DIR[1:])
    if first_person:
        extra_dirs = ("\\".join(FP_CLIP_DIR[1:]),) + tuple(extra_dirs)
    clips, tags, events = "", "", ""
    for hand in hands:
        for st in STATES:
            for folder in (base,) + tuple("Meshes\\" + d for d in extra_dirs):
                clips += "".join(f"{folder}\\{tag(hand, st)}.{ext}\r\n" for ext in ("af", "afx"))
            tags += f"\t<entry><name>{tag(hand, st)}</name></entry>\r\n"
        for ev in hand_events(hand):
            # the vanilla row format of CastTargetStart (Starfield - Animations.ba2 anim_events.xtbl)
            events += f"\t<entry><name0>{ev}</name0><name1>Graph Event</name1><name2>True</name2></entry>\r\n"
    wrap = lambda rows: f"<root>\r\n<table>\r\n{rows}</table>\r\n</root>\r\n".encode("ascii")  # noqa: E731
    root = f"meshes/animtextdata/fragments/{FRAGMENT}/"
    return {root + "animations.txt": clips.encode("ascii"), root + "tables/anim_actions.xtbl": wrap(tags),
            root + "tables/anim_events.xtbl": wrap(events)}


def convert(a, hands, clip_out, view="third"):
    """Runs hkx_to_af on the hands' Skyrim clips (beside casttarget.af, CastTarget's descriptor as template)."""
    _dir, _graph, template, sky, _idle, options = VIEWS[view]
    cmd = [sys.executable, "-I", os.path.join(REPO, "scripts", "armor", "hkx_to_af.py"), "--calumi", a.calumi,
           "--skyrim-data", a.skyrim_data, "--starfield-data", a.starfield_data, "--out", clip_out, "--no-root-motion",
           *options]
    for hand in hands:
        for st in STATES:
            cmd += ["--replace", f"{sky}\\{HANDS[hand]['clips'][st]}.hkx::{template}::{tag(hand, st)}"]
    subprocess.run(cmd, check=True)


def vanilla_graph(starfield_data: str, rel=GRAPH_REL) -> bytes:
    from fo4sf.ba2 import Ba2
    b = Ba2(os.path.join(starfield_data, "Starfield - Animations.ba2"))
    return b.read("/".join(rel))


def clip_frames(clips: str) -> dict:
    """{file stem: frames} from hkx_to_af's report.json in `clips`."""
    with open(os.path.join(clips, "report.json"), encoding="utf-8") as fh:
        return {os.path.splitext(os.path.basename(r["replaces"]))[0]: int(r["frames"])
                for r in json.load(fh) if r.get("frames") and r.get("replaces")}


def write_view(view, hands, clips, out, raw):
    """Copies one view's converted clips (with the hands' descriptors) and writes its graph; returns the report."""
    clip_dir, graph_rel, template, _sky, idle, _opts = VIEWS[view]
    frames = clip_frames(clips)
    # hkx_to_af writes each clip beside its template (1st person: _1stpersonnimations\common)
    src_dir, dst_dir = os.path.join(clips, *template.split("\\")[:-1]), os.path.join(out, *clip_dir)
    os.makedirs(dst_dir, exist_ok=True)
    report = {"clips": {}}
    for hand in hands:
        for st in STATES:
            t = tag(hand, st)
            if t not in frames:
                sys.exit(f"{t}: not in {clips}\\report.json (conversion failed?)")
            shutil.copyfile(os.path.join(src_dir, t + ".af"), os.path.join(dst_dir, t + ".af"))
            with open(os.path.join(src_dir, t + ".afx"), "rb") as fh:
                afx = hand_descriptor(fh.read(), hand, frames[t] - 1, st == "Release", casting=st != "Idle")
            with open(os.path.join(dst_dir, t + ".afx"), "wb") as fh:
                fh.write(afx)
            report["clips"][t] = {"frames": frames[t], "fire_frame": af_writer.event_frame(afx, HANDS[hand]["fire"])}
    data, report["graph"] = build_graph(raw, hands, idle_state=idle)
    gpath = os.path.join(out, *graph_rel)
    os.makedirs(os.path.dirname(gpath), exist_ok=True)
    with open(gpath, "wb") as fh:
        fh.write(data)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="the mod folder to write (meshes\\...)")
    ap.add_argument("--calumi")
    ap.add_argument("--skyrim-data")
    ap.add_argument("--starfield-data")
    ap.add_argument("--clips", help="hkx_to_af's output folder from an earlier run (skips the conversion)")
    ap.add_argument("--graph", help="MeleeActions.agx to start from (default: the BA2's)")
    ap.add_argument("--hand", action="append", choices=sorted(HANDS), help="default: Right")
    ap.add_argument("--first-person", action="store_true",
                    help="the first-person states and clips too (1stPerson_MeleeActions.agx; see the module doc)")
    ap.add_argument("--fp-clips", help="--first-person: hkx_to_af's 1st-person output from an earlier run")
    ap.add_argument("--fp-graph", help="--first-person: 1stPerson_MeleeActions.agx to start from (default: the BA2's)")
    a = ap.parse_args(argv)
    hands = tuple(a.hand or ["Right"])
    views = [("third", a.clips, a.graph)] + ([("first", a.fp_clips, a.fp_graph)] if a.first_person else [])
    report = {}
    for view, clips, graph in views:
        if not clips:
            if not (a.calumi and a.skyrim_data and a.starfield_data):
                ap.error("--calumi, --skyrim-data and --starfield-data are needed to convert the clips "
                         "(or --clips / --fp-clips)")
            clips = a.out + ("_clips" if view == "third" else "_fp_clips")
            convert(a, hands, clips, view)
        if graph:
            with open(graph, "rb") as fh:
                raw = fh.read()
        elif a.starfield_data:
            raw = vanilla_graph(a.starfield_data, VIEWS[view][1])
        else:
            ap.error(f"--{'fp-' if view == 'first' else ''}graph or --starfield-data is needed for the graph")
        report[view] = write_view(view, hands, clips, a.out, raw)
    for rel, blob in fragment_files(hands, first_person=a.first_person).items():
        p = os.path.join(a.out, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(blob)
    report = report["third"] if not a.first_person else report
    with open(os.path.join(a.out, "cast_pack.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
