"""The first-person dual-wield clips built from Starfield's own one-handed / sword clips, the left hand a mirrored copy of
the right (owner 2026-12-11: "we stop using the Skyrim converted one and go back to starfields actual right hand
animation and grip etc with the left copied").

Each slot of the dual folder takes Starfield's clip of the same name (the sword's where it has one, as the game does for
a sword), read through CALUMI against the game's 1st-person skeleton.rig, in one of three ways:
  right: Starfield's clip as it is; the left arm holds the mirrored idle's grip and leaves the view when Starfield's
         own left arm does (fp_preview.leave_frame; owner: "copy how the other arm leaves the frame")
  left:  the clip mirrored left for right; the right arm the same with Starfield's idle (the left hand attacks)
  both:  Starfield's clip, the left arm doing the mirrored copy of the right arm (idles, turns, sprint, power attacks)
and is written against the same rig as our other clips (the animated-bone prefix; the bones vanilla never animates
left out, as hkx_to_af does), with Starfield's own descriptor renamed to the slot.

    python -I scripts\\armor\\fp_mirror_pack.py --calumi "<CALUMI.Animation.dll>" --starfield-data "<Starfield>\\Data" ^
        --out "<staging>\\meshes\\actors\\human\\_1stperson\\animations\\melee\\s2s_stances\\dual"
"""
import argparse
import os
import re
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
sys.path.insert(0, HERE)
from fo4sf import af_writer, skeletonmap  # noqa: E402
from fo4sf import retarget as R  # noqa: E402
import fp_preview as P  # noqa: E402
import hkx_to_af  # noqa: E402

SYMMETRY_TOL_M = 0.003
BASE = "meshes/actors/human/_1stperson/animations/melee/onehanded/"
# slot -> (Starfield clip, way, HitReactionTransferVariable or None to keep). The sword's clip where it has one.
# The left attack is the sword's diagonal chop mirrored (owner chose it from the preview: 12 cm clear of the right
# weapon, game 32). "both" where the two arms stay apart in the preview (Starfield's own left hand comes to the middle
# in the draw and two power attacks, so mirrored there the fists or blades met: those are "right").
SLOTS = {
    "Equip": ("sword/equip", "right", None),            # both: the fists met (2 cm)
    "Idle": ("idle", "both", None),
    **{f"Idle_Flavor0{k}": (f"idle_flavor0{k}", "both", None) for k in range(1, 8)},
    "Relaxed_Idle": ("relaxed_idle", "both", None),
    "MeleeBlock_Idle": ("meleeblock_idle", "both", None),
    "Sprint": ("sprint", "both", None),
    "TurnLeft": ("turnleft", "both", None),
    "TurnRight": ("turnright", "both", None),
    "MeleeAttack_A": ("sword/meleeattack_a", "right", None),
    "MeleeAttack_B": ("sword/meleeattack_a", "left", 2),
    "MeleeAttack_C": ("sword/meleeattack_c", "right", None),
    "MeleeAttackSprint": ("meleeattacksprint", "right", None),
    "MeleeAttackPower": ("meleeattackpower", "right", None),   # both: the blades met (0 cm)
    "MeleeAttackPower_A": ("sword/meleeattackpower_a", "both", None),
    "MeleeAttackPower_B": ("meleeattackpower_b", "right", None),   # both: the fists met (1 cm)
}


def asymmetry(rig):
    """Largest distance (m) between a bone's rest position and its mirror bone's, reflected across x = 0."""
    rt, _rq = rig.rest_world()
    idx = {n.lower(): i for i, n in enumerate(rig.names)}
    worst = 0.0
    for i, n in enumerate(rig.names):
        j = idx.get(P.mirror_name(n).lower())
        if j is not None:
            worst = max(worst, float(np.linalg.norm(rt[i] - rt[j] * [-1, 1, 1])))
    return worst


def hit_reaction(afx: bytes, value: int) -> bytes:
    return re.sub(rb"HitReactionTransferVariable=\d+", b"HitReactionTransferVariable=%d" % value, afx)


def attack_timing(rig, lt, lq, side):
    """The attacking hand's strike frame and the frame it comes back into the view, for leave_frame."""
    strike = P.strike_frame(rig, lt, lq, side)
    return {"strike": strike, "back": None if strike is None else P.back_frame(rig, lt, lq, side, strike)}


def compose(rig, lt, lq, way, idle, idle_mirrored):
    """The slot's pose from Starfield's clip (lt, lq) per `way` (see the module text). idle / idle_mirrored: (t, q) of
    Starfield's idle and of its mirror, whose first frame the still hand holds."""
    if way == "right":
        return P.leave_frame(rig, lt, lq, *idle_mirrored, side="L", **attack_timing(rig, lt, lq, "R"))
    if way == "left":
        mt, mq = P.mirror_pose(rig, lt, lq)
        return P.leave_frame(rig, mt, mq, *idle, side="R", **attack_timing(rig, mt, mq, "L"))
    if way == "both":
        mt, mq = P.mirror_pose(rig, lt, lq)
        return P.take_side(rig, lt, lq, mt, mq, side="L")
    raise ValueError(f"unknown way {way}")


class Archive:
    def __init__(self, data_dir):
        self.index = {}
        for arc in hkx_to_af._archives(data_dir, ("starfield - animations",)):
            for i, n in enumerate(arc.names):
                self.index[n.replace("\\", "/").lower()] = (arc, i)

    def read(self, rel):
        hit = self.index.get(rel.replace("\\", "/").lower())
        if hit is None:
            sys.exit(f"{rel} is not in the Starfield animation archives")
        return hit[0].read(hit[1])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--calumi", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--out", required=True, help="the dual folder to write the clips into")
    ap.add_argument("--slot", action="append", help="only these slots (default: all)")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    arc = Archive(a.starfield_data)
    with tempfile.TemporaryDirectory() as tmp:
        _n, rig_data = hkx_to_af.starfield_find(a.starfield_data, hkx_to_af.SF_RIG_FP_RX, ("starfield - animations",))
        rig_path = os.path.join(tmp, "skeleton.rig")
        with open(rig_path, "wb") as fh:
            fh.write(rig_data)
        g = af_writer.load_rig(a.calumi, rig_path)
        rig = R.Rig(g["names"], g["parents"], g["t"], g["q"])
        worst = asymmetry(rig)
        print(f"rig: {len(rig.names)} bones, sides mirror within {worst * 1000:.1f} mm")
        if worst > SYMMETRY_TOL_M:
            sys.exit("the rig's sides do not mirror at rest: a mirrored clip would bend the arms")
        n_anim = sum(1 for t in g["types"] if t == "Default")
        save_rig = af_writer.rig_prefix(a.calumi, rig_path, n_anim, os.path.join(tmp, "_animated_bones.rig"))
        omit = tuple(b for b in skeletonmap.NOT_ANIMATED if b not in skeletonmap.WEAPON_FOLLOWERS)
        keep = [i for i, n in enumerate(rig.names[:n_anim]) if n not in omit]

        def load(rel):
            path = os.path.join(tmp, re.sub(r"[^a-z0-9_]+", "_", rel) + ".af")
            with open(path, "wb") as fh:
                fh.write(arc.read(BASE + rel + ".af"))
            return P.pose_from_readback(af_writer.read_back(a.calumi, path, rig_path), rig)

        idle = load("idle")
        idle_mirrored = P.mirror_pose(rig, *idle)
        failed = 0
        for slot, (src, way, react) in SLOTS.items():
            if a.slot and slot not in a.slot:
                continue
            try:
                lt, lq = load(src)
                ct, cq = compose(rig, lt, lq, way, idle, idle_mirrored)
                w = af_writer.write(a.calumi, a.out, slot, rig.names[:n_anim], rig.parents[:n_anim], rig.t[:n_anim],
                                    rig.q[:n_anim], ct[:, :n_anim], cq[:, :n_anim], tag=slot, rig_path=save_rig,
                                    omit=omit)
                afx = af_writer.set_tag(arc.read(BASE + src + ".afx"), slot, slot + ".af")
                if react is not None:
                    afx = hit_reaction(afx, react)
                with open(os.path.join(a.out, slot + ".afx"), "wb") as fh:
                    fh.write(afx)
                ev = os.path.join(a.out, slot + ".events.json")
                if os.path.isfile(ev):
                    os.remove(ev)                       # not part of the installed set
                bt, bq = P.pose_from_readback(af_writer.read_back(a.calumi, w["af"], rig_path), rig)
                err = float(np.abs(rig.fk(ct, cq)[0][:, keep] - rig.fk(bt, bq)[0][:, keep]).max())
                print(f"{slot:20s} <- {src:26s} {way:5s} {w['frames']:4d} frames, read back within {err * 1000:.1f} mm")
                if err > 0.005:
                    raise RuntimeError("the written clip does not read back as built")
            except Exception as e:  # noqa: BLE001 - reported per slot
                failed += 1
                print(f"{slot}: {type(e).__name__}: {e}")
    print(f"{len(a.slot or SLOTS) - failed} written, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
