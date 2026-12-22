"""Files of the objects that move (fo4sf.questobjects): model, rig, clips and graph per base (2026-12-21,
docs/quests/README.md "Objects that move"). Used by convert_quest.py --objects.

Into <stage>\\meshes\\: the model skyrim\\<Skyrim's path>_moving.nif, skyrim\\animated\\<name>\\ (skeleton.rig, one .af /
.afx per state) and AnimTextData\\Tables\\Graphs\\S2S_<name>.agx; its meshes and materials beside it. The tags and events
the game does not list go into AnimTextData\\Fragments\\S2SQuests\\tables (fo4sf.animnames; needs SAM in the game).
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "terrain"))

SUFFIX = "_moving"
FRAGMENT = "S2SQuests"                                      # SAM reads Fragments\<this>\tables


def converter(sky, stage, starfield, texconv):
    """The town builds' model converter (same material names, native collision), with a body for moving parts."""
    import make_skyrim_objects as mso
    from fo4sf import ba2, convert_static, sfcollision, sfnif, skyrimconvert
    data = os.path.join(starfield, "Data")
    a = argparse.Namespace(starfield_data=data, collision_template=None, box_collision=False)
    conv = skyrimconvert.SkyrimConverter(
        sky, stage, texconv, os.path.join(starfield, "Tools", "ContentResources.zip"),
        convert_static.collision_template_from_nif(mso.box_template_nif(a)), prefix=mso.ASSET_PREFIX,
        sf_mesh_template=mso.mesh_template(a))
    conv.skyrim_specular = True
    door = sfnif.DOOR_TEMPLATE["nif"]
    for fn in sorted(os.listdir(data)):
        if fn.lower().startswith("starfield - meshes") and fn.lower().endswith(".ba2"):
            arc = ba2.Ba2(os.path.join(data, fn))
            i = arc.find(door)
            if i is not None:
                conv.moving_body_donor = sfcollision.physics_blob_from_nif(arc.read(i))
                break
    else:
        raise SystemExit(f"{door} not found in Starfield's meshes")
    return conv


def write_animation(model, stage, calumi):
    """skeleton.rig, <state>.af / .afx and the graph; [(state, what differed on reading back)]."""
    import numpy as np
    from fo4sf import af_writer, agx_write
    sf, meshes, wrong = model.starfield, os.path.join(stage, "meshes"), []
    folder = os.path.join(meshes, *model.animations().split("\\"))
    rig = os.path.join(meshes, *model.rig().split("\\"))
    os.makedirs(os.path.dirname(rig), exist_ok=True)
    for k, c in enumerate(sf["clips"]):
        r = af_writer.write(calumi, folder, c["tag"], sf["bones"], sf["parents"], sf["rest_t"], sf["rest_q"], c["t"], c["q"],
                            rig_path=rig if k else None, rig_name="S2S_" + model.name, is_state=c["loop"])
        if not k:
            os.replace(r["rig"], rig)
        events = c["events"]
        with open(os.path.join(folder, c["tag"] + ".afx"), "wb") as fh:
            fh.write(af_writer.descriptor(c["tag"], c["tag"] + ".af", c["loop"], [(f, e, "") for f, e in events]))
        os.remove(os.path.join(folder, c["tag"] + ".events.json"))
        back = af_writer.read_back(calumi, os.path.join(folder, c["tag"] + ".af"), rig)
        off = difference(back, sf["bones"], c, np)
        if off > 0.002:
            wrong.append((c["tag"], round(off, 4)))
    at = os.path.join(meshes, *model.graph().split("\\"))
    os.makedirs(os.path.dirname(at), exist_ok=True)
    with open(at, "wb") as fh:
        fh.write(agx_write.write(sf["graph"]))
    return wrong


def difference(back, bones, clip, np) -> float:
    """The largest difference (m, or of a quaternion's parts) between a written clip's keys and what was meant."""
    worst = 0.0 if back["frames"] == len(clip["t"]) else float("inf")
    for i, b in enumerate(bones):
        for f, v in back["translations"].get(b, []):
            worst = max(worst, float(np.abs(np.asarray(v) - clip["t"][f, i]).max()))
        for f, v in back["rotations"].get(b, []):
            worst = max(worst, 1.0 - abs(float(np.dot(v, clip["q"][f, i]))))
    return worst


def shipped_names(starfield):
    from fo4sf import animnames, ba2
    arc = ba2.Ba2(os.path.join(starfield, "Data", "Starfield - Animations.ba2"))
    return animnames.known(lambda key: arc.read(key) if arc.find(key) is not None else None)


def build(objects, conv, stage, calumi, names):
    """({base: bounds}, {base: model path}, [problems]). names: shipped_names."""
    from fo4sf import animnames
    bounds, paths, problems, made = {}, {}, [], []
    for base in objects.bases():
        m = objects.models[base]
        animnames.settle(m.starfield, names)
        r = conv.convert_nif(m.path, out_suffix=SUFFIX, rig=m.starfield)
        if not r["ok"]:
            problems.append(f"{m.edid}: {r['reason']}")
            continue
        rep = r["collision_report"]
        bounds[base], paths[base] = rep["render_bounds_m"], r["out_name"].replace("/", "\\") + ".nif"
        problems += [f"{m.edid}: clip {t} is {d} m off" for t, d in write_animation(m, stage, calumi)]
        print(f"  {m.edid}: {rep['moving_shapes']} moving and {rep['still_shapes']} still shapes, "
              f"{rep['bodies']} bodies ({', '.join(rep['moving_bodies']) or 'none'} moving), "
              f"{len(m.starfield['clips'])} states" + (f"; {', '.join(m.model['problems'])}" if m.model["problems"] else ""))
        made.append(m.starfield)
    add, bad = animnames.missing(made, names)
    for rel, data in animnames.fragment(FRAGMENT, add).items():
        at = os.path.join(stage, *rel.split("/"))
        os.makedirs(os.path.dirname(at), exist_ok=True)
        with open(at, "wb") as fh:
            fh.write(data)
    print("  names the game does not know: " + ", ".join(f"{len(v)} in {t}" for t, v in add.items()))
    return bounds, paths, problems + bad
