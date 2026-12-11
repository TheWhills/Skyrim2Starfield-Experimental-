"""A first-person left-hand attack built from one of Starfield's own right-hand swings, mirrored (owner 2026-12-11: "we
may just have to look at starfields normal melee swing and build one for the left hand"; chose the sword's
MeleeAttack_A, the diagonal chop, which kept 12 cm clear of the right weapon in the preview).

The vanilla clip is read through CALUMI against the game's 1st-person skeleton.rig, mirrored left for right
(fp_preview.mirror_pose), the right arm and weapon held at another clip's first frame (our dual Idle, so the right
hand keeps its grip), and written against the same rig as our other clips (the animated-bone prefix; the bones vanilla
never animates left out, as hkx_to_af does). The descriptor is the vanilla one renamed to the target slot, its hit
reaction set to the target's.

    python -I scripts\\armor\\fp_mirror_attack.py --calumi "<CALUMI.Animation.dll>" --starfield-data "<Starfield>\\Data" ^
        --source meshes/actors/human/_1stperson/animations/melee/onehanded/sword/meleeattack_a ^
        --hold-right "<dual>\\Idle.af" --tag MeleeAttack_B --hit-reaction 2 --out "<out dir>"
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


def archive_file(data_dir, rel):
    rel = rel.replace("\\", "/").lower()
    for arc in hkx_to_af._archives(data_dir, ("starfield - animations",)):
        for i, n in enumerate(arc.names):
            if n.replace("\\", "/").lower() == rel:
                return arc.read(i)
    sys.exit(f"{rel} is not in the Starfield animation archives")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--calumi", required=True)
    ap.add_argument("--starfield-data", required=True)
    ap.add_argument("--source", required=True, help="vanilla clip path in the archives, without .af / .afx")
    ap.add_argument("--hold-right", required=True, help="a built .af whose first frame the right arm and weapon hold")
    ap.add_argument("--tag", required=True, help="the slot this clip plays in, e.g. MeleeAttack_B")
    ap.add_argument("--hit-reaction", type=int, help="HitReactionTransferVariable for the descriptor")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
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
        src_af = os.path.join(tmp, "source.af")
        with open(src_af, "wb") as fh:
            fh.write(archive_file(a.starfield_data, a.source + ".af"))
        lt, lq = P.pose_from_readback(af_writer.read_back(a.calumi, src_af, rig_path), rig)
        ht, hq = P.pose_from_readback(af_writer.read_back(a.calumi, a.hold_right, rig_path), rig)
        mt, mq = P.mirror_pose(rig, lt, lq)
        mt, mq = P.hold_side(rig, mt, mq, ht, hq, "R")
        omit = tuple(b for b in skeletonmap.NOT_ANIMATED if b not in skeletonmap.WEAPON_FOLLOWERS)
        w = af_writer.write(a.calumi, a.out, a.tag, rig.names[:n_anim], rig.parents[:n_anim], rig.t[:n_anim],
                            rig.q[:n_anim], mt[:, :n_anim], mq[:, :n_anim], tag=a.tag, rig_path=save_rig, omit=omit)
        afx = af_writer.set_tag(archive_file(a.starfield_data, a.source + ".afx"), a.tag, a.tag + ".af")
        if a.hit_reaction is not None:
            afx = hit_reaction(afx, a.hit_reaction)
        with open(os.path.splitext(w["af"])[0] + ".afx", "wb") as fh:
            fh.write(afx)
        rb = af_writer.read_back(a.calumi, w["af"], rig_path)
        bt, bq = P.pose_from_readback(rb, rig)
        keep = [i for i, n in enumerate(rig.names[:n_anim]) if n not in omit]
        wt0, _ = rig.fk(mt, mq)
        wt1, _ = rig.fk(bt, bq)
        err = float(np.abs(wt0[:, keep] - wt1[:, keep]).max())
        print(f"{w['af']}: {w['frames']} frames, {w['keys']} keys; read back, bones placed within {err * 1000:.1f} mm")
        if err > 0.005:
            sys.exit("the written clip does not read back as built")
    return 0


if __name__ == "__main__":
    sys.exit(main())
