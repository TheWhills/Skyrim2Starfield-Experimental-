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
    enum Kind { TimeStep, Graph, MoveDirZ } kind;
    int var = -1;
    std::string graph;                    // Graph: the Starfield graph variable
    float scale = 1;
};

struct Program {
    std::string race;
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
    bool path_live(const std::vector<int>& path) const;
    void raise(const std::string& name, std::vector<std::string>& out);
    const Program* p_;
    std::vector<float> values_;
    std::vector<int> active_;             // per machine
    std::vector<char> path_was_live_, switch_on_, live_;
    std::vector<std::vector<char>> was_true_, sent_;   // per modifier, per line
};

}  // namespace s2s::behavior
