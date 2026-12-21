"""Skyrim creatures on their own skeletons in Starfield, one build for every creature (docs/npc/creatures.md). What
differs per creature is data: a profile per Skyrim creature (scripts/npc/creatures/<name>.json: its Skyrim files, the
Starfield template race it goes on, its clip map) and the template's verified paths (src/fo4sf/creature_profile.py).

Two modes:
* in the template's place (default; the first test of a new template): the creature's files at the template's own
  paths, as loose files, no plugin; the template's vanilla NPC then shows the creature (critter: `player.placeatme
  2C180F`, every trilobite is the chicken while the mod is on). Only templates with a test_npc.
* --own-race: the creature's files under meshes\\actors\\s2s\\<name>\\ and S2SCreatures.esm with a race, skin, addon
  and NPC per creature (fixed FormIDs per profile form_slot). Every creature built in one run goes in that one plugin.
  The races' animation tables (meshes\\animtextdata) are written too (creature_tables.py), so no Creation Kit run.

Per creature, under --out: the template's skeleton.nif shell (COM moved to the creature's), the creature's rig (its
Skyrim skeleton, root folded into COM, per-bone mirror / level / weight set, bones sorted by level), its clips under the
template's descriptor names with Skyrim's root motion, its body (every skinned shape, in COM's space, LOD0-3, with its
ragdoll when Skyrim's has only ragdoll joints), materials / textures with --texconv; creature_build.json (one creature)
or creature_build.<name>.json each (several): what was written and the checks (bind pose vs rig, clip frames).

    python -I scripts\\npc\\creature_build.py --list
    python -I scripts\\npc\\creature_build.py --skyrim-data "$sky" --starfield-data "$sf\\Data" --calumi $calumi --out "$mods\\S2S Chicken Test"
    python -I scripts\\npc\\creature_build.py --skyrim-data "$sky" --starfield-data "$sf\\Data" --calumi $calumi --out "$mods\\S2S Creatures" --own-race --creature chicken --creature wolf
"""
import argparse
import json
import os
import posixpath
import re
import shutil
import sys
import struct
import uuid
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "armor"))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import creature_tables  # noqa: E402
from fo4sf import creature_profile as CP  # noqa: E402

PROFILES = os.path.join(HERE, "creatures")
PLUGIN = "S2SCreatures.esm"
DEATH_SRC = "death:"


def template_paths(t: CP.Template) -> dict:
    """The template's files as archive keys, plus the NPC to place (hex)."""
    return {"skeleton": t.skeleton, "rig": t.rig, "anims": t.anims, "model": t.model,
            "npc": f"{t.test_npc or t.npc:X}"}


CRITTER = template_paths(CP.TEMPLATES["critter"])


def own_paths(profile: CP.Profile) -> dict:
    """The template's file paths moved under the creature's own folder (same relative paths; the npc entry
    unchanged): meshes/actors/critter/... -> meshes/actors/s2s/chicken/..."""
    from fo4sf import creature_race
    old, new = profile.own_prefix()
    return {k: (creature_race.redirect(v, old, new).replace("\\", "/") if k != "npc" else v)
            for k, v in template_paths(CP.TEMPLATES[profile.template]).items()}


def plan_deaths(plan, sf_names, deaths, anims):
    """[(death .afx key, "death:<side>")] for each synthesised death descriptor the game has and the plan leaves out
    (creature.death_clip: Skyrim's chicken has no death clip)."""
    have = {k for k, _s in plan}
    return [(anims + d + ".afx", f"{DEATH_SRC}{side}") for d, side in deaths
            if anims + d + ".afx" in sf_names and anims + d + ".afx" not in have]


def plan_mirrors(plan, sf_names, mirrored, anims):
    """[(right .afx key, Skyrim .hkx path of the left clip)] for each planned left clip whose right descriptor the game
    has, and [missing descriptions]. Skyrim plays the chicken's right turns as mirrored left ones."""
    left = {key: src for key, src in plan}
    have = {key for key, _s in plan}
    out, missing = [], []
    for right, lft in mirrored:
        rk, lk = anims + right + ".afx", anims + lft + ".afx"
        if lk not in left or rk in have:
            continue
        if rk not in sf_names:
            missing.append(f"Starfield {rk}")
        else:
            out.append((rk, left[lk]))
    return out, missing


def plan_fill(plan, sf_names, anims, idle="idle"):
    """[(.afx key, Skyrim .hkx path of the idle)] for every template descriptor the plan leaves out: with a race of its
    own the creature's folder must hold every clip the template graph asks for (a missing one would leave it in the
    reference pose), so those get the idle until they have a clip of their own."""
    have = {k for k, _s in plan}
    src = next((s for k, s in plan if k == anims + idle + ".afx"), None)
    if src is None:
        return []
    return [(k, src) for k in sorted(sf_names) if k.startswith(anims) and k.endswith(".afx") and k not in have
            and "/" not in k[len(anims):]]


def material_of(nif_bytes: bytes):
    """The first .mat path a Starfield model names (its shader's), or None."""
    from fo4sf import nif as nifmod
    n = nifmod.parse(nif_bytes)
    return next((s.decode("latin-1") for s in n.strings if s.lower().endswith(b".mat")), None)


def bind_vs_rig(shape, cr, com_source: str) -> dict:
    """How far the mesh's bind pose is from the rig's rest pose, per bone (metres / degrees): the mesh is drawn at
    rig_world * inverse(bind_world), so 0 means it sits at rest exactly as in Skyrim's bind."""
    from fo4sf import creature
    from fo4sf.retarget import mat_to_quat, qmul
    names = creature.bone_name_map(shape.bones, cr.names, com_source)
    wt, wq = cr.rig().rest_world()
    out = {}
    for b, w in shape.joints.items():
        if b not in names:
            continue
        i = cr.names.index(names[b])
        d = float(np.linalg.norm(w[:3, 3] - wt[i]))
        q = np.array(mat_to_quat(tuple(w[:3, :3].reshape(9))))
        ref = wq[i]
        if names[b] == creature.COM and cr.level is not None:
            ref = qmul(wq[i], cr.level)          # COM rests level: the Skyrim bone's pitch is in `level` (fix 4)
        ang = float(np.degrees(2 * np.arccos(min(1.0, abs(float(np.dot(q, ref)))))))
        out[names[b]] = (round(d, 4), round(ang, 2))
    return out


def guess_com(sk) -> str:
    """The Skyrim bone that becomes COM when a profile names none: the root's child with the most bones under it
    (the chicken's Pelvis, the wolf's Canine_COM)."""
    size = [1] * len(sk.names)
    for i in reversed(range(len(sk.names))):
        if sk.parents[i] >= 0:
            size[sk.parents[i]] += size[i]
    roots = [i for i, p in enumerate(sk.parents) if p < 0]
    kids = [i for i, p in enumerate(sk.parents) if p in roots]
    return sk.names[max(kids, key=lambda i: size[i])] if kids else sk.names[roots[0]]


def skyrim_side(profile: CP.Profile, skyrim_data: str, sky, have, rep: dict) -> dict:
    """The profile's skyrim section, the parts it leaves out filled from Skyrim.esm's RACE (creature_profile.
    resolve_skyrim); as given when Skyrim.esm is not there."""
    esm = os.path.join(skyrim_data, "Skyrim.esm")
    race = profile.skyrim.get("race")
    if not race or not os.path.isfile(esm):
        return dict(profile.skyrim)
    from fo4sf import sfplugin
    import creature_probe as PR
    def find(records):
        recs = {b"RACE": [], b"ARMO": {}, b"ARMA": {}}
        for typ, _h, subs, fid in records:
            if typ == b"RACE":
                recs[typ].append((subs, fid))
            else:
                recs[typ][fid] = subs
        return recs, next(((s, f) for s, f in recs[b"RACE"] if (sfplugin.edid(s) or "").lower() == race.lower()),
                          (None, None))
    types = [b"RACE", b"ARMO", b"ARMA"]
    recs, (subs, race_fid) = find(sfplugin.records(esm, types))
    if subs is None:                                     # a DLC's race (DLC2BoarRace): the vanilla load order
        from fo4sf import skyrimload
        recs, (subs, race_fid) = find(skyrimload.LoadOrder(skyrim_data, masters=skyrimload.VANILLA_MASTERS)
                                      .flat_records(types))
    if subs is None:
        rep["notes"].append(f"Skyrim has no RACE {race}: the profile's paths only")
        return dict(profile.skyrim)

    def strings(path):
        if not have(path):
            return None
        try:
            return PR.hkx_strings(sky._read(path))
        except Exception:                                # noqa: BLE001  (an unreadable file: that part stays unresolved)
            return None
    resolved = CP.resolve_skyrim(subs, recs[b"ARMO"], recs[b"ARMA"], strings, have, race_fid)
    rep["skyrim_resolved"] = {k: v for k, v in resolved.items() if k not in ("clips", "behaviors")}
    rep["skyrim_resolved"]["clips"] = len(resolved.get("clips", []))
    return CP.fill_skyrim(profile, resolved)


def build_creature(p: CP.Profile, a, g: dict, out: str, work: str) -> tuple:
    """Write one creature's files; (report, plugin entry or None)."""
    from fo4sf import af_writer, agx, bsa, creature, gearfit, nif as nifmod, retarget, rootmotion, skyrimhkx
    from fo4sf import skyrimnif, skyrimskin
    t = CP.TEMPLATES[p.template]
    tp = template_paths(t)
    sky, sky_names, index, sf_read = g["sky"], g["sky_names"], g["index"], g["sf_read"]
    rep = {"creature": p.name, "template": t.key, "written": [], "notes": [], "own_race": bool(a.own_race)}
    dest = own_paths(p) if a.own_race else dict(tp)   # where our files go (tp: what is read from the game)
    work = os.path.join(work, p.name)

    def put(rel, data):
        path = os.path.join(out, *rel.replace("\\", "/").split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        rep["written"].append(rel)

    sk_side = skyrim_side(p, a.skyrim_data, sky, lambda n: bsa.norm(n) in sky_names, rep)
    for need in ("folder", "skeleton", "model", "project"):
        if not sk_side.get(need):
            raise ValueError(f"{p.name}: no Skyrim {need} (give it in the profile, or a race Skyrim.esm has)")
    folder = sk_side["folder"].lower()

    # 1. the rig
    d = skyrimhkx.describe(sky._read(sk_side["skeleton"]))
    sk_desc = max(d["skeletons"], key=lambda s: len(s["bones"]))
    sk = retarget.rig_from_hkx_skeleton(sk_desc)
    com_src = sk_side.get("com") or guess_com(sk)
    cr = creature.creature_rig(sk, com_src)
    if not a.no_rig_fields:
        cr = creature.sorted_by_level(cr, t.body_level)  # vanilla order: the bones animated far off come first
    ci = cr.com_index
    rep["rig"] = {"bones": cr.names, "com_source": com_src, "com_rest_m": [round(float(v), 4) for v in cr.t[ci]],
                  "com_level_q": [round(float(v), 4) for v in (cr.level if cr.level is not None else (0, 0, 0, 1))]}

    # 2. the shell
    bound = None
    if p.own_bounds:
        nif_path = sk_side.get("skeleton_nif")
        sk_box = creature.skeleton_bound(sky._read(nif_path)) if nif_path else None
        if sk_box is None:
            rep["notes"].append("Skyrim's skeleton has no BSBound: the template's size kept")
        else:
            bound = tuple(tuple(round(float(v) * retarget.SKYRIM_M_PER_UNIT, 4) for v in x) for x in sk_box)
            rep["bound_m"] = bound
    put(dest["skeleton"], creature.shell_skeleton(sf_read(tp["skeleton"]), t.root_node, cr.t[ci], cr.q[ci], bound))

    # 3. the body: every skinned shape of the Skyrim model, each with its own material
    model = sky._read(sk_side["model"])
    src = nifmod.parse(model)
    shapes = skyrimskin.skinned_shapes(src)
    if not shapes:
        raise ValueError(f"{p.name}: no skinned shape in {sk_side['model']}")
    fallback = material_of(sf_read(tp["model"]))
    conv = None
    texconv = gearfit_find_texconv(a.texconv)
    cr_zip = a.content_resources or os.path.join(os.path.dirname(os.path.abspath(a.starfield_data)), "Tools",
                                                 "ContentResources.zip")
    staging = os.path.join(work, "staging")
    if texconv and os.path.isfile(cr_zip) and not a.vanilla_material:
        from fo4sf import skyrimconvert
        conv = skyrimconvert.SkyrimConverter(sky, staging, texconv, cr_zip, prefix="s2s")
    parts, shader_rep, bind_rep = [], [], {}
    shapes, glows = solid_shapes(src, shapes)
    if glows:
        rep["notes"].append(f"glow / effect shapes left out: {', '.join(glows)}")
    for s in shapes:
        shape, stray = creature.drop_stray_bones(gearfit.from_skyrim(s), cr.names, com_src)
        if stray:
            rep["notes"].append(f"mesh bones the skeleton lacks, left out: {', '.join(stray)}")
        bind_rep.update(bind_vs_rig(shape, cr, com_src))
        material = None
        if conv is not None:
            if a.opaque:
                tex = skyrimnif.texture_set(src, s.shader_ref) or []
                material = conv.skyrim_material(tex[0] if tex else "", tex[1] if len(tex) > 1 else "", False, False,
                                                128)
            else:
                material = conv._shape_material(src, s)
            if material == conv.neutral:
                material = None
        if material is None:
            material = fallback
            rep["notes"].append(f"material: the template's ({t.key}) own ({material}); pass --texconv for the "
                                "creature's texture")
        test, blend, ref = skyrimnif.alpha_test(src, s.alpha_ref)
        two_sided = skyrimnif.double_sided(src, s.shader_ref)
        srep = {"shape": shape.name.decode("latin-1", "replace") if isinstance(shape.name, bytes) else str(shape.name),
                "double_sided": two_sided, "alpha_test": test, "alpha_blend": blend, "alpha_ref": ref,
                "material": material, "opaque_forced": bool(a.opaque)}
        tangents = None
        if s.tangents and len(s.tangents) == len(shape.points):
            from fo4sf.skyrimhair import skin_to_model
            _to_model, rot = skin_to_model(s)
            tangents = [rot(v) for v in s.tangents]
        else:
            rep["notes"].append(f"no tangents in Skyrim shape {srep['shape']}: none written")
        if a.double_sided == "on" or (a.double_sided == "auto" and two_sided):
            shape, tangents = creature.with_back_faces(shape, tangents)
            srep["back_faces_added"] = True
        parts.append((shape, material, tangents))
        shader_rep.append(srep)
    if conv is not None:
        for top in ("materials", "textures"):
            if os.path.isdir(os.path.join(staging, top)):
                shutil.copytree(os.path.join(staging, top), os.path.join(out, top), dirs_exist_ok=True)
                rep["written"].append(top + "\\ (converted)")
        rep["material_errors"] = dict(conv.material_errors)
    rep["bind_vs_rig_m_deg"] = bind_rep
    rep["skyrim_shader"] = {k: v for k, v in shader_rep[0].items() if k != "shape"}
    if len(shader_rep) > 1:
        rep["shapes"] = shader_rep
    ragdoll = None
    if not a.no_ragdoll:
        skel_nif = sk_side.get("skeleton_nif")
        ragdoll = build_ragdoll(sky._read(skel_nif) if skel_nif else None, sf_read(tp["model"]), cr, rep, com_src,
                                p.ragdoll_kg, lambda: sf_read(CP.TEMPLATES["quadrupeda"].model))
    extra = []
    if p.breath:                                       # where the ranged weapon's projectile leaves (vanilla FlyerA)
        mouth = creature.projectile_parent(cr)
        if mouth is None:
            raise ValueError(f"{p.name}: breath: no head bone for the ProjectileNode")
        extra = [("ProjectileNode", mouth)]
        rep["projectile_node"] = mouth
        if a.skyrim_shouts:                            # the caster fires a Voice spell from WeaponLeft (creature_spells)
            from fo4sf import creature_spells
            extra += creature_spells.cast_nodes(mouth)
            rep["cast_node"] = extra[-1][0] + " on " + mouth
    files = creature.skinned_files_multi(parts, dest["model"][len("meshes/"):-len(".nif")], com_src, cr,
                                         lods=a.body_lods, ragdoll=ragdoll, extra_nodes=extra)
    rep["body_lods"] = a.body_lods
    for rel, data in files.items():
        put(rel, data)

    # 4. clips (+ the rig), with Skyrim's root motion on Root and in the header (as the template's moving clips)
    clip_paths = list(sk_side.get("clips", [])) + sorted(n for n in sky_names if n.startswith(folder)
                                                          and n.endswith(".hkx"))
    clips_by_stem = CP.clip_index(clip_paths)
    motion = motion_blocks(sky, folder, sk_side["project"], rep, sk_side.get("behaviors"))
    one_shot = one_shot_clips(project_graphs(sky, folder, sk_side.get("behaviors"))) if t.in_place else set()
    from fo4sf import creature_auto
    entry, entry_clash = creature_auto.state_entry_events(project_graphs(sky, folder, sk_side.get("behaviors")))
    if entry_clash:
        rep["flight_events_left_out"] = entry_clash
    sf_names = set(index)
    anims = tp["anims"]
    plan, missing = CP.plan_clips(p, clips_by_stem, sf_names, anims)
    mirrors, m_missing = plan_mirrors(plan, sf_names, p.mirrored, anims)
    mirrored_keys = {k for k, _s in mirrors}
    plan += mirrors
    idle_src = next((s for k, s in plan if k == anims + t.idle + ".afx"), None)
    if idle_src and p.deaths:
        plan += plan_deaths(plan, sf_names, p.deaths, anims)
    if a.own_race:
        fill = plan_fill(plan, sf_names, anims, t.idle)
        plan += fill
        rep["clips_idle_filled"] = [posixpath.basename(k) for k, _s in fill]
    missing += m_missing
    rep["clips_missing"] = missing
    mirror_of = creature.rig_fields(cr, body_level=t.body_level, by_position=p.generated)[0]
    anim_out = os.path.join(work, "anims")
    droop = tuple(p.death_droop) if p.death_droop else creature.DEATH_DROOP
    lie = creature.DEATH_LIE_M if p.death_lie_m is None else p.death_lie_m
    if lie == "auto":
        com_w = creature.com_world(cr)[:3, 3]            # no higher than half its hips: wide low bodies (chaurus)
        lie = min(0.5 * float(com_w[2]), creature.lie_height(
            np.concatenate([np.asarray(s.points, float) for s, _m, _t in parts]), com_w))
    if p.deaths:
        rep["death_lie_m"] = round(float(lie), 3)
    rig_name = "S2S" + p.display.replace(" ", "")

    def prepared(key, src_clip, own_afx=None, also=(), mirror=False):
        vafx = own_afx or sf_read(key)
        desc = agx.read_descriptor(vafx)
        if "Additive" in desc["flags"]:                # an additive slot: rest pose, no change (creature.additive_neutral)
            lt, lq = creature.additive_neutral(cr)
            pitch = creature.FLYER_PITCH.get(posixpath.basename(key)[:-len(".afx")].lower())
            if pitch is not None and p.template in CP.PITCHING_FLYERS:        # the body leans along the path
                lt, lq = creature.additive_pitch(cr, pitch)
                rep.setdefault("flyer_pitch_deg", {})[posixpath.basename(key)] = pitch
            stem = os.path.splitext(desc["filename"] or posixpath.basename(key))[0]
            return lt, lq, None, None, False, vafx, stem, []
        if src_clip.startswith(DEATH_SRC):            # a fall-over from the idle's first pose (creature.death_clip)
            clip = retarget.resample(skyrimhkx.decode_clip(sky._read(idle_src), sk_desc["bones"]))
            st, sq = creature.clip_locals(clip, sk, cr)
            lt, lq = creature.death_clip(cr, st[0], sq[0], int(src_clip[len(DEATH_SRC):]), lie_height=lie,
                                         droop=droop)
            vafx = sf_read(key)
            stem = os.path.splitext(agx.read_descriptor(vafx)["filename"] or posixpath.basename(key))[0]
            return lt, lq, None, None, False, vafx, stem, []
        clip = retarget.resample(skyrimhkx.decode_clip(sky._read(src_clip), sk_desc["bones"]))
        lt, lq = creature.clip_locals(clip, sk, cr)
        clip_stem = posixpath.basename(src_clip.replace("\\", "/"))[:-len(".hkx")].lower()
        rt, rq = root_motion(motion.get(clip_stem), lt.shape[0], rootmotion,
                             in_place=t.in_place and clip_stem not in one_shot)
        if t.in_place and clip_stem in one_shot and rt is not None and rootmotion.moves(rt, rq):
            rep.setdefault("one_shot_travel", []).append(clip_stem)
        moving = rt is not None and rootmotion.moves(rt, rq)
        if moving:
            lt[:, 0], lq[:, 0] = rt, rq
        if key in mirrored_keys or mirror:           # a right turn: the left one's mirror image (Root's turn too)
            lt, lq = creature.mirror_clip(cr, lt, lq, mirror_of)
            if moving:
                rt, rq = lt[:, 0].copy(), lq[:, 0].copy()
        turn = p.turns.get(posixpath.basename(key)[:-len(".afx")]) if own_afx is None else None
        if turn is not None and moving and abs(rootmotion.yaw_degrees(rq[-1])) >= 1:
            rt, rq = rootmotion.scale_turn(rt, rq, turn)
            lt[:, 0], lq[:, 0] = rt, rq
        vafx = own_afx or sf_read(key)
        stem = os.path.splitext(agx.read_descriptor(vafx)["filename"] or posixpath.basename(key))[0]
        return lt, lq, rt, rq, moving, vafx, stem, combat_events(clip.get("annotations"), also)

    # The rig first: CALUMI writes it with the first clip; its per-bone mirror / level / weight fields are set
    # (creature.set_rig_fields) before any clip is written against it. Without them the whole creature froze a few
    # feet off (owner, 2026-11-17: the vanilla rig copied by CALUMI froze the trilobite; restoring them fixed it).
    rig_file = None
    if plan:
        lt, lq, _rt, _rq, moving, vafx, stem, _ev = prepared(*plan[0])
        # the vanilla template rig lends its rig package (Root / COM bone-map keys, precision, mannequin flag): the
        # sf_animation_io add-on maps at least Root when it exports a rig; ours had none (whole chicken froze afar)
        vanilla_rig = os.path.join(work, f"{t.key}_vanilla.rig")
        os.makedirs(work, exist_ok=True)
        with open(vanilla_rig, "wb") as fh:
            fh.write(sf_read(tp["rig"]))
        r = af_writer.write(a.calumi, os.path.join(work, "rig"), stem, cr.names, cr.parents, cr.t, cr.q, lt, lq,
                            rig_name=rig_name, like_afx=vafx, file_name=stem,
                            omit=() if moving else (creature.ROOT,),
                            package_like=None if a.no_rig_package else vanilla_rig)
        rep["rig"]["package_keys"] = r.get("package_keys", {})
        rig_file = r["rig"]
        with open(rig_file, "rb") as fh:
            rig_bytes = fh.read()
        if not a.no_rig_fields:
            mirror, level, weight = creature.rig_fields(cr, body_level=t.body_level, by_position=p.generated)
            try:
                rig_bytes = creature.set_rig_fields(rig_bytes, mirror, level, weight)
                rep["rig"]["fields"] = {n: [cr.names[m], lv, w] for n, m, lv, w in zip(cr.names, mirror, level, weight)}
                with open(rig_file, "wb") as fh:
                    fh.write(rig_bytes)
            except ValueError as e:
                rep["notes"].append(f"rig fields not set: {e}")
        put(dest["rig"], rig_bytes)
    rep["clips"] = []
    roots = g.setdefault("roots", {}).setdefault(p.name, {})   # {clip stem: its Root track}, for the animation tables
    for key, src_clip in plan:
        lt, lq, rt, rq, moving, vafx, stem, events = prepared(key, src_clip)
        # the vanilla clip's length, so its events scale by it (af_writer.af_frames): Sync marks mid-cycle stay mid-cycle
        vaf = agx.read_descriptor(vafx)["filename"]
        vaf_key = posixpath.dirname(key) + "/" + vaf.lower() if vaf else None
        vaf = sf_read(vaf_key) if vaf_key in index else None
        vframes = af_writer.af_frames(vaf)
        if src_clip and not src_clip.startswith(DEATH_SRC) and "Additive" not in agx.read_descriptor(vafx)["flags"]:
            vafx = with_flight_event(vafx, src_clip, entry, rep)
        r = af_writer.write(a.calumi, anim_out, stem, cr.names, cr.parents, cr.t, cr.q, lt, lq, rig_path=rig_file,
                            rig_name=rig_name, like_afx=vafx, like_last=None if vframes is None else vframes - 1,
                            file_name=stem,
                            omit=() if moving else (creature.ROOT,), events=events or None)
        if moving:
            rootmotion.patch_header(os.path.join(anim_out, stem + ".af"), rt[-1], rq[-1])
        roots[stem.lower()] = (rt, rq) if moving else None
        for ext in (".af", ".afx"):
            with open(os.path.join(anim_out, stem + ext), "rb") as fh:
                put(dest["anims"] + stem + ext, fh.read())
        additive = "Additive" in agx.read_descriptor(vafx)["flags"]
        rep["clips"].append({"descriptor": key, "skyrim": None if additive else src_clip, "additive_neutral": additive,
                             "mirrored": key in mirrored_keys,
                             "frames": r["frames"], "keys": r["keys"],
                             "events": sorted({(int(round(e["time"] * 30)), e["text"]) for e in events}) or None,
                             "root_motion_m_deg": None if not moving else
                             [round(float(v), 3) for v in rt[-1]] + [round(rootmotion.yaw_degrees(rq[-1]), 1)]})
    # clips under tags of our own (p.own_clips): the vanilla descriptor's .afx under the new tag, for the rig graph;
    # with a Skyrim graph (rig_graph "skyrim_graph"), every clip it plays under its own tag too (skyrim_graph)
    sg = None
    if p.rig_graph and p.rig_graph.get("skyrim_graph") and a.own_race:
        sg = skyrim_graph(p, sky, sky_names, folder, clips_by_stem, set(sf_names) | set(index),
                          {posixpath.basename(k)[:-len(".afx")].lower() for k, _s in plan}
                          | {t.lower() for t, _l, _c in p.own_clips},
                          variables_xtbl=sf_read(VARIABLES_TABLE), state_tags=True,
                          rename_events=melee_events(a.skyrim_data, p) if a.skyrim_attacks else None,
                          **({"root_hkx": root_behavior(p, sk_side, lambda n: bsa.norm(n) in sky_names),
                              "like": graph_descriptors(anims, sf_names, sf_read),
                              **standing_idles(a.skyrim_data, root_behavior(
                                  p, sk_side, lambda n: bsa.norm(n) in sky_names), p.skyrim.get("race", ""))}
                             if p.rig_graph["skyrim_graph"].get("complete") else {}))
        rep["skyrim_graph"] = sg["report"]
        log = {"all", p.name} & {n.lower() for n in getattr(a, "behavior_log", None) or ()}
        if sg["program_needed"] or log:
            put(BEHAVIOR_DIR + p.edid_prefix + "Race.json", json.dumps(sg["behavior"], indent=1).encode("utf-8"))
        # the breath: Skyrim's AI decides it (shoutStart / Release / Stop) and Starfield's flying AI never fires a
        # ranged weapon (runs 28 - 30), so the plugin decides it the Skyrim way from the race's shout (fo4sf.skyrim_breath)
        from fo4sf import skyrim_breath
        br = skyrim_breath.read(a.skyrim_data, p.skyrim.get("race", ""))
        pb = p.breath or {}
        # the vanilla weapon: S2SBehavior looks FormIDs up as written, and our own copies' (creature_weapons) carry
        # this plugin's index 01, not its place in the load order
        # with --skyrim-shouts the combat AI casts the shout (creature_spells) and the plugin follows its inhale
        extra = skyrim_breath.lines(br, pb.get("weapon", ""), pb.get("ammo", ""), float(pb.get("every_s", 0.3)),
                                    sg["events"],
                                    follow=skyrim_breath.inhale_states(sg["program"]) if a.skyrim_shouts else ())
        rep["breath_decision"] = dict(br or {}, written=bool(extra))
        program_text = skyrim_breath.into_program(sg["program"], extra)   # written once the turn clips' length is known
        # a flyer that hovers in Skyrim (a state sends FlightHovering) hovers at Skyrim's distance (S2SFlight)
        if sg["report"]["sent_events"].get("FlightHovering"):
            put(FLIGHT_DIR + p.edid_prefix + "Race.txt",
                f"S2SFlight 1\nrace {p.edid_prefix}Race\nhover_ring {SKYRIM_HOVER_RING_M}\nend\n".encode("utf-8"))
            rep["flight_settings"] = {"hover_ring_m": SKYRIM_HOVER_RING_M}
    own = list(p.own_clips) + (sg["clips"] if sg else [])
    if own and a.own_race:
        rep["own_clips"] = []
        timed_tags = []
        for tag, like, sky_clip in own:
            other = "/" in like                          # another creature's descriptor: "<folder>/<stem>"
            key = "meshes/actors/{}/animations/{}.afx".format(*like.split("/")) if other else anims + like + ".afx"
            if key not in sf_names:
                raise ValueError(f"{p.name}: own clip {tag}: no vanilla descriptor {key}")
            src_clip = CP.pick_clip(clips_by_stem, [sky_clip],
                                    [x for x in p.skyrim.get("suffixes", "").split(",") if x])
            if src_clip is None:
                raise ValueError(f"{p.name}: own clip {tag}: Skyrim has no {sky_clip}.hkx in {folder}")
            vafx = sf_read(key)
            if "Additive" in agx.read_descriptor(vafx)["flags"]:
                raise ValueError(f"{p.name}: own clip {tag}: {like} is an additive slot, a full Skyrim pose on it "
                                 "breaks the pose; copy a full-body descriptor")
            own_afx = af_writer.set_tag(vafx, tag, tag + ".af")
            if other:                                    # its creature's footsteps / whooshes are not ours
                own_afx = af_writer.drop_audios(own_afx)
            # a clip of the translated Skyrim graph keeps what that graph hears from it: its animation's annotations
            # that name a graph event (FlapThrustBegin ...) and the graph's own triggers on it (FeatherBegin,
            # BeginLand, HoverIdle ... in hkbClipTriggerArrays; skyrim_graph)
            sg_trig = (sg or {}).get("clip_triggers", {}).get(tag)
            lt, lq, rt, rq, moving, _v, _stem, events = prepared(key, src_clip, own_afx,
                                                                 (sg or {}).get("graph_events", ()) if sg_trig is not None
                                                                 else (), tag in (sg or {}).get("mirrored", ()))
            if sg_trig:
                events = list(events) + clip_trigger_events(sg_trig, (len(lt) - 1) / 30.0)
            if sg_trig is not None:                      # registered by creature_tables when the game lacks them
                sent = rep["skyrim_graph"].setdefault("sent_events", {})
                spelled = {n.lower(): n for n in sg["graph_events"]}
                for e in events:
                    name = spelled.get(e["text"].strip().lower())
                    if name:
                        sent[name] = sent.get(name, 0) + 1
            turn = p.own_turns.get(tag)
            if turn is not None:                         # one turn clip at another angle (rootmotion.scale_turn)
                if not moving:
                    raise ValueError(f"{p.name}: own clip {tag}: {sky_clip} has no root motion to turn by {turn}")
                rt, rq = rootmotion.scale_turn(rt, rq, turn)
                lt[:, 0], lq[:, 0] = rt, rq
            vaf = agx.read_descriptor(vafx)["filename"]
            vaf_key = posixpath.dirname(key) + "/" + vaf.lower() if vaf else None
            vframes = af_writer.af_frames(sf_read(vaf_key) if vaf_key in index else None)
            own_afx = with_flight_event(own_afx, src_clip, entry, rep, graph_plays=sg_trig is not None)
            if sg_trig is not None and flight_event_of(src_clip, entry):
                timed_tags.append(tag)     # a flight state's clip: in the offsets table without the event copy
            r = af_writer.write(a.calumi, anim_out, tag, cr.names, cr.parents, cr.t, cr.q, lt, lq, rig_path=rig_file,
                                rig_name=rig_name, like_afx=own_afx,
                                like_last=None if vframes is None else vframes - 1, file_name=tag,
                                omit=() if moving else (creature.ROOT,), events=events or None)
            if moving:
                rootmotion.patch_header(os.path.join(anim_out, tag + ".af"), rt[-1], rq[-1])
            roots[tag.lower()] = (rt, rq) if moving else None
            if sg_trig is not None:                      # af_writer keeps only the events it maps; these go in as named
                spelled = {n.lower(): n for n in sg["graph_events"]}
                path = os.path.join(anim_out, tag + ".afx")
                with open(path, "rb") as fh:
                    afx = fh.read()
                # the mapped ones (HitFrame ...) af_writer re-times only where the template descriptor has them: the
                # dragon's bites copy idle_flavor01's, which has none, so Skyrim's HitFrame was lost and Starfield's
                # attack picker found no hit time (run 85). Added here when the descriptor lacks that event
                afx = graph_clip_events_into(afx, events, spelled, r["frames"])
                if tag in sg["sync_tags"]:
                    afx = foot_sync_marks(afx, r["frames"])
                if a.skyrim_shouts:                      # Skyrim's voice-cast moment releases Starfield's cast too
                    from fo4sf import creature_spells
                    kept = [(min(int(round(e["time"] * 30)), r["frames"] - 1), e["text"].strip()) for e in events]
                    for f, name in creature_spells.fire_event_aliases(kept):
                        afx = af_writer.add_event(afx, f, name)
                        rep.setdefault("cast_release_events", []).append(f"{tag} frame {f}")
                with open(path, "wb") as fh:
                    fh.write(afx)
            for ext in (".af", ".afx"):
                with open(os.path.join(anim_out, tag + ext), "rb") as fh:
                    put(dest["anims"] + tag + ext, fh.read())
            rep["own_clips"].append({"tag": tag, "like": like, "skyrim": src_clip, "frames": r["frames"],
                                     **({"mirrored": True} if tag in (sg or {}).get("mirrored", ()) else {}),
                                     "turn_deg": round(rootmotion.yaw_degrees(rq[-1]), 1) if moving else None,
                                     "events": sorted({(int(round(e["time"] * 30)), e["text"]) for e in events})
                                     or None})
        # tags only a graph behind a rig input plays: creature_tables adds their lines (after a Creation Kit run, which
        # skips them, animinfo_add_clips.py does)
        rep["table_clips"] = {"folder": dest["anims"][len("meshes/"):].strip("/").replace("/", "\\"),
                              "clips": [t for t, _l, _c in own]}
        if timed_tags:
            # the clips of Skyrim's flight states, listed in the animation offsets table with their travel and timing
            # (animtables.retarget_set `timed`): Starfield's landing / hover path builders read them there. They used
            # to qualify by the flight event copied onto them; without the copy (with_flight_event) they are named
            # here, or the table loses them and no landing path is built (run 62, 2026-12-19)
            rep["table_clips"]["timed"] = timed_tags
    if sg:
        from fo4sf import skyrim_expressions as SX
        # Skyrim's turn rule keeps turning for its turn clips' length (skyrim_expressions.with_turn_hold): the longest
        # clip turnLeft / turnRight start (animeventinfo.event_clips)
        frames = {c["tag"].lower(): c["frames"] for c in rep.get("own_clips") or []}
        turn = [sg["event_clips"].get(e) for e in ("turnLeft", "turnRight")]
        secs = max([(frames[c.lower()] - 1) / 30.0 for c in turn if c and c.lower() in frames] or [0.0])
        program_text = SX.with_turn_hold(program_text, secs)
        rep["turn_hold"] = {"clips": [c for c in turn if c], "seconds": round(secs, 3),
                            "written": "S2S_HoldTurn" in program_text}
        if sg["program_needed"] or log:
            put(BEHAVIOR_DIR + p.edid_prefix + "Race.txt", program_text.encode("utf-8"))
    if p.breath and a.own_race:
        rep["breath"] = breath_clip(p, cr, sk, sk_desc, sky, clips_by_stem, sf_read, put, dest, anim_out, a.calumi,
                                    rig_file, rig_name)
        tc = rep.setdefault("table_clips", {"folder": dest["anims"][len("meshes/"):].strip("/").replace("/", "\\"),
                                            "clips": []})
        tc["clips"].append(p.breath["tag"])
    modes = getattr(a, "own_graph_modes", None) or {}
    if p.rig_graph and a.own_race and p.name not in modes:
        rig_graph(p, sf_read, put, rep, flight_trees(p, a.skyrim_data)
                  if p.rig_graph.get("states") or sg else None, sg,
                  shared_read(out, getattr(a, "reuse", "")) if sg and sg["complete"] else None)
    if p.name in modes:
        own_graphs(p, sf_read, put, rep, getattr(a, "graph_test_swap", None) or None, modes[p.name],
                   getattr(a, "embed_tag", None) or EMBED_TEST_TAG)
    if a.own_race:
        stand_in_clips(p, t, out, dest, sf_read, sf_names, put, rep, roots)
    return rep


def stand_in_clips(p: CP.Profile, t, out: str, dest: dict, sf_read, sf_names, put, rep: dict, roots: dict):
    """Every clip tag the creature's graphs can reach (fo4sf.graph_tags) answers to a clip: a tag the creature has no
    clip for gets the creature's nearest clip of the same kind under its name (a copy of that clip's .af, its .afx with
    the new tag). A branch whose tag has no clip plays nothing and never sends its way out: the dragon froze in the
    air in Creature_Flinches, whose Flinch_* tags FlyerA has no clips for (verified 2026-12-15, `sae FlinchEnd` freed
    it). Reports "stand_in_clips" {tag: tag it borrows} and "tags_without_clip" (no clip of that kind either)."""
    import xml.etree.ElementTree as ET
    from fo4sf import af_writer, agx, graph_fork, graph_tags

    def ours(rel):
        return os.path.join(out, *rel.replace("\\", "/").split("/"))

    def read_graph(name):
        rel = graph_fork.key_of(name)
        if rel in rep["written"] and os.path.isfile(ours(rel)):
            with open(ours(rel), "rb") as fh:
                return fh.read()
        return sf_read(rel) if rel in sf_names else None
    written = [posixpath.splitext(posixpath.basename(r))[0] for r in rep["written"]
               if r.lower().startswith(graph_fork.GRAPH_DIR) and r.lower().endswith(".agx")]
    tags, enum, seen = graph_tags.reachable(list(t.graph_chain) + written, read_graph)
    folder = dest["anims"]
    have = {}
    for rel in rep["written"]:
        if rel.startswith(folder) and rel.lower().endswith(".afx") and "/" not in rel[len(folder):]:
            with open(ours(rel), "rb") as fh:
                try:
                    tag = agx.read_descriptor(fh.read())["tag"]
                except ET.ParseError:                # not a descriptor (a test's stand-in bytes): no tag
                    continue
            if tag:
                have[tag] = posixpath.splitext(rel[len(folder):])[0]
    picks, none = graph_tags.stand_ins(tags, enum, have)
    stems = {v.lower() for v in have.values()}
    files = {}
    for tag, like in sorted(picks.items()):
        stem = have[like]
        # a clip is found by its tag, not its file name: a file the creature has under that name (FlyerA's
        # CriticalHit_Head.afx says <tag>CriticalHit</tag>) stays, the stand-in gets a name of its own
        name = tag if tag.lower() not in stems else "S2S_" + tag
        with open(ours(folder + stem + ".afx"), "rb") as fh:
            afx = af_writer.set_tag(fh.read(), tag, name + ".af")
        with open(ours(folder + stem + ".af"), "rb") as fh:
            af = fh.read()
        put(folder + name + ".af", af)
        put(folder + name + ".afx", afx)
        roots[name.lower()] = roots.get(stem.lower())
        files[tag] = name
    rep["stand_in_clips"] = dict(sorted(picks.items()))
    rep["stand_in_files"] = {t: n for t, n in sorted(files.items()) if t != n}
    rep["tags_without_clip"] = none
    rep["graphs_scanned"] = seen


def breath_clip(p: CP.Profile, cr, sk, sk_desc, sky, clips_by_stem, sf_read, put, dest, anim_out, calumi, rig_file,
                rig_name) -> dict:
    """Skyrim's breath as Starfield's ranged mouth clip (p.breath, creature_profile.BREATH_KEYS): the inhale then the
    exhale (a 6-frame blend between them, Skyrim's BTE_Shout_InhaleToExhale is 0.2 s) on the neck branch alone
    (creature.neck_bones), as an additive layer over the flight cycle (creature.additive_layer), so the wings and body
    keep flying as in Skyrim, where the neck state machine plays the shout over the cruise / hover blend. Its
    descriptor is the vanilla ranged clip's (b["like"]), its sounds dropped, flag Additive, and WeaponFire (payload 5,
    the mouth slot's) at the exhale's cast annotation, then every every_s while the flame lasts (stream_s; Skyrim's
    VoiceDragonFire01 is a 2.4 s concentration spell). Verified 2026-12-14: the vanilla Creature_Flying graph plays
    FireSingle_Mouth1 through its RangedCombatBlend (FireSingleStart_Mouth1 .. WeaponFireEnd), which also plays head-only
    additive flinches; that the weapon fires once per WeaponFire: supported hypothesis."""
    from fo4sf import af_writer, creature, retarget, skyrimhkx
    b = p.breath
    suffixes = [x for x in p.skyrim.get("suffixes", "").split(",") if x]

    def load(stem):
        src = CP.pick_clip(clips_by_stem, [stem], suffixes)
        if src is None:
            raise ValueError(f"{p.name}: breath: Skyrim has no {stem}.hkx")
        clip = retarget.resample(skyrimhkx.decode_clip(sky._read(src), sk_desc["bones"]))
        return src, clip, creature.clip_locals(clip, sk, cr)[1]

    (si, _c, qi), (se, ce, qe), (sb, _c2, qb) = load(b["inhale"]), load(b["exhale"]), load(b["base"])
    bones = creature.neck_bones(cr)
    if not bones:
        raise ValueError(f"{p.name}: breath: the rig has no neck")
    layer = breath_layer(qi, qe)
    lt, lq = creature.additive_layer(cr, layer, qb, bones)
    fire = next((x["time"] for x in ce.get("annotations") or () if x["text"].strip().lower() == b["fire_event"].lower()),
                None)
    if fire is None:
        raise ValueError(f"{p.name}: breath: {se} has no {b['fire_event']}")
    frames = fire_frames(len(qi), fire, b["stream_s"], b["every_s"], len(layer))
    folder, stem = b["like"].split("/")
    vafx = sf_read(f"meshes/actors/{folder}/animations/{stem}.afx")
    afx = af_writer.drop_events(af_writer.drop_audios(af_writer.set_tag(vafx, b["tag"], b["tag"] + ".af")), "WeaponFire")
    afx = af_writer.add_flags(afx, ["Additive"])
    for f in frames:
        afx = af_writer.add_event(afx, f, "WeaponFire", "5")
    r = af_writer.write(calumi, anim_out, b["tag"], cr.names, cr.parents, cr.t, cr.q, lt, lq, rig_path=rig_file,
                        rig_name=rig_name, like_afx=afx, like_last=len(layer) - 1, file_name=b["tag"],
                        omit=(creature.ROOT,))
    for ext in (".af", ".afx"):
        with open(os.path.join(anim_out, b["tag"] + ext), "rb") as fh:
            put(dest["anims"] + b["tag"] + ext, fh.read())
    return {"tag": b["tag"], "skyrim": [si, se], "base": sb, "frames": r["frames"], "bones": bones,
            "weapon_fire_frames": frames}


def breath_layer(qi, qe, blend: int = 6):
    """The inhale's rotations then the exhale's, the exhale's first `blend` frames eased in from the inhale's last pose
    (normalised lerp, signs aligned)."""
    qi, qe = np.asarray(qi, float), np.asarray(qe, float).copy()
    n = min(blend, len(qe))
    for k in range(n):
        w = (k + 1) / (n + 1)
        a = qi[-1].copy()
        a[np.sum(a * qe[k], -1) < 0] *= -1
        m = (1 - w) * a + w * qe[k]
        qe[k] = m / np.linalg.norm(m, axis=-1, keepdims=True)
    return np.concatenate([qi, qe])


def fire_frames(inhale_frames: int, fire_s: float, stream_s: float, every_s: float, total: int, fps: float = 30.0):
    """WeaponFire frames: the cast (inhale_frames + fire_s), then every every_s while stream_s lasts, all inside the
    clip (frames 0 .. total - 1)."""
    start = inhale_frames + int(round(fire_s * fps))
    out = [start + int(round(k * every_s * fps)) for k in range(int(stream_s / every_s + 1e-9) + 1)]
    out = sorted({f for f in out if f < total})
    if not out:
        raise ValueError(f"the cast at frame {start} lies past the clip's {total} frames")
    return out


# Skyrim annotations an attack's descriptor takes from the clip (af_writer.map_events -> HitFrame, PreHitFrame,
# WeaponSwing; retime_descriptor puts them in place of the vanilla descriptor's, which were only scaled to our length:
# the wolf's Attack1 hits at 0.433 s, frame 13 of 26, where the scaled vanilla HitFrame fell on 9). Others (footsteps,
# Skyrim's sound events NPCWolfAttackA ...) are left out until their Starfield counterpart is known.
COMBAT_EVENTS = ("hitframe", "prehitframe", "weaponswing")


def combat_events(annotations, also=()):
    """The annotations ({"time", "text"}) that are COMBAT_EVENTS or name one of `also` (case-insensitive)."""
    keep = set(COMBAT_EVENTS) | {x.lower() for x in also}
    return [a for a in annotations or () if a["text"].strip().lower() in keep]


def graph_clip_events(names) -> list:
    """Of a Skyrim graph's events, the ones a clip of ours carries: not the partner's ("2_...") or the sound ones
    ("SoundPlay.X", "2_SoundPlay.X"), which name no graph event here."""
    return sorted(n for n in names if n and not n.startswith("2_") and "." not in n)


def clip_trigger_events(triggers, seconds: float) -> list:
    """A Skyrim clip generator's triggers ({"time", "text", "relative_to_end"}) as clip events ({"time", "text"}) on a
    clip of `seconds`: a time relative to the end counts back from it; times are clamped to the clip."""
    out = []
    for t in triggers:
        at = seconds + t["time"] if t["relative_to_end"] else t["time"]
        out.append({"time": round(min(max(at, 0.0), seconds), 4), "text": t["text"]})
    return out


def combat_styles(profiles, starfield_data: str, skyrim_data: str) -> dict:
    """{creature: (Starfield CSTY record, Skyrim's CSFL bytes, object index)} for the profiles with a combat_style."""
    from fo4sf import sfplugin
    want = [p for p in profiles if p.combat_style]
    if not want:
        return {}
    by = {}
    from fo4sf import skyrimload
    for side, recs in (("template", sfplugin.records(os.path.join(starfield_data, "Starfield.esm"), [b"CSTY"])),
                       ("skyrim", skyrimload.vanilla_records(skyrim_data, [b"CSTY"]))):
        by[side] = {sfplugin.edid(r[2]).lower(): r for r in recs}
    out = {}
    for p in want:
        for side, name in p.combat_style.items():
            if name.lower() not in by[side]:
                raise ValueError(f"{p.name}: no combat style {name} ({side})")
        sky = by["skyrim"][p.combat_style["skyrim"].lower()]
        csfl = next((bytes(d) for s, d in sky[2] if s == b"CSFL"), None)
        if csfl is None:
            raise ValueError(f"{p.name}: Skyrim's {p.combat_style['skyrim']} has no flight section")
        out[p.name] = (by["template"][p.combat_style["template"].lower()], csfl, p.style_object())
    return out


def flying_races(profiles, skyrim_data: str) -> set:
    """The profiles whose Skyrim race has the Flies flag (creature_race.skyrim_flies): their race gets Starfield's
    (creature_race.set_flies)."""
    from fo4sf import creature_race, sfplugin, skyrimload
    want = {p.name: p.skyrim.get("race", "").lower() for p in profiles if p.skyrim.get("race")}
    if not want or not skyrim_data:
        return set()
    races = {sfplugin.edid(r[2]).lower(): r for r in skyrimload.vanilla_records(skyrim_data, [b"RACE"])}
    return {name for name, race in want.items() if race in races and creature_race.skyrim_flies(
        next((bytes(d) for s, d in races[race][2] if s == b"DATA"), b""))}


def flight_radii(profiles, skyrim_data: str) -> dict:
    """{creature: flight radius in metres} for the profiles whose Skyrim race has one (creature_race.set_flight_radius;
    only Skyrim's dragon races do)."""
    from fo4sf import creature_race, sfplugin, skyrimload
    want = {p.name: p.skyrim.get("race", "").lower() for p in profiles if p.skyrim.get("race")}
    if not want or not skyrim_data:
        return {}
    races = {sfplugin.edid(r[2]).lower(): r for r in skyrimload.vanilla_records(skyrim_data, [b"RACE"])}
    out = {}
    for name, race in want.items():
        rec = races.get(race)
        data = next((bytes(d) for s, d in rec[2] if s == b"DATA"), b"") if rec else b""
        r = creature_race.skyrim_flight_radius(data)
        if r is not None:
            out[name] = r
    return out


def movement_name(graph: bytes) -> str:
    """The name a creature graph reports its usual movement type by (Starfield finds the MOVT with that MNAM): the state
    of value 0 in its "iState Name" sheet (Creature_NonStrafing: CreatureNonStrafingDefault), or ""."""
    m = re.search(r"<header>iState Name</header>.*?</property_sheet>", graph.decode("utf-8"), re.S)
    rows = re.findall(r"<value>([^<]+)</value> </prop>\s*<prop> <type>0</type> <value>(-?\d+)</value>",
                      m.group(0) if m else "")
    return next((name for name, v in rows if v == "0"), "")


def skyrim_movement_name(b: dict) -> str:
    """The movement type a Skyrim creature's graph starts in: Skyrim looks a MOVT up by its MNAM, which the graph names
    in a variable iState_<MNAM> holding that type's number, the usual one the number iState starts at (all 58 creature
    root graphs have them, read 2026-12-21; the troll's: iState_TrollDefault). "" without one."""
    start = dict(zip(b["variables"], b.get("initial_values") or []))
    return next((v[len("iState_"):] for v in b["variables"]
                 if v.startswith("iState_") and start.get(v, 0) == start.get("iState", 0)), "")


def ground_movement(profiles, reps: dict, starfield_data: str, skyrim_data: str) -> dict:
    """{creature: CreatureRecords.movement} for the ground creatures on their own Skyrim graph: Skyrim's walk and run
    speeds (creature_race.ground_speeds) for the movement type their graph reports. Skyrim's are those of the type its
    own graph names, else of the race's WKMV / RNMV (18 of our 42 animals' races, the troll's too, have none). The others
    keep the template's speeds: their clips fill the template's slots."""
    from fo4sf import creature_race, sfplugin, skyrimload
    want = {}
    for p in profiles:
        sg = reps.get(p.name, {}).get("skyrim_graph") or {}
        if sg.get("movement_name"):
            want[p.name] = ((p.skyrim.get("race") or "").lower(), (sg.get("skyrim_movement") or "").lower(),
                            sg["movement_name"].lower())
    if not want:
        return {}
    sky = {sfplugin.edid(r[2]).lower(): r for r in skyrimload.vanilla_records(skyrim_data, [b"RACE"])}

    def field(r, sig):
        return next((bytes(d) for s, d in r[2] if s == sig), b"")

    def mnam(r):
        return field(r, b"MNAM").split(b"\0", 1)[0].decode("latin-1").lower()

    movt, named, by_name = {}, {}, {}
    for r in skyrimload.vanilla_records(skyrim_data, [b"MOVT"]):
        movt[r[3]] = named[mnam(r)] = field(r, b"SPED")
    for r in sfplugin.records(os.path.join(starfield_data, "Starfield.esm"), [b"MOVT"]):
        by_name.setdefault(mnam(r), []).append(r)
    out = {}
    for name, (race, sky_type, graph_type) in want.items():
        speeds = creature_race.skyrim_ground_speeds(named.get(sky_type, b""))
        if not speeds and race in sky:
            ids = {s: struct.unpack("<I", bytes(d))[0] for s, d in sky[race][2]
                   if s in (b"WKMV", b"RNMV") and len(d) == 4}
            speeds = creature_race.skyrim_ground_speeds(movt.get(ids.get(b"WKMV"), b""),
                                                        movt.get(ids.get(b"RNMV"), b""))
        if speeds and by_name.get(graph_type):
            out[name] = [(r, speeds) for r in by_name[graph_type]]
        else:
            why = f"Starfield has no movement type {graph_type}" if speeds else "Skyrim has no walking speed for it"
            reps[name].setdefault("notes", []).append("Skyrim's speeds not set: " + why)
    return out


def movement_types(profiles, races: dict, starfield_data: str, skyrim_data: str) -> dict:
    """{creature: CreatureRecords.movement} for the profiles whose Skyrim race flies (creature_race.skyrim_flies): each
    movement type the template race names (WKMV, FLMV ...) gets this race's own speeds, run = the cruise of Skyrim's
    flying type (FLMV; the dragon's Dragon_Flying_MT: 28.6 m/s). One table for air and ground: Starfield picks the type
    by the graph's name (FlyerADefault for every FlyerA race), so the race's separate walking type would not be asked.
    races: {creature: the template RACE record}."""
    from fo4sf import creature_race, sfplugin, skyrimload
    want = {p.name: p for p in profiles if p.skyrim.get("race") and p.name in races}
    if not want or not skyrim_data:
        return {}
    sky_races = {sfplugin.edid(r[2]).lower(): r for r in skyrimload.vanilla_records(skyrim_data, [b"RACE"])}
    sky_movt = None
    sf_movt = None
    out = {}
    for name, p in want.items():
        sky = sky_races.get(p.skyrim["race"].lower())
        data = next((bytes(d) for s, d in sky[2] if s == b"DATA"), b"") if sky else b""
        if not creature_race.skyrim_flies(data):
            continue
        if sky_movt is None:
            sky_movt = {r[3]: r for r in skyrimload.vanilla_records(skyrim_data, [b"MOVT"])}
            sf_movt = {r[3]: r for r in sfplugin.records(os.path.join(starfield_data, "Starfield.esm"), [b"MOVT"])}
        fly = next((struct.unpack("<I", bytes(d))[0] for s, d in sky[2] if s == creature_race.SKYRIM_FLYING_SIG), None)
        mt = sky_movt.get(fly)
        cruise = creature_race.skyrim_cruise(next((bytes(d) for s, d in mt[2] if s == b"SPED"), b"")) if mt else None
        if cruise is None:
            continue
        ours = sorted({struct.unpack("<I", bytes(d))[0] for s, d in races[name][2] if s in creature_race.MOVEMENT_SIGS})
        entries = [(sf_movt[f], cruise) for f in ours if f in sf_movt]
        if entries:
            out[name] = entries
    return out


def wild_fields(profiles, starfield_data: str) -> dict:
    """{creature: creature_race.set_wild's fields} for the profiles with a `wild` kind (creature_profile.WILD)."""
    from fo4sf import sfplugin
    want = [p for p in profiles if p.wild]
    if not want:
        return {}
    kinds = {p.wild: CP.WILD[p.wild] for p in want}
    npcs = {w.reaction.lower() for w in kinds.values() if w.reaction}
    by, radii = {}, {}
    for typ, _h, subs, fid in sfplugin.records(os.path.join(starfield_data, "Starfield.esm"),
                                               [b"KYWD", b"CSTY", b"FLST", b"CLAS", b"NPC_"]):
        e = (sfplugin.edid(subs) or "").lower()
        if typ != b"NPC_":
            by[typ, e] = fid
        elif e in npcs:
            radii[e] = next((bytes(d) for s, d in subs if s == b"RDSA"), None)

    def fid(typ, name):
        if (typ, name.lower()) not in by:
            raise ValueError(f"Starfield.esm has no {typ.decode()} {name}")
        return by[typ, name.lower()]
    out = {}
    for k, w in kinds.items():
        if w.reaction and not radii.get(w.reaction.lower()):
            raise ValueError(f"Starfield.esm has no reaction radii {w.reaction}")
        out[k] = {"combat": fid(b"FLST", CP.WILD_COMBAT), "default": fid(b"FLST", CP.WILD_DEFAULT),
                  "class": fid(b"CLAS", CP.WILD_CLASS), "keyword": fid(b"KYWD", w.keyword),
                  "style": fid(b"CSTY", w.style) if w.style else None,
                  "reaction": radii[w.reaction.lower()] if w.reaction else None}
    # a combat style of its own (the dragon's) stays
    return {p.name: dict(out[p.wild], style=None) if p.combat_style else out[p.wild] for p in want}


def reused_reports(folder: str, profiles) -> dict:
    """{creature: its report} from an earlier build in `folder` (creature_build.<name>.json, or creature_build.json
    for a one-creature build), for the profiles given; a creature that build left out is left out here too."""
    out = {}
    for p in profiles:
        for fn in (f"creature_build.{p.name}.json", "creature_build.json"):
            path = os.path.join(folder, fn)
            if os.path.isfile(path):
                with open(path) as fh:
                    r = json.load(fh)
                if fn == "creature_build.json" and r.get("creature", p.name) != p.name:
                    continue
                out[p.name] = r
                break
    return out


def drop_breath_weapons(ranged: dict, attacks: dict, shouts: dict, weapon_ids: dict) -> list:
    """For each creature whose breath is Skyrim's shout (shouts): no breath weapon in its inventory (ranged[name]
    items emptied) and no weapon / ammo copies of it among its attack records (attacks[name]; weapon_ids[name]: the
    copies' FormIDs). Skyrim's dragon carries nothing: its breath is a shout only and its bite the race's unarmed attack
    (Skyrim.esm: the dragon NPC has no CNTO). Run 84: landed 1 - 8 m from the player, the AI fired the weapon copy
    (FireSingleStart_Mouth1, refused by the graph) and never asked for the bite. The breath projectile copy stays (the
    spell fires it). Returns the creatures changed. Changes the dicts in place."""
    done = []
    for name in shouts:
        changed = False
        if name in ranged and ranged[name].get("items"):
            ranged[name] = dict(ranged[name], items=[])
            changed = True
        at = attacks.get(name)
        drop = set(weapon_ids.get(name, ()))
        if at and drop:
            from fo4sf import sfplugin
            gone = [r for r in at["records"] if r[3] in drop]
            if gone:
                at["records"] = [r for r in at["records"] if r[3] not in drop]
                for r in gone:
                    at["changes"].pop(sfplugin.edid(r[2]), None)
                at["items"] = []
                changed = True
        if changed:
            done.append(name)
    return done


def plugin_entries(profiles, starfield_data: str, reps: dict, skyrim_data: str = "", skyrim_attacks: bool = False,
                   skyrim_shouts: bool = False, breath_weapon: bool = False):
    """S2SCreatures.esm bytes and report for the built creatures (creature_race.build_plugin_multi).
    skyrim_attacks: the creatures' own attack records at Skyrim's ranges (attack_entries). Off by default since
    2026-12-20: with the dragon's breath at Skyrim's 28.6 m the AI tries to draw it in flight, its combat movement
    waits for the draw and no flight step runs (runs 72 / 73, docs/spikes/dragon-expected-behaviour.md); back on once
    a flyer can finish that draw.
    skyrim_shouts: the creatures' breath as the spell Skyrim casts (shout_entries) instead of a weapon; then the
    creature carries no breath weapon (drop_breath_weapons) unless breath_weapon."""
    from fo4sf import creature_race, sfplugin
    esm = os.path.join(starfield_data, "Starfield.esm")
    by_type = {}
    for r in sfplugin.records(esm, [b"RACE", b"ARMO", b"ARMA", b"NPC_"] + ([b"FACT"] if any(
            p.factions for p in profiles) else [])):
        by_type.setdefault(r[0], []).append(r)
    fact = {sfplugin.edid(r[2]).lower(): r[3] for r in by_type.get(b"FACT", [])}
    entries = []
    styles = combat_styles(profiles, starfield_data, skyrim_data)
    ranged = ranged_entries(profiles, starfield_data, reps)
    wild = wild_fields(profiles, starfield_data)
    radii = flight_radii(profiles, skyrim_data)
    flying = flying_races(profiles, skyrim_data)
    chains = {p.name: creature_race.find_chain(by_type, CP.TEMPLATES[p.template].race, CP.TEMPLATES[p.template].npc)
              for p in profiles}
    moves = movement_types(profiles, {n: c[0] for n, c in chains.items()}, starfield_data, skyrim_data)
    moves = dict(ground_movement(profiles, reps, starfield_data, skyrim_data), **moves)
    attacks = attack_entries(profiles, starfield_data, skyrim_data,
                             {n: c[0] for n, c in chains.items()}) if skyrim_attacks else {}
    melee = melee_entries(profiles, skyrim_data, attacks, reps) if skyrim_attacks else {}
    for name, at in attacks.items():
        if at.get("items") and name in ranged:
            ranged[name] = dict(ranged[name], items=at["items"])
    shouts = shout_entries(profiles, starfield_data, skyrim_data, reps,
                           {n: c[0] for n, c in chains.items()}) if skyrim_shouts else {}
    if shouts and not breath_weapon:
        from fo4sf import creature_weapons as CW
        ids = {p.name: (CW.form_ids(p.form_slot)["weapon"], CW.form_ids(p.form_slot)["ammo"]) for p in profiles}
        for name in drop_breath_weapons(ranged, attacks, shouts, ids):
            reps.setdefault(name, {}).setdefault("notes", []).append(
                "no breath weapon carried: the breath is Skyrim's shout (as Skyrim's dragon, which carries nothing)")
    for p in profiles:
        t = CP.TEMPLATES[p.template]
        race, skin, addon, npc = chains[p.name]
        mod2 = next((bytes(d).split(b"\0", 1)[0].decode("latin-1") for s, d in addon[2] if s == b"MOD2"), "")
        if ("meshes/" + mod2.replace("\\", "/")).lower() != t.model:
            reps[p.name]["notes"].append(f"the template skin's model {mod2} is not {t.model}: the race would point "
                                         "at a body this build did not write")
        missing = [f for f in p.factions or () if f.lower() not in fact]
        if missing:
            raise ValueError(f"{p.name}: factions not in Starfield.esm: {missing}")
        entries.append(creature_race.CreatureRecords(
            race, skin, addon, npc, t.plugin_prefix, p.plugin_folder, p.display, p.edid_prefix, p.form_objects(),
            ai={CP.AI_FIELDS[k]: v for k, v in p.ai.items()},
            factions=None if p.factions is None else [fact[f.lower()] for f in p.factions],
            graphs=reps[p.name].get("graph_paths"), style=styles.get(p.name), height=p.height,
            bound=reps[p.name].get("bound_m"), wild=wild.get(p.name), ranged=ranged.get(p.name),
            flight_radius=radii.get(p.name), movement=moves.get(p.name, ()),
            unarmed=attacks.get(p.name, {}).get("unarmed"), flies=p.name in flying,
            shouts=shouts.get(p.name, {}).get("race"), melee=melee.get(p.name)))
    idles = idle_records(profiles, starfield_data, skyrim_data, reps)
    weapons = [r for at in attacks.values() for r in at["records"]]
    have = {r[3]: r for r in weapons}
    for sh in shouts.values():                  # the breath projectile is the same copy as the weapon's
        for r in sh["records"]:
            if r[3] in have and have[r[3]] != r:
                raise ValueError(f"{sfplugin.edid(r[2])}: FormID {r[3]:08X} holds two different records")
            if r[3] not in have:
                weapons.append(r)
                have[r[3]] = r
    data, rep = creature_race.build_plugin_multi(entries, sfplugin.header_info(esm), extra=idles + weapons)
    for at in list(attacks.values()) + list(shouts.values()):
        rep["changes"].update(at["changes"])
    return data, rep


def shout_entries(profiles, starfield_data: str, skyrim_data: str, reps: dict, races: dict) -> dict:
    """{creature: {records, race, changes}} for the creatures whose Skyrim race breathes (skyrim_breath.read): the
    breath as the spell Skyrim's AI casts (fo4sf.creature_spells) - the breath projectile at Skyrim's range, a copy of
    the Starborn power AIPower_ParticleBeam and its effect firing it, our idle under ActionArtifactPower sending the
    graph Skyrim's shoutStart (with the vanilla CastTarget idle re-linked after it), and for the race (CreatureRecords
    shouts) the spell, the Voice slot's parent and Skyrim's combat style weights. races: {creature: template RACE}."""
    from fo4sf import creature_spells as CS, creature_weapons as CW, sfplugin, skyrim_breath
    want = [p for p in profiles if p.breath and p.skyrim.get("race") and p.name in races]
    if not want or not skyrim_data:
        return {}
    esm = os.path.join(starfield_data, "Starfield.esm")
    sf = {r[3]: r for r in sfplugin.records(esm, [b"WEAP", b"AMMO", b"PROJ", b"SPEL", b"MGEF", b"IDLE"])}
    spell = next(r for r in sf.values() if r[0] == b"SPEL" and sfplugin.edid(r[2]) == CS.TEMPLATE_SPELL)
    effect = sf[struct.unpack_from("<I", next(d for s, d in spell[2] if s == b"EFID"))[0]]
    cast_target = sf[CS.VANILLA_CAST_TARGET]
    idle_header = next(r[1] for r in sf.values() if r[0] == b"IDLE")
    from fo4sf import skyrimload
    sky_styles = {sfplugin.edid(r[2]).lower(): r for r in skyrimload.vanilla_records(skyrim_data, [b"CSTY"])}
    out = {}
    for p in want:
        br = skyrim_breath.read(skyrim_data, p.skyrim["race"])
        if not br or not br.get("range"):
            continue
        b = p.breath
        weapon = sf[int(str(b["weapon"]), 16) if not isinstance(b["weapon"], int) else b["weapon"]]
        ammo = sf[struct.unpack_from("<I", next(d for s, d in weapon[2] if s == b"WAM2"))[0]]
        proj = sf[struct.unpack_from("<I", next(d for s, d in ammo[2] if s == b"DNAM"))[0]]
        wf, sfids = CW.form_ids(p.form_slot), CS.form_ids(p.form_slot)
        prec, pch = CW.projectile_record(proj, br["range"], wf["projectile"], p.edid_prefix)
        recs, ch = CS.spell_records(spell, effect, wf["projectile"], sfids, p.edid_prefix, br.get("shout", ""))
        root = (reps.get(p.name, {}).get("flight_idles") or {}).get("root_graph")
        if not root:
            raise ValueError(f"{p.name}: shouts: no root graph to file the cast idle under")
        race_fid = sfplugin.new_form_id(p.form_objects()[0])
        irecs, ich = CS.cast_idles(cast_target, idle_header, sfids["idle"], p.edid_prefix, root, race_fid)
        weights = None
        sky = sky_styles.get((p.combat_style or {}).get("skyrim", "").lower())
        csgd = next((bytes(d) for s, d in sky[2] if s == b"CSGD"), b"") if sky else b""
        if len(csgd) >= 36:
            weights = list(struct.unpack_from("<6f", csgd, 12))
        records = [prec] + recs + irecs
        changes = {sfplugin.edid(prec[2]): [pch]}
        for r, c in zip(recs + irecs[:1], ch + ich):
            changes[sfplugin.edid(r[2])] = [c]
        changes[sfplugin.edid(irecs[1][2])] = [f"previous sibling -> {sfids['idle']:08X} (ours first)"]
        out[p.name] = {"records": records, "changes": changes,
                       "race": {"spells": [sfids["spell"]], "slot": CS.ALT_ATTACK_SLOT2, "weights": weights}}
        reps.setdefault(p.name, {})["shouts"] = {"spell": f"{sfids['spell']:08X}", "weights": weights,
                                                 "range_m": br["range"], "cast_idle_graph": root}
    return out


_SKYRIM_RACES = {}


def skyrim_race(skyrim_data: str, edid: str):
    """The Skyrim RACE record (type, header, subs, FormID) by EditorID (Skyrim.esm and its DLC, read once), or None."""
    if skyrim_data not in _SKYRIM_RACES:
        from fo4sf import sfplugin, skyrimload
        _SKYRIM_RACES[skyrim_data] = {sfplugin.edid(r[2]).lower(): r
                                      for r in skyrimload.vanilla_records(skyrim_data, [b"RACE"])}
    return _SKYRIM_RACES[skyrim_data].get((edid or "").lower())


def melee_events(skyrim_data: str, p) -> dict:
    """{Skyrim attack event: the name the race's attack data and the translated graph use} (creature_melee)."""
    from fo4sf import creature_melee
    race = skyrim_race(skyrim_data, p.skyrim.get("race", "")) if skyrim_data else None
    return creature_melee.event_names(creature_melee.skyrim_attacks(race[2])) if race else {}


def awaited_events(graphs) -> set:
    """Every event (lower case) a transition of these translated graphs waits for, in nested graphs too."""
    out = set()
    for g in graphs:
        out |= {(props.get("event") or "").lower() for _f, _t, props in g.get("links", ()) if props}
        out |= awaited_events(n["graph"] for n in g["nodes"] if n.get("graph"))
    return out - {""}


def melee_entries(profiles, skyrim_data: str, attacks: dict, reps: dict) -> dict:
    """{creature: race attack subrecords}: the Skyrim race's attacks (creature_melee) for a creature that plays
    Skyrim's own graph with its attack events renamed (rep["melee_clips"], set by rig_graph) and has its own unarmed
    weapon (attack_entries), whose equip slot the attacks use. Others keep the template's attacks.

    A race on its whole Skyrim graph (complete) gets only the attacks that graph plays: Skyrim's wolf lists four swings
    and its deer ten lunges no graph of theirs waits for, and an actor sent one would just stand. A chicken has none."""
    from fo4sf import creature_melee
    out = {}
    for p in profiles:
        mc = (reps.get(p.name) or {}).get("melee_clips")
        at = attacks.get(p.name) or {}
        race = skyrim_race(skyrim_data, p.skyrim.get("race", "")) if skyrim_data else None
        complete = bool(((reps.get(p.name) or {}).get("skyrim_graph") or {}).get("complete"))
        if not race or not (mc or complete):
            continue
        listed, clips = creature_melee.skyrim_attacks(race[2]), (mc or {"clips": {}})["clips"]
        unarmed = next((r for r in at.get("records", ()) if r[3] == at.get("unarmed")), None)
        if unarmed is None:
            reps[p.name].setdefault("notes", []).append("melee attacks: no unarmed weapon of ours, template's kept")
            continue
        subs, ch = creature_melee.attack_subs(
            [a for a in listed if not complete or creature_melee.starfield_event(a[1]) in clips],
            creature_melee.item_slot(unarmed[2]), as_shipped=complete)
        out[p.name] = subs
        no_clip = [e for e in (creature_melee.starfield_event(n) for _a, n in listed) if e not in clips]
        reps[p.name]["melee_attacks"] = {"attacks": ch, "no_clip": no_clip}
    return out


def attack_entries(profiles, starfield_data: str, skyrim_data: str, races: dict) -> dict:
    """{creature: {records, items, unarmed, changes}}: the creature's own attack records (fo4sf.creature_weapons) -
    for a breath with a Skyrim range (skyrim_breath.read), copies of its weapon / ammo / projectile at Skyrim's range
    (items: what its NPC carries instead of the vanilla ones); for a Skyrim race with an unarmed reach, a copy of the
    template race's unarmed weapon (UNWP) at Skyrim's reach (unarmed: its FormID). races: {creature: template RACE}."""
    from fo4sf import creature_weapons as CW, sfplugin, skyrim_breath, skyrimload
    want = [p for p in profiles if p.skyrim.get("race") and p.name in races]
    if not want or not skyrim_data:
        return {}
    esm = os.path.join(starfield_data, "Starfield.esm")
    sf = {r[3]: r for r in sfplugin.records(esm, [b"WEAP", b"AMMO", b"PROJ"])}
    sky = {sfplugin.edid(r[2]).lower(): r for r in skyrimload.vanilla_records(skyrim_data, [b"RACE"])}
    out = {}
    for p in want:
        fids = CW.form_ids(p.form_slot)
        at = {"records": [], "items": None, "unarmed": None, "changes": {}}
        b = p.breath or {}
        br = skyrim_breath.read(skyrim_data, p.skyrim["race"]) if b else None
        if b and br and br.get("range"):
            weapon = sf[int(str(b["weapon"]), 16) if not isinstance(b["weapon"], int) else b["weapon"]]
            ammo = sf[struct.unpack_from("<I", next(d for s, d in weapon[2] if s == b"WAM2"))[0]]
            proj = sf[struct.unpack_from("<I", next(d for s, d in ammo[2] if s == b"DNAM"))[0]]
            recs, ch = CW.ranged_records(weapon, ammo, proj, br["range"], fids, p.edid_prefix)
            at["records"] += recs
            at["items"] = [(fids["weapon"], 1), (fids["ammo"], 1)]
            for r, c in zip(recs, ch):
                at["changes"][sfplugin.edid(r[2])] = [c]
        race = sky.get(p.skyrim["race"].lower())
        reach = CW.skyrim_unarmed_reach(next((bytes(d) for s, d in race[2] if s == b"DATA"), b"")) if race else None
        unwp = next((struct.unpack_from("<I", d)[0] for s, d in races[p.name][2] if s == b"UNWP"), None)
        if reach and unwp in sf:
            dat2 = next((bytes(d) for s, d in races[p.name][2] if s == b"DAT2"), b"")
            height = (struct.unpack_from("<f", dat2)[0] if len(dat2) >= 4 else 1.0) * p.height
            rec, c = CW.unarmed_record(sf[unwp], reach, height, fids["unarmed"], p.edid_prefix)
            at["records"].append(rec)
            at["unarmed"] = fids["unarmed"]
            at["changes"][sfplugin.edid(rec[2])] = [c]
        if at["records"]:
            out[p.name] = at
    return out


def idle_records(profiles, starfield_data: str, skyrim_data: str, reps: dict) -> list:
    """IDLE records for the creatures whose graph switches flight states (rig_graph, rep["flight_idles"]): Skyrim's
    flight idle trees (flight_trees) as Starfield IDLEs under the same actions, naming the graph the race plays, only
    the idles whose events that graph handles, objects IDLE_OBJECTS + form_slot * IDLES_PER_CREATURE upwards; the
    record header is a vanilla IDLE's. Starfield.esm has no IDLE under the flight actions (docs/spikes/
    dragon-flight.md, "Why it hovers forever")."""
    from fo4sf import flight_idles, sfplugin
    want = [p for p in profiles if reps.get(p.name, {}).get("flight_idles")]
    if not want:
        return []
    header = next(h for _t, h, _s, _f in sfplugin.records(os.path.join(starfield_data, "Starfield.esm"), [b"IDLE"]))
    out = []
    for p in want:
        fi = reps[p.name]["flight_idles"]
        handled = [e for v in fi["events"].values() for e in v]
        # Skyrim's form lists the idles test (IsInList), so flight_idles.settle can work those conditions out; the
        # creature is built from a race, so it is none of Skyrim's own NPCs (own empty)
        lists = skyrim_lists(skyrim_data)
        recs, notes = flight_idles.records(flight_trees(p, skyrim_data), handled, fi["graph"], header,
                                           sfplugin.new_form_id(CP.IDLE_OBJECTS + p.form_slot * CP.IDLES_PER_CREATURE),
                                           p.edid_prefix + "_", lists=lists)
        if len(recs) > CP.IDLES_PER_CREATURE:
            raise ValueError(f"{p.name}: {len(recs)} flight idles, room for {CP.IDLES_PER_CREATURE}")
        if fi.get("root_graph"):     # the same trees under the root graph, where the flight path builders look
            more, notes2 = flight_idles.records(flight_trees(p, skyrim_data), handled, fi["root_graph"], header,
                                                recs[-1][3] + 1 if recs else sfplugin.new_form_id(
                                                    CP.IDLE_OBJECTS + p.form_slot * CP.IDLES_PER_CREATURE),
                                                p.edid_prefix + "_Root_", lists=lists)
            recs, notes = recs + more, notes + notes2
        fi["records"] = {sfplugin.edid(r[2]): f"{r[3]:08X}" for r in recs}
        if notes:
            reps[p.name].setdefault("notes", []).extend(notes)
        out += recs
    return out


def ranged_entries(profiles, starfield_data: str, reps: dict = None) -> dict:
    """{creature: creature_race.set_ranged's spec} for the profiles with a breath: its EQUP slot, the weapon and ammo
    (one each, as EncOctopedeA_Exocrawler_Small01Template carries them), whether melee stays, and the CSRA / CSLR of
    its ranged_style (cs_CCT_PrimaryRanged differs from the flanking styles only there, verified 2026-12-14), the weapon
    weights of its weights_style (CSGD floats 3 - 8: melee, magic, ranged, shout, unarmed, staff; the flanking and
    PrimaryRanged styles weigh ranged 0.2 against melee / unarmed 1, cs_CCT_Dueling_Balanced_Ranged_Only 0 0 10 0 0 0:
    with no melee attack data a melee-weighted creature closes in and never attacks, auto6 in game), and the slot's
    bone (ZNAM): the bone its ProjectileNode hangs on (reps[name]["projectile_node"]); the template's (FlyerA:
    C_Spine3) is not in a Skyrim rig."""
    from fo4sf import sfplugin
    want = [p for p in profiles if p.breath]
    if not want:
        return {}
    styles = {}
    if any(p.breath.get("ranged_style") or p.breath.get("weights_style") for p in want):
        styles = {sfplugin.edid(r[2]).lower(): r for r in sfplugin.records(
            os.path.join(starfield_data, "Starfield.esm"), [b"CSTY"])}
    out = {}
    for p in want:
        b = p.breath
        style = None
        if b.get("ranged_style"):
            r = styles.get(b["ranged_style"].lower())
            if r is None:
                raise ValueError(f"{p.name}: breath ranged_style {b['ranged_style']} is not in Starfield.esm")
            style = {s: bytes(d) for s, d in r[2] if s in (b"CSRA", b"CSLR")}
        weights = None
        if b.get("weights_style"):
            r = styles.get(b["weights_style"].lower())
            if r is None:
                raise ValueError(f"{p.name}: breath weights_style {b['weights_style']} is not in Starfield.esm")
            weights = struct.unpack_from("<6f", dict(r[2])[b"CSGD"], 12)
        out[p.name] = {"slot": b["slot"], "items": [(b["weapon"], 1), (b["ammo"], 1)], "melee": b["melee"],
                       "style": style, "weights": weights, "bone": (reps or {}).get(p.name, {}).get("projectile_node")}
    return out


_IDLE_TREES = {}
_LISTS = {}


def skyrim_lists(skyrim_data: str) -> dict:
    """{FLST FormID: [member FormIDs]} of Skyrim.esm and its DLC, read once."""
    from fo4sf import skyrimload
    esm = os.path.join(skyrim_data, "Skyrim.esm")
    if esm not in _LISTS:
        _LISTS[esm] = {fid: [int.from_bytes(bytes(d[:4]), "little") for sig, d in subs if sig == b"LNAM"]
                       for _t, _h, subs, fid in skyrimload.vanilla_records(skyrim_data, [b"FLST"])}
    return _LISTS[esm]


def flight_trees(p: CP.Profile, skyrim_data: str) -> list:
    """Skyrim's flight idle trees of the creature (flight_idles.read_trees, the ones filed under a graph in its Skyrim
    actor folder: the model's meshes\\actors\\<folder>\\), Skyrim.esm read once."""
    from fo4sf import flight_idles, sfplugin, skyrimload
    esm = os.path.join(skyrim_data, "Skyrim.esm")
    if esm not in _IDLE_TREES:
        _IDLE_TREES[esm] = flight_idles.read_trees(sfplugin.records(esm, [b"IDLE"]))
    parts = p.skyrim.get("model", "").replace("/", "\\").lower().split("\\")
    if parts and parts[0] == "meshes":
        parts = parts[1:]
    if len(parts) <= 2:
        return []
    found = flight_idles.for_folder(_IDLE_TREES[esm], "\\".join(parts[:2]))
    if not found:                                        # a DLC's flyer
        if (esm, "dlc") not in _IDLE_TREES:
            _IDLE_TREES[esm, "dlc"] = flight_idles.read_trees(skyrimload.vanilla_records(skyrim_data, [b"IDLE"]))
        found = flight_idles.for_folder(_IDLE_TREES[esm, "dlc"], "\\".join(parts[:2]))
    return found


BEHAVIOR_DIR = "SFSE/Plugins/S2SBehavior/"                            # per race: Skyrim's graph logic, as data
FLIGHT_DIR = "SFSE/Plugins/S2SFlight/"                                # per race: flight settings for S2SFlight
# Skyrim's dragon hovers exactly this far from its target, measured along the ground (2026-12-18, Skyrim run 9: all 10
# hovers 21.1 m out, 8 - 21 m up); no Skyrim record holds it. Starfield sets the ring from the combat item's range, which
# is 0 for a flyer whose AI picks no weapon, so S2SFlight uses this instead (verified in game: run 39, 19 - 20 m out)
SKYRIM_HOVER_RING_M = 21.1
VARIABLES_TABLE = "meshes/animtextdata/tables/anim_variables.xtbl"     # the graph variables Starfield has


def rename_behavior_events(b: dict, rename: dict) -> None:
    """Rename a read Skyrim behaviour's events ({old: new}, case-insensitive) in place: nodes refer to events by index,
    so renaming the list renames every transition, trigger and send."""
    if rename:
        low = {k.lower(): v for k, v in rename.items()}
        b["events"] = [low.get(e.lower(), e) for e in b["events"]]


def graph_clip_events_into(afx: bytes, events, spelled: dict, frames: int) -> bytes:
    """A Skyrim graph clip's descriptor with its annotations ({"time", "text"}) added: graph events (spelled: lower case
    -> the graph's spelling) by name, and the ones af_writer maps (HitFrame ...) under Starfield's name where the
    descriptor lacks that event - af_writer re-times them only where the template descriptor has them, and the dragon's
    bites copy idle_flavor01's, which has none (run 85: Skyrim's HitFrame lost, Starfield's attack picker found no hit
    time)."""
    from fo4sf import af_writer, agx
    had = {n for _f, n, _p in agx.read_descriptor(afx)["events"]}
    for e in sorted(events, key=lambda e: e["time"]):
        key = e["text"].strip().lower()
        frame = min(int(round(e["time"] * 30)), frames - 1)
        if key in af_writer.EVENT_MAP:
            if af_writer.EVENT_MAP[key] not in had:
                afx = af_writer.add_event(afx, frame, af_writer.EVENT_MAP[key])
        elif spelled.get(key):
            afx = af_writer.add_event(afx, frame, spelled[key])
    return afx


def foot_sync_marks(afx: bytes, frames: int) -> bytes:
    """A walking clip's descriptor with the marks the SyncFootsteps system keeps blended clips in step by, where it has
    none (the critter's run): the right foot at the start, the left one half way, as the shipped walks have them.
    Skyrim's sync blends keep their clips at the same fraction of the cycle, so the same fractions do it here."""
    from fo4sf import af_writer, agx
    if {"SyncRightFoot", "SyncLeftFoot"} & {n for _f, n, _p in agx.read_descriptor(afx)["events"]}:
        return afx
    afx = af_writer.add_event(afx, min(1, frames - 1), "SyncRightFoot")
    return af_writer.add_event(afx, min(1 + frames // 2, frames - 1), "SyncLeftFoot")


def creature_graph_spec(p: CP.Profile) -> dict:
    """The rig_graph of a creature that plays its own Skyrim behaviour graph with nothing said about it in its profile
    (--skyrim-graph): the template race's graph (its subgraph slot) gets the branch, everything else is worked out
    from the behaviour itself (skyrim_graph's "complete")."""
    chain = CP.TEMPLATES[p.template].graph_chain
    if len(chain) < 2:
        raise ValueError(f"{p.name}: template {p.template} has no graph chain")
    return {"graph": chain[1], "name": f"{p.edid_prefix}_{chain[1].split('_', 1)[-1]}",
            "skyrim_graph": {"complete": True, "name": f"{p.edid_prefix}_Skyrim", "skip": ["sharedkillmoves", "paired_"]}}


def root_behavior(p: CP.Profile, side: dict, read) -> str:
    """The behaviour file a creature's character names (creature_profile.resolve_skyrim), under its actor folder."""
    own = [x for x in side.get("behaviors") or [] if read(x)]
    if not own:
        raise ValueError(f"{p.name}: its Skyrim character names no behaviour file")
    return own[0]


def graph_descriptors(anims: str, names, read) -> dict:
    """The template animal's descriptors a Skyrim graph's clips copy: "move" its run (foot sounds and sync marks),
    "loop" its idle, "once" the plainest one-shot (is_state 0, no Additive flag, the fewest flags, events, variables
    and sounds): what an attack or a stagger does comes from Skyrim's own clip and graph."""
    from fo4sf import agx
    once = []
    for key in sorted(k for k in names if k.startswith(anims) and k.endswith(".afx") and "/" not in k[len(anims):]):
        raw = read(key)
        d = agx.read_descriptor(raw)
        if d["is_state"] != "1" and "Additive" not in d["flags"]:
            once.append((len(d["flags"]) + len(d["events"]) + len(d["variables"]) + raw.count(b"<audio>"),
                         key[len(anims):-len(".afx")]))
    need = {k: anims + v + ".afx" in names for k, v in (("move", "runforward"), ("loop", "idle"))}
    if not once or not all(need.values()):
        raise ValueError(f"{anims}: no descriptor to copy ({need}, one-shots {len(once)})")
    return {"move": "runforward", "loop": "idle", "once": min(once)[1]}


# Skyrim's engine tells a graph to draw and sheathe under these names, Starfield's under its own (the events of the
# IDLEs under ActionDraw / ActionSheathe on Creature_Root). An animal without weapons takes its combat stance there: ten
# families have combatStanceStart as their IDLE under ActionDraw. Starfield's threat display (ActionThreat*) is DynamicThreat
DRAW_EVENTS = {"weapEquip": "Equip", "weapUnequip": "Unequip", "combatStanceStart": "Equip",
               "combatStanceStop": "Unequip"}
THREAT_EVENT = "DynamicThreat"
# Skyrim's iState is the species' movement number (bear 0, horker 50, wolf 100, asked by the shared four-legged graph:
# "iState != 50"); Starfield's is its engine's own movement type. Held at Skyrim's start value, never written
ENGINE_ONLY = frozenset({"istate"})
MOVING_CLIP = re.compile(r"walk|run|trot|gallop|sprint|swim|turn|forward|backward", re.I)


SPEED_EVENT = re.compile(r"event (\w+) send_on_false_to_true \$(\w+) #([0-9.]+) ([<>])$")


def speed_conditions(text: str) -> dict:
    """{event (lower case): condition} for the program's events that only say the speed passed a limit (the four-legged
    graph's runStart and walkStart: SpeedSampled > 425, < 375): the graph asks Starfield's Speed itself, no plugin.
    Skyrim sends them as the limit is passed; a condition holds all along, so a walk limit above the run limit (the
    bear's 448 and 350) is brought down to it, or the two would take turns in between. An event with other sources or
    with several limits stays an event."""
    from fo4sf import behavior_to_agx as T
    seen, other = {}, set()
    for ln in text.splitlines():
        if ln.startswith("event "):
            m = SPEED_EVENT.match(ln)
            ev = ln.split()[1].lower()
            if m and T.drives(m.group(2)) == "Speed":
                seen.setdefault(ev, set()).add((m.group(4), float(m.group(3))))
            else:
                other.add(ev)
    one = {e: next(iter(v)) for e, v in seen.items() if len(v) == 1 and e not in other}
    run = min([v for op, v in one.values() if op == ">"], default=None)
    return {e: "Speed {} {:.4g}".format("!greaterthan!" if op == ">" else "!lessthan!",
                                        (v if op == ">" or run is None else min(v, run)) * T.CREATURE_VARIABLES["Speed"]["scale"])
            for e, (op, v) in sorted(one.items())}


def standing_idles(skyrim_data: str, root_hkx: str, race: str = "") -> dict:
    """What Skyrim's engine has a creature of this race and root behaviour do: {"idles": while it stands
    (skyrimidles.read), "warn": the event that warns someone off (skyrimidles.warning)}."""
    from fo4sf import skyrimidles, skyrimload
    records = skyrimload.vanilla_records(skyrim_data, [b"IDLE", b"AACT", b"RACE"])
    return {"idles": skyrimidles.read(records, root_hkx, race), "warn": skyrimidles.warning(records, root_hkx, race)}


def needed_program(text: str, taken_events) -> tuple:
    """(program text without the events the translated graph does not wait for, whether what is left does anything:
    an event or an output). Most ground creatures' graphs compute only what Starfield's engine does itself."""
    want = {e.lower() for e in taken_events}
    lines = [ln for ln in text.splitlines() if not (ln.startswith("event ") and ln.split()[1].lower() not in want)]
    return "\n".join(lines) + "\n", any(ln.startswith(("event ", "output ")) for ln in lines)


def skyrim_graph(p: CP.Profile, sky, sky_names, folder: str, clips_by_stem: dict, sf_names, taken,
                 variables_xtbl: bytes = None, state_tags: bool = False, rename_events: dict = None,
                 root_hkx: str = None, like: dict = None, idles: dict = None, warn: str = "") -> dict:
    """Skyrim's own behaviour for the rig graph (dragon stage B, docs/spikes/dragon-expected-behaviour.md): the state
    machine spec["machine"] of the creature's behaviour file spec["hkx"] (under its Skyrim folder), translated
    (behavior_to_agx.translate, starting where spec["starts"] says), its variables renamed to Starfield's
    (behavior_to_agx.retarget, spec["variables"]), and the clips it plays: each clip generator's name is its node's tag,
    so each becomes an own clip (tag, like, Skyrim clip stem), like = spec["like_loop"] for a looping generator
    (mode 1) else spec["like_once"]. Clips in a folder spec["skip"] names (paired kill moves) or that the creature does
    not have are left out and reported; a tag that names a descriptor the build already writes (taken) is an error.
    Variables Starfield does not declare (variables_xtbl, its anim_variables.xtbl) are held at their Skyrim start
    values (behavior_to_agx.freeze_undeclared), since a graph reading one closes the game. rename_events: {Skyrim
    event: our name}, applied to the behaviour's event list before anything reads it (the race's melee attacks under
    the names Starfield's attack picker keeps, creature_melee.event_names).
    spec["complete"] (creature_graph_spec): the whole root machine of root_hkx with every translation rule
    (behavior_to_agx.translate's complete), Starfield's variables for Skyrim's (creature_variables), like: the
    descriptors its clips copy (graph_descriptors), idles, warn: what it does while standing and to warn someone off (standing_idles).
    {"main": name, "graphs": {name: model}, "clips": [...], "events": [...], "report": {...}}."""
    from fo4sf import behavior_to_agx as T, skyrimbehavior as SB, skyrim_expressions as SX
    spec = p.rig_graph["skyrim_graph"]
    complete = bool(spec.get("complete"))
    if complete:
        spec = dict(spec, hkx=root_hkx[len(folder):])
    path = folder + spec["hkx"].lower().replace("/", "\\")
    if path not in sky_names:
        raise ValueError(f"{p.name}: Skyrim has no {path}")
    data = sky._read(path)
    if complete:                                         # with the behaviour files it plays, named from its actor folder
        def linked(name):
            other = folder + name.lower().replace("/", "\\")
            return sky._read(other) if other in sky_names else None
        try:
            b, reader = SB.read_linked(data, linked)
        except SB.BehaviorError as e:
            raise ValueError(f"{p.name}: {spec['hkx']} {e}") from e
    else:
        b, reader = SB.read(data), SB._Reader(data)
    if complete:
        rename_events = dict(DRAW_EVENTS, **({warn: THREAT_EVENT} if warn else {}), **(rename_events or {}))
    rename_behavior_events(b, rename_events)
    m = None if complete else T.find_machine(b, spec["machine"])
    if m is None and not complete:
        raise ValueError(f"{p.name}: {spec['hkx']} has no state machine {spec['machine']}")
    main = spec.get("name") or f"{p.edid_prefix}_{spec['machine']}"
    g, rep = T.translate(b, m, main + ".agx", reader, starts=spec.get("starts"), state_tags=state_tags,
                         complete=complete, taken=taken if complete else (), idles=idles if complete else None)
    if complete:                                         # from here on a clip generator is known by its tag
        for o, tag in rep.pop("clip_tags").items():
            b["nodes"][o]["name"] = tag
    graphs = {main: g}
    graphs.update(rep.pop("extra_graphs"))
    if not variables_xtbl:
        raise ValueError(f"{p.name}: Starfield's {VARIABLES_TABLE} not found")
    declared = T.declared_variables(variables_xtbl)
    if complete:                                         # Skyrim's meaning of these is not Starfield's
        declared = declared - ENGINE_ONLY
    initial = dict(zip(b["variables"], b.get("initial_values") or []))
    renamed, held = Counter(), Counter()
    variables = T.creature_variables(b, declared) if complete else spec.get("variables") or {}
    for model in graphs.values():
        renamed.update(T.retarget(model, variables))
        held.update(T.freeze_undeclared(model, declared, initial))
        model["category"] = "Creatures"                 # as Creature_Flying / Creature_Melee's headers
    gens = {n.get("name"): n for n in b["nodes"].values() if n["class"] == "hkbClipGenerator"}
    skip = [x.lower().replace("/", "\\") for x in spec.get("skip", [])]
    suffixes = [x for x in p.skyrim.get("suffixes", "").split(",") if x]
    clips, left_out = [], {}
    for tag, anim in sorted(rep["tags"].items()):
        anim_l = (anim or "").lower().replace("/", "\\")
        if any(x in anim_l for x in skip):
            left_out[tag] = f"skipped ({anim})"
            continue
        if tag.lower() in taken:
            raise ValueError(f"{p.name}: Skyrim graph tag {tag} is already a descriptor this build writes")
        stem = anim_l.rsplit("\\", 1)[-1][:-len(".hkx")] if anim_l.endswith(".hkx") else anim_l
        if CP.pick_clip(clips_by_stem, [stem], suffixes) is None:
            left_out[tag] = f"Skyrim has no {anim}"
            continue
        loops = gens.get(tag, {}).get("mode") == 1
        if complete:
            moves = tag in rep["sync_tags"] or MOVING_CLIP.search(stem)
            copied = like["once"] if not loops else like["move" if moves else "loop"]
        else:
            copied = spec.get("like_loop", "runforward") if loops else spec.get("like_once", "idle_flavor01")
        clips.append((tag, copied, stem))
    events = sorted(rep["events"])
    # what the graph hears from its clips: the triggers on each clip generator, named by graph event (see
    # graph_clip_events for the ones left out)
    keep = set(graph_clip_events(b["events"]))
    triggers = {}
    for tag, _like, _stem in clips:
        tr = (b["nodes"].get(gens.get(tag, {}).get("triggers")) or {}).get("triggers") or []
        triggers[tag] = [{"time": t["time"], "text": b["events"][t["event"]], "relative_to_end": t["relative_to_end"]}
                         for t in tr if 0 <= t["event"] < len(b["events"]) and b["events"][t["event"]] in keep]
    # the logic Skyrim keeps in the graph's modifiers (its speed model, the wing events ...), which Starfield's graph
    # format can't hold: written out for an SFSE plugin to evaluate (fo4sf.skyrim_expressions)
    behavior = SX.extract(b, starts=spec.get("starts"))
    behavior.update(race=p.edid_prefix + "Race", graph=main, hkx=spec["hkx"],
                    translated_states=list(rep["state_names"]), variables_renamed=dict(variables))
    report = {k: v for k, v in rep.items() if k not in ("tags", "events", "state_names")}
    report.update(main=main, graphs=sorted(graphs), clips=len(clips), left_out=left_out, events=events,
                  variables_renamed=dict(renamed),
                  variables_held={v: {"uses": n, "value": initial.get(v, 0)} for v, n in sorted(held.items())},
                  expressions=SX.summary(behavior))
    report["clip_triggers"] = sum(len(v) for v in triggers.values())
    reads = set()
    for model in graphs.values():
        reads |= T.variables_read(model)
    # Skyrim's ground graph walks on moveStart / moveStop, which Starfield never sends: raised from Speed alone
    # (SX.move_lines; run 90's version also used the heading offset and flickered); turns go by its EEM_Turn rule
    # (a complete translation walks on Starfield's own iSyncIdleLocomotion instead, behavior_to_agx.ENGINE_CONDITIONS)
    moves = not complete
    prog = SX.program(behavior, rep["state_tags"], T.declared_types(variables_xtbl), variables, reads,
                      engine_moves=moves)
    needed = True
    if complete:
        asked = speed_conditions(prog)
        for model in graphs.values():
            T.events_to_conditions(model, asked)
        report["speed_conditions"] = {e: asked[e.lower()] for e in events if e.lower() in asked}
        events = [e for e in events if e.lower() not in asked]
        report["events"] = events
        prog, needed = needed_program(prog, events)
    report["program"] = {k: sum(1 for ln in prog.splitlines() if ln.startswith(k + " "))
                         for k in ("assign", "event", "active", "interp", "input", "output", "skip")}
    report["program"]["engine_move_events"] = moves
    if complete:
        report["program"]["written"] = needed
        report["complete"] = True
        report["behavior_files"] = b["files"]
        report["skyrim_movement"] = skyrim_movement_name(b)
    # which clip each event the graph waits for starts (animeventinfo: the flight AI plans a hover / landing path from
    # the clip an IDLE's event names, looked up in Meshes\AnimTextData\AnimEventInfo; with none it plans nothing)
    from fo4sf import animeventinfo
    starts = animeventinfo.event_clips(b, events, nested=complete)
    return {"main": main, "graphs": graphs, "clips": clips, "events": events, "report": report, "behavior": behavior,
            "mirrored": set(rep.get("mirrored_clips") or ()),
            "event_clips": starts, "complete": complete, "program_needed": needed,
            "sync_tags": set(rep.get("sync_tags") or ()),
            "clip_triggers": triggers, "graph_events": keep, "program": prog}


def shared_read(out: str, reuse: str = ""):
    """read(key) -> the file this build, else the build it reuses (--reuse), wrote under a vanilla name, or None: the
    vanilla graph and tables several of our creatures add their own entry to, each on top of the ones before it."""
    def read(key):
        for root in (out, reuse):
            path = os.path.join(root, *key.split("/")) if root else ""
            if path and os.path.isfile(path):
                with open(path, "rb") as fh:
                    return fh.read()
        return None
    return read


def rig_graph(p: CP.Profile, sf_read, put, rep: dict, trees: list = None, sg: dict = None, shared=None):
    """The profile's branch behind the template graph's rig switch (dragon-flight spike, steps 1 - 3): the vanilla
    graph (p.rig_graph["graph"]) with one more rig input, the race's animation folder (Actors\\S2S\\<Name>\\Animations,
    as DNAM / SAPT write it), linked to a graph ref naming our copy, and the copy itself, renamed in its header, its
    forward clips replaced by Skyrim's bank / pitch blends (flight_graph). The race keeps the vanilla graphs; every
    other creature on the vanilla graph keeps its branch. In game the dragon played the copy (supported, step 2).
    spec["states"]: the copy switches hover and flight by the events of Skyrim's flight idles (trees, flight_trees),
    which plugin_entries writes as IDLE records naming the vanilla graph (rep["flight_idles"]).
    shared (shared_read; a complete Skyrim graph): the rig input is added to the copy our other creatures already
    have one in, and the graph's body is found by its EquipMerge."""
    from fo4sf import flight_graph, graph_fork
    spec = p.rig_graph
    graph = spec["graph"]
    child = spec.get("name") or f"{p.edid_prefix}_{graph.split('_', 1)[-1]}"
    vanilla = sf_read(graph_fork.key_of(graph))
    rig_name = p.plugin_folder + "\\Animations"
    base = (shared(graph_fork.key_of(graph)) if shared else None) or vanilla
    if shared and graph_fork.has_rig_input(base, rig_name):      # this creature's own, from the build it reuses
        parent, ref_index = base, None
    else:
        parent, ref_index = graph_fork.add_rig_input(base, rig_name, child,
                                                     str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{graph}/{child}")))
    if sg is not None:                       # Skyrim's graph behind the vanilla copy's spec["replace"] input
        from fo4sf import agx_write, flight_idles
        data = graph_fork.self_named(vanilla, child)
        # keep Starfield's draw / sheathe handling: replace only the body input of the vanilla EquipMerge, not the
        # merge (the dragon until 2026-12-20: no draw in flight, so its combat movement never reached the flight tree)
        if sg["complete"]:
            rep["skyrim_graph"]["movement_name"] = movement_name(data)
        if sg["complete"]:                   # and its death, knock-down, bleed-out and stun switches above it
            src, kept_equip = graph_fork.equip_body(data), True
        else:
            node, name = spec["skyrim_graph"].get("replace", [0, "Alive"])
            src = graph_fork.input_source(data, node, name)
            body = graph_fork.equip_merge_body(data, src)
            kept_equip = body is not None
            if kept_equip:
                src = body
        nl = "\r\n" if b"\r\n" in data else "\n"
        out_nodes = graph_fork.sinks(data)          # a shipped blend tree has one node no other links to: its output
        if len(out_nodes) != 1:
            raise ValueError(f"{child}: {len(out_nodes)} output nodes in the copied graph")
        data = graph_fork.replace_node(data, src, graph_fork.graph_ref_node(
            sg["main"], str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{child}/{sg['main']}")), nl))
        # the replaced node's old inputs are linked to by nothing now; left in, the game plays nothing for the graph
        data, dropped = graph_fork.keep_reachable(data, out_nodes[0])
        put(graph_fork.GRAPH_DIR + graph.lower() + ".agx", parent)
        put(graph_fork.GRAPH_DIR + child.lower() + ".agx", data)
        for name_, model in sg["graphs"].items():
            put(graph_fork.GRAPH_DIR + name_.lower() + ".agx", agx_write.write(model))
        # the flight idles' events the graph handles: idle_records writes those idles, creature_tables registers
        # the names (not every event of the graph: the rest are not Starfield's to send)
        sent = sorted({i.event for i in flight_idles.walk(trees or []) if i.event and i.event in set(sg["events"])})
        rep["flight_idles"] = {"graph": f"AnimTextData\\Tables\\Graphs\\{graph}.agx",
                               "events": {"skyrim_graph": sent}, "trees": [t.edid for t in trees or []],
                               # the clip each idle's event starts: creature_tables writes them as AnimEventInfo
                               # records of the graph the idles name (DNAM), which the flight path builders read
                               "clips": {e: sg["event_clips"][e] for e in sent if sg["event_clips"].get(e)}}
        # the race's melee attacks under Starfield's names (creature_melee, the graph renamed by skyrim_graph): the
        # clip each starts, for the AnimEventInfo records of the race's graph the attack picker reads its hit data from
        from fo4sf import creature_melee
        mc = {e: sg["event_clips"][e] for e in sg["events"]
              if e.lower().startswith(creature_melee.PREFIXES) and sg["event_clips"].get(e)
              and (not sg.get("complete") or e.lower() in awaited_events(sg["graphs"].values()))}
        if mc:
            rep["melee_clips"] = {"graph": rep["flight_idles"]["graph"], "clips": mc}
        # the race's root graph (NAM6): Starfield files every creature action idle under it (47 in Starfield.esm, FNAM
        # 0), and the flight path builders look only there (FUN_14062f4e0 with no subgraph key -> the root entry, set
        # id H(root) with no folders: run 20, 2026-12-18); idle_records files a copy of the flight idles under it
        chain = CP.TEMPLATES[p.template].graph_chain
        if chain and chain[0].lower() != graph.lower():
            rep["flight_idles"]["root_graph"] = f"AnimTextData\\Tables\\Graphs\\{chain[0]}.agx"
        rep["graphs"] = {"mode": "rig", "graph": graph, "rig_input": rig_name, "graph_ref_node": ref_index,
                         "copy": child, "skyrim_graph": sg["main"], "replaced_node": src + 1,
                         "kept_equip_unequip": kept_equip,
                         "dropped_nodes": [i + 1 for i in dropped],
                         "graph_files": len(sg["graphs"])}
        return
    events = None
    if spec.get("states"):
        from fo4sf import flight_idles
        events = flight_idles.state_events(trees or [])
        rep["flight_idles"] = {"graph": f"AnimTextData\\Tables\\Graphs\\{graph}.agx", "events": events,
                               "trees": [t.edid for t in trees or []]}
    if spec.get("flight") or spec.get("blends") or spec.get("states"):
        data, counts = flight_graph.flight_graph(vanilla, child, spec, events)
    else:
        data, counts = graph_fork.self_named(vanilla, child), {}
    put(graph_fork.GRAPH_DIR + graph.lower() + ".agx", parent)
    put(graph_fork.GRAPH_DIR + child.lower() + ".agx", data)
    rep["graphs"] = {"mode": "rig", "graph": graph, "rig_input": rig_name, "graph_ref_node": ref_index, "copy": child,
                     "flight_trees": counts, "tags": flight_graph.tags_of(spec)}


GRAPH_MODES = ("rename", "wrap", "wrap-copy", "wrap-anim", "wrap-ref", "wrap-own", "wrap-switch",
               "embed-switch", "embed-merge")
GRAPH_TEST_TAG = "WalkForward"      # wrap-anim's one animation node: the chicken walks in place when it plays
EMBED_TEST_TAG = "Death_Left01"    # embed-*: the embedded blend tree's one clip (default; --embed-tag): the chicken
                                   # keels over when it plays


def own_graphs(p: CP.Profile, sf_read, put, rep: dict, swap=None, mode: str = "rename",
               embed_tag: str = EMBED_TEST_TAG):
    """Graphs of our own for the race (docs/spikes/dragon-flight.md, gate 1), rep["graph_paths"] for its NAM6 / SGNM.
    mode rename: the template's whole chain (Template.graph_chain) copied as S2S_<Name>_<graph>.agx, root included
      (froze in game, 2026-12-01: no race of Bethesda's has a root of its own);
    mode wrap: the vanilla root kept, the subgraph slot (chain[1], the race's SGNM) given S2S_<Name>_Wrapping.agx, a
      clone of Template.wrapper wrapping the vanilla subgraph (the FloaterA / MiniBot pattern);
    mode wrap-copy: the same wrapper, wrapping our renamed copies of chain[1:] (froze in game, 2026-12-03);
    mode wrap-anim: the wrapper wraps the vanilla subgraph and merges one animation node of its own (GRAPH_TEST_TAG)
      as its first input, the wrapped graph after it (graph_fork.wrapper): does content inside our wrapper play;
    mode wrap-ref: the same with a plain graph ref to our renamed copies of chain[1:] as the first input, the copy
      listed in the wrapper's tolink too (the CK indexes only listed graphs): does a graph of a new name play when
      the wrapped graph is vanilla. (First form of both, the wrapped ref left out of the merge: froze, 2026-12-03.)
      Our copy's gaits then drive the chicken, the wrapped graph still blended in (supported, 2026-12-06);
    mode wrap-own: wrap-ref with the wrapped ref left out of the merge: our copy alone makes the pose (take-over);
      in game the chicken walked like vanilla, our copy unseen (2026-12-06);
    mode wrap-switch: our ref and the wrapped ref in an event switch (graph_fork.event_switch) on the merge's
      Input1, ours the default, the wrapped one behind an event nothing sends: the wrapped graph stays on the
      output path at zero weight. In game our copy fed the chicken's movement but never its pose; a set table
      naming our copy froze it (2026-12-06);
    mode embed-switch: no copies; an embedded blend tree (graph_fork.embed_blend_tree, MiniBot's form) holding one
      animation node (embed_tag, an unprefixed descriptor tag of the creature) inside the wrapper, behind the event
      switch as wrap-switch;
    mode embed-merge: the same blend tree merged after the wrapped graph (wrapped ref Input1, ours last:
      SFBGS050_Player_Revolver_Wrapping's order).
    swap: (tag a, tag b) exchanged in the copies, the visible sign that they play."""
    from fo4sf import graph_fork
    t = CP.TEMPLATES[p.template]
    if not t.graph_chain:
        raise ValueError(f"{p.name}: template {t.key} has no graph_chain to copy")
    if mode not in GRAPH_MODES:
        raise ValueError(f"{p.name}: graph mode {mode!r} is not one of {GRAPH_MODES}")
    prefix = f"S2S_{p.display.replace(' ', '')}_"
    if mode != "rename":
        if not t.wrapper:
            raise ValueError(f"{p.name}: template {t.key} names no vanilla wrapper to clone")
        slot, wrap = t.graph_chain[1], prefix + "Wrapping"
        copies = mode in ("wrap-copy", "wrap-ref", "wrap-own", "wrap-switch")
        out, mapping, counts = graph_fork.fork({n: sf_read(graph_fork.key_of(n)) for n in t.graph_chain[1:]},
                                               prefix) if copies else ({}, {}, {})
        swapped = {}
        if swap and out:
            for n in list(out):
                out[n], swapped[n] = graph_fork.swap_tags(out[n], *swap)
            if not any(swapped.values()):
                raise ValueError(f"{p.name}: no animation node tagged {swap[0]} / {swap[1]} in {list(out)}")
        wrapped = mapping.get(slot, slot) if mode == "wrap-copy" else slot
        output = ""
        if mode == "wrap-anim":
            output = graph_fork.set_prop(graph_fork.node_of(sf_read(graph_fork.key_of(slot)), "NT_ANIMATION_NODE"),
                                         "TagName", GRAPH_TEST_TAG)
        elif mode in ("embed-switch", "embed-merge"):
            anim = graph_fork.set_prop(graph_fork.node_of(sf_read(graph_fork.key_of(slot)), "NT_ANIMATION_NODE"),
                                       "TagName", embed_tag)
            anim = re.sub(r"<guid>[^<]*</guid>", "<guid>" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"s2s/{wrap}/anim"))
                          + "</guid>", anim, count=1)
            output = graph_fork.embed_blend_tree(prefix + "Own", anim, "", "\r\n" if "\r\n" in anim else "\n")
        elif mode in ("wrap-ref", "wrap-own", "wrap-switch"):
            output = graph_fork.set_prop(graph_fork.node_of(sf_read(graph_fork.key_of(slot)), "NT_GRAPH_REF"),
                                         "Graph Ref", mapping[slot])
        out[wrap] = graph_fork.wrapper(sf_read(graph_fork.key_of(t.wrapper)), wrap, wrapped, output,
                                     keep_wrapped=mode != "wrap-own",
                                     switch=mode in ("wrap-switch", "embed-switch"),
                                     ours_last=mode == "embed-merge")
        for n, data in out.items():
            put(graph_fork.GRAPH_DIR + n.lower() + ".agx", data)
        linked = [wrapped] + ([mapping[slot]] if mode in ("wrap-ref", "wrap-own", "wrap-switch") else [])
        put(graph_fork.tolink_key(wrap), "".join(n + ".agx\n" for n in linked).encode())  # as floatera's tolink
        rep["graph_paths"] = graph_fork.record_paths({slot: wrap})
        rep["graphs"] = {"mode": mode, "wrapper": wrap, "wraps": wrapped, "template": t.wrapper, "copies": mapping,
                         "output": {"wrap-anim": f"animation node {GRAPH_TEST_TAG}",
                                    "wrap-ref": f"graph ref {mapping.get(slot)}, then the wrapped graph",
                                    "wrap-own": f"graph ref {mapping.get(slot)} only",
                                    "wrap-switch": f"event switch: graph ref {mapping.get(slot)} (default) / "
                                                   "the wrapped graph",
                                    "embed-switch": f"event switch: embedded blend tree ({embed_tag}, default) / the wrapped graph",
                                    "embed-merge": f"the wrapped graph, then an embedded blend tree ({embed_tag})"}.get(mode, "the wrapped graph"),
                         "references_rewritten": counts,
                         "tags_swapped": {k: v for k, v in swapped.items() if v} if swap and mapping else None}
        return
    graphs = {n: sf_read(graph_fork.key_of(n)) for n in t.graph_chain}
    out, mapping, counts = graph_fork.fork(graphs, prefix)
    swapped = {}
    if swap:
        for n in list(out):
            out[n], swapped[n] = graph_fork.swap_tags(out[n], *swap)
        if not any(swapped.values()):
            raise ValueError(f"{p.name}: no animation node tagged {swap[0]} / {swap[1]} in {list(out)}")
    for n, data in out.items():
        put(graph_fork.GRAPH_DIR + n.lower() + ".agx", data)
    links = {}                     # each copy's link list (graph_fork.renamed_tolink): without it a root loads nothing
    for old, new in mapping.items():
        try:
            data = sf_read(graph_fork.tolink_key(old))
        except KeyError:
            continue
        data, n = graph_fork.renamed_tolink(data, mapping)
        put(graph_fork.tolink_key(new), data)
        links[new] = data.decode("utf-8").split()
    rep["graph_paths"] = graph_fork.record_paths(mapping)
    rep["graphs"] = {"mode": mode, "copies": mapping, "references_rewritten": counts, "tolink": links,
                     "tags_swapped": {k: v for k, v in swapped.items() if v} if swap else None}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skyrim-data")
    ap.add_argument("--starfield-data")
    ap.add_argument("--calumi", help="CALUMI.Animation.dll (writes the rig and clips)")
    ap.add_argument("--out", help="the mod folder (MO2 mod)")
    ap.add_argument("--creature", action="append", default=[],
                    help="a profile name (scripts/npc/creatures/<name>.json; repeatable; default chicken)")
    ap.add_argument("--all", action="store_true", help="every profile (with --own-race: all in one plugin)")
    ap.add_argument("--reuse", default="", metavar="DIR",
                    help="with --own-race: build only the --creature ones (none: only the plugin) and take every other "
                         "profile's report from DIR (an earlier build's creature_build.<name>.json); the plugin holds "
                         "them all, as a full build's would. The out folder then holds the built creatures' files and "
                         "the plugin: copy them over that build's")
    ap.add_argument("--keep-going", action="store_true",
                    help="a creature that fails is left out (named at the end) instead of stopping the build")
    ap.add_argument("--list", action="store_true", help="list the profiles and templates and stop")
    ap.add_argument("--profiles", default=PROFILES, help="the profile folder")
    ap.add_argument("--texconv", default="", help="texconv.exe: the creature's own textures (else the template's material)")
    ap.add_argument("--content-resources", default="", help="ContentResources.zip (default: Starfield\\Tools)")
    ap.add_argument("--work", default="", help="scratch folder (default: <out>\\_work, removed after)")
    ap.add_argument("--double-sided", choices=("auto", "on", "off"), default="auto",
                    help="add back faces: auto = when Skyrim's shader sets SLSF2_Double_Sided")
    ap.add_argument("--no-rig-fields", action="store_true",
                    help="leave CALUMI's empty per-bone mirror / level / weight fields (the old rig, freezes afar)")
    ap.add_argument("--own-graph", action="append", default=[], metavar="CREATURE[=MODE]",
                    help="(with --own-race) this creature's race plays graphs of ours; MODE rename (default: the "
                         "whole chain renamed, root included), wrap (vanilla root, a wrapper of the vanilla subgraph) "
                         "or wrap-copy (vanilla root, a wrapper of our renamed subgraph chain); repeatable")
    ap.add_argument("--graph-test-swap", default="", metavar="TAG_A,TAG_B",
                    help="with --own-graph: exchange two animation tags in the copies, a visible sign that the "
                         "game plays our graph (gate 1: WalkForward,RunForward)")
    ap.add_argument("--state-tags", action="store_true",
                    help="kept for old command lines: every translated Skyrim state now always sends S2SSt<n> on entry (the "
                         "report's skyrim_graph.state_tags maps each to its state; S2SBehavior tracks states by them)")
    ap.add_argument("--embed-tag", default=EMBED_TEST_TAG, metavar="TAG",
                    help="with --own-graph X=embed-*: the embedded blend tree's clip, an unprefixed tag of the "
                         "creature's descriptors (chicken: Death_Left01; wolf: Threat_Intimidate01, its snarl)")
    ap.add_argument("--own-race", action="store_true",
                    help="each creature as a race of its own (S2SCreatures.esm, files under actors\\s2s\\<name>) "
                         "instead of in the template's place, with its animation tables (creature_tables)")
    ap.add_argument("--skyrim-graph", action="append", default=[], metavar="CREATURE",
                    help="(with --own-race) this creature plays its own Skyrim behaviour graph, translated (all: every "
                         "creature built whose profile names no graph of its own); repeatable")
    ap.add_argument("--behavior-log", action="append", default=[], metavar="CREATURE",
                    help="test builds: write this creature's S2SBehavior program (all: every one on a Skyrim graph) even "
                         "when its graph needs none, so the plugin logs its states, speed and heading; repeatable")
    ap.add_argument("--skyrim-attacks", action="store_true",
                    help="the creatures' own attack records at Skyrim's ranges (off: a flyer then never flies its combat)")
    ap.add_argument("--skyrim-shouts", action="store_true",
                    help="the breath as the spell Skyrim's AI casts (fo4sf.creature_spells) instead of a weapon the "
                         "plugin fires")
    ap.add_argument("--breath-weapon", action="store_true",
                    help="with --skyrim-shouts, still give the creature its breath weapon (before 2026-12-20b; the AI "
                         "then fires it on the ground instead of biting, run 84)")
    ap.add_argument("--no-ragdoll", action="store_true", help="build the body without the ragdoll")
    ap.add_argument("--no-rig-package", action="store_true",
                    help="build the rig without the vanilla template rig's package settings (the old rig)")
    ap.add_argument("--body-lods", type=int, default=4, choices=(1, 2, 3, 4),
                    help="LOD slots the body mesh fills (vanilla creatures: 4; 1 = LOD0 only, the old build)")
    ap.add_argument("--opaque", action="store_true", help="the creature's materials without the alpha cutout")
    ap.add_argument("--vanilla-material", action="store_true",
                    help="give the creature the template's own material (rules the converted material out)")
    a = ap.parse_args(argv)

    profiles = CP.load_dir(a.profiles)
    if a.list:
        for t in CP.TEMPLATES.values():
            print(f"template {t.key}: {t.race}, body level {t.body_level}, "
                  f"{'in-place test NPC ' + format(t.test_npc, 'X') if t.test_npc else 'own race only'}")
        for p in profiles.values():
            print(f"creature {p.name} (slot {p.form_slot}): Skyrim {p.skyrim.get('race', '?')} -> {p.template}, "
                  f"{len(p.clip_plan_entries())} descriptors mapped")
        return 0
    for need in ("skyrim_data", "starfield_data", "calumi", "out"):
        if not getattr(a, need):
            ap.error(f"--{need.replace('_', '-')} is required")
    if a.reuse and not a.own_race:
        ap.error("--reuse needs --own-race (it is about the one plugin of all creatures)")
    names = sorted(profiles) if a.all and not a.reuse else (a.creature or ([] if a.reuse else ["chicken"]))
    unknown = [n for n in names if n.lower() not in profiles]
    if unknown:
        ap.error(f"no profile {unknown} (have {sorted(profiles)})")
    chosen = [profiles[n.lower()] for n in names]
    if not a.own_race:
        if len(chosen) > 1:
            ap.error("in the template's place one creature at a time (they would overwrite each other); "
                     "use --own-race for several")
        if CP.TEMPLATES[chosen[0].template].test_npc is None:
            ap.error(f"template {chosen[0].template} has no vanilla NPC to show the creature in its place: "
                     "use --own-race")
    a.own_graph_modes = {}
    for spec in a.own_graph:
        n, _eq, mode = spec.partition("=")
        mode = mode.strip().lower() or "rename"
        if mode not in GRAPH_MODES:
            ap.error(f"--own-graph {spec}: mode is one of {GRAPH_MODES}")
        a.own_graph_modes[n.strip().lower()] = mode
    a.own_graph = list(a.own_graph_modes)
    if a.own_graph:
        if not a.own_race:
            ap.error("--own-graph needs --own-race (the graphs are named by our race only)")
        stray = [n for n in a.own_graph if n not in {p.name for p in chosen}]
        if stray:
            ap.error(f"--own-graph {stray}: not among the creatures built")
        no_chain = [n for n in a.own_graph if not CP.TEMPLATES[profiles[n].template].graph_chain]
        if no_chain:
            ap.error(f"--own-graph {no_chain}: their template has no graph_chain yet")
    wanted = {n.strip().lower() for n in a.skyrim_graph}
    if wanted:
        stray = sorted(wanted - {"all"} - {p.name for p in chosen})
        if stray or not a.own_race:
            ap.error(f"--skyrim-graph {stray}: not among the creatures built" if stray else
                     "--skyrim-graph needs --own-race")
        import dataclasses
        chosen = [dataclasses.replace(p, rig_graph=creature_graph_spec(p))
                  if not p.rig_graph and (p.name in wanted or "all" in wanted) else p for p in chosen]
        profiles.update({p.name: p for p in chosen})
    a.graph_test_swap = tuple(x.strip() for x in a.graph_test_swap.split(",") if x.strip())
    if a.graph_test_swap and (len(a.graph_test_swap) != 2
                              or not any(m != "wrap" for m in a.own_graph_modes.values())):
        ap.error("--graph-test-swap takes TAG_A,TAG_B and needs --own-graph with mode rename or wrap-copy "
                 "(a plain wrap copies no graph to change)")

    from fo4sf import bsa
    import sf_anim_survey as SAS
    out = os.path.abspath(a.out)
    work = os.path.abspath(a.work or os.path.join(out, "_work"))
    os.makedirs(out, exist_ok=True)
    sky = bsa.SkyrimArchives(a.skyrim_data, loose=False)
    sky_names = {bsa.norm(n) for ar in sky.archives for n in ar.names}
    index = {}
    for _label, ar in SAS.archives(a.starfield_data):
        for i, n in enumerate(ar.names):
            index.setdefault(SAS.norm(n), (ar, i))

    def sf_read(key):
        ar, i = index[key]
        return ar.read(i)
    g = {"sky": sky, "sky_names": sky_names, "index": index, "sf_read": sf_read}
    reps = {}
    failed = {}
    for p in chosen:
        try:
            reps[p.name] = build_creature(p, a, g, out, work)
        except Exception as e:                           # noqa: BLE001
            if not a.keep_going:
                raise
            failed[p.name] = f"{type(e).__name__}: {e}"
            print(f"{p.name}: NOT built ({failed[p.name]})", flush=True)
            continue
        print(f"{p.name}: built", flush=True)
    chosen = [p for p in chosen if p.name not in failed]
    in_plugin = chosen
    if a.reuse:
        reused = reused_reports(a.reuse, [p for n, p in sorted(profiles.items()) if p not in chosen])
        reps.update(reused)
        in_plugin = [p for _n, p in sorted(profiles.items()) if p in chosen or p.name in reused]
        print(f"reused from {a.reuse}: {len(reused)} creatures", flush=True)
    if not in_plugin:
        sys.exit("no creature was built")
    if a.own_race:
        data, prep = plugin_entries(in_plugin, a.starfield_data, reps, a.skyrim_data, a.skyrim_attacks,
                                    a.skyrim_shouts, a.breath_weapon)
        with open(os.path.join(out, PLUGIN), "wb") as fh:
            fh.write(data)
        for p in chosen:
            reps[p.name]["written"].append(PLUGIN)
            reps[p.name]["plugin"] = {k: {e: v for e, v in prep[k].items() if e.startswith(p.edid_prefix)}
                                      for k in ("form_ids", "changes")}
        need_kit = creature_tables.write(out, chosen, sf_read, index, g.get("roots", {}), reps,
                                         keep_events_from=a.reuse or None)
    shutil.rmtree(work, ignore_errors=True)
    for p in chosen:
        fn = "creature_build.json" if len(chosen) == 1 else f"creature_build.{p.name}.json"
        with open(os.path.join(out, fn), "w") as fh:
            json.dump(reps[p.name], fh, indent=1)
        r = reps[p.name]
        print(f"{p.name}: {len(r['written'])} files, clips {len(r['clips'])}, missing {len(r['clips_missing'])}"
              + (f" (first: {r['clips_missing'][:3]})" if r["clips_missing"] else ""))
    print(f"wrote {out}")
    for n, why in failed.items():
        print(f"left out: {n}: {why}")
    if a.own_race:
        print(f"animation tables: {sum(len(r.get('tables', [])) for r in reps.values())} sets written, no Creation Kit "
              "run needed (in MO2 this mod must win over an older \"S2S Creature AnimInfo\")")
        if need_kit:
            print(f"  but not for {', '.join(need_kit)} (graphs of our own): the GenerateAnimInfo run over {PLUGIN}, "
                  "docs/OWNER-SETUP.md 7j")
        print("in game:  help S2S_<Name> 4  (its FormID), then  player.placeatme <that id>")
    else:
        print(f"in game: enable the mod, then  player.placeatme {template_paths(CP.TEMPLATES[chosen[0].template])['npc']}")
    return 0


def build_ragdoll(sky_skeleton_nif, vanilla_body, cr, rep: dict, com_source: str, total_kg=None, hinge_body=None):
    """(tagfile, [rig bone per body]) for creature.skinned_files, or None with a note: Skyrim's ragdoll bodies from
    its skeleton NIF moved into the rig's bone frames (creature_ragdoll.to_rig_frames; the levelled COM takes the
    pelvis' pitch) and written on the vanilla body's ragdoll as the template. total_kg scales the masses (the chicken:
    2 kg, where Skyrim's bodies add up to 40 kg); None keeps Skyrim's. rep["ragdoll"] lists the bodies; offset_mm is
    how far each Skyrim node sits from its rig bone (about 0 when the skeleton NIF and the .hkx agree)."""
    from fo4sf import creature, creature_ragdoll
    try:
        if not sky_skeleton_nif:
            raise ValueError("the Skyrim skeleton NIF is not in the archives")
        bodies = creature_ragdoll.skyrim_bodies(sky_skeleton_nif)
        low = {n.lower(): n for n in cr.names}
        name_map = {b["node"]: (creature.COM if b["node"].lower() == com_source.lower() else low.get(b["node"].lower()))
                    for b in bodies}
        rb = creature_ragdoll.to_rig_frames(bodies, creature.rest_worlds(cr), {k: v for k, v in name_map.items() if v})
        try:
            blob = creature_ragdoll.build_ragdoll(creature_ragdoll.template_from_body(vanilla_body), rb, total_kg)
        except ValueError as e:
            if hinge_body is None or "no hinge joint" not in str(e):
                raise
            # the critter's ragdoll has cone joints only, the hare's legs are hinges: a body that has both lends them
            blob = creature_ragdoll.build_ragdoll(creature_ragdoll.template_from_body(hinge_body()), rb, total_kg)
            rep["ragdoll_template"] = "quadrupeda (hinges)"
    except Exception as e:                                # noqa: BLE001  (a body without a ragdoll still works)
        rep["notes"].append(f"no ragdoll: {type(e).__name__}: {e}")
        return None
    total = sum(float(x["mass"]) for x in rb)
    scale = (total_kg / total) if total_kg and total else 1.0
    rep["ragdoll"] = [{"bone": b["bone"], "skyrim": b["node"], "parent": rb[b["parent"]]["bone"] if b["parent"] >= 0
                       else None, "mass": round(float(b["mass"]) * scale, 3),
                       "radius": round(float(b["radius"]), 4),
                       "joint": (b["constraint"] or {}).get("kind"),
                       "pivot_fix_mm": round(float(b.get("pivot_fix", 0.0)) * 1000, 1),
                       "offset_mm": round(float(np.linalg.norm(b["offset"])) * 1000, 2)} for b in rb]
    return blob, [b["bone"] for b in rb]


def motion_blocks(sky, folder: str, project: str, rep: dict, behaviors=None) -> dict:
    """{clip file stem: motion block} of a Skyrim creature project (animationdatasinglefile, mapped to clip files
    through the project's behaviours; creature_probe --motion printed the chicken's: walk 0.50 m/s, run 3.6 m/s,
    canned turns +90 / +180 deg, flee turns that also move). The behaviours read are every .hkx in the folders of
    `behaviors` (the character file's, creature_profile.resolve_skyrim), else in every folder under `folder` whose name
    starts with "behaviors" (the wolf's are in "behaviors wolf", next to the dog's "behaviors"). {} when the file is
    not in the archives."""
    from fo4sf import animdata
    try:
        text = sky._read("meshes\\animationdatasinglefile.txt")
    except Exception:                                    # noqa: BLE001
        text = None
    if not text:
        rep["notes"].append("animationdatasinglefile.txt not found: clips without root motion")
        return {}
    projects = animdata.parse(text.decode("latin-1"))
    proj = next((p for k, p in projects.items() if k.lower() == project.lower()), None)
    if proj is None:
        rep["notes"].append(f"motion: project {project} not found")
        return {}
    out = list(project_graphs(sky, folder, behaviors).values())
    rep["motion_behaviors"] = len(out)
    return animdata.clip_motion(proj, animdata.clip_generators(out))


def project_graphs(sky, folder: str, behaviors=None) -> dict:
    """{behaviour file stem, lower case: skyrimbehavior.read(...)} of a Skyrim creature project: every .hkx in the
    folders of `behaviors` (the character file's, creature_profile.resolve_skyrim), else in every folder under `folder`
    whose name starts with "behaviors" (the wolf's are in "behaviors wolf", next to the dog's "behaviors"). Read once
    per folder (motion_blocks and the flight events both use them)."""
    from fo4sf import bsa, skyrimbehavior
    cache = getattr(sky, "_s2s_graphs", None)
    if cache is None:
        cache = {}
        try:
            sky._s2s_graphs = cache
        except AttributeError:
            pass
    key = (folder, tuple(sorted(behaviors or ())))
    if key in cache:
        return cache[key]
    dirs = {b.lower().rsplit("\\", 1)[0] + "\\" for b in (behaviors or [])}
    found = []
    for ar in sky.archives:
        for n in ar.names:
            k = bsa.norm(n)
            if not (k.startswith(folder) and k.endswith(".hkx")):
                continue
            parent = k.rsplit("\\", 1)[0] + "\\"
            if (parent in dirs) if dirs else parent[len(folder):].split("\\", 1)[0].startswith("behaviors"):
                found.append(k)
    out = {}
    for k in sorted(set(found)):
        try:
            out[k.rsplit("\\", 1)[-1][:-len(".hkx")]] = skyrimbehavior.read(sky._read(k))
        except Exception:                                # noqa: BLE001
            pass
    cache[key] = out
    return out


def flight_event_of(src_clip: str, entry: dict):
    """The flight-state event Skyrim's graph sends on entering the state that plays src_clip, or None."""
    return entry.get(posixpath.basename(src_clip.replace("\\", "/"))[:-len(".hkx")].lower())


def with_flight_event(afx: bytes, src_clip: str, entry: dict, rep: dict, graph_plays: bool = False) -> bytes:
    """The descriptor with the flight-state event Skyrim's graph sends on entering the state that plays src_clip
    (creature_auto.state_entry_events), at frame 0; unchanged when the clip's state announces none.
    graph_plays: the clip is played by the translated Skyrim graph, whose states send those events themselves, so the
    clip is left unchanged (report flight_events_from_graph). A second copy is harmful: run 59 (2026-12-19) the
    landing approach clip's frame-0 FlightLanding came right after the touch-down state's FlightLanded, so
    FlightLandHandler's fly state 0 was replaced by FlightLandingHandler's 4 and the dragon never finished landing."""
    stem = posixpath.basename(src_clip.replace("\\", "/"))[:-len(".hkx")].lower()
    ev = flight_event_of(src_clip, entry)
    if not ev:
        return afx
    if graph_plays:
        rep.setdefault("flight_events_from_graph", {})[stem] = ev
        return afx
    from fo4sf import af_writer
    rep.setdefault("flight_events", {})[stem] = ev
    return af_writer.add_event(afx, 0, ev)


def solid_shapes(src, shapes):
    """(shapes to build, names of the glow / effect shapes left out): an effect shader has no Starfield translation
    here, so the template's skin would cover it (the death hound's eye glow). A body made of nothing else (a ghost)
    keeps them all."""
    glow = [s for s in shapes if s.shader_ref >= 0 and src.type_of(s.shader_ref) == "BSEffectShaderProperty"]
    if not glow or len(glow) == len(shapes):
        return shapes, []
    return [s for s in shapes if s not in glow], [
        s.name.decode("latin-1", "replace") if isinstance(s.name, bytes) else str(s.name) for s in glow]


def one_shot_clips(graphs) -> set:
    """Clip file stems (lower case) that Skyrim's graphs only ever play once (every hkbClipGenerator of the file in
    single-play or count mode, none looping or ping-pong). An `in_place` template keeps its loops in place (the dragon's
    glide carried its body 29 m ahead of the actor and back) but these keep Skyrim's travel: Starfield's landing and
    hover path builders end the path the clip's travel short of the point (the dragon's landing approach: 29 m forward
    and 29 m down; with none, the path ended on the player and it never landed: runs 47, 48, 2026-12-19)."""
    modes = {}
    for g in graphs.values():
        for n in g.get("nodes", {}).values():
            if n.get("class") == "hkbClipGenerator" and n.get("animation"):
                stem = re.split(r"[\\/]", str(n["animation"]))[-1].rsplit(".", 1)[0].lower()
                modes.setdefault(stem, set()).add(n.get("mode"))
    return {s for s, m in modes.items() if m and not m & LOOPING_MODES}


LOOPING_MODES = {1, 3}          # hkbClipGenerator mode: 0 single play, 1 looping, 2 user controlled, 3 ping-pong, 4 count


def root_motion(block, frames: int, rootmotion, fps: float = 30.0, in_place: bool = False):
    """(F, 3) metres / (F, 4) Root track of a motion block over a clip of `frames` at fps, or (None, None). in_place:
    its turn only, no travel (a flyer's clips: the dragon's glide carried its body 29 m ahead of the actor and back)."""
    from fo4sf.retarget import SKYRIM_M_PER_UNIT
    if not block:
        return None, None
    m = rootmotion.from_annotations(rootmotion.motion_annotations(block), frames, fps)
    if m is None:
        return None, None
    t, q = rootmotion.root_track(m, SKYRIM_M_PER_UNIT)
    return (t * 0.0 if in_place else t), q


def gearfit_find_texconv(given):
    import gear_fit
    return gear_fit.find_texconv(given)


if __name__ == "__main__":
    sys.exit(main())
