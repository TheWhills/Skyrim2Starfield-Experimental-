"""Creature profiles: what one Skyrim creature needs to become a Starfield creature, as data, so the build
(scripts/npc/creature_build.py) runs the same steps for every creature (docs/npc/creatures.md, "Profiles").

A **template** is the vanilla Starfield creature race whose graph, skeleton shell and records ours copy (CritterRace for
the chicken, QuadrupedARace for four-legged animals). Its paths and settings are verified facts about the game, so they
live here in code. A **profile** is one Skyrim creature (scripts/npc/creatures/<name>.json): its Skyrim race and files,
the template it goes on, and which Skyrim clip plays each of the template's descriptors. Profiles are data, so adding a
creature is adding a file.

For converting many creatures at once:
* every profile has a fixed form_slot: its four records in S2SCreatures.esm are objects 4*slot .. 4*slot+3, so FormIDs
  stay the same however many creatures are built together (the chicken, slot 0, keeps 0x800-0x803), and all of them
  go in one plugin (their animation tables are written with it, creature_tables.py);
* clip candidates: each descriptor lists Skyrim clip names in order of preference and the first one the creature has
  wins, so a template's shared defaults (template_clips) cover the common Skyrim names (MT_Idle, WalkForward,
  TurnCannedL90 ...) and a profile only adds what differs;
* Skyrim paths a profile leaves out are filled from the Skyrim RACE record (resolve_skyrim).
"""
import json
import os
import posixpath
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

RECORDS_PER_CREATURE = 4            # race, skin, skin addon, NPC (creature_race.build_plugin)
STYLE_OBJECTS = 0x400               # a creature's own combat style is object STYLE_OBJECTS + form_slot, past the slots
MOVEMENT_OBJECTS = 0x600            # its own movement types: MOVEMENT_OBJECTS + form_slot * MOVEMENT_PER_CREATURE ...
MOVEMENT_PER_CREATURE = 2           # (walking, flying: Skyrim's dragons have Dragon_Default_MT and Dragon_Flying_MT)
IDLE_OBJECTS = 0x800                # its flight idles (Skyrim's idle trees): IDLE_OBJECTS + form_slot * IDLES_PER_CREATURE ...
IDLES_PER_CREATURE = 0x40
# NPC_ AIDT bytes (7 in Starfield): supported hypothesis, the FO4 order read against Starfield.esm (2026-11-30):
# Traits_Critter_Trilobite 00 00 32 03 00 01 00 (unaggressive), a PCM predator 01 04 32 03 00 01 00 (aggressive,
# foolhardy), aggro turrets 02 .. (very aggressive); energy 0x32 = 50 and morality 3 everywhere.
AI_FIELDS = {"aggression": 0, "confidence": 1, "energy": 2, "morality": 3, "mood": 4, "assistance": 5}


@dataclass(frozen=True)
class Wild:
    """What makes a Starfield NPC behave like one of the planets' animals, by EditorID in Starfield.esm. The NPCs we
    copy (Traits_Critter_Trilobite, the Bat's audio template) have none of it. Read from the 946 PCM_ animals and the
    CCT_ templates they use, 2026-12-14 (docs/npc/creatures.md, "behaving like a wild animal")."""
    keyword: str                     # the CCT_ packages that let an animal roam ask for it (HasKeyword)
    style: Optional[str] = None      # CSTY, ZNAM: how it fights
    reaction: Optional[str] = None   # the NPC_ whose reaction radii (RDSA) it gets: at which distance it warns, flees


# the templates whose PitchUp / PitchDown turn COM by 90 degrees (creature.FLYER_PITCH; SwimmerA's bend its spine)
PITCHING_FLYERS = ("flyera", "mantaa")

# every animal: the combat packages (ECOR) and default packages (DPLT) of all PCM_ animals, and their class (CNAM)
WILD_COMBAT, WILD_DEFAULT = "DefaultCombatMasterPackageList", "DefaultMasterPackageList_Creature"
WILD_CLASS = "GenericCombatant"
_CHARGE = "cs_CCT_Flanking_Offensive"                # PCM_Eta-Cassiopeia_Cassiopeia-I_Predator01: charged in game
WILD: Dict[str, Wild] = {
    "predator": Wild("ActorTypePredator", _CHARGE),  # hostile through its factions, as that animal: no radii there
    "territorial": Wild("ActorTypePrey", _CHARGE, "CCT_Template_ReactionRadius_Prey_Territorial_NoAppearanceData"),
    "prey": Wild("ActorTypePrey", None, "CCT_Template_ReactionRadius_Prey_AlwaysFlee_NoAppearanceData"),
    "tame": Wild("ActorTypePrey"),                   # cows, chickens, horses: no radius in Skyrim, so none here
    "neutral": Wild("ActorTypePrey", _CHARGE),
}


@dataclass(frozen=True)
class Template:
    """A vanilla Starfield creature race ours copy. Paths are archive keys (lower case, forward slashes)."""
    key: str
    race: str                        # its RACE EditorID
    root_node: str                   # the skeleton.nif shell's root node (<Name>_mrRigRoot)
    skeleton: str                    # the skeleton.nif shell
    rig: str                         # the .rig (lends its rig package: Root / COM keys, precision)
    anims: str                       # the default animation folder (descriptors .afx + clips .af)
    model: str                       # the body model of its skin's addon (MOD2): our body goes at this path, and its
                                     # ragdoll is the template for ours
    plugin_prefix: str               # its folder as the race / addon records write it (Actors\\Critter)
    npc: int                         # the NPC_ copied for our creature (RNAM / WNAM are pointed at our race / skin)
    body_level: int                  # rig animation-LOD level of the body bones (creature.rig_fields)
    test_npc: Optional[int] = None   # a vanilla NPC of this race to placeatme when our files replace the template's
    idle: str = "idle"               # the descriptor whose clip fills descriptors without one (--own-race)
    notes: str = ""
    graph_chain: Tuple[str, ...] = ()  # the race's graphs from NAM6 down, copied by --own-graph (graph_fork)
    in_place: bool = False           # its clips never carry the body along (FlyerA: 37 of 38, only the power attack):
                                     # the movement type moves the creature, so ours keep only their turns
    wrapper: str = ""                # a vanilla wrapping graph on the same root, cloned by --own-graph NAME=wrap(-copy)


TEMPLATES: Dict[str, Template] = {t.key: t for t in (
    # verified in game on the chicken (docs/npc/creatures.md, 2026-11-17)
    Template("critter", "CritterRace", "Critter_mrRigRoot",
             "meshes/actors/critter/characterassets/skeleton.nif",
             "meshes/actors/critter/characterassets/skeleton.rig",
             "meshes/actors/critter/animations/",
             "meshes/actors/critter/mesh/critter_trilobite/critter_trilobite.nif",
             "Actors\\Critter", 0x2C180F, body_level=2, test_npc=0x2C180F,
             # NAM6 Critter_Root -> swap graph Critter_NonStrafing.agx (also the race's SGNM) -> graph ref
             # Critter_NonStrafing_Pathing -> Critter_NonStrafing_IdleLocomotion (walk / jog / run tags), 2026-11-30
             graph_chain=("Critter_Root", "Critter_NonStrafing", "Critter_NonStrafing_Pathing",
                          "Critter_NonStrafing_IdleLocomotion"),
             # FloaterARace: NAM6 Critter_Root, SGNM Critter_Wrapping_FloaterA (graph ref Critter_Strafing, Wrapped
             # Graph True, two variable assignments, merged), 2026-12-03
             wrapper="Critter_Wrapping_FloaterA"),
    # read from the game files (2026-11-30, Claude's probe on the owner's install), not yet tested in game: shell
    # QuadrupedA_mrRigRoot > Root > COM plus CharacterBumper / AlwaysOnCharacterBumper / CharacterController; rig 73 bones
    # (Root 5, COM 4, spine and legs 4, then 3 to 0); 159 descriptors under Relaxed_ / Ready_ prefixes; RACE WNAM skin
    # Skin_QuadrupedA_AkilaApex -> AA_QuadrupedA_AkilaApex (5 skinned shapes, a 31-body ragdoll). Starfield.esm has no
    # plain QuadrupedA NPC (only a templated quest one), so the trilobite's Traits NPC is borrowed and rebound.
    Template("quadrupeda", "QuadrupedARace", "QuadrupedA_mrRigRoot",
             "meshes/actors/quadrupeda/characterassets/skeleton.nif",
             "meshes/actors/quadrupeda/characterassets/skeleton.rig",
             "meshes/actors/quadrupeda/animations/",
             "meshes/actors/quadrupeda/mesh/quadrupeda_akilaapex/quadrupeda_akilaapex.nif",
             "Actors\\QuadrupedA", 0x2C180F, body_level=4,
             # NAM6 Creature_Root -> SGNM Creature_NonStrafing (twice, beside Furniture) -> graph ref
             # Creature_NonStrafing_Pathing -> Creature_NonStrafing_IdleLocomotion, 2026-12-07 (Starfield.esm,
             # Starfield - Animations.ba2)
             graph_chain=("Creature_Root", "Creature_NonStrafing", "Creature_NonStrafing_Pathing",
                          "Creature_NonStrafing_IdleLocomotion"),
             # SwimmerARace: NAM6 Creature_Root, SGNM Creature_Wrapping_SwimmerA (graph ref Creature_Flying, Wrapped
             # Graph True, two variable assignments, merged), 2026-12-07
             wrapper="Creature_Wrapping_SwimmerA",
             notes="NPC borrowed from CritterRace (Traits_Critter_Trilobite); no vanilla QuadrupedA NPC to place, so "
                   "only --own-race is tested this way"),
    # dragon-flight gate 2 (2026-12-08, owner: "Yes, start gate 2"): the flying template. Read from the game files
    # (creature_probe --sf-race FlyerARace / --rig, Starfield.esm + Animations.ba2), not yet tested in game: shell
    # FlyerA_mrRigRoot > Root > COM plus the three bumper / controller nodes; rig 75 records (Root 5, COM 4, spine,
    # wings, legs and tail 4, head and feathers 3); 38 descriptors (Idle, Walk / Run four ways with starts,
    # SoarForward, PitchUp / PitchDown, TurnLeft / TurnRight, LeanRight, melee, staggers, deaths, getups) plus the
    # perch furniture (EnterFromStand / Idle / ExitToStand); one movement type FlyerA_Default_MT for walk and fly;
    # RACE WNAM Skin_FlyerA_Cassowary -> AA_FlyerA_Cassowary. Its 14 NPC_ are audio templates; the Bat's is borrowed
    # (a real FlyerA NPC, unlike the trilobite, so the flying AI keeps a flyer's combat style).
    Template("flyera", "FlyerARace", "FlyerA_mrRigRoot",
             "meshes/actors/flyera/characterassets/skeleton.nif",
             "meshes/actors/flyera/characterassets/skeleton.rig",
             "meshes/actors/flyera/animations/",
             "meshes/actors/flyera/mesh/flyera_cassowary/flyera_cassowary.nif",
             "Actors\\FlyerA", 0x229011, body_level=4,
             # NAM6 Creature_Root -> SGNM Creature_Flying (beside Furniture) -> Creature_Flying_Walk and the shared
             # Creature_* action graphs, 2026-12-08
             graph_chain=("Creature_Root", "Creature_Flying"), in_place=True,
             notes="NPC borrowed from AudioTemplate_Creature_FlyerA_Bat (0x229011)"),
)}


# Shared Skyrim clip names per template descriptor, in order of preference. A profile's own "clips" come first; these
# fill the descriptors it does not name. The names are Skyrim's common creature clip names (TES5 creature folders
# share them: MT_Idle, WalkForward, RunForward, TurnCannedL90 ...); a creature without the clip just leaves the
# descriptor out.
TEMPLATE_CLIPS: Dict[str, List[Tuple[str, List[str]]]] = {
    "critter": [],                   # the chicken's own map is in its profile (the first, hand-checked mapping)
    "quadrupeda": [
        ("idle", ["MT_Idle"]), ("relaxed_idle", ["MT_Idle"]), ("relaxed_idle_pose", ["MT_Idle"]),
        ("ready_idle", ["CombatIdle", "MT_Idle"]), ("ready_idle_pose", ["CombatIdle", "MT_Idle"]),
        ("walkforward", ["WalkForward"]), ("walkbackward", ["WalkBackward"]),
        ("jogforward", ["TrotForward", "RunForward"]), ("runforward", ["RunForward"]), ("sprint", ["RunForward"]),
        ("walkforward_turnleft", ["WalkForwardL"]), ("walkforward_turnlefttight", ["WalkForwardL"]),
        ("walkforward_turnright", ["WalkForwardR"]), ("walkforward_turnrighttight", ["WalkForwardR"]),
        ("relaxed_turninplace_left30", ["TurnCannedL90"]), ("relaxed_turninplace_left90", ["TurnCannedL90"]),
        ("relaxed_turninplace_left180", ["TurnCannedL180"]), ("relaxed_turninplace_right30", ["TurnCannedR90"]),
        ("relaxed_turninplace_right90", ["TurnCannedR90"]), ("relaxed_turninplace_right180", ["TurnCannedR180"]),
        ("ready_turninplace_left30", ["TurnCannedL90"]), ("ready_turninplace_left90", ["TurnCannedL90"]),
        ("ready_turninplace_left180", ["TurnCannedL180"]), ("ready_turninplace_right30", ["TurnCannedR90"]),
        ("ready_turninplace_right90", ["TurnCannedR90"]), ("ready_turninplace_right180", ["TurnCannedR180"]),
        ("rundeparture_left180", ["TurnCannedL180Flee", "TurnCannedFleeL180"]),
        ("rundeparture_right180", ["TurnCannedR180Flee", "TurnCannedFleeR180"]),
        ("death_backward01", ["Death"]), ("death_backward02", ["Death"]), ("death_backward03", ["Death"]),
        ("death_forward01", ["Death"]), ("death_left01", ["Death"]), ("death_right01", ["Death"]),
        ("death_moving_forward01", ["Death"]), ("death_runningforward01", ["Death"]),
        ("staggerbackwardlarge", ["StaggerBackLarge"]), ("staggerbackwardmedium", ["StaggerBackSmall"]),
        ("staggerbackwardsmall", ["StaggerBackSmall"]), ("staggerforward", ["StaggerForward"]),
        ("recoil01", ["Recoil"]), ("recoil02", ["Recoil"]),
        ("flinch_head01", ["Recoil"]), ("flinch_torso01", ["Recoil"]),
        ("getup_left", ["GetUpLeft"]), ("getup_right", ["GetUpRight"]),
        ("threat_intimidate01", ["AggroWarning1"]), ("threat_assess01", ["AggroWarning2", "AggroWarning1"]),
        ("meleeattack_bite01", ["Attack1"]), ("meleeattack_bite02", ["Attack2", "Attack1"]),
        ("meleeattackpower01", ["AttackPowerStanding"]), ("meleeattackpower_bite01", ["AttackPowerForward"]),
        # QuadrupedARace's attack data names claw, head, tail and turning attacks too (21 ATKE, 2026-11-30): a creature
        # without such clips bites instead (left to the idle, the attack stood still for 4 s, its hit mid-idle)
        ("meleeattack_claw01", ["Attack1"]), ("meleeattack_claw02", ["Attack2", "Attack1"]),
        ("meleeattack_head01", ["Attack1"]), ("meleeattack_head02", ["Attack2", "Attack1"]),
        ("meleeattack_tail01", ["Attack2", "Attack1"]), ("meleeattack_tail02", ["Attack1"]),
        ("meleeattack_left90", ["Attack1"]), ("meleeattack_right90", ["Attack1"]),
        ("meleeattack_left180", ["Attack2", "Attack1"]), ("meleeattack_right180", ["Attack2", "Attack1"]),
        ("meleeattackpower_claw01", ["AttackPowerStanding"]), ("meleeattackpower_head01", ["AttackPowerStanding"]),
        ("meleeattackpower_tail01", ["AttackPowerStanding"]),
    ],
}


@dataclass
class Profile:
    name: str                        # lower-case key, also the file name
    display: str                     # FULL name and folder name (Actors\\S2S\\<display>)
    template: str
    form_slot: int
    skyrim: Dict[str, str] = field(default_factory=dict)   # race, folder, project, skeleton, skeleton_nif, model, com
    clips: List[Tuple[str, List[str]]] = field(default_factory=list)
    mirrored: List[Tuple[str, str]] = field(default_factory=list)    # (right descriptor, left descriptor)
    deaths: List[Tuple[str, int]] = field(default_factory=list)      # synthesised fall-overs (creature.death_clip)
    death_droop: List[Tuple[str, float]] = field(default_factory=list)
    # how high COM lies after a synthesised death: metres, "auto" (half the body's width at COM), None = the chicken's
    death_lie_m: object = None
    ragdoll_kg: Optional[float] = None    # total ragdoll mass; None keeps Skyrim's
    template_clips: bool = True      # add TEMPLATE_CLIPS after the profile's own
    ai: Dict[str, int] = field(default_factory=dict)       # AIDT fields set on the NPC (AI_FIELDS); others kept
    factions: Optional[List[str]] = None  # Starfield FACT EditorIDs replacing the NPC's; None keeps the borrowed ones
    # clips under tags of our own, no vanilla descriptor of the template has: (tag, vanilla descriptor whose .afx is
    # copied under the tag, Skyrim clip); only a graph of ours plays them (rig_graph), and the CK does not index them
    # (scripts/npc/animinfo_add_clips.py adds their table lines). The descriptor is the template's ("idle"), or
    # another creature's as "<folder>/<stem>" ("mantaa/turninplace_left90": its timing rescaled, its sounds dropped)
    own_clips: List[Tuple[str, str, str]] = field(default_factory=list)
    # own clips whose Root turn is scaled to these degrees at their end ({tag: degrees}, rootmotion.scale_turn)
    own_turns: Dict[str, float] = field(default_factory=dict)
    # a combat style of its own: {"template": Starfield CSTY EditorID, "skyrim": Skyrim CSTY EditorID}, the template
    # with Skyrim's flight section (creature_race.combat_style); empty keeps the copied NPC's (FlyerA's have none)
    combat_style: Dict[str, str] = field(default_factory=dict)
    # a kind of WILD: the NPC gets that animal's packages, fighting style and reaction radii; "" leaves the copied NPC's
    wild: str = ""
    # a branch of our own behind the template graph's rig switch (graph_fork.add_rig_input, flight_graph):
    # {"graph": vanilla graph, "name": our copy, "bank_blend" / "pitch_blend": node paths, "flight": {tag: sets}}
    rig_graph: Dict = field(default_factory=dict)
    # a breath (Skyrim's dragon shout) as Starfield's ranged mouth attack, BREATH_KEYS (creature_build.breath_clip,
    # creature_race.set_ranged); empty: none
    breath: Dict = field(default_factory=dict)
    # size: the box of Skyrim's own skeleton (its BSBound) instead of the template's, in the shell and the NPC's OBND
    own_bounds: bool = False
    generated: bool = False          # made by scripts/npc/creature_auto.py: left / right bones paired by position
    # template turn slots whose clip is scaled to these degrees ({descriptor: degrees}, rootmotion.scale_turn): one 90
    # degree clip fills the 30, 90 and 180 slots
    turns: Dict[str, float] = field(default_factory=dict)
    height: float = 1.0              # the Skyrim race's height factor (RACE DATA), set on ours (DAT2)
    notes: str = ""

    @property
    def edid_prefix(self) -> str:
        return "S2S_" + self.display.replace(" ", "")

    @property
    def plugin_folder(self) -> str:
        """Our folder as records write it (Actors\\S2S\\Chicken)."""
        return "Actors\\S2S\\" + self.display.replace(" ", "")

    def own_prefix(self) -> Tuple[str, str]:
        """(template folder, ours) as archive keys: meshes/actors/critter/ -> meshes/actors/s2s/chicken/."""
        t = TEMPLATES[self.template]
        old = "meshes/" + t.plugin_prefix.replace("\\", "/").lower() + "/"
        new = "meshes/" + self.plugin_folder.replace("\\", "/").lower() + "/"
        return old, new

    def form_objects(self) -> List[int]:
        """This creature's object indices in S2SCreatures.esm (race, skin, addon, NPC)."""
        return [self.form_slot * RECORDS_PER_CREATURE + k for k in range(RECORDS_PER_CREATURE)]

    def movement_objects(self) -> List[int]:
        """The object indices of this creature's own movement types."""
        return [MOVEMENT_OBJECTS + self.form_slot * MOVEMENT_PER_CREATURE + k for k in range(MOVEMENT_PER_CREATURE)]

    def style_object(self) -> int:
        """The object index of this creature's own combat style."""
        return STYLE_OBJECTS + self.form_slot

    def table_tags(self) -> List[str]:
        """Tags of ours the animation tables must list although no template descriptor names them."""
        return [t for t, _l, _c in self.own_clips] + ([self.breath["tag"]] if self.breath else [])

    def clip_plan_entries(self) -> List[Tuple[str, List[str]]]:
        """(descriptor, [Skyrim clip candidates]) for every descriptor: the profile's own, then the template's for the
        descriptors the profile leaves out (when template_clips)."""
        out = [(d, list(c)) for d, c in self.clips]
        have = {d for d, _c in out}
        if self.template_clips:
            out += [(d, list(c)) for d, c in TEMPLATE_CLIPS.get(self.template, []) if d not in have]
        return out


# breath: tag / like (descriptor of a vanilla ranged clip, "<folder>/<stem>") / inhale / exhale / base (Skyrim clips:
# the shout's two halves, the flight cycle whose mean neck pose the layer replaces) / slot (EQUP) / weapon (WEAP) /
# ammo (AMMO) required; ranged_style (a Starfield CSTY whose CSRA / CSLR the creature's style takes), fire_event (the
# exhale's annotation that casts, default Voice_SpellFire_Event), stream_s / every_s (how long the flame lasts and how
# often the weapon fires in it), melee (false: the race keeps no melee attacks) optional.
BREATH_KEYS = {"tag", "like", "inhale", "exhale", "base", "slot", "weapon", "ammo", "ranged_style", "fire_event",
               "stream_s", "every_s", "melee", "weights_style", "notes"}
BREATH_NEEDS = ("tag", "like", "inhale", "exhale", "base", "slot", "weapon", "ammo")


def breath_spec(d: Dict, name: str = "") -> Dict:
    """The breath entry checked and normalised ({} when absent): FormIDs as ints, defaults filled."""
    if not d:
        return {}
    bad = sorted(set(d) - BREATH_KEYS)
    missing = [k for k in BREATH_NEEDS if not d.get(k)]
    if bad or missing:
        raise ValueError(f"{name}: breath keys unknown {bad} / missing {missing}")
    if d["like"].count("/") != 1:
        raise ValueError(f"{name}: breath like {d['like']!r} is not <folder>/<stem>")
    out = dict(d)
    for k in ("slot", "weapon", "ammo"):
        try:
            out[k] = int(str(d[k]), 16)
        except ValueError:
            raise ValueError(f"{name}: breath {k} {d[k]!r} is not a hex FormID") from None
    for k, dflt in (("stream_s", 0.0), ("every_s", 0.3)):
        v = d.get(k, dflt)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 or (k == "every_s" and v <= 0):
            raise ValueError(f"{name}: breath {k} {v!r} is not seconds")
        out[k] = float(v)
    out["fire_event"] = d.get("fire_event") or "Voice_SpellFire_Event"
    out["melee"] = bool(d.get("melee", True))
    out["like"] = d["like"].lower()
    return out


def _pairs(v, kind=str):
    return [(a, kind(b)) for a, b in (v or [])]


def from_dict(d: Dict) -> Profile:
    """A Profile from its JSON form; raises ValueError on an unknown template or a malformed clip entry."""
    if d.get("template") not in TEMPLATES:
        raise ValueError(f"{d.get('name')}: unknown template {d.get('template')!r} (have {sorted(TEMPLATES)})")
    clips = []
    for e in d.get("clips", []):
        if len(e) != 2:
            raise ValueError(f"{d.get('name')}: clip entry {e!r} is not [descriptor, clip or [clips]]")
        desc, cand = e
        clips.append((desc.lower(), [cand] if isinstance(cand, str) else list(cand)))
    ai = {k.lower(): int(v) for k, v in (d.get("ai") or {}).items()}
    bad = sorted(set(ai) - set(AI_FIELDS)) + [k for k, v in ai.items() if not 0 <= v <= 255]
    if bad:
        raise ValueError(f"{d.get('name')}: ai fields {bad} (have {sorted(AI_FIELDS)}, 0-255)")
    factions = d.get("factions")
    own_clips = []
    for e in d.get("own_clips", []):
        if len(e) != 3 or not all(isinstance(x, str) and x for x in e):
            raise ValueError(f"{d.get('name')}: own clip {e!r} is not [tag, vanilla descriptor, Skyrim clip]")
        own_clips.append((e[0], e[1].lower(), e[2]))
    tags = [t.lower() for t, _l, _c in own_clips]
    if len(set(tags)) != len(tags):
        raise ValueError(f"{d.get('name')}: an own clip tag is given twice")
    style = dict(d.get("combat_style") or {})
    if style and (set(style) != {"template", "skyrim"} or not all(isinstance(v, str) and v for v in style.values())):
        raise ValueError(f"{d.get('name')}: combat_style is not {{\"template\": CSTY, \"skyrim\": CSTY}}")
    wild = d.get("wild") or ""
    if wild and wild not in WILD:
        raise ValueError(f"{d.get('name')}: wild {wild!r} is none of {sorted(WILD)}")
    own_turns = {}
    for tag, deg in (d.get("own_turns") or {}).items():
        if tag.lower() not in tags:
            raise ValueError(f"{d.get('name')}: own_turns {tag} is not an own clip")
        if isinstance(deg, bool) or not isinstance(deg, (int, float)) or not 0 < abs(deg) <= 360:
            raise ValueError(f"{d.get('name')}: own_turns {tag} is not degrees (0 < |deg| <= 360)")
        own_turns[tag] = float(deg)
    for _t, like, _c in own_clips:
        if like.count("/") > 1 or like.startswith("/") or like.endswith("/"):
            raise ValueError(f"{d.get('name')}: own clip descriptor {like!r} is not <stem> or <folder>/<stem>")
    rig_graph = dict(d.get("rig_graph") or {})
    if rig_graph:
        need = ["graph"] + (["bank_blend", "pitch_blend"] if rig_graph.get("flight") else [])
        missing = [k for k in need if not rig_graph.get(k)]
        if missing:
            raise ValueError(f"{d.get('name')}: rig_graph lacks {missing}")
        known = set(tags) | {c[0].lower() for c in clips}
        for tag, bl in (rig_graph.get("blends") or {}).items():
            if not isinstance(bl, dict) or not bl.get("blend") or not bl.get("tags"):
                raise ValueError(f"{d.get('name')}: rig_graph blend {tag} is not {{\"blend\": path, \"tags\": [...]}}")
        st = rig_graph.get("states")
        if st is not None and (not isinstance(st, dict) or not st.get("switch") or not st.get("inputs")
                               or st.get("default") not in st["inputs"]
                               or set(st["inputs"].values()) - {"hover", "flight"}):
            raise ValueError(f"{d.get('name')}: rig_graph states is not {{\"switch\": path, \"default\": input, "
                             "\"inputs\": {input: hover / flight}}")
        played = [t for sets in (rig_graph.get("flight") or {}).values() for s in sets for t in s]
        played += [t for bl in (rig_graph.get("blends") or {}).values() for t in bl["tags"]]
        unknown = sorted({t for t in played if t.lower() not in known})
        if unknown:
            raise ValueError(f"{d.get('name')}: rig_graph plays {unknown}, neither an own clip nor a mapped descriptor")
    height = d.get("height", 1.0)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or not 0.05 <= height <= 20:
        raise ValueError(f"{d.get('name')}: height {height!r} is not a factor between 0.05 and 20")
    lie = d.get("death_lie_m")
    if not (lie is None or lie == "auto" or (isinstance(lie, (int, float)) and not isinstance(lie, bool) and lie > 0)):
        raise ValueError(f"{d.get('name')}: death_lie_m {lie!r} is not metres or \"auto\"")
    return Profile(name=d["name"].lower(), display=d.get("display", d["name"].title()), template=d["template"],
                   form_slot=int(d["form_slot"]), skyrim=dict(d.get("skyrim", {})), clips=clips,
                   mirrored=_pairs(d.get("mirrored")), deaths=_pairs(d.get("deaths"), int),
                   death_droop=_pairs(d.get("death_droop"), float), ragdoll_kg=d.get("ragdoll_kg"),
                   template_clips=bool(d.get("template_clips", True)), ai=ai,
                   factions=None if factions is None else [str(f) for f in factions], own_clips=own_clips,
                   own_turns=own_turns, combat_style=style, wild=wild, rig_graph=rig_graph,
                   breath=breath_spec(d.get("breath") or {}, d.get("name", "")),
                   generated=bool(d.get("generated", False)),
                   own_bounds=bool(d.get("own_bounds", d.get("generated", False))),
                   turns={k.lower(): float(v) for k, v in (d.get("turns") or {}).items()},
                   height=float(height), death_lie_m=lie, notes=d.get("notes", ""))


def load(path: str) -> Profile:
    with open(path, encoding="utf-8") as fh:
        return from_dict(json.load(fh))


def load_dir(folder: str) -> Dict[str, Profile]:
    """{name: Profile} of every *.json in folder; raises ValueError when two share a name or a form slot."""
    out, slots = {}, {}
    for fn in sorted(os.listdir(folder)):
        if not fn.lower().endswith(".json"):
            continue
        p = load(os.path.join(folder, fn))
        if p.name in out:
            raise ValueError(f"two profiles named {p.name}")
        if p.form_slot in slots:
            raise ValueError(f"{p.name} and {slots[p.form_slot]} share form_slot {p.form_slot}")
        out[p.name], slots[p.form_slot] = p, p.name
    return out


# ---- clips ------------------------------------------------------------------------------------------------------

def clip_index(clip_paths: Sequence[str]) -> Dict[str, str]:
    """{file stem, lower case: archive path} of a creature's clips (its character file's list, or its folder's
    .hkx files). The first path of a stem wins."""
    out = {}
    for p in clip_paths:
        stem = posixpath.basename(p.replace("\\", "/")).lower()
        if stem.endswith(".hkx"):
            out.setdefault(stem[:-4], p)
    return out


def pick_clip(index: Dict[str, str], candidates: Sequence[str], creature_suffixes: Sequence[str] = ()) -> Optional[str]:
    """The archive path of the first candidate the creature has. Each candidate is also tried with the creature's
    own suffixes (Skyrim names creature variants WalkForward_Wolf, MT_Idle_Wolf), which win over the plain name."""
    for c in candidates:
        for s in list(creature_suffixes) + [""]:
            hit = index.get((c + s).lower())
            if hit:
                return hit
    return None


def plan_clips(profile: Profile, index: Dict[str, str], sf_names, anims: str):
    """[(descriptor .afx key, Skyrim clip path)] and [missing]: for each descriptor the template's folder has, the
    first candidate the creature has (pick_clip, with the profile's skyrim "suffixes")."""
    suffixes = [s for s in profile.skyrim.get("suffixes", "").split(",") if s]
    plan, missing = [], []
    for desc, cand in profile.clip_plan_entries():
        key = anims + desc + ".afx"
        src = pick_clip(index, cand, suffixes)
        if key not in sf_names:
            missing.append(f"Starfield {key}")
        elif src is None:
            missing.append(f"Skyrim {'/'.join(cand)}.hkx")
        else:
            plan.append((key, src))
    return plan, missing


# ---- the Skyrim side --------------------------------------------------------------------------------------------

def _rel(base_file: str, rel: str) -> str:
    """An archive path (lower case, backslashes) for rel as written inside base_file (relative to its folder)."""
    d = posixpath.dirname(base_file.replace("\\", "/").lower())
    return posixpath.normpath(posixpath.join(d, rel.replace("\\", "/").lower())).replace("/", "\\")


def _meshes(p: str) -> str:
    p = p.replace("/", "\\").lower()
    return p if p.startswith("meshes\\") else "meshes\\" + p


def character_parts(strings: Sequence[str]) -> Dict[str, List[str]]:
    """{rig, behaviors, animations} of a Skyrim character file's strings: skeleton*.hkx is the rig, anything in a
    folder whose name starts with "behaviors" (Behaviors\\, Behaviors Wolf\\) a behaviour, other .hkx clips."""
    out = {"rig": [], "behaviors": [], "animations": []}
    for s in strings:
        low = s.lower().replace("/", "\\")
        if not low.endswith(".hkx"):
            continue
        parts = low.split("\\")
        if "skeleton" in parts[-1]:
            out["rig"].append(s)
        elif any(p.startswith("behaviors") for p in parts[:-1]):
            out["behaviors"].append(s)
        else:
            out["animations"].append(s)
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


def resolve_skyrim(race_subs, armo: Dict[int, list], arma: Dict[int, list], read_strings, have,
                   race_fid: Optional[int] = None) -> Dict:
    """The Skyrim side of a creature from its RACE record: {project, folder, skeleton (the character's rig .hkx),
    skeleton_nif (ANAM), model (the skin's addon MOD2), behaviors [...], clips [...]} (archive paths, lower case,
    backslashes). race_subs: the RACE's (signature, data) list; armo / arma: {FormID: subrecords}; read_strings(path)
    -> the strings of a Havok file or None; have(path) -> whether the archives hold path. Missing parts are left out.
    The model is the skin addon made for this race (race_fid in its RNAM or its additional races, MODL): a skin can
    list addons for several races (Skyrim's chicken skin lists the highland cow's first, 2026-11-30)."""
    import struct
    out: Dict = {}

    def text(d):
        return bytes(d).split(b"\0", 1)[0].decode("latin-1")
    anam = [text(d) for s, d in race_subs if s == b"ANAM" and text(d)]
    if anam:
        out["skeleton_nif"] = _meshes(anam[0])
    # the behaviour project: the race's MODL that is a .hkx (the others are body .egt files). Most are named
    # <X>Project.hkx, seven are not (Spriggan.hkx, SphereCenturion.hkx, 2026-12-14); people's are under Actors\\Character
    proj = next((text(d) for s, d in race_subs if s == b"MODL" and text(d).lower().endswith(".hkx")
                 and "actors\\character\\" not in text(d).lower().replace("/", "\\")), None)
    if proj:
        pp = _meshes(proj)
        out["project"] = posixpath.basename(pp.replace("\\", "/"))[:-4]
        out["folder"] = pp.rsplit("\\", 1)[0] + "\\"
        chars = [s for s in (read_strings(pp) or []) if s.lower().endswith(".hkx")]
        for ch in chars:
            cp = _rel(pp, ch)
            parts = character_parts(read_strings(cp) or [])
            if parts["rig"]:
                out.setdefault("skeleton", _rel(pp, parts["rig"][0]))   # character paths are relative to the project
            out.setdefault("behaviors", []).extend(_rel(pp, b) for b in parts["behaviors"])
            out.setdefault("clips", []).extend(_rel(pp, a) for a in parts["animations"])
    wnam = next((struct.unpack("<I", bytes(d))[0] for s, d in race_subs if s == b"WNAM" and len(d) == 4), None)
    if wnam in armo:
        addons = [struct.unpack("<I", bytes(d))[0] for s, d in armo[wnam] if len(d) == 4]
        addons = [v for v in dict.fromkeys(addons) if v in arma]

        def for_race(v):
            races = {struct.unpack("<I", bytes(d))[0] for s, d in arma[v] if s in (b"RNAM", b"MODL") and len(d) == 4}
            return race_fid is not None and race_fid in races
        for v in sorted(addons, key=lambda v: not for_race(v)):      # this race's addon first, then the rest in order
            mod2 = next((text(x) for t, x in arma[v] if t == b"MOD2" and text(x)), None)
            if mod2 and have(_meshes(mod2)):
                out["model"] = _meshes(mod2)
                break
    return out


def fill_skyrim(profile: Profile, resolved: Dict) -> Dict[str, str]:
    """The profile's skyrim section with the parts it leaves out taken from resolve_skyrim (its own values win)."""
    out = dict(resolved)
    out.update({k: v for k, v in profile.skyrim.items() if v})
    return out
