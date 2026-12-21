// S2SBehavior core: see program.h.
#include "program.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <sstream>

namespace s2s::behavior {

namespace {

std::string lower(std::string_view s) {
    std::string out(s);
    for (auto& c : out) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return out;
}

std::vector<std::string> words(const std::string& line) {
    std::istringstream ss(line);
    std::vector<std::string> out;
    for (std::string w; ss >> w;) out.push_back(w);
    return out;
}

bool number(const std::string& s, float& out) {
    try {
        std::size_t used = 0;
        out = std::stof(s, &used);
        return used == s.size();
    } catch (...) {
        return false;
    }
}

bool compile(Program& p, const std::vector<std::string>& w, std::size_t from, Code& out) {
    static const std::unordered_map<std::string, Op::Kind> ops{
        { "neg", Op::Neg }, { "!", Op::Not }, { "+", Op::Add }, { "-", Op::Sub }, { "*", Op::Mul }, { "/", Op::Div },
        { "<", Op::Lt }, { ">", Op::Gt }, { "<=", Op::Le }, { ">=", Op::Ge }, { "==", Op::Eq }, { "!=", Op::Ne },
        { "&&", Op::And }, { "||", Op::Or }, { "clamp/3", Op::Clamp }, { "cond/3", Op::Cond }, { "fabs/1", Op::Abs },
        { "abs/1", Op::Abs }, { "min/2", Op::Min }, { "max/2", Op::Max }, { "sqrt/1", Op::Sqrt }, { "sin/1", Op::Sin },
        { "cos/1", Op::Cos } };
    int depth = 0;
    for (std::size_t i = from; i < w.size(); ++i) {
        const auto& t = w[i];
        Op op{ Op::Num };
        if (t.size() > 1 && t[0] == '#') {
            if (!number(t.substr(1), op.num)) return false;
            ++depth;
        } else if (t.size() > 1 && t[0] == '$') {
            op.kind = Op::Var;
            op.var = p.var(t.substr(1));
            ++depth;
        } else {
            const auto it = ops.find(t);
            if (it == ops.end()) return false;
            op.kind = it->second;
            const int args = op.kind == Op::Neg || op.kind == Op::Not || op.kind == Op::Abs || op.kind == Op::Sqrt ||
                                     op.kind == Op::Sin || op.kind == Op::Cos ? 1
                             : op.kind == Op::Clamp || op.kind == Op::Cond ? 3 : 2;
            if (depth < args) return false;
            depth -= args - 1;
        }
        out.push_back(op);
    }
    return depth == 1;
}

}  // namespace

int Program::var(std::string_view name) {
    const auto it = var_index.find(std::string(name));
    if (it != var_index.end()) return it->second;
    var_names.emplace_back(name);
    var_start.push_back(0.0f);
    return var_index[std::string(name)] = static_cast<int>(var_names.size()) - 1;
}

std::optional<Program> parse(std::istream& in) {
    Program p;
    std::string line;
    if (!std::getline(in, line) || words(line) != std::vector<std::string>{ "S2SBehavior", "1" }) return std::nullopt;
    std::vector<std::pair<std::string, std::string>> machine_refs;      // parent, start: state names
    std::vector<std::vector<std::vector<std::string>>> mod_paths;       // per modifier, its paths by state name
    std::unordered_map<std::string, int> mod_by_key;                    // name + lines: a shared node merges
    Modifier cur;
    std::vector<std::string> cur_path;
    std::string cur_key;
    bool in_mod = false;
    int n = 1;
    auto finish = [&] {
        if (!in_mod) return;
        const auto it = mod_by_key.find(cur_key);
        if (it != mod_by_key.end()) {
            mod_paths[it->second].push_back(cur_path);
        } else {
            mod_by_key[cur_key] = static_cast<int>(p.modifiers.size());
            p.modifiers.push_back(std::move(cur));
            mod_paths.push_back({ cur_path });
        }
        cur = Modifier{};
        in_mod = false;
    };
    auto bad = [&](const std::string& why) { p.errors.push_back("line " + std::to_string(n) + ": " + why); };
    while (std::getline(in, line)) {
        ++n;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        const auto w = words(line);
        if (w.empty()) continue;
        const auto& k = w[0];
        float f = 0;
        if (k == "breath" && w.size() >= 3) {
            auto& b = p.breath;
            const auto& what = w[1];
            if (what == "follow") {
                b.follow = true;
                b.follow_states.assign(w.begin() + 2, w.end());
            } else if (what == "events" && w.size() == 5) {
                b.start = w[2], b.release = w[3], b.stop = w[4];
                b.on = true;
            } else if (what == "flame" && w.size() == 3) {
                b.flame = w[2];
            } else if (what == "weapon" && w.size() == 5 && number(w[4], b.every)) {
                try {
                    b.weapon = static_cast<std::uint32_t>(std::stoul(w[2], nullptr, 16));
                    b.ammo = static_cast<std::uint32_t>(std::stoul(w[3], nullptr, 16));
                } catch (...) {
                    bad(line);
                }
            } else if (w.size() == 3 && number(w[2], f)) {
                if (what == "stream") b.stream = f;
                else if (what == "range") b.range = f;
                else if (what == "recovery") b.recovery = f;
                else if (what == "release") b.release_after = f;
                else if (what == "hover_delay") b.hover_delay = f;
                else if (what == "ground_delay") b.ground_delay = f;
                else if (what == "pacing") b.pacing = f;
                else bad(line);
            } else {
                bad(line);
            }
            continue;
        }
        if (k == "race" && w.size() == 2) {
            p.race = w[1];
        } else if (k == "var" && w.size() == 3 && number(w[2], f)) {
            p.var_start[p.var(w[1])] = f;
        } else if (k == "input" && w.size() >= 3) {
            Input i{ Input::TimeStep, p.var(w[1]) };
            if (w[2] == "time_step" && w.size() == 3) {
            } else if (w[2] == "move_dir_z" && w.size() == 3) {
                i.kind = Input::MoveDirZ;
            } else if (w[2] == "fly_state" && w.size() == 3) {   // Starfield's fly state, 0 on the ground
                i.kind = Input::FlyState;
            } else if (w[2] == "graph" && w.size() == 5 && number(w[4], i.scale)) {
                i.kind = Input::Graph;
                i.graph = w[3];
            } else {
                bad(line);
                continue;
            }
            p.inputs.push_back(i);
        } else if (k == "output" && w.size() == 4 && (w[3] == "float" || w[3] == "int" || w[3] == "bool")) {
            p.outputs.push_back({ p.var(w[1]), w[2],
                                  w[3] == "float" ? Program::Output::Float
                                  : w[3] == "int" ? Program::Output::Int : Program::Output::Bool });
        } else if (k == "machine" && w.size() == 4) {
            p.machine_names.push_back(w[1]);
            machine_refs.emplace_back(w[2], w[3]);
        } else if (k == "state" && w.size() == 4) {
            const auto m = std::find(p.machine_names.begin(), p.machine_names.end(), w[2]);
            if (m == p.machine_names.end()) {
                bad("state of an unknown machine: " + line);
                continue;
            }
            p.state_names.push_back(w[1]);
            p.state_machine.push_back(static_cast<int>(m - p.machine_names.begin()));
            if (w[3] != "-") p.tag_state[lower(w[3])] = static_cast<int>(p.state_names.size()) - 1;
        } else if (k == "mod" && w.size() >= 7) {
            finish();
            std::size_t count = 0;
            try {
                count = std::stoul(w[2]);
            } catch (...) {
                bad(line);
                continue;
            }
            if (w.size() != 7 + count) {
                bad(line);
                continue;
            }
            in_mod = true;
            cur.name = w[1];
            cur_path.assign(w.begin() + 3, w.begin() + 3 + count);
            cur.on = w[3 + count] == "-" ? "" : lower(w[3 + count]);
            cur.off = w[4 + count] == "-" ? "" : lower(w[4 + count]);
            cur.on_default = w[5 + count] == "1";
            cur.enable = w[6 + count] == "1";
            cur_key = cur.name + "|" + cur.on + "|" + cur.off;
        } else if (in_mod && (k == "assign" || k == "event") && w.size() >= 3) {
            Line l{ k == "assign" ? Line::Assign : Line::Event };
            std::size_t from = 2;
            if (l.kind == Line::Assign) {
                l.var = p.var(w[1]);
            } else {
                static const std::unordered_map<std::string, Mode> modes{
                    { "send_once", Mode::SendOnce }, { "send_on_true", Mode::SendOnTrue },
                    { "send_on_false_to_true", Mode::SendOnFalseToTrue },
                    { "send_every_frame_once_true", Mode::SendEveryFrameOnceTrue } };
                const auto it = w.size() >= 4 ? modes.find(w[2]) : modes.end();
                if (it == modes.end()) {
                    bad(line);
                    continue;
                }
                l.event = w[1];
                l.mode = it->second;
                from = 3;
            }
            if (!compile(p, w, from, l.code)) {
                bad(line);
                continue;
            }
            cur.lines.push_back(std::move(l));
            cur_key += "\n" + line;
        } else if (in_mod && k == "active" && w.size() == 2) {
            cur.lines.push_back(Line{ Line::Active, p.var(w[1]) });
            cur_key += "\n" + line;
        } else if (in_mod && k == "interp" && w.size() == 5) {
            Line l{ Line::Interp, p.var(w[1]) };
            l.source = p.var(w[2]);
            l.target = p.var(w[3]);
            l.gain = p.var(w[4]);
            cur.lines.push_back(std::move(l));
            cur_key += "\n" + line;
        } else if (k == "skip") {
        } else if (k == "end") {
            break;
        } else {
            bad(line);
        }
    }
    finish();
    std::unordered_map<std::string, int> state_index;
    for (int i = 0; i < static_cast<int>(p.state_names.size()); ++i) state_index.emplace(p.state_names[i], i);
    auto find = [&](const std::string& s) {
        const auto it = state_index.find(s);
        return it == state_index.end() ? -1 : it->second;
    };
    for (const auto& [parent, start] : machine_refs) {
        std::vector<int> parents;                        // "A|B": a sub-graph Skyrim references from two states
        if (parent != "-")
            for (std::size_t a = 0; a <= parent.size();) {
                const auto b = std::min(parent.find('|', a), parent.size());
                parents.push_back(find(parent.substr(a, b - a)));
                a = b + 1;
            }
        p.machine_parents.push_back(parents);
        p.machine_parent.push_back(parents.empty() ? -1 : parents.front());
        p.machine_start.push_back(start == "-" ? -1 : find(start));
    }
    for (std::size_t m = 0; m < p.modifiers.size(); ++m)
        for (const auto& names : mod_paths[m]) {
            std::vector<int> path;
            for (const auto& s : names) {
                const int i = find(s);
                if (i < 0) {
                    p.errors.push_back("modifier " + p.modifiers[m].name + ": unknown state " + s);
                    continue;
                }
                path.push_back(i);
            }
            p.modifiers[m].paths.push_back(std::move(path));
        }
    for (const auto& name : p.breath.follow_states) {
        const auto it = std::find(p.state_names.begin(), p.state_names.end(), name);
        if (it == p.state_names.end()) p.errors.push_back("breath follow: no state " + name);
        else p.breath.follow_index.push_back(static_cast<int>(it - p.state_names.begin()));
    }
    return p;
}

float evaluate(const Code& code, const std::vector<float>& v) {
    float st[64];
    int n = 0;
    for (const auto& op : code) {
        if (n >= 62) return 0;   // the converter's expressions are far shallower
        switch (op.kind) {
        case Op::Num: st[n++] = op.num; break;
        case Op::Var: st[n++] = op.var >= 0 && op.var < static_cast<int>(v.size()) ? v[op.var] : 0.0f; break;
        case Op::Neg: st[n - 1] = -st[n - 1]; break;
        case Op::Not: st[n - 1] = st[n - 1] != 0 ? 0.0f : 1.0f; break;
        case Op::Abs: st[n - 1] = std::fabs(st[n - 1]); break;
        case Op::Sqrt: st[n - 1] = std::sqrt(std::max(st[n - 1], 0.0f)); break;
        case Op::Sin: st[n - 1] = std::sin(st[n - 1]); break;
        case Op::Cos: st[n - 1] = std::cos(st[n - 1]); break;
        case Op::Clamp: n -= 2; st[n - 1] = std::min(std::max(st[n - 1], st[n]), st[n + 1]); break;
        case Op::Cond: n -= 2; st[n - 1] = st[n - 1] != 0 ? st[n] : st[n + 1]; break;
        default: {
            const float b = st[--n], a = st[n - 1];
            float r = 0;
            switch (op.kind) {
            case Op::Add: r = a + b; break;
            case Op::Sub: r = a - b; break;
            case Op::Mul: r = a * b; break;
            case Op::Div: r = b != 0 ? a / b : 0.0f; break;
            case Op::Lt: r = a < b; break;
            case Op::Gt: r = a > b; break;
            case Op::Le: r = a <= b; break;
            case Op::Ge: r = a >= b; break;
            case Op::Eq: r = a == b; break;
            case Op::Ne: r = a != b; break;
            case Op::And: r = a != 0 && b != 0; break;
            case Op::Or: r = a != 0 || b != 0; break;
            case Op::Min: r = std::min(a, b); break;
            case Op::Max: r = std::max(a, b); break;
            default: break;
            }
            st[n - 1] = r;
        }
        }
    }
    return n == 1 ? st[0] : 0.0f;
}

Run::Run(const Program* p) :
    p_(p), values_(p->var_start), active_(p->machine_start), path_was_live_(p->modifiers.size(), 0),
    switch_on_(p->modifiers.size(), 0), live_(p->modifiers.size(), 0) {
    for (const auto& m : p->modifiers) {
        was_true_.emplace_back(m.lines.size(), 0);
        sent_.emplace_back(m.lines.size(), 0);
    }
}

bool Run::state_active(int s) const { return state_active(s, 0); }

// active when its machine is in it and the machine sits in an active state - any of them, for a machine whose
// sub-graph Skyrim references from two states (the dragon's BHR_Shout: under the ground idle and the ground combat
// standing shout; run 83: with only the first parent the combat breath never counted as inhaling)
bool Run::state_active(int s, int depth) const {
    if (s < 0) return true;
    if (depth > 64) return false;
    const int m = p_->state_machine[s];
    if (active_[m] != s) return false;
    const auto& parents = p_->machine_parents[m];
    if (parents.empty()) return true;
    return std::any_of(parents.begin(), parents.end(), [&](int q) { return q < 0 || state_active(q, depth + 1); });
}

bool Run::path_live(const std::vector<int>& path) const {
    return std::all_of(path.begin(), path.end(), [&](int s) { return state_active(s); });
}

void Run::on_event(std::string_view name) {
    const auto l = lower(name);
    const auto tag = p_->tag_state.find(l);
    if (tag != p_->tag_state.end()) {
        active_[p_->state_machine[tag->second]] = tag->second;
        return;
    }
    for (std::size_t m = 0; m < p_->modifiers.size(); ++m) {
        const auto& mod = p_->modifiers[m];
        if (!path_was_live_[m]) continue;           // an event-driven modifier listens only while it runs
        if (!mod.on.empty() && mod.on == l) switch_on_[m] = 1;
        if (!mod.off.empty() && mod.off == l) switch_on_[m] = 0;
    }
}

void Run::raise(const std::string& name, std::vector<std::string>& out) {
    out.push_back(name);
    on_event(name);
}

std::vector<std::string> Run::step() {
    std::vector<std::string> out;
    const auto ts = p_->var_index.find("TimeStep");
    const float dt = ts != p_->var_index.end() ? values_[ts->second] : 1.0f / 30.0f;
    for (std::size_t m = 0; m < p_->modifiers.size(); ++m) {
        const auto& mod = p_->modifiers[m];
        const bool pl = std::any_of(mod.paths.begin(), mod.paths.end(), [&](const auto& p) { return path_live(p); });
        if (pl && !path_was_live_[m]) switch_on_[m] = mod.on_default;
        path_was_live_[m] = pl;
        const bool eff = mod.enable && pl && (mod.on.empty() || switch_on_[m]);
        if (eff && !live_[m]) {
            std::fill(was_true_[m].begin(), was_true_[m].end(), char{ 0 });
            std::fill(sent_[m].begin(), sent_[m].end(), char{ 0 });
        }
        if (!eff && live_[m])
            for (const auto& l : mod.lines)
                if (l.kind == Line::Active) values_[l.var] = 0;
        live_[m] = eff;
        if (!eff) continue;
        for (std::size_t i = 0; i < mod.lines.size(); ++i) {
            const auto& l = mod.lines[i];
            switch (l.kind) {
            case Line::Assign: values_[l.var] = evaluate(l.code, values_); break;
            case Line::Active: values_[l.var] = 1; break;
            case Line::Interp: {
                // supported hypothesis: Skyrim's BSInterpValueModifier moves result from source toward target by
                // gain per second (clamped to one step)
                const float k = std::clamp(values_[l.gain] * dt, 0.0f, 1.0f);
                values_[l.var] = values_[l.source] + (values_[l.target] - values_[l.source]) * k;
                break;
            }
            case Line::Event: {
                const bool now = evaluate(l.code, values_) != 0;
                bool send = false;
                switch (l.mode) {
                case Mode::SendOnce: send = now && !sent_[m][i]; break;
                case Mode::SendOnTrue: send = now; break;
                case Mode::SendOnFalseToTrue: send = now && !was_true_[m][i]; break;
                case Mode::SendEveryFrameOnceTrue: send = now || sent_[m][i]; break;
                }
                was_true_[m][i] = now;
                if (send) {
                    sent_[m][i] = 1;
                    raise(l.event, out);
                }
                break;
            }
            }
        }
    }
    return out;
}

std::vector<std::string> BreathRun::step(float t, const BreathInput& in) {
    std::vector<std::string> out;
    if (!b_ || !b_->on) return out;
    if (in.fly != fly_) {
        fly_ = in.fly;
        fly_since_ = t;
        if (fly_ == 3) hover_done_ = false;
    }
    switch (phase_) {
    case Idle: {
        if (b_->follow) {                       // the AI's cast started the inhale (creature_spells' idle)
            if (!in.inhaling) { why_ = "waiting for the AI's cast"; break; }
            why_ = "";
            phase_ = Inhale;
            start_ = last_ = t;
            flame_heard_ = flame_on_ = false;
            ++breaths_;
            break;
        }
        const float since_last = t - last_;
        if (!in.combat || !in.target) { why_ = "no combat target"; break; }
        if (since_last < b_->recovery) { why_ = "recovering"; break; }
        bool go = false;
        if (fly_ == 3) {
            if (hover_done_) why_ = "breathed this hover";
            else if (t - fly_since_ < b_->hover_delay) why_ = "hover just started";
            else go = true;
        } else if (fly_ == 0) {
            if (t - fly_since_ < b_->ground_delay) why_ = "just landed";
            else if (since_last < b_->pacing) why_ = "pacing";
            else if (in.dist > b_->range) why_ = "out of range";
            else go = true;
        } else {
            why_ = "flying (no breath in cruise)";
        }
        if (!go) break;
        why_ = "";
        out.push_back(b_->start);
        phase_ = Inhale;
        start_ = last_ = t;
        hover_done_ = fly_ == 3;
        flame_heard_ = flame_on_ = false;
        ++breaths_;
        break;
    }
    case Inhale:
        if (t - start_ >= b_->release_after) {
            out.push_back(b_->release);
            phase_ = Exhale;
            release_ = t;
        }
        break;
    case Exhale: {
        // the flame runs `stream` s from the flame event; without one (the clip didn't play it) the stop still comes
        const float end = flame_heard_ ? flame_from_ + b_->stream : release_ + b_->stream + 1.0f;
        if (t >= end) {
            out.push_back(b_->stop);
            phase_ = Idle;
            flame_on_ = false;
        }
        break;
    }
    }
    return out;
}

void BreathRun::on_event(std::string_view name, float t) {
    if (!b_ || !b_->on || phase_ != Exhale || flame_heard_ || name != b_->flame) return;
    flame_heard_ = flame_on_ = true;
    flame_from_ = next_shot_ = t;
}

bool BreathRun::fire(float t) {
    if (b_->follow || !flame_on_ || t < next_shot_ || b_->every <= 0) return false;
    next_shot_ += b_->every;
    if (next_shot_ < t) next_shot_ = t + b_->every;
    return true;
}

}  // namespace s2s::behavior
