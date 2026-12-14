"""Skyrim clothing converted per item, a male and a female version of each, with ids that stay put (S2SClothes.esm).

    python -I scripts\\armor\\item_convert.py --skyrim-data $sky --starfield $sf --npc Ysolda ^
        --out "$mods\\S2S Clothes" --test-npcs

Why (owner 2026-11-09): "we need to use however starfield does the male and female version of the same outfit ...
with the right id so everyone thats supposed to wear that clothing wears it, male or female, with it appearing as the
correct version". gear_fit.py converts per NPC: "Ysolda's outfit" is one model, fitted to her sex, whoever wears it.
Both games' armor addon (ARMA) holds a male and a female model (MOD2 / MOD3) and the engine picks by the wearer's sex;
Starfield adds a slider morph per sex (NAM4 / NAM6). So, per Skyrim armor (ARMO):
  1. gear_fit.py --stage, once per sex: the Skyrim addon's MALE model fitted to Starfield's male body, the FEMALE
     model (the male one when the addon has none) to the female body: part NIFs, slider morphs and textures, no
     records (meshes\\S2S\\Items\\<ARMO>_M\\ and _F\\);
  2. the two sexes' parts paired (the skin piece with the skin piece, then the same shape name, then the same slots);
     each pair is one ARMA with MOD2 + NAM4 (male) and MOD3 + NAM6 (female); a part only one sex has gets an ARMA with
     that sex's fields only (what the game shows the other sex then is to check in game);
  3. one ARMO per Skyrim ARMO (S2S_<EditorID>, Skyrim's name), one OTFT per Skyrim outfit (S2S_<EditorID>, its items),
     so every converted NPC with that Skyrim outfit (face_fit.py --items-plugin) wears the same items.
Ids: S2SClothes_ids.json in --out keeps every record's FormID by EditorID across runs (new ones only ever added), and
which records each Skyrim item / outfit owns; items converted in earlier runs stay in the plugin (--replace-all drops
them). --test-npcs: a male and a female test NPC (the fixed bodies the gear is fitted to, face_fit BODY_NPC) wearing
the outfit. --dry-run: the meshes each sex would use, nothing written.
"""
import argparse
import json
import os
import shlex
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "scripts", "npc"))

from fo4sf import bsa, helmetfit, sfplugin, skyrimarmor, skyrimnpc  # noqa: E402

PLUGIN = "S2SClothes.esm"
IDS = "S2SClothes_ids.json"
SEXES = ("male", "female")
TAG = {"male": "M", "female": "F"}
TEST_NPC = "S2S_ItemTest"
HEAD_DIR = "s2s/clothes/head"      # head gear models (helmet_pack.HeadGear), apart from S2S Helmets' s2s/helmets


class IdMap:
    """FormIDs by EditorID, kept in a JSON file: a known EditorID keeps its id, a new one gets the next free id, and
    an id is never given to another EditorID (2026-11-09: plugins pointing at the items, the NPCs, must not move)."""

    def __init__(self, path: str, masters: int = 1, seed=()):
        self.path, self.masters = path, masters
        self.ids, self.owned = {}, {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            self.ids = {k: int(v, 16) for k, v in data.get("ids", {}).items()}
            self.owned = {k: list(v) for k, v in data.get("owned", {}).items()}
        for edid, fid in seed:                    # an existing plugin without its map: its ids are kept
            self.ids.setdefault(edid, fid & 0xFFFFFF)

    def __call__(self, edid: str) -> int:
        if edid not in self.ids:
            self.ids[edid] = max(list(self.ids.values()) + [sfplugin.FIRST_OBJECT - 1]) + 1
        return (self.masters << 24) | self.ids[edid]

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"plugin": PLUGIN, "ids": {k: f"{v:06X}" for k, v in sorted(self.ids.items())},
                       "owned": self.owned}, fh, indent=1)


def pair_parts(male, female):
    """[{"key", "skin", "slots", "male": row or None, "female": row or None}] from the two sexes' stage rows: the skin
    piece with the skin piece, then gear by shape name (case-insensitive), then by slots; the rest one sex each. Slots:
    the male part's (else the female's), then made distinct over the pairs (gear_fit.distinct_slots)."""
    import gear_fit
    import os_export
    m_left, f_left = [r for r in male if not r.get("skin")], [r for r in female if not r.get("skin")]
    pairs = []
    ms, fs = [r for r in male if r.get("skin")], [r for r in female if r.get("skin")]
    if ms or fs:
        pairs.append({"key": gear_fit.SKIN_SHAPE.decode(), "skin": True, "slots": None,
                      "male": ms[0] if ms else None, "female": fs[0] if fs else None})
    gear = []
    for same in (lambda a, b: a["shape"].lower() == b["shape"].lower(),
                 lambda a, b: a.get("slots") and a.get("slots") == b.get("slots")):
        for m in list(m_left):
            f = next((x for x in f_left if same(m, x)), None)
            if f is not None:
                gear.append((m, f))
                m_left.remove(m)
                f_left.remove(f)
    gear += [(m, None) for m in m_left] + [(None, f) for f in f_left]
    keys = set()
    for m, f in gear:
        key = os_export.part_slug((m or f)["shape"])
        if m is None:
            key += "_F"
        elif f is None:
            key += "_M"
        while key.lower() in keys:
            key += "_2"
        keys.add(key.lower())
        pairs.append({"key": key, "skin": False, "slots": (m or f).get("slots"), "male": m, "female": f})
    gear_pairs = [p for p in pairs if not p["skin"]]
    slots, notes = gear_fit.distinct_slots({p["key"]: p["slots"] for p in gear_pairs}, [p["key"] for p in gear_pairs])
    for p in gear_pairs:
        p["slots"] = slots.get(p["key"], p["slots"])
    return pairs, notes


def skyrim_outfits(esm, outfit_edids=(), npc_edids=()):
    """([{"edid", "armor": [ARMO FormIDs], "skipped", "others", "npcs"}], notes, {NPC EditorID: [ARMO FormIDs]})
    for the given outfits and the NPCs' default outfits. others: [(LVLI EditorID, ARMO FormID)] the outfit's leveled
    lists may give instead of the entry taken (os_convert.outfit_items). The last: the armor each named NPC carries in
    its inventory (CNTO, through leveled lists), which Skyrim equips too and the outfit does not hold (owner
    2026-12-06: Olava's and Fralia's head gear missing). esm: Skyrim.esm's path or a skyrimload.LoadOrder (mods over
    it: their outfits and NPC overrides win)."""
    import os_convert
    from fo4sf import skyrimload
    recs = {fid: (t, s) for t, _h, s, fid in skyrimload.records(esm, [b"OTFT", b"LVLI", b"ARMO"])}
    by_edid = {sfplugin.edid(s).lower(): fid for fid, (t, s) in recs.items() if t == b"OTFT"}
    out, notes, carried = {}, [], {}
    wanted = [(e, None) for e in outfit_edids]
    if npc_edids:
        npcs = {}
        for _t, _h, s, fid in skyrimload.records(esm, [b"NPC_"]):
            n = skyrimnpc.parse_npc(s, fid)
            npcs[n["edid"].lower()] = n
        for e in npc_edids:
            n = npcs.get(e.lower())
            if n is not None:
                carried[n["edid"]] = list(dict.fromkeys(x for i, _c in n.get("inventory", ())
                                                        for x in os_convert.reachable_armor(recs, i)))
            if n is None:
                near = os_convert.near_edids([v["edid"] for v in npcs.values()], e)
                notes.append(f"{e}: no NPC with this EditorID" + (f" (like it: {', '.join(near)})" if near else ""))
            elif n.get("outfit") not in recs:
                notes.append(f"{e}: no default outfit")
            else:
                wanted.append((sfplugin.edid(recs[n["outfit"]][1]), n["edid"]))
    for e, npc in wanted:
        fid = by_edid.get(e.lower())
        if fid is None:
            notes.append(f"{e}: no OTFT with this EditorID")
            continue
        o = out.get(fid)
        if o is None:
            others = []
            armor, skipped = os_convert.outfit_items(recs, fid, others)
            o = out[fid] = {"edid": sfplugin.edid(recs[fid][1]), "armor": armor, "skipped": skipped,
                            "others": [(sfplugin.edid(recs[lv][1]), x) for lv, x in others], "npcs": []}
        if npc:
            o["npcs"].append(npc)
    return list(out.values()), notes, carried


# Children's items: one addon each, on a slot Starfield's ChildRace names. 2026-11-20 (owner's child_slot_test,
# verified): Starfield's own child outfit on slot 3 keeps the child's head, the same outfit on slot 7 hides it, and our
# dress mesh on slot 3 shows with the head; our split items (parts on 5, 7, 10-15, 13) hid it. ChildRace names only
# slots 0-6, 29, 31, 32, 35-38 and 63 (owner's child_slots.txt). By the Skyrim item's main slot; 3 (BODY) verified,
# the others named on ChildRace but unverified in game.
CHILD_SLOTS = {32: 3, 37: 37, 33: 6, 34: 6, 35: 29, 30: 35, 31: 35, 42: 35, 38: 5}
CHILD_SLOT_OTHER = 29
CHILD_PART = "S2S_Child"


def child_slot(sky_slots) -> int:
    """The Starfield slot of a child item from its Skyrim slots (CHILD_SLOTS, body first)."""
    for s_ in (32, 37, 33, 34) + tuple(sorted(sky_slots or ())):
        if s_ in (sky_slots or ()) and s_ in CHILD_SLOTS:
            return CHILD_SLOTS[s_]
    return CHILD_SLOT_OTHER


def merge_child_item(out: str, edid: str, rows: dict, slot: int):
    """A pair for item_records: each sex's staged parts (gear_fit --stage rows; files under out\\meshes) written as one
    model, meshes\\S2S\\Items\\<edid>_<M|F>\\S2S_Child.nif. The body skin piece only where the item hides the body
    (slot 3), the hand skin piece only on the hands' slot (6): elsewhere the child's own skin is still drawn under it.
    None when no sex has parts."""
    from fo4sf import nif as nifmod, sfnif
    pair = {"key": "Child", "skin": False, "slots": [slot], "male": None, "female": None}
    for sex, rs in rows.items():
        keep = [r for r in rs if not ((r.get("skin") or r.get("shape") == "S2S_Skin") and slot != 3)
                and not (r.get("shape") == "S2S_HandSkin" and slot != 6)]
        if not keep:
            continue
        models = []
        for r in keep:
            with open(os.path.join(out, "meshes", *r["nif"].replace("/", "\\").split("\\")), "rb") as fh:
                models.append(nifmod.parse(fh.read()))
        rel = f"S2S\\Items\\{edid}_{TAG[sex]}\\{CHILD_PART}.nif"
        dst = os.path.join(out, "meshes", *rel.split("\\"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(nifmod.serialize(sfnif.merge_skinned_nifs(models, CHILD_PART.encode())))
        pair[sex] = {"shape": CHILD_PART, "nif": rel, "vertices": sum(r.get("vertices") or 0 for r in keep),
                     "parts": [r.get("shape") for r in keep]}
    return pair if (pair["male"] or pair["female"]) else None


def item_name(a: dict, strings: dict) -> str:
    return a.get("full") or strings.get(a.get("full_id") if a.get("full_id") is not None else -1) or a["edid"]


def stage_report(out: str, name: str) -> str:
    import gear_fit
    return os.path.join(out, f"gear_fit_{gear_fit.safe_name(name)}.json")


def fit_item(a, edid: str, sex: str, fit_args) -> dict:
    """gear_fit.py --stage for one item and sex: {"rows": stage rows} or {"error": why}."""
    import gear_fit
    name = f"Items\\{edid}_{TAG[sex]}"
    argv = ["--skyrim-data", a.skyrim_data, "--starfield", a.starfield, "--armor", edid, "--sex", sex,
            "--race", a.race, "--name", name, "--out", a.out, "--stage"] + (["--helmets"] if a.helmets else []) \
        + mod_args(a) + list(fit_args)
    print(f"--- {edid} ({sex}): gear_fit.py {' '.join(argv[8:])}")
    try:
        code = gear_fit.main(argv)
    except SystemExit as e:
        return {"error": str(e.code) if e.code not in (None, 0) else "stopped"}
    path = stage_report(a.out, name)
    if code or not os.path.isfile(path):
        return {"error": f"gear_fit returned {code} (report {path})"}
    with open(path, encoding="utf-8") as fh:
        rep = json.load(fh)
    rows = (rep.get("records") or {}).get("stage")
    if rows is None:
        return {"error": f"no parts in {path}"}
    return {"rows": rows, "meshes": [m.get("mesh") for m in rep.get("meshes", [])]}


# 2026-11-20 (owner, Frodnar in his clothes, after the body tone was matched to his hands: forearms / shins still
# tan-orange, a black hole in a shin, dark rings at the cuffs): Starfield's child has no naked body (unequipall: head
# and hands only), so our skin piece - Starfield's adult body cut where Skyrim shows skin, on the adult body's material
# - is all the body there is: it does not take the child's tone, and every gap in it shows nothing behind. RS Children
# Overhaul's clothes carry their own bare skin (blacksmith_1.nif: 'Arms', 'malebody_0 0'), modelled to meet the cloth:
# children's items keep those (gear_fit --keep-skin, textures converted as the cloth's) and get no skin piece.
# 2026-11-20 16:25 (owner, RS's skin recoloured on a plain material: blotchy orange, no skin shading): back to a
# Starfield skin piece, now the WHOLE body uncut on a child-coloured copy of the body's own material (gear_fit
# --child-skin: child_skin_material, child_skin_colour); RS's skin shapes dropped again. --keep-skin --child-skin
# still gives the recoloured RS skin, for comparison.
CHILD_FIT_ARGS = ("--child-skin",)


def child_fit_args(fit_args) -> list:
    """fit_args with CHILD_FIT_ARGS added (once each)."""
    return list(fit_args) + [x for x in CHILD_FIT_ARGS if x not in fit_args]


def gear_fit_child(race: str) -> bool:
    import gear_fit
    return gear_fit.is_child_race(race)


def mod_args(a) -> list:
    """gear_fit.py's Skyrim load-order options from ours (--skyrim-mods-dir, --skyrim-mod ...)."""
    out = ["--skyrim-mods-dir", a.skyrim_mods_dir] if getattr(a, "skyrim_mods_dir", "") else []
    for m in getattr(a, "skyrim_mod", None) or []:
        out += ["--skyrim-mod", m]
    return out


FIT_CACHE = "_fit_cache.json"        # in --out: the inputs each item / sex fit was made from
FIT_VERSION = 1


def fit_key(a, edid: str, sex: str, fit_args) -> str:
    """A key for one item / sex fit: what shapes it (item, sex, race, --helmets, --fit-args) and the fit's version
    numbers (gearfit.FIT_VERSION, gear_fit.FIT_VERSION, this file's FIT_VERSION), so a run reuses a fit only when
    nothing that made it changed (2026-11-12, owner: an outfit two NPCs wear is converted once, and done steps are not
    redone). Versions, not the source: a change that leaves every fit the same (2026-11-12: the speed-up, checked
    equal to the bit) must not refit hours of outfits; a change to what a fit produces bumps a version."""
    import hashlib
    import gear_fit
    from fo4sf import gearfit
    key = (edid.lower(), sex, a.race, bool(a.helmets), list(fit_args), FIT_VERSION, gearfit.FIT_VERSION,
           gear_fit.FIT_VERSION)
    if getattr(a, "skyrim_mod", None):
        # the mods change the meshes (and a child race's body); only keys made with mods carry them, so the fits made
        # without (every adult outfit so far) keep their keys
        key += (tuple(os.path.basename(os.path.normpath(m)).lower() for m in a.skyrim_mod),)
    if sex == "female":
        # a female-only change refits only female versions; male keys stay as they were (2026-11-19, owner: "we're
        # not changing a thing on male outfits")
        key += (gearfit.FEMALE_FIT_VERSION,)
    return hashlib.sha1(repr(key).encode()).hexdigest()


def load_fit_cache(out: str) -> dict:
    try:
        with open(os.path.join(out, FIT_CACHE), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def staged_complete(out: str, rows, report_mtime: float) -> bool:
    """No staged file of these parts is newer than their stage report (a fit stopped part-way rewrites files before
    its report: those are not taken as finished)."""
    for r in rows:
        rel = "/".join((r.get("nif") or "").replace("\\", "/").split("/")[:-1])
        if not rel:
            continue
        for root in (out, os.path.join(out, "_staging")):
            for sub in ("", "meshes", "geometries"):
                d = os.path.join(root, sub, *rel.split("/"))
                if os.path.isdir(d):
                    for fn in os.listdir(d):
                        if os.path.getmtime(os.path.join(d, fn)) > report_mtime + 2:
                            return False
    return True


def sit_lines(out: str, edids, sexes) -> list:
    """One line per item / sex from its fit's sitting check (gear_fit.sit_check; owner 2026-12-14: thighs through
    the armour of seated NPCs), worst first; fits made before the check are counted, not listed."""
    from fo4sf import posecheck
    rows, old = [], 0
    for e in edids:
        for sex in sexes:
            try:
                with open(stage_report(out, f"Items\\{e}_{TAG[sex]}"), encoding="utf-8") as fh:
                    rep = json.load(fh)
            except (OSError, ValueError):
                continue
            if "sit_check" not in rep:
                old += 1
            elif rep["sit_check"]:
                rows.append(((rep["sit_check"].get("on_top", 0), rep["sit_check"].get("through", 0)),
                             f"{e} ({sex}): " + posecheck.summary(rep["sit_check"])))
    out_ = [r for _k, r in sorted(rows, key=lambda kr: kr[0], reverse=True)]
    if old:
        out_.append(f"{old} fits made before the sitting check (--refit, --refit-male to check them)")
    return out_


def reused_fit(a, edid: str, sex: str, fit_args, cache: dict, save=None):
    """The earlier result of this item / sex fit when it can be reused (fit_or_reuse's rules), else None."""
    name = f"Items\\{edid}_{TAG[sex]}"
    key = fit_key(a, edid, sex, fit_args)
    path = stage_report(a.out, name)
    # male fits are kept as they are (owner 2026-11-20: "we're not changing a thing on male outfits"; the farm
    # gloves' male fit, older than the cache, was refitted along with the female one): any finished male stage report
    # is reused, --refit included, unless --refit-male
    keep_male = sex == "male" and not getattr(a, "refit_male", False)
    known = cache.get(name) == key or getattr(a, "reuse_staged", False) or keep_male
    if (not a.refit or keep_male) and known and os.path.isfile(path) and os.path.isdir(os.path.join(a.out, "_staging")):
        try:
            with open(path, encoding="utf-8") as fh:
                rep = json.load(fh)
            rows = (rep.get("records") or {}).get("stage")
            if rows is not None and (cache.get(name) == key or staged_complete(a.out, rows, os.path.getmtime(path))):
                if cache.get(name) != key and (cache.get(name) is None or not keep_male):
                    cache[name] = key            # a kept male fit is not recorded as made with today's inputs
                    if save:
                        save()
                print(f"--- {edid} ({sex}): fitted before, reused")
                return {"rows": rows, "meshes": [m.get("mesh") for m in rep.get("meshes", [])], "reused": True}
        except (OSError, ValueError):
            pass
    return None


def record_fit(a, edid: str, sex: str, fit_args, f: dict, cache: dict, save=None) -> dict:
    """A new fit's result into the cache (or out of it when it failed), saved at once; prints its time."""
    name = f"Items\\{edid}_{TAG[sex]}"
    print(f"--- {edid} ({sex}): fitted in {f['seconds']:.0f} s" + (f"  [{f['progress']}]" if f.get("progress") else ""))
    if f.get("rows") is not None:
        cache[name] = fit_key(a, edid, sex, fit_args)
    else:
        cache.pop(name, None)
    if save:
        save()
    return f


def fit_or_reuse(a, edid: str, sex: str, fit_args, cache: dict, save=None) -> dict:
    """fit_item, or its earlier result when the same fit is in the cache, its stage report is still there and the
    staged files were not dropped (--refit: always fit). --reuse-staged: any finished stage report on disk is taken
    as is (fits made before the cache existed, or by a run that was stopped). Updates cache on a new fit and calls
    save() after each item / sex, so a stopped run keeps what it finished."""
    import time
    got = reused_fit(a, edid, sex, fit_args, cache, save)
    if got is not None:
        return got
    t0 = time.time()
    f = fit_item(a, edid, sex, fit_args)
    f["seconds"] = round(time.time() - t0, 1)
    return record_fit(a, edid, sex, fit_args, f, cache, save)


JOBS_MAX = 4          # fits at once by default (--jobs auto): a fit holds Skyrim's armour records, both bodies and the
#                       archive indexes, and converts textures with texconv; 4 leaves the rest of a 16-core PC free


def auto_jobs(cpus=None) -> int:
    """--jobs auto: a quarter of the logical CPUs, at most JOBS_MAX, at least 1."""
    cpus = cpus or os.cpu_count() or 1
    return max(1, min(JOBS_MAX, cpus // 4))


def _fit_in_worker(fit, a, edid: str, sex: str, fit_args, log: str) -> dict:
    """One fit in a worker process, its output to its own log (the console would interleave several fits')."""
    import contextlib
    import time
    import traceback
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as fh, contextlib.redirect_stdout(fh), contextlib.redirect_stderr(fh):
        try:
            f = fit(a, edid, sex, fit_args)
        except Exception as e:                                # noqa: BLE001 - reported as this fit's error
            traceback.print_exc()
            f = {"error": f"{type(e).__name__}: {e} (log {log})"}
    f["seconds"] = round(time.time() - t0, 1)
    return f


def fit_parallel(a, todo, fit_args, cache: dict, save, jobs: int) -> dict:
    """{(edid, sex): fit} of the fits in todo, `jobs` at a time, each in a fresh process (2026-11-30, owner: a
    city's outfits took 1.5 hours one fit after another on a 16-core PC; the fits do not depend on each other). Each
    fit is the same gear_fit run as one after another (its output in --out/_logs/<item>.log); finished fits are saved
    to the cache as they come in, so a stopped run keeps them. A worker dying (out of memory) stops the run before
    the plugin is written: run again to fit what is left."""
    import concurrent.futures as cf
    import multiprocessing as mp
    import gear_fit
    logs = os.path.join(a.out, "_logs")
    os.makedirs(logs, exist_ok=True)
    # each process's numpy on its share of the CPUs (texconv is left alone); the same results at any thread count
    for v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(v, str(max(1, (os.cpu_count() or 1) // jobs)))
    kw = {"max_tasks_per_child": 1} if sys.version_info >= (3, 11) else {}
    out, broken = {}, None
    print(f"fitting {len(todo)} item / sex versions, {jobs} at a time (logs in {logs})")
    with cf.ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn"), **kw) as pool:
        futs = {}
        for edid, sex in todo:
            log = os.path.join(logs, gear_fit.safe_name(f"{edid}_{TAG[sex]}") + ".log")
            print(f"--- {edid} ({sex}): gear_fit.py queued (log {os.path.basename(log)})")
            futs[pool.submit(_fit_in_worker, fit_item, a, edid, sex, fit_args, log)] = (edid, sex)
        for n, fut in enumerate(cf.as_completed(futs), 1):
            edid, sex = futs[fut]
            try:
                f = fut.result()
            except cf.process.BrokenProcessPool as e:
                broken = broken or e
                continue
            f["progress"] = f"{n}/{len(futs)}"
            out[(edid, sex)] = record_fit(a, edid, sex, fit_args, f, cache, save)
    if broken is not None:
        left = [f"{e} ({s})" for e, s in todo if (e, s) not in out]
        sys.exit(f"a fit process died ({broken}); {len(out)} fits finished and saved, not fitted: {', '.join(left)}. "
                 "Nothing written to the plugin: run the same command again (finished fits are reused), "
                 "with a lower --jobs if memory ran out")
    return out


def kept_records(path: str, dropped) -> list:
    """The records of an existing plugin whose EditorID is not in `dropped`."""
    if not os.path.isfile(path):
        return []
    drop = {e.lower() for e in dropped}
    types = [b"ARMA", b"MRPH", b"ARMO", b"OTFT", b"NPC_"]
    return [r for r in sfplugin.records(path, types) if sfplugin.edid(r[2]).lower() not in drop]


def test_npcs(sf_esm: str, outfit_fid: int, fid_of, label: str):
    """Two NPCs, copies of face_fit's fixed body NPCs (male, female: the bodies the gear is fitted to) without their
    templates, scripts and gear, wearing `outfit_fid` as default and space outfit."""
    import face_fit
    npcs = {sfplugin.edid(s).lower(): (t, h, s) for t, h, s, _fid in sfplugin.records(sf_esm, [b"NPC_"])}
    out, rows = [], []
    for sex, tpl_edid in zip(SEXES, face_fit.BODY_NPC):
        tpl = npcs.get(tpl_edid.lower())
        if tpl is None:
            rows.append({"sex": sex, "note": f"no NPC {tpl_edid} in Starfield.esm"})
            continue
        edid = f"{TEST_NPC}_{TAG[sex]}"
        o = struct.pack("<I", outfit_fid)
        subs = face_fit.without_templates(sfplugin.edit(tpl[2], {b"EDID": sfplugin.zs(edid),
                                                                  b"FULL": sfplugin.zs(f"{label} ({sex})")},
                                                        drop=face_fit.STRIP + face_fit.STRIP_GEAR))
        subs = sfplugin.edit(subs, {b"DOFT": o, b"SOFT": o})
        fid = fid_of(edid)
        out.append((b"NPC_", tpl[1], subs, fid))
        rows.append({"sex": sex, "edid": edid, "NPC": f"{fid:08X}", "template": tpl_edid})
    return out, rows


def converted_outfits(plugin_path: str, sf_esm: str, child: bool) -> list:
    """Skyrim OTFT EditorIDs of the outfits earlier runs put in the plugin (S2S_<OTFT>; the test NPCs' outfit left
    out), the children's (child=True) or the adults': a children's outfit's items or their addons are on Starfield's
    ChildRace (RNAM, os_export.item_records race)."""
    if not os.path.isfile(plugin_path):
        return []
    recs = sfplugin.records(plugin_path, [b"ARMO", b"ARMA", b"OTFT"])
    child_race = next((fid for _t, _h, s_, fid in sfplugin.records(sf_esm, [b"RACE"])
                       if sfplugin.edid(s_) == "ChildRace"), None)
    on_child = set()
    if child_race is not None:
        cr = struct.pack("<I", child_race)
        on_child = {fid for t, _h, s_, fid in recs if t in (b"ARMO", b"ARMA") and dict(s_).get(b"RNAM") == cr}
    addons = {fid: [struct.unpack_from("<I", bytes(d))[0] for sg, d in s_ if sg == b"MODL" and len(d) >= 4]
              for t, _h, s_, fid in recs if t == b"ARMO"}
    out = []
    for t, _h, s_, _fid in recs:
        e = sfplugin.edid(s_)
        if t != b"OTFT" or not e.startswith("S2S_") or e == f"{TEST_NPC}_Outfit":
            continue
        inam = b"".join(bytes(d) for sg, d in s_ if sg == b"INAM")
        items = [struct.unpack_from("<I", inam, i)[0] for i in range(0, len(inam) - 3, 4)]
        is_child = any(i in on_child or any(x in on_child for x in addons.get(i, ())) for i in items)
        if is_child == child:
            out.append(e[4:])
    return out


def head_addons(inv: dict, fid: int, race: str) -> list:
    """ARMA FormIDs (at most one) of a body item's head-only addon for the race: a hooded robe's hood (owner
    2026-12-06: Heimskr's hood missing; the hooded monk robes came out as skin + robe). Skyrim draws every addon of an
    armor that fits the race (supported); gear_fit fits only the first (os_convert.worn_meshes)."""
    a = inv["armo"].get(fid) or {}
    adds = [x for x in a.get("addons", ()) if x in inv["arma"]]
    fit = [x for x in adds if race and (inv["arma"][x]["race"] == race or race in inv["arma"][x]["extra_races"])]
    pool = fit or adds
    return [x for x in pool[1:] if helmetfit.is_head_gear(inv["arma"][x]["slots"])][:1]


def head_gear_notes(outfits, carried: dict, inv: dict) -> list:
    """Notes on head gear an outfit conversion leaves out (owner 2026-12-06: Olava's and Fralia's missing): a named
    NPC's inventory head gear (CNTO; Skyrim equips it too, the outfit does not hold it), and head gear an outfit's
    leveled list may give instead of the entry taken, when the outfit gets none."""
    def is_head(f):
        return f in inv["armo"] and helmetfit.is_head_gear(inv["armo"][f].get("slots") or [])
    out = []
    for npc, fids in carried.items():
        for f in fids:
            if is_head(f):
                h = inv["armo"][f]
                out.append(f"{npc}: carries head gear {h['edid']} (slots {h['slots']}) in its inventory, not its "
                           "outfit: not converted with the outfit")
    for o in outfits:
        if any(is_head(f) for f in o["armor"]):
            continue
        for lv, f in o.get("others", ()):
            if is_head(f):
                out.append(f"outfit {o['edid']}: its leveled list {lv} may also give head gear "
                           f"{inv['armo'][f]['edid']} (slots {inv['armo'][f]['slots']}): not taken (the first "
                           "entry giving armor is)")
    return out


def head_gear(a, inv, edids, by_edid, sexes, staging, sky, strings, ids, rep, hoods=()) -> tuple:
    """({Skyrim ARMO EditorID (lower case): ARMO FormID}, records, {item EditorID: [extra addon]}) of the head items
    among `edids`, converted as the helmet pack does (helmet_pack.HeadGear: worn the way Starfield's hats are, owner
    2026-12-06: "give the converted NPCs their helmets and hats"), with ids kept in the id file (S2S_<ARMO>,
    S2S_<ARMO>_Head_AA); hoods: [(item EditorID, ARMO FormID, ARMA FormID)] head addons of body items, each made an
    ARMA (S2S_<ARMO>_Head_AA) for that item's ARMO (os_export.item_records extra_addons)."""
    if not edids and not hoods:
        return {}, [], {}
    import gear_fit
    import helmet_pack
    hrep = rep.setdefault("head_gear", {"items": []})
    hg = helmet_pack.HeadGear(a.skyrim_data, a.starfield, gear_fit.find_texconv(a.texconv), staging, hrep,
                              [s == "female" for s in sexes], a.race, sky=sky, out_dir=HEAD_DIR)
    fids, recs, extra = {}, [], {}
    for ed, fid, addon in hoods:
        row, models = hg.convert(inv, fid, addon)
        hrep["items"].append(row)
        if not models:
            continue
        slots = inv["arma"][addon]["slots"]
        aa, _ao = hg.records(f"S2S_{ed}", item_name(inv["armo"][fid], strings), models, slots,
                             arma_fid=ids(f"S2S_{ed}_Head_AA"), arma_edid=f"S2S_{ed}_Head_AA")
        recs.append(aa)
        bits = helmetfit.head_bits(slots)
        extra.setdefault(ed, []).append({"ARMA": aa[3], "slots": [i for i in range(64) if bits >> i & 1],
                                         "male": models.get(False), "female": models.get(True), "key": "Head"})
        row.update(ARMA=f"{aa[3]:08X}", on_item=ed, bits=f"0x{bits:X}")
    for e in edids:
        fid = by_edid[e.lower()]
        armo = inv["armo"][fid]
        row, models = hg.convert(inv, fid)
        hrep["items"].append(row)
        base = f"S2S_{armo['edid']}"
        if not models:
            continue
        aa, ao = hg.records(base, item_name(armo, strings), models, armo["slots"], arma_fid=ids(f"{base}_Head_AA"),
                            armo_fid=ids(base), arma_edid=f"{base}_Head_AA")
        recs += [aa, ao]
        fids[armo["edid"].lower()] = ao[3]
        row.update(ARMO=f"{ao[3]:08X}", bits=f"0x{helmetfit.head_bits(armo['slots']):X}")
    return fids, recs, extra


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True)
    ap.add_argument("--starfield", required=True, help="Starfield install folder")
    ap.add_argument("--out", required=True, help="the mod folder (outside the repository), e.g. $mods\\S2S Clothes")
    ap.add_argument("--armor", action="append", default=[], help="Skyrim ARMO EditorID (repeatable)")
    ap.add_argument("--outfit", action="append", default=[], help="Skyrim OTFT EditorID: its items and the outfit")
    ap.add_argument("--npc", action="append", default=[], help="Skyrim NPC EditorID: its default outfit, as --outfit")
    ap.add_argument("--race", default="NordRace", help="the Skyrim race whose addons are fitted (a child race, "
                    "e.g. NordRaceChild: children's clothes, fitted from its own body and worn by ChildRace)")
    ap.add_argument("--skyrim-mods-dir", default="",
                    help="folder of Skyrim mod folders (MO2: <ModOrganizer>/Skyrim Special Edition/mods)")
    ap.add_argument("--skyrim-mod", action="append", default=[],
                    help="a Skyrim mod folder (name under --skyrim-mods-dir, or a path), repeatable, in load order "
                         "(face_fit.py's: RS Children Overhaul for the children's clothes)")
    ap.add_argument("--sexes", default="male,female")
    ap.add_argument("--helmets", action="store_true",
                    help="head gear through the outfit fit (gear_fit.py --helmets; failed on the iron helmet "
                         "2026-11-08) instead of the helmet path")
    ap.add_argument("--no-head-gear", action="store_true",
                    help="leave helmets, hoods, hats and circlets out (default: converted the way Starfield's hats "
                         "are worn, as helmet_pack.py, and listed in the outfits)")
    ap.add_argument("--all-outfits", action="store_true",
                    help="also rebuild every outfit earlier runs put in the plugin (adults', or children's with a "
                         "child --race): e.g. to give them their head gear; unchanged fits are reused")
    ap.add_argument("--texconv", default="", help="texconv.exe for the head gear's textures (default: found)")
    ap.add_argument("--fit-args", default="", help="more gear_fit.py options, e.g. \"--conform\"")
    ap.add_argument("--test-npcs", action="store_true", help="a male and a female test NPC wearing the first outfit "
                                                             "(or all converted items)")
    ap.add_argument("--replace-all", action="store_true", help="drop items converted in earlier runs from the plugin "
                                                               "(their ids stay reserved in the id file)")
    ap.add_argument("--archive2", default="")
    ap.add_argument("--refit", action="store_true",
                    help="fit every item again (default: an item / sex fitted before with the same inputs and code "
                         "is reused)")
    ap.add_argument("--refit-male", action="store_true",
                    help="also fit male versions again (default: a male version already staged is kept as it is, even "
                         "with --refit; owner 2026-11-20)")
    ap.add_argument("--reuse-staged", action="store_true",
                    help="take every item / sex whose stage report is already on disk (and finished) as fitted, "
                         "without checking how it was made: fits from before the cache, or from a stopped run")
    ap.add_argument("--dry-run", action="store_true", help="list each item's meshes per sex; write nothing")
    ap.add_argument("--jobs", default="auto",
                    help="fits at once, each in its own process (auto: a quarter of the CPUs, at most "
                         f"{JOBS_MAX}; 1: one after another in this process, as before)")
    a = ap.parse_args(argv)
    from fo4sf import gearfit as _gf
    note = _gf.scipy_note()
    if note:
        print(note)
    if os.path.abspath(a.out).lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    sexes = [s.strip() for s in a.sexes.split(",") if s.strip() in SEXES]
    if not sexes:
        ap.error("--sexes: male and / or female")
    esm = os.path.join(a.skyrim_data, "Skyrim.esm")
    sf_data = os.path.join(a.starfield, "Data")
    sf_esm = os.path.join(sf_data, "Starfield.esm")
    source = esm
    if a.skyrim_mod:
        from fo4sf import skyrimload
        source = skyrimload.LoadOrder(a.skyrim_data, skyrimload.mod_folders(a.skyrim_mods_dir, a.skyrim_mod))
        print("Skyrim load order:", ", ".join(source.loaded()))
    inv = skyrimarmor.read_armor_load_order(source) if source is not esm else skyrimarmor.read_armor(esm)
    by_edid = {x["edid"].lower(): fid for fid, x in inv["armo"].items() if x.get("edid")}
    more = converted_outfits(os.path.join(a.out, PLUGIN), sf_esm, gear_fit_child(a.race)) if a.all_outfits else []
    outfits, notes, carried = skyrim_outfits(source, list(a.outfit) + [o for o in more if o.lower() not in
                                                               {x.lower() for x in a.outfit}], a.npc)
    edids = list(a.armor) + [inv["armo"][f]["edid"] for o in outfits for f in o["armor"] if f in inv["armo"]]
    edids = list(dict.fromkeys(e for e in edids if e.lower() in by_edid))
    notes += [f"{e}: no ARMO with this EditorID" for e in a.armor if e.lower() not in by_edid]
    for o in outfits:
        notes += [f"outfit {o['edid']}: {x} (not armor)" for x in o["skipped"]]
    for n in notes:
        print("  " + n)
    if not edids:
        sys.exit("nothing to convert (--armor / --outfit / --npc)")
    head = [] if a.helmets or a.no_head_gear or gear_fit_child(a.race) else \
        [e for e in edids if helmetfit.is_head_gear(inv["armo"][by_edid[e.lower()]].get("slots") or [])]
    if a.no_head_gear and not a.helmets:
        notes += [f"{e}: head gear left out (--no-head-gear)" for e in edids
                  if helmetfit.is_head_gear(inv["armo"][by_edid[e.lower()]].get("slots") or [])]
    fitted = [e for e in edids if e not in head]
    hoods = [] if a.helmets or a.no_head_gear or gear_fit_child(a.race) else \
        [(inv["armo"][by_edid[e.lower()]]["edid"], by_edid[e.lower()], x) for e in fitted
         for x in head_addons(inv, by_edid[e.lower()], a.race)]
    for n in head_gear_notes(outfits, carried, inv):
        print("  " + n)
        notes.append(n)
    import os_convert
    if a.dry_run:
        for e in head:
            print(f"{e}: head gear, converted as helmet_pack.py (head fit, worn like Starfield's hats)")
        for ed, _f, x in hoods:
            m = inv["arma"][x]
            print(f"{ed}: head addon {m['edid']} (slots {m['slots']}) converted as head gear onto the item")
        for e in fitted:
            for sex in sexes:
                m = os_convert.worn_meshes(inv, [by_edid[e.lower()]], a.race, sex == "female")
                print(f"{e} ({sex}): " + (", ".join(f"{x['mesh']} (addon {x['addon']}, slots {x['slots']})"
                                                     for x in m) or "no worn mesh"))
        def named(fids):
            return ", ".join(f"{inv['armo'][f]['edid']} (slots {inv['armo'][f]['slots']})" for f in fids
                             if f in inv["armo"]) or "none"
        for o in outfits:
            print(f"outfit {o['edid']}: {len(o['armor'])} items" + (f", worn by {', '.join(o['npcs'])}"
                                                                    if o["npcs"] else "") + f": {named(o['armor'])}")
        for npc, fids in carried.items():           # head gear only (2026-12-06: Olava's 120 rings drowned it)
            heads = [f for f in fids if f in inv["armo"] and helmetfit.is_head_gear(inv["armo"][f].get("slots") or [])]
            print(f"{npc}: {len(fids)} armor items in its inventory, head gear: {named(heads)}")
        return 0
    os.makedirs(a.out, exist_ok=True)
    plugin_path = os.path.join(a.out, PLUGIN)
    seed = [(sfplugin.edid(r[2]), r[3]) for r in kept_records(plugin_path, ())]
    ids = IdMap(os.path.join(a.out, IDS), 1, seed)
    staging = os.path.join(a.out, "_staging")
    if a.replace_all:
        shutil.rmtree(staging, ignore_errors=True)
    sky = source.archives if source is not esm else bsa.SkyrimArchives(a.skyrim_data)
    import npc_records
    strings = npc_records.skyrim_names(sky)
    fit_args = shlex.split(a.fit_args)
    if gear_fit_child(a.race):
        fit_args = child_fit_args(fit_args)
    items, rep = [], {"items": {}, "notes": notes}
    fit_cache = {} if a.replace_all else load_fit_cache(a.out)

    def save_cache():
        with open(os.path.join(a.out, FIT_CACHE), "w", encoding="utf-8") as fh:
            json.dump(fit_cache, fh, indent=1)
    jobs = auto_jobs() if str(a.jobs).lower() == "auto" else max(1, int(a.jobs))
    done = {}
    if jobs > 1:
        # which fits can be reused first, then the rest in parallel; the items are then put together as before
        todo = []
        for e in fitted:
            ed = inv["armo"][by_edid[e.lower()]]["edid"]
            for sex in sexes:
                got = reused_fit(a, ed, sex, fit_args, fit_cache, save_cache)
                if got is not None:
                    done[(ed, sex)] = got
                else:
                    todo.append((ed, sex))
        if len(todo) > 1:
            done.update(fit_parallel(a, todo, fit_args, fit_cache, save_cache, min(jobs, len(todo))))
    for e in fitted:
        armo = inv["armo"][by_edid[e.lower()]]
        fits = {sex: done.get((armo["edid"], sex)) or fit_or_reuse(a, armo["edid"], sex, fit_args, fit_cache,
                                                                     save_cache) for sex in sexes}
        rows = {sex: fits[sex].get("rows") or [] for sex in sexes}
        if gear_fit_child(a.race):
            # a child item is one addon on a slot ChildRace names (CHILD_SLOTS): its parts merged per sex
            one = merge_child_item(a.out, armo["edid"], rows, child_slot(armo.get("slots")))
            pairs, slot_notes = ([one] if one else []), []
        else:
            pairs, slot_notes = pair_parts(rows.get("male", []), rows.get("female", []))
        rep["items"][armo["edid"]] = {"fits": {s: {k: v for k, v in f.items() if k != "rows"} for s, f in fits.items()},
                                      "slot_moves": slot_notes}
        if pairs:
            items.append({"edid": armo["edid"], "full": item_name(armo, strings), "pairs": pairs})
    for n in sit_lines(a.out, [inv["armo"][by_edid[e.lower()]]["edid"] for e in fitted], sexes):
        print("  " + n)
    import os_export
    _material, tpl_vertices = os_export.template_model(sf_data)
    import gear_fit
    child_race = None
    if gear_fit.is_child_race(a.race):
        # children's clothes on Starfield's ChildRace, as its own child outfits (and so our S2S_<Race>ChildRace,
        # whose armor race is ChildRace: race_heads.child_race_record)
        child_race = next((fid for _t, _h, s_, fid in sfplugin.records(sf_esm, [b"RACE"])
                           if sfplugin.edid(s_) == "ChildRace"), None)
        print(f"children's clothes: addons on ChildRace {child_race:08X}" if child_race is not None
              else "children's clothes: no ChildRace in Starfield.esm (addons keep the template's race)")
    head_fids, head_recs, extra = head_gear(a, inv, head, by_edid, sexes, staging, sky, strings, ids, rep, hoods)
    for it in items:
        if extra.get(it["edid"]):
            it["extra_addons"] = extra[it["edid"]]
    recs, prep = os_export.item_records(sf_esm, items, [{"edid": o["edid"], "items": [
        inv["armo"][f]["edid"] for f in o["armor"] if f in inv["armo"]]} for o in outfits], ids, tpl_vertices,
        race=child_race, extra_armo=head_fids)
    recs = head_recs + recs
    new_edids = [sfplugin.edid(r[2]) for r in recs]
    # what this run's items and outfits wrote last time goes (renamed parts too); everything else in the plugin stays
    old_owned = {x.lower() for k in list(edids) + [o["edid"] for o in outfits] for x in ids.owned.get(k, [])}
    for it in items:
        base = f"S2S_{it['edid']}".lower()
        ids.owned[it["edid"]] = [x for x in new_edids if x.lower() == base or x.lower().startswith(base + "_")]
    for e in head:
        ed = inv["armo"][by_edid[e.lower()]]["edid"]
        if ed.lower() in head_fids:
            ids.owned[ed] = [f"S2S_{ed}", f"S2S_{ed}_Head_AA"]
    for o in outfits:
        ids.owned[o["edid"]] = [f"S2S_{o['edid']}"]
    tests = []
    if a.test_npcs:
        first = next((o for o in prep["outfits"] if o["OTFT"]), None)
        if first is not None:
            o_fid, label = int(first["OTFT"], 16), f"S2S {first['edid']}"
        else:
            o_fid = ids(f"{TEST_NPC}_Outfit")
            recs.append(os_export.outfit_record(os_export.part_templates(sf_esm), f"{TEST_NPC}_Outfit",
                                                [int(i["ARMO"], 16) for i in prep["items"] if i["ARMO"]], o_fid))
            label = "S2S item test"
        t_recs, tests = test_npcs(sf_esm, o_fid, ids, label)
        recs += t_recs
    new = {sfplugin.edid(r[2]).lower() for r in recs}
    keep = [] if a.replace_all else [r for r in kept_records(plugin_path, old_owned)
                                     if sfplugin.edid(r[2]).lower() not in new]
    info = sfplugin.header_info(sf_esm)
    with open(plugin_path, "wb") as fh:
        fh.write(sfplugin.build(keep + recs, info, author="Skyrim2Starfield clothes", masters=["Starfield.esm"]))
    ids.save()
    save_cache()
    reused = [f"{e} ({s_})" for e, r in rep["items"].items() for s_, f in r["fits"].items() if f.get("reused")]
    if reused:
        print(f"{len(reused)} item fits unchanged, reused (--refit to fit again): {', '.join(reused)}")
    packed = None
    if os.path.isdir(staging):
        import hair_pack
        base = os.path.splitext(PLUGIN)[0]
        packed = hair_pack.pack(staging, a.out, a.starfield, a.archive2 or None, f"{base} - Main.ba2",
                                f"{base} - Textures.ba2")
    rep.update(records=prep, test_npcs=tests, kept_from_plugin=len(keep), packed=packed,
               outfits=[{k: v for k, v in o.items() if k != "armor"} for o in outfits])
    with open(os.path.join(a.out, "item_convert.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1, default=str)
    print(f"{PLUGIN}: {len(recs)} records written, {len(keep)} kept from earlier runs; ids in {IDS}")
    for it in prep["items"]:
        print(f"{it['edid']} \"{it.get('full')}\": ARMO {it['ARMO']}  player.additem "
              f"xx{int(it['ARMO'], 16) & 0xFFFFFF:06X} 1" if it["ARMO"] else f"{it['edid']}: {it.get('note')}")
        for p in it["parts"]:
            print(f"  {p['key']}: slots {p['slots']}, male {(p['male'] or {}).get('model', '-')}, "
                  f"female {(p['female'] or {}).get('model', '-')}" + (f"  ({p['one_sex']} only)" if p["one_sex"]
                                                                        else ""))
    for h in rep.get("head_gear", {}).get("items", []):
        sx = "; ".join(f"{sx_[0]}: " + ("ok" if x.get("ok") else f"not converted ({x.get('reason')})")
                       for sx_, x in h["sexes"].items())
        if h.get("addon"):
            print(f"{h['skyrim']}: its head addon {h['addon']} (hair {h['hair']}) " +
                  (f"as ARMA {h['ARMA']} on the item ({sx})" if h.get("ARMA") else f"not converted ({sx})"))
            continue
        print(f"{h['skyrim']} (head gear, hair {h['hair']}): "
              + (f"ARMO {h['ARMO']}  player.additem xx{int(h['ARMO'], 16) & 0xFFFFFF:06X} 1  ({sx})"
                 if h.get("ARMO") else f"not converted ({sx})"))
    for e, r in rep["items"].items():
        for sex, f in r["fits"].items():
            if f.get("error"):
                print(f"  {e} ({sex}) not fitted: {f['error']}")
    for o in prep["outfits"]:
        print(f"outfit {o['edid']}: OTFT {o['OTFT']}, {len(o['items'])} items"
              + (f", missing {', '.join(o['missing'])}" if o["missing"] else ""))
    for t in tests:
        if t.get("NPC"):
            print(f"test NPC ({t['sex']}): player.placeatme xx{int(t['NPC'], 16) & 0xFFFFFF:06X}")
        else:
            print(f"test NPC ({t['sex']}): {t['note']}")
    print("textures:", packed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
