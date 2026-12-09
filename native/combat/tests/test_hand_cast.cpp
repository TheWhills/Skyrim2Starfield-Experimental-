// Tests for per-hand casting (s2s/hand_cast.h). Same mini harness as test_combat.cpp.
#include "s2s/hand_cast.h"

#include <cmath>
#include <cstdio>
#include <cstring>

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
    if (failures) {
        std::printf("%d failure(s)\n", failures);
        return 1;
    }
    std::printf("hand_cast: all passed\n");
    return 0;
}
