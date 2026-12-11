"""Stances for Starfield melee (LoreRim / Stances - Dynamic Weapon Movesets style): S2SStances.esm with one actor keyword
per stance and HumanRace animation entries that put that stance's clip folder first (docs/armor/animation-port.md,
"Stances").

How Starfield picks an actor's animation folders (verified on RACE subgraph data, src/fo4sf/subgraph.py): entries of
actor keywords (SAKD), target / weapon keywords (STKD), a graph (SGNM) and animation folders most specific first
(SAPT). The player's weapon sets are NOT among Starfield.esm's HumanRace entries: they are the "Weapon" rows of the
game's generated table meshes\\animtextdata\\generatedsubgraphdata\\humanrace.txt (verified, owner's archives
2026-10-23: e.g. AnimArchetypePlayer + AnimOneHanded, AnimSword -> Player_Melee.agx, melee\\onehanded\\player\\sword >
...\\player > ...\\sword > onehanded > melee\\common > common). The first version copied the esm's generic melee
entries instead, which the sword rows always beat (keywords set, caches rebuilt, same swings). Now, per stance, every
third-person player one-handed Weapon row of that table becomes an esm entry with the stance keyword added to its actor
keywords, the same weapon keywords and graph, and the stance folder in front of its folders (SRAF role Weapon, third
person). Without the table (--no-table) it falls back to the esm's melee entries. The combat plugin adds / removes the
keyword when an arrow key is pressed ([Keys] keyword bindings in S2SCombat.ini).

Supported hypotheses, tested by the pack: an entry with more matching actor keywords wins over the plain one (the
copies are also placed first); a clip tag missing from the stance folder falls back to the vanilla folders after it.
Unresolved: whether the folder switch takes effect while the weapon is drawn (Skyrim's Stances pokes the graph with
blockStart / blockStop for this; S2SCombat.ini sStanceRefreshEvents does the same), and whether a new folder needs the
Creation Kit's animation-cache rebuild.

    python -I scripts\\armor\\stance_plugin.py --starfield "<Starfield folder>" --out "<mod folder>"
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src"))

from fo4sf import sfplugin, subgraph  # noqa: E402
from fo4sf.lstrings import delocalize, load_lstrings  # noqa: E402

# Stances - Dynamic Weapon Movesets: up = high, left = mid, down = low, right = neutral (no keyword); LoreRim's tiers
# Expert / Adept / Apprentice / Novice are these stances (verified on its DAR conditions).
STANCES = ("High", "Mid", "Low")
# Dual wield (LoreRim's dual movesets, docs/armor/animation-port.md "Dual wield"): one more stance whose keyword the
# combat plugin sets while the left blade is worn (S2SCombat.ini sDualWornKeyword). Last, so the three stance
# keywords keep their form IDs.
DUAL = "Dual"
STANCES_DUAL = STANCES + (DUAL,)
STANCE_ROOT = "actors\\human\\animations\\melee\\s2s_stances"
# First-person stance clips (2026-12-11, owner: first-person dual wield like Skyrim): only the Dual stance has its own
# 1st-person moveset; High / Mid / Low keep the vanilla first-person clips.
STANCE_ROOT_FP = "actors\\human\\_1stperson\\animations\\melee\\s2s_stances"
FIRST_PERSON_STANCES = (DUAL,)
PLUGIN = "S2SStances.esm"
# Skyrim weapon types as Starfield movesets (owner 2026-11-09: "can we get greatsword to use our greatsword anim,
# axes, and so on"). Starfield has one-handed melee only and picks the clip folders by keywords: the generated table's
# rows match the weapon's keywords (AnimSword vs AnimKnife get different folders, verified on the table), and an esm
# entry with one keyword more wins over its row (verified for the stance keywords, 2026-10-23). So each converted
# weapon keeps AnimSword and carries one type keyword; per row an entry with that keyword added to the weapon
# (target) keywords puts the type's folder first (and per stance, the type's stance folder before it). Swords keep
# the sword stances (no type keyword). The keywords get fixed FormIDs after the stances' (TYPE_INDEX).
WEAPON_TYPES = ("Dagger", "WarAxe", "Mace", "Greatsword", "Battleaxe", "Warhammer")
TYPE_ROOT = "actors\\human\\animations\\melee\\s2s_types"
TYPE_INDEX = 8
RACE_EDID = "HumanRace"
# Skyrim's own furniture animations (docs/npc/furniture.md "Animations", 2026-11-13): per set a keyword our furniture
# carries (make_furniture.ANIM_SETS) and, for every HumanRace furniture entry (esm, and the generated table's third-person
# Furniture rows) whose target keywords hold one of the set's vanilla keywords, a copy with the set keyword added and the
# set's folder of converted Skyrim clips first (furniture_anim_pack.py writes them under the vanilla tags; a tag the
# folder lacks falls back to the vanilla folders after it). Keywords from FURN_INDEX on (after stances and types).
# Lives here, not in its own plugin: one HumanRace override only can win.
FURN_INDEX = 16
# Animation objects of Skyrim's props (2026-11-15, owner: convert Skyrim's broom for the Sweep set): (our EditorID, the
# vanilla ANIO copied, our model under meshes\). Fixed FormIDs from PROP_INDEX. The model comes from
# scripts/armor/anim_object_convert.py (Skyrim's clutter broom, attached to R_AnimObject1: our sweep clips key that
# bone where Skyrim holds AnimObjectR).
PROP_INDEX = 48
# 2026-11-16: Skyrim's forge hammer and hot iron (the Forge set; anim_object_convert.PROP_SOURCES), ANIO copies of the
# broom's vanilla record (the attach bone is the model's Prn, not the record's)
PROP_OBJECTS = (("S2S_AnimObjectBroomSkyrim", "AnimObjectBroom", "S2S\\AnimObjects\\BroomSkyrim.nif"),
                ("S2S_AnimObjectForgeHammerSkyrim", "AnimObjectBroom", "S2S\\AnimObjects\\ForgeHammerSkyrim.nif"),
                ("S2S_AnimObjectForgeIronSkyrim", "AnimObjectBroom", "S2S\\AnimObjects\\ForgeIronSkyrim.nif"),
                # 2026-11-16: Skyrim's AnimObjectHammerTable (the armor workbench's hammering; added last: FormIDs keep)
                ("S2S_AnimObjectHammerTableSkyrim", "AnimObjectBroom", "S2S\\AnimObjects\\HammerTableSkyrim.nif"))
# Spell weapons (docs/magic/README.md, "Spell weapon"; owner 2026-12-10: "can we get spells as their own weapon"):
# Skyrim draws and sheathes magic like a weapon, stands in its magic-ready pose and casts from it. Starfield picks the
# player's drawn set by the weapon's keywords (the generated table's Weapon rows, as above); the unarmed rows send
# AnimUnarmed to Player_Melee.agx with melee\unarmed\player first. Per hand a keyword (target / weapon keyword) and,
# per third-person player AnimUnarmed row, a copy with it added and the hand's folder of converted Skyrim magic clips
# (draw, sheathe, magic-ready idle, magic walk / run under the vanilla unarmed tags) first; a tag the folder lacks falls
# back to the unarmed folders after it. The weapon: a copy of a vanilla one-handed melee WEAP (playable, as the iron
# weapons) with no model, the hand's keyword and AnimUnarmed instead of its sword keywords; S2SCombat casts with the
# attack button while it is drawn. Fixed FormIDs from MAGIC_INDEX: the hands' keywords, then their weapons.
MAGIC_INDEX = 56
MAGIC_HANDS = ("Right", "Left")
MAGIC_ROOT = "actors\\human\\animations\\melee\\s2s_magic"
# First person (2026-12-10): the player's 1st-person arms take their clips from the generated table's "Weapon 1st" rows
# (AnimUnarmed -> 1stPerson_Melee.agx, _1stperson\animations\melee\unarmed, melee\common, common; no actor keywords;
# zero-g adds AnimZeroG). Starfield.esm's HumanRace holds no Weapon 1st entry of its own, but Alternate Recoil Animations
# adds working ones (SRAF 01 00 01 00, verified 2026-10-19), so per such row an entry with the hand's keyword added and
# the hand's 1st-person folder first.
MAGIC_ROOT_FP = "actors\\human\\_1stperson\\animations\\melee\\s2s_magic"
MAGIC_WEAPON_NAMES = {"Right": "Spell (right hand)", "Left": "Spell (left hand)"}
MAGIC_TEMPLATE_KEYWORD = "AnimSword"            # the iron weapons' template (weapon_test_pack.TEMPLATE_KEYWORDS)
MAGIC_DROP_KEYWORDS = ("AnimOneHanded", "AnimSword", "WeaponTypeMelee1H")
MAGIC_ADD_KEYWORDS = ("AnimUnarmed", "WeaponTypeUnarmed")
# the template's model, its mods (object templates, attach points, naming rules) and description
MAGIC_DROP_SUBS = (b"MODL", b"MOD4", b"APPR", b"INRD", b"DESC")
# The left hand's weapon in its own equip slot (2026-12-10, owner: "take how we added left handed weapons"): the native
# left blade's records get their own hand slot (S2SCombat bLeftEquipHandSlots, verified in game 2026-11-24), so the
# left spell weapon is a LeftHand record; the right one keeps the template's (BothHands, set to RightHand in memory by
# the plugin when a left weapon goes on).
MAGIC_WEAPON_SLOTS = {"Left": "LeftHand"}
# A test spell per hand: a copy of Starfield's ArtifactPowerSolarFlare_Spell (a visible fire missile) with its equip
# slot set to the hand. The vanilla one is a LeftHand power (ETYP 00013F43), and in game 3 (2026-12-10, owner's shot
# from behind) its casting glow sat on the left hand while the right hand cast it. The copy shows whether the slot
# is why. FormIDs after the keywords and weapons: MAGIC_INDEX + 2 * len(MAGIC_WEAPON_NAMES) + slot.
MAGIC_TEST_SPELL = 0x002C5A59
MAGIC_TEST_SLOTS = {"Right": "RightHand", "Left": "LeftHand"}


def magic_keyword_edid(hand: str) -> str:
    return f"S2S_AnimMagic{hand}"


def magic_weapon_edid(hand: str) -> str:
    return f"S2S_SpellWeapon{hand}"


def magic_folder(hand: str, first_person: bool = False) -> str:
    return f"{MAGIC_ROOT_FP if first_person else MAGIC_ROOT}\\{hand.lower()}"


def magic_entries(rows, keyword_ids, hand_kw: int, folder: str, fp_folder=None):
    """(entries, unresolved keyword names): per third-person player AnimUnarmed Weapon row of the generated table, a
    copy with `hand_kw` added to its weapon keywords and `folder` first; with fp_folder, the same per first-person
    AnimUnarmed Weapon row (first_person_weapon_rows), that folder first, flagged first person."""
    out, unresolved = [], set()
    for r in first_person_weapon_rows(rows, target="AnimUnarmed") if fp_folder else ():
        missing = [n for n in r["actor"] + r["target"] if n.lower() not in keyword_ids]
        if missing:
            unresolved.update(missing)
            continue
        out.append({"actor_keywords": [keyword_ids[n.lower()] for n in r["actor"]],
                    "target_keywords": [keyword_ids[n.lower()] for n in r["target"]] + [hand_kw],
                    "graph": r["graph"], "paths": [fp_folder] + r["paths"], "flags": WEAPON_FIRST_PERSON})
    for r in player_weapon_rows(rows, target="AnimUnarmed"):
        missing = [n for n in r["actor"] + r["target"] if n.lower() not in keyword_ids]
        if missing:
            unresolved.update(missing)
            continue
        out.append({"actor_keywords": [keyword_ids[n.lower()] for n in r["actor"]],
                    "target_keywords": [keyword_ids[n.lower()] for n in r["target"]] + [hand_kw],
                    "graph": r["graph"], "paths": [folder] + r["paths"], "flags": WEAPON_THIRD_PERSON})
    return out, unresolved


def without_object_templates(subs):
    """Subrecords with the object-template block (OBTE through the last OBTS, the templates' own FULL names in it)
    removed."""
    sigs = [s for s, _d in subs]
    if b"OBTE" not in sigs:
        return list(subs)
    a = sigs.index(b"OBTE")
    b = max(i for i, s in enumerate(sigs) if s == b"OBTS") if b"OBTS" in sigs else a
    return list(subs[:a]) + list(subs[b + 1:])


def set_keywords(subs, keywords):
    """Subrecords with KWDA / KSIZ holding exactly `keywords` (FormIDs, in order)."""
    import struct
    kwda, ksiz = struct.pack(f"<{len(keywords)}I", *keywords), struct.pack("<I", len(keywords))
    return [(s, kwda if s == b"KWDA" else ksiz if s == b"KSIZ" else d) for s, d in subs]


def magic_test_spell_edid(hand: str) -> str:
    return f"S2S_TestSpell{hand}"


def magic_test_spell(spell_subs, equip_slot: int, edid: str, name: str):
    """The test spell's subrecords: the vanilla spell's, with its EditorID, its name as text and the hand's slot."""
    return sfplugin.edit(spell_subs, {b"EDID": sfplugin.zs(edid), b"FULL": sfplugin.zs(name),
                                      b"ETYP": struct.pack("<I", equip_slot)})


def magic_weapon(template_subs, keyword_ids, hand_kw: int, edid: str, name: str, equip_slot=None):
    """A spell weapon's subrecords from a melee WEAP's: no model or mods, its name as text (this plugin is not
    localized), the sword keywords swapped for MAGIC_ADD_KEYWORDS + the hand's keyword; equip_slot (an EQUP FormID):
    its ETYP."""
    drop = {keyword_ids[k.lower()] for k in MAGIC_DROP_KEYWORDS if k.lower() in keyword_ids}
    kws = [k for k in sfplugin.keywords(template_subs) if k not in drop]
    for k in MAGIC_ADD_KEYWORDS:
        if k.lower() not in keyword_ids:
            raise SystemExit(f"keyword {k} not in Starfield.esm")
        if keyword_ids[k.lower()] not in kws:
            kws.append(keyword_ids[k.lower()])
    kws.append(hand_kw)
    subs = without_object_templates(template_subs)
    fields = {b"EDID": sfplugin.zs(edid), b"FULL": sfplugin.zs(name)}
    if equip_slot is not None:
        fields[b"ETYP"] = struct.pack("<I", equip_slot)
    subs = sfplugin.edit(subs, fields, drop=MAGIC_DROP_SUBS)
    return set_keywords(subs, kws)


_FURN = "actors\\human\\animations\\furniture\\"
# (set, the vanilla furniture keywords whose entries are copied with the set's keyword, the set's folder). The keyword
# FormIDs follow this order (FURN_INDEX + position): add new sets at the end. Counter: Skyrim's counter-lean markers are
# on the bartop-lean template, the bar-counter ones on the bartender template (make_furniture.TEMPLATES).
FURNITURE_SETS = (
    ("Sit", ("AnimFurnChair", "AnimFurnBench"), _FURN + "s2s_sit"),
    ("RailLean", ("AnimFurnLeaningBartopFront",), _FURN + "s2s_raillean"),
    ("WallLean", ("AnimFurnLeaningBartopFront",), _FURN + "s2s_walllean"),
    ("Counter", ("AnimFurnBartender", "AnimFurnLeaningBartopFront"), _FURN + "s2s_counter"),
    ("LeanTable", ("AnimFurnDeskLean",), _FURN + "s2s_leantable"),
    ("Sweep", ("AnimFurnStanding_Sweep",), _FURN + "s2s_sweep"),
    ("Alchemy", ("AnimFurnPharmaWorkbench",), _FURN + "s2s_alchemy"),
    ("Enchant", ("AnimFurnIndustrialWorkbench",), _FURN + "s2s_enchant"),
    ("Cook", ("AnimFurnGalleyWorkbench",), _FURN + "s2s_cook"),
    ("Tanning", ("AnimFurnStanding_WipeWall",), _FURN + "s2s_tanning"),
    # 2026-11-16: the forge and the sharpening wheel on the wall-wipe NPC work template (make_furniture.TEMPLATES)
    # 2026-11-16 (owner's A/B): not on the tanning rack's AnimFurnStanding_WipeWall; the welder's keyword of its own
    ("Forge", ("AnimFurnWelder",), _FURN + "s2s_forge"),
    # 2026-11-16 21:19 (owner): back, on the standing repair spot's keyword, a template of its own (last: no FormID moves)
    ("Grindstone", ("AnimFurnRepair_ToolStanding",), _FURN + "s2s_grindstone"),
    ("Workbench", ("AnimFurnWipeTable",), _FURN + "s2s_workbench"),            # 2026-11-16: the armor workbench
)
FURNITURE_THIRD_PERSON = "02 00 00 00"         # SRAF: role u16 2 = Furniture, perspective u16 0 = third person


def furniture_keyword_edid(anim_set: str) -> str:
    return f"S2S_AnimFurnSkyrim{anim_set}"          # = make_furniture.anim_keyword_edid


def furniture_entries(entries, rows, keyword_ids, set_kw, vanilla, folder):
    """New entries for one furniture set: copies of the race's third-person furniture entries and of the table's
    third-person Furniture rows whose target keywords include a `vanilla` keyword (EditorIDs), the set keyword added to
    the target keywords and `folder` first. (entries, rows used, unresolved keyword names)."""
    want = {keyword_ids[v.lower()] for v in vanilla if v.lower() in keyword_ids}
    out, used, unresolved = [], 0, set()
    for e in entries:
        flags = (e.get("flags") or "").replace(" ", "")
        if not (flags.startswith("0200") and flags[4:8] == "0000") or not want & set(e["target_keywords"]):
            continue
        out.append(dict(e, race=None, target_keywords=list(e["target_keywords"]) + [set_kw],
                        paths=[folder] + list(e["paths"])))
        used += 1
    for r in rows or []:
        if r["role"].lower() != "furniture" or r["perspective"].lower() != "3rd":
            continue
        if not {t.lower() for t in r["target"]} & {v.lower() for v in vanilla}:
            continue
        names = r["actor"] + r["target"]
        missing = [n for n in names if n.lower() not in keyword_ids]
        if missing:
            unresolved.update(missing)
            continue
        out.append({"actor_keywords": [keyword_ids[n.lower()] for n in r["actor"]],
                    "target_keywords": [keyword_ids[n.lower()] for n in r["target"]] + [set_kw],
                    "graph": r["graph"], "paths": [folder] + r["paths"], "flags": FURNITURE_THIRD_PERSON})
        used += 1
    return out, used, unresolved


def keyword_edid(stance: str) -> str:
    return f"S2S_Stance{stance}"


def stance_folder(stance: str, first_person: bool = False) -> str:
    return f"{STANCE_ROOT_FP if first_person else STANCE_ROOT}\\{stance.lower()}"


def first_person_stance_entries(rows, keyword_ids, keywords: dict, target="AnimOneHanded"):
    """(entries, unresolved keywords): per first-person Weapon row naming `target` (zero-g included) and per stance of
    `keywords` that has a first-person moveset (FIRST_PERSON_STANCES), one entry with the stance keyword added to the
    row's actor keywords and the stance's 1st-person folder first, flagged first person. The stance keyword is on the
    player (the plugin's AddKeyword), and first-person rows do match actor keywords (vanilla: AnimZeroG); a clip the
    folder lacks comes from the row's own folders, as in the third-person stance entries."""
    out, unresolved = [], set()
    low = lambda xs: [x.lower() for x in xs]                                  # noqa: E731
    for r in rows:
        if r["role"].lower() != "weapon" or r["perspective"].lower() != "1st" or target.lower() not in low(r["target"]):
            continue
        missing = [n for n in r["actor"] + r["target"] if n.lower() not in keyword_ids]
        if missing:
            unresolved.update(missing)
            continue
        for stance, kw in keywords.items():
            if stance not in FIRST_PERSON_STANCES:
                continue
            out.append({"actor_keywords": [keyword_ids[n.lower()] for n in r["actor"]] + [kw],
                        "target_keywords": [keyword_ids[n.lower()] for n in r["target"]], "graph": r["graph"],
                        "paths": [stance_folder(stance, first_person=True)] + r["paths"],
                        "flags": WEAPON_FIRST_PERSON})
    return out, unresolved


def type_keyword_edid(weapon_type: str) -> str:
    return f"S2S_Anim{weapon_type}"


def type_folder(weapon_type: str, stance: str = None) -> str:
    """A weapon type's clip folder: s2s_types\\<type> (its neutral moveset) or s2s_types\\<type>\\<stance> (flat
    folders each: the Creation Kit lists only files directly in a listed folder, 2026-10-23)."""
    base = f"{TYPE_ROOT}\\{weapon_type.lower()}"
    return f"{base}\\{stance.lower()}" if stance else base


# Clips every stance (and the neutral one) shares, new files only: the Creation Kit's AnimationFileData lists loose files
# in folders the archives do not hold (s2s_stances\<stance>: listed) but not new files in vanilla folders (owner's
# run 2026-10-23: dodges in onehanded\player were missing). Each stance entry lists it after its stance folder, and a
# neutral copy of every player weapon row (no stance keyword, inserted before the vanilla entries) puts it first.
COMMON = "common"


def common_folder() -> str:
    return f"{STANCE_ROOT}\\{COMMON}"


def is_melee_entry(entry, first_person: bool = False) -> bool:
    paths = [p.lower().replace("/", "\\") for p in entry["paths"]]
    if any("_1stperson" in p for p in paths) and not first_person:
        return False
    return any("\\melee" in p for p in paths)


GENERATED_TABLE = "meshes\\animtextdata\\generatedsubgraphdata\\humanrace.txt"
WEAPON_THIRD_PERSON = "01 00 00 00"            # SRAF: role u16 1 = Weapon, perspective u16 0 = third person
WEAPON_FIRST_PERSON = "01 00 01 00"            # perspective u16 1 = first person (Alternate Recoil Animations' entries)


def parse_table(text: str) -> list:
    """Rows of a GeneratedSubgraphData table (tab separated: Role, Perspective, Actor Keyword(s), Target Keyword(s),
    Behavior Path, Animation Path(s); lists comma separated): [{role, perspective, actor, target, graph, paths}]."""
    rows = []
    for line in text.splitlines():
        cols = line.rstrip("\r").split("\t")
        if len(cols) < 6 or cols[0].strip().lower() == "role":
            continue
        split = lambda c: [x.strip() for x in c.split(",") if x.strip()]      # noqa: E731
        rows.append({"role": cols[0].strip(), "perspective": cols[1].strip(), "actor": split(cols[2]),
                     "target": split(cols[3]), "graph": cols[4].strip(), "paths": split(cols[5])})
    return rows


def player_weapon_rows(rows, target="AnimOneHanded") -> list:
    """The third-person player Weapon rows for one weapon class (zero-g and female variants included)."""
    low = lambda xs: [x.lower() for x in xs]                                  # noqa: E731
    return [r for r in rows if r["role"].lower() == "weapon" and r["perspective"].lower() == "3rd"
            and "animarchetypeplayer" in low(r["actor"]) and target.lower() in low(r["target"])]


def first_person_weapon_rows(rows, target="AnimUnarmed") -> list:
    """The first-person Weapon rows whose weapon keyword is `target` alone (zero-g included). They name no player
    archetype: only the player is seen in first person."""
    return [r for r in rows if r["role"].lower() == "weapon" and r["perspective"].lower() == "1st"
            and [t.lower() for t in r["target"]] == [target.lower()]]


def race_with_stances(subs, keywords: dict, first_person: bool = False, table_rows=None, keyword_ids=None,
                      common: bool = True, types=None):
    """(new subrecords, report): the race's subrecords with, before its first animation entry, the stance entries.
    table_rows (player_weapon_rows of the generated table) + keyword_ids {EditorID lower: FormID}: one entry per row
    and stance (stance keyword added, stance folder first, role Weapon / third person). Otherwise one copy of every
    melee esm entry per stance (the first version). common (table rows only): the shared folder (common_folder) after
    each stance folder, and one neutral copy of every row with it first. types {weapon type: keyword FormID} (table
    rows only): before all of those, per row, type and stance an entry with the type keyword added to the weapon
    keywords and the folders type\\stance, type, common, then the row's; and per row and type one with type, common
    first (the type's neutral moveset)."""
    entries = subgraph.parse(subs)
    if table_rows:
        ids = keyword_ids or {}
        added, unresolved, used, neutral, typed, typed_neutral = [], set(), 0, [], [], []
        for r in table_rows:
            names = r["actor"] + r["target"]
            missing = [n for n in names if n.lower() not in ids]
            if missing:
                unresolved.update(missing)
                continue
            used += 1
            shared = [common_folder()] if common else []
            actor = [ids[n.lower()] for n in r["actor"]]
            target = [ids[n.lower()] for n in r["target"]]
            for wt, tkw in (types or {}).items():
                for stance, kw in keywords.items():
                    typed.append({"actor_keywords": actor + [kw], "target_keywords": target + [tkw],
                                  "graph": r["graph"], "paths": [type_folder(wt, stance), type_folder(wt)] + shared
                                  + r["paths"], "flags": WEAPON_THIRD_PERSON})
                typed_neutral.append({"actor_keywords": actor, "target_keywords": target + [tkw], "graph": r["graph"],
                                      "paths": [type_folder(wt)] + shared + r["paths"], "flags": WEAPON_THIRD_PERSON})
            for stance, kw in keywords.items():
                added += subgraph.build({"actor_keywords": [ids[n.lower()] for n in r["actor"]] + [kw],
                                         "target_keywords": [ids[n.lower()] for n in r["target"]],
                                         "graph": r["graph"], "paths": [stance_folder(stance)] + shared + r["paths"],
                                         "flags": WEAPON_THIRD_PERSON})
            if common:
                neutral.append({"actor_keywords": [ids[n.lower()] for n in r["actor"]],
                                "target_keywords": [ids[n.lower()] for n in r["target"]],
                                "graph": r["graph"], "paths": shared + r["paths"], "flags": WEAPON_THIRD_PERSON})
        if not used:
            raise SystemExit(f"no table row with known keywords (unresolved: {sorted(unresolved)})")
        for e in neutral:                                   # after every stance entry: those carry one keyword more
            added += subgraph.build(e)
        first = []                                          # typed entries carry the most keywords: first
        for e in typed + typed_neutral:
            first += subgraph.build(e)
        at = next(i for i, (s_, _d) in enumerate(subs) if s_ in subgraph.FIELDS)
        return list(subs[:at]) + first + added + list(subs[at:]), {
            "source": "generated table weapon rows", "entries": len(entries), "melee_entries": used,
            "added_entries": used * len(keywords) + len(neutral) + len(typed) + len(typed_neutral),
            "neutral_entries": len(neutral), "type_entries": len(typed) + len(typed_neutral),
            "common_folder": common_folder() if common else None, "unresolved_keywords": sorted(unresolved),
            "melee_graphs": sorted({r["graph"] for r in table_rows}),
            "melee_first_folders": sorted({r["paths"][0] for r in table_rows if r["paths"]})}
    melee = [e for e in entries if is_melee_entry(e, first_person)]
    if not melee:
        raise SystemExit("no melee animation entries in the race (are these Starfield.esm's records?)")
    added = []
    for stance, kw in keywords.items():
        for e in melee:
            copy = dict(e, actor_keywords=list(e["actor_keywords"]) + [kw], paths=[stance_folder(stance)] + e["paths"])
            added += subgraph.build(copy)
    at = next(i for i, (s, _d) in enumerate(subs) if s in subgraph.FIELDS)
    out = list(subs[:at]) + added + list(subs[at:])
    return out, {"source": "esm melee entries", "entries": len(entries), "melee_entries": len(melee),
                 "added_entries": len(melee) * len(keywords),
                 "melee_graphs": sorted({e["graph"] for e in melee}),
                 "melee_first_folders": sorted({e["paths"][0] for e in melee if e["paths"]})}


def build(esm_path: str, stances=STANCES, first_person: bool = False, table_text=None, common: bool = True,
          weapon_types=WEAPON_TYPES, furniture_sets=FURNITURE_SETS, prop_objects=PROP_OBJECTS, strings=None,
          magic_hands=()):
    """(plugin bytes, report) from Starfield.esm (+ the generated HumanRace table text, read from the archives).
    strings: Starfield.esm's string tables (lstrings.load_lstrings). The HumanRace override carries the looks menu's
    row names, which the esm holds as string ids; this plugin is not localized, so they must be written as text
    (2026-12-07, owner: looks-menu rows read "Z", "I%I" with S2SStances.esm on)."""
    info = sfplugin.header_info(esm_path)
    recs = sfplugin.records(esm_path, [b"KYWD", b"RACE", b"ANIO"]
                            + ([b"WEAP", b"SPEL", b"EQUP"] if magic_hands else []))
    kywd = next((r for r in recs if r[0] == b"KYWD"), None)
    keyword_ids = {sfplugin.edid(r[2]).lower(): r[3] for r in recs if r[0] == b"KYWD" and sfplugin.edid(r[2])}
    rows = player_weapon_rows(parse_table(table_text)) if table_text else None
    race = next((r for r in recs if r[0] == b"RACE" and sfplugin.edid(r[2]) == RACE_EDID), None)
    if kywd is None or race is None:
        raise SystemExit(f"{esm_path}: no KYWD / no RACE {RACE_EDID}")
    race = (race[0], race[1], delocalize(race[2], strings), race[3])
    out, keywords = [], {}
    for i, stance in enumerate(stances):
        fid = sfplugin.new_form_id(i)
        keywords[stance] = fid
        # a keyword copied from the game's first one: EditorID replaced, display name dropped (it is localized)
        subs = sfplugin.edit(kywd[2], {b"EDID": sfplugin.zs(keyword_edid(stance))}, drop=(b"FULL", b"DESC"))
        out.append((b"KYWD", kywd[1], subs, fid))
    types = {}
    for j, wt in enumerate(weapon_types if rows else ()):
        fid = sfplugin.new_form_id(TYPE_INDEX + j)
        types[wt] = fid
        subs = sfplugin.edit(kywd[2], {b"EDID": sfplugin.zs(type_keyword_edid(wt))}, drop=(b"FULL", b"DESC"))
        out.append((b"KYWD", kywd[1], subs, fid))
    race_subs, rep = race_with_stances(race[2], keywords, first_person, table_rows=rows, keyword_ids=keyword_ids,
                                       common=common, types=types)
    fp_ents, fp_unres = first_person_stance_entries(parse_table(table_text), keyword_ids, keywords) \
        if table_text else ([], set())
    if fp_ents:
        fp = []
        for e in fp_ents:
            fp += subgraph.build(e)
        at = next(i for i, (s_, _d) in enumerate(race_subs) if s_ in subgraph.FIELDS)
        race_subs = list(race_subs[:at]) + fp + list(race_subs[at:])           # one keyword more than vanilla: first
    rep["first_person_stances"] = {
        s: {"folder": stance_folder(s, first_person=True),
            "entries": sum(1 for e in fp_ents if e["paths"][0] == stance_folder(s, first_person=True))}
        for s in keywords if s in FIRST_PERSON_STANCES and table_text}
    rep["first_person_unresolved_keywords"] = sorted(fp_unres)
    rep["furniture"] = {}
    if furniture_sets:
        all_rows = parse_table(table_text) if table_text else []
        vanilla_entries = subgraph.parse(race[2])
        furn = []
        for j, (st, vanilla, folder) in enumerate(furniture_sets):
            fid = sfplugin.new_form_id(FURN_INDEX + j)
            subs = sfplugin.edit(kywd[2], {b"EDID": sfplugin.zs(furniture_keyword_edid(st))}, drop=(b"FULL", b"DESC"))
            out.append((b"KYWD", kywd[1], subs, fid))
            ents, used, unres = furniture_entries(vanilla_entries, all_rows, keyword_ids, fid, vanilla, folder)
            for e in ents:
                furn += subgraph.build(e)
            rep["furniture"][st] = {"keyword": furniture_keyword_edid(st), "form": f"{fid:08X}", "folder": folder,
                                    "vanilla_keywords": list(vanilla), "entries": used,
                                    "unresolved_keywords": sorted(unres)}
        at = next(i for i, (s_, _d) in enumerate(race_subs) if s_ in subgraph.FIELDS)
        race_subs = list(race_subs[:at]) + furn + list(race_subs[at:])        # one keyword more: first
    rep["magic"] = {}
    if magic_hands:
        if not table_text:
            raise SystemExit("spell weapons need the generated table (its AnimUnarmed rows); --no-magic without it")
        all_rows = parse_table(table_text)
        weaps = sorted((r for r in recs if r[0] == b"WEAP"
                        and keyword_ids.get(MAGIC_TEMPLATE_KEYWORD.lower()) in sfplugin.keywords(r[2])),
                       key=lambda r: sfplugin.edid(r[2]))
        if not weaps:
            raise SystemExit(f"no vanilla WEAP with {MAGIC_TEMPLATE_KEYWORD} to copy for the spell weapons")
        mag = []
        slots = {sfplugin.edid(r[2]): r[3] for r in recs if r[0] == b"EQUP"}
        for hand in magic_hands:
            slot = list(MAGIC_WEAPON_NAMES).index(hand)      # fixed per hand
            kid = sfplugin.new_form_id(MAGIC_INDEX + slot)
            subs = sfplugin.edit(kywd[2], {b"EDID": sfplugin.zs(magic_keyword_edid(hand))}, drop=(b"FULL", b"DESC"))
            out.append((b"KYWD", kywd[1], subs, kid))
            ents, unres = magic_entries(all_rows, keyword_ids, kid, magic_folder(hand),
                                        magic_folder(hand, first_person=True))
            for e in ents:
                mag += subgraph.build(e)
            wid = sfplugin.new_form_id(MAGIC_INDEX + len(MAGIC_WEAPON_NAMES) + slot)
            wslot = MAGIC_WEAPON_SLOTS.get(hand)
            if wslot is not None and wslot not in slots:
                raise SystemExit(f"equip slot {wslot} not in Starfield.esm")
            out.append((b"WEAP", weaps[0][1], magic_weapon(weaps[0][2], keyword_ids, kid, magic_weapon_edid(hand),
                                                           MAGIC_WEAPON_NAMES[hand],
                                                           slots[wslot] if wslot else None), wid))
            spell = next((r for r in recs if r[0] == b"SPEL" and r[3] == MAGIC_TEST_SPELL), None)
            test = None
            if spell is not None and MAGIC_TEST_SLOTS[hand] in slots:
                sid = sfplugin.new_form_id(MAGIC_INDEX + 2 * len(MAGIC_WEAPON_NAMES) + slot)
                out.append((b"SPEL", spell[1], magic_test_spell(spell[2], slots[MAGIC_TEST_SLOTS[hand]],
                                                                magic_test_spell_edid(hand),
                                                                f"Solar Flare ({hand.lower()} hand test)"), sid))
                test = {"spell": magic_test_spell_edid(hand), "form": f"{sid:08X}", "slot": MAGIC_TEST_SLOTS[hand],
                        "copy_of": sfplugin.edid(spell[2])}
            rep["magic"][hand] = {"keyword": magic_keyword_edid(hand), "keyword_form": f"{kid:08X}",
                                  "test_spell": test,
                                  "weapon": magic_weapon_edid(hand), "weapon_form": f"{wid:08X}",
                                  "weapon_slot": wslot or "the template's",
                                  "copy_of": sfplugin.edid(weaps[0][2]), "folder": magic_folder(hand),
                                  "first_person_folder": magic_folder(hand, first_person=True),
                                  "entries": len(ents), "unresolved_keywords": sorted(unres)}
        at = next(i for i, (s_, _d) in enumerate(race_subs) if s_ in subgraph.FIELDS)
        race_subs = list(race_subs[:at]) + mag + list(race_subs[at:])         # one keyword more: first
    out.append((b"RACE", race[1], race_subs, race[3]))
    rep["props"] = {}
    for j, (edid, vanilla, model) in enumerate(prop_objects):
        src = next((r for r in recs if r[0] == b"ANIO" and sfplugin.edid(r[2]).lower() == vanilla.lower()), None)
        if src is None:
            rep["props"][edid] = f"no vanilla ANIO {vanilla}"
            continue
        fid = sfplugin.new_form_id(PROP_INDEX + j)
        out.append((b"ANIO", src[1], sfplugin.edit(src[2], {b"EDID": sfplugin.zs(edid), b"MODL": sfplugin.zs(model)}),
                    fid))
        rep["props"][edid] = {"form": f"{fid:08X}", "copy_of": vanilla, "model": model}
    rep["keywords"] = {keyword_edid(s): f"{fid:08X}" for s, fid in keywords.items()}
    rep["type_keywords"] = {type_keyword_edid(t): f"{fid:08X}" for t, fid in types.items()}
    rep["type_folders"] = {t: type_folder(t) for t in types}
    rep["folders"] = {s: stance_folder(s) for s in stances}
    rep["race"] = f"{race[3]:08X}"
    return sfplugin.build(out, info, author="Skyrim2Starfield stances"), rep


def read_table(data_dir: str):
    """The game's generated HumanRace table from the Data folder's archives (last archive wins), or None."""
    from fo4sf import ba2
    found = None
    for fn in sorted(os.listdir(data_dir), key=str.lower):
        if not fn.lower().endswith(".ba2") or "texture" in fn.lower():
            continue
        try:
            arc = ba2.Ba2(os.path.join(data_dir, fn))
        except Exception:                               # noqa: BLE001
            continue
        i = arc.find(GENERATED_TABLE)
        if i is not None:
            found = arc.read(i).decode("utf-8", "replace")
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starfield", required=True, help="Starfield install folder (reads Data\\Starfield.esm)")
    ap.add_argument("--out", required=True, help="mod folder (MO2): gets S2SStances.esm and stance_plugin.json")
    ap.add_argument("--first-person", action="store_true", help="first-person melee entries too (esm fallback only)")
    ap.add_argument("--table", help="a GeneratedSubgraphData humanrace.txt to use instead of the one in the archives")
    ap.add_argument("--no-table", action="store_true", help="copy the esm's melee entries (the first version)")
    ap.add_argument("--no-dual", action="store_true", help="no Dual stance (S2S_StanceDual, s2s_stances\\dual)")
    ap.add_argument("--no-types", action="store_true",
                    help="no weapon-type keywords / entries (S2S_Anim<Type>, s2s_types\\<type>)")
    ap.add_argument("--no-furniture", action="store_true",
                    help="no Skyrim furniture-animation keywords / entries (FURNITURE_SETS)")
    ap.add_argument("--no-magic", action="store_true",
                    help="no spell weapons (S2S_AnimMagic<Hand> keywords, entries and S2S_SpellWeapon<Hand>)")
    ap.add_argument("--no-common", action="store_true",
                    help="no shared s2s_stances\\common folder (and no neutral entries)")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    if out.lower().startswith(os.path.abspath(REPO).lower()):
        sys.exit("--out must be outside the repository")
    esm = os.path.join(a.starfield, "Data", "Starfield.esm")
    if not os.path.isfile(esm):
        esm = os.path.join(a.starfield, "Starfield.esm")
    table = None
    if not a.no_table:
        if a.table:
            with open(a.table, "rb") as fh:
                table = fh.read().decode("utf-8", "replace")
        else:
            table = read_table(os.path.dirname(esm))
            if table is None:
                print(f"{GENERATED_TABLE} not found in the archives: falling back to the esm's melee entries")
    strings = load_lstrings(os.path.dirname(esm))
    if not strings:
        sys.exit("no Starfield string tables found (Data\\Strings or the localization archives): the HumanRace "
                 "override would garble the looks menu's names")
    data, rep = build(esm, stances=STANCES if a.no_dual else STANCES_DUAL, first_person=a.first_person,
                      table_text=table, common=not a.no_common, weapon_types=() if a.no_types else WEAPON_TYPES,
                      furniture_sets=() if a.no_furniture else FURNITURE_SETS, strings=strings,
                      magic_hands=() if a.no_magic or table is None else MAGIC_HANDS)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, PLUGIN), "wb") as fh:
        fh.write(data)
    with open(os.path.join(out, "stance_plugin.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    print(f"{PLUGIN}: {len(rep['keywords'])} keywords, {rep['added_entries']} animation entries added to HumanRace "
          f"({rep['melee_entries']} {rep['source']} x {len(rep['keywords'])} stances)")
    if rep.get("common_folder"):
        print(f"  shared folder {rep['common_folder']}: after each stance folder, and first in "
              f"{rep['neutral_entries']} neutral entries")
    if rep.get("type_keywords"):
        print(f"  weapon types: {', '.join(rep['type_keywords'])} ({rep['type_entries']} entries, folders under "
              f"{TYPE_ROOT})")
    if rep.get("unresolved_keywords"):
        print(f"  rows skipped, keywords not in Starfield.esm: {', '.join(rep['unresolved_keywords'])}")
    for st, f in rep.get("furniture", {}).items():
        print(f"  furniture {st}: {f['keyword']} ({f['form']}), {f['entries']} entries with {f['folder']} first"
              + (f"; rows skipped (keywords not in Starfield.esm): {f['unresolved_keywords']}"
                 if f["unresolved_keywords"] else ""))
    for hand, m in rep.get("magic", {}).items():
        print(f"  spell weapon {hand}: {m['weapon']} ({m['weapon_form']}, a copy of {m['copy_of']}), keyword "
              f"{m['keyword']} ({m['keyword_form']}), {m['entries']} entries with {m['folder']} first")
    for f in rep["melee_first_folders"]:
        print(f"  melee entry folder: {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
