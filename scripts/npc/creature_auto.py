"""Every Skyrim creature's profile, worked out from Skyrim's own files with no per-creature setup (fo4sf.creature_auto;
docs/npc/creatures.md, "Automatic profiles").

Reads the races (with the DLC), their behaviour graphs, skeletons and NPCs, and writes to --out one profile per creature
Starfield has a base for (the same JSON as scripts/npc/creatures, for creature_build.py --profiles) and
<out>.report.json (beside the folder): per race what was found, where each slot's clip came from, what is missing and which races wait for a
base nobody has set up yet. Form slots (so FormIDs) are kept in scripts/npc/creature_slots.json: a race keeps its slot for
good, new ones get the next free one.

    python -I scripts\\npc\\creature_auto.py --skyrim-data "$sky" --out C:\\Modding\\work\\s2s\\creature_profiles
    python -I scripts\\npc\\creature_auto.py --skyrim-data "$sky" --compare          (against the hand-made profiles)
"""
import argparse
import json
import os
import struct
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in ("src", os.path.join("scripts", "armor"), os.path.join("scripts", "npc")):
    sys.path.insert(0, os.path.join(REPO, _p))

from fo4sf import creature_auto as CA, creature_profile as CP  # noqa: E402

PROFILES = os.path.join(HERE, "creatures")
SLOTS_FILE = os.path.join(HERE, "creature_slots.json")
FIRST_SLOT = 16                      # 0-15: the hand-made profiles
TRAITS, FACTIONS, AI_DATA = 0x1, 0x4, 0x10      # ACBS template flags (@18): taken from the NPC's template instead


def u32(d, at=0):
    return struct.unpack_from("<I", bytes(d), at)[0]


def npc_info(subs, factions) -> dict:
    """{"race", "skin", and what the NPC sets itself rather than through its template} of a Skyrim NPC_."""
    out = {"edid": "", "race": None, "skin": None, "factions": [], "template": None, "takes": 0}
    out["template"] = next((u32(d) for s, d in subs if s == b"TPLT" and len(d) == 4 and u32(d)), None)
    templated = out["template"] is not None
    flags = next((struct.unpack_from("<H", bytes(d), 18)[0] for s, d in subs if s == b"ACBS" and len(d) >= 20), 0)
    flags = out["takes"] = flags if templated else 0
    for s, d in subs:
        d = bytes(d)
        if s == b"EDID":
            out["edid"] = d.split(b"\0", 1)[0].decode("latin-1")
        elif s == b"RNAM" and not flags & TRAITS:
            out["race"] = u32(d)
        elif s == b"WNAM" and not flags & TRAITS:
            out["skin"] = u32(d) or None
        elif s == b"SNAM" and not flags & FACTIONS and len(d) >= 4:
            out["factions"].append(factions.get(u32(d), ""))
        elif s == b"AIDT" and not flags & AI_DATA and len(d) >= 6:
            out.update(aggression=d[0], confidence=d[1], assistance=d[5],
                       attack_radius=u32(d, 16) if len(d) >= 20 and d[6] else 0)
    return out


def follow_templates(npcs: dict, depth: int = 8):
    """Fill each NPC's AI and skin from the NPC it is templated on when its flags say so ({FormID: npc_info}, changed
    in place): the cave bear's aggro radius is EncBear's. A leveled list as the template stays unknown."""
    for n in npcs.values():
        t, k = n, 0
        while n.get("aggression") is None and t["takes"] & AI_DATA and t["template"] in npcs and k < depth:
            t, k = npcs[t["template"]], k + 1
            if t.get("aggression") is not None:
                n.update({f: t[f] for f in ("aggression", "confidence", "assistance", "attack_radius")})


def end_yaws(motion: dict) -> dict:
    """{clip stem: degrees its root turns by the end, left +} of creature_build.motion_blocks."""
    import creature_build as CB
    from fo4sf import rootmotion
    out = {}
    for stem, block in motion.items():
        try:
            _t, q = CB.root_motion(block, 61, rootmotion)
        except Exception:                                # noqa: BLE001  (a malformed block: as if it had none)
            continue
        if q is not None:
            out[stem] = rootmotion.yaw_degrees(q[-1])
    return out


def real_npcs(npcs) -> list:
    """The race's NPCs without the sound templates (AudioTemplate*: FoxRace is the default race of seven of them)."""
    return [n for n in npcs if not n["edid"].lower().startswith("audiotemplate")] or list(npcs)


def typical(npcs) -> dict:
    """The NPC that stands for the race: Skyrim names the plain one shortest (EncWolf, EncFox before EncFoxArctic)."""
    return min(npcs, key=lambda n: (not n["edid"].lower().startswith("enc"), "summon" in n["edid"].lower(),
                                    len(n["edid"]), n["edid"]))


def discover(skyrim_data: str, log=print) -> list:
    """creature_auto.make_profile's info for every creature race an NPC uses (people's races have no project of their
    own and are left out)."""
    import creature_build as CB
    import creature_probe as PR
    from fo4sf import bsa, retarget, sfplugin, skyrimbehavior, skyrimhkx, skyrimload
    lo = skyrimload.LoadOrder(skyrim_data, masters=skyrimload.VANILLA_MASTERS)
    log(f"load order: {', '.join(lo.loaded())}")
    recs = {b"RACE": {}, b"ARMO": {}, b"ARMA": {}, b"NPC_": {}, b"FACT": {}}
    for typ, _h, subs, fid in lo.flat_records(list(recs)):
        recs[typ][fid] = subs
    factions = {f: sfplugin.edid(s) or "" for f, s in recs[b"FACT"].items()}
    by_race = {}
    people = {f: npc_info(s, factions) for f, s in recs[b"NPC_"].items()}
    follow_templates(people)
    for n in people.values():
        if n["race"]:
            by_race.setdefault(n["race"], []).append(n)
    sky = bsa.SkyrimArchives(skyrim_data, loose=False)
    names = {bsa.norm(n) for ar in sky.archives for n in ar.names}
    ordered = sorted(names)

    def have(p):
        return bsa.norm(p) in names
    cache = {}

    def cached(kind, key, make):
        if (kind, key) not in cache:
            cache[kind, key] = make()
        return cache[kind, key]

    def strings(p):
        if not have(p):
            return None
        try:
            return cached("strings", p, lambda: PR.hkx_strings(sky._read(p)))
        except Exception:                                # noqa: BLE001  (unreadable: that part stays unresolved)
            return None

    def graphs(folder):
        out = {}
        for n in ordered:
            if n.startswith(folder) and n.endswith(".hkx") and "\\" not in n[len(folder):]:
                out[CA._stem(n)] = skyrimbehavior.read(sky._read(n))
        return out

    def standing(path, clips):
        """(rig, [bone positions in metres]): the first frame of each clip, then the rest pose."""
        sk = max(skyrimhkx.describe(sky._read(path))["skeletons"], key=lambda s: len(s["bones"]))
        rig = retarget.rig_from_hkx_skeleton(sk)
        poses = []
        for c in clips:
            lt, lq = retarget.skyrim_locals(skyrimhkx.decode_clip(sky._read(c), sk["bones"]), rig)
            poses.append(rig.fk(lt[:1], lq[:1])[0][0])
        poses.append(rig.rest_world()[0])                # the mudcrab shows all six legs only here
        return rig, [[[float(v) * retarget.SKYRIM_M_PER_UNIT for v in p] for p in w] for w in poses]
    out = []
    for fid, subs in recs[b"RACE"].items():
        edid = sfplugin.edid(subs) or f"{fid:08X}"
        r = CP.resolve_skyrim(subs, recs[b"ARMO"], recs[b"ARMA"], strings, have, fid)
        npcs = real_npcs(by_race.get(fid, []))
        if not r.get("project") or not npcs:
            continue
        info = {"race": edid, "npcs": npcs, "npc_count": len(npcs), "skyrim": {}}
        plain = typical(npcs)
        info["npcs"] = [plain] + [n for n in npcs if n is not plain]
        info["typical_npc"] = plain["edid"]
        skin = plain["skin"]
        if skin in recs[b"ARMO"]:                        # the fox: a wolf race whose NPCs wear the fox's skin
            worn = [(s, d) for s, d in subs if s != b"WNAM"] + [(b"WNAM", struct.pack("<I", skin))]
            m = CP.resolve_skyrim(worn, recs[b"ARMO"], recs[b"ARMA"], strings, have, fid).get("model")
            if m and m != r.get("model"):
                info["skyrim"]["model"] = r["model"] = m
        info["model"] = r.get("model")
        missing = [k for k in ("skeleton", "model") if not r.get(k)] + ([] if r.get("behaviors") else ["behaviour"])
        if missing:
            info["problem"] = "Skyrim side without " + ", ".join(missing)
            out.append(info)
            continue
        root = r["behaviors"][0].lower()
        info["uses"] = cached("uses", root, lambda: CA.clip_uses(cached(
            "graphs", root.rsplit("\\", 1)[0], lambda: graphs(root.rsplit("\\", 1)[0] + "\\")), CA._stem(root)))
        folder = r["folder"].lower()
        index = CP.clip_index(list(r.get("clips", [])) + [n for n in ordered if n.startswith(folder)
                                                          and n.endswith(".hkx")])
        info["have"] = set(index)
        found, _lost = CA.roles(info["uses"], have=lambda c: c in index and have(index[c]))
        info["yaw"] = cached("yaw", (folder, r["project"], root), lambda: end_yaws(CB.motion_blocks(
            sky, folder, r["project"], {"notes": []}, r["behaviors"])))
        poses = [index[found[k][0]["clip"]] for k in ("idle", "idle_combat", "walk_forward") if found.get(k)]
        rig, wt = cached("standing", (r["skeleton"], *poses), lambda: standing(r["skeleton"], poses))
        data = next((bytes(d) for s, d in subs if s == b"DATA"), b"")
        info.update(names=list(rig.names), parents=list(rig.parents), poses=wt,
                    com=list(rig.names).index(CB.guess_com(rig)),
                    flags=u32(data, 32) if len(data) >= 36 else CA.RACE_WALKS,
                    height=struct.unpack_from("<f", data, 16)[0] if len(data) >= 20 else 1.0,
                    project=r["project"])
        out.append(info)
    return out


def assign_slots(races, kept: dict) -> dict:
    """{race: form slot}: the kept ones never move; new races, by name, get the next free slot from FIRST_SLOT."""
    out = dict(kept)
    used = set(out.values())
    n = FIRST_SLOT
    for r in sorted(set(races) - set(out), key=str.lower):
        while n in used:
            n += 1
        out[r] = n
        used.add(n)
    if out and max(out.values()) * CP.RECORDS_PER_CREATURE >= CP.STYLE_OBJECTS:
        raise ValueError("more creatures than form slots")
    return out


def hand_made(folder: str = PROFILES) -> dict:
    """{Skyrim race: hand-made profile} without the graph-test variants (chickenb, wolfc: same race, later slot)."""
    out = {}
    for p in sorted(CP.load_dir(folder).values(), key=lambda p: p.form_slot):
        out.setdefault(p.skyrim.get("race"), p)
    return out


def compare(profile, made: dict) -> list:
    """[(descriptor, hand-made clip(s), generated clip)] where a generated profile plays another clip than the
    hand-made one; clips are compared by name without the creature's suffix."""
    suffixes = [s.lower() for s in profile.skyrim.get("suffixes", "").split(",") if s]

    def plain(c):
        c = c.lower()
        return next((c[:-len(s)] for s in suffixes if c.endswith(s)), c)
    got = dict((a, plain(b)) for a, b in made["clips"])
    got.update({r: got.get(left, "?") + " mirrored" for r, left in made["mirrored"]})
    hand = {d: [plain(c) for c in cs] for d, cs in profile.clip_plan_entries()}
    for r, left in profile.mirrored:
        if left in hand:
            hand[r] = [c + " mirrored" for c in hand[left]]
    return [(d, "/".join(cs), got.get(d, "-")) for d, cs in hand.items() if got.get(d) not in cs]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--out", help="folder for the generated profiles; the report goes beside it as <out>.report.json")
    ap.add_argument("--slots", default=SLOTS_FILE, help="the form slot registry")
    ap.add_argument("--race", action="append", default=[], help="only these Skyrim races (EditorIDs)")
    ap.add_argument("--compare", action="store_true",
                    help="show where the generated chicken and wolf differ from the hand-made profiles")
    ap.add_argument("--no-hand-made", action="store_true",
                    help="generate the hand-made creatures (chicken, wolf, dragon) too instead of copying their profiles")
    a = ap.parse_args(argv)
    if not a.out and not a.compare:
        ap.error("--out or --compare")
    infos = discover(a.skyrim_data)
    if a.race:
        want = {r.lower() for r in a.race}
        infos = [i for i in infos if i["race"].lower() in want]
    kept = {}
    if os.path.isfile(a.slots):
        with open(a.slots, encoding="utf-8") as fh:
            kept = json.load(fh)
    hand = hand_made()
    kept.update({race: p.form_slot for race, p in hand.items()})         # verified in game: their FormIDs never move
    made, report, ready = {}, {}, []
    for i in infos:
        if i.get("problem"):
            report[i["race"]] = {"race": i["race"], "status": i["problem"]}
            continue
        d, rep = CA.make_profile(i, 0)
        rep.update(project=i["project"], model=i["model"], npcs=i["npc_count"],
                   typical_npc=i["typical_npc"], height=round(i["height"], 3))
        report[i["race"]] = rep
        if d is not None:
            made[i["race"]] = d
            ready.append(i["race"])
    if a.compare:
        for race, p in hand.items():
            d = made.get(race)
            if d is None:
                continue
            diff = compare(p, d)
            print(f"{p.name}: base {d['template']} (hand-made {p.template}), {len(p.clip_plan_entries())} hand-mapped "
                  f"slots, {len(diff)} differ; generated fills {len(d['clips']) + len(d['mirrored'])}")
            for x in diff:
                print(f"    {x[0]}: by hand {x[1]}, generated {x[2]}")
    slots = assign_slots(ready, kept)
    names = {}
    for race in ready:
        d = made[race]
        d["form_slot"] = slots[race]
        if d["name"] in names:
            d["name"], d["display"] = d["name"] + str(slots[race]), f"{d['display']} {slots[race]}"
        names[d["name"]] = race
        report[race]["profile"] = d["name"]
    by = Counter((r.get("template", "-"), r["status"].split(":")[0]) for r in report.values())
    for (t, s), n in sorted(by.items()):
        print(f"{n:3d} races  {t:11s} {s}")
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        if not a.no_hand_made:                           # the creatures already verified in game keep their profiles
            for race, p in hand.items():
                with open(os.path.join(PROFILES, p.name + ".json"), encoding="utf-8") as fh:
                    made[race] = json.load(fh)
                report.setdefault(race, {"race": race}).update(status="hand-made", profile=p.name)
        for race, d in made.items():
            CP.from_dict(d)                              # a generated profile passes the hand-made ones' checks
            with open(os.path.join(a.out, d["name"] + ".json"), "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1)
        with open(os.path.join(os.path.dirname(os.path.abspath(a.out)), os.path.basename(os.path.abspath(a.out))
                               + ".report.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
        if slots != kept:
            with open(a.slots, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(dict(sorted(slots.items(), key=lambda x: x[1])), fh, indent=1)
                fh.write("\n")
        print(f"wrote {len(made)} profiles to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
