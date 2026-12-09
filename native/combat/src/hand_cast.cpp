#include "s2s/hand_cast.h"

#include <algorithm>
#include <cmath>

#include "s2s/combat.h"

namespace s2s::combat {

const char* caster_state_name(int state) {
    static const char* names[] = {"None", "Requested", "Charging", "Ready", "Casting", "Released", "Concentrating",
                                  "Failed (spell disabled)", "Failed (busy)", "Interrupted"};
    static const char* other[] = {"state -?", "state 10+"};
    if (state >= 0 && state <= 9) return names[state];
    return state < 0 ? other[0] : other[1];
}

const char* cast_action_name(CastAction a) {
    switch (a) {
        case CastAction::Request: return "request";
        case CastAction::Fire: return "fire";
        case CastAction::Interrupt: return "interrupt";
        default: return "none";
    }
}

namespace {
bool idle(int s) {
    // Released: a fire-and-forget cast may leave the caster there until the next request
    return s == static_cast<int>(CasterState::None) || s == static_cast<int>(CasterState::Released) ||
           s == static_cast<int>(CasterState::FailedDisabled) || s == static_cast<int>(CasterState::FailedBusy) ||
           s == static_cast<int>(CasterState::Interrupted);
}
}  // namespace

CastAction HandCast::step(bool held, int state, CastType type, double now) {
    const auto S = [](CasterState s) { return static_cast<int>(s); };
    if (!active_) {
        if (held && idle(state)) {
            active_ = true;
            fired_ = stopped_ = false;
            requested_at_ = now;
            return CastAction::Request;
        }
        return CastAction::None;
    }
    // a cast of this press is under way (or done and the button still held)
    if (state == S(CasterState::Ready) && !fired_ && !stopped_) {
        if (type == CastType::Concentration ? held : !held) {
            fired_ = true;
            return CastAction::Fire;
        }
    }
    if (!held) {
        const bool charging = state == S(CasterState::Requested) || state == S(CasterState::Charging) ||
                              state == S(CasterState::Ready);
        const bool running = state == S(CasterState::Casting) || state == S(CasterState::Concentrating);
        if (!stopped_ && (charging || (type == CastType::Concentration && running))) {
            stopped_ = true;
            return CastAction::Interrupt;
        }
        // a tap: the caster may not show the request yet (it is read before the action runs); wait a moment so a
        // charge that starts after the button is up is still cancelled
        if (idle(state) && !fired_ && !stopped_ && now - requested_at_ < 0.25) return CastAction::None;
        if (idle(state) || state == S(CasterState::Released) || stopped_ || fired_) active_ = false;
    }
    return CastAction::None;
}

bool HandCast::stalled(int state, double now, double seconds) const {
    return active_ && !fired_ && !stopped_ &&
           (state == static_cast<int>(CasterState::Requested) || state == static_cast<int>(CasterState::None)) &&
           now - requested_at_ > seconds;
}

float cast_turn_yaw(float player_yaw, float aim_yaw, float dt, float rate, float snap) {
    if (!(rate > 0.0f) || !std::isfinite(aim_yaw) || !std::isfinite(player_yaw)) return player_yaw;
    const float gap = wrap_pi(aim_yaw - player_yaw);
    if (std::fabs(gap) <= snap) return wrap_pi(aim_yaw);
    return wrap_pi(player_yaw + gap * std::clamp(rate * dt, 0.0f, 1.0f));
}

}  // namespace s2s::combat
