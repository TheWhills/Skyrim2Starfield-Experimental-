// Thin wrappers over the game for the commands the controller issues. Everything that depends on an unverified game
// detail is here or in Hooks.cpp, marked "UNVERIFIED" with what to check on the PC (sfse/README.md, "First run").
#pragma once

#include "s2s/combat.h"

namespace s2s::sfse::game {

double Now();
bool Readable(const void* ptr, std::size_t bytes);   // committed, readable memory (VirtualQuery)                                    // seconds, steady clock
RE::PlayerCharacter* Player();
// The hand nodes the left weapon uses (WeaponLeft, Weapon, L_Wrist) are kept between frames: look at the player's 3D
// again soon (a menu, equip or draw), or forget them (a loading screen opening: the 3D is rebuilt). Main thread.
void RecheckHandNodes();
void DropHandNodes();
std::string TakeHandNodeTimes();   // "player 3D lookups N (T us)" since the last call (the timing report)
// A raw argument of a game function, for the attach log (bLogWeaponAttach): "player", a weapon record "WEAP 0004F760"
// (also one pointer hop away: "->WEAP ..."), an equip slot "slot LeftHand 00013F43", a small integer, or hex. Forms
// are told apart by their vtable (that of the live UnarmedHuman / RightHand records), so nothing is assumed.
std::string DescribeArg(std::uint64_t v);
// True while the plugin itself sends a graph event on this thread (SendEvent / SendActorEvents): the clash's event
// filter (Hooks.cpp) lets those through.
bool SendingOwnEvent();

// Must run on the main thread (Plugin queues them through SFSE's task interface).
bool SendEvent(std::string_view name);           // player's animation graph
bool GetVariable(std::string_view name, float& out);
bool SetVariable(const combat::VariableSet& v);  // false: not dispatched. Papyrus ObjectReference.SetAnimationVariable* (queued by the VM)
bool SetKeyword(std::string_view editor_id, bool add);   // false: keyword not found / not dispatched
bool SetGhost(bool ghost);
// Stance re-equip (Papyrus, asynchronous; report(text) runs on the VM thread): UnequipWeapon takes the weapon off and
// remembers it, EquipWeapon puts that weapon back on.
bool UnequipWeapon(std::function<void(const std::string&)> report = {});
bool EquipWeapon(std::function<void(const std::string&)> report = {});
int HasKeyword(std::string_view editor_id);     // 1 / 0, -1 when the keyword is not found
// Papyrus Actor.WornHasKeyword on the player (FO4 / Skyrim name; supported): result(worn) on the VM thread. -1 = no
// keyword with that EditorID (the plugin that adds it is not loaded), 0 = not dispatched, 1 = asked.
int WornHasKeyword(std::string_view editor_id, std::function<void(bool)> result);
// Papyrus Actor.IsWeaponDrawn on the player (supported name): result(drawn) on the VM thread.
bool IsWeaponDrawn(std::function<void(bool)> result);
// The player's 3D (loadedData's data3D; CommonLibSF layout, memory-checked): every node's name under it, one per line
// ("<depth spaces><name> flags <hex>"), at most max_nodes. For finding the left blade's node.
std::string DumpPlayer3D(int max_nodes);
// Where the skeleton keeps its bones (they are not child nodes on 1.16): rigRoot's memory, and every place within two
// pointer hops of it holding the pooled "L_Wrist" / "R_Wrist" / "WEAPON" / "COM" / "Root" strings, with the floats
// around the first L_Wrist (its transforms, to be read), the weapon node's transforms and the player's position.
std::string DumpBoneSearch();
// The pair weapon's left blade: the node `node_name` of the player's 3D put onto the bone `bone_name` (its local
// transform from the parent's and the bone's world transforms; main thread, every frame). 1 = moved, 0 = a node not
// found (looked for again after 1 s), -1 no 3D, -2 no child list.
int FollowBone(std::string_view node_name, std::string_view bone_name);
void InvalidateBoneFollow();                     // the 3D may be rebuilt (equip, menu, load): look the nodes up again
std::string BoneFollowReport();                  // read-backs and time since the last report
// Left-hand copy test (s2s/left_copy.h, docs/re/findings.md): MakeLeftCopy clones the first child of the node
// `right_node` (the drawn weapon's model under "Weapon"; see model_name) with the engine's CreateClone / ProcessClone and attaches the
// copy with NiNode::AttachChild under the first node of `left_nodes` (comma separated) that exists. DropLeftCopy
// detaches it and lets it go. Main thread. ok = whether a copy is now on (Make) / was taken off (Drop); the text is
// for the log.
struct LeftCopyResult { bool ok = false; std::string text; };
// model: the weapon node's child to copy ("" = the first child not in skip, comma separated). turn / degrees: the
// copy's orientation under the left node (s2s/left_copy.h oriented()).
struct LeftCopyOptions {
    std::string right_node, left_nodes, model, skip;
    std::string grip_node = "L_Wrist";    // under this node the copy is held at the left grip (s2s left_grip())
    int turn = 0;
    float degrees[3] = {0, 0, 0};
};
LeftCopyResult MakeLeftCopy(const LeftCopyOptions& o);
LeftCopyResult DropLeftCopy();
// Turns the copy that is on (its local rotation from the one it was cloned with). Main thread.
LeftCopyResult TurnLeftCopy(int turn, const float degrees[3]);
// Where the copy is (its world transform) against where its parent's world and our local put it: "" when none is on.
// Owner's run 2026-11-23: the copy floated away from the hand and the turn key changed nothing visible.
std::string LeftCopyReport();
// Native left-hand equip test (s2s/left_copy.h kSlot*): LeftEquip equips the weapon into the LeftHand equip slot
// (either_hand: its BothHands slot set to EitherHand in memory first); LeftUnequip takes it off and restores the slot.
// Main thread. RightWeaponId: Papyrus GetEquippedWeapon(0)'s FormID (0 none), on the VM thread. LeftEquipReport (main
// thread; Papyrus parts answer later): GetEquippedWeapon(0..2), copies carried, the 3D under WeaponLeft and Weapon.
// left_id / right_id: the left and right weapons (the same FormID for two of one sword; right 0 = none).
std::string LeftEquip(std::uint32_t left_id, std::uint32_t right_id, bool either_hand);
std::string LeftUnequip();
bool RightWeaponId(std::function<void(std::uint32_t)> result);
// After a load (owner's save / load test 2026-11-24: both weapons equipped, neither model built): LeftWeaponId is
// Papyrus GetEquippedWeapon(1) (the LeftHand weapon; 0 none) on the VM thread; LeftRestorePrepare (main thread) undoes
// the plugin's sequence if it is still in memory, else takes the saved left weapon off LeftHand, so the normal
// sequence can run again and build both models.
bool LeftWeaponId(std::function<void(std::uint32_t)> result);
// Set the two weapons' records to their hands ahead of a load (s2s hand_slots; owner, 2026-11-24: the game saves which
// weapon is in which hand and rebuilds the hands while loading, but with the records back at BothHands it built no
// model); UndoHandSlots puts them back when the save has no left weapon. HandModelsNow: whether a model hangs on each
// hand (right: under the "Weapon" bone, the IK helpers aside; left: under WeaponLeft or moved to L_Wrist).
std::string ApplyHandSlots(std::uint32_t left_id, std::uint32_t right_id);
std::string UndoHandSlots();
struct HandModels { bool right = false, left = false; };
HandModels HandModelsNow();
std::string LeftRestorePrepare(std::uint32_t left_id);
void LeftEquipReport(std::uint32_t form_id, std::function<void(const std::string&)> log);
// The game's own left-hand model (a LeftHand-slot weapon, hung under WeaponLeft) moved onto L_Wrist at the left grip
// (s2s left_grip(), then turn / degrees), every tick while `active`; let go of when the game releases it or when not
// active. Owner's run 2026-11-24: under WeaponLeft the axe swung outward in idles (only the dual clips pose WeaponLeft).
// Main thread. log: "" unless something changed; holding: a moved model is still on the wrist (call again).
struct LeftFollowResult { std::string log; bool holding = false; };
LeftFollowResult LeftWeaponFollow(bool active, int turn, const float degrees[3]);
// The same for the player's 1st-person 3D (bLeftEquipGripFirstPerson). Owner, game 24 ("Look at the grip"): its
// WeaponLeft hangs off C_Chest, so while the game cross-fades two dual clips the axe left the fist (2-9.5 cm off the
// grip halfway, each clip alone <= 1.7 cm); on L_Wrist it stays in the hand. The 1st-person dual clips hold WeaponLeft
// at this same grip (within 1.7 deg, 1.2 cm), so inside a clip nothing moves.
LeftFollowResult LeftWeaponFollowFirstPerson(bool active, int turn, const float degrees[3]);
// Dual wield's left blade (s2s/left_blade.h). ArmorsBesideKeyword: the ARMO forms of the plugin file that defines the
// keyword (S2SWeapons.esm: its ARMOs are the left blades). IsEquipped / ItemCount: Papyrus Actor.IsEquipped /
// ObjectReference.GetItemCount on the player, result on the VM thread. EquipForm: the native equip / unequip of a base
// form on the player (main thread; as the stance re-equip).
std::vector<std::uint32_t> ArmorsBesideKeyword(std::string_view editor_id);
bool IsEquipped(std::uint32_t form_id, std::function<void(bool)> result);
// Papyrus: the right-hand weapon's base form has the keyword (Actor.GetEquippedWeapon, then Form.HasKeyword on it).
// WornHasKeyword alone loses the pair weapon's keyword after the stance re-equip (equipped without instance data).
// equip_index: Papyrus GetEquippedWeapon's (0 the right hand's weapon, 1 the LeftHand one: owner's run 2026-11-24)
bool EquippedWeaponHasKeyword(std::string_view editor_id, std::function<void(bool)> result, int equip_index = 0);
// The weapon record `form_id` carries the keyword (its base form; main thread). false: no such weapon / keyword.
bool WeaponHasKeyword(std::uint32_t form_id, std::string_view editor_id);
bool ItemCount(std::uint32_t form_id, std::function<void(int)> result);
bool EquipForm(std::uint32_t form_id, bool equip);
float ActorValue(std::string_view editor_id);    // < 0 when the value is not found
float PlayerHealth();                            // < 0 when not known (cached lookup: called every frame)
// Graph events (comma separated) for the actor with this form ID, tried in order until its graph takes one; returns
// what happened for the log.
std::string SendActorEvents(std::uint32_t form_id, std::string_view events);
bool Notify(std::string_view text);              // Debug.Notification (Papyrus, queued)
bool ShakeCamera(float strength, float seconds); // Game.ShakeCamera(None, ...) (Papyrus, queued)
// ObjectReference.PlayImpactEffect on the player: the ImpactDataSet `editor_id` from `node`, picked toward the actor
// `toward` (form ID; 0 = straight ahead). Returns what happened, for the log.
std::string PlayImpactToward(std::string_view editor_id, std::string_view node, std::uint32_t toward, bool down = false,
                             const std::vector<std::string>& extra_sets = {});
const std::vector<std::uint32_t>& ImpactSetIds();
void CleanupEffects();                           // deletes placed effect objects whose time is up (each tick)
bool DeferKill(bool on);                         // Actor.StartDeferredKill / EndDeferredKill on the player (Papyrus)   // every impact data set's form ID (after ListSparkForms)
// Once: logs the impact data sets / explosions whose EditorID looks like sparks (combat::spark_score) and returns the
// best impact set's EditorID ("" if none).
std::string ListSparkForms();
void DamageActorValue(std::string_view editor_id, float amount);

// Weapon clash (s2s/clash.h). ClashCheck: "" when the actor may clash (an actor, alive, within max_distance), else why
// not. The rest are Papyrus calls on that actor (queued), returning whether they were dispatched / what happened.
std::string ClashCheck(std::uint32_t form_id, float max_distance);
std::string PlaceFacing(std::uint32_t form_id, float distance);
bool SetRestrained(std::uint32_t form_id, bool on);
// Turns the player and the actor to face each other (their headings, data.angle.z, written directly; main thread).
// Owner's screenshots 2026-10-26: the player kept facing the camera's way, 35 deg off the opponent, blades not crossed.
void FaceEachOther(std::uint32_t form_id);
// Command::Kind::Guard: "" when the actor's guard is already up (bIsBlocking), else what was sent.
std::string GuardActor(std::uint32_t form_id, std::string_view guard_events, std::string_view interrupt_events);
bool SetActorVariable(std::uint32_t form_id, const combat::VariableSet& v);

// Hand casting (s2s/hand_cast.h, docs/magic/README.md "Hand casting"). The player's ActorMagicCaster per casting
// source (0 left hand, 1 right hand, 2 other), read from the actor's caster array (+0x308) and checked: its vtable is
// ActorMagicCaster's (Address Library 448530), its actor the player, its source byte the one asked for. Main thread.
struct CasterInfo {
    bool ok = false;
    std::string why;                 // why not ok
    int state = -1;                  // +0x130 (s2s CasterState)
    std::uint32_t casting = 0;       // +0x128: the spell a cast is running with (0 between casts)
    float timer = 0.0f;              // +0x134: charge time left while charging, time ready / concentrating after
};
CasterInfo ReadCaster(int source);
bool GraphBool(std::string_view name, bool& out);   // the player's graph variable (false: no such variable)
bool GraphInt(std::string_view name, int& out);     // the same, an int variable
// The spell form `form_id` if it is a SPEL; its casting type (0 constant, 1 fire and forget, 2 concentration) in
// *cast_type and its EditorID (if the game kept it) in *name. Returns 0 when not a spell.
std::uint32_t SpellInfo(std::uint32_t form_id, int* cast_type, std::string* name = nullptr);
// The spell form pointers the player holds at +0x300 .. +0x360, one "+0x328 SPEL 0021C90D name" line each: where
// EquipSpell's hands land is to be found. SelectedSpell: the spell at +0x328 + source * 8 (supported hypothesis:
// Skyrim's selectedSpells[left, right, other, power]; the game's left-hand cast code reads +0x328), 0 if none.
std::string DumpSpellSlots();
std::uint32_t SelectedSpell(int source);
// action: 1 request (spell_id: the spell to cast), 2 fire (what the hand's SpellFire event does, only when Ready),
// 3 interrupt. A request first logs the caster's own cast check (spell type, cost, the fail reason); skip_checks sets
// the caster's skip bit so the check passes. Returns what happened, for the log.
std::string CasterCommand(int source, int action, std::uint32_t spell_id, bool skip_checks = false);
// A magic projectile's launch point (the origin the caster passes to the projectile launch) next to the player's
// 3rd-person hand nodes and wrists, each as metres right / forward / up of the player in the player's own frame
// (combat::body_offset). "" when the point is more than 4 m from the player (someone else's cast).
std::string LaunchReport(const float* origin);
// For the caster's node lookup wrap (Hooks.cpp): whether a node hangs in the player's 3rd-person 3D (loadedData's),
// the node of that name in it (nullptr if none), and whether the camera is in first person.
bool InPlayer3D(const RE::NiAVObject* node);
RE::NiAVObject* PlayerNodeNamed(std::string_view name);
bool PlayerInFirstPerson();
// For the lookup wrap's log: the camera state index and where the node sits in the player's frame.
std::string NodeLookupReport(const RE::NiAVObject* node);
// A world point in the player's frame: "right R forward F up U" (metres from the player's position).
std::string PlayerFrame(const float* world);

}  // namespace s2s::sfse::game
