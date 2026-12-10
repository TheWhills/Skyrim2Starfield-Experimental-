#include "s2s/hand_cast.h"

#include <algorithm>
#include <cmath>

#include "s2s/combat.h"

namespace s2s::combat {

BodyOffset body_offset(double dx, double dy, double heading) {
    const double s = std::sin(heading), c = std::cos(heading);
    return {dx * c - dy * s, dx * s + dy * c};   // right = (cos h, -sin h), forward = (sin h, cos h)
}

const char* caster_state_name(int state) {
    static const char* names[] = {"None", "Requested", "Charging", "Ready", "Casting", "Released", "Concentrating",
                                  "Failed (spell disabled)", "Failed (busy)", "Interrupted"};
    static const char* other[] = {"state -?", "state 10+"};
    if (state >= 0 && state <= 9) return names[state];
    return state < 0 ? other[0] : other[1];
}

const char* anim_cue_name(AnimCue c) {
    switch (c) {
        case AnimCue::Charge: return "Charge";
        case AnimCue::Ready: return "Ready";
        case AnimCue::Release: return "Release";
        case AnimCue::Stop: return "Stop";
        default: return "None";
    }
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
            fired_ = stopped_ = ready_cued_ = waiting_ = fire_event_ = cancel_ = false;
            requested_at_ = now;
            if (animate_) cue_ = AnimCue::Charge;
            return CastAction::Request;
        }
        return CastAction::None;
    }
    // cut off (cancel): interrupt what is still charging or ready, without firing it
    if (cancel_) {
        cancel_ = false;
        const bool charging = state == S(CasterState::Requested) || state == S(CasterState::Charging) ||
                              state == S(CasterState::Ready);
        if (!fired_ && !stopped_ && !waiting_ && charging) {
            stopped_ = true;
            if (animate_) cue_ = AnimCue::Stop;
            return CastAction::Interrupt;
        }
    }
    // the release clip plays: its SpellFire event (or the timeout) fires the caster, unless the game already did
    if (waiting_) {
        if (state != S(CasterState::Ready)) {
            waiting_ = false;
            fired_ = true;
        } else if (fire_event_ || now - released_at_ >= fire_timeout_) {
            waiting_ = false;
            fired_ = true;
            return CastAction::Fire;
        }
        if (waiting_) return CastAction::None;
    }
    // a cast of this press is under way (or done and the button still held)
    if (state == S(CasterState::Ready) && !fired_ && !stopped_) {
        if (type == CastType::Concentration ? held : !held) {
            if (animate_ && type != CastType::Concentration) {
                waiting_ = true;
                fire_event_ = false;
                released_at_ = now;
                cue_ = AnimCue::Release;
                return CastAction::None;
            }
            fired_ = true;
            return CastAction::Fire;
        }
        if (animate_ && !ready_cued_ && type != CastType::Concentration && now - requested_at_ >= charge_time_) {
            ready_cued_ = true;
            cue_ = AnimCue::Ready;
        }
    }
    if (!held) {
        const bool charging = state == S(CasterState::Requested) || state == S(CasterState::Charging) ||
                              state == S(CasterState::Ready);
        const bool running = state == S(CasterState::Casting) || state == S(CasterState::Concentrating);
        if (!stopped_ && (charging || (type == CastType::Concentration && running))) {
            stopped_ = true;
            if (animate_) cue_ = AnimCue::Stop;
            return CastAction::Interrupt;
        }
        // a tap: the caster may not show the request yet (it is read before the action runs); wait a moment so a
        // charge that starts after the button is up is still cancelled
        if (idle(state) && !fired_ && !stopped_ && now - requested_at_ < 0.25) return CastAction::None;
        if (idle(state) || state == S(CasterState::Released) || stopped_ || fired_) active_ = false;
    }
    return CastAction::None;
}

void HandCast::set_animation(bool on, double charge_time, double fire_timeout) {
    animate_ = on;
    charge_time_ = charge_time;
    fire_timeout_ = fire_timeout;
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
