"""A Skyrim NPC's AI packages as Starfield packages, and the NPC placed in its converted interior (docs/npc/schedules.md).

    python -I scripts\\npc\\make_schedule.py --skyrim "<Skyrim SE>\\Data\\Skyrim.esm" --starfield "<Starfield>\\Data\\Starfield.esm" ^
        --npc Orgnar --work C:\\Modding\\work\\s2s\\riverwood_doors --faces "<S2S Face Test>\\faces.json"

Writes <work>\\actors.json, which PluginSpike reads (ACTORS=<that file>) while it builds the interiors into FO4Port.esm.
Per NPC: its name, sex, the Skyrim cell (must be one of the batch's: <work>\\cells.txt lists them), its Skyrim position /
rotation (units, as cell.json), the vanilla Starfield NPC to copy (the template face_fit.py used for that NPC, from
faces.json; else one of the same sex there), and its packages in order. Each package: same schedule; the Starfield
package template for the Skyrim one (SKY_TO_SF, else the same EditorID); and the inputs that carry over, matched by input
NAME between the two templates (a template lists its inputs as UNAM index + BNAM name; a package's values come in the
order of its own UNAM indexes). Locations: "near reference" keeps the Skyrim reference (PluginSpike points at our placed
copy, or places a Starfield XMarker at its spot when we did not place it) with the radius in metres; "in cell" becomes
our cell. Inputs Starfield's template has and Skyrim's does not keep the values of the vanilla package PluginSpike copies.
"""
import argparse
import json
import math
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)

from fo4sf import packages, skyrimnpc, skyrimrefs  # noqa: E402
import ref_links  # noqa: E402

U = 70.0
FACE_PLUGIN = "S2SFaceTest.esm"           # face_fit.py --test-plugin's output, next to its faces.json
# Skyrim package templates -> Starfield's (owner's package_survey.py 2026-11-08: Starfield has Sandbox (577 uses),
# Travel, Sit, Sleep, ...; Skyrim's SandboxWorking = travel, unlock doors, sandbox: Starfield's Sandbox procedure list)
SKY_TO_SF = {"sandboxworking": "Sandbox", "sandbox": "Sandbox", "sleep": "Sleep", "travel": "Travel", "sit": "Sit",
             "eat": "Sandbox", "sandboxworkingmultilocation": "Sandbox", "carryanddropitem": "Sandbox",
             "sandboxmultilocation": "Sandbox",
             # 2026-12-06 (owner: Whiterun's guards bunched by Dragonsreach): Skyrim's hold guards' package outside the
             # civil war is CWPatrolAndGuardContestedHold, a patrol along the guard's linked reference (a post: one
             # marker); its contested-hold branch (CWLinkGuardContested*) has no counterpart and is not converted.
             # SitTarget (the guardhouse's bed and chair, by linked reference) is Starfield's Sit
             "cwpatrolandguardcontestedhold": "Patrol", "sittarget": "Sit"}
# 2026-11-15 (owner: Faendal stays inside all day; his actors.json: FaendalWork7x12, SandboxWorkingMultiLocation, and
# three CarryFirewood runs, CarryAndDropItem, left out for want of a Starfield template): Starfield has no
# multi-location sandbox or carry procedure, so these become a Sandbox at their FIRST location input (the work spot /
# the woodpile); later location inputs are skipped (noted).
FIRST_LOCATION_ONLY = {"sandboxworkingmultilocation", "carryanddropitem", "sandboxmultilocation"}
# 2026-11-30 (Whiterun: Kodlak's day, KodlakPutterAroundInQuarters, and Riverwood's HodSleepingGiant19x3 are
# SandboxMultiLocation, the non-working twin): the same rule, a Sandbox at its first location
# An NPC left with no package at all (Whiterun 2026-11-30: Balgruuf, Irileth, Proventus - their own packages are the
# civil war's, their throne-room day comes from quest aliases, not converted yet) gets a sandbox around its own Skyrim
# spot, as Skyrim's DefaultSandboxEditorLocation512 (512 units), instead of whatever the copied template does.
FALLBACK_SANDBOX_RADIUS_M = 512 / 70.0
# Skyrim input -> Starfield input of another name, per Skyrim template (normalized names). 2026-11-17 (owner's build
# log: every Eat package listed "Eat Location (Location)" as kept vanilla, so FaendalEatStump / LucanRiverwoodEatInn
# ran at the copied vanilla package's location, not the stump / the inn; FaendalCarryFirewood had no input at all:
# its Carry Start is a reference, not a Location). Until carry-and-drop is rebuilt, its sandbox is at the carry start
# (the woodpile), CARRY_RADIUS_M around it (an assumption: Skyrim's carry has no radius).
# Skyrim templates whose specific-reference input is the furniture / idle marker to use: Starfield's own template's
# first single-reference input (Sit: Sit Target, UseIdleMarker: Marker) gets it
FURNITURE_TARGET = ("sit", "useidlemarker", "sittarget")
# 2026-12-06: Skyrim's Patrol "Patrol Start" is Starfield's "Path Start" (verified, Starfield.esm Patrol [00002CE0]:
# Path Start, Patrol Radius, Repeatable?, Start At Nearest?, ...); CWPatrolAndGuardContestedHold names them PathStart,
# PointRadius, Repeatable, StartAtNearestPoint
INPUT_ALIAS = {"eat": {"eatlocation": "location"}, "carryanddropitem": {"carrystart": "location"},
               "patrol": {"patrolstart": "pathstart"},
               "cwpatrolandguardcontestedhold": {"pointradius": "patrolradius", "startatnearestpoint": "startatnearest"}}
# Skyrim templates left out whatever their inputs (2026-12-06, Whiterun's gate guard): a ForceGreet's Topic (what the NPC
# says) is not converted, so the copy keeps its vanilla package's topic (RI06_Sean_SceneInterruptedForceGreetPKG), and,
# always on and first, it held him at the holding spot (its wait location: where the package started) instead of the
# gate (his next package)
LEFT_OUT_TEMPLATES = {"forcegreet": "its Topic (what the NPC says) is not converted; the copy would play its vanilla "
                                    "package's topic and hold the NPC where it started"}
# float inputs that are distances: Skyrim units -> Starfield metres (Starfield's own Patrol Radius is 2.0; Skyrim's
# guards' 150 units = 2.14 m; it was written as 150, i.e. 150 m)
DISTANCE_FLOATS = {"patrolradius", "pointradius"}
CARRY_RADIUS_M = 2.0
# 2026-12-04 (owner: Severio Pelagia slept all day): a package whose place is outside the batch (his farm work, 8-20 at
# Pelagia Farm outside Whiterun's walls) used to be left out, and in its hours the NPC had only "sleep any time" left.
# It is kept, near the NPC's editor location (home) instead, at most STAND_IN_RADIUS_M around it (an assumption: a
# house's size), until that place is converted; its own place comes back by itself then.
STAND_IN_RADIUS_M = 8.0
# inputs set on the Starfield side whatever Skyrim had (by normalized Starfield input name): Starfield has no Eat
# template; its NPCs eat while sandboxing (Allow Eating / Allow Sitting)
FORCE = {"eat": {"alloweating": True, "allowsitting": True}}
# until furniture / idle markers are converted (beds, chairs, the bar-lean marker are statics in our interiors) a sandbox
# whose Skyrim inputs allow only furniture / idle markers has nothing to do inside its radius, and the NPC leaves it
# (owner 2026-11-08: Orgnar stood behind the bar for a moment, then walked off): let it wander inside the radius
NO_FURNITURE = {"allowwandering": True}
# Skyrim's sandbox Energy is 0-100 (vanilla 50), and so is Starfield's: 2026-11-16 (owner's energy_survey.py on
# Starfield.esm, verified): 519 of its 577 Sandbox packages use 50, the rest 0-60 (a few 200 / 500); every Sleep and
# SandboxAndKeepEyeOn package 50. The earlier x 0.01 (from ShopkeeperSchedules.esm, a mod's 0.1-0.8) gave our NPCs 0.5,
# next to no energy: Hilde kept her chair, Alvor his standing spot (owner, in game). Kept as is, within 0-100.
# 2026-11-17 (owner: "let's do as the player sees it most of the game, with a note that the goal eventually is to
# convert them all after other aspects of the conversion are fleshed out"): a package with conditions is converted
# when its conditions hold in Riverwood as a player finds it after arriving - the arrival quests finished, every other
# quest not started - and left out (noted) when they fail there, depend on play (time, weather, distance: Starfield
# conditions not written yet) or on a script's state. Quest-driven packages come back when quests are converted.
SETTLED_QUESTS = ("MQ102", "MQ102A", "DialogueRiverwoodIntroScene", "DialogueRiverwood_Revised")
ENERGY_SCALE = 1.0
PLAYER_REF = 0x14
UNIQUE = 0x20                         # ACBS flags (xEdit TES5: Unique)
GUARD_FACTION = "IsGuardFaction"      # every Skyrim guard's (town_npcs.py)
ENERGY_MAX = 100.0


def sf_schedule(s):
    """A Skyrim PSDT schedule as Starfield's: xEdit (wbDefinitionsCommon wbPackagePSDTMonthValueToStr) stores the month
    one higher in records of form version >= 122 (Starfield's are 582): Skyrim's -1 "any" is Starfield's 0, and a -1
    written into a Starfield package is no month at all (verified against ShopkeeperSchedules.esm: all 297 packages,
    the always-on ones too, have month 0). Day of week, date, hour, minute, duration carry over."""
    if not s:
        return s
    out = dict(s)
    out["month"] = s["month"] + 1 if s["month"] >= -1 else 0
    return out


def norm(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def value_indexes(p):
    """The UNAM index of each data input value of a parsed package / template, in value order."""
    return [n["index"] for n in p["input_names"] if n["name"] is None][:len(p["inputs"])]


def definitions(p):
    """{UNAM index: name} of a template's inputs."""
    return {n["index"]: n["name"] for n in p["input_names"] if n["name"] is not None}


def ref_place(ix, fid):
    """(position units, rotation radians) of a placed reference."""
    d = next((d for s, d in ix.subs(fid) if s == b"DATA" and len(d) >= 24), None)
    if d is None:
        return None, None
    v = struct.unpack_from("<6f", d)
    return [round(c, 3) for c in v[:3]], [round(c, 5) for c in v[3:]]


def exterior_cells(sky, formids_path):
    """{Skyrim exterior CELL FormID} holding at least one reference the installed exterior converted (its formids.json
    "refs": Skyrim ref key "XXXXXX:Skyrim.esm" -> our FormID): the converted outdoors, where a package location may
    point (2026-11-12, owner: "can we convert outside stuff, so they can walk around Riverwood, go inside and out")."""
    with open(formids_path, encoding="utf-8") as fh:
        refs = json.load(fh).get("refs") or {}
    out = set()
    for k in refs:
        m = re.match(r"^([0-9A-Fa-f]{6}):Skyrim\.esm$", k)
        if m:
            c = sky.cell_of.get(int(m.group(1), 16))
            if c is not None:
                out.add(c)
    return out


def moment_world(sky, skyrim_path, moment="settled"):
    """skyrimdialog.World of a new game (quests, globals, form lists from Skyrim.esm); 'settled': SETTLED_QUESTS
    finished. sky: a packages.Index of the same file (for the quests' FormIDs)."""
    from fo4sf import skyrimdialog as SD
    w = SD.world_from(skyrim_path)
    if moment == "settled":
        w.settled = {f for f in (sky.find_edid(b"QUST", q) for q in SETTLED_QUESTS) if f is not None}
    return w


def package_ctda(sky, pack_fid) -> list:
    """The package's own conditions (CTDA before its data inputs), parsed (skyrimdialog.parse_condition)."""
    from fo4sf import skyrimdialog as SD
    out = []
    for sig, d in sky.subs(pack_fid):
        if sig in (b"PKCU", b"ANAM", b"PLDT", b"PTDA"):
            break
        if sig == b"CTDA":
            c = SD.parse_condition(d)
            if c:
                out.append(c)
    return out


def condition_verdict(sky, pack_fid, world, speaker):
    """('keep' | 'ambient' | 'drop', reasons) of a package's conditions in the world (skyrimdialog.verdict)."""
    from fo4sf import skyrimdialog as SD
    return SD.verdict({"conditions": package_ctda(sky, pack_fid)}, speaker or {}, world)


def convert_package(sky, sf_tpls, pack_fid, cell_names, notes, keep_conditioned=False, keep_furniture_only=False,
                    ext_cells=None, world=None, speaker=None, links=None, guard=False, editor_here=True):
    """A Skyrim package as a Starfield one (actors.json row), or None (noted). links: a ref_links.Links, for patrol
    starts naming a marker (its chain) and, for a guard (guard=True), stand-ins at the load door for posts outside the
    converted area. A guard's package to a place in a world another build places (links.elsewhere) is left out (that
    build places the guard there), and so is any package that would fall back to the NPC's editor location when that
    location is not in this build (editor_here=False: a guard placed here from another world, at its post)."""
    p = packages.parse_pack(sky.subs(pack_fid))
    if not keep_conditioned and p["owner_quest"]:
        notes.append(f"{p['edid']}: left out (quest / conditions decide when Skyrim runs it: owned by a quest)")
        return None
    if not keep_conditioned and p["conditions"]:
        if world is None:
            notes.append(f"{p['edid']}: left out (quest / conditions decide when Skyrim runs it: "
                         f"{p['conditions']} conditions)")
            return None
        v, why = condition_verdict(sky, pack_fid, world, speaker)
        if v == "keep":
            notes.append(f"{p['edid']}: its {p['conditions']} conditions hold in settled Riverwood; converted without "
                         f"them")
        else:
            kinds = " ".join(why)
            what = ("needs its script" if " script" in kinds else
                    "needs Starfield conditions (time / weather / distance), not written yet" if v == "ambient" else
                    "does not run in settled Riverwood (quest-only or intro)")
            notes.append(f"{p['edid']}: left out, {what} ({'; '.join(why)})")
            return None
    tpl = packages.parse_pack(sky.subs(p["template"])) if p["template"] else None
    tname = (tpl or {}).get("edid") or ""
    if tname.lower() in LEFT_OUT_TEMPLATES:
        notes.append(f"{p['edid']}: left out: {LEFT_OUT_TEMPLATES[tname.lower()]}")
        return None
    sf_name = SKY_TO_SF.get(tname.lower(), tname)
    sf = sf_tpls.get(sf_name.lower())
    if sf is None:
        notes.append(f"{p['edid']}: Skyrim template {tname!r} has no Starfield template {sf_name!r}; left out")
        return None
    sky_names = definitions(tpl) if tpl else {}
    sf_names = definitions(sf["pack"])
    sf_values = value_indexes(sf["pack"])
    by_name = {}
    for i in sf_values:
        by_name.setdefault(norm(sf_names.get(i)), i)
    inputs, skipped, drop = {}, [], None
    first_loc = tname.lower() in FIRST_LOCATION_ONLY
    alias = INPUT_ALIAS.get(tname.lower(), {})
    furn_idx = target_index(sf) if tname.lower() in FURNITURE_TARGET else None
    for k, (inp, idx) in enumerate(zip(p["inputs"], value_indexes(p))):
        name = sky_names.get(idx)
        if furn_idx is not None and str(furn_idx) not in inputs and is_specific_ref(inp):
            # 2026-11-30 (owner: Whiterun's stall keepers never seen; Jenassa gone): Skyrim's Sit / UseIdleMarker
            # names its furniture (Carlotta's stall lean 02BE20); Starfield's Sit Target / Marker got nothing, so the
            # copied vanilla package kept its own target - a chair in Neon (CF06_Chair01Ref) - and they walked there
            ref = inp["value"]["value"]
            why = furniture_ref_missing(sky, ref, cell_names, ext_cells)
            other = links.placed_elsewhere(ref) if why and guard and links is not None else None
            if other:
                notes.append(f"{p['edid']}: left out: its furniture {sky.edid(ref) or f'{ref:08X}'} is in {other}, "
                             "whose build places the guard there")
                return None
            door = (links.stand_in(ref) if why and guard and links is not None and links.area(ref) is None
                    else None)
            if door and "travel" in sf_tpls:
                # 2026-12-06: a guard's post outside the walls (Whiterun's gate guard: WhiterunGateGuardTravel, a
                # SitTarget on a marker in Tamriel) -> a Travel to where one comes in through the nearest load door
                notes.append(f"{p['edid']}: its furniture {sky.edid(ref) or f'{ref:08X}'} {why}: a Travel inside "
                             f"the load door {links.nodes[door]['door']} instead")
                return stand_in_travel(p, sf_tpls["travel"], links.nodes[door], door)
            if why:
                drop = f"its furniture {sky.edid(ref) or f'{ref:08X}'} {why}"
                continue
            if guard and not editor_here and links is not None and links.area(ref) == "exterior" and "travel" in sf_tpls:
                # 2026-12-07: a guard placed here from another world (Whiterun's gate guard, outside the gate) at a post
                # that is outdoor furniture (SoldierWallIdle 000F50D5): this build places outdoor furniture only around
                # its own town, so a Travel to the spot (no wall lean), as the other gate guard's
                fpos, frot = ref_place(sky, ref)
                notes.append(f"{p['edid']}: its furniture {sky.edid(ref) or f'{ref:08X}'} is outdoors, away from this "
                             "build's furniture: a Travel to its spot instead")
                return stand_in_travel(p, sf_tpls["travel"], {"pos": fpos, "rot": frot, "base": None},
                                       skyrimrefs.formkey(ref, "Skyrim.esm"), "(its post: outdoor furniture)")
            inputs[str(furn_idx)] = {"kind": "ref", "source": skyrimrefs.formkey(ref, "Skyrim.esm"), "skyrim": name}
            continue
        if furn_idx is not None and str(furn_idx) not in inputs and is_linked_ref(inp):
            # 2026-12-06: SitTarget by linked reference (Whiterun's guardhouse: the guard's bed / chair): the NPC's own
            # link, which PluginSpike points at the furniture it places
            inputs[str(furn_idx)] = {"kind": "linked_ref", "keyword": None, "skyrim": name}
            continue
        target = by_name.get(alias.get(norm(name), norm(name)))
        v = inp["value"]
        if (alias.get(norm(name)) == "location" and (inp["type"] or "").lower() == "singleref"
                and isinstance(v, dict) and v.get("type") == 0 and v.get("value")):
            # a specific reference standing in for a location (carry start): near that reference
            inp = dict(inp, type="Location")
            v = {"type": 0, "value": v["value"], "radius": CARRY_RADIUS_M * U, "type_name": "Near reference"}
        if first_loc and inp["type"].lower() == "location":
            if "location" not in by_name or str(by_name["location"]) in inputs:
                skipped.append(f"{name or idx} (Location: only the first is kept)")
                continue
            target = by_name["location"]
        if target is None:
            skipped.append(f"{name or idx} ({inp['type']})")
            continue
        t = inp["type"].lower()
        if t in ("singleref", "targetselector") and is_linked_ref(inp):
            # the NPC's own (keyword-less) linked reference: PluginSpike gives the ACHR Skyrim's links (ref_links)
            inputs[str(target)] = {"kind": "linked_ref", "keyword": None, "skyrim": name}
            continue
        if (t in ("singleref", "targetselector") and is_keyworded_link(inp) and str(target) not in inputs
                and norm(sf_names.get(target)) == "pathstart" and sky.edid(v["value"])):
            # 2026-12-06 (owner: guards "not exactly the same as Skyrim"): a patrol along the NPC's link of one
            # keyword (Whiterun's porch round: DragonsreachPorchPatrol); main() keeps the package only for an NPC whose
            # link of that keyword reaches the converted area, and PluginSpike makes the keyword (S2S_<keyword>)
            inputs[str(target)] = {"kind": "linked_ref", "keyword": sky.edid(v["value"]), "skyrim": name}
            continue
        if (t in ("singleref", "targetselector") and is_specific_ref(inp) and links is not None
                and norm(sf_names.get(target)) == "pathstart"):
            # a patrol starting at a named marker (Nazeem's, Ysolda's walks): that marker and its chain
            k = links.route(v["value"], p["edid"])
            if k:
                inputs[str(target)] = {"kind": "chain_ref", "source": k, "skyrim": name}
            else:
                skipped.append(f"{name or idx} (its start is outside the converted area)")
            continue
        if t == "bool":
            inputs[str(target)] = {"kind": "bool", "value": bool(v), "skyrim": name}
        elif t == "float":
            f = float(v)
            if norm(name) == "energy":
                f = round(min(max(f * ENERGY_SCALE, 0.0), ENERGY_MAX), 4)
            elif norm(name) in DISTANCE_FLOATS:
                f = round(f / U, 3)
            inputs[str(target)] = {"kind": "float", "value": f, "skyrim": name}
        elif t in ("int", "integer"):
            inputs[str(target)] = {"kind": "int", "value": int(v), "skyrim": name}
        elif t == "location" and isinstance(v, dict):
            loc = {"kind": "location", "radius_m": round((v.get("radius") or 0) / U, 3), "skyrim": name}
            if v["type"] == 0 and v["value"]:
                pos, rot = ref_place(sky, v["value"])
                info = sky.name_of(v["value"])
                where = (info.get("cell") or {}).get("edid")
                if where not in cell_names:
                    if ext_cells and sky.cell_of.get(v["value"]) in ext_cells and pos is not None:
                        # outdoors, in the converted exterior: PluginSpike places a persistent XMarker there (EXTERIOR_DIR)
                        loc.update(type="near_exterior_reference", source=skyrimrefs.formkey(v["value"], "Skyrim.esm"),
                                   pos=pos, rot=rot, base=(info.get("base") or {}).get("edid"), cell="exterior")
                        inputs[str(target)] = loc
                        continue
                    other = (links.placed_elsewhere(v["value"]) if guard and links is not None
                             and v["value"] != PLAYER_REF else None)
                    if other:
                        notes.append(f"{p['edid']}: left out: its location {name} is in {other}, whose build places "
                                     "the guard there")
                        return None
                    door = (links.stand_in(v["value"]) if guard and links is not None and v["value"] != PLAYER_REF
                            else None)
                    if door:
                        # 2026-12-06 (owner: the gate guards stood by Dragonsreach with the rest): a guard's post
                        # outside the walls (Tamriel) -> where one comes in through the nearest load door
                        node = links.nodes[door]
                        loc.update(type="near_exterior_reference", source=door, pos=node["pos"], rot=node["rot"],
                                   base=node["base"], cell="exterior",
                                   stand_in=f"near a reference in {where or 'the exterior'}, outside the batch: "
                                            f"inside the load door {node['door']}")
                        notes.append(f"{p['edid']}: its location {name} is outside the converted area: inside the "
                                     f"load door {node['door']} instead")
                        inputs[str(target)] = loc
                        continue
                    if not editor_here:
                        notes.append(f"{p['edid']}: left out: its location {name} is in {where or 'another world'}, "
                                     "and the NPC's editor location is not in this build either")
                        return None
                    loc.update(type="near_editor_location", radius_m=min(loc["radius_m"], STAND_IN_RADIUS_M) or STAND_IN_RADIUS_M,
                               stand_in=f"near a reference in {where or 'the exterior'}, outside the batch")
                    notes.append(f"{p['edid']}: its location {name} is near a reference in {where or 'the exterior'}, "
                                 "outside the batch: near the NPC's editor location instead")
                    inputs[str(target)] = loc
                    continue
                loc.update(type="near_reference", source=skyrimrefs.formkey(v["value"], "Skyrim.esm"), pos=pos, rot=rot,
                           base=(info.get("base") or {}).get("edid"),
                           cell=(info.get("cell") or {}).get("edid"))
            elif v["type"] == 1 and v["value"]:
                e = sky.edid(v["value"])
                if e not in cell_names and not editor_here:
                    notes.append(f"{p['edid']}: left out: its location {name} is the cell {e}, outside the batch, and "
                                 "the NPC's editor location is not in this build either")
                    return None
                if e not in cell_names:
                    loc.update(type="near_editor_location", radius_m=min(loc["radius_m"], STAND_IN_RADIUS_M) or
                               STAND_IN_RADIUS_M, stand_in=f"the cell {e}, outside the batch")
                    notes.append(f"{p['edid']}: its location {name} is the cell {e}, outside the batch: "
                                 "near the NPC's editor location instead")
                    inputs[str(target)] = loc
                    continue
                loc.update(type="in_cell", cell=e)
            elif v["type"] in (2, 3, 12):
                if v["type"] == 3 and not editor_here:
                    notes.append(f"{p['edid']}: left out: its location {name} is the NPC's editor location, not in "
                                 "this build")
                    return None
                loc.update(type={2: "near_package_start", 3: "near_editor_location", 12: "near_self"}[v["type"]])
            else:
                notes.append(f"{p['edid']}: location type {v['type_name']} not translated yet; vanilla value kept")
                continue
            inputs[str(target)] = loc
        else:
            skipped.append(f"{name or idx} ({inp['type']})")
    if furn_idx is not None and str(furn_idx) not in inputs and not drop:
        # without its own target the copied vanilla Sit / UseIdleMarker package keeps a vanilla reference elsewhere
        drop = "it names no furniture of its own (Skyrim finds one by type: not translated yet)"
    if drop:
        notes.append(f"{p['edid']}: left out: {drop} (NPCs outside the converted interiors come later)")
        return None
    extra = dict(FORCE.get(tname.lower(), {}))
    if sf_name.lower().startswith("sandbox") and not keep_furniture_only:
        extra.update(NO_FURNITURE)
    for k, val in extra.items():
        if k in by_name:
            inputs[str(by_name[k])] = {"kind": "bool", "value": val, "skyrim": f"({sf_names.get(by_name[k])} set)"}
    if skipped:
        notes.append(f"{p['edid']}: inputs without a Starfield counterpart kept vanilla: {skipped}")
    return {"edid": "S2S_" + p["edid"], "skyrim": p["edid"], "schedule": sf_schedule(p["schedule"]),
            "skyrim_schedule": p["schedule"], "speed": p["speed"],
            "skyrim_template": tname, "sf_template": sf_name, "sf_template_form": f"{sf['form']:08X}",
            "conditions_dropped": p["conditions"], "inputs": inputs}


def is_linked_ref(inp) -> bool:
    """A package input naming the NPC's own keyword-less linked reference (SingleRef 'Linked reference', no keyword)."""
    v = inp.get("value")
    return ((inp.get("type") or "").lower() in ("targetselector", "singleref") and isinstance(v, dict)
            and v.get("type") == 3 and not v.get("value"))


def is_keyworded_link(inp) -> bool:
    """A package input naming the NPC's linked reference of one keyword (SingleRef 'Linked reference' + keyword)."""
    v = inp.get("value")
    return ((inp.get("type") or "").lower() in ("targetselector", "singleref") and isinstance(v, dict)
            and v.get("type") == 3 and bool(v.get("value")))


def links_of_any(sky, ref) -> bool:
    """Whether a placed reference has any keyword-less Skyrim link (XLKR)."""
    return any(kw == 0 for kw, _r in ref_links.links_of(sky, ref))


START_STEP = 64.0      # units (0.9 m): a second guard starting at the same post stands this far to its right


def side_by_side(used, st):
    """st's position, moved START_STEP to the right (of its rotation) per guard already starting there (the day and the
    night guard of one post or round), so two are not placed inside each other."""
    key = (st["cell"], tuple(round(c) for c in st["pos"]))
    n = used.get(key, 0)
    used[key] = n + 1
    yaw = (st.get("rot") or [0.0, 0.0, 0.0])[2]
    x, y, z = st["pos"]
    return [round(x + n * START_STEP * math.cos(yaw), 3), round(y - n * START_STEP * math.sin(yaw), 3), z]


def link_keywords(pk):
    """The Skyrim keywords (EditorIDs) the converted packages' linked-reference inputs read."""
    return {v["keyword"] for p in pk if p for v in p["inputs"].values()
            if v.get("kind") == "linked_ref" and v.get("keyword")}


def start_of(own_links, pk, nodes, place=None):
    """{"cell", "pos", "rot", "why"} of where a guard starts (2026-12-06, owner: "When i start the game they all start
    in the same spot and walk over to where theyre going but in skyrim they all already are usually at their spots"):
    its post, the first node its links reach (a post, a round's first marker, its bed / chair, a stand-in), else the
    place its first package goes to (a location near a reference; with place(source) -> (cell, pos, rot) | None also
    the furniture it uses: the gate guard's wall idle); None if neither is in the converted area."""
    for l in own_links:
        n = nodes.get(l["target"])
        if n and n.get("pos") and n.get("cell"):
            return {"cell": n["cell"], "pos": list(n["pos"]), "rot": list(n.get("rot") or [0.0, 0.0, 0.0]),
                    "why": f"its link {n.get('skyrim') or l['target']}"}
    for p in pk:
        for v in (p or {}).get("inputs", {}).values():
            if v.get("kind") == "location" and v.get("type") in ("near_reference", "near_exterior_reference") \
                    and v.get("pos") and v.get("cell"):
                return {"cell": v["cell"], "pos": list(v["pos"]), "rot": list(v.get("rot") or [0.0, 0.0, 0.0]),
                        "why": f"{p['edid']}'s {v.get('skyrim')}"}
            got = place(v["source"]) if place and v.get("kind") == "ref" and v.get("source") else None
            if got:
                return {"cell": got[0], "pos": list(got[1]), "rot": list(got[2] or [0.0, 0.0, 0.0]),
                        "why": f"{p['edid']}'s {v.get('skyrim')}"}
    return None


def post_of(sky, achr, packs, runs=None):
    """The Skyrim reference a guard's day starts at (2026-12-07): the place the first of its packages that runs at the
    start of a game goes to (runs(package FormID) -> bool; all run without it), in priority order: its linked
    reference (of the input's keyword, if any), a reference it names (furniture, a location near a reference; not the
    player); else its first keyword-less link; None. Whiterun's upper porch guard: his porch round (a keyworded link
    into WhiterunDragonsreachWorld), not his plain link to the exterior patrol outside the walls."""
    links = ref_links.links_of(sky, achr)
    for pf in packs:
        if runs is not None and not runs(pf):
            continue
        pp = packages.parse_pack(sky.subs(pf))
        if pp["owner_quest"]:                                   # a quest's (convert_package leaves them out)
            continue
        for inp in pp["inputs"]:
            v = inp.get("value")
            if is_linked_ref(inp) or is_keyworded_link(inp):
                kw = v.get("value") or 0
                ref = next((r for k, r in links if k == kw), None)
                if ref is not None:
                    return ref
                continue
            if is_specific_ref(inp) and v["value"] != PLAYER_REF:
                return v["value"]
            if (inp.get("type") or "").lower() == "location" and isinstance(v, dict) and v.get("value")                     and v.get("type") == 0 and v["value"] != PLAYER_REF:
                return v["value"]
    return next((r for k, r in links if k == 0), None)


def runs_at_start(sky, world, speaker):
    """runs(package FormID) for post_of: a package whose conditions do not leave it out at the moment read
    (condition_verdict 'drop'); every package runs without a world."""
    if world is None:
        return None
    return lambda pf: not package_ctda(sky, pf) or condition_verdict(sky, pf, world, speaker)[0] != "drop"


def is_specific_ref(inp) -> bool:
    """A package input naming one reference (TargetSelector / SingleRef, 'Specific reference')."""
    v = inp.get("value")
    return ((inp.get("type") or "").lower() in ("targetselector", "singleref") and isinstance(v, dict)
            and v.get("type") == 0 and bool(v.get("value")))


def furniture_ref_missing(sky, ref, cell_names, ext_cells):
    """None when a Skyrim reference is furniture this build places (a FURN / IDLM reference in a converted interior,
    or outdoors in the converted exterior: make_furniture.py makes both); else why not."""
    info = sky.name_of(ref)
    if ((info.get("base") or {}).get("type") or "") not in ("FURN", "IDLM"):
        return f"is not furniture ({(info.get('base') or {}).get('type')})"
    if (info.get("cell") or {}).get("edid") in cell_names:
        return None
    if ext_cells and sky.cell_of.get(ref) in ext_cells:
        return None
    return f"is in {(info.get('cell') or {}).get('edid') or 'the exterior'}, outside the batch"


def target_index(sf_tpl):
    """The UNAM index of a Starfield template's first single-reference input (Sit: the furniture to use), or None."""
    for idx, inp in zip(value_indexes(sf_tpl["pack"]), sf_tpl["pack"]["inputs"]):
        if (inp.get("type") or "").lower() in ("singleref", "target"):
            return idx
    return None


def parse_sit_at(specs) -> dict:
    """--sit-at NPC=SKYRIMREF:HOUR:MINUTES ... -> {npc lower: [(ref formkey, hour, minutes)]}."""
    out = {}
    for spec in specs or []:
        npc, _, rest = spec.partition("=")
        parts = rest.split(":")
        if not npc or len(parts) != 3:
            raise ValueError(f"--sit-at {spec!r}: expected NPC=SKYRIMREF:HOUR:MINUTES, e.g. Alvor=0D6987:8:720")
        ref = parts[0].upper().rjust(6, "0")
        out.setdefault(npc.strip().lower(), []).append((f"{ref}:Skyrim.esm", int(parts[1]), int(parts[2])))
    return out


def location_indexes(sf_tpl) -> list:
    """The UNAM indexes of a Starfield template's Location inputs."""
    return [idx for idx, inp in zip(value_indexes(sf_tpl["pack"]), sf_tpl["pack"]["inputs"])
            if (inp.get("type") or "").lower() == "location"]


def sit_package(npc_edid, ref, hour, minutes, sf_tpl, n=0, place=None):
    """A package of Starfield's Sit template that sends the NPC into one furniture reference for a time of day
    (2026-11-16, work_spot_usage.py on Starfield.esm: its own NPCs reach work spots through Sit packages naming the
    reference, e.g. UC07_Gel_Sit_Weld on a welder, and linked references; a sandbox only places Alvor in his forge
    during a passtime). PluginSpike resolves the Skyrim reference to the furniture it places for it."""
    idx = target_index(sf_tpl)
    if idx is None:
        return None
    inputs = {str(idx): {"kind": "ref", "source": ref, "skyrim": "(--sit-at)"}}
    # 2026-11-16 (owner, in game: with the Sit package running Alvor stood wherever he was put and never set off): the
    # copied vanilla package keeps its own Location inputs (somewhere in its own world) unless they are set; every one
    # goes to the furniture's spot (place: a location input as convert_package writes them)
    if place:
        for li in location_indexes(sf_tpl):
            inputs[str(li)] = dict(place, skyrim="(--sit-at place)")
    return {"edid": f"S2S_{npc_edid}SitAt{ref.split(':')[0]}" + (f"_{n}" if n else ""), "skyrim": None,
            "schedule": {"month": 0, "day_of_week": -1, "date": 0, "hour": hour, "minute": -1, "duration_min": minutes},
            "skyrim_schedule": None, "speed": 0, "skyrim_template": None, "sf_template": "Sit",
            "sf_template_form": f"{sf_tpl['form']:08X}", "conditions_dropped": 0,
            "inputs": inputs}


def fallback_sandbox(edid, sf_tpl):
    """A Starfield Sandbox package around the NPC's own spot (near editor location, FALLBACK_SANDBOX_RADIUS_M), any
    time, for an NPC none of whose Skyrim packages converted; None without a Location input on the template."""
    locs = location_indexes(sf_tpl)
    if not locs:
        return None
    inputs = {str(locs[0]): {"kind": "location", "radius_m": round(FALLBACK_SANDBOX_RADIUS_M, 3),
                             "type": "near_editor_location", "skyrim": "(fallback: none of its packages converted)"}}
    return {"edid": f"S2S_{edid}FallbackSandbox", "skyrim": None,
            "schedule": {"month": 0, "day_of_week": -1, "date": 0, "hour": -1, "minute": -1, "duration_min": 0},
            "skyrim_schedule": None, "speed": 0, "skyrim_template": None, "sf_template": "Sandbox",
            "sf_template_form": f"{sf_tpl['form']:08X}", "conditions_dropped": 0, "inputs": inputs}


def stand_in_travel(p, sf_tpl, node, door, why="(stand-in: its post is outside the converted area)"):
    """A Starfield Travel package to a stand-in node (ref_links: inside a load door), or to an outdoor spot (door: its
    Skyrim reference key), in the Skyrim package's hours."""
    locs = location_indexes(sf_tpl)
    inputs = {}
    if locs:
        inputs[str(locs[0])] = {"kind": "location", "radius_m": 1.0, "type": "near_exterior_reference", "source": door,
                                "pos": node["pos"], "rot": node["rot"], "base": node["base"], "cell": "exterior",
                                "skyrim": why}
    return {"edid": "S2S_" + p["edid"], "skyrim": p["edid"], "schedule": sf_schedule(p["schedule"]),
            "skyrim_schedule": p["schedule"], "speed": p["speed"], "skyrim_template": "(stand-in)",
            "sf_template": "Travel", "sf_template_form": f"{sf_tpl['form']:08X}",
            "conditions_dropped": p["conditions"], "inputs": inputs}


def fallback_patrol(edid, sf_tpl):
    """A Starfield Patrol package along the NPC's own linked reference, any time, for an NPC none of whose Skyrim
    packages converted but which Skyrim links to a post / patrol (2026-12-06: Whiterun's jail guards have no package
    of their own and link to the jail's patrol markers and chair); None without a reference input on the template."""
    idx = target_index(sf_tpl)
    if idx is None:
        return None
    inputs = {str(idx): {"kind": "linked_ref", "keyword": None,
                         "skyrim": "(fallback: none of its packages converted; its linked reference)"}}
    return {"edid": f"S2S_{edid}FallbackPatrol", "skyrim": None,
            "schedule": {"month": 0, "day_of_week": -1, "date": 0, "hour": -1, "minute": -1, "duration_min": 0},
            "skyrim_schedule": None, "speed": 0, "skyrim_template": None, "sf_template": "Patrol",
            "sf_template_form": f"{sf_tpl['form']:08X}", "conditions_dropped": 0, "inputs": inputs}


def load_sf_templates(path, markers=None):
    """({template EditorID lower: {form, pack}}, XMarker STAT FormID or None) of Starfield.esm. markers: a dict to fill
    with the patrol / post marker bases PluginSpike places for linked chains ("patrol_marker": IDLM PatrolIdleMarker,
    "xmarker_heading": STAT XMarkerHeading; FormID or None)."""
    ix = packages.Index(path)
    out, xmarker = {}, None
    try:
        for fid in ix.by_type.get(b"PACK", []):
            p = packages.parse_pack(ix.subs(fid), starfield=True)
            if p["type"] == packages.TEMPLATE and p["edid"]:
                out.setdefault(p["edid"].lower(), {"form": fid, "pack": p})
        if ix.kind(0x3B) == "STAT" and (ix.edid(0x3B) or "").lower() == "xmarker":
            xmarker = 0x3B
        else:
            xmarker = ix.find_edid(b"STAT", "XMarker")
        if markers is not None:
            markers["patrol_marker"] = ix.find_edid(b"IDLM", "PatrolIdleMarker")
            markers["prison_marker"] = ix.find_edid(b"DOOR", "PrisonMarker")
            markers["xmarker_heading"] = ix.find_edid(b"STAT", "XMarkerHeading")
    finally:
        ix.close()
    return out, xmarker


def jails(sky, faces_paths, links, notes):
    """The prison of each crime faction guard_convert.py made (its guards.json "crime_factions", among --faces), from
    Skyrim's FACT (2026-12-06, owner: "i can pay a fine but when they try to take me to jail they just keep entering
    dialogue"; docs/npc/guards.md stage 2): Starfield's PRIS entry is five references (verified, CrimeFactionUC: prison
    marker, ship landing marker, ship-cargo contraband container, inventory contraband container, companion wait
    marker); Skyrim's FACT has JAIL (a PrisonMarker door [00000004] whose XTEL leads into the cell, e.g.
    WhiterunPrisonMarker in WhiterunDragonsreachBasement), WAIT (the followers' marker), STOL (the stolen-goods chest)
    and PLCN (the player's belongings while jailed: no Starfield counterpart). Rows for prisons in the converted area:
    {"faction": {plugin, path, form_id, edid}, "prison": {source, pos, rot, cell}, "wait": {...} or None,
     "contraband": STOL's {...} or None}."""
    out = []
    for path in faces_paths or ():
        try:
            with open(path, encoding="utf-8") as fh:
                g = json.load(fh)
        except (OSError, ValueError):
            continue
        for cf in g.get("crime_factions") or ():
            fac = sky.find_edid(b"FACT", cf.get("skyrim") or "")
            if fac is None:
                continue
            fields = {s: struct.unpack_from("<I", d)[0] for s, d in sky.subs(fac)
                      if s in (b"JAIL", b"WAIT", b"STOL", b"PLCN") and len(d) >= 4}
            jail = fields.get(b"JAIL")
            if not jail:
                continue
            xtel = next((d for s, d in sky.subs(jail) if s == b"XTEL" and len(d) >= 4), None)
            spot = struct.unpack_from("<I", xtel)[0] if xtel else jail
            if links.area(spot) is None:
                notes.append(f"{cf.get('edid')}: its prison {sky.edid(spot) or f'{spot:08X}'} is in "
                             f"{links.where(spot)}, outside the converted area: no prison yet")
                continue

            def row(r):
                pos, rot = ref_place(sky, r)
                return {"source": skyrimrefs.formkey(r, "Skyrim.esm"), "pos": pos, "rot": rot, "cell": links.area(r),
                        "skyrim": sky.edid(r)} if pos is not None and links.area(r) is not None else None
            wait = fields.get(b"WAIT")
            stol = fields.get(b"STOL")
            out.append({"faction": {"plugin": g.get("plugin"), "path": os.path.join(os.path.dirname(path),
                                                                                       g.get("plugin") or ""),
                                    "form_id": cf.get("form_id"), "edid": cf.get("edid"), "skyrim": cf.get("skyrim")},
                        "prison": row(spot), "wait": row(wait) if wait else None,
                        "contraband": row(stol) if stol else None})
            notes.append(f"{cf.get('edid')}: prison {sky.edid(spot) or f'{spot:08X}'} in {links.area(spot)}"
                         + (f", followers wait at {sky.edid(wait) or f'{wait:08X}'}" if wait else "")
                         + (f", contraband into {stol:08X}" if stol else ""))
    return out


def is_guard(sky, fid):
    """Whether a Skyrim NPC is a guard: in IsGuardFaction, on its record or its factions template's."""
    seen = set()
    while fid and fid not in seen and sky.kind(fid) == "NPC_" and len(seen) < 8:
        seen.add(fid)
        n = skyrimnpc.parse_npc(sky.subs(fid), fid)
        if not (n["template"] and n["template_flags"] & skyrimnpc.TEMPLATE_FACTIONS):
            return any(sky.edid(f) == GUARD_FACTION for f, _r in n["factions"])
        fid = n["template"]
    return False


def pick_template(faces, edid, female):
    rows = [r for r in (faces or {}).get("npcs", []) if isinstance(r.get("test_npc"), dict)
            and r["test_npc"].get("template_form_id")]
    for r in rows:
        if r.get("edid", "").lower() == edid.lower():
            return r["test_npc"]["template_form_id"], f"faces.json: {edid}'s own template"
    for r in rows:
        if bool(r.get("female")) == female:
            return r["test_npc"]["template_form_id"], f"faces.json: {r.get('edid')}'s template (same sex)"
    return None, "no template in faces.json"


def face_npc(faces, edid, faces_path, plugin=""):
    """The NPC's own face-test NPC (face_fit.py --test-plugin: face, Skyrim hair, outfit, name, voice type and greetings):
    {"plugin", "path", "form_id"}; None when faces.json has no test NPC of its own for it."""
    for r in (faces or {}).get("npcs", []):
        t = r.get("test_npc")
        if r.get("edid", "").lower() == edid.lower() and isinstance(t, dict) and t.get("form_id"):
            path = r.get("_plugin_path") or plugin or                 os.path.join(os.path.dirname(os.path.abspath(faces_path)), FACE_PLUGIN)
            return {"plugin": os.path.basename(path), "path": path, "form_id": t["form_id"]}
    return None


def load_faces(paths, face_plugin=""):
    """Several faces.json-style files as one ({"npcs": [...]}): face_fit.py's faces.json and guard_convert.py's
    guards.json (2026-12-06). Each row remembers its plugin ("_plugin_path"): the file's own "plugin" next to it, else
    face_plugin for the first file, else S2SFaceTest.esm next to it. An NPC in an earlier file wins, except that a file
    naming its own plugin (guards.json) wins over face_fit's: 2026-12-07, Whiterun's two gate guards have faces of their
    own, so faces.json has them too, and they were placed as their face NPCs, without the guard's faction, crime faction
    or greetings (S2SGuards.esm's records)."""
    out, seen = {"npcs": []}, set()
    files = []
    for i, path in enumerate(p for p in paths if p):
        with open(path, encoding="utf-8") as fh:
            files.append((i, path, json.load(fh)))
    for i, path, d in sorted(files, key=lambda f: (not f[2].get("plugin"), f[0])):
        folder = os.path.dirname(os.path.abspath(path))
        plugin = os.path.join(folder, d["plugin"]) if d.get("plugin") else             (face_plugin if i == 0 and face_plugin else os.path.join(folder, FACE_PLUGIN))
        for r in d.get("npcs", []):
            key = (r.get("edid") or "").lower()
            if key in seen:
                continue
            seen.add(key)
            out["npcs"].append(dict(r, _plugin_path=plugin))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim", required=True)
    ap.add_argument("--starfield", required=True)
    ap.add_argument("--npc", action="append", required=True)
    ap.add_argument("--work", required=True, help="the interior batch work folder (cells.txt; actors.json is written there)")
    ap.add_argument("--faces", action="append", default=[],
                    help="face_fit.py's faces.json (vanilla template NPC per test NPC); repeatable: guard_convert.py's "
                         "guards.json too (its own plugin, S2SGuards.esm)")
    ap.add_argument("--moment", choices=("settled", "start", "none"), default="settled",
                    help="which moment of Skyrim conditioned packages are read at: settled (default: the Riverwood "
                         "arrival done, other quests not started), start (a new game), none (leave them all out)")
    ap.add_argument("--keep-conditioned", action="store_true",
                    help="keep packages with conditions / an owner quest (their conditions are not converted)")
    ap.add_argument("--keep-furniture-only", action="store_true",
                    help="keep Skyrim's Allow Wandering off on sandboxes (only once furniture / idle markers are converted)")
    ap.add_argument("--template-npc", default="", help="Starfield NPC FormID to copy instead (hex)")
    ap.add_argument("--face-plugin", default="", help="the face-test plugin (default: S2SFaceTest.esm next to --faces)")
    ap.add_argument("--exterior", default="", help="the installed exterior's staging folder (formids.json): package "
                                                   "locations near references in its converted cells are kept (NPCs "
                                                   "go outdoors); without it they are left out as before")
    ap.add_argument("--posts-elsewhere", action="append", default=[], metavar="WORLD",
                    help="a Skyrim worldspace another build places (2026-12-07: Tamriel for Whiterun's build, "
                         "WhiterunWorld for Riverwood's): a guard whose post is there is left out here (no stand-in), "
                         "and a guard Skyrim stores there whose post is here is placed here, at its post")
    ap.add_argument("--sit-at", action="append", default=[], metavar="NPC=SKYRIMREF:HOUR:MINUTES",
                    help="also give the NPC a Starfield Sit package into this Skyrim furniture reference for that time, "
                         "ahead of its own packages (A/B, 2026-11-16: does Alvor walk into his forge when a package "
                         "names it?), e.g. Alvor=0D6987:8:720")
    a = ap.parse_args(argv)
    sit_at = parse_sit_at(a.sit_at)
    notes = []
    cells_txt = os.path.join(a.work, "cells.txt")
    cell_names = set()
    if os.path.exists(cells_txt):
        with open(cells_txt, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    with open(line, encoding="utf-8") as c:
                        cell_names.add(json.load(c)["cell"])
    faces = load_faces(a.faces, a.face_plugin) if a.faces else None
    sf_markers = {}
    sf_tpls, xmarker = load_sf_templates(a.starfield, sf_markers)
    if xmarker is None:
        notes.append("Starfield.esm has no STAT XMarker: package locations near Skyrim markers will not work")
    sky = packages.Index(a.skyrim)
    world = None
    if a.moment != "none":
        try:
            world = moment_world(sky, a.skyrim, a.moment)
            # 2026-12-06: GetDisabled on a placed reference (Whiterun's porch round: MQDisableClutter enabled) reads
            # the reference's state at the start of a game (skyrimdialog.evaluate)
            world.ref_shown = lambda r: ref_links.shown_at_start(sky, r) if r in sky.records else None
            notes.append(f"moment {a.moment}: quests taken as finished: {sorted(sky.edid(q) for q in world.settled)}")
        except Exception as e:                                       # noqa: BLE001
            notes.append(f"moment {a.moment}: no world ({type(e).__name__}: {e}); conditioned packages left out")
    ext_cells = None
    if a.exterior:
        fp = os.path.join(a.exterior, "formids.json")
        if os.path.exists(fp):
            ext_cells = exterior_cells(sky, fp)
            notes.append(f"exterior: {len(ext_cells)} converted Skyrim cells (package locations there are kept)")
        else:
            notes.append(f"exterior: no {fp}; outdoor package locations left out")
    actors = []
    elsewhere = set()
    for w in a.posts_elsewhere:
        wf = sky.find_edid(b"WRLD", w)
        if wf is None:
            notes.append(f"--posts-elsewhere {w}: no such Skyrim worldspace")
        else:
            elsewhere.add(wf)
    links = ref_links.Links(sky, cell_names, ext_cells, elsewhere)
    starts_used = {}
    try:
        for edid in [e.strip() for n in a.npc for e in n.split(",") if e.strip()]:
            fid = sky.find_edid(b"NPC_", edid)
            if fid is None:
                notes.append(f"{edid}: no such Skyrim NPC")
                continue
            npc = skyrimnpc.parse_npc(sky.subs(fid), fid)
            src = npc
            if npc["template"] and npc["template_flags"] & skyrimnpc.TEMPLATE_AI_PACKAGES and \
                    sky.kind(npc["template"]) == "NPC_":
                src = skyrimnpc.parse_npc(sky.subs(npc["template"]), npc["template"])
            placed = []
            for r in sky.by_type.get(b"ACHR", []):
                if next((struct.unpack_from("<I", d)[0] for s, d in sky.subs(r) if s == b"NAME" and len(d) == 4),
                        None) == fid:
                    placed.append(r)
            # 2026-12-06: a reference a new game shows first (Skyrim places some guards twice, once per civil war side)
            placed.sort(key=lambda r: not ref_links.shown_at_start(sky, r))
            spot = None
            for r in placed:
                c = sky.edid(sky.cell_of.get(r, 0) or 0)
                if c in cell_names:
                    pos, rot = ref_place(sky, r)
                    spot = {"cell": c, "pos": pos, "rot": rot, "source": skyrimrefs.formkey(r, "Skyrim.esm")}
                    break
            if spot is None and ext_cells:
                # 2026-11-15 (owner: only Embry, Delphine and Orgnar are in game, "not the rest of Riverwood"): an NPC
                # Skyrim places outdoors, in a converted exterior cell, stands at its Skyrim spot in the exterior
                # world (PluginSpike: the world's persistent cell, ExtPos), as the outdoor furniture
                for r in placed:
                    if sky.cell_of.get(r) in ext_cells:
                        pos, rot = ref_place(sky, r)
                        if pos is not None:
                            spot = {"cell": "exterior", "pos": pos, "rot": rot,
                                    "source": skyrimrefs.formkey(r, "Skyrim.esm")}
                            break
            from_elsewhere = None
            if spot is None and elsewhere and is_guard(sky, fid) and not npc.get("flags", 0) & UNIQUE:
                # 2026-12-07 (owner: "theyre contained to whiterun, i know theres other ones by that exterior gate"):
                # Skyrim stores Whiterun's gate guards in WhiterunWorld and sends them to posts in Tamriel; the build
                # of the world the post is in places the guard there (start_of below)
                for r in placed:
                    post = (post_of(sky, r, src["packages"], runs_at_start(sky, world, npc))
                            if ref_links.shown_at_start(sky, r) else None)
                    if post is not None and links.reaches(post):
                        pos, rot = ref_place(sky, r)
                        from_elsewhere = sky.edid(sky.world_of(r) or 0) or sky.edid(sky.cell_of.get(r, 0) or 0) or "?"
                        spot = {"cell": None, "pos": pos, "rot": rot, "source": skyrimrefs.formkey(r, "Skyrim.esm")}
                        break
            if spot is not None:
                spot_ref = int(spot["source"].split(":")[0], 16)
            if spot is None:
                notes.append(f"{edid}: not placed in any cell of the batch ({sorted(cell_names)})"
                             + ("" if ext_cells else " (outdoors needs --exterior)") + "; left out")
                continue
            tpl, why = (a.template_npc, "--template-npc") if a.template_npc else \
                pick_template(faces, edid, npc["female"])
            if not tpl:
                notes.append(f"{edid}: {why}; give --faces or --template-npc")
                continue
            guard = is_guard(sky, fid)
            # a guard Skyrim sends from its holding spot to a post (non-unique: the Companions and Commander Caius are
            # in IsGuardFaction too, and start where Skyrim places them)
            post_guard = guard and not npc.get("flags", 0) & UNIQUE
            if post_guard and elsewhere and not from_elsewhere:
                post = post_of(sky, spot_ref, src["packages"], runs_at_start(sky, world, npc))
                other = links.placed_elsewhere(post) if post is not None and not links.reaches(post) else None
                if other:
                    notes.append(f"{edid}: left out here: its post {sky.edid(post) or f'{post:06X}'} is in {other}, "
                                 "whose build places it")
                    continue
            pk = [convert_package(sky, sf_tpls, p, cell_names, notes, a.keep_conditioned,
                                  a.keep_furniture_only, ext_cells, world, npc, links, guard, not from_elsewhere)
                  for p in src["packages"]]
            # 2026-12-06 (owner: Whiterun's guards "all congrogate in one area"): Skyrim's guards are stored at a holding
            # spot and sent to their post / round by the placed reference's linked reference; the ACHR keeps its links
            # (keyword-less ones, and those of a keyword a converted package reads)
            kws = link_keywords(pk)
            own_links = links.actor_links(spot_ref, edid, kws)
            have = {l["keyword"] for l in own_links}
            for i, p in enumerate(pk):
                need = link_keywords([p]) if p else set()
                if need - have:
                    notes.append(f"{edid}: {p['skyrim']} left out: its link {sorted(need - have)[0]} does not reach "
                                 "the converted area")
                    pk[i] = None
            more = []
            if not npc.get("flags", 0) & UNIQUE:
                # Skyrim places a guard more than once (Dragonsreach's: six posts): every copy a new game shows, in
                # the same cell, each with its own links; one without a link while the first has one would only stand
                # at the holding spot (left out, noted)
                for r in placed:
                    if r == spot_ref or not ref_links.shown_at_start(sky, r) or links.area(r) != links.area(spot_ref):
                        continue
                    rl = links.actor_links(r, f"{edid} {r:06X}", kws)
                    if not rl and (own_links or from_elsewhere or (post_guard and links_of_any(sky, r))):
                        notes.append(f"{edid}: its copy {r:06X} has no link inside the converted area; left out")
                        continue
                    rpos, rrot = ref_place(sky, r)
                    more.append({"source": skyrimrefs.formkey(r, "Skyrim.esm"), "pos": rpos, "rot": rrot,
                                 "links": rl})
            if post_guard and links_of_any(sky, spot_ref) and not own_links:
                # its post is outside the converted area and too far from a door for a stand-in (Whiterun's Exterior
                # guards, by the stables): Skyrim's guard is not in the town; one of its copies stands in, if any
                if more:
                    first = more.pop(0)
                    notes.append(f"{edid}: its first copy's post is outside the converted area; {first['source']} "
                                 "is placed first instead")
                    spot.update(source=first["source"], pos=first["pos"], rot=first["rot"])
                    own_links = first["links"]
                elif all(p is None or any(v.get("kind") == "linked_ref" for v in p["inputs"].values()) for p in pk):
                    notes.append(f"{edid}: left out: its post is outside the converted area (no stand-in within "
                                 f"{ref_links.STAND_IN_MAX:.0f} units of a load door) and its packages follow it")
                    continue
            if post_guard:
                def furniture_place(source):
                    r = int(source.split(":")[0], 16)
                    fpos, frot = ref_place(sky, r)
                    where = links.area(r)
                    return (where, fpos, frot) if where and fpos is not None else None
                st = start_of(own_links, pk, links.nodes, furniture_place)
                if from_elsewhere and not st:
                    notes.append(f"{edid}: left out: stored in {from_elsewhere}, and none of its converted packages or "
                                 "links starts in this build")
                    continue
                if from_elsewhere:
                    notes.append(f"{edid}: Skyrim stores it in {from_elsewhere}; its post is here")
                if st:
                    spot["editor"] = {k: spot[k] for k in ("cell", "pos", "rot")}
                    spot.update(cell=st["cell"], pos=side_by_side(starts_used, st), rot=st["rot"])
                    notes.append(f"{edid}: starts at its post ({st['why']}, {st['cell']}), not Skyrim's holding spot")
                for m in more:
                    mst = start_of(m["links"], [], links.nodes)
                    if mst:
                        m.update(cell=mst["cell"], pos=side_by_side(starts_used, mst), rot=mst["rot"])
            for n, (ref, hour, minutes) in enumerate(sit_at.get(edid.lower(), [])):
                rfid = int(ref.split(":")[0], 16)
                rpos, rrot = ref_place(sky, rfid)
                place = None
                if rpos is not None:
                    rcell = sky.edid(sky.cell_of.get(rfid, 0) or 0)
                    if rcell in cell_names:
                        place = {"kind": "location", "radius_m": 1.0, "type": "near_reference", "source": ref,
                                 "pos": rpos, "rot": rrot, "cell": rcell}
                    elif ext_cells and sky.cell_of.get(rfid) in ext_cells:
                        place = {"kind": "location", "radius_m": 1.0, "type": "near_exterior_reference",
                                 "source": ref, "pos": rpos, "rot": rrot, "cell": "exterior"}
                if "sit" in sf_tpls:
                    ins = [f"{i}:{(inp.get('type') or '?')}" for i, inp in
                           zip(value_indexes(sf_tpls["sit"]["pack"]), sf_tpls["sit"]["pack"]["inputs"])]
                    notes.append(f"{edid}: --sit-at {ref}: Sit template inputs {ins}; place "
                                 f"{place['type'] if place else 'none'}")
                sp = sit_package(edid, ref, hour, minutes, sf_tpls["sit"], n, place) if "sit" in sf_tpls else None
                if sp is None:
                    notes.append(f"{edid}: --sit-at {ref}: Starfield.esm has no Sit template with a reference input")
                else:
                    pk.insert(n, sp)
            if not any(pk) and own_links and "patrol" in sf_tpls:
                fb = fallback_patrol(edid, sf_tpls["patrol"])
                if fb:
                    pk.append(fb)
                    notes.append(f"{edid}: none of its packages converted; a patrol along its linked reference instead")
            if not any(pk) and "sandbox" in sf_tpls:
                fb = fallback_sandbox(edid, sf_tpls["sandbox"])
                if fb:
                    pk.append(fb)
                    notes.append(f"{edid}: none of its packages converted; a sandbox around its own spot instead")
            name = npc.get("full_name") or edid
            ac = {"skyrim": edid, "skyrim_form": f"{fid:08X}", "name": name, "female": npc["female"],
                  "template_npc": tpl, "template_why": why, **spot, "packages": [p for p in pk if p],
                  # 2026-11-30: its Skyrim factions, so furniture a faction owns (the throne: JobJarlFaction; household
                  # beds) is its own as in Skyrim (PluginSpike adds those that own furniture)
                  "factions": [{"skyrim": sky.edid(f), "rank": r} for f, r in npc["factions"] if sky.edid(f)],
                  "links": own_links, "more": more}
            fn = face_npc(faces, edid, a.faces[0], a.face_plugin) if a.faces else None
            if fn:
                ac["face_npc"] = fn
            else:
                notes.append(f"{edid}: no face-test NPC of its own in faces.json (run face_fit.py with --npc {edid}); "
                             "a generic copy of the template")
            actors.append(ac)
        prisons = jails(sky, a.faces, links, notes)
    finally:
        sky.close()
    notes += links.notes
    hexid = lambda f: None if f is None else f"{f:08X}"                    # noqa: E731
    out = os.path.join(a.work, "actors.json")
    with open(out, "w", encoding="utf-8") as fh:
        # links: the markers the actors' links and patrol starts chain through (ref_links), placed by PluginSpike
        json.dump({"actors": actors, "notes": notes, "xmarker": hexid(xmarker),
                   "patrol_marker": hexid(sf_markers.get("patrol_marker")),
                   "xmarker_heading": hexid(sf_markers.get("xmarker_heading")),
                   "prison_marker": hexid(sf_markers.get("prison_marker")), "links": links.nodes,
                   "jails": prisons}, fh, indent=1)
    for ac in actors:
        look = (f"its face-test NPC {ac['face_npc']['form_id']} in {ac['face_npc']['plugin']}" if ac.get("face_npc")
                else f"copy of Starfield NPC {ac['template_npc']}: {ac['template_why']}")
        print(f"{ac['skyrim']} in {ac['cell']} at {ac['pos']} ({look})"
              + (f", {len(ac['links'])} link(s)" if ac.get("links") else "")
              + (f", {len(ac['more'])} more placed" if ac.get("more") else "") + ":")
        for p in ac["packages"]:
            s = p["schedule"] or {}
            ins = ", ".join(f"{v['skyrim']}={v.get('value', v.get('type', v.get('source')))}" for v in p["inputs"].values())
            print(f"  {p['edid']}: {p['skyrim_template'] or '(added)'} -> {p['sf_template']}, hour {s.get('hour')} for "
                  f"{s.get('duration_min')} min; inputs {ins}")
    for n in notes:
        print("  note: " + n)
    print(f"XMarker in Starfield.esm: {'none' if xmarker is None else f'{xmarker:08X}'}; linked markers: "
          f"{len(links.nodes)}")
    print(f"-> {out}")
    return 0 if actors else 1


if __name__ == "__main__":
    sys.exit(main())
