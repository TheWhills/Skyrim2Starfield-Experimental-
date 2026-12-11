// Skyrim-style casting from each hand, driven through Starfield's own per-hand magic casters (docs/magic/README.md,
// "Hand casting"). Game-independent: the plugin reads each caster's state and carries out the actions returned here.
//
// The caster's states are the game's (ActorMagicCaster +0x130, Starfield 1.16.244; named after the debug log strings
// next to each write, read in Ghidra 2026-12-08):
//   0 none, 1 "Request Cast", 2 "Start Charge", 3 "Start Ready", 4 "Start Cast", 5 "Release Cast",
//   6 concentrating (the caster's update casts again at intervals while in it), 7 "Spell is Disabled",
//   8 "Already Casting a different spell", 9 interrupted.
// The game moves 2 -> 3 itself when the charge time runs out, and interrupts a spell left in 3 too long. 3 -> 4 needs
// the hand's SpellFire animation event, which the player's graph does not send (supported hypothesis): the Fire
// action stands in for it.
#pragma once

#include <string_view>

namespace s2s::combat {

enum class CasterState : int {
    None = 0, Requested = 1, Charging = 2, Ready = 3, Casting = 4, Released = 5, Concentrating = 6,
    FailedDisabled = 7, FailedBusy = 8, Interrupted = 9
};

const char* caster_state_name(int state);   // "Charging", ...; "state N" outside 0..9

// The spell's casting type (SPEL SPIT, as Skyrim): 0 constant effect, 1 fire and forget, 2 concentration.
enum class CastType : int { Constant = 0, FireAndForget = 1, Concentration = 2 };

enum class CastAction { None, Request, Fire, Interrupt };
const char* cast_action_name(CastAction a);

// The caster keeps the hand node it launches from (+0x1C8) after its first lookup and never looks again until its own
// vtable +0x80 clears it (Ghidra 2026-12-10: 0x1417455d0 / 0x141745710). The lookup reads the 1st- or 3rd-person 3D
// by the view at that moment, so a node found in first person stayed in use in third person: the spell left the
// 1st-person skeleton's hand, away from the hand seen. The plugin clears it before these actions, so each cast looks
// the node up again in the current view.
inline bool refreshes_magic_node(CastAction a) { return a == CastAction::Request || a == CastAction::Fire; }

// The game's own lookup can still hand back a node from the 1st-person 3D at the fire (game 10, 2026-12-10: the
// request found the 3rd-person RMag, the launch log put the projectile at the left hand, where the 1st-person RMag
// sits in third person). The plugin wraps the lookup (vtable +0x78): for the player's left / right caster, with the
// camera not in first person, a node outside the 3rd-person 3D is replaced by that hand's node in the 3rd-person 3D.
inline bool use_third_person_node(bool player, int source, bool first_person, bool node_in_third_person_3d) {
    return player && (source == 0 || source == 1) && !first_person && !node_in_third_person_3d;
}

// Game 12 (2026-12-10): the launch came before any hand-node lookup, so the projectile did not take the caster's node.
// The projectile cast 0x14175db40 (caster, ..., origin*, ...) is reached from the hand cast 0x141758740 and from the
// aimed cast 0x14175d170, which aims from a node the caster's own lookup never picks. The plugin wraps both calls: for
// the player's left / right caster, with the camera not in first person, the origin becomes that hand's MagicNode in
// the 3rd-person 3D (hand_magic_node; nullptr for any other source). In first person the aimed cast started at the
// eye (owner's casts 2026-12-10: right -0.10 forward +0.36 up 1.6-1.7), so there the origin becomes the hand's node
// as the caster's own lookup finds it in the view's 3D (the 1st-person skeleton), as Skyrim does.
enum class HandLaunch { Leave, ThirdPersonNode, ViewNode };
inline HandLaunch hand_launch(bool player_caster, int source, bool first_person) {
    if (!player_caster || (source != 0 && source != 1)) return HandLaunch::Leave;
    return first_person ? HandLaunch::ViewNode : HandLaunch::ThirdPersonNode;
}
inline const char* hand_magic_node(int source) {
    return source == 0 ? "NPC L MagicNode [LMag]" : source == 1 ? "NPC R MagicNode [RMag]" : nullptr;
}

// A world offset (dx, dy) from the actor seen in the actor's own frame, for the launch log: heading is the actor's
// angle.z in radians (0 = facing +Y, turning clockwise seen from above, so facing +X at pi/2). right > 0 is the
// actor's right side, forward > 0 in front.
struct BodyOffset { double right = 0, forward = 0; };
BodyOffset body_offset(double dx, double dy, double heading);

// The casting moves (scripts/magic/cast_pack.py states in MeleeActions.agx): the graph event the plugin sends for the
// hand this frame, S2S_Cast<Hand><Cue>. Charge on the press, Ready once the caster is ready and the charge time has
// passed (the caster goes to Ready at once: its charge time is skipped), Release on letting go of a ready spell (the
// release clip's SpellFire<Hand>Hand event then fires the caster), Stop when the cast is cancelled.
enum class AnimCue { None, Charge, Ready, Release, Stop };
const char* anim_cue_name(AnimCue c);       // "Charge", ...

// One hand. step() runs every frame with the hand's button and its caster's state:
//  - a press with the caster idle asks for the cast (Request); holding charges it (the game counts the charge time);
//  - fire and forget: letting go when Ready fires (Fire); letting go before Ready cancels (Interrupt);
//  - concentration: Ready while held fires at once and keeps casting; letting go stops it (Interrupt);
//  - after a cast the button must be let go before the next one (no repeat from a held button).
class HandCast {
public:
    CastAction step(bool held, int state, CastType type, double now);
    bool active() const { return active_; }
    // Requested, and the caster is still at Requested / None after `seconds`: the cast never started charging.
    bool stalled(int state, double now, double seconds = 1.0) const;

    // Casting moves on: fire and forget casts wait for the release clip's SpellFire event (on_fire_event) instead of
    // firing on the release; Fire comes when it arrives, or after fire_timeout seconds without it (no clip, the graph
    // refused the release). If the caster leaves Ready meanwhile (the event fired it in the game itself) nothing more
    // is asked. Concentration casts fire as before (their moves come later); they get the Charge / Stop cues only.
    void set_animation(bool on, double charge_time = 0.5, double fire_timeout = 0.4);
    void on_fire_event() { fire_event_ = true; }
    AnimCue take_cue() { const AnimCue c = cue_; cue_ = AnimCue::None; return c; }
    bool waiting_for_clip() const { return waiting_; }
    // The button was cut off rather than let go (a menu opened over a held key: its release never reaches the plugin).
    // The next step() interrupts a cast still charging or ready (Interrupt, Stop cue) instead of firing it; a release
    // clip already playing finishes as usual.
    void cancel() { if (active_ && !fired_ && !stopped_ && !waiting_) cancel_ = true; }

private:
    bool active_ = false;       // a cast asked for by this button press
    bool fired_ = false;
    bool stopped_ = false;      // Interrupt sent for this press
    double requested_at_ = 0.0;
    bool animate_ = false, ready_cued_ = false, waiting_ = false, fire_event_ = false, cancel_ = false;
    double charge_time_ = 0.5, fire_timeout_ = 0.4, released_at_ = 0.0;
    AnimCue cue_ = AnimCue::None;
};

// The spell weapon's attack button (docs/magic/README.md "Spell weapon"; Skyrim: with a spell in a hand, that hand's
// attack button charges and casts it). While the spell weapon is drawn a press holds the hand's cast and is kept from
// the game (no punch); its release lets go and is kept too. A press while it is not drawn, and the release of such a
// press, go to the game.
class SpellAttack {
public:
    // true: the button is the plugin's (hide it from the game)
    bool on_button(bool down, bool spell_drawn) {
        if (down) {
            if (!spell_drawn) return false;
            held_ = true;
            return true;
        }
        if (!held_) return false;
        held_ = false;
        return true;
    }
    void cut() { held_ = false; }     // a menu opened over the held button: let go (the release may never come)
    bool held() const { return held_; }

private:
    bool held_ = false;
};

// The spell weapons' buttons (Skyrim: a spell in each hand, each hand its own button). The attack button
// (PrimaryAttack: left mouse, right trigger) is the right hand's, as it was with the right-hand spell weapon alone; the
// aim / block button (SecondaryAttack: right mouse, left trigger) is the left hand's. Skyrim PC has them the other way
// round (left mouse the left hand); kept so the right hand's button does not move. Returns the hand (0 left, 1 right)
// or -1: not a spell weapon button.
inline int spell_button_hand(std::string_view user_event, bool left_mouse, bool right_mouse) {
    if (user_event == "PrimaryAttack" || left_mouse) return 1;
    if (user_event == "SecondaryAttack" || right_mouse) return 0;
    return -1;
}

// Skyrim keeps a drawn spell in its magic-ready stance. Starfield's unarmed set relaxes: the player graph's
// iSyncRelaxReadySneak (ActorStateController.agx: 0 Relaxed on RelaxedStart / Unequip, 1 Ready on ReadyStart, attacks
// and casts, 2 Sneak, 3 Alert) picks the Relaxed_ clips (arms down), which are also the sheathed ones. So while the
// spell weapon is drawn and the mood reads Relaxed or Alert, ReadyStart goes to the graph (at most every `gap`
// seconds); Sneak is left alone. step: true = send it now.
class SpellReadyKeeper {
public:
    bool step(bool spell_drawn, int mood, double now, double gap = 0.5) {
        if (!spell_drawn || (mood != 0 && mood != 3) || now - last_ < gap) return false;
        last_ = now;
        return true;
    }

private:
    double last_ = -1e9;
};

// The body turns toward the aim while a hand casts: in Skyrim's third person the caster faces the crosshair, while
// Starfield's camera turns on its own and leaves the body behind (Claude's run 2026-12-09: camera 90 deg off, the ball
// still went along the camera). Returns the player's next heading (radians, the angle.z convention of s2s/combat.h):
// it closes min(1, rate * dt) of the gap the short way round and lands on the aim once within `snap`. rate <= 0 leaves
// the heading as it is.
float cast_turn_yaw(float player_yaw, float aim_yaw, float dt, float rate, float snap = 0.01f);

}  // namespace s2s::combat
