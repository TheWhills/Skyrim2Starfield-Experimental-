"""Skyrim helmets, hoods and circlets as Starfield head apparel (S2SHelmets.esm), a test pack.

2026-12-04 (owner: "it might be time to try our hand at helmets"). Head gear is left out of the outfit fit since the
iron helmet (2026-11-08: the body fit's neck steps wrapped it like a collar); the owner asked for it "worn the way
Starfield's hats are". This pack does that, on the owner's PC, in one run (fo4sf.helmetfit has the steps and why):

  1. reads the chosen Skyrim armor records (--armor EDID, repeatable; --list prints every head item) from Skyrim.esm,
     and each one's worn model for the race (--race, default NordRace) and each sex;
  2. places each model on Starfield's head of that sex by the measured head fit (the wigs' and Skyrim hairs'), pushes
     it out of the head and the eyeballs by --gap mm where the skulls differ, converts its textures (the outfit converter's
     SkyrimConverter) and leaves out shapes with no texture (the iron helmet's eye-shadow band);
  3. writes the model and its <model>_facebones.nif twin (drawn on the player and named NPCs) per sex, and one head
     apparel ARMO / ARMA per item copied from a vanilla hat (keyword ArmorTypeApparelHead), male and female models,
     on the hat slot, hiding the hair under helmets, hoods and masks (circlets keep it);
  4. packs "S2SHelmets - Main.ba2" / "- Textures.ba2" (Archive2) or leaves the files loose, and lists the FormIDs.

    python -I scripts\\armor\\helmet_pack.py --skyrim-data "<Skyrim SE>\\Data" --starfield "<Starfield folder>"
        --texconv "<texconv.exe>" --out "<MO2 mods>\\S2S Helmets" --armor ArmorIronHelmet --armor ArmorHideHelmet

    python -I scripts\\armor\\helmet_pack.py --skyrim-data "<Skyrim SE>\\Data" --list

Read-only on both games' files. Unresolved until seen in game: the fit on the head, the hair hiding per kind of item,
the male face-bone twin (read from the vanilla hat's own male file; the female one as the verified wigs).
"""
import argparse
import json
import os
import re
import shutil
import struct
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "scripts", "npc"))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from fo4sf import helmetfit, sfplugin, skyrimarmor, skyrimhair, skyrimnif, skyrimskin, smpcloth  # noqa: E402
from fo4sf import nif as nifmod  # noqa: E402

PLUGIN = "S2SHelmets.esm"
MAIN_BA2 = "S2SHelmets - Main.ba2"
TEX_BA2 = "S2SHelmets - Textures.ba2"
OUT_DIR = "s2s/helmets"
EDID_PREFIX = "S2S_Helmet_"


def head_items(inv: dict) -> list:
    """[(EditorID, slots, name or None)] of the plugin's playable head gear (helmetfit.is_head_gear) with an addon."""
    out = []
    for _fid, a in sorted(inv["armo"].items(), key=lambda kv: kv[1].get("edid") or ""):
        if a.get("edid") and a.get("addons") and not a.get("non_playable") and helmetfit.is_head_gear(a["slots"]):
            out.append((a["edid"], sorted(a["slots"]), a.get("full")))
    return out


def shape_materials(conv, n) -> list:
    """[Starfield .mat or None] per skinned shape of a parsed Skyrim NIF, in skinned_shapes order (None: no texture
    or the conversion fell back to the neutral material). By index, not name: a helmet may repeat a shape name."""
    out = []
    for s in skyrimskin.skinned_shapes(n):
        try:
            m = conv._shape_material(n, s)
        except Exception as e:                           # noqa: BLE001 (report; the shape is left out)
            conv.material_errors[(s.name or b"").decode("latin-1", "replace")] = f"{type(e).__name__}: {e}"
            m = None
        out.append(None if m == conv.neutral else m)
    return out


def back_faces(n) -> list:
    """[double-sided] per skinned shape (Skyrim draws their back faces too)."""
    return [bool(skyrimnif.double_sided(n, s.shader_ref)) for s in skyrimskin.skinned_shapes(n)]


def build_one(raw: bytes, conv, sf_world: dict, ctx, fb, staging: str, out_name: str, gap: float,
              face_gap: float = helmetfit.FACE_ROOM, alt=None) -> dict:
    """Convert one Skyrim head model for one sex: placed by ctx's head fit, untextured shapes left out, pushed out of
    ctx.head_surface by `gap`, written with its _facebones twin into staging as out_name. alt: the addon's texture
    swaps (gear_fit.mesh_alts' form): those shapes take the swapped texture set. Returns its report row."""
    import hair_pack
    from fo4sf import skyrimconvert
    row = {"ok": False}
    n = nifmod.parse(raw)
    hair = skyrimhair.convert(raw, None, sf_world, ctx.head_scale, tuple(ctx.head_offset))
    # 2026-12-07 (owner's guard run): Whiterun's guard helmet is the Stormcloak helmet with the hold's texture set
    # swapped in by its addon (MO2S / MO3S), as the guard cuirass; without the swap it came out Stormcloak blue
    conv._alt_by_block = skyrimconvert.alt_texture_blocks(skyrimskin.skinned_shapes(n), alt) if alt else {}
    try:
        mats = shape_materials(conv, n)
    finally:
        conv._alt_by_block = {}
    if alt:
        row["texture_swaps"] = [{"shape": e["name"], "diffuse": e["textures"][0]} for e in alt]
    names = [(s.name or b"").decode("latin-1", "replace") for s in skyrimskin.skinned_shapes(n)]
    hair, mats, backs, dropped = helmetfit.keep_shapes(hair, mats, back_faces(n), names)
    row["shapes"] = [(sh.name or b"").decode("latin-1") for sh in hair.shapes]
    if dropped:
        row["left_out_no_texture"] = dropped
    if not hair.shapes:
        row["reason"] = "no shape with a texture"
        return row
    row["bones"] = sorted({b for sh in hair.shapes for vw in sh.weights for b, _w in vw})
    if ctx.head_surface is not None:
        hair, row["fit"] = helmetfit.fit(hair, ctx.head_surface[0], ctx.head_surface[1], gap,
                                         eyes=getattr(ctx, "eyes", None), face_gap=face_gap)
    else:
        row["fit"] = "Starfield head mesh not found: placed by the head fit only, not pushed out"
    hair_pack.write_files(staging, skyrimhair.nif_files(hair, mats, None, sf_world, out_name, backs))
    if fb is not None:
        row["_fb"] = (hair, mats, None, out_name, backs)
        hair_pack.write_files(staging, hair_pack.facebones_files(row, fb, sf_world, False, spread=False))
        row.pop("_fb", None)
        row["facebones"] = True
    else:
        row["facebones"] = False
    row.update(ok=True, model=out_name.replace("/", "\\") + ".nif", materials=mats,
               vertices=int(sum(len(sh.positions) for sh in hair.shapes)))
    return row


def sex_model(arma, female: bool) -> str:
    """The worn model an ARMA names for one sex (MOD3 female / MOD2 male, else the other), as written."""
    d = dict((k, bytes(v)) for k, v in arma[2])
    for k in ((b"MOD3", b"MOD2") if female else (b"MOD2", b"MOD3")):
        if d.get(k, b"\0")[:1] != b"\0":
            return d[k].split(b"\0")[0].decode("latin-1")
    return ""


def with_bits(subs, bits: int) -> list:
    """BO64's slot bits replaced (its bytes after the first 8 kept)."""
    out = []
    for sig, d in subs:
        if sig == b"BO64" and len(d) >= 8:
            d = struct.pack("<Q", bits) + bytes(d[8:])
        out.append((sig, d))
    return out


def with_models(subs, male: str, female: str) -> list:
    """The addon's worn / first-person models: MOD2 / MOD4 the male model, MOD3 / MOD5 the female (each falls back to
    the other sex's); a female model the template has no MOD3 for is added right after MOD2's run (its FLLD)."""
    male, female = male or female, female or male
    out, has3 = [], any(s == b"MOD3" for s, _d in subs)
    pending = None
    for sig, d in subs:
        if pending is not None and sig not in (b"FLLD",):
            out.append(pending)
            pending = None
        if sig in (b"MOD2", b"MOD4"):
            d = sfplugin.zs(male)
        elif sig in (b"MOD3", b"MOD5"):
            d = sfplugin.zs(female)
        out.append((sig, d))
        if sig == b"MOD2" and not has3 and female != male:
            pending = (b"MOD3", sfplugin.zs(female))
    if pending is not None:
        out.append(pending)
    return out


def helmet_records(armo_t, arma_t, first_index: int, edid: str, name: str, male: str, female: str,
                   sky_slots) -> tuple:
    """(ARMA, ARMO) of one head item copied from a vanilla hat (weapon_test_pack.left_blade_records), its models per
    sex and both records on helmetfit.head_bits(sky_slots)."""
    import weapon_test_pack as wtp
    aa, ao = wtp.left_blade_records(armo_t, arma_t, first_index, edid, name, male or female)
    bits = helmetfit.head_bits(sky_slots)
    aa = (aa[0], aa[1], with_bits(with_models(aa[2], male, female), bits), aa[3])
    ao = (ao[0], ao[1], with_bits(ao[2], bits), ao[3])
    return aa, ao


def slot_bits_of(rec) -> int:
    return next((struct.unpack_from("<Q", bytes(d))[0] for s, d in rec[2] if s == b"BO64" and len(d) >= 8), 0)


def head_context(a, sf_world: dict, report: dict, female: bool):
    """A settings namespace with one sex's head fit (head_scale / head_offset, head_surface) (hair_pack.setup_head)."""
    import hair_pack
    ctx = types.SimpleNamespace(skyrim_data=a.skyrim_data, starfield=a.starfield, uniform_fit=a.uniform_fit,
                                head_scale=skyrimhair.HEAD_SCALE, head_offset=list(skyrimhair.HEAD_OFFSET),
                                conform=True, follow_head=False)
    hair_pack.setup_head(ctx, sf_world, report, female=female)
    ctx.eyes = None
    if ctx.head_surface is not None:         # the eyeballs, cleared like the head (2026-12-06: the guard's visor)
        raw = hair_pack.read_game_file(a.starfield, hair_pack.SF_HEADS[female])
        got = hair_pack.game_mesh_of(a.starfield, raw) if raw is not None else None
        if got is not None:
            pts, nrm, report["eye_guard"] = helmetfit.eye_guard(got[0], got[3])
            ctx.eyes = (pts, nrm) if len(pts) else None
    return ctx


class HeadGear:
    """The helmet conversion set up once, for this pack and for item_convert's outfits (2026-12-06, owner: "give the
    converted NPCs their helmets and hats"): the vanilla hat records, the texture converter into `staging`, and per sex
    the head fit with its eye guard and the _facebones template. convert() builds one Skyrim head item per sex,
    records() its ARMA / ARMO."""

    def __init__(self, skyrim_data: str, starfield: str, texconv: str, staging: str, report: dict, sexes=(False, True),
                 race: str = "NordRace", gap: float = helmetfit.GAP, face_gap: float = helmetfit.FACE_ROOM,
                 uniform_fit: bool = False, cloth_template: str = None, content_resources: str = None, sky=None,
                 out_dir: str = OUT_DIR, warn=print, source=None):
        import hair_pack
        from fo4sf import bsa, skyrimconvert
        self.race, self.gap, self.face_gap, self.out_dir, self.sexes = race, gap, face_gap, out_dir, list(sexes)
        # where the addons' swapped texture sets (TXST) are read: Skyrim.esm, or item_convert's load order
        self.source = source if source is not None else os.path.join(skyrim_data, "Skyrim.esm")
        self._texture_sets = {}
        cr = content_resources or os.path.join(starfield, "Tools", "ContentResources.zip")
        esm = os.path.join(starfield, "Data", "Starfield.esm")
        for p_, what in ((cr, "ContentResources.zip (Creation Kit)"), (esm, "Starfield.esm")):
            if not os.path.isfile(p_):
                raise SystemExit(f"{what} not found: {p_}")
        template_blob = (hair_pack.read_template(cloth_template) if cloth_template
                         else hair_pack.find_template(starfield, report))
        report.setdefault("cloth_template", cloth_template)
        sk = smpcloth.human_skeleton(smpcloth.check_template(template_blob))
        world = smpcloth.skeleton_world(sk)
        self.sf_world = {b["name"]: world[i] for i, b in enumerate(sk["bones"])}
        sf = sfplugin.records(esm, [b"ARMO", b"ARMA", b"KYWD"])
        kw_names = {fid: sfplugin.edid(s) for t, _h, s, fid in sf if t == b"KYWD"}
        self.armo_t, self.arma_t = hair_pack.head_apparel([r for r in sf if r[0] == b"ARMO"],
                                                          [r for r in sf if r[0] == b"ARMA"], kw_names)
        report["apparel_template"] = {
            "armo": sfplugin.edid(self.armo_t[2]), "arma": sfplugin.edid(self.arma_t[2]),
            "arma_bits": f"0x{slot_bits_of(self.arma_t):X}", "armo_bits": f"0x{slot_bits_of(self.armo_t):X}",
            "male_model": sex_model(self.arma_t, False), "female_model": sex_model(self.arma_t, True)}
        self.sky = sky if sky is not None else bsa.SkyrimArchives(skyrim_data)
        self.conv = skyrimconvert.SkyrimConverter(self.sky, staging, texconv, cr, collision_template=None,
                                                  prefix=hair_pack.PREFIX)
        self.staging = staging
        a = types.SimpleNamespace(skyrim_data=skyrim_data, starfield=starfield, uniform_fit=uniform_fit)
        self.heads = {}
        for female in self.sexes:
            rep_ = report.setdefault("heads", {}).setdefault("female" if female else "male", {})
            ctx = head_context(a, self.sf_world, rep_, female)
            # the female face bones as the verified wigs (the cloth template hair's file first); the male from the
            # vanilla hat's own male _facebones file (seen right on the owner's male character, 2026-12-06)
            fb = hair_pack.facebones_template(starfield, sex_model(self.arma_t, female), rep_,
                                              report.get("cloth_template") if female else None)
            if fb is None:
                warn(f"WARNING: no {'female' if female else 'male'} _facebones model for the vanilla hat "
                     f"({rep_.get('facebones', {}).get('hat_file')}): the helmets will not show on the player or "
                     "named NPCs of that sex (the game draws that file on actors with face bones)")
            self.heads[female] = (ctx, fb)

    def convert(self, inv: dict, fid: int, addon: int = None) -> tuple:
        """(report row, {female: model path}) of one Skyrim head item (its ARMO FormID in `inv`), built per sex;
        addon: one ARMA of it to build instead of the race's first (a hooded robe's hood, whose own slots count)."""
        from fo4sf import bsa
        import os_convert
        item = inv["armo"][fid]
        slots = inv["arma"][addon]["slots"] if addon is not None else item["slots"]
        row = {"skyrim": item["edid"], "slots": slots, "hair": helmetfit.hair_mode(slots), "sexes": {}}
        if addon is not None:
            row["addon"] = inv["arma"][addon]["edid"]
        elif not helmetfit.is_head_gear(item["slots"]):
            row["note"] = "not head-only gear (on the body slot or no head slot): converted all the same"
        models = {}
        for female in self.sexes:
            sex = "female" if female else "male"
            ctx, fb = self.heads[female]
            meshes = (addon_meshes(inv["arma"][addon], female) if addon is not None
                      else os_convert.worn_meshes(inv, [fid], self.race, female))
            if not meshes:
                row["sexes"][sex] = {"ok": False, "reason": f"no addon with a {sex} model"}
                continue
            path = meshes[0]["mesh"]
            alt = self.alts(meshes[0])
            raw = self.sky._read(bsa.norm(path))
            if raw is None:
                row["sexes"][sex] = {"ok": False, "reason": f"not in Skyrim's archives: {path}", "mesh": path}
                continue
            stem = item["edid"] + (f"_{inv['arma'][addon]['edid']}" if addon is not None else "")
            out_name = f"{self.out_dir}/{re.sub(r'[^a-z0-9_]+', '_', stem.lower())}_{'f' if female else 'm'}"
            try:
                r = build_one(raw, self.conv, self.sf_world, ctx, fb, self.staging, out_name, self.gap,
                              self.face_gap, alt)
            except Exception as e:                           # noqa: BLE001 (one bad item must not stop the rest)
                r = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
            r["mesh"] = path
            row["sexes"][sex] = r
            if r.get("ok"):
                models[female] = r["model"]
        return row, models

    def alts(self, mesh: dict) -> list:
        """A worn mesh's texture swaps (os_convert.worn_meshes' "alt") as gear_fit.mesh_alts gives them, the texture
        sets read once per run."""
        import gear_fit
        want = {e[1] for e in (mesh.get("alt") or ())} - set(self._texture_sets)
        if want:
            self._texture_sets.update(gear_fit.texture_sets(self.source, want))
        return gear_fit.mesh_alts([mesh], self._texture_sets)[0]

    def records(self, edid: str, name: str, models: dict, sky_slots, first_index: int = 0, arma_fid: int = None,
                armo_fid: int = None, arma_edid: str = None) -> tuple:
        """(ARMA, ARMO) of a converted head item (helmet_records); with arma_fid / armo_fid (item_convert's kept ids)
        the records take those FormIDs, the ARMO naming the ARMA by its new one; arma_edid: the ARMA's EditorID."""
        aa, ao = helmet_records(self.armo_t, self.arma_t, first_index, edid, name, models.get(False, ""),
                                models.get(True, ""), sky_slots)
        return reid(aa, ao, arma_fid, armo_fid, arma_edid)


def addon_meshes(m: dict, female: bool) -> list:
    """os_convert.worn_meshes' row for one given ARMA (its sex's model, else the other's; the _1 weight file)."""
    path = (m["female"] if female and m["female"] else m["male"]) or m["female"]
    if not path:
        return []
    if path.lower().endswith("_0.nif"):
        path = path[:-6] + "_1.nif"
    row = {"armor": "", "addon": m["edid"], "slots": m["slots"], "mesh": "meshes\\" + path}
    own = bool(female and m["female"]) or not m["male"]
    alt = m.get("female_alt" if own else "male_alt")
    if alt:                                   # the addon's texture swaps for that model (as os_convert.worn_meshes)
        row["alt"] = [list(e) for e in alt]
    return [row]


def reid(aa, ao, arma_fid: int = None, armo_fid: int = None, arma_edid: str = None) -> tuple:
    """(ARMA, ARMO) with new FormIDs (each kept when None) and the ARMA's EditorID; the ARMO's MODL follows."""
    if arma_fid is not None and arma_fid != aa[3]:
        ao = (ao[0], ao[1], [(s_, struct.pack("<I", arma_fid) + bytes(d)[4:]
                              if s_ == b"MODL" and len(d) >= 4 and struct.unpack_from("<I", bytes(d))[0] == aa[3]
                              else d) for s_, d in ao[2]], ao[3])
        aa = (aa[0], aa[1], aa[2], arma_fid)
    if armo_fid is not None:
        ao = (ao[0], ao[1], ao[2], armo_fid)
    if arma_edid:
        aa = (aa[0], aa[1], sfplugin.edit(list(aa[2]), {b"EDID": sfplugin.zs(arma_edid)}), aa[3])
    return aa, ao


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skyrim-data", required=True, help="Skyrim SE's Data folder")
    ap.add_argument("--starfield", help="the Starfield folder (not needed with --list)")
    ap.add_argument("--texconv")
    ap.add_argument("--out", help="the mod folder to create (outside the repository)")
    ap.add_argument("--armor", action="append", default=[], help="a Skyrim head item's EditorID (repeatable)")
    ap.add_argument("--list", action="store_true", help="print Skyrim.esm's playable head items and stop")
    ap.add_argument("--race", default="NordRace", help="the Skyrim race whose addon is used (default NordRace)")
    ap.add_argument("--sex", choices=("both", "male", "female"), default="both")
    ap.add_argument("--gap", type=float, default=1000 * helmetfit.GAP,
                    help="mm the helmet is kept off Starfield's head where it would sink in (default %(default)s)")
    ap.add_argument("--face-gap", type=float, default=1000 * helmetfit.FACE_ROOM,
                    help="mm face plates (visors, masks) are kept off the face, hairline down: room for the wearer's face "
                         "sliders, which the default head the fit uses does not have (default %(default)s)")
    ap.add_argument("--uniform-fit", action="store_true",
                    help="one scale for the head fit instead of one per axis (as hair_pack --uniform-fit)")
    ap.add_argument("--cloth-template", help="as hair_pack: a vanilla hair whose skeleton is used (default: found)")
    ap.add_argument("--content-resources", help="default: <Starfield>/Tools/ContentResources.zip")
    ap.add_argument("--archive2")
    a = ap.parse_args(argv)
    esm_sky = os.path.join(a.skyrim_data, "Skyrim.esm")
    if not os.path.isfile(esm_sky):
        sys.exit(f"Skyrim.esm not found: {esm_sky}")
    inv = skyrimarmor.read_armor(esm_sky)
    if a.list:
        for edid, slots, full in head_items(inv):
            print(f"{edid:<40} slots {slots}  hair {helmetfit.hair_mode(slots):<5}  {full or ''}")
        return 0
    for need, what in ((a.starfield, "--starfield"), (a.texconv, "--texconv"), (a.out, "--out"),
                       (a.armor, "--armor (or --list)")):
        if not need:
            sys.exit(f"{what} is needed")
    out = os.path.abspath(a.out)
    if out.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    import hair_pack
    import npc_records
    from fo4sf import bsa
    os.makedirs(out, exist_ok=True)
    staging = os.path.join(out, "_staging")
    shutil.rmtree(staging, ignore_errors=True)
    by = {x["edid"].lower(): fid for fid, x in inv["armo"].items() if x.get("edid")}
    missing = [e for e in a.armor if e.lower() not in by]
    if missing:
        sys.exit(f"no ARMO with this EditorID in Skyrim.esm: {', '.join(missing)} (--list shows the head items)")
    report = {"plugin": PLUGIN, "race": a.race, "items": [], "heads": {}}
    sky = bsa.SkyrimArchives(a.skyrim_data)
    strings = npc_records.skyrim_names(sky)
    sexes = [s for s in (False, True) if a.sex == "both" or (a.sex == "female") == s]
    hg = HeadGear(a.skyrim_data, a.starfield, a.texconv, staging, report, sexes, a.race, a.gap / 1000.0,
                  getattr(a, "face_gap", 1000 * helmetfit.FACE_ROOM) / 1000.0, a.uniform_fit, a.cloth_template,
                  a.content_resources, sky)
    esm = os.path.join(a.starfield, "Data", "Starfield.esm")
    recs = []
    for edid in a.armor:
        fid = by[edid.lower()]
        item = inv["armo"][fid]
        full = item.get("full") or strings.get(item.get("full_id") if item.get("full_id") is not None else -1) \
            or item["edid"]
        row, models = hg.convert(inv, fid)
        row = {"skyrim": row.pop("skyrim"), "name": full, **row}
        if models:
            aa, ao = hg.records(EDID_PREFIX + re.sub(r"[^A-Za-z0-9]+", "_", item["edid"]), f"{full} (Skyrim)",
                                models, item["slots"], first_index=len(recs))
            recs += [aa, ao]
            row.update(ok=True, editor_id=sfplugin.edid(ao[2]), form_id_in_plugin=f"{ao[3] & 0xFFFFFF:06X}",
                       bits=f"0x{helmetfit.head_bits(item['slots']):X}")
        else:
            row["ok"] = False
        report["items"].append(row)
    conv = hg.conv
    if not recs:
        sys.exit("no helmet converted: " + json.dumps(report["items"], indent=1, default=str))
    info = sfplugin.header_info(esm)
    with open(os.path.join(out, PLUGIN), "wb") as fh:
        fh.write(sfplugin.build(recs, info, author="Skyrim2Starfield helmets"))
    report["packing"] = hair_pack.pack(staging, out, a.starfield, a.archive2, MAIN_BA2, TEX_BA2)
    report["converter"] = {"stats": conv.stats, "material_errors": {str(k): v for k, v in
                                                                    conv.material_errors.items()}}
    with open(os.path.join(out, "helmet_pack.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, default=str)
    lines = ["S2S Helmets: Skyrim head gear as Starfield head apparel (test pack).", "",
             "Enable S2SHelmets.esm in MO2. In game, open the console (~) and run:",
             '  help "(Skyrim)" 4          - lists them with their FormIDs', "  player.additem <FormID> 1",
             "then equip it like a hat.", "", "Item                                     FormID ending  hair    fit"]
    for r in report["items"]:
        if not r.get("ok"):
            why = "; ".join(f"{s}: {x.get('reason')}" for s, x in r["sexes"].items()) or "no model"
            lines.append(f"  {r['skyrim']}: not converted ({why})")
            continue
        fits = []
        for s, x in r["sexes"].items():
            f = x.get("fit")
            if isinstance(f, dict):
                eye = (f" (eyes {f['eyes_before'].get('p1_mm', '-')} -> {f['eyes_after'].get('p1_mm', '-')} mm)"
                       if f.get("eyes_after", {}).get("judged") else "")
                fc = f.get("faces") or {}
                r0 = (fc.get("rounds") or [{}])[0]
                where = ", ".join(f"{k} {v}" for k, v in sorted((r0.get("where") or {}).items(), key=lambda kv: -kv[1]))
                thr = (f", skin through {fc['before']} -> {fc['after']}" + (f" [{where}]" if where else "")
                       + (f" (plate moved {fc['moved_most_mm']} mm)" if fc.get("moved_vertices") else "")
                       + (f", lining under skin {r0['lining_under_skin']}" if r0.get("lining_under_skin") else "")
                       if fc else "")
                fits.append(f"{s[0]}: {f['before'].get('inside', 0)} inside -> {f['after'].get('inside', 0)}{thr}{eye}")
            elif not x.get("ok"):
                fits.append(f"{s[0]}: not converted ({x.get('reason')})")
        lines.append(f"  {r['skyrim']:<38} ..{r['form_id_in_plugin'][-3:]}          {r['hair']:<6}  "
                     + "; ".join(fits))
        for s, x in r["sexes"].items():
            if x.get("left_out_no_texture"):
                lines.append(f"      {s}: left out (no texture): {', '.join(x['left_out_no_texture'])}")
    lines += ["", f"Records copied from the vanilla head apparel {report['apparel_template']['armo']} "
                  f"(addon bits {report['apparel_template']['arma_bits']}).",
              "hair: hide = the hair is hidden (helmets, hoods, masks), keep = shown (circlets)."]
    with open(os.path.join(out, "README.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    shutil.rmtree(staging, ignore_errors=True)
    print("\n".join(lines))
    print(f"\nreport: {os.path.join(out, 'helmet_pack.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
