// Tests for per-hand casting (s2s/hand_cast.h). Same mini harness as test_combat.cpp.
#include "s2s/hand_cast.h"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>

using namespace s2s::combat;

static int failures = 0;
#define CHECK(cond)                                                                   \
    do {                                                                              \
        if (!(cond)) {                                                                \
            std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);               \
            ++failures;                                                               \
        }                                                                             \
    } while (0)

constexpr int None = 0, Requested = 1, Charging = 2, Ready = 3, Casting = 4, Released = 5, Concentrating = 6,
              Interrupted = 9;

static void names() {
    CHECK(std::strcmp(caster_state_name(Ready), "Ready") == 0);
    CHECK(std::strcmp(caster_state_name(Concentrating), "Concentrating") == 0);
    CHECK(std::strcmp(caster_state_name(12), "state 10+") == 0);
    CHECK(std::strcmp(cast_action_name(CastAction::Fire), "fire") == 0);
}

// Magelight / Firebolt: hold to charge, let go when charged to fire.
static void fire_and_forget_charged_release() {
    HandCast h;
    const auto ff = CastType::FireAndForget;
    CHECK(h.step(false, None, ff, 0.0) == CastAction::None);
    CHECK(h.step(true, None, ff, 0.1) == CastAction::Request);
    CHECK(h.step(true, Requested, ff, 0.2) == CastAction::None);   // asked once only
    CHECK(h.step(true, Charging, ff, 0.3) == CastAction::None);
    CHECK(h.step(true, Ready, ff, 0.8) == CastAction::None);       // held when ready: waits for the release
    CHECK(h.step(false, Ready, ff, 1.0) == CastAction::Fire);
    CHECK(h.step(false, Casting, ff, 1.1) == CastAction::None);
    CHECK(!h.active());
    CHECK(h.step(false, Released, ff, 1.2) == CastAction::None);
    CHECK(h.step(true, None, ff, 2.0) == CastAction::Request);     // the next press casts again
}

static void press_after_cast_left_released() {
    HandCast h;
    const auto ff = CastType::FireAndForget;
    CHECK(h.step(true, Released, ff, 0.0) == CastAction::Request); // the caster stayed at Released
}

static void fire_and_forget_released_early() {
    HandCast h;
    const auto ff = CastType::FireAndForget;
    CHECK(h.step(true, None, ff, 0.0) == CastAction::Request);
    CHECK(h.step(true, Charging, ff, 0.2) == CastAction::None);
    CHECK(h.step(false, Charging, ff, 0.3) == CastAction::Interrupt);
    CHECK(h.step(false, Interrupted, ff, 0.4) == CastAction::None);
    CHECK(!h.active());
}

static void tap_cancels_late_charge() {
    HandCast h;
    const auto ff = CastType::FireAndForget;
    CHECK(h.step(true, None, ff, 0.0) == CastAction::Request);
    CHECK(h.step(false, None, ff, 0.02) == CastAction::None);      // the caster has not shown the request yet
    CHECK(h.active());
    CHECK(h.step(false, Charging, ff, 0.05) == CastAction::Interrupt);
}

static void held_button_does_not_repeat() {
    HandCast h;
    const auto ff = CastType::FireAndForget;
    CHECK(h.step(true, None, ff, 0.0) == CastAction::Request);
    CHECK(h.step(true, Charging, ff, 0.1) == CastAction::None);
    CHECK(h.step(true, Interrupted, ff, 9.0) == CastAction::None); // the game gave up (ready too long)
    CHECK(h.step(true, None, ff, 9.1) == CastAction::None);        // still held: no new cast
    CHECK(h.step(false, None, ff, 9.2) == CastAction::None);
    CHECK(h.step(true, None, ff, 9.3) == CastAction::Request);
}

// Flames: fires as soon as it is ready while held, stops on release.
static void concentration_hold_and_release() {
    HandCast h;
    const auto c = CastType::Concentration;
    CHECK(h.step(true, None, c, 0.0) == CastAction::Request);
    CHECK(h.step(true, Charging, c, 0.1) == CastAction::None);
    CHECK(h.step(true, Ready, c, 0.3) == CastAction::Fire);
    CHECK(h.step(true, Ready, c, 0.31) == CastAction::None);        // fired once
    CHECK(h.step(true, Concentrating, c, 1.0) == CastAction::None);
    CHECK(h.step(false, Concentrating, c, 2.0) == CastAction::Interrupt);
    CHECK(h.step(false, Concentrating, c, 2.05) == CastAction::None);   // sent once
    CHECK(!h.active());
}

static void concentration_released_before_ready() {
    HandCast h;
    const auto c = CastType::Concentration;
    CHECK(h.step(true, None, c, 0.0) == CastAction::Request);
    CHECK(h.step(false, Charging, c, 0.1) == CastAction::Interrupt);
}

static void stalled_request() {
    HandCast h;
    const auto ff = CastType::FireAndForget;
    h.step(true, None, ff, 0.0);
    CHECK(!h.stalled(Requested, 0.5));
    CHECK(h.stalled(Requested, 1.5));
    CHECK(!h.stalled(Charging, 1.5));
}

// The body turns to the aim: part of the gap per frame, the short way round, then lands on it; off at rate 0.
static void body_turns_toward_aim() {
    const float pi = 3.14159265f;
    float y = cast_turn_yaw(0.0f, pi / 2, 0.05f, 10.0f);              // half the gap in one 50 ms frame
    CHECK(std::fabs(y - pi / 4) < 1e-4f);
    y = cast_turn_yaw(3.0f, -3.0f, 0.05f, 10.0f);                      // across +-pi: the short way (0.28 rad)
    CHECK(y > 3.0f || y < -3.1f);
    CHECK(std::fabs(cast_turn_yaw(1.0f, 1.005f, 0.01f, 10.0f) - 1.005f) < 1e-6f);   // within snap: lands
    CHECK(std::fabs(cast_turn_yaw(0.0f, 2.0f, 1.0f, 10.0f) - 2.0f) < 1e-6f);        // long frame: no overshoot
    CHECK(cast_turn_yaw(0.5f, 2.0f, 0.05f, 0.0f) == 0.5f);                          // off
    CHECK(cast_turn_yaw(0.5f, NAN, 0.05f, 10.0f) == 0.5f);                          // no aim read
    float t = 0.0f;
    for (int i = 0; i < 60; ++i) t = cast_turn_yaw(t, -2.5f, 1.0f / 60, 12.0f);   // one second at 60 fps
    CHECK(std::fabs(t + 2.5f) < 1e-6f);
}

// Casting moves: Charge on the press, Ready after the charge time, Release on letting go; the clip's SpellFire fires.
static void animated_release_fires_on_clip_event() {
    HandCast h;
    h.set_animation(true, 0.5, 0.4);
    const auto F = CastType::FireAndForget;
    CHECK(h.step(true, None, F, 0.0) == CastAction::Request);
    CHECK(h.take_cue() == AnimCue::Charge);
    CHECK(h.take_cue() == AnimCue::None);                                 // taken once
    CHECK(h.step(true, Ready, F, 0.1) == CastAction::None);               // ready at once (charge skipped) ...
    CHECK(h.take_cue() == AnimCue::None);                                 // ... but the charge time has not passed
    CHECK(h.step(true, Ready, F, 0.6) == CastAction::None);
    CHECK(h.take_cue() == AnimCue::Ready);
    CHECK(h.step(true, Ready, F, 0.7) == CastAction::None);
    CHECK(h.take_cue() == AnimCue::None);                                 // once
    CHECK(h.step(false, Ready, F, 1.0) == CastAction::None);              // let go: the release clip, no fire yet
    CHECK(h.take_cue() == AnimCue::Release);
    CHECK(h.waiting_for_clip());
    CHECK(h.step(false, Ready, F, 1.1) == CastAction::None);              // no Interrupt while the clip plays
    h.on_fire_event();
    CHECK(h.step(false, Ready, F, 1.17) == CastAction::Fire);             // the clip's SpellFire
    CHECK(!h.waiting_for_clip());
    CHECK(h.step(false, None, F, 1.2) == CastAction::None);
    CHECK(!h.active());
}

static void animated_release_timeout_and_game_fire() {
    const auto F = CastType::FireAndForget;
    HandCast a;                                                           // no SpellFire event: fire after the timeout
    a.set_animation(true, 0.5, 0.4);
    a.step(true, None, F, 0.0);
    a.step(true, Ready, F, 0.6);
    a.step(false, Ready, F, 1.0);
    CHECK(a.step(false, Ready, F, 1.3) == CastAction::None);
    CHECK(a.step(false, Ready, F, 1.41) == CastAction::Fire);
    HandCast b;                                                           // the game's own handler fired the caster
    b.set_animation(true, 0.5, 0.4);
    b.step(true, None, F, 0.0);
    b.step(true, Ready, F, 0.6);
    b.step(false, Ready, F, 1.0);
    CHECK(b.step(false, Casting, F, 1.2) == CastAction::None);
    CHECK(!b.waiting_for_clip());
    CHECK(b.step(false, None, F, 1.5) == CastAction::None);
    CHECK(!b.active());
    HandCast c;                                                           // let go early (ready before the charge time)
    c.set_animation(true, 0.5, 0.4);
    c.step(true, None, F, 0.0);
    c.take_cue();
    CHECK(c.step(false, Ready, F, 0.2) == CastAction::None);
    CHECK(c.take_cue() == AnimCue::Release);                              // Charge -> Release, no Ready cue
}

static void animated_tap_and_concentration() {
    HandCast h;                                                           // a tap before the caster is ready: Stop
    h.set_animation(true);
    h.step(true, None, CastType::FireAndForget, 0.0);
    h.take_cue();
    CHECK(h.step(false, Charging, CastType::FireAndForget, 0.1) == CastAction::Interrupt);
    CHECK(h.take_cue() == AnimCue::Stop);
    HandCast c;                                                           // concentration fires while held, as before
    c.set_animation(true);
    CHECK(c.step(true, None, CastType::Concentration, 0.0) == CastAction::Request);
    CHECK(c.take_cue() == AnimCue::Charge);
    CHECK(c.step(true, Ready, CastType::Concentration, 0.1) == CastAction::Fire);
    CHECK(c.step(true, Concentrating, CastType::Concentration, 0.9) == CastAction::None);
    CHECK(c.take_cue() == AnimCue::None);                                 // no Ready / Release moves for it yet
    CHECK(c.step(false, Concentrating, CastType::Concentration, 1.0) == CastAction::Interrupt);
    CHECK(c.take_cue() == AnimCue::Stop);
    HandCast off;                                                         // moves off: no cues, fire on the release
    off.step(true, None, CastType::FireAndForget, 0.0);
    CHECK(off.take_cue() == AnimCue::None);
    CHECK(off.step(false, Ready, CastType::FireAndForget, 0.6) == CastAction::Fire);
    CHECK(std::strcmp(anim_cue_name(AnimCue::Release), "Release") == 0);
}

// A menu opened over a held cast key (owner's run 2026-12-10): the key comes up inside the menu, unseen. The plugin
// lets go of it and cancels: a ready spell is interrupted, not fired, and the hand goes idle (no endless body turn).
static void cancelled_by_menu() {
    HandCast h;
    h.set_animation(true, 0.5, 0.4);
    const auto F = CastType::FireAndForget;
    CHECK(h.step(true, None, F, 0.0) == CastAction::Request);
    h.step(true, Ready, F, 0.6);
    CHECK(h.take_cue() == AnimCue::Ready);
    h.cancel();
    CHECK(h.step(false, Ready, F, 0.7) == CastAction::Interrupt);       // not Fire, no release clip
    CHECK(h.take_cue() == AnimCue::Stop);
    CHECK(h.step(false, Interrupted, F, 0.8) == CastAction::None);
    CHECK(!h.active());
    CHECK(h.step(true, None, F, 1.0) == CastAction::Request);           // the next press casts again
    // cancelled while charging, without moves
    HandCast c;
    c.step(true, None, F, 0.0);
    c.cancel();
    CHECK(c.step(false, Charging, F, 0.1) == CastAction::Interrupt);
    CHECK(c.take_cue() == AnimCue::None);
    // nothing under way, or the release clip already playing: cancel changes nothing
    HandCast idle;
    idle.cancel();
    CHECK(idle.step(false, None, F, 0.0) == CastAction::None);
    CHECK(!idle.active());
    HandCast r;
    r.set_animation(true, 0.5, 0.4);
    r.step(true, None, F, 0.0);
    r.step(true, Ready, F, 0.6);
    r.step(false, Ready, F, 1.0);                                        // the release clip starts
    CHECK(r.waiting_for_clip());
    r.cancel();
    r.on_fire_event();
    CHECK(r.step(false, Ready, F, 1.1) == CastAction::Fire);            // the release still fires
}

static void spell_weapon_attack_button() {
    SpellAttack a;
    CHECK(!a.on_button(true, false));          // not drawn: the game's punch
    CHECK(!a.held());
    CHECK(!a.on_button(false, false));         // its release goes to the game too
    CHECK(a.on_button(true, true));            // drawn: the plugin's, the cast held
    CHECK(a.held());
    CHECK(a.on_button(false, false));          // sheathed while held: the release is still the plugin's
    CHECK(!a.held());
    CHECK(!a.on_button(false, true));          // a second release: nothing held, the game's
    CHECK(a.on_button(true, true));
    a.cut();                                   // a menu opened over it
    CHECK(!a.held());
    CHECK(!a.on_button(false, true));          // the late release is not taken twice
}

static void spell_buttons_per_hand() {
    CHECK(spell_button_hand("PrimaryAttack", false, false) == 1);     // the attack button: the right hand
    CHECK(spell_button_hand("", true, false) == 1);                   // left mouse without a user event
    CHECK(spell_button_hand("SecondaryAttack", false, false) == 0);   // aim / block: the left hand
    CHECK(spell_button_hand("", false, true) == 0);                   // right mouse
    CHECK(spell_button_hand("Jump", false, false) == -1);
    // the left hand's cast launches from its own node: LMag in third person, the caster's view node in first
    CHECK(hand_launch(true, 0, false) == HandLaunch::ThirdPersonNode);
    CHECK(hand_launch(true, 0, true) == HandLaunch::ViewNode);
    CHECK(std::string(hand_magic_node(0)) == "NPC L MagicNode [LMag]");
}

static void spell_weapon_stays_ready() {
    SpellReadyKeeper k;
    CHECK(!k.step(false, 0, 1.0));             // not drawn: the game's own mood
    CHECK(!k.step(true, 1, 1.0));              // drawn and Ready: nothing to do
    CHECK(!k.step(true, 2, 1.0));              // sneaking: left alone
    CHECK(k.step(true, 0, 1.0));               // relaxed while drawn: ReadyStart
    CHECK(!k.step(true, 0, 1.2));              // not again before the gap
    CHECK(k.step(true, 0, 1.6));
    CHECK(k.step(true, 3, 2.2));               // alert: ReadyStart too
}

static void magic_node_looked_up_again() {
    // the caster's cached hand node is cleared before a request and a fire (each cast finds it in the current view),
    // not before an interrupt or nothing
    CHECK(refreshes_magic_node(CastAction::Request));
    CHECK(refreshes_magic_node(CastAction::Fire));
    CHECK(!refreshes_magic_node(CastAction::Interrupt));
    CHECK(!refreshes_magic_node(CastAction::None));
    CHECK(static_cast<int>(CastAction::Request) == 1 && static_cast<int>(CastAction::Fire) == 2 &&
          static_cast<int>(CastAction::Interrupt) == 3);   // the plugin's CasterCommand action numbers
}

static void launch_side_in_body_frame() {
    const auto near = [](double a, double b) { return a - b < 1e-9 && b - a < 1e-9; };
    // facing +Y: +X is the right side, +Y in front
    auto o = body_offset(1, 0, 0);
    CHECK(near(o.right, 1) && near(o.forward, 0));
    o = body_offset(0, 2, 0);
    CHECK(near(o.right, 0) && near(o.forward, 2));
    // facing +X (heading pi/2, clockwise): the right side is -Y
    const double half_pi = 1.5707963267948966;
    o = body_offset(0, -1, half_pi);
    CHECK(near(o.right, 1) && near(o.forward, 0));
    o = body_offset(3, 0, half_pi);
    CHECK(near(o.right, 0) && near(o.forward, 3));
    // facing -Y: +X is now on the left
    o = body_offset(1, 0, 2 * half_pi);
    CHECK(near(o.right, -1));
}

static void launch_moves_to_third_person_hand() {
    CHECK(hand_launch(true, 1, false) == HandLaunch::ThirdPersonNode);
    CHECK(hand_launch(true, 0, false) == HandLaunch::ThirdPersonNode);
    CHECK(hand_launch(true, 1, true) == HandLaunch::ViewNode);    // first person: the 1st-person hand
    CHECK(hand_launch(true, 0, true) == HandLaunch::ViewNode);
    CHECK(hand_launch(false, 1, false) == HandLaunch::Leave);     // NPCs
    CHECK(hand_launch(false, 1, true) == HandLaunch::Leave);
    CHECK(hand_launch(true, 2, false) == HandLaunch::Leave);      // other / instant sources
    CHECK(hand_launch(true, 2, true) == HandLaunch::Leave);
    CHECK(std::string(hand_magic_node(0)) == "NPC L MagicNode [LMag]");
    CHECK(std::string(hand_magic_node(1)) == "NPC R MagicNode [RMag]");
    CHECK(hand_magic_node(2) == nullptr);
}

static void third_person_node_replaces_first_person_one() {
    CHECK(use_third_person_node(true, 1, false, false));    // player's right hand, third person, 1st-person node
    CHECK(use_third_person_node(true, 0, false, false));    // left hand too
    CHECK(!use_third_person_node(true, 1, false, true));    // already the 3rd-person node
    CHECK(!use_third_person_node(true, 1, true, false));    // first person: the 1st-person node is right
    CHECK(!use_third_person_node(false, 1, false, false));  // NPCs left alone
    CHECK(!use_third_person_node(true, 2, false, false));   // the head / other source left alone
}

int main() {
    names();
    fire_and_forget_charged_release();
    press_after_cast_left_released();
    fire_and_forget_released_early();
    tap_cancels_late_charge();
    held_button_does_not_repeat();
    concentration_hold_and_release();
    concentration_released_before_ready();
    stalled_request();
    body_turns_toward_aim();
    animated_release_fires_on_clip_event();
    animated_release_timeout_and_game_fire();
    animated_tap_and_concentration();
    cancelled_by_menu();
    spell_weapon_attack_button();
    spell_buttons_per_hand();
    spell_weapon_stays_ready();
    magic_node_looked_up_again();
    launch_side_in_body_frame();
    third_person_node_replaces_first_person_one();
    launch_moves_to_third_person_hand();
    if (failures) {
        std::printf("%d failure(s)\n", failures);
        return 1;
    }
    std::printf("hand_cast: all passed\n");
    return 0;
}
