// S2SBehavior core (no game): Skyrim's behaviour-graph logic as the converter writes it
// (SFSE/Plugins/S2SBehavior/<Race EDID>.txt, fo4sf.skyrim_expressions.program), and one creature's run of it.
//
// Skyrim's graphs compute part of a creature's behaviour in modifiers (the dragon's speed model and its Flap /
// Feather / Glide events, docs/spikes/dragon-expected-behaviour.md). Starfield's graph format can't hold that, so the
// converter writes it out and this runs it once a frame: a modifier runs while every Skyrim state on its path is
// active (the translated graph reports states by S2SSt<n> enter events) and, for an event-driven one, between its on
// and off events; its expressions assign variables and raise events, which the plugin sends to the graph.
#pragma once

#include <cstdint>
#include <istream>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace s2s::behavior {

struct Op {
    enum Kind : std::uint8_t { Num, Var, Neg, Not, Add, Sub, Mul, Div, Lt, Gt, Le, Ge, Eq, Ne, And, Or,
                               Clamp, Cond, Abs, Min, Max, Sqrt, Sin, Cos } kind;
    float num = 0;
    int var = -1;
};
using Code = std::vector<Op>;

enum class Mode { SendOnce, SendOnTrue, SendOnFalseToTrue, SendEveryFrameOnceTrue };

struct Line {
    enum Kind { Assign, Event, Active, Interp } kind;
    int var = -1;                         // Assign / Active / Interp: the variable set
    std::string event;                    // Event
    Mode mode = Mode::SendOnTrue;
    Code code;
    int source = -1, target = -1, gain = -1;   // Interp
};

struct Modifier {
    std::string name;
    std::vector<std::vector<int>> paths;  // state indices; a modifier listed under several paths runs once a frame
    std::string on, off;                  // event switch ("" = none)
    bool on_default = false, enable = true;
    std::vector<Line> lines;
};

struct Input {
    enum Kind { TimeStep, Graph, MoveDirZ, FlyState } kind;
    int var = -1;
    std::string graph;                    // Graph: the Starfield graph variable
    float scale = 1;
};

// The breath (fo4sf.skyrim_breath): Skyrim's AI sends the graph shoutStart / shoutRelease / shoutStop and the exhale
// clip's flame event starts the spell; Starfield's flying AI never fires a ranged weapon, so the plugin decides it.
struct Breath {
    bool on = false;
    std::string start, release, stop, flame;
    float stream = 0, range = 0, recovery = 0;                   // spell cast duration, projectile range (m), shout
    float release_after = 0, hover_delay = 0, ground_delay = 0, pacing = 0;   // Skyrim engine timings (measured)
    std::uint32_t weapon = 0, ammo = 0;                          // Starfield weapon fired for the flame (0 = none)
    float every = 0.3f;
    // follow (fo4sf.creature_spells, `breath follow <inhale states>`): the combat AI casts the converted shout and its
    // idle sends the graph the start, so a breath begins when the graph enters one of these states; the plugin only
    // times the release and the stop and fires nothing (the exhale's SpellFireLeftHand releases the spell)
    bool follow = false;
    std::vector<std::string> follow_states;
    std::vector<int> follow_index;                               // resolved against the program's states
};

struct Program {
    std::string race;
    Breath breath;
    std::vector<std::string> var_names;
    std::vector<float> var_start;
    std::unordered_map<std::string, int> var_index;
    std::vector<Input> inputs;
    struct Output {
        int var;
        std::string graph;                                // the Starfield graph variable
        enum Type { Float, Int, Bool } type;
    };
    std::vector<Output> outputs;
    std::vector<std::string> machine_names;
    std::vector<int> machine_parent;                      // state index or -1
    std::vector<std::vector<int>> machine_parents;        // every state the machine sits in (a sub-graph
                                                          // referenced twice: "A|B" in the file)
    std::vector<int> machine_start;                       // state index or -1
    std::vector<std::string> state_names;
    std::vector<int> state_machine;
    std::unordered_map<std::string, int> tag_state;       // "S2SSt12" -> state
    std::vector<Modifier> modifiers;
    std::vector<std::string> errors;                      // lines that could not be read (the rest still loads)

    int var(std::string_view name);                       // index, added with start 0 when new
};

// The program text; nullopt when the header is missing.
std::optional<Program> parse(std::istream& in);

float evaluate(const Code& code, const std::vector<float>& values);

// One creature's run of a program.
class Run {
public:
    explicit Run(const Program* p);
    // a graph event the creature's graph sent (state tags, switch events)
    void on_event(std::string_view name);
    // one frame: set the inputs first (values()[input.var]); returns the events to send to the graph, in order
    std::vector<std::string> step();
    std::vector<float>& values() { return values_; }
    const std::vector<float>& values() const { return values_; }
    bool state_active(int state) const;
    int active_state(int machine) const { return active_[machine]; }
    bool modifier_live(int m) const { return live_[m]; }

private:
    bool state_active(int state, int depth) const;
    bool path_live(const std::vector<int>& path) const;
    void raise(const std::string& name, std::vector<std::string>& out);
    const Program* p_;
    std::vector<float> values_;
    std::vector<int> active_;             // per machine
    std::vector<char> path_was_live_, switch_on_, live_;
    std::vector<std::vector<char>> was_true_, sent_;   // per modifier, per line
};

// One creature's breath decision, the way Skyrim's AI made it (run 9, 19 breaths): in combat with a target, a breath
// `hover_delay` s into every hover, and on the ground (fly state 0) no sooner than `ground_delay` s after landing,
// `pacing` s after the last breath and within `range`; never sooner than `recovery` s after the last one. Inhale
// (start event), exhale `release_after` s later (release event), the flame from the graph's flame event for
// `stream` s, then the stop event. The hover breath has no range check: Skyrim's hovers sat 22 - 30 m out, inside its
// 28.6 m range, by the AI's choice of hover point; ours (overhead, 40 m) is a separate fault and must not hide the
// breath.
struct BreathInput {
    bool combat = false, target = false;
    int fly = 0;              // Actor fly state: 0 none, 1 taking off, 2 cruising, 3 hovering, 4 landing
    float dist = 0;           // to the combat target, metres
    bool inhaling = false;    // follow: the graph is in one of the breath's inhale states
};
class BreathRun {
public:
    enum Phase { Idle, Inhale, Exhale };
    explicit BreathRun(const Breath* b) : b_(b) {}
    // t: seconds, monotonic; returns the events to send the graph now
    std::vector<std::string> step(float t, const BreathInput& in);
    // a graph event (the flame event starts the flame)
    void on_event(std::string_view name, float t);
    // true once per flame shot due (every `every` s while the flame runs)
    bool fire(float t);
    Phase phase() const { return phase_; }
    bool flaming() const { return flame_on_; }
    int breaths() const { return breaths_; }
    const char* why() const { return why_; }   // why the last idle step did not breathe

private:
    const Breath* b_;
    Phase phase_ = Idle;
    int fly_ = -1, breaths_ = 0;
    float fly_since_ = 0, start_ = 0, release_ = 0, last_ = -1e9f, flame_from_ = 0, next_shot_ = 0;
    bool hover_done_ = false, flame_on_ = false, flame_heard_ = false;
    const char* why_ = "";
};

}  // namespace s2s::behavior
