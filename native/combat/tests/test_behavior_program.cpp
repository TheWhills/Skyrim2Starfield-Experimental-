// S2SBehavior core (sfse/behavior/program.h): reading a program, tracking states, running expressions (no game).
// `xmake build test_behavior_program` then `xmake run test_behavior_program [a real program .txt]`.
#include "../sfse/behavior/program.h"

#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>

using namespace s2s::behavior;

static int g_fail = 0;
#define CHECK(c)                                                         \
    do {                                                                 \
        if (!(c)) {                                                      \
            std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);     \
            ++g_fail;                                                    \
        }                                                                \
    } while (0)

static const char* kProgram = R"(S2SBehavior 1
race S2S_TestRace
var Speed 100.0
var TargetSpeed 0.0
var TimeStep 0.0
var MaxAcc 1000.0
var IsFlapping 0.0
var Thrust 0.0
input TimeStep time_step
input TargetSpeed graph Speed 70.0
output IsFlapping IsFlapping bool
machine Root - ST_Flight
state ST_Flight Root S2SSt0
state ST_Ground Root S2SSt1
machine Cruise ST_Flight ST_Glide
state ST_Glide Cruise S2SSt2
state ST_Flap Cruise S2SSt3
mod Wing 1 ST_Flight - - 0 1
assign Speed $Speed $MaxAcc $TimeStep * + $Speed $TargetSpeed clamp/3
skip something that did not compile
event Flap send_on_false_to_true $Speed $TargetSpeed < $IsFlapping ! &&
mod Acc 2 ST_Flight ST_Flap FlapThrustBegin FlapThrustEnd 0 1
assign Thrust $Thrust #1.0 +
mod IsActive 2 ST_Flight ST_Flap - - 0 1
active IsFlapping
mod IsActive 2 ST_Flight ST_Flap - - 0 1
active IsFlapping
mod Bad 1 ST_Flight - - 0 1
assign X + +
end
)";

static void test_parse() {
    std::istringstream in(kProgram);
    const auto p = parse(in);
    CHECK(p.has_value());
    if (!p) return;
    CHECK(p->race == "S2S_TestRace");
    CHECK(p->inputs.size() == 2);
    CHECK(p->inputs[1].kind == Input::Graph && p->inputs[1].graph == "Speed" && p->inputs[1].scale == 70.0f);
    CHECK(p->outputs.size() == 1 && p->outputs[0].graph == "IsFlapping" &&
          p->outputs[0].type == Program::Output::Bool);
    CHECK(p->machine_names.size() == 2 && p->machine_parent[1] == 0 && p->machine_start[0] == 0 &&
          p->machine_start[1] == 2);
    CHECK(p->modifiers.size() == 4);                 // the repeated IsActive (a shared node) merges into one
    CHECK(p->modifiers[2].paths.size() == 2);
    CHECK(p->modifiers[0].lines.size() == 2);        // the skip line is left out
    CHECK(p->modifiers[1].on == "flapthrustbegin");
    CHECK(p->errors.size() == 1);                    // "assign X + +"
    std::istringstream none("not a program\n");
    CHECK(!parse(none).has_value());
}

static void test_evaluate() {
    std::istringstream in("S2SBehavior 1\nvar a 2\nvar b 0\nmod M 0 - - 0 1\n"
                          "assign r #2.0 #3.0 #4.0 * + #1.0 neg -\n"
                          "assign s $a #0.0 /\n"
                          "assign t #0.0 #1.0 #2.0 cond/3 $b ! *\n"
                          "assign u #7.0 #0.0 #5.0 clamp/3 #-3.0 fabs/1 +\nend\n");
    const auto p = parse(in);
    CHECK(p && p->errors.empty());
    if (!p) return;
    const auto& l = p->modifiers[0].lines;
    std::vector<float> v = p->var_start;
    CHECK(evaluate(l[0].code, v) == 15.0f);
    CHECK(evaluate(l[1].code, v) == 0.0f);           // division by 0 gives 0, as the Python reference
    CHECK(evaluate(l[2].code, v) == 2.0f);
    CHECK(evaluate(l[3].code, v) == 8.0f);
}

static void test_run() {
    std::istringstream in(kProgram);
    const auto p = parse(in);
    if (!p) return;
    Run r(&*p);
    const int speed = p->var_index.at("Speed"), target = p->var_index.at("TargetSpeed"),
              ts = p->var_index.at("TimeStep"), flapping = p->var_index.at("IsFlapping"),
              thrust = p->var_index.at("Thrust");
    CHECK(r.state_active(0) && r.state_active(2) && !r.state_active(3) && !r.state_active(1));
    r.values()[ts] = 0.1f;
    r.values()[target] = 700.0f;
    auto ev = r.step();                             // 100 + 1000 * 0.1 = 200, still below 700: Flap, once
    CHECK(std::fabs(r.values()[speed] - 200.0f) < 1e-3f);
    CHECK(ev.size() == 1 && ev[0] == "Flap");
    ev = r.step();
    CHECK(ev.empty());                              // send_on_false_to_true: not again while it stays true
    CHECK(!r.modifier_live(1) && r.values()[flapping] == 0.0f);
    r.on_event("S2SSt3");                           // the graph enters ST_Flap
    CHECK(r.state_active(3) && !r.state_active(2));
    r.step();
    CHECK(r.values()[flapping] == 1.0f);            // BSIsActiveModifier while its state is active
    CHECK(r.values()[thrust] == 0.0f);              // the event-driven Acc waits for FlapThrustBegin
    r.on_event("FlapThrustBegin");
    r.step();
    r.step();
    CHECK(r.values()[thrust] == 2.0f);
    r.on_event("flapthrustend");                    // event names are not case-sensitive
    r.step();
    CHECK(r.values()[thrust] == 2.0f);
    r.on_event("S2SSt1");                           // the graph lands: ST_Flight and everything under it ends
    CHECK(!r.state_active(3) && !r.state_active(0));
    r.step();
    CHECK(r.values()[flapping] == 0.0f);            // an IsActive variable drops when its state ends
    r.on_event("S2SSt0");
    r.values()[speed] = 0.0f;
    ev = r.step();
    CHECK(ev.size() == 1 && ev[0] == "Flap");       // the modifier restarts: its event can fire again
}

static void test_real(const char* path) {
    std::ifstream f(path);
    const auto p = parse(f);
    CHECK(p.has_value());
    if (!p) return;
    std::printf("%s: %zu variables, %zu modifiers, %zu states, %zu inputs, %zu outputs, %zu errors\n", path,
                p->var_names.size(), p->modifiers.size(), p->state_names.size(), p->inputs.size(), p->outputs.size(),
                p->errors.size());
    for (const auto& e : p->errors) std::printf("  %s\n", e.c_str());
    CHECK(p->errors.empty());
    std::printf("  breath %s: %s / %s / %s, flame %s, stream %.2f range %.2f, weapon %08X ammo %08X every %.2f\n",
                p->breath.on ? "on" : "off", p->breath.start.c_str(), p->breath.release.c_str(), p->breath.stop.c_str(),
                p->breath.flame.c_str(), p->breath.stream, p->breath.range, p->breath.weapon, p->breath.ammo,
                p->breath.every);
    Run r(&*p);
    const auto ts = p->var_index.find("TimeStep");
    int events = 0;
    for (int i = 0; i < 300; ++i) {
        if (ts != p->var_index.end()) r.values()[ts->second] = 1.0f / 60.0f;
        events += static_cast<int>(r.step().size());
    }
    int live = 0;
    for (std::size_t m = 0; m < p->modifiers.size(); ++m) live += r.modifier_live(static_cast<int>(m));
    std::printf("  300 frames from the start states: %d modifiers live, %d events raised\n", live, events);
    for (const auto v : r.values()) CHECK(std::isfinite(v));

    // cruising: enter Skyrim's flight states by their tags, then a target speed above and below the speed
    Run c(&*p);
    for (const char* st : { "ST_Flight", "ST_Flight_Default", "ST_Flight_Default_Cruise" })
        for (const auto& [tag, s] : p->tag_state)
            if (p->state_names[s] == st) c.on_event(tag);
    const auto var = [&](const char* n) {
        const auto it = p->var_index.find(n);
        return it == p->var_index.end() ? -1 : it->second;
    };
    const int target = var("TargetSpeed"), speed = var("Speed");
    for (const float want : { 1400.0f, 300.0f, 700.0f }) {
        std::map<std::string, int> sent;
        for (int i = 0; i < 600; ++i) {
            if (ts != p->var_index.end()) c.values()[ts->second] = 1.0f / 60.0f;
            if (target >= 0) c.values()[target] = want;
            for (const auto& e : c.step()) ++sent[e];
        }
        std::printf("  cruise, target speed %.0f for 10 s: speed %.0f, sent", want, speed >= 0 ? c.values()[speed] : -1.0f);
        for (const auto& [e, n] : sent) std::printf(" %sx%d", e.c_str(), n);
        std::printf("\n");
    }
    for (const auto v : c.values()) CHECK(std::isfinite(v));
}

// the breath decision (fo4sf.skyrim_breath's lines): Skyrim's rhythm on a scripted fight
void test_breath() {
    std::istringstream in("S2SBehavior 1\nrace R\n"
                          "breath events shoutStart shoutRelease shoutStop\nbreath flame Voice_SpellFire_Event\n"
                          "breath stream 2.4\nbreath range 28.57\nbreath recovery 5.0\nbreath release 0.9\n"
                          "breath hover_delay 3.1\nbreath ground_delay 5.3\nbreath pacing 16.5\n"
                          "breath weapon 000297F6 000297F4 0.3\n");
    auto p = parse(in);
    CHECK(p && p->breath.on && p->errors.empty());
    if (!p) return;
    CHECK(p->breath.weapon == 0x297F6 && p->breath.ammo == 0x297F4 && std::fabs(p->breath.every - 0.3f) < 1e-6f);
    BreathRun b(&p->breath);
    std::vector<std::pair<float, std::string>> log;
    int shots = 0;
    // 0 - 20 s cruise, 20 - 31 s hover (30 m out, beyond range), 31 - 40 s cruise, 40 - 70 s on the ground 8 m out
    for (int i = 0; i <= 7000; ++i) {
        const float t = i * 0.01f;
        BreathInput x{ true, true, t < 20 ? 2 : t < 31 ? 3 : t < 40 ? 2 : 0, t < 40 ? 30.0f : 8.0f };
        for (auto& e : b.step(t, x)) {
            log.emplace_back(t, e);
            if (e == "shoutRelease") b.on_event("Voice_SpellFire_Event", t + 0.3f);   // the clip's flame moment
        }
        if (b.fire(t)) ++shots;
    }
    for (const auto& [t, e] : log) std::printf("  breath %.2f %s\n", t, e.c_str());
    // hover: start at 23.1, release 24.0, stop 24.3 + 2.4 = 26.7; ground: from 45.3 (landed 40 + 5.3), then +16.5
    CHECK(log.size() == 9);
    if (log.size() == 9) {
        CHECK(log[0].second == "shoutStart" && std::fabs(log[0].first - 23.1f) < 0.02f);
        CHECK(log[1].second == "shoutRelease" && std::fabs(log[1].first - 24.0f) < 0.02f);
        CHECK(log[2].second == "shoutStop" && std::fabs(log[2].first - 26.7f) < 0.05f);
        CHECK(log[3].second == "shoutStart" && std::fabs(log[3].first - 45.3f) < 0.02f);
        CHECK(log[6].second == "shoutStart" && std::fabs(log[6].first - 61.8f) < 0.02f);
    }
    CHECK(b.breaths() == 3);
    std::printf("  breath: %d breaths, %d flame shots\n", b.breaths(), shots);
    CHECK(shots >= 21 && shots <= 27);   // 3 streams of 2.4 s, a shot every 0.3 s
    // no target, or cruising only: never
    BreathRun q(&p->breath);
    int n = 0;
    for (int i = 0; i <= 3000; ++i) n += static_cast<int>(q.step(i * 0.01f, BreathInput{ true, true, 2, 5.0f }).size());
    for (int i = 0; i <= 3000; ++i) n += static_cast<int>(q.step(30 + i * 0.01f, BreathInput{ false, false, 3, 5.0f }).size());
    CHECK(n == 0);
}

// follow (fo4sf.creature_spells): the AI's cast starts the inhale; the plugin times release / stop, fires nothing
void test_breath_follow() {
    std::istringstream in("S2SBehavior 1\nrace R\nmachine Root - ST_Idle\nstate ST_Idle Root S2SSt0\n"
                          "state ST_Shout_Inhale_Firebreath Root S2SSt1\n"
                          "breath events shoutStart shoutRelease shoutStop\nbreath flame Voice_SpellFire_Event\n"
                          "breath stream 2.4\nbreath range 28.57\nbreath recovery 5.0\nbreath release 0.9\n"
                          "breath follow ST_Shout_Inhale_Firebreath\n");
    auto p = parse(in);
    CHECK(p && p->breath.on && p->breath.follow && p->errors.empty());
    if (!p) return;
    CHECK(p->breath.follow_index.size() == 1 && p->breath.follow_index[0] == 1 && p->breath.weapon == 0);
    BreathRun b(&p->breath);
    std::vector<std::pair<float, std::string>> log;
    int shots = 0;
    // hovering in combat for 10 s with nothing cast: no breath of its own; the inhale state from 4.0 s to 4.9 s
    for (int i = 0; i <= 1000; ++i) {
        const float t = i * 0.01f;
        BreathInput x{ true, true, 3, 20.0f };
        x.inhaling = t >= 4.0f && t < 4.9f;
        for (auto& e : b.step(t, x)) {
            log.emplace_back(t, e);
            if (e == "shoutRelease") b.on_event("Voice_SpellFire_Event", t + 0.3f);
        }
        if (b.fire(t)) ++shots;
    }
    for (const auto& [t, e] : log) std::printf("  follow %.2f %s\n", t, e.c_str());
    CHECK(log.size() == 2);
    if (log.size() == 2) {
        CHECK(log[0].second == "shoutRelease" && std::fabs(log[0].first - 4.9f) < 0.02f);
        CHECK(log[1].second == "shoutStop" && std::fabs(log[1].first - 7.6f) < 0.05f);
    }
    CHECK(b.breaths() == 1 && shots == 0);
    // a follow state the program does not have is an error, the rest still loads
    std::istringstream bad("S2SBehavior 1\nrace R\nmachine Root - ST_Idle\nstate ST_Idle Root S2SSt0\n"
                           "breath events shoutStart shoutRelease shoutStop\nbreath follow ST_Nope\n");
    auto q = parse(bad);
    CHECK(q && q->errors.size() == 1 && q->breath.follow_index.empty());
}

// a sub-graph Skyrim references from two states (the dragon's BHR_Shout under the ground idle and the ground combat
// standing shout): "machine Shout A|B start"; its states are active under either parent (run 83: with the first
// parent only, the combat breath never counted as inhaling and stuck until take-off)
void test_two_parents() {
    std::istringstream in("S2SBehavior 1\nrace R\nmachine Root - ST_Idle\nstate ST_Idle Root S2SSt0\n"
                          "state ST_Combat Root S2SSt1\nstate ST_Air Root S2SSt2\n"
                          "machine Shout ST_Idle|ST_Combat ST_Inhale\nstate ST_Inhale Shout S2SSt3\n"
                          "state ST_Exhale Shout S2SSt4\n");
    auto p = parse(in);
    CHECK(p && p->errors.empty());
    if (!p) return;
    CHECK(p->machine_parents.size() == 2 && p->machine_parents[1].size() == 2 && p->machine_parent[1] == 0);
    Run r(&*p);
    r.on_event("S2SSt3");
    CHECK(r.state_active(3));          // under ST_Idle (the start state)
    r.on_event("S2SSt1");
    CHECK(r.state_active(3));          // under ST_Combat: the second parent
    r.on_event("S2SSt2");
    CHECK(!r.state_active(3));         // under neither
    r.on_event("S2SSt1");
    r.on_event("S2SSt4");
    CHECK(r.state_active(4) && !r.state_active(3));
}

int main(int argc, char** argv) {
    test_breath();
    test_breath_follow();
    test_two_parents();
    test_parse();
    test_evaluate();
    test_run();
    if (argc > 1) test_real(argv[1]);
    if (g_fail) {
        std::printf("%d failed\n", g_fail);
        return 1;
    }
    std::printf("all passed\n");
    return 0;
}
