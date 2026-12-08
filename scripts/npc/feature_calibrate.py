"""What the own-head fit does to every face's features: fo4sf.featurefit.OWN_OFFSET (2026-12-07).

For each adult own head of a face_fit run (--out with faces.json and _own_head frames): its features less its start
head's (own_head_start), against how its Skyrim face differs from its race's Skyrim average (featurefit.target_of's
"difference"). Per sex and feature a straight line through them: its intercept is what the fit adds to every face
(OWN_OFFSET), its slope how much of a face's difference the head already carries (1: all, 0: none; the looks menu adds
the rest). Prints both and writes them as JSON.

usage: python -I scripts/npc/feature_calibrate.py --skyrim-data <Skyrim Data> --starfield <Starfield> --out <face_fit
       --out> [--races-plugin <S2SRaceTest.esm>] [--json <calibration.json>]
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))
sys.path.insert(0, HERE)


def line(dev, moved):
    """(intercept, slope) of moved ~ intercept + slope * dev (least squares; slope 0 with fewer than 3 points or
    no spread)."""
    dev, moved = np.asarray(dev, float), np.asarray(moved, float)
    if len(dev) < 3 or np.std(dev) < 1e-9:
        return float(np.mean(moved)) if len(moved) else 0.0, 0.0
    slope, icept = np.polyfit(dev, moved, 1)
    return float(icept), float(slope)


def calibrate(samples):
    """{"male" / "female": {feature: {"offset", "carried", "faces"}}} of samples [{"female", "dev": {f}, "moved":
    {f}}] (moved: own head's features less its start head's)."""
    from fo4sf import featurefit
    out = {}
    for female in (False, True):
        mine = [s for s in samples if bool(s["female"]) == female]
        res = {}
        for f in featurefit.TRUST:
            pts = [(s["dev"][f], s["moved"][f]) for s in mine if f in s["dev"] and f in s["moved"]]
            if not pts:
                continue
            icept, slope = line(*zip(*pts))
            res[f] = {"offset": round(icept, 2), "carried": round(slope, 2), "faces": len(pts)}
        out["female" if female else "male"] = res
    return out


def main(argv=None):
    import face_fit
    from fo4sf import facefeatures, featurefit
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--out", required=True, help="a face_fit --out with own heads")
    ap.add_argument("--races-plugin", default="")
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    fa = face_fit.arg_parser().parse_args(["--skyrim-data", a.skyrim_data, "--starfield", a.starfield, "--out", a.out]
                                          + (["--races-plugin", a.races_plugin] if a.races_plugin else []))
    st = face_fit.fit_state(fa, quiet=True)
    with open(os.path.join(a.out, "faces.json"), encoding="utf-8") as fh:
        rows = json.load(fh)["npcs"]
    npcs = {}
    for _t, _h, subs, fid in face_fit.skyrimload.records(st.esm, [b"NPC_"]):
        npcs[fid] = face_fit.skyrimnpc.parse_npc(subs, fid)
    samples = []
    for row in rows:
        own = row.get("own_head")
        if not isinstance(own, dict) or not own.get("frame"):
            continue
        n = npcs.get(int(row["form_id"], 16))
        if n is None:
            continue
        female = bool(n["female"])
        sex = "female" if female else "male"
        race = st.races.get(n["race"], "")
        try:
            fs = st.feature_setup(female)
            z = np.load(os.path.join(a.out, *own["frame"].split("/")))
            have = fs["measure"](np.asarray(z["head_pts"], float) + np.asarray(z["head_disp"], float))
            conv = st.conv_races.get(race) if st.conv_races else None
            start = fs["measure"](face_fit.own_head_start(female, conv, a.races_plugin, st.sf_data)[0])
            sky = facefeatures.skyrim_features(face_fit.hkx_to_af.read_any(face_fit.facegen_mesh(st.esm, n["form_id"]),
                                                                          st.sky))
        except (SystemExit, KeyError, OSError, ValueError, IndexError) as e:
            print(f"{row.get('edid')}: {type(e).__name__}: {e}")
            continue
        _t, why = featurefit.target_of(sky, st.feature_stats()[sex], race, start)
        samples.append({"edid": row["edid"], "female": female, "dev": why["difference"],
                        "moved": {f: have[f] - start[f] for f in have if f in start}})
    cal = calibrate(samples)
    for sex, res in cal.items():
        print(f"{sex} ({max((r['faces'] for r in res.values()), default=0)} faces): feature, offset mm, carried")
        for f, r in res.items():
            print(f"  {f:22s} {r['offset']:+7.2f} {r['carried']:6.2f}")
    print("OWN_OFFSET = " + json.dumps({sex: {f: r["offset"] for f, r in res.items()} for sex, res in cal.items()}))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"calibration": cal, "samples": samples}, fh, indent=1)


if __name__ == "__main__":
    main()
