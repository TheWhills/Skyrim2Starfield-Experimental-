"""Skyrim head gear (helmets, hoods, circlets) worn on Starfield's head the way its hats are.

2026-11-08 (owner, the iron helmet through the outfit fit): the body fit's neck steps took the helmet for a collar and
its untextured eye-shadow shape showed as a band over the eyes; "helmets are a separate step, worn the way Starfield's
hats are". 2026-12-04 (owner: "try our hand at helmets"): this is that step. A helmet is converted like the vanilla
Skyrim hairs and the KS wigs' head-bone copies (fo4sf.skyrimhair), whose way onto the head is verified in game:

  1. placed by the measured Skyrim-head -> Starfield-head fit of the wearer's sex (per-axis scale and shift relative to
     the head bones, hair_pack.measure_fit), its skin weights moved to the Starfield bones they map to (C_Head, ...);
  2. pushed out of Starfield's head by `gap` where the two skulls' shapes differ (skyrimhair.push_out: one smooth
     field, so the shell bends as a whole instead of denting where single vertices were inside);
  3. written with its <model>_facebones.nif twin (the file actors with face bones draw), as the wigs;
  4. worn on Starfield's hat slot, hiding the hair the Skyrim item hid (its slots 31 / 41).

This module holds the pure steps (which items are head gear, the biped bits, the fit and its clearance report);
scripts/armor/helmet_pack.py reads the games' files and writes the plugin.
"""
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

from . import skyrimhair

HEAD_SLOTS = {30, 31, 41, 42, 43}    # Skyrim biped slots: 30 head, 31 hair, 41 long hair, 42 circlet, 43 ears
BODY_SLOT = 32
HIDE_HAIR_SLOTS = {31, 41}           # a Skyrim item on these hides the hair under it

# Starfield biped bits of a head item (xEdit wbDefinitionsSF1: 0 Hide Hair, 1 Morph Hair, 4 Hat). The vanilla Akila
# hat's addon carries 0x12 = Morph Hair + Hat (read 2026-11-02 from the owner's Starfield.esm); the KS wigs on Hide Hair
# + Hat hid the actor's own hair (2026-11-02).
HIDE_HAIR_BIT, MORPH_HAIR_BIT, HAT_BIT = 0, 1, 4

GAP = 0.003          # m: the least clearance push_out leaves between the helmet and Starfield's head
REACH = 0.03         # m: helmet points further than this from the head are not judged (skyrimhair.judged)


def is_head_gear(slots: Iterable[int]) -> bool:
    """A Skyrim item worn on the head only: on a head slot and not on the body slot (a robe with a hood is body gear,
    fitted with the outfit)."""
    s = set(slots or ())
    return bool(s & HEAD_SLOTS) and BODY_SLOT not in s


def hair_mode(slots: Iterable[int]) -> str:
    """What the actor's own hair does under the item: "hide" (Skyrim hid it: slot 31 hair / 41 long hair: full
    helmets, hoods), "morph" (on the head slot 30 but not the hair's: an open helmet; Starfield's hat hair, squashed
    under it, as its own hats do) or "keep" (circlets, ears: the hair shows whole)."""
    s = set(slots or ())
    if s & HIDE_HAIR_SLOTS:
        return "hide"
    if 30 in s:
        return "morph"
    return "keep"


def head_bits(slots: Iterable[int]) -> int:
    """The Starfield BO64 slot bits of a converted head item: Hat, plus Hide Hair or Morph Hair by hair_mode."""
    mode = hair_mode(slots)
    bits = 1 << HAT_BIT
    if mode == "hide":
        bits |= 1 << HIDE_HAIR_BIT
    elif mode == "morph":
        bits |= 1 << MORPH_HAIR_BIT
    return bits


def clearance(points: np.ndarray, head_pts: np.ndarray, head_nrm: np.ndarray, reach: float = REACH) -> Dict:
    """How the points sit over the head surface (points and the head in the same space, metres): the judged points
    (within `reach`, above the neck cut: skyrimhair.judged), how many are inside the head, the deepest one, and the
    1st / 5th / 50th percentile of the signed distance in mm."""
    pts = np.asarray(points, float).reshape(-1, 3)
    if not len(pts):
        return {"judged": 0}
    depth, dist, _idx = skyrimhair.nearest_surface(pts, head_pts, head_nrm)
    ok = skyrimhair.judged(pts, head_pts, dist, reach)
    d = depth[ok]
    if not len(d):
        return {"judged": 0}
    pct = np.percentile(d, [1, 5, 50])
    return {"judged": int(ok.sum()), "inside": int((d < 0).sum()),
            "deepest_mm": round(1000 * float(min(0.0, d.min())), 1),
            "p1_mm": round(1000 * float(pct[0]), 1), "p5_mm": round(1000 * float(pct[1]), 1),
            "median_mm": round(1000 * float(pct[2]), 1)}


def _points(hair: skyrimhair.Hair) -> np.ndarray:
    pts = [np.asarray(sh.positions, float).reshape(-1, 3) for sh in hair.shapes]
    return np.concatenate(pts) if pts else np.zeros((0, 3))


def fit(hair: skyrimhair.Hair, head_pts: np.ndarray, head_nrm: np.ndarray, gap: float = GAP,
        blend: float = skyrimhair.PUSH_BLEND) -> Tuple[skyrimhair.Hair, Dict]:
    """The placed helmet pushed out of Starfield's head to `gap` (skyrimhair.push_out), with the clearance before and
    after. head_pts / head_nrm: Starfield's head of the wearer's sex in the helmet's space (vertices, outward
    normals)."""
    before = clearance(_points(hair), head_pts, head_nrm)
    out, pushed = skyrimhair.push_out(hair, head_pts, head_nrm, gap=gap, blend=blend)
    after = clearance(_points(out), head_pts, head_nrm)
    return out, {"gap_mm": round(1000 * gap, 1), "before": before, "push": pushed, "after": after}


def keep_shapes(hair: skyrimhair.Hair, materials: List[Optional[str]], back_faces: List[bool],
                names: Optional[List[str]] = None) -> Tuple[skyrimhair.Hair, List[str], List[bool], List[str]]:
    """Only the shapes with a converted material: (hair, materials, back faces, dropped shape names). A shape with no
    texture falls back to the neutral material (None here); on the iron helmet that was its eye-shadow shape, drawn
    as a band over the eyes in game (2026-11-08), so it is left out rather than drawn plain."""
    keep = [i for i, m in enumerate(materials) if m is not None]
    dropped = [(names[i] if names else (hair.shapes[i].name or b"").decode("latin-1"))
               for i in range(len(materials)) if materials[i] is None]
    kept = skyrimhair.Hair([hair.shapes[i] for i in keep], hair.bones, hair.host_of_root, hair.report)
    return kept, [materials[i] for i in keep], [bool(back_faces[i]) for i in keep], dropped
