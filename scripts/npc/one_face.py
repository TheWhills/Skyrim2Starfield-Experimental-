"""One Skyrim NPC's face built the way Starfield builds its own NPCs' faces (2026-12-20, owner: "maybe just trying ONE
NPC, apart from anything we have rn. Have what they look like and try to get a starfield equivalent").

Not the own-head route (a per-NPC head mesh, Skyrim's tint painted on): the vanilla head with the looks menu's shape
blends (BMPN), sliders (FMSI) and a baked face of a vanilla NPC, as every vanilla NPC is made. Why (survey of
Starfield.esm, 3,130 NPCs with a face, verified): vanilla NPCs carry a median 19 shape blends from 6 different
ancestry / age phenotypes, every region filled (blend weights summing 0.8-1.0), 28 sliders at |0.32|, 8 makeup /
skin layers; the converted town NPCs carry none of them, only the own head (a few mm off the bare base head).

Method:
1. Starfield's population: every vanilla HumanRace NPC of the sex with face data, its head built offline (base head +
   its BMPN blends, then its FMSI sliders), deduplicated; the "European" ones (their blends mostly *_eu_*) for a
   Nord / Imperial / Breton, all of them otherwise.
2. Skyrim's population: every Skyrim NPC of the NPC's race and sex with a FaceGen head, carried onto Starfield's head
   (face_fit's alignment and surface correspondence).
3. The NPC as it stands among its own: its FaceGen head less its race's Skyrim average, in Skyrim's principal shape
   modes (z-scores), recoloured with Starfield's modes (whiten-colour transform): the target is Starfield's average
   plus a face as unusual, by Starfield's standards, as the NPC is by Skyrim's.
4. Blends and sliders fitted to the target (facefit.fit, every phenotype's blends offered).
5. A sheet: Skyrim FaceGen head | the plain transfer (bare head + raw Skyrim difference, roughly what the dial faces
   did) | Starfield's average face of the group | the fit; and one_face.json with the blends and sliders.

    python -I scripts\\npc\\one_face.py --skyrim-data $sky --starfield $sf --npc BalgruufTheGreater --out <folder>
"""
import argparse
import collections
import json
import os
import time
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

from fo4sf import facefit, facepreview, fo4land, sfplugin, skyrimload, skyrimnpc  # noqa: E402
import face_fit  # noqa: E402
import hair_probe  # noqa: E402  (PNG writer)
import hkx_to_af  # noqa: E402

BLEND = re.compile(r"^(male|female)_([a-z]+)_([a-z]+\d)_(\w+)$", re.I)
EURO_RACES = ("NordRace", "ImperialRace", "BretonRace", "ElderRace")   # ElderRace: Skyrim's old Nords and Imperials
SKIP_SLIDERS = ("left - right",)   # as fo4sf.featurefit: sideways moves (Skyrim heads are symmetric)
# the whole-face phenotype dials (female_eu_yo1, male_af_md1 ...): full scanned faces, the most lopsided controls
# Starfield has (about 1 mm left-right per unit against 0.16 for the next slider) and used by none of its NPCs
# (0 of 1652 women); 2026-12-20 Hulda and Olfina had two of them at 1.0 and came out visibly asymmetric in game
# (1.8 / 1.7 mm against a vanilla maximum of 1.1)
WHOLE_FACE_DIAL = re.compile(r"^(fe)?male_[a-z]{2}_(yo|md|ol)\d+$", re.I)


def fit_slider(name):
    """True for a slider the fit may use: not sideways, not a whole-face phenotype dial."""
    return not any(k in name.lower() for k in SKIP_SLIDERS) and not WHOLE_FACE_DIAL.match(name.strip())


# ----------------------------------------------------------------------------------------------- Starfield's faces
def starfield_faces(esm_path, female):
    """[{edid, fid, blends {key: w}, dials {id: v}, tpl}] of Starfield.esm's HumanRace NPCs of one sex with face data
    (FMSI or BMPN)."""
    races = {sfplugin.edid(s): fid for _t, _h, s, fid in sfplugin.records(esm_path, [b"RACE"])}
    human = races.get("HumanRace")
    out = []
    for _t, _h, subs, fid in sfplugin.records(esm_path, [b"NPC_"]):
        rnam = next((struct.unpack_from("<I", d)[0] for s, d in subs if s == b"RNAM"), None)
        acbs = next((d for s, d in subs if s == b"ACBS"), None)
        if rnam != human or acbs is None or bool(struct.unpack_from("<I", acbs)[0] & 1) != female:
            continue
        dials, blends, cur, bn = {}, {}, None, None
        for s, d in subs:
            if s == b"FMSI":
                cur = struct.unpack_from("<I", d)[0]
            elif s == b"FMRS" and cur is not None:
                dials[cur] = struct.unpack_from("<f", d)[0]
                cur = None
            elif s in (b"FMRI", b"FMRG"):
                cur = None
            elif s == b"BMPN":
                bn = fo4land.zstring(d)
            elif s == b"BMPV" and bn:
                blends[bn] = struct.unpack_from("<f", d)[0]
        if not blends and not dials:
            continue
        out.append({"edid": sfplugin.edid(subs), "fid": fid, "blends": blends, "dials": dials,
                    "tpl": any(s == b"TPLT" for s, _d in subs)})
    return out


def ancestry_share(blends, which="eu"):
    tot = sum(blends.values())
    if tot <= 0:
        return 0.0
    return sum(w for k, w in blends.items() if (BLEND.match(k) or [None] * 3)[2] == which) / tot


def build_heads(faces, head, sliders, blend_names, D):
    """(N, V, 3) heads: base + blends + sliders, the sliders through facefit.basis (linearised about the base head:
    small angles; the exact deform is ~1 s a head, too slow for a population)."""
    index = {k: i for i, k in enumerate(blend_names)}
    A, keys = facefit.basis(head, sliders)
    col = {}
    for j, (k, s) in enumerate(keys):
        col[(k, s > 0)] = (j, abs(s))
    W = np.zeros((len(faces), len(blend_names)))
    X = np.zeros((len(faces), len(keys)))
    for n, f in enumerate(faces):
        for k, w in f["blends"].items():
            if k in index:
                W[n, index[k]] = w
        for k, v in f["dials"].items():
            c = col.get((k, v > 0))
            if c is not None and v != 0:
                X[n, c[0]] = abs(v) / c[1]
    Df = D.reshape(len(blend_names), -1)
    out = head.vertices.reshape(-1)[None] + W @ Df + X @ A.T
    return out.reshape((len(faces),) + head.vertices.shape).astype(np.float32)


# ------------------------------------------------------------------------------------------------- Skyrim's faces
def skyrim_faces(st, race_edid, female, cache_path=None, must=None, cap=150):
    """{edid: (V, 3) displacement on Starfield's head} of Skyrim NPCs of race_edid and sex with a FaceGen head
    (relative to Skyrim's base head): `must` and at most cap others (evenly over the list), cached as .npz."""
    import time
    cached = {}
    if cache_path and os.path.isfile(cache_path):
        z = np.load(cache_path, allow_pickle=False)
        cached = dict(zip(list(z["names"]), z["disp"]))
        if must is None or must in cached:
            return cached
    sliders, head, base, al, model_space, corr, _bs = st.sex_setup(female)
    todo = []
    for _t, _h, subs, fid in skyrimload.records(st.esm, [b"NPC_"]):
        n = skyrimnpc.parse_npc(subs, fid)
        if bool(n["female"]) == female and st.races.get(n["race"], "") == race_edid:
            todo.append(n)
    if cached:                                     # a cached sample without this NPC: read only it, add it
        todo = [n for n in todo if n["edid"] == must]
    else:
        others = [n for n in todo if n["edid"] != must]
        step = max(1, len(others) // cap)
        todo = [n for n in todo if n["edid"] == must] + others[::step][:cap]
    print(f"Skyrim {race_edid}: reading {len(todo)} FaceGen heads", flush=True)
    names, disps = [], []
    t0 = time.time()
    for i, n in enumerate(todo):
        fid = n["form_id"]
        if i % 10 == 0:
            print(f"  {i}/{len(todo)} {time.time() - t0:.0f} s", flush=True)
        try:
            fg = face_fit.skyrim_head(hkx_to_af.read_any(face_fit.facegen_mesh(st.esm, fid), st.sky), model=model_space)
        except (SystemExit, KeyError, OSError, ValueError, IndexError):
            continue
        if fg is None or len(fg) != len(base):
            continue
        d = corr.transfer((fg - base) @ al[1].T * al[0], st.a.smooth)
        d = facefit.symmetrize(d, head.vertices)
        names.append(n["edid"])
        disps.append(d.astype(np.float32))
    out = dict(cached, **dict(zip(names, disps)))
    if cache_path:
        np.savez_compressed(cache_path, names=np.array(list(out)), disp=np.array(list(out.values())))
    return out


# ----------------------------------------------------------------------------------------------------- the mapping
def pca(X, keep=0.97, cap=40):
    """(mean, U (D, k), sd (k,)) of rows X: the modes explaining `keep` of the variance, at most cap."""
    mu = X.mean(0)
    _u, s, vt = np.linalg.svd(X - mu, full_matrices=False)
    var = s ** 2 / max(1, len(X) - 1)
    k = int(min(cap, np.searchsorted(np.cumsum(var) / var.sum(), keep) + 1))
    return mu, vt[:k].T, np.sqrt(var[:k])


def recolour(d, sky_modes, sf_modes, z_clip=3.0):
    """d (D,) a face's difference from its Skyrim group's average -> the same face by Starfield's spread: z-scores on
    Skyrim's modes (clipped), back to a whitened vector, onto Starfield's modes, times their spreads."""
    _mu, Us, ss = sky_modes
    _mf, Uf, sf = sf_modes
    z = np.clip((Us.T @ d) / ss, -z_clip, z_clip)
    w = Us @ z
    return Uf @ (sf * (Uf.T @ w)), z


def feature_fit(head, sliders, names, D, groups, target, wv, measure, f_target, f_sd, lam, passes=3,
                region_max=facefit.BLEND_REGION_MAX, ridge=1e-4, per_region=None):
    """Blends (0..1, each region's together at most region_max) and slider directions (0..1) that move the head
    towards the target surface AND the target's named features (2026-12-20: a surface fit alone kept Balgruuf's brow
    and made his eyes shallower; the features that make a face its own are small next to the cheeks and skull).
    Linear in the columns (sliders by facefit.basis, linearised); the features linearised by finite differences around
    the current head, re-linearised `passes` times. Rows: the surface, as RMS mm over the face weights; the features,
    in Starfield's spreads (f_sd), times sqrt(lam). -> (dial values {id: v}, blend weights {name: w})."""
    A, keys = facefit.basis(head, sliders)
    nb = len(names)
    C = np.concatenate([D.reshape(nb, -1).T, A], axis=1)                 # (3V, nb + ns)
    feats = sorted(f_target)
    sd = np.array([max(f_sd[f], 1e-6) for f in feats])
    ft = np.array([f_target[f] for f in feats])
    lam = np.array([lam.get(f, 1.0) for f in feats]) if isinstance(lam, dict) else np.full(len(feats), float(lam))
    w3 = np.repeat(wv / max(float(wv.sum()), 1e-12), 3) ** 0.5 / 1e-3     # rows in RMS mm
    base = head.vertices.reshape(-1)
    x = np.zeros(C.shape[1])
    upper = np.ones(C.shape[1])
    # per_region: then keep each region's per_region largest blends and fit again with only those (vanilla:
    # 3122 Starfield NPCs, the top two blends of a region carry a median 94% of the eyes, 100% of the nose, 87% of the
    # mouth, and half the jaws are one blend; mixing three or four evenly averages the scanned shapes away)
    rounds = [passes] + ([passes] if per_region else [])
    for rnd, n_pass in enumerate(rounds):
        if rnd:
            keep_top_blends(x, upper, groups, per_region)
        x = _feature_passes(x, upper, n_pass, C, base, measure, feats, ft, sd, lam, w3, target, ridge, groups,
                            region_max)
    blends = {n: float(x[i]) for i, n in enumerate(names) if x[i] > 1e-3}
    dials = {}
    for (k, sgn), xi in zip(keys, x[nb:]):
        dials[k] = dials.get(k, 0.0) + sgn * float(xi)
    return {k: v for k, v in dials.items() if abs(v) > 1e-3}, blends


def keep_top_blends(x, upper, groups, n):
    """In place: each region's blends (x[i], groups[i]) beyond its n largest set to 0 and closed (upper 0)."""
    for g in set(groups):
        idx = sorted((i for i, gg in enumerate(groups) if gg == g), key=lambda i: -x[i])
        for i in idx[n:]:
            upper[i] = 0.0
            x[i] = 0.0


def _feature_passes(x, upper, passes, C, base, measure, feats, ft, sd, lam, w3, target, ridge, groups, region_max):
    for _ in range(passes):
        v = (base + C @ x).reshape(-1, 3)
        f0 = np.array([measure(v)[f] for f in feats])
        J = np.zeros((len(feats), C.shape[1]))
        step = 0.25
        for j in range(C.shape[1]):
            fj = measure(v + step * C[:, j].reshape(-1, 3))
            J[:, j] = (np.array([fj[f] for f in feats]) - f0) / step
        rows = np.concatenate([C * w3[:, None], np.sqrt(lam)[:, None] * J / sd[:, None]], axis=0)
        rhs = np.concatenate([(target.reshape(-1) - base) * w3,
                              np.sqrt(lam) * (ft - f0 + J @ x) / sd])
        x = facefit.bounded_lsq(rows, rhs, None, ridge, upper=upper)
        for g in set(groups):                                             # a region's blends at most region_max
            idx = [i for i, gg in enumerate(groups) if gg == g]
            tot = float(x[idx].sum())
            if tot > region_max:
                x[idx] *= region_max / tot
    return x


def feature_reach(head, sliders, names, D, groups, measure, region_max=facefit.BLEND_REGION_MAX, step=0.25):
    """{feature: (lowest, highest)} the fit's controls reach: per feature and direction, every slider direction that
    moves it that way at full, and per blend region its best blend at region_max, measured on the result."""
    A, keys = facefit.basis(head, sliders)
    nb = len(names)
    C = np.concatenate([D.reshape(nb, -1).T, A], axis=1)
    v0 = head.vertices
    f0 = measure(v0)
    feats = sorted(f0)
    J = np.zeros((len(feats), C.shape[1]))
    for j in range(C.shape[1]):
        fj = measure(v0 + step * C[:, j].reshape(-1, 3))
        J[:, j] = [(fj[f] - f0[f]) / step for f in feats]
    out = {}
    for i, f in enumerate(feats):
        ends = []
        for sgn in (-1.0, 1.0):
            g = sgn * J[i]
            x = np.zeros(C.shape[1])
            x[nb:] = g[nb:] > 0
            for grp in set(groups):
                idx = [k for k, gg in enumerate(groups) if gg == grp]
                best = max(idx, key=lambda k: g[k])
                if g[best] > 0:
                    x[best] = region_max
            ends.append(measure(v0 + (C @ x).reshape(-1, 3))[f])
        out[f] = (min(ends), max(ends))
    return out


def range_map(pop_values, lo, hi, keep=0.9, q=(5.0, 95.0)):
    """(offset, factor) of the straight map f -> offset + factor f that puts the population's q[0]..q[1] percentiles
    inside the middle `keep` of [lo, hi], scaled about the median and moved as little as needed; the order and the
    relative distances stay. A population already inside is left alone (0, 1)."""
    v = np.asarray(pop_values, float)
    p_lo, p_hi = np.percentile(v, q)
    med = float(np.median(v))
    mid, half = (lo + hi) / 2, (hi - lo) / 2 * keep
    r_lo, r_hi = mid - half, mid + half
    if p_lo >= r_lo and p_hi <= r_hi:
        return 0.0, 1.0
    w = p_hi - p_lo
    b = min(1.0, (r_hi - r_lo) / w) if w > 0 else 1.0
    new_lo = med - b * (med - p_lo)
    new_lo = min(max(new_lo, r_lo), r_hi - b * w)
    return float(new_lo - b * p_lo), float(b)


def race_capped(f_target, f_avg, f_race, f_sd, cap):
    """f_target with the race's part of each feature (f_race - f_avg) cut to at most cap Starfield spreads; the NPC's
    own difference is kept whole."""
    out = dict(f_target)
    for f, v in f_target.items():
        dev, lim = f_race[f] - f_avg[f], cap * f_sd[f]
        if abs(dev) > lim:
            out[f] = v - (dev - np.sign(dev) * lim)
    return out


def features_report(head, heads):
    """{feature: {name: value, ...}} of each head (facefeatures.StarfieldMeasure, mm / degrees), {} if it fails."""
    try:
        from fo4sf import facefeatures
        m = facefeatures.StarfieldMeasure(head)
        got = {k: m(v) for k, v in heads.items()}
    except (ValueError, KeyError, IndexError) as e:
        return {"error": str(e)}
    return {f: {k: round(float(got[k][f]), 2) for k in heads} for f in sorted(next(iter(got.values())))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--npc", required=True, action="append",
                    help="Skyrim EditorID (repeatable: one run fits them all, the Starfield and Skyrim populations built "
                         "once per sex / race; 2026-12-20, one process per NPC took 46 - 60 s each, mostly that setup)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--all-ancestries", action="store_true", help="Starfield's whole population, not only European")
    ap.add_argument("--race-shape", type=float, default=0.0,
                    help="add this much of the Skyrim group's average difference from Skyrim's base head (the race "
                         "look: a Nord's long face) on top of Starfield's average (default 0)")
    ap.add_argument("--emphasis", type=float, default=0.0,
                    help="weight the fit towards what makes the face itself (2026-12-20, owner's in-game look: the "
                         "first fit came out round and friendly, his long face, deep eyes and heavy brow lost): each "
                         "vertex counts 1 + emphasis x (how far the target moves it from Starfield's average, over the "
                         "largest) x (2 on the eyes, brow and nose: where the Eyes / Forehead / Nose blends move it); "
                         "0 = every face vertex alike (default)")
    ap.add_argument("--race-cap", type=float, default=None,
                    help="with --feature-weight: the race shape moves each measured feature at most this many Starfield "
                         "spreads from Starfield's average (2026-12-20: Nord men's race shape asked for deeper eyes and a "
                         "lower brow than the sliders reach, so 27 of 30 men sat at the same slider limit and looked "
                         "alike; capping leaves room for each man's own difference)")
    ap.add_argument("--fit-range", type=float, default=None,
                    help="with --feature-weight: each measured feature of the NPC's whole Skyrim race and sex (5th to "
                         "95th percentile of their targets) is squeezed into this share of what Starfield's controls "
                         "reach, keeping everyone's order and relative distance (owner, 2026-12-20: 'even if our sliders "
                         "can't reach how deep they should be, if one is however much deeper than the other that still "
                         "shows')")
    ap.add_argument("--eye-weight", type=float, default=1.0,
                    help="with --feature-weight: the eye and brow features weigh this many times more (2026-12-20: the "
                         "fits carried about two-thirds of each NPC's eye difference, men's eyes looked alike)")
    ap.add_argument("--blends-per-region", type=int, default=None,
                    help="with --feature-weight: keep each region's N largest blends and fit again with only those "
                         "(vanilla's top two carry 87 - 100%% of a region; ours spread over 3 - 4, averaging the eyes)")
    ap.add_argument("--feature-weight", type=float, default=0.0,
                    help="fit the named features too (fo4sf.facefeatures: eye depth, brow height, nose width ...): one "
                         "Starfield spread of a feature off counts as much as this many mm RMS of surface (feature_fit; "
                         "0 = surface only, facefit.fit)")
    ap.add_argument("--exaggerate", type=float, default=1.0, help="times the NPC's own difference (default 1)")
    ap.add_argument("--mapping", choices=("direct", "zca"), default="direct",
                    help="direct (default): the NPC's own difference from its Skyrim group's average, scaled by how much "
                         "more Starfield's faces differ from theirs (median RMS); zca: whitened on Skyrim's shape modes "
                         "and recoloured on Starfield's (2026-12-20 Balgruuf: it came out more average than the median "
                         "Starfield face, 2.9 vs 6.3 Mahalanobis, as the two games' modes barely overlap)")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    fa = face_fit.arg_parser().parse_args(["--skyrim-data", a.skyrim_data, "--starfield", a.starfield, "--out", a.out,
                                           "--blend-ethnicity", "all"])
    st = face_fit.fit_state(fa, quiet=True)
    sky_npcs = {}
    for _t, _h, subs, fid in skyrimload.records(st.esm, [b"NPC_"]):
        sky_npcs.setdefault(sfplugin.edid(subs).lower(), (subs, fid))
    cache = {}
    done, failed = [], []
    for npc in a.npc:
        t0 = time.time()
        try:
            fit_npc(a, st, npc, sky_npcs, cache)
            done.append(npc)
        except (SystemExit, ValueError, KeyError) as e:
            failed.append((npc, str(e)))
            print(f"{npc}: not fitted: {e}", flush=True)
        print(f"{npc}: {time.time() - t0:.1f} s", flush=True)
    print(f"fitted {len(done)} of {len(a.npc)}" + (f"; not fitted: {failed}" if failed else ""))
    if failed and not done:
        raise SystemExit(1)


def fit_npc(a, st, npc, sky_npcs, cache):
    """One NPC: its fit, report (.json), heads (.npz) and sheet (.png) in a.out; cache keeps what NPCs share."""
    sf_esm = os.path.join(st.sf_data, "Starfield.esm")
    if npc.lower() not in sky_npcs:
        raise SystemExit(f"no Skyrim NPC {npc}")
    subs, fid = sky_npcs[npc.lower()]
    target_n = skyrimnpc.parse_npc(subs, fid)
    female = bool(target_n["female"])
    race = st.races.get(target_n["race"], "")
    sex = "female" if female else "male"
    print(f"{npc}: {race}, {sex}", flush=True)
    sliders, head, base, al, model_space, corr, blend_set = st.sex_setup(female)
    names, D, groups = blend_set
    # the Starfield population is built with every slider (as the game does), the fit uses only the symmetric ones:
    # Skyrim's heads are symmetric (2026-12-20: "Mouth: Left - Right" at -0.92 / -1.0 shifted Balgruuf's mouth;
    # featurefit.SKIP_SLIDERS)
    all_sliders = sliders
    sliders = [x for x in sliders if fit_slider(x.name)]
    mask = facefit.face_weights(head) > 0
    print(f"Starfield head: {len(head.vertices)} vertices ({int(mask.sum())} on face bones), {len(names)} blends, "
          f"{len(sliders)} sliders")

    # 1. Starfield's population (once per sex and ancestry set)
    euro = race in EURO_RACES and not a.all_ancestries
    if ("sf", female, euro) not in cache:
        faces = starfield_faces(sf_esm, female)
        seen, uniq = set(), []
        for f in faces:
            key = (tuple(sorted((k, round(v, 3)) for k, v in f["blends"].items())),
                   tuple(sorted((k, round(v, 3)) for k, v in f["dials"].items())))
            if key not in seen:
                seen.add(key)
                uniq.append(f)
        pop = [f for f in uniq if ancestry_share(f["blends"]) >= 0.5] if euro else uniq
        print(f"Starfield {sex} faces: {len(faces)}, {len(uniq)} distinct, {len(pop)} used "
              f"({'European' if euro else 'all ancestries'})", flush=True)
        sf_heads = build_heads(pop, head, all_sliders, names, D)
        rel = sf_heads - head.vertices[None]
        Xf = rel[:, mask].reshape(len(pop), -1).astype(float)
        cache[("sf", female, euro)] = (pop, sf_heads, rel, Xf, pca(Xf), {})
    pop, sf_heads, rel, Xf, sf_modes, pop_cache = cache[("sf", female, euro)]

    # 2. Skyrim's population
    sky = cache.get(("sky", race, female))
    if sky is None or target_n["edid"] not in sky:
        sky = skyrim_faces(st, race, female, os.path.join(a.out, f"_skyrim_{race}_{sex}.npz"), must=target_n["edid"])
        cache[("sky", race, female)] = sky
        cache.pop(("skymodes", race, female), None)
    if target_n["edid"] not in sky:
        raise SystemExit(f"{npc}: no FaceGen head")
    sky_names = sorted(sky)
    Xs = np.array([sky[k][mask].reshape(-1) for k in sky_names], float)
    print(f"Skyrim {race} {sex} faces: {len(sky_names)}", flush=True)

    if ("skymodes", race, female) not in cache:
        cache[("skymodes", race, female)] = pca(Xs)
    sky_modes = cache[("skymodes", race, female)]
    d = sky[target_n["edid"]][mask].reshape(-1) - sky_modes[0]
    _t_zca, z = recolour(d, sky_modes, sf_modes)
    sf_spread = float(np.median([np.sqrt(np.mean(((x - sf_modes[0]).reshape(-1, 3) ** 2).sum(1))) for x in Xf]))
    sky_spread = float(np.median([np.sqrt(np.mean(((x - sky_modes[0]).reshape(-1, 3) ** 2).sum(1))) for x in Xs]))
    scale = sf_spread / sky_spread
    t = d * scale * a.exaggerate if a.mapping == "direct" else _t_zca
    t = t + a.race_shape * sky_modes[0]

    def full(vec_masked, base_v):
        v = base_v.copy()
        v[mask] += vec_masked.reshape(-1, 3)
        return v

    sf_mean = head.vertices + rel.mean(0)
    target = full(t, sf_mean)
    plain = head.vertices + sky[target_n["edid"]]                 # the raw Skyrim difference on the bare head
    wv = facefit.face_weights(head)
    if a.emphasis:
        move = np.linalg.norm(target - sf_mean, axis=1)
        move = move / max(float(move.max()), 1e-9)
        key = np.zeros(len(wv))
        for k, g in zip(names, groups):
            if g in ("Eyes", "Forehead", "Nose"):
                key = np.maximum(key, np.linalg.norm(D[names.index(k)], axis=1))
        key = key / max(float(key.max()), 1e-9)
        wv = wv * (1.0 + a.emphasis * move * (1.0 + (key > 0.1)))
    if a.feature_weight:
        from fo4sf import facefeatures
        if "meas" not in pop_cache:
            meas = facefeatures.StarfieldMeasure(head)
            pop_f = [meas(h) for h in sf_heads]
            pop_cache["meas"] = meas
            pop_cache["f_sd"] = {f: float(np.std([p[f] for p in pop_f])) for f in pop_f[0]}
        meas, f_sd = pop_cache["meas"], pop_cache["f_sd"]
        f_target = race_capped(meas(target), meas(sf_mean), meas(full(a.race_shape * sky_modes[0], sf_mean)),
                               f_sd, a.race_cap) if a.race_cap is not None else meas(target)
        if a.fit_range:
            if "reach" not in pop_cache:
                t1 = time.time()
                pop_cache["reach"] = feature_reach(head, sliders, names, D, groups, meas)
                print(f"Starfield reach of each feature: {time.time() - t1:.0f} s", flush=True)
            key = ("range", race, female)
            if key not in cache:
                pop_t = [meas(full(((sky[k][mask].reshape(-1) - sky_modes[0]) * scale * a.exaggerate
                                    + a.race_shape * sky_modes[0]), sf_mean)) for k in sky_names]
                cache[key] = {f: range_map([p[f] for p in pop_t], *pop_cache["reach"][f], keep=a.fit_range)
                              for f in f_target}
            f_target = {f: cache[key][f][0] + cache[key][f][1] * v for f, v in f_target.items()}
        lam = {f: a.feature_weight ** 2 * (a.eye_weight ** 2 if f.startswith(("eye_", "brow_")) else 1.0)
               for f in f_target}
        values, fb = feature_fit(head, sliders, names, D, groups, target, wv, meas, f_target, f_sd, lam,
                                 per_region=a.blends_per_region)
        rep = {"blends": {k: round(v, 4) for k, v in fb.items()}, "method": "feature_fit",
               "feature_target_used": {k: round(float(v), 3) for k, v in f_target.items()},
               "feature_spread_starfield": {k: round(v, 2) for k, v in f_sd.items()}}
    else:
        values, rep = facefit.fit(head, sliders, target, wv, blends=(names, D), blend_groups=groups)
    bw = np.array([rep.get("blends", {}).get(k, 0.0) for k in names])
    fitted = facefit.deform(facefit._with_vertices(head, head.vertices + np.tensordot(bw, D, axes=1)), sliders,
                            values)

    # how unusual each face is in its own population (Mahalanobis over the modes)
    def mahal(x, modes):
        return float(np.sqrt(np.sum(((modes[1].T @ (x - modes[0])) / modes[2]) ** 2)))
    pop_d = [mahal(x, sf_modes) for x in Xf]
    sky_d = [mahal(x, sky_modes) for x in Xs]
    fit_rel = (fitted - head.vertices)[mask].reshape(-1)

    def rms_mm(a_):
        return float(np.sqrt(np.mean(np.sum(a_.reshape(-1, 3) ** 2, 1))) * 1000)
    region_sum = collections.defaultdict(float)
    for k, w in rep.get("blends", {}).items():
        m = BLEND.match(k)
        region_sum[m.group(4) if m else k] += w
    report = {
        "npc": npc, "race": race, "sex": sex, "mapping": a.mapping, "direct_scale": scale,
        "populations": {"starfield": len(pop), "skyrim": len(sky_names),
                        "starfield_modes": int(sf_modes[1].shape[1]), "skyrim_modes": int(sky_modes[1].shape[1])},
        "spread_rms_mm": {"starfield_faces_from_their_average": float(np.median([rms_mm(x - sf_modes[0]) for x in Xf])),
                          "skyrim_faces_from_their_average": float(np.median([rms_mm(x - sky_modes[0]) for x in Xs])),
                          "npc_from_skyrim_average": rms_mm(d), "target_from_starfield_average": rms_mm(t),
                          "bare_head_from_starfield_average": rms_mm(sf_modes[0])},
        "unusualness": {"npc_in_skyrim": mahal(Xs[sky_names.index(target_n['edid'])], sky_modes),
                        "skyrim_median": float(np.median(sky_d)),
                        "fit_in_starfield": mahal(fit_rel, sf_modes), "starfield_median": float(np.median(pop_d))},
        "skyrim_z_top": sorted(((i, round(float(v), 2)) for i, v in enumerate(z)), key=lambda x: -abs(x[1]))[:8],
        "fit": {k: v for k, v in rep.items() if k != "blends"},
        "fit_rms_to_target_mm": rms_mm((fitted - target)[mask]),
        "fit_from_starfield_average_mm": rms_mm((fitted - sf_mean)[mask]),
        "race_shape": a.race_shape, "exaggerate": a.exaggerate, "emphasis": a.emphasis,
        "features": features_report(head, {"starfield_average": sf_mean, "target": target, "fit": fitted,
                                           "plain_transfer": plain, "bare_head": head.vertices}),
        "blends": dict(sorted(rep.get("blends", {}).items(), key=lambda kv: -kv[1])),
        "blend_sum_per_region": {k: round(v, 3) for k, v in sorted(region_sum.items())},
        "sliders": {f"{s.region}: {s.name} ({s.id})": round(values[s.id], 3) for s in sliders if s.id in values},
    }
    tag = (f"_race{a.race_shape:g}" if a.race_shape else "") + (f"_x{a.exaggerate:g}" if a.exaggerate != 1 else "") \
        + (f"_cap{a.race_cap:g}" if a.race_cap is not None else "") \
        + (f"_rng{a.fit_range:g}" if a.fit_range else "") \
        + (f"_eye{a.eye_weight:g}" if a.eye_weight != 1 else "") \
        + (f"_top{a.blends_per_region}" if a.blends_per_region else "") \
        + (f"_e{a.emphasis:g}" if a.emphasis else "") + (f"_f{a.feature_weight:g}" if a.feature_weight else "")
    with open(os.path.join(a.out, f"{npc}_one_face{tag}.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    np.savez_compressed(os.path.join(a.out, f"{npc}_one_face_heads{tag}.npz"), base=head.vertices, mean=sf_mean, plain=plain,
                        target=target, fitted=fitted, tris=head.triangles)

    # 5. the sheet: Skyrim's FaceGen head (its own model space) | the plain transfer | Starfield's average | the fit
    #    (Starfield's model space); front, three-quarter, side
    fgb = hkx_to_af.read_any(face_fit.facegen_mesh(st.esm, target_n["form_id"]), st.sky)
    sky_img = facepreview.mesh_sheet([(face_fit.skyrim_head(fgb, model=True), face_fit.skyrim_head_triangles(fgb))],
                                     size=320)
    M = np.asarray(head.model_xf, float) if getattr(head, "model_xf", None) is not None else np.eye(4)

    def tom(v):
        return (M @ np.c_[v, np.ones(len(v))].T).T[:, :3]
    sf_img = facepreview.mesh_sheet([(tom(v), head.triangles) for v in (plain, sf_mean, fitted)], size=320)
    img = np.hstack([sky_img, np.full((sky_img.shape[0], 8, 3), 255, np.uint8), sf_img])
    tag = (f"_race{a.race_shape:g}" if a.race_shape else "") + (f"_x{a.exaggerate:g}" if a.exaggerate != 1 else "") \
        + (f"_cap{a.race_cap:g}" if a.race_cap is not None else "") \
        + (f"_rng{a.fit_range:g}" if a.fit_range else "") \
        + (f"_eye{a.eye_weight:g}" if a.eye_weight != 1 else "") \
        + (f"_top{a.blends_per_region}" if a.blends_per_region else "") \
        + (f"_e{a.emphasis:g}" if a.emphasis else "") + (f"_f{a.feature_weight:g}" if a.feature_weight else "")
    png = os.path.join(a.out, f"{npc}_sheet{tag}.png")
    hair_probe.write_png(png, img)
    if len(a.npc) == 1:
        print(json.dumps({k: report[k] for k in ("spread_rms_mm", "unusualness", "fit_rms_to_target_mm",
                                                 "fit_from_starfield_average_mm", "blend_sum_per_region", "features")},
                         indent=1))
    print(f"{npc}: unusual {report['unusualness']['fit_in_starfield']:.1f}, fit to target "
          f"{report['fit_rms_to_target_mm']:.2f} mm, sheet {png}", flush=True)


if __name__ == "__main__":
    main()
