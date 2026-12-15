"""One Skyrim interior cell (an inn, a house, a cave, a barrow) as a Starfield interior cell, through the same model
converter as the exterior objects and the upstream plugin writer (dotnet/PluginSpike). Outputs stay outside the repo.

    list    interior cells with reference / light / door / actor counts and whether Skyrim has a coc marker in them
    export  one cell -> <work>/export.json, convert_input.json (models), cell.json (what PluginSpike places), interior.json
    batch   many cells into one work folder (one conversion, one plugin): --cells A,B --find REGEX --connected-from CELL
            --depth N; load doors between cells of the batch are linked -> exports/, cells/<cell>.json, cells.txt,
            convert_input.json (every model once), batch.json
    check   after the conversion: which placed models converted, which failed, the PluginSpike command to run

Windows, from the repo:
    python -I scripts\\interior\\make_skyrim_interior.py list --skyrim "<Skyrim SE>\\Data\\Skyrim.esm" --find inn
    python -I scripts\\interior\\make_skyrim_interior.py export --skyrim "<Skyrim SE>\\Data\\Skyrim.esm" ^
        --cell SleepingGiantInn --work C:\\Modding\\work\\int_sleepinggiant
    python -I scripts\\terrain\\make_skyrim_objects.py convert --work C:\\Modding\\work\\int_sleepinggiant ^
        --skyrim-data "<Skyrim SE>\\Data" --content-resources "<Starfield>\\Tools\\ContentResources.zip" ^
        --texconv "<xEdit>\\Edit Scripts\\texconv.exe" --starfield-data "<Starfield>\\Data" --resume
    python -I scripts\\interior\\make_skyrim_interior.py check --work C:\\Modding\\work\\int_sleepinggiant
then the PluginSpike command `check` prints (cell "FO4Port_<cell>" in FO4Port.esm: the writer's existing name).
A whole town's interiors, linked to each other (doors to the outside stay scenery until the exterior is linked):
    python -I scripts\\interior\\make_skyrim_interior.py batch --skyrim "<Skyrim SE>\\Data\\Skyrim.esm" ^
        --find "^Riverwood" --work C:\\Modding\\work\\int_riverwood
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))

from fo4sf import exterior, fo4land, lightmodel, lightoverlay, skyriminterior, skyrimrefs  # noqa: E402


FURNITURE_TYPES = ("Furniture", "IdleMarker")


def exterior_furniture(esm, around, radius, world="Tamriel"):
    """(2026-11-13, owner: Riverwood's outdoor seats unusable, its forge missing) Skyrim's furniture and idle markers
    placed outdoors around `around` (an exterior cell EditorID or "X,Y", `radius` cells each side): {"around", "cells",
    "refs": [export entries: formkey, type, base_formkey, base_editor_id, model, pos, rot, scale]}. Initially disabled
    ones (quest states) are left out. Their models join the batch's conversion; make_furniture.py turns them into
    Starfield furniture and PluginSpike puts them in the exterior (the exterior's static copies disabled)."""
    sys.path.insert(0, os.path.join(REPO, "scripts", "terrain"))
    from make_skyrim_objects import around_cells
    rect = around_cells(esm, around, radius)
    exp = skyrimrefs.export_world(esm, world, rect)
    refs = [r for r in exp["refs"] if r.get("type") in FURNITURE_TYPES and not r.get("disabled")]
    return {"around": around, "cells": list(rect), "world": world, "refs": refs}


ITEM_TYPES = ("Ingestible", "Ingredient", "MiscItem")       # make_items.py's (food, drink, potions, ingredients, clutter)


def vendor_stock_models(esm, vendors_json, by_model, extra_refs=()):
    """Vendors' stock (2026-12-04, vendor_stock.py): each vendor's merchant chest walked to its items; the models of
    the items converted (STOCK_TYPES, not Skyrim's gold: Starfield's credits) join by_model. Returns the stock.
    extra_refs (2026-12-06, containers.py): more container references walked the same way (one per container base), so
    the chests, barrels and wardrobes the player opens hold Skyrim's contents; vendors_json may be "" then."""
    sys.path.insert(0, HERE)
    import vendor_stock
    from fo4sf import packages
    chests = []
    if vendors_json:
        with open(vendors_json, encoding="utf-8") as fh:
            chests = vendor_stock.vendor_chests(json.load(fh)["vendors"])
    chests += [r for r in extra_refs if r not in chests]
    ix = packages.Index(esm)
    try:
        stock = vendor_stock.collect(ix, chests)
    finally:
        ix.close()
    added = 0
    for k, leaf in sorted(stock["leaves"].items()):
        if leaf["stock"] and not re.match(r"gold0", leaf["edid"], re.I):
            key = exterior.source_key(leaf["model"])
            if key not in by_model:
                by_model[key] = {"model": leaf["model"], "type": vendor_stock.STOCK_TYPES[leaf["type"]], "formkey": k}
                added += 1
    who = "vendors' and containers'" if extra_refs else "vendors'"
    print(f"{who} stock: {vendor_stock.summary(stock)}; {added} more models to convert")
    return stock


def container_records(esm, ref_keys, ext=None):
    """containers.py's bases / refs for the batch's container references (and the outdoor ones, `ext`: an
    exterior_furniture-style {"around", "cells", "world", "refs"} kept as "exterior"), names from Skyrim's strings."""
    sys.path.insert(0, HERE)
    sys.path.insert(0, os.path.join(REPO, "scripts", "npc"))
    import containers
    from fo4sf import bsa, packages
    try:
        import npc_records
        names = npc_records.skyrim_names(bsa.SkyrimArchives(os.path.dirname(os.path.abspath(esm))))
    except Exception as e:                                # noqa: BLE001 - names are cosmetic: EditorIDs stand in
        print(f"containers: Skyrim's names not read ({e}); EditorIDs used")
        names = {}
    ix = packages.Index(esm)
    try:
        cont = containers.collect(ix, list(ref_keys) + [r["formkey"] for r in (ext or {}).get("refs", [])], names)
    finally:
        ix.close()
    if ext is not None:
        cont["exterior"] = ext
    print(f"containers: {containers.summary(cont)}")
    return cont


def exterior_containers(esm, around, radius, world="Tamriel"):
    """(2026-12-06) Skyrim's containers placed outdoors around `around` (as exterior_furniture): barrels, crates and
    sacks by the houses and in the market. Initially disabled ones are left out. PluginSpike puts them in the exterior
    as containers, the exterior's static copies hidden (as the outdoor items)."""
    sys.path.insert(0, os.path.join(REPO, "scripts", "terrain"))
    from make_skyrim_objects import around_cells
    rect = around_cells(esm, around, radius)
    exp = skyrimrefs.export_world(esm, world, rect)
    refs = [r for r in exp["refs"] if r.get("type") == "Container" and r.get("model") and not r.get("disabled")]
    return {"around": around, "cells": list(rect), "world": world, "refs": refs}


def exterior_items(esm, around, radius, world="Tamriel"):
    """(2026-11-21, owner: "lets add items to riverwood exterior too") Skyrim's food, drink, potions, ingredients and
    clutter placed outdoors around `around` (as exterior_furniture): {"around", "cells", "world", "refs"}. Initially
    disabled ones (quest states) are left out. Their models join the batch's conversion; make_items.py turns them into
    Starfield items (cell "exterior") and PluginSpike puts them in the exterior, the exterior's static copies hidden."""
    sys.path.insert(0, os.path.join(REPO, "scripts", "terrain"))
    from make_skyrim_objects import around_cells
    rect = around_cells(esm, around, radius)
    exp = skyrimrefs.export_world(esm, world, rect)
    refs = [r for r in exp["refs"] if r.get("type") in ITEM_TYPES and r.get("model") and not r.get("disabled")]
    return {"around": around, "cells": list(rect), "world": world, "refs": refs}


def save(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def outside_repo(path):
    p = os.path.abspath(path)
    if p.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--work must be outside the repository (it receives converted game data)")
    return p


def cmd_list(a):
    cells = skyriminterior.list_interiors(a.skyrim)
    if a.find:
        rx = re.compile(a.find, re.I)
        cells = [c for c in cells if rx.search(c["edid"])]
    print(f"{'EditorID':40} {'refs':>6} {'lights':>6} {'doors':>5} {'actors':>6}  coc")
    for c in cells[:a.max]:
        print(f"{c['edid'][:40]:40} {c['refs']:>6} {c['lights']:>6} {c['doors']:>5} {c['actors']:>6}  "
              f"{'yes' if c['coc'] else '-'}")
    print(f"{len(cells)} interior cells" + (f" matching {a.find!r}" if a.find else ""))
    return 0


# Owner's Sleeping Giant Inn tests (2026-10-15): PluginSpike's defaults (underground template 06BCF8, LUT image space
# 122393) left the inn dark and green-grey. What looked like Skyrim: the ship interior template 006658, the Skyrim cell's
# own ambient (CELL_AMBIENT skyrim), translated lights at 4x the template lumens, and no colour grading (LGT_NoLut
# 1C6C37; _RENAME_Test_NaturalColorInterior_IS 0606C1 looked about the same, LGT_LUT_Int_Gen_v04_curve 03D206 was dark).
# Owner 2026-11-16 (Faendal's house): "the light is kind of white and strong at the lighting locations as opposed to a
# warm fire lit room". Measured (SfInspect, the owner's data): Faendal's five Skyrim lights are 512-unit (7.3 m)
# flickering lights, four fill lights 198,162,100 (3623 K by its colour) and one fire light 173,103,52 (2321 K); ours were
# copies of the neutral ship omni 03D38C (2000 lm) at 4x = 8000 lm each. Starfield's own interior fire lights
# (LGT_Fire_Candle_Interior 3197A4: 3000 lm, 2.5 m; LGT_Fire_Cauldron 3197A6: 4000 lm, 8 m) are 1900 K, falloff exponent
# 2, with a flicker effect sequence. Now: the base is LGT_Fire_Cauldron (Starfield's fire light at Skyrim's 7 - 8 m
# radius), x1.5 = 6000 lm, and the colour's temperature 95 mired warmer (PluginSpike LIGHT_TEMPERATURE warm: Skyrim's
# fire light lands on 1900 K, its fill lights on ~2700 K)
# Owner on that build (10:45, the inn): "very flickery and incredibly dark". The base's falloff exponent 2 (Skyrim's
# lights: 1) and Skyrim's flicker written over the base's (0.33 s, movement in Skyrim units taken as metres). Now
# LIGHT_FALLOFF skyrim (Skyrim's exponent), LIGHT_FLICKER template (Starfield's fire flicker), LIGHT_POWER 2 (8000 lm,
# what the lights had before, now warm and with the softer falloff)
INTERIOR_LIGHTING = {"LIGHTING_TEMPLATE": "006658", "LIGHT_MERGE_M": "1", "IMAGE_SPACE": "1C6C37",
                     "CELL_AMBIENT": "skyrim", "LIGHT_POWER": "2", "OMNI_LIGHT": "3197A6",
                     "LIGHT_TEMPERATURE": "warm", "LIGHT_MIRED_SHIFT": "165", "LIGHT_FLICKER": "subtle",
                     "LIGHT_FLICKER_INTENSITY": "0.15", "LIGHT_FLICKER_PERIOD": "0.5", "LIGHT_FALLOFF": "skyrim",
                     "LIGHT_RADIUS_EXPONENT": "1", "LIGHT_COLOUR_GEL_MIRED": "30",
                     "LIGHT_DISTANCE_ATTENUATION": "off"}
# 2026-11-29 (owner, Warmaiden's: the window light "not the right color and has more of an obvious circular shape ...
# so white and obviously doesnt fit a warm firelight room"; same-spot Skyrim pair): walls lit by the window light
# red / blue 1.05 in ours vs 1.80 in Skyrim, hearth-lit walls 1.85 vs 2.26 (linearised screenshots); 95 -> 165 mired
# puts both within about 0.1 (Starfield shows ~3600 K as white: the 2026-11-16 note). LIGHT_RADIUS_EXPONENT 2:
# Starfield's RadiusFalloutExponent (4 on every vanilla light, its window (1 - (d/R)^4) has a hard rim) to Skyrim's own
# window shape (1 - (d/r)^2); supported hypothesis that the field is that exponent, its effect not measured yet.
# Owner's next view: the window light "still looks white and fluorescent": the temperature has no visible effect (red /
# blue 1.07 -> 1.09 at 4194 -> 3242 K, verified), so LIGHT_MIRED_SHIFT does nothing; LIGHT_COLOUR_GEL_MIRED 30 warms the
# colour itself (PluginSpike.ColourGel: x (1, 0.849, 0.751), red / blue x1.33: window wall 1.09 -> about 1.45, Skyrim's
# ratio to the hearth walls)
# 10:53 on that: "the flickering is still too much ... going from dark to light ... as opposed to a subtle flicker. It's
# also slightly still too dark": LIGHT_FLICKER subtle (the base's flicker sequence removed, a plain 15 % flicker every
# 0.5 s), LIGHT_POWER 2.5 (10000 lm). 11:05 (Faendal's house, subtle flicker accepted): "let's tone it back down, the
# light seems very bright right at the source" -> LIGHT_POWER 2 (8000 lm)
# earlier defaults: a stored value equal to one of these was written by an older export, not by hand, and is updated
# 2026-12-01 (owner: "Yes, Dragonsreach first"; docs/interior/lighting-model.md "Audit: how Starfield lights its own
# warm interiors"): these rooms are lit by a Starfield rig (fo4sf.lightmodel.starfield_rig: kit spotlights solved to
# Skyrim's light on the floors and walls) in place of the converted Skyrim lights, with no ambient of ours (the black
# cube and the template's ambient, as every vanilla room audited)
# 2026-12-01 (owner on rig v2: "very blown out, bright, light spots are spotty"): no room uses the rig now; the light
# lab measured it 1 - 3 stops spottier than Skyrim at every gain (lighting-model.md "Light lab")
STARFIELD_RIG_CELLS = set()
RIG_LIGHTING = {"LIGHT_RIG": "starfield", "ENV_AMBIENT": "0", "CELL_AMBIENT": "template"}
# 2026-12-01 (owner: "Try Dragonsreach"): the light lab's best (round 5, the Drunken Huntsman: the ground floor within
# 0.2 stop of Skyrim with Skyrim's shape): the converted lights kept, Starfield's default radius window (exponent 4),
# plus the rig's fill omnis (lightmodel.starfield_rig fill=True) at gain 0.7, and the ambient cube at 15
# 2026-12-01 (owner: "Yes do that now", the windows' daylight and the fire pit's glow): the light lab on Dragonsreach
# itself (S2SLightLab.esm, same spots as Skyrim): fill gain 1.0, the window lights x3 and 40 mired cooler, the hearth x4
# (lightmodel.light_role) - every spot within 0.5 stop of Skyrim (0.7: -0.95 .. +0.23); lighting-model.md "Dragonsreach lab"
# 2026-12-02 (owner: "Yes, switch it"): the converted lights now really drop the inverse square (LIGH flag 64; 128 never
# did, lighting-model.md "Flag 64 drops the inverse square"), so the boosts that made up for their steep tail overshoot
# (the lab, fill 0.7 / exponent 4 / day 3 / hearth 4 with flag 64: +1.5 .. +3.3 stops on Skyrim). The lab's best with
# flag 64: fill 0.7, Skyrim's window (exponent 1), daylight and hearth x1, the fill solve's tone exponent 1.39 (the twin):
# -0.04 .. +0.60 stops on Skyrim at the four spots (lighting-model.md "Dragonsreach with flag 64")
# 2026-12-03 (owner: "Yes" to tuning the window lights in small rooms): the Bannered Mare gets the same fill, solved
# without Skyrim's window lights (lightmodel.starfield_rig fill_without_daylight), which stay converted beside it. The
# light lab against vanilla Skyrim at its four spots: the converted lights alone (in game until now) +0.69 / -1.60 /
# +0.39 / -0.21 stops, mean 0.72; this fill +1.07 / -0.15 / +0.40 / +0.30, mean 0.48 (the fill with the window lights:
# +1.34 / -0.16 / +0.96 / +0.32). The same against Skyrim with Lux: mean 0.97 -> 0.68 (lighting-model.md "Window lights
# out of the fill"). Dragonsreach keeps its fill as it was (not measured without its window lights yet).
# 2026-12-03 (owner: "eventually all of this needs to live in a converter that auto converts skyrims interiors and
# lighting, not per cell ... not handcrafted per cell"; "Yes, make it automatic"): the fill is the converter's default for
# every interior, no list of rooms. The two rooms the lab tuned (Dragonsreach, the Bannered Mare) had come out with the
# same numbers; each room's fill is solved from its own Skyrim lights, windows and ambient (lightmodel.starfield_rig),
# so nothing here is per room. The window fix (fill_without_daylight) is on for all, Dragonsreach included (its lab
# value was measured without it; to be re-measured). --no-fill: the converted lights only, as before 2026-12-01.
# 2026-12-03 (owner: "Investigate warmth", then "Yes test it"): a low shadow light (a hearth) stays a point light
# (PluginSpike SHADOW_LIGHTS hang; as a spot it was aimed at the ceiling and the fire's orange missed the floor), and the
# fill is solved without it as well as without the window lights (fill_without_daylight "low"), since it brings its own
# light. Light lab against vanilla Skyrim, mean stops off at the four spots / room-spot warmth: the Bannered Mare 0.48 /
# 2.13 -> 0.48 / 2.87 (Skyrim 3.98), Warmaiden's 0.34 -> 0.33 (warmth unchanged), Dragonsreach unchanged (no low shadow
# lights). Filling only Skyrim's ambient share ("omni") left Warmaiden's 1 - 2 stops dark (lighting-model.md "Warmth").
FILL = {"gain": 0.7, "ambient": 15.0, "tone": 1.39, "fill_without_daylight": "low",
        "lighting": {"DAYLIGHT_POWER": "1", "DAYLIGHT_COOL_MIRED": "40", "HEARTH_POWER": "1", "SHADOW_LIGHTS": "hang"}}
# a room the rule gets wrong goes here only with the reason, and the rule is fixed so it can come out again
FILL_OFF_CELLS = {}


def fill_for(cell: str, a=None):
    """The fill setting for this room (FILL), or None: --no-fill, or the room is in FILL_OFF_CELLS."""
    if getattr(a, "no_fill", False) or cell in FILL_OFF_CELLS:
        return None
    return FILL


FILL_LIGHTING = {"LIGHT_RIG": "add", "LIGHT_RADIUS_EXPONENT": "1"}
PREVIOUS_LIGHTING = {"LIGHT_POWER": {"4", "1.5", "2.5"}, "LIGHT_FLICKER": {"template"}, "LIGHT_MIRED_SHIFT": {"95"},
                     "LIGHT_RADIUS_EXPONENT": {"2"}}


def write_lighting(work, cell, a, fill="default"):
    """<work>/convert/lighting.json (read by PluginSpike from its output folder): defaults for this cell, under
    values already in the file (hand edits survive a re-export), under --lighting-template / --light-merge-m. `fill`:
    the room's fill setting (fill_for; "default": fill_for(cell, a)), None for no fill (its settings are taken out)."""
    if fill == "default":
        fill = fill_for(cell, a)
    path = os.path.join(work, "convert", "lighting.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cfg = load(path) if os.path.exists(path) else {}
    kept = {k: v for k, v in cfg.get(cell, {}).items() if v not in PREVIOUS_LIGHTING.get(k, ())}
    entry = {**INTERIOR_LIGHTING, **kept}                     # a hand-edited value for this cell is kept
    if a.lighting_template:
        entry["LIGHTING_TEMPLATE"] = a.lighting_template
    if a.light_merge_m is not None:
        entry["LIGHT_MERGE_M"] = str(a.light_merge_m)
    if cell in STARFIELD_RIG_CELLS:
        entry.update(RIG_LIGHTING)
    else:                                      # a room taken off the rig loses its rig settings (kept above)
        for k in RIG_LIGHTING:
            if entry.get(k) == RIG_LIGHTING[k]:
                entry.pop(k)
    if fill:
        entry.update(FILL_LIGHTING)
        entry.update(fill.get("lighting", {}))                     # the window daylight and the hearth
    else:                                      # a room without the fill loses its fill settings (kept above)
        for k, v in list(FILL_LIGHTING.items()) + list(FILL["lighting"].items()):
            if entry.get(k) == v and INTERIOR_LIGHTING.get(k) != v:
                entry.pop(k)
    cfg[cell] = entry
    save(path, cfg)
    return entry


ADAPT_IMAGESPACE = "imagespace_skyrim_adapt.bin"
# 2026-11-21: DefaultImageSpace (000167), not LGT_NoLut: the only one of the owner's 15 whose exposure compensation curve
# has controls (2, +0.5); LGT_NoLut's has none and its DefaultValue did nothing (-3 and 0 the same). It is made to look
# like LGT_NoLut otherwise (ADAPT_LOOK: no tone-map override (ACES), ColorLUT, bloom 4 / 4, grey tint)
ADAPT_TEMPLATE = 0x000167
ADAPT_LOOK = {"Settings.OverrideToneMapping": False, "Settings.Cinematic.ColorGradingTexture": "Effects\\LUTs\\ColorLUT.dds",
              "Settings.Bloom.BloomThresholdOffset.Value": 4.0, "Settings.Bloom.BloomRangeScale.Value": 4.0,
              "Settings.Cinematic.TintColorValue.Value.x": 0.50196, "Settings.Cinematic.TintColorValue.Value.y": 0.50196,
              "Settings.Cinematic.TintColorValue.Value.z": 0.50196}


def load_overlay(a):
    """The lighting mod overlay (--lighting-overlay, fo4sf.lightoverlay), or None: vanilla Skyrim's lighting."""
    path = getattr(a, "lighting_overlay", "") or ""
    if not path:
        return None
    ov = lightoverlay.load(path)
    print(f"lighting overlay {path}: {' + '.join(ov.get('plugins', []))}, {len(ov.get('cells', {}))} interior cells")
    return ov


def overlaid(exports, ov, base_lights):
    """The exports with the overlay laid over each cell it touches (fo4sf.lightoverlay.apply), with a line per cell."""
    if not ov:
        return exports
    out = []
    for e in exports:
        n = lightoverlay.apply(e, lightoverlay.cell(ov, e["cell"]), ov.get("plugins", []), base_lights)
        lo = n.get("lighting_overlay")
        if lo:
            print(f"  {e['cell']}: {lo['template']} / {lo['image_space']}: {len(lo['removed'])} vanilla lights removed, "
                  f"{len(lo['changed'])} changed, {lo['added']} added ({lo['added_spots']} shadow spots, "
                  f"{lo['added_initially_disabled']} initially disabled), {lo['other_refs_not_converted']} other "
                  f"references of the mod not converted, {lo['unresolved']} unresolved")
        else:
            print(f"  {e['cell']}: not in the overlay (vanilla lighting)")
        out.append(n)
    return out


def skyrim_grading(exports, image_spaces, by_formkey=None) -> dict:
    """Skyrim's final colour grade (IMGS CNAM saturation / brightness / contrast, TNAM tint amount + colour) of the image
    space most of the batch's cells use (2026-11-21, owner: "colors overall are different": Riverwood's FarmInteriorIS
    adds saturation 1.05, contrast 1.2, brightness 1.15 and a 5 % orange tint, which we did not carry). {} if none."""
    from collections import Counter
    used = Counter((e.get("lighting") or {}).get("image_space") for e in exports)
    used.pop(None, None)
    for fk, _n in used.most_common():
        # a lighting overlay's image spaces by formkey; Skyrim.esm's by FormID (another plugin's FormID is not Skyrim's)
        ims = (by_formkey or {}).get(fk) or (image_spaces.get(int(fk.split(":")[0], 16))
                                            if image_spaces and fk.endswith(":Skyrim.esm") else None)
        if ims:
            return dict(ims, formkey=fk)
    return {}


def grading_changes(grade) -> dict:
    """Starfield cinematic settings for a Skyrim grade. Saturation and contrast as Skyrim's (supported: same names,
    1 = neutral in both); the tint: TintColorValue xyz = Skyrim's tint colour, w = its amount (verified neutral w = 0 in
    every vanilla image space read, LGT_LUT_Int_StarbornTemple tints with w 0.26). Skyrim's brightness is not copied:
    Starfield's Brightness acts after the tone map (verified 2026-11-21) and the level comes from the metering."""
    if not grade:
        return {}
    out = {}
    cin = grade.get("cinematic") or {}
    if "saturation" in cin:
        out["Settings.Cinematic.Saturation.Value"] = float(cin["saturation"])
    if "contrast" in cin:
        out["Settings.Cinematic.Contrast.Value"] = float(cin["contrast"])
    tint = grade.get("tint")
    if tint and len(tint) == 4:
        amount, r, g, b = tint
        out.update({"Settings.Cinematic.TintColorValue.Value.x": float(r), "Settings.Cinematic.TintColorValue.Value.y": float(g),
                    "Settings.Cinematic.TintColorValue.Value.z": float(b), "Settings.Cinematic.TintColorValue.Value.w": float(amount)})
    return out


def write_adapt_imagespace(work, a, skyrim_grade=None):
    """--exposure auto: <work>/convert/imagespace_skyrim_adapt.bin = LGT_NoLut's settings (read from Starfield.esm) with
    Starfield's auto exposure between --exposure-min and --exposure-max (EV100), which PluginSpike copies into every
    cell's image space (docs/interior/lighting-model.md: Skyrim adapts per view). --exposure fixed removes the file
    (the per-room light scale instead). Returns the blob or None."""
    path = os.path.join(work, "convert", ADAPT_IMAGESPACE)
    if getattr(a, "exposure", "fixed") != "auto" or not getattr(a, "starfield_esm", None):
        if os.path.exists(path):
            os.remove(path)
        return None
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import sf_imagespace
    comp = float(getattr(a, "exposure_compensation", 0.0))
    blob = sf_imagespace.patch(sf_imagespace.read_imgs(a.starfield_esm, ADAPT_TEMPLATE), {
        **ADAPT_LOOK,
        "Settings.Exposure.CameraExposureMode": "EXPOSURE_MODE_AUTO",
        "Settings.Exposure.AutoExposure.EnableCompensationCurve": True,
        "Settings.Exposure.AutoExposure.ExposureMin.Value": float(a.exposure_min),
        "Settings.Exposure.AutoExposure.ExposureMax.Value": float(a.exposure_max),
        # the compensation curve: every control and the default the same value (a flat offset; supported hypothesis:
        # EV, positive = brighter as a camera's exposure compensation)
        "USER:BSFloatCurve.DefaultValue": comp, "LIST:BSFloatCurve::Control.Value": comp,
        # owner 2026-11-21: the curve does nothing either (-2 and +0.5 within 0.1 stop), the views adapt but 2.1 - 2.5
        # stops over Skyrim: the cinematic brightness (vanilla LGT_LUT_Int_StarbornTemple uses 0.8) scales the result
        "Settings.Cinematic.Brightness.Value": float(getattr(a, "exposure_brightness", 1.0)),
        # owner 17:26: the exposure snapped at every change of view (the template's 2 both ways); slower
        "Settings.Exposure.AutoExposure.AdaptSpeedUp.Value": float(getattr(a, "adapt_speed", 2.0)),
        "Settings.Exposure.AutoExposure.AdaptSpeedDown.Value": float(getattr(a, "adapt_speed", 2.0)),
        # owner 2026-11-21 16:14 ("devoid of color and contrast"): Brightness 0.25 is applied after the tone map - the
        # brightest pixels capped at 0.48 (Skyrim's reach 0.99), the most saturated parts duller. The level is set before
        # the tone map instead, by what the auto exposure meters: ignoring the darkest IgnoredDarks % (default 20) and the
        # brightest IgnoredBrights % (20) of the histogram. Metering the 85 - 95 % band of these scenes (log2 spread about
        # 1.4) reads about 2 stops brighter than the middle band, so it exposes about 2 stops darker (supported hypothesis)
        "Settings.Exposure.AutoExposure.LuminanceHistogram.IgnoredDarksPercentile.Value": float(getattr(a, "meter_darks", 20.0)),
        "Settings.Exposure.AutoExposure.LuminanceHistogram.IgnoredBrightsPercentile.Value": float(getattr(a, "meter_brights", 20.0)),
        **(grading_changes(skyrim_grade) if getattr(a, "skyrim_grading", False) else {})})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(blob)
    print(f"image space: auto exposure EV100 {a.exposure_min} .. {a.exposure_max}, compensation "
          f"{getattr(a, 'exposure_compensation', 0.0)}, brightness {getattr(a, 'exposure_brightness', 1.0)}, adapt speed {getattr(a, 'adapt_speed', 2.0)}, metering "
          f"{getattr(a, 'meter_darks', 20.0)} .. {100 - getattr(a, 'meter_brights', 20.0)} % -> {path}")
    if skyrim_grade and getattr(a, "skyrim_grading", False):
        print(f"  Skyrim's grade from {skyrim_grade.get('editor_id')} ({skyrim_grade.get('formkey')}): "
              f"{grading_changes(skyrim_grade)}")
    return blob


AMBIENT_CUBE_DIR = "textures/skyrim/interiorambient"


def write_ambient_cube(work, cell, scale=None):
    """The cell's environment cube from Skyrim's ambient (fo4sf.lightmodel.ambient_env) into the staging textures
    (<work>/convert/textures/..., packed by the install), and "env_map" (its game path) + "env_ambient" (the colour)
    into the cell JSON for PluginSpike. Nothing without Skyrim lighting data."""
    from fo4sf import lightmodel, textures
    if not cell.get("skyrim_lighting"):
        return None
    rgb = lightmodel.ambient_env(cell["skyrim_lighting"], cell.get("light_scale", 1.0),
                                 lightmodel.ENV_AMBIENT_SCALE if scale is None else scale)
    if cell.get("fill_ambient"):        # the room fills' even part (lightmodel.fill_split, skyriminterior.plugin_cell)
        fe = lightmodel.fill_env(cell["fill_ambient"], cell.get("light_scale", 1.0))
        cell["env_fill"] = list(fe)
        rgb = tuple(round(a + b, 5) for a, b in zip(rgb, fe))
    rel = f"{AMBIENT_CUBE_DIR}/{cell['cell']}.dds"
    path = os.path.join(work, "convert", *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    textures.write_dds_cube_rgba16f(path, [rgb] * 6)
    cell["env_map"] = "Data\\" + rel.replace("/", "\\")
    cell["env_ambient"] = list(rgb)
    return path


def cmd_export(a):
    work = outside_repo(a.work)
    os.makedirs(work, exist_ok=True)
    nav_defaults = load(a.navmesh_defaults) if a.navmesh_defaults else None
    ov = load_overlay(a)
    with fo4land.Plugin(a.skyrim) as p:
        src = skyriminterior.Source(p, navmesh_defaults=nav_defaults)
        exp = overlaid([src.export(a.cell)], ov, src.lights)[0]
    sub, skipped = exterior.select(exp, skyrimrefs.CONVERT_TYPES)
    by_model = {}
    for r in sub["refs"]:
        by_model.setdefault(exterior.source_key(r["model"]), {"model": r["model"], "type": r["type"],
                                                              "formkey": r["formkey"]})
    models = [by_model[k] for k in sorted(by_model)]
    cell = skyriminterior.plugin_cell(exp, sub["refs"])
    save(os.path.join(work, "export.json"), exp)
    save(os.path.join(work, "convert_input.json"), {"schema_version": 2, "cell": exp["cell"], "refs": models})
    save(os.path.join(work, "cell.json"), cell)
    lighting = write_lighting(work, exp["cell"], a, None)   # no surfaces here, so no fill
    rep = {"cell": exp["cell"], "cell_formkey": exp["cell_formkey"], "refs": len(exp["refs"]),
           "deferred": len(exp["deferred_refs"]), "to_convert": len(sub["refs"]), "models": len(models),
           "lights": sum(1 for r in cell["refs"] if r["type"] == "Light"), "skipped": len(skipped),
           "skip_reasons": exterior.reason_counts(skipped), "arrival": exp["arrival"],
           "load_doors": exp["load_doors"], "lighting": lighting}
    save(os.path.join(work, "interior.json"), rep)
    arr = exp["arrival"]
    print(f"{exp['cell']}: {rep['to_convert']} references to convert ({rep['models']} models), {rep['lights']} lights, "
          f"skipped {rep['skipped']} {rep['skip_reasons']}")
    print(f"arrival: {arr['source'] if arr else 'NONE (no coc marker, no door): add one by hand'}; "
          f"{len(rep['load_doors'])} load doors (not linked yet: doors are scenery)")
    print(f"lighting: {lighting} in {os.path.join(work, 'convert', 'lighting.json')}")
    for r in cell["refs"]:
        if r["type"] == "Light" and "light" in r:
            L = r["light"]
            ref = "" if L.get("ref_radius") is None else f" (base {L.get('base_radius', 0):g} + reference {L['ref_radius']:+g})"
            flick = " flicker" if L.get("flicker") else ""
            print(f"  light {r['base_editor_id'][:32]:32} radius {L['radius']:7.1f}{ref} colour {L['color']} "
                  f"fade {L['fade']:g}{flick}")
    print(f"next: make_skyrim_objects.py convert --work {work} ... (see this script's help)")
    return 0


def cmd_batch(a):
    work = outside_repo(a.work)
    os.makedirs(os.path.join(work, "exports"), exist_ok=True)
    os.makedirs(os.path.join(work, "cells"), exist_ok=True)
    nav_defaults = load(a.navmesh_defaults) if a.navmesh_defaults else None
    names = [n.strip() for n in (a.cells or "").split(",") if n.strip()]
    with fo4land.Plugin(a.skyrim) as p:
        src = skyriminterior.Source(p, navmesh_defaults=nav_defaults)
        try:
            picked = skyriminterior.pick_cells(src, names, a.find, a.connected_from or "", a.depth, a.limit,
                                               a.smallest_linked_pair, getattr(a, "from_world", "") or "")
            if a.smallest_linked_pair:
                pairs = src.linked_pairs()
                print("door test pair: " + (f"{pairs[0][0]} <-> {pairs[0][1]} ({pairs[0][2]} placed records)"
                                            if pairs else "none found"))
        except KeyError as e:
            sys.exit(str(e))
        if not picked:
            sys.exit("no interior cell matches (--cells / --find / --connected-from / --from-world)")
        ov = load_overlay(a)
        exports = overlaid([src.export(n) for n in picked], ov, src.lights)
        n_auto = skyriminterior.mark_auto_doors(exports, src.auto_door_bases(), src.plugin_name)
        if n_auto:
            print(f"walk-in load doors: {n_auto} (Starfield's walk-in door in their place)")
        ext_doors = (skyriminterior.exterior_doors(src, exports, getattr(a, "from_world", "") or "")
                     if a.exterior else [])
        skyrim_grade = skyrim_grading(exports, src.image_spaces(),
                                      lightoverlay.image_spaces(ov) if ov else None)
    doors = skyriminterior.link_load_doors(exports, exterior=a.exterior)
    batch_nav = {n["formkey"] for e in exports for n in e["navmeshes"]}
    adapt_blob = write_adapt_imagespace(work, a, skyrim_grade)
    by_model, rows, cell_files, container_refs, placed_refs = {}, [], [], [], set()
    archives, geo_cache = None, {}
    for e in exports:
        sub, skipped = exterior.select(e, skyrimrefs.CONVERT_TYPES)
        placed_refs |= {r["formkey"] for r in sub["refs"]}
        for r in sub["refs"]:
            by_model.setdefault(exterior.source_key(r["model"]), {"model": r["model"], "type": r["type"],
                                                                  "formkey": r["formkey"]})
        container_refs += [r for r in sub["refs"] if r.get("type") == "Container"]
        geometry = None
        if not getattr(a, "keep_light_positions", False):        # lights off their surfaces (lightmodel.clear_of_surfaces)
            if archives is None:
                from fo4sf import bsa
                archives = bsa.SkyrimArchives(os.path.dirname(os.path.abspath(a.skyrim)))
            geometry = skyriminterior.collision_geometry(e["refs"], archives, geo_cache)
        fill = fill_for(e["cell"], a) if geometry is not None else None   # the fill is solved on the room's surfaces
        cell = skyriminterior.plugin_cell(e, sub["refs"], batch_nav, geometry=geometry,
                                          light_rig=e["cell"] in STARFIELD_RIG_CELLS or bool(fill),
                                          rig_fill=bool(fill),
                                          rig_shadow_clear_m=(fill or {}).get("shadow_clear_m", 0.0),
                                          rig_tone_exp=(fill or {}).get("tone"),
                                          rig_fill_without_daylight=(fill or {}).get("fill_without_daylight", False),
                                          rig_light_scale=(fill["gain"] / lightmodel.RIG_GAIN if fill
                                                           else 1.0 if adapt_blob is not None else None))
        if cell.get("sf_rig"):
            rg = cell["sf_rig"]
            kinds = {k: sum(1 for x in rg["lights"] if x["kind"] == k) for k in ("down", "wash", "bounce", "glow", "fill")}
            print(f"  {e['cell']}: Starfield rig {len(rg['lights'])} lights {kinds}, {rg['targets']} points, fit {rg['fit']}")
        moved = [(r["base_editor_id"], r["light"]["moved_m"]) for r in cell["refs"] if (r.get("light") or {}).get("moved_m")]
        if moved:
            print(f"  {e['cell']}: {len(moved)} lights moved off their surfaces: "
                  + ", ".join(f"{n} {m:.2f} m" for n, m in moved[:6]) + (" ..." if len(moved) > 6 else ""))
        if adapt_blob is not None:          # Starfield adapts per view now: no per-room bake (skyrim_mean_light kept)
            cell["light_scale"] = 1.0
        write_ambient_cube(work, cell, fill["ambient"] if fill else a.ambient_scale)
        save(os.path.join(work, "exports", e["cell"] + ".json"), e)
        path = os.path.join(work, "cells", e["cell"] + ".json")
        save(path, cell)
        cell_files.append(path)
        write_lighting(work, e["cell"], a, fill)
        rows.append({"cell": e["cell"], "to_convert": len(sub["refs"]), "skipped": len(skipped),
                     "actors": sum(1 for d in e["deferred_refs"] if d["reason"].startswith("placed actor")),
                     "navmeshes": len(e["navmeshes"]), "unreadable_navmeshes": len(e["unreadable_navmeshes"]),
                     "linked_doors": sum(1 for r in cell["refs"] if "teleport" in r),
                     "arrival": (e["arrival"] or {}).get("source")})
    links = skyriminterior.activation_links(exports, placed_refs)
    save(os.path.join(work, "activation_links.json"), links)
    if links:
        ready = sum(1 for x in links if not x["missing"])
        print(f"activation links: {len(links)} (one object sets off another), {ready} with both ends built -> "
              "activation_links.json; not in the plugin yet: their objects are still statics")
    if a.exterior_furniture:
        ext_furn = exterior_furniture(a.skyrim, a.exterior_furniture, a.exterior_radius, a.exterior_world)
        for r in ext_furn["refs"]:
            if r["type"] == "Furniture" and r.get("model") and exterior.classify(r)[0] == "convert":
                by_model.setdefault(exterior.source_key(r["model"]), {"model": r["model"], "type": r["type"],
                                                                      "formkey": r["formkey"]})
        save(os.path.join(work, "exterior_furniture.json"), ext_furn)
        print(f"outdoor furniture around {a.exterior_furniture}: {len(ext_furn['refs'])} references "
              f"(cells x {ext_furn['cells'][0]}..{ext_furn['cells'][1]}, y {ext_furn['cells'][2]}..{ext_furn['cells'][3]})")
    if getattr(a, "exterior_items", ""):
        ext_items = exterior_items(a.skyrim, a.exterior_items, a.exterior_radius, a.exterior_world)
        item_types = tuple(exterior.CONVERT_TYPES) + ITEM_TYPES
        for r in ext_items["refs"]:
            if exterior.classify(r, item_types)[0] == "convert":
                by_model.setdefault(exterior.source_key(r["model"]), {"model": r["model"], "type": r["type"],
                                                                      "formkey": r["formkey"]})
        save(os.path.join(work, "exterior_items.json"), ext_items)
        print(f"outdoor items around {a.exterior_items}: {len(ext_items['refs'])} references")
    # containers (2026-12-06, owner: "still need to get containers acting as such"; containers.py): every container
    # the batch converts becomes a Starfield CONT the player opens (PluginSpike CONTAINERS=<work>\containers.json);
    # --no-containers leaves them statics. --exterior-containers adds the outdoor ones around the town.
    cont_refs = [] if getattr(a, "no_containers", False) else [r["formkey"] for r in container_refs]
    ext_cont = None
    if getattr(a, "exterior_containers", "") and not getattr(a, "no_containers", False):
        ext_cont = exterior_containers(a.skyrim, a.exterior_containers, a.exterior_radius, a.exterior_world)
        for r in ext_cont["refs"]:
            if exterior.classify(r)[0] == "convert":
                by_model.setdefault(exterior.source_key(r["model"]), {"model": r["model"], "type": r["type"],
                                                                      "formkey": r["formkey"]})
        print(f"outdoor containers around {a.exterior_containers}: {len(ext_cont['refs'])} references")
    cont = None
    if cont_refs or ext_cont:
        cont = container_records(a.skyrim, cont_refs, ext_cont)
        save(os.path.join(work, "containers.json"), cont)
    elif os.path.exists(os.path.join(work, "containers.json")):
        os.remove(os.path.join(work, "containers.json"))      # a stale file would turn statics into containers
    # their contents (--container-stock: with -Items, whose make_items.py makes the items) are walked with the
    # vendors' stock into one stock.json
    extra = []
    if cont is not None and getattr(a, "container_stock", False):
        sys.path.insert(0, HERE)
        import containers
        extra = containers.stock_refs(cont)
    if getattr(a, "stock_from", "") or extra:
        stock = vendor_stock_models(a.skyrim, getattr(a, "stock_from", ""), by_model, extra)
        save(os.path.join(work, "stock.json"), stock)
    models = [by_model[k] for k in sorted(by_model)]
    save(os.path.join(work, "convert_input.json"), {"schema_version": 2, "cell": "batch", "refs": models})
    with open(os.path.join(work, "cells.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(cell_files) + "\n")
    if a.exterior:
        save(os.path.join(work, "exterior_doors.json"), {"doors": ext_doors})
        print(f"exterior: {len(ext_doors)} worldspace load doors lead into the batch "
              f"({', '.join(d['src'] for d in ext_doors[:6])}); {doors['to_exterior']} batch doors lead out -> "
              f"{os.path.join(work, 'exterior_doors.json')}")
    rep = {"cells": rows, "models": len(models), "load_doors": doors,
           "lighting_overlay": getattr(a, "lighting_overlay", "") or None}
    save(os.path.join(work, "batch.json"), rep)
    for r in rows:
        print(f"  {r['cell'][:40]:40} {r['to_convert']:>5} refs  {r['navmeshes']} navmesh  "
              f"{r['linked_doors']} linked doors  {r['actors']} actors (not yet)")
    print(f"{len(rows)} cells, {len(models)} models to convert; load doors linked {doors['linked']}, "
          f"not linked {doors['unlinked'] or 0}")
    print(f"next: make_skyrim_objects.py convert --work {work} ..., then check --work {work}")
    return 0


def check_cell(work, cell, have, failed):
    placed = [r for r in cell["refs"] if r["model"] and r["type"] != "Light"]
    ok = [r for r in placed if exterior.source_key(r["model"]) in have]
    bad = [r for r in placed if exterior.source_key(r["model"]) not in have]
    reasons = {}
    for r in bad:
        why = failed.get(exterior.source_key(r["model"]), "not converted (run convert, or it was skipped)")
        key = re.sub(r"\d+", "#", why)[:80]
        reasons[key] = reasons.get(key, 0) + 1
    doors = [r for r in cell["refs"] if "teleport" in r]
    return {"cell": cell["cell"], "placed_refs": len(placed), "converted_refs": len(ok), "missing_refs": len(bad),
            "missing_reasons": reasons, "lights": sum(1 for r in cell["refs"] if r["type"] == "Light"),
            "coc_marker": any(r["base_editor_id"] == skyriminterior.COC_MARKER for r in cell["refs"]),
            "linked_doors": len(doors),
            "linked_doors_not_converted": sum(1 for r in doors if exterior.source_key(r["model"]) not in have)}


def cmd_check(a):
    work = outside_repo(a.work)
    batch = os.path.exists(os.path.join(work, "batch.json"))
    cell_args = ("@" + os.path.join(work, "cells.txt")) if batch else os.path.join(work, "cell.json")
    cells = ([load(os.path.join(work, "cells", r["cell"] + ".json")) for r in load(os.path.join(work, "batch.json"))["cells"]]
             if batch else [load(os.path.join(work, "cell.json"))])
    man_path = os.path.join(work, "convert", "manifest.json")
    if not os.path.exists(man_path):
        sys.exit(f"{man_path} missing: run make_skyrim_objects.py convert --work {work} first")
    man = load(man_path)
    have = {i["source"].lower() for i in man["items"]}
    failed = {f["nif"].lower(): f["reason"] for f in man["failures"]}
    reps = [check_cell(work, c, have, failed) for c in cells]
    files_missing = [i["model"] for i in man["items"]
                     if not os.path.exists(os.path.join(work, "convert", "meshes", *i["model"].split("\\")))]
    if batch:
        rep = {"cells": reps, "manifest_models_without_nif": files_missing[:10]}
        for r in reps:
            print(f"  {r['cell'][:40]:40} {r['converted_refs']:>5}/{r['placed_refs']:<5} converted  "
                  f"coc {'yes' if r['coc_marker'] else 'NO'}  doors {r['linked_doors']}"
                  + (f" ({r['linked_doors_not_converted']} not converted: no teleport)"
                     if r["linked_doors_not_converted"] else ""))
    else:
        rep = dict(reps[0], manifest_models_without_nif=files_missing[:10])
        print(json.dumps(rep, indent=1))
    save(os.path.join(work, "check.json"), rep)
    ok = any(r["converted_refs"] for r in reps)
    coc = reps[0]["coc_marker"]                     # the cell `coc` goes to; the others are reached by doors too
    first = reps[0]["cell"]
    staging = os.path.join(work, "convert")
    print("\nnext (needs the .NET 9 SDK; Starfield closed; PowerShell):\n"
          f"  $env:STARFIELD_DATA = \"<Starfield>\\Data\"\n"
          f"  dotnet run --project dotnet\\PluginSpike -- \"{staging}\" \"{man_path}\" \"{cell_args}\"\n"
          f"  python -I scripts\\deploy_starfield.py install --staging \"{staging}\" --starfield \"<Starfield>\"\n"
          f"in game, console: coc FO4Port_{first}\n"
          f"afterwards: python -I scripts\\deploy_starfield.py uninstall --starfield \"<Starfield>\"")
    return 0 if ok and coc and not files_missing else 1


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 allow_abbrev=False)
    ap.add_argument("cmd", choices=("list", "export", "batch", "check"))
    ap.add_argument("--skyrim", help="Skyrim.esm (read-only)")
    ap.add_argument("--cell", help="export: interior cell EditorID (from list)")
    ap.add_argument("--work", help="work folder OUTSIDE the repo")
    ap.add_argument("--lighting-overlay", default="",
                    help="export / batch: a lighting mod's interiors (SkyLightTwin overlay JSON, e.g. Lux) laid over "
                         "Skyrim.esm's (fo4sf.lightoverlay); leave it out for vanilla Skyrim's lighting")
    ap.add_argument("--lighting-template", help="export: Starfield LGTM FormID hex for the cell (default 006658)")
    ap.add_argument("--light-merge-m", type=float, help="export: merge lights closer than this many metres (default 1)")
    ap.add_argument("--navmesh-defaults", help="export: navmesh_defaults.json from navmesh_survey.py (values of the "
                                               "Starfield-only navmesh fields; default: zeros)")
    ap.add_argument("--keep-light-positions", action="store_true",
                    help="batch: leave lights where Skyrim has them (default: lights closer to a surface than "
                         "lightmodel.CLEAR_M move into open space, from the cells' collision)")
    ap.add_argument("--no-fill", action="store_true",
                    help="batch: no fill lights (make_skyrim_interior.FILL): each room keeps only its converted Skyrim "
                         "lights, as before 2026-12-01")
    ap.add_argument("--ambient-scale", type=float, default=None,
                    help="batch: the environment cube's radiance per linear unit of Skyrim's ambient (default "
                         "fo4sf.lightmodel.ENV_AMBIENT_SCALE; docs/interior/lighting-model.md)")
    ap.add_argument("--exposure", choices=("auto", "fixed"), default="fixed",
                    help="batch: auto = Starfield's auto exposure in a copy of LGT_NoLut (needs --starfield-esm; no "
                         "per-room light scale), fixed = LGT_NoLut's EV 5 with the per-room scale")
    ap.add_argument("--starfield-esm", default="", help="batch --exposure auto: Starfield.esm (read-only)")
    ap.add_argument("--exposure-min", type=float, default=0.0,
                    help="batch --exposure auto: lowest EV100 (brightest); dark views sit at it (owner 2026-11-21)")
    ap.add_argument("--exposure-max", type=float, default=10.0, help="batch --exposure auto: highest EV100 (darkest)")
    ap.add_argument("--exposure-compensation", type=float, default=0.5,
                    help="batch --exposure auto: the compensation curve's value (DefaultImageSpace's curve, which has controls; "
                         "-2 made every view 2.2 - 2.9 stops over Skyrim; 0.5 = 2.5 stops darker if a unit is a stop with "
                         "positive = darker)")
    ap.add_argument("--exposure-brightness", type=float, default=0.75,
                    help="batch --exposure auto: the image space's cinematic brightness, applied after the tone map "
                         "(0.25 matched Skyrim's level but capped whites at 0.48: 1.0, the level from --meter-*)")
    ap.add_argument("--skyrim-grading", action="store_true",
                    help="batch --exposure auto: add Skyrim's saturation / contrast / tint (off by default: a screen "
                         "filter changes everything inside, characters included; owner 2026-11-21)")
    ap.add_argument("--meter-darks", type=float, default=90.0,
                    help="batch --exposure auto: %% of the darkest pixels the auto exposure ignores (vanilla 20; higher = "
                         "it meters brighter parts = a darker image)")
    ap.add_argument("--adapt-speed", type=float, default=0.1,
                    help="batch --exposure auto: how fast the exposure follows a change of view, both ways (template 2; "
                         "lower = slower)")
    ap.add_argument("--meter-brights", type=float, default=3.0,
                    help="batch --exposure auto: %% of the brightest pixels it ignores (vanilla 20)")
    ap.add_argument("--find", default="", help="list / batch: regex on the EditorID")
    ap.add_argument("--cells", default="", help="batch: interior EditorIDs, comma-separated")
    ap.add_argument("--connected-from", default="", help="batch: this cell and the interiors behind its load doors")
    ap.add_argument("--depth", type=int, default=1,
                    help="batch with --connected-from / --from-world: doors to follow (default 1)")
    ap.add_argument("--from-world", default="",
                    help="batch: the interiors with a load door into this worldspace (EditorID, e.g. WhiterunWorld: a "
                         "city's houses) and those --depth doors further; with --exterior only that world's doors link")
    ap.add_argument("--limit", type=int, default=0, help="batch: at most this many cells (0: all)")
    ap.add_argument("--exterior-furniture", default="",
                    help="batch: also the outdoor furniture / idle markers around this exterior cell (e.g. Riverwood): "
                         "their models converted, exterior_furniture.json for make_furniture.py")
    ap.add_argument("--exterior-items", default="",
                    help="batch: also Skyrim's outdoor food / drink / potions / clutter around this exterior cell "
                         "(EditorID or X,Y): their models converted, exterior_items.json for make_items.py")
    ap.add_argument("--stock-from", default="",
                    help="batch: a vendors JSON (PluginSpike's VENDORS): their merchant chests' items (vendor_stock.py) "
                         "get their models converted; stock.json for make_items.py")
    ap.add_argument("--no-containers", action="store_true",
                    help="batch: leave Skyrim's containers statics (default since 2026-12-06: Starfield containers the "
                         "player opens, containers.json for PluginSpike's CONTAINERS)")
    ap.add_argument("--container-stock", action="store_true",
                    help="batch: the containers' Skyrim contents get their models converted into stock.json "
                         "(make_items.py makes the items; with riverwood_doors.ps1 -Items)")
    ap.add_argument("--exterior-containers", default="",
                    help="batch: also Skyrim's outdoor containers around this exterior cell (EditorID or X,Y), in "
                         "--exterior-world, --exterior-radius cells each side")
    ap.add_argument("--exterior-world", default="Tamriel",
                    help="batch --exterior-furniture / --exterior-items: the Skyrim worldspace they are in (2026-11-30: "
                         "WhiterunWorld for the city's market stalls, forge and lean posts)")
    ap.add_argument("--exterior-radius", type=int, default=2,
                    help="batch --exterior-furniture / --exterior-items: cells each side")
    ap.add_argument("--exterior", action="store_true",
                    help="batch: link doors to the worldspace too (writes exterior_doors.json for make_skyrim_objects.py "
                         "stage --interiors and PluginSpike's EXTERIOR_DOORS)")
    ap.add_argument("--smallest-linked-pair", action="store_true",
                    help="batch: also the two smallest rooms Skyrim joins by a load door (a cheap door test)")
    ap.add_argument("--max", type=int, default=200, help="list: rows to print")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    need = {"list": ("skyrim",), "export": ("skyrim", "cell", "work"), "batch": ("skyrim", "work"),
            "check": ("work",)}[a.cmd]
    missing = [n for n in need if not getattr(a, n)]
    if missing:
        sys.exit(f"{a.cmd} needs --" + ", --".join(missing))
    return {"list": cmd_list, "export": cmd_export, "batch": cmd_batch, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
