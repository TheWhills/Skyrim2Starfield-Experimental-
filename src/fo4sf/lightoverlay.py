"""A lighting mod's interiors (Lux) laid over a vanilla Skyrim interior export (2026-12-02, owner: "It should become
Skyrims Lux but let's make it reversible").

The converter reads Skyrim.esm alone. A lighting mod changes three things in the cells it touches: it disables vanilla
lights (Lux: initially disabled, enable parent the player opposite, moved to z -30000), places lights of its own (bases in
its own plugins: shadow spotlights for the key light, small flames, window fills) and gives the cell another lighting
template and image space. `SkyLightTwin overlay` (Mutagen, the whole load order resolved) writes those per cell to a JSON
file; apply() puts them on an export from fo4sf.skyriminterior. Reversible by construction: the converter applies an
overlay only when given one (make_skyrim_interior.py --lighting-overlay); without it every cell is vanilla, as before.

Not carried over yet: the mod's other placed references (Lux: shadow-casting planes, dust beams, window panels), only
counted in "lighting_overlay"."""
import json
import math

DISABLED = 0x800                 # record flag: initially disabled
SKYRIM_SPOT_SHADOW = 0x400       # LIGH flag ShadowSpotlight (xEdit wbDefinitionsTES5)
LIGHT_FLICKER, LIGHT_PULSE, LIGHT_OFF_BY_DEFAULT = 0x8, 0x80, 0x20
MIN_LIGHT_RADIUS = 20.0          # as skyriminterior


def load(path: str) -> dict:
    """The overlay JSON (`SkyLightTwin overlay`): {"schema", "plugins", "cells": {EditorID: cell}, "image_spaces"}."""
    with open(path, encoding="utf-8") as f:
        ov = json.load(f)
    ov["_by_lower"] = {k.lower(): v for k, v in ov.get("cells", {}).items()}
    return ov


def cell(overlay: dict, edid: str):
    """The overlay's record of one interior cell (EditorID, case-insensitive), or None when the mod leaves it alone."""
    if not overlay:
        return None
    by = overlay.get("_by_lower") or {k.lower(): v for k, v in overlay.get("cells", {}).items()}
    return by.get(edid.lower())


def merge_template(lt: dict, tpl: dict) -> dict:
    """A cell's own lighting (XCLL fields) with the colours it takes from its lighting template: an XCLL inherit flag
    (0x1 ambient and directional ambient, 0x2 directional, 0x20 rotation, 0x40 fade) or a field the cell lacks. As
    skyriminterior.Source.cell_lighting; the keys taken are listed in "from_template"."""
    if not tpl:
        return lt
    lt = dict(lt or {})
    inherits = lt.get("inherits")
    for bit, key in ((0x1, "ambient"), (0x2, "directional"), (0x1, "directional_ambient"),
                     (0x20, "directional_rotation"), (0x40, "directional_fade")):
        if key in tpl and (key not in lt or (inherits is not None and inherits & bit)):
            v = tpl[key]
            lt[key] = {k: list(c) for k, c in v.items()} if isinstance(v, dict) else \
                (list(v) if isinstance(v, list) else v)
            lt.setdefault("from_template", []).append(key)
    return lt


def cell_lighting(oc: dict) -> dict:
    """The overlay cell's lighting in skyriminterior.cell_lighting's shape, template colours filled in."""
    lt = dict(oc.get("xcll") or {})
    tpl = oc.get("template")
    if tpl:
        lt["template"] = tpl["formkey"]
    if oc.get("image_space"):
        lt["image_space"] = oc["image_space"]
    return merge_template(lt, {k: v for k, v in (tpl or {}).items() if k not in ("formkey", "editor_id")})


def spot_direction(rot) -> list:
    """Where a spotlight placed with rotation `rot` (radians) shines: its local +X turned by the reference rotation
    (fo4sf.exterior.ref_matrix; supported hypothesis that Skyrim's spotlights shine along +X as Starfield's do, whose
    (0, 270, 0) degrees is straight down, verified)."""
    from . import exterior
    m = exterior.ref_matrix(rot)
    return [round(m[0], 4), round(m[3], 4), round(m[6], 4)]


def cone_fraction(fov_deg: float) -> float:
    """The share of the full sphere a cone of full angle fov_deg holds: (1 - cos(fov / 2)) / 2."""
    return (1.0 - math.cos(math.radians(max(1.0, min(fov_deg, 360.0))) / 2.0)) / 2.0


def light_data(o: dict, base_lights=None, plugin_name: str = "Skyrim.esm") -> dict:
    """One overlay light as skyriminterior.read_lights gives it, with the reference's XRDS / XLIG applied as
    Source.export does. A base from `plugin_name` comes from base_lights (the converter's own read, {fid: light}) when
    it is there, so vanilla bases read the same with or without the overlay."""
    light = None
    fk = o.get("base_formkey") or ""
    if base_lights is not None and o.get("base_by") == plugin_name and ":" in fk:
        b = base_lights.get(int(fk.split(":")[0], 16))
        light = dict(b) if b else None
    if light is None:
        fl = int(o.get("flags") or 0)
        light = {"radius": float(o.get("radius") or 0.0), "color": list(o.get("color") or [255, 255, 255]), "flags": fl,
                 "fade": round(float(o.get("fade") or 0.0), 4),
                 "falloff_exponent": round(float(o.get("falloff_exponent") or 1.0), 4),
                 "fov": round(float(o.get("fov") or 0.0), 2), "flicker": bool(fl & (LIGHT_FLICKER | LIGHT_PULSE)),
                 "flicker_period": round(float(o.get("flicker_period") or 0.0), 4),
                 "flicker_intensity": round(float(o.get("flicker_intensity") or 0.0), 4),
                 "flicker_movement": round(float(o.get("flicker_movement") or 0.0), 4),
                 "off_by_default": bool(fl & LIGHT_OFF_BY_DEFAULT)}
    xr = o.get("xrds")
    if xr is not None:
        light["ref_radius"] = round(float(xr), 2)
        light["base_radius"] = light["radius"]
        light["radius"] = round(max(MIN_LIGHT_RADIUS, light["radius"] + float(xr)), 2)
    if o.get("xlig_fade") is not None:
        light["ref_fade_delta"] = round(float(o["xlig_fade"]), 4)
    sp = spot_data(light, o.get("rot"), o.get("xlig_fov"))
    if sp:
        light["spot"] = sp
    return light


def spot_data(light: dict, rot, fov_delta=None):
    """None, or {fov, dir, rot_deg, cone_fraction} for a Skyrim shadow spotlight (flags & SKYRIM_SPOT_SHADOW) placed
    with rotation `rot` (radians) and the reference's XLIG FOV offset: a lighting mod's (light_data) and vanilla's
    (skyriminterior.Source.export, 2026-12-04: Sven's FarmSpotlight01) alike."""
    if not int(light.get("flags") or 0) & SKYRIM_SPOT_SHADOW:
        return None
    fov = float(light.get("fov") or 90.0) + float(fov_delta or 0.0)
    rot = rot or [0.0, 0.0, 0.0]
    return {"fov": round(fov, 2), "dir": spot_direction(rot),
            "rot_deg": [round(math.degrees(v) % 360.0, 2) for v in rot],
            "cone_fraction": round(cone_fraction(fov), 4)}


def _ref(o: dict, light: dict) -> dict:
    flags = int(o.get("record_flags") or 0)
    ep = o.get("enable_parent")
    return {"formkey": o["formkey"], "type": "Light", "base_editor_id": o.get("base_editor_id") or "",
            "base_formkey": o.get("base_formkey"), "model": o.get("model") or "",
            "pos": [round(float(v), 4) for v in o["pos"]], "rot": [round(float(v), 4) for v in o["rot"]],
            "scale": float(o.get("scale") or 1.0), "disabled": flags & DISABLED, "record_flags": flags,
            "persistent": False, "enable_parent": dict(ep) if ep else None, "light": light,
            "lighting_overlay": o.get("last_by")}


def apply(export: dict, oc: dict, plugins=(), base_lights=None, plugin_name: str = "Skyrim.esm") -> dict:
    """The export with the overlay cell `oc` laid over it (a new dict; the export is not changed):
      - a vanilla light the mod disabled or deleted is removed ("removed");
      - a vanilla light the mod moved or whose base it changed takes the mod's place and values ("changed");
      - the mod's own lights are added ("added"), its shadow spotlights with "spot" {fov, dir, rot_deg, cone_fraction};
      - the cell takes the mod's lighting template / XCLL / image space.
    oc None: the export as it is."""
    if not oc:
        return export
    out = dict(export)
    by_fk = {o["formkey"]: o for o in oc.get("lights", [])}
    refs, removed, changed = [], [], []
    for r in export.get("refs", []):
        o = by_fk.get(r.get("formkey")) if r.get("type") == "Light" else None
        if o is None or (o.get("last_by") == plugin_name and o.get("base_by") == plugin_name):
            refs.append(r)
            continue
        if o.get("last_by") != plugin_name and (o.get("deleted") or int(o.get("record_flags") or 0) & DISABLED):
            removed.append(r["formkey"])
            continue
        n = dict(r)
        n["light"] = light_data(o, base_lights, plugin_name)
        n["pos"] = [round(float(v), 4) for v in o["pos"]]
        n["rot"] = [round(float(v), 4) for v in o["rot"]]
        n["lighting_overlay"] = o.get("last_by")
        refs.append(n)
        changed.append(r["formkey"])
    have = {r.get("formkey") for r in export.get("refs", [])}
    added = disabled_added = spots = 0
    for o in oc.get("lights", []):
        if o.get("placed_by") == plugin_name or o["formkey"] in have or o.get("deleted"):
            continue
        r = _ref(o, light_data(o, base_lights, plugin_name))
        refs.append(r)
        added += 1
        disabled_added += bool(r["disabled"])
        spots += "spot" in r["light"]
    out["refs"] = refs
    out["lighting"] = cell_lighting(oc)
    out["lighting_overlay"] = {
        "plugins": list(plugins), "winner": oc.get("winner"), "template": (oc.get("template") or {}).get("editor_id"),
        "image_space": oc.get("image_space"), "removed": removed, "changed": changed, "added": added,
        "added_initially_disabled": disabled_added, "added_spots": spots, "unresolved": oc.get("unresolved", 0),
        "other_refs_not_converted": sum((oc.get("other_refs_added") or {}).values())}
    return out


def image_spaces(overlay: dict) -> dict:
    """{image space formkey: {"editor_id", "hdr", "cinematic", "tint"}} as skyriminterior.Source.image_spaces gives
    them (keyed by formkey, not by Skyrim.esm FormID)."""
    return dict((overlay or {}).get("image_spaces") or {})
