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
EURO_RACES = ("NordRace", "ImperialRace", "BretonRace")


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
    if cache_path and os.path.isfile(cache_path):
        z = np.load(cache_path, allow_pickle=False)
        return dict(zip(list(z["names"]), z["disp"]))
    sliders, head, base, al, model_space, corr, _bs = st.sex_setup(female)
    todo = []
    for _t, _h, subs, fid in skyrimload.records(st.esm, [b"NPC_"]):
        n = skyrimnpc.parse_npc(subs, fid)
        if bool(n["female"]) == female and st.races.get(n["race"], "") == race_edid:
            todo.append(n)
    others = [n for n in todo if n["edid"] != must]
    step = max(1, len(others) // cap)
    todo = [n for n in todo if n["edid"] == must] + others[::step][:cap]
    print(f"Skyrim {race_edid}: {len(others) + 1} NPCs, reading {len(todo)}", flush=True)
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
    if cache_path:
        np.savez_compressed(cache_path, names=np.array(names), disp=np.array(disps))
    return dict(zip(names, disps))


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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--npc", required=True, help="Skyrim EditorID")
    ap.add_argument("--out", required=True)
    ap.add_argument("--all-ancestries", action="store_true", help="Starfield's whole population, not only European")
    ap.add_argument("--race-shape", type=float, default=0.0,
                    help="add this much of the Skyrim group's average difference from Skyrim's base head (the race "
                         "look: a Nord's long face) on top of Starfield's average (default 0)")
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
    sf_esm = os.path.join(st.sf_data, "Starfield.esm")

    target_n = None
    for _t, _h, subs, fid in skyrimload.records(st.esm, [b"NPC_"]):
        if sfplugin.edid(subs).lower() == a.npc.lower():
            target_n = skyrimnpc.parse_npc(subs, fid)
            break
    if target_n is None:
        raise SystemExit(f"no Skyrim NPC {a.npc}")
    female = bool(target_n["female"])
    race = st.races.get(target_n["race"], "")
    sex = "female" if female else "male"
    print(f"{a.npc}: {race}, {sex}")
    sliders, head, base, al, model_space, corr, blend_set = st.sex_setup(female)
    names, D, groups = blend_set
    mask = facefit.face_weights(head) > 0
    print(f"Starfield head: {len(head.vertices)} vertices ({int(mask.sum())} on face bones), {len(names)} blends, "
          f"{len(sliders)} sliders")

    # 1. Starfield's population
    faces = starfield_faces(sf_esm, female)
    seen, uniq = set(), []
    for f in faces:
        key = (tuple(sorted((k, round(v, 3)) for k, v in f["blends"].items())),
               tuple(sorted((k, round(v, 3)) for k, v in f["dials"].items())))
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    euro = race in EURO_RACES and not a.all_ancestries
    pop = [f for f in uniq if ancestry_share(f["blends"]) >= 0.5] if euro else uniq
    print(f"Starfield {sex} faces: {len(faces)}, {len(uniq)} distinct, {len(pop)} used "
          f"({'European' if euro else 'all ancestries'})")
    sf_heads = build_heads(pop, head, sliders, names, D)
    rel = sf_heads - head.vertices[None]
    Xf = rel[:, mask].reshape(len(pop), -1).astype(float)

    # 2. Skyrim's population
    sky = skyrim_faces(st, race, female, os.path.join(a.out, f"_skyrim_{race}_{sex}.npz"), must=target_n["edid"])
    if target_n["edid"] not in sky:
        raise SystemExit(f"{a.npc}: no FaceGen head")
    sky_names = sorted(sky)
    Xs = np.array([sky[k][mask].reshape(-1) for k in sky_names], float)
    print(f"Skyrim {race} {sex} faces: {len(sky_names)}")

    sky_modes, sf_modes = pca(Xs), pca(Xf)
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
    values, rep = facefit.fit(head, sliders, target, facefit.face_weights(head), blends=(names, D),
                              blend_groups=groups)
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
        "npc": a.npc, "race": race, "sex": sex, "mapping": a.mapping, "direct_scale": scale,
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
        "race_shape": a.race_shape, "exaggerate": a.exaggerate,
        "blends": dict(sorted(rep.get("blends", {}).items(), key=lambda kv: -kv[1])),
        "blend_sum_per_region": {k: round(v, 3) for k, v in sorted(region_sum.items())},
        "sliders": {f"{s.region}: {s.name} ({s.id})": round(values[s.id], 3) for s in sliders if s.id in values},
    }
    tag = (f"_race{a.race_shape:g}" if a.race_shape else "") + (f"_x{a.exaggerate:g}" if a.exaggerate != 1 else "")
    with open(os.path.join(a.out, f"one_face{tag}.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    np.savez_compressed(os.path.join(a.out, f"one_face_heads{tag}.npz"), base=head.vertices, mean=sf_mean, plain=plain,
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
    tag = (f"_race{a.race_shape:g}" if a.race_shape else "") + (f"_x{a.exaggerate:g}" if a.exaggerate != 1 else "")
    png = os.path.join(a.out, f"{a.npc}_sheet{tag}.png")
    hair_probe.write_png(png, img)
    print(json.dumps({k: report[k] for k in ("spread_rms_mm", "unusualness", "fit_rms_to_target_mm",
                                             "fit_from_starfield_average_mm", "blend_sum_per_region")}, indent=1))
    print("sheet:", png)


if __name__ == "__main__":
    main()
