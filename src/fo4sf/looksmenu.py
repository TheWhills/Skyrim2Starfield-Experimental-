"""Starfield's looks menu: which shape blend each section's numbers and blend sliders are (2026-12-07).

Owner's map (document "Starfield Looks Menu Shape Blends + Sliders", 2026-12-07: each looks-menu section's preset
numbers and each refine slider at its maximum): a section (Eyes, Nose, Mouth ...) has 9 shape blends that mix up to
100 %; its preset number 2 is shape blend 1 at 100 %, and so on, 8 is none of them, 9 is blend 7 at 100 % and 11 is
blend 9. Its refine panel lists the section's sliders (Eyes: down - up, narrow - wide, scale down - up, back -
forward) above the blends 1-9.

What the blends are (verified: Starfield.esm HumanRace, 2026-12-07): per sex (after its MNAM / FNAM marker) one
MPGN (the section's name) and nine MPGM (head morph.dat keys) per section, e.g. Eyes for men: male_af_md1_Eyes,
male_as_md1_Eyes, male_eu_md2_Eyes, male_eu_ol1_Eyes, male_eu_yo1_Eyes, male_af_ol1_Eyes, male_af_yo1_Eyes,
male_as_ol1_Eyes, male_as_yo1_Eyes; women's sections list theirs in another order. An NPC carries the ones it uses as
BMPN (key) / BMPV (weight) pairs. That the MPGM order is the refine panel's 1-9 is a supported hypothesis (nine per
section as in the owner's screenshots; the order not yet compared blend by blend in game).
"""
from typing import Dict, List, Optional

NO_BLEND_PRESET = 8      # the owner's map: preset 8 is no blend


def menu_blends(race_subs) -> Dict[str, Dict[str, List[str]]]:
    """{"male" / "female": {section: [morph keys, the refine panel's blends 1-9]}} of a RACE record's subrecords
    (HumanRace): MPGN starts a section, MPGM lists its blends; MNAM / FNAM (empty) say whose they are."""
    out: Dict[str, Dict[str, List[str]]] = {"male": {}, "female": {}}
    sex, section = None, None
    for sig, data in race_subs:
        d = bytes(data)
        if sig in (b"MNAM", b"FNAM") and not d:
            sex, section = ("male" if sig == b"MNAM" else "female"), None
        elif sig == b"MPGN" and sex:
            section = d.split(b"\0", 1)[0].decode("latin-1")
            out[sex].setdefault(section, [])
        elif sig == b"MPGM" and sex and section:
            out[sex][section].append(d.split(b"\0", 1)[0].decode("latin-1"))
    return out


def preset_of(blend: int) -> int:
    """The looks-menu preset number that is shape blend `blend` (1-9) at 100 % (owner's map: 2-7 are blends 1-6,
    8 none, 9-11 blends 7-9)."""
    if not 1 <= blend <= 9:
        raise ValueError(f"shape blend {blend}: the looks menu has 1-9")
    return blend + 1 if blend < NO_BLEND_PRESET - 1 else blend + 2


def label(key: str, menu: Dict[str, Dict[str, List[str]]], female: bool) -> Optional[str]:
    """"Eyes shape blend 5 (preset 6)" for a morph key in its sex's sections, or None."""
    for section, keys in menu.get("female" if female else "male", {}).items():
        if key in keys:
            k = keys.index(key) + 1
            return f"{section} shape blend {k} (preset {preset_of(k)})" if k <= 9 else f"{section} shape blend {k}"
    return None


def human_race_menu(esm_path: str) -> Dict[str, Dict[str, List[str]]]:
    """menu_blends of Starfield.esm's HumanRace."""
    from . import sfplugin
    for _t, _h, subs, _fid in sfplugin.records(esm_path, [b"RACE"]):
        if sfplugin.edid(subs) == "HumanRace":
            return menu_blends(subs)
    raise ValueError(f"{esm_path}: no HumanRace")

