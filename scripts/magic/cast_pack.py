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

    python -I scripts\\magic\\cast_pack.py --calumi "<CALUMI.Animation.dll>" --skyrim-data "$sky" ^
        --starfield-data "$sf\\Data" --out <mod folder>
    (--clips DIR: use clips hkx_to_af already wrote there; --graph FILE: MeleeActions.agx instead of the BA2's)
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


def build_graph(raw: bytes, hands=("Right",), blend_in=0.15, blend_out=0.3):
    """(graph bytes, report): the hands' casting states in MeleeActions.agx's top machine (see the module doc)."""
    root = agx_edit.load(raw)
    g = agx_edit.machine(root)
    nodes = g.findall("node")
    tpl, idle = agx_edit.state(g, TEMPLATE), agx_edit.state(g, IDLE)
    enter = next((l for l in agx_edit._links_into(nodes[tpl])
                  if int(l.findtext("node")) - 1 == tpl and agx_edit._rows(l).get("Event")), None)
    leave = next((l for l in agx_edit._links_into(nodes[idle])
                  if int(l.findtext("node")) - 1 == tpl and not agx_edit._rows(l).get("Event")), None)
    if enter is None or leave is None:
        raise agx_edit.AgxEditError(f"{TEMPLATE}: no any-state start link or no event-less link into {IDLE}")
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


def fragment_files(hands=("Right",), extra_dirs=()):
    """{relative path: bytes}: the SAM fragment (clip list, tags, events). extra_dirs: more folders holding copies of
    the hands' clips under the same tags (Meshes-relative, e.g. the spell weapon's: scripts/magic/spell_weapon_pack.py);
    the Creation Kit's animation index does not list our tags, so a copy is found only when the fragment lists it."""
    base = "Meshes\\" + "\\".join(CLIP_DIR[1:])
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


def convert(a, hands, clip_out):
    """Runs hkx_to_af on the hands' Skyrim clips (beside casttarget.af, CastTarget's descriptor as template)."""
    cmd = [sys.executable, "-I", os.path.join(REPO, "scripts", "armor", "hkx_to_af.py"), "--calumi", a.calumi,
           "--skyrim-data", a.skyrim_data, "--starfield-data", a.starfield_data, "--out", clip_out, "--no-root-motion",
           "--upright-body"]
    for hand in hands:
        for st in STATES:
            cmd += ["--replace", f"{SKY_ANIMS}\\{HANDS[hand]['clips'][st]}.hkx::{VANILLA_AFX}::{tag(hand, st)}"]
    subprocess.run(cmd, check=True)


def vanilla_graph(starfield_data: str) -> bytes:
    from fo4sf.ba2 import Ba2
    b = Ba2(os.path.join(starfield_data, "Starfield - Animations.ba2"))
    return b.read("/".join(GRAPH_REL))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="the mod folder to write (meshes\\...)")
    ap.add_argument("--calumi")
    ap.add_argument("--skyrim-data")
    ap.add_argument("--starfield-data")
    ap.add_argument("--clips", help="hkx_to_af's output folder from an earlier run (skips the conversion)")
    ap.add_argument("--graph", help="MeleeActions.agx to start from (default: the BA2's)")
    ap.add_argument("--hand", action="append", choices=sorted(HANDS), help="default: Right")
    a = ap.parse_args(argv)
    hands = tuple(a.hand or ["Right"])
    clips = a.clips
    if not clips:
        if not (a.calumi and a.skyrim_data and a.starfield_data):
            ap.error("--calumi, --skyrim-data and --starfield-data are needed to convert the clips (or --clips)")
        clips = os.path.join(a.out + "_clips")
        convert(a, hands, clips)
    with open(os.path.join(clips, "report.json"), encoding="utf-8") as fh:
        frames = {}
        for r in json.load(fh):
            if r.get("frames") and r.get("replaces"):
                frames[os.path.splitext(os.path.basename(r["replaces"]))[0]] = int(r["frames"])
    src_dir, dst_dir = os.path.join(clips, *CLIP_DIR), os.path.join(a.out, *CLIP_DIR)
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
    if a.graph:
        with open(a.graph, "rb") as fh:
            raw = fh.read()
    elif a.starfield_data:
        raw = vanilla_graph(a.starfield_data)
    else:
        ap.error("--graph or --starfield-data is needed for MeleeActions.agx")
    data, report["graph"] = build_graph(raw, hands)
    gpath = os.path.join(a.out, *GRAPH_REL)
    os.makedirs(os.path.dirname(gpath), exist_ok=True)
    with open(gpath, "wb") as fh:
        fh.write(data)
    for rel, blob in fragment_files(hands).items():
        p = os.path.join(a.out, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(blob)
    with open(os.path.join(a.out, "cast_pack.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
