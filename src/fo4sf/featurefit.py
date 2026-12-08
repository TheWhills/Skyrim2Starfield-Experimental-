"""Looks-menu sliders and shape blends picked per NPC to match its Skyrim face's named features (2026-12-07).

Owner: "Whatever you think makes npcs look the most similar to if they were in starfield and different from
eachother", after "we still dont have a good way to match up shape blends, with sliders, with face shape" and "theres
9 for each NPC and when you set one up it lowers the others". An adult's own head already has its Skyrim face's
surface, but not everything: its eye openings and lips stay Starfield's (the eyeballs and teeth sit there), and a
surface fit can miss a feature that makes the face (Skjor's brow sits 7.7 mm above his upper lid, his own head's
10.7). The looks menu moves exactly those, and its shape blends are Starfield's own faces' parts.

So per NPC, what makes it itself: how its Skyrim face differs from its race's Skyrim average (the same measure
on every Skyrim face of that race and sex: the methods' own differences and Skyrim's style cancel out), in each
feature at most CLIP_SD spreads; its own head should differ that much from what the own-head fit makes of an average
face (its start head, Starfield's or its converted race's, plus OWN_OFFSET: what the fit adds to every face). The
rest of that gap is closed by the looks menu's sliders and its sections' shape blends, using what each does to
Starfield's head (scripts/npc/looks_map.py, measured the same way). The solve is a least squares with bounds:
sliders -1..1 (each direction its own column, the effects are not symmetric), each section's nine blends at least 0
and together at most 100 % (the menu lowers the others when one goes up). Each feature counts by its spread among
Skyrim's faces (a millimetre of eye opening is a lot, of jaw width little). L1 keeps only what clearly helps, so
faces differ by what their features need, not by every knob a little; the ridge keeps values modest.
"""
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

SLIDER_SECTIONS = ("Cheeks", "Chin", "Eyebrows", "Eyes", "Forehead", "Jaw", "Mouth", "Nose")
BLEND_SECTIONS = ("Cheeks", "Chin", "Eyes", "Forehead", "Jaw", "Mouth", "Nose")
SKIP_SLIDERS = ("left - right",)           # Skyrim's heads are symmetric, the features too
# the features fitted and how far each is trusted (on top of its spread): eye_inner_gap is eye spacing less eye width
# at a fixed eye spacing (eye_width already); the jaw's width is found on a coarse mesh near the neck, the mouth's
# height and the chin's on Skyrim's open mouths
TRUST = {"eye_width": 1.0, "eye_opening": 1.0, "eye_tilt_deg": 1.0, "eye_depth": 1.0, "brow_height": 1.0,
         "eye_level": 1.0, "nose_width": 1.0, "nose_projection": 1.0, "mouth_width": 1.0, "mouth_level": 0.7,
         "upper_lip_projection": 1.0, "chin_projection": 1.0, "chin_height": 0.7, "jaw_width": 0.5,
         "cheekbone_width": 1.0}
WEIGHTS = {f: 1.0 for f in TRUST}     # per mm (degrees): the fallback when no spreads are given
CLIP_SD = 2.5     # a face's difference from its race's average counts up to this many spreads (outliers: a bad measure)
MIN_FACES = 10    # a race with fewer Skyrim faces of a sex is compared with all of that sex's
POOL_SKIP = ("ArgonianRace", "KhajiitRace")   # not in "all" (beast heads: other shapes, other spreads)
L1 = 0.3          # per unit slider / blend, in spreads of gap: a knob is used only if it closes more than this
L2 = 0.3          # ridge, same units
KEEP = 0.05       # values smaller than this are left out
# Shape blends only from the NPC's own Starfield ethnicity (2026-12-07, owner's in-game test: with all nine, Aela got
# the as_yo1 / af_yo1 Eyes blends for her eye tilt and no longer looked like herself; the blends change more than the
# features measure, such as the lids' fold). Starfield's head morphs name them af / as / eu (male_eu_yo1_Eyes). Skyrim's
# races by their Starfield look: Redguards af, the rest eu (Nords, Imperials, Bretons; elves and orcs too: no closer
# set). On the 52 test heads this kept the faces' variety (73 / 71 % of Skyrim's, men / women, against 74 / 73 % with
# all nine).
RACE_BLENDS = {"RedguardRace": "af"}
DEFAULT_BLENDS = "eu"
# what the own-head fit adds to every face's features (mm, degrees; scripts/npc/feature_calibrate.py, 2026-12-07: 52
# own heads, 27 men and 25 women of Skyrim.esm's Nord / Imperial / Breton / Redguard NPCs on S2SRaceTest's race heads,
# childshape VERSION 16; the intercept of own head less start head against the Skyrim face's difference from its
# race's average). Its slope, how much of a face's own difference the head already carries: eye width, eye opening,
# brow height and mouth height 0.00-0.11, jaw 0.05-0.26, nose 0.32-0.63, chin 0.25-0.78, eye tilt 0.28-0.74.
# Re-run it when the own-head fit changes.
OWN_OFFSET: Dict[str, Dict[str, float]] = {
    "male": {"eye_width": 0.02, "eye_opening": -1.15, "eye_tilt_deg": 0.92, "eye_depth": -0.5, "brow_height": 1.44,
             "eye_level": 2.8, "nose_width": 0.41, "nose_projection": -0.69, "mouth_width": -0.7,
             "mouth_level": -3.12, "upper_lip_projection": -0.97, "chin_projection": -1.5, "chin_height": 1.97,
             "jaw_width": 2.36, "cheekbone_width": 7.72},
    "female": {"eye_width": 0.02, "eye_opening": -0.05, "eye_tilt_deg": 12.36, "eye_depth": 2.89, "brow_height": 0.28,
             "eye_level": 1.4, "nose_width": 1.8, "nose_projection": -0.46, "mouth_width": 0.85,
             "mouth_level": -2.29, "upper_lip_projection": 0.6, "chin_projection": -2.53, "chin_height": 2.16,
             "jaw_width": 0.39, "cheekbone_width": -0.77}}
ITERS = 4000


class Columns:
    """What each looks-menu knob direction does: J (features x columns), with each column's kind and key."""

    def __init__(self, sex_map: dict, features: Sequence[str], ethnicity: Optional[str] = None):
        self.features = list(features)
        cols, kinds, keys, groups = [], [], [], []
        for r in sex_map.get("sliders", {}).values():
            if r["section"] not in SLIDER_SECTIONS or r["name"].lower() in SKIP_SLIDERS:
                continue
            cols.append([r["change"].get(f, 0.0) for f in self.features])
            kinds.append("slider")
            keys.append((int(r["id"]), float(r["value"])))
            groups.append(None)
        for key, r in sex_map.get("blends", {}).items():
            if r["section"] not in BLEND_SECTIONS or (ethnicity and f"_{ethnicity}_" not in key):
                continue
            cols.append([r["change"].get(f, 0.0) for f in self.features])
            kinds.append("blend")
            keys.append(key)
            groups.append(r["section"])
        self.J = np.asarray(cols, float).T.reshape(len(self.features), len(cols))
        self.kinds, self.keys, self.groups = kinds, keys, groups
        self.blend_sets = {}
        for i, g in enumerate(groups):
            if g is not None:
                self.blend_sets.setdefault(g, []).append(i)

    def values(self, x) -> Tuple[Dict[int, float], Dict[str, float]]:
        """(sliders {id: value}, blends {key: weight}) of a solution x, values under KEEP left out."""
        dials: Dict[int, float] = {}
        blends: Dict[str, float] = {}
        for xi, kind, key in zip(x, self.kinds, self.keys):
            if kind == "slider":
                dials[key[0]] = dials.get(key[0], 0.0) + float(xi) * key[1]
            elif xi >= KEEP:
                blends[key] = round(float(xi), 4)
        dials = {k: round(v, 4) for k, v in dials.items() if abs(v) >= KEEP}
        return dials, blends

    def x_of(self, dials: Dict[int, float], blends: Dict[str, float]) -> np.ndarray:
        x = np.zeros(len(self.keys))
        for i, (kind, key) in enumerate(zip(self.kinds, self.keys)):
            if kind == "slider":
                v = dials.get(key[0], 0.0)
                x[i] = abs(v) if np.sign(v) == np.sign(key[1]) and v != 0 else 0.0
            else:
                x[i] = blends.get(key, 0.0)
        return x


def capped_simplex(v) -> np.ndarray:
    """v projected onto {w >= 0, sum(w) <= 1}."""
    w = np.maximum(np.asarray(v, float), 0.0)
    if w.sum() <= 1.0:
        return w
    u = np.sort(np.asarray(v, float))[::-1]
    css = np.cumsum(u)
    k = np.nonzero(u * np.arange(1, len(u) + 1) > css - 1.0)[0][-1]
    return np.maximum(np.asarray(v, float) - (css[k] - 1.0) / (k + 1.0), 0.0)


def project(x, cols: Columns) -> np.ndarray:
    """x with sliders' columns in 0..1 and each section's blends on capped_simplex (not clipped first: clipping
    one blend at 1 before sharing the 100 % would stop it there)."""
    x = np.asarray(x, float)
    out = np.clip(x, 0.0, 1.0)
    for idx in cols.blend_sets.values():
        out[idx] = capped_simplex(x[idx])
    return out


def solve(cols: Columns, gap: Dict[str, float], x0=None, weights=None, l1: float = L1,
          l2: float = L2) -> np.ndarray:
    """x >= 0 (project) minimising |W (J x - gap)|^2 + l2 |x|^2 + l1 sum(x): FISTA. W: weights per feature."""
    weights = weights or WEIGHTS
    w = np.array([weights.get(f, 0.0) for f in cols.features])
    g = np.array([gap.get(f, 0.0) if f in gap else 0.0 for f in cols.features])
    have = np.array([f in gap for f in cols.features], float)
    A = (w * have)[:, None] * cols.J
    b = w * have * g
    n = A.shape[1]
    x = project(np.zeros(n) if x0 is None else np.asarray(x0, float).copy(), cols)
    if n == 0:
        return x
    step = 1.0 / (2.0 * (np.linalg.norm(A, 2) ** 2 + l2))
    y, t = x.copy(), 1.0
    for _ in range(ITERS):
        grad = 2.0 * A.T @ (A @ y - b) + 2.0 * l2 * y + l1
        xn = project(y - step * grad, cols)
        tn = (1.0 + np.sqrt(1.0 + 4.0 * t * t)) / 2.0
        y = xn + (t - 1.0) / tn * (xn - x)
        if np.max(np.abs(xn - x)) < 1e-7:
            x = xn
            break
        x, t = xn, tn
    return x


def weighted_rms(gap: Dict[str, float], features: Sequence[str], weights=None) -> float:
    weights = weights or WEIGHTS
    d = [weights.get(f, 0.0) * gap[f] for f in features if f in gap]
    return float(np.sqrt(np.mean(np.square(d)))) if d else 0.0


def gap_of(target: Dict[str, float], have: Dict[str, float]) -> Dict[str, float]:
    return {f: round(target[f] - have[f], 2) for f in TRUST if f in target and f in have}


def blend_ethnicity(race_edid: str) -> str:
    """The Starfield ethnicity (af / as / eu) whose shape blends a Skyrim race's NPCs may use (RACE_BLENDS)."""
    return RACE_BLENDS.get(race_group(race_edid), DEFAULT_BLENDS)


def fit(sex_map: dict, target: Dict[str, float], measure, weights=None, ethnicity: Optional[str] = None,
        rounds: int = 2) -> Tuple[Dict[int, float], Dict[str, float], dict]:
    """(sliders {id: value}, blends {key: weight}, report) for a head whose features are measure(dials, blends)
    (with nothing applied: measure({}, {})) and a Skyrim face's features target. Each round solves on the measured
    gap with the map's columns, then measures again (the map is Starfield's plain head; the own head answers a bit
    differently)."""
    cols = Columns(sex_map, list(TRUST), ethnicity)
    have0 = measure({}, {})
    gap0 = gap_of(target, have0)
    dials, blends = {}, {}
    x = np.zeros(len(cols.keys))
    gap = gap0
    for _ in range(max(1, rounds)):
        # the next step from where the last one landed: the gap left, on top of what is applied
        r = cols.J @ x
        want = {f: gap[f] + float(r[i]) for i, f in enumerate(cols.features) if f in gap}
        x = solve(cols, want, x0=x, weights=weights)
        dials, blends = cols.values(x)
        x = cols.x_of(dials, blends)
        gap = gap_of(target, measure(dials, blends))
    rep = {"gap_before": gap0, "gap_after": gap,
           "rms_before": round(weighted_rms(gap0, cols.features, weights), 3),
           "rms_after": round(weighted_rms(gap, cols.features, weights), 3)}
    if rep["rms_after"] >= rep["rms_before"]:       # no better on the head itself: nothing applied
        rep["applied"] = False
        return {}, {}, rep
    rep["applied"] = True
    return dials, blends, rep


def race_group(race_edid: str) -> str:
    """A Skyrim race's EditorID as its faces are grouped: vampires with their race (NordRaceVampire: NordRace)."""
    return (race_edid or "").replace("Vampire", "")


def population_stats(rows) -> Dict[str, Dict[str, Dict[str, list]]]:
    """{"male" / "female": {race group or "all" (but POOL_SKIP): {feature: [mean, spread, faces]}}} of Skyrim faces'
    features (rows: {"race", "female", "f": features})."""
    out: Dict[str, Dict[str, Dict[str, list]]] = {"male": {}, "female": {}}
    for female in (False, True):
        sex = "female" if female else "male"
        mine = [r for r in rows if bool(r["female"]) == female]
        for g in ["all"] + sorted({race_group(r["race"]) for r in mine}):
            sel = [r["f"] for r in mine
                   if (race_group(r["race"]) not in POOL_SKIP if g == "all" else race_group(r["race"]) == g)]
            st = {}
            for f in TRUST:
                x = np.array([v[f] for v in sel if f in v], float)
                if len(x):
                    st[f] = [round(float(x.mean()), 3), round(float(x.std()), 3), int(len(x))]
            out[sex][g] = st
    return out


def spreads_weights(stats: Dict[str, Dict[str, list]]) -> Dict[str, float]:
    """weights per feature: TRUST / its spread among one sex's Skyrim faces ("all" of population_stats)."""
    return {f: TRUST[f] / max(stats[f][1], 1e-3) for f in TRUST if f in stats}


def target_of(sky: Dict[str, float], stats_sex: Dict[str, Dict[str, list]], race_edid: str,
              start: Dict[str, float], offset: Optional[Dict[str, float]] = None) -> Tuple[Dict[str, float], dict]:
    """(the features an own head should have, how far the Skyrim face differs from its race's average): start (its
    start head's features) + offset (OWN_OFFSET: what the own-head fit adds to every face) + the Skyrim face's
    difference from its race's average (the sex's when the race has under MIN_FACES), at most CLIP_SD spreads."""
    g = race_group(race_edid)
    ref = stats_sex.get(g) if g in stats_sex and min((v[2] for v in stats_sex[g].values()), default=0) >= MIN_FACES \
        else stats_sex["all"]
    offset = offset or {}
    target, dev = {}, {}
    for f in TRUST:
        if f in sky and f in start and f in ref:
            mean, sd, _n = ref[f]
            d = float(np.clip(sky[f] - mean, -CLIP_SD * sd, CLIP_SD * sd))
            dev[f] = round(d, 2)
            target[f] = start[f] + offset.get(f, 0.0) + d
    return target, {"compared_with": g if ref is stats_sex.get(g) else "all", "difference": dev}
