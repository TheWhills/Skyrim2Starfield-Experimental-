// S2SBehavior: runs the part of a converted Skyrim creature's behaviour that Skyrim computed inside its behaviour
// graph (expression modifiers: the dragon's speed model and its Flap / Feather / Glide events), which Starfield's
// graph format cannot hold. The converter writes it per race to Data/SFSE/Plugins/S2SBehavior/<race EDID>.txt
// (fo4sf.skyrim_expressions.program); see program.h and docs/spikes/dragon-expected-behaviour.md.
//
// Once a frame, on the main thread, for each loaded actor whose race has a program: read the inputs from the actor's
// graph, run one step, send the raised events to the graph and write the outputs the graph reads. State changes come
// back from the graph as S2SSt<n> events through the actor's animation event sink.
// v2: everything runs in a main-thread task (as S2SFlightDiag's working graph reads and sends). v1 did it in the
// actor's animation update, which runs in parallel worker jobs, and the game closed within 3 s of the dragon's spawn.
//
// Game addresses: Starfield 1.16.244 (Ghidra, docs/spikes/dragon-expected-behaviour.md "Setting graph values"); each
// is checked against its first bytes or its vtable slot before use, and the plugin stays off when one doesn't match.
#include "program.h"

#include <array>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <memory>
#include <thread>
#include <unordered_map>

namespace {

using namespace s2s::behavior;

constexpr std::uintptr_t kImageBase = 0x140000000;
constexpr std::uintptr_t kHolderVtbl = 0x144cb8d18;     // IAnimationGraphManagerHolder (actor +0x60)
constexpr std::uintptr_t kNotify = 0x140f09f60;         // slot 1: (holder, BSFixedString*, u8) -> bool
constexpr std::uintptr_t kGetFloat = 0x140f0a150;       // slot 18: (holder, BSFixedString*, float*) -> found
constexpr std::uintptr_t kGetInt = 0x140f0a0a0;         // slot 19
constexpr std::uintptr_t kGetBool = 0x140f09ff0;        // slot 20
constexpr std::uintptr_t kSetFloat = 0x140f0a450;       // (holder, BSFixedString*, float xmm2, bool r9b)
constexpr std::uintptr_t kSetInt = 0x140f0a370;         // (holder, BSFixedString*, int r8d, bool r9b)
constexpr std::uintptr_t kSetBool = 0x140f0a2b0;        // (holder, BSFixedString*, bool r8b)
constexpr std::ptrdiff_t kHolder = 0x60, kAnimSink = 0x50;
constexpr std::ptrdiff_t kTagOffset = 0x08;             // BSAnimationGraphEvent tag (S2SCombat's probe, 1.16.244)
constexpr std::ptrdiff_t kHighActors = 0x60;            // ProcessLists: BSTArray<BSPointerHandle<Actor>> (agent K)
constexpr std::ptrdiff_t kFlyBits = 0xf8;               // actor: fly state = (u32 >> 14) & 7 (S2SFlightDiag, verified)
constexpr std::ptrdiff_t kWeaponState = 0xfc;           // actor: weapon state, low 3 bits (agent Y, verified)
constexpr std::ptrdiff_t kEquipHolder = 0x228;          // actor: *(+0x228)+8 = the equip data Wait for Equip reads
constexpr std::ptrdiff_t kCombatTarget = 0x298;         // actor: current combat target handle (CommonLibSF Actor.h)

float Seconds() {
    static const auto t0 = std::chrono::steady_clock::now();
    return std::chrono::duration<float>(std::chrono::steady_clock::now() - t0).count();
}

// the flame: fires the race's breath weapon from the creature toward its target (FireFlame below; false = not fired)
bool FireFlame(RE::Actor* a_actor, RE::Actor* a_target, const Breath& a_breath);

struct Prologue {
    std::uintptr_t va;
    std::array<std::uint8_t, 16> bytes;
};
// first bytes, read from the owner's Starfield.exe (1.16.244)
constexpr std::array<Prologue, 4> kPrologues{ {
    { kNotify, { 0x48, 0x89, 0x5c, 0x24, 0x10, 0x48, 0x89, 0x74, 0x24, 0x18, 0x57, 0x48, 0x83, 0xec, 0x20, 0x41 } },
    { kSetFloat, { 0x48, 0x89, 0x5c, 0x24, 0x10, 0x48, 0x89, 0x74, 0x24, 0x18, 0x57, 0x48, 0x83, 0xec, 0x50, 0xc5 } },
    { kSetInt, { 0x48, 0x89, 0x5c, 0x24, 0x10, 0x48, 0x89, 0x6c, 0x24, 0x18, 0x48, 0x89, 0x74, 0x24, 0x20, 0x57 } },
    { kSetBool, { 0x48, 0x89, 0x5c, 0x24, 0x10, 0x48, 0x89, 0x74, 0x24, 0x18, 0x57, 0x48, 0x83, 0xec, 0x30, 0x41 } },
} };

std::uintptr_t At(std::uintptr_t va) { return REL::Offset(va - kImageBase).address(); }
template <class T> T Read(std::uintptr_t a) {
    T v;
    std::memcpy(&v, reinterpret_cast<const void*>(a), sizeof(T));
    return v;
}

using Notify_t = std::uint64_t(void*, RE::BSFixedString*, std::uint64_t);
template <class T> using Get_t = bool(void*, RE::BSFixedString*, T*);
using SetFloat_t = bool(void*, RE::BSFixedString*, float, bool);
using SetInt_t = bool(void*, RE::BSFixedString*, std::int32_t, bool);
using SetBool_t = bool(void*, RE::BSFixedString*, bool);
using Sink = RE::BSTEventSink<RE::BSAnimationGraphEvent>;
using ProcessEvent_t = RE::BSEventNotifyControl(Sink*, const RE::BSAnimationGraphEvent&,
                                                RE::BSTEventSource<RE::BSAnimationGraphEvent>*);

ProcessEvent_t* g_event_original = nullptr;
bool g_sink_hooked = false;                    // main thread only
std::atomic<bool> g_task_queued{ false };
int g_first = 0;                               // phases logged once (main thread only)

std::vector<std::unique_ptr<Program>> g_programs;
std::unordered_map<const RE::TESRace*, const Program*> g_by_race;   // read-only once loaded

struct Creature {
    std::uint32_t form = 0;
    const Program* program = nullptr;
    std::unique_ptr<Run> run;
    std::chrono::steady_clock::time_point last{}, last_log{}, seen{};
    RE::NiPoint3 last_pos{};
    std::vector<char> out_present;               // per output: the graph has the variable (checked once)
    std::unordered_map<std::string, int> sent;   // events sent since the last log line
    std::unordered_map<std::string, int> heard;  // graph events heard since the last log line
    std::unordered_map<std::string, int> accepted;  // sent events the graph accepted (notify returned true)
    std::unordered_map<std::string, std::chrono::steady_clock::time_point> last_sent;  // repeat gate
    int frames = 0, graph_events = 0;
    std::unique_ptr<BreathRun> breath;            // when the race's program has a breath
    int shots = 0, shots_failed = 0;              // flame shots fired since the last log line
    std::string breath_why;                       // why it did not breathe (last idle step)
    // weapon-draw log (2026-12-20): the weapon draw (docs/spikes/dragon-expected-behaviour.md, "How a draw finishes"): the weapon state
    // actor+0xfc & 7 (0 sheathed, 1 want to draw, 2 drawing, 3 drawn, 4 want to sheathe, 5 sheathing) and what the
    // combat movement's "Wait for Equip" (FUN_141d840c0) also waits on: mh = *(*(actor+0x228)+8), its equip queue
    // head mh+0x220 and pending count mh+0x3d0
    int wstate = -1;
    std::string wchanges;                         // "t:from>to" since the last log line
    std::uint64_t equip_queue = 0;
    std::uint32_t equip_pending = 0;
    int busy_frames = 0;                          // frames Wait for Equip would block
    // facing log (2026-12-20, docs/spikes/dragon-expected-behaviour.md "Facing values"): the values Starfield's engine
    // writes into the graph (channels Speed / Direction / TurnDelta / TurnDeltaSmoothed, and NPCHeadingOffset from the
    // movement update), min / max since the last log line, read raw from the graph; and the angle from the actor's
    // facing to its combat target (degrees, + = target to the right). Question: does Starfield want the landed dragon to
    // turn or move (any of them non-zero while it stands)?
    struct Span { float lo = 0, hi = 0; int n = 0; void add(float x) { if (!n++) lo = hi = x; else { lo = std::min(lo, x); hi = std::max(hi, x); } } };
    std::array<Span, 5> raw{};
    Span facing{};
};
constexpr std::array<const char*, 5> kRawNames{ "Speed", "Direction", "TurnDelta", "TurnDeltaSmoothed", "NPCHeadingOffset" };
std::mutex g_lock;
std::unordered_map<std::uintptr_t, Creature> g_creatures;   // by actor address

void* Holder(std::uintptr_t a_actor) { return reinterpret_cast<void*>(a_actor + kHolder); }
template <class T> Get_t<T>* Getter(void* a_holder, std::size_t a_slot) {
    return reinterpret_cast<Get_t<T>*>(Read<std::uintptr_t>(Read<std::uintptr_t>(reinterpret_cast<std::uintptr_t>(a_holder)) + 8 * a_slot));
}

// a graph value as a float, whatever its type; nullopt when the graph has no such variable
std::optional<float> GetValue(void* a_holder, const char* a_name) {
    RE::BSFixedString name(a_name);
    float f = 0;
    if (Getter<float>(a_holder, 18)(a_holder, &name, &f)) return f;
    std::int32_t i = 0;
    if (Getter<std::int32_t>(a_holder, 19)(a_holder, &name, &i)) return static_cast<float>(i);
    bool b = false;
    if (Getter<bool>(a_holder, 20)(a_holder, &name, &b)) return b ? 1.0f : 0.0f;
    return std::nullopt;
}

// by the type Starfield's anim_variables.xtbl declares (the converter writes it on the output line); only for a
// variable the graph has: the float setter would create a missing one
void SetValue(void* a_holder, const Program::Output& a_out, float a_value) {
    RE::BSFixedString name(a_out.graph.c_str());
    switch (a_out.type) {
    case Program::Output::Float: reinterpret_cast<SetFloat_t*>(At(kSetFloat))(a_holder, &name, a_value, false); break;
    case Program::Output::Int:
        reinterpret_cast<SetInt_t*>(At(kSetInt))(a_holder, &name, static_cast<std::int32_t>(std::lround(a_value)), false);
        break;
    case Program::Output::Bool: reinterpret_cast<SetBool_t*>(At(kSetBool))(a_holder, &name, a_value != 0); break;
    }
}

bool Notify(void* a_holder, const std::string& a_event) {
    RE::BSFixedString name(a_event.c_str());
    return (reinterpret_cast<Notify_t*>(At(kNotify))(a_holder, &name, 0) & 0xFF) != 0;
}

// The flame (agent S report10; Weapon.Fire's native FUN_1420c9110 and its main-thread step FUN_1418bdca0 decompiled
// and checked by Claude): Papyrus Weapon.Fire(akSource, akAmmo) calls, at 0x1420c92b0,
// FUN_1418bdca0(service = *0x145e71728, {weapon, instance}*, source ref, equip index, ammo), which runs the core fire
// FUN_140aa5280 on the main thread with no launch preset: the engine picks the start point and aims at the source's
// combat target. It needs no drawn or equipped weapon (supported: an unequipped item only skips mods and visuals).
// The instance may be null (the weapon's own data). A Flame projectile is reused while calls keep coming, so a call
// every 0.3 s keeps one stream alive (supported). Same as Weapon.Fire from a script; checked against its call site.
constexpr std::uintptr_t kFireSite = 0x1420c92b0, kFireStep = 0x1418bdca0;
constexpr std::uintptr_t kFireService = 0x145e71728, kDefaultEquipIndex = 0x145e810c4;
bool g_fire_ok = false;
using FireStep_t = void(std::uintptr_t, void**, RE::TESObjectREFR*, std::uint32_t, RE::TESForm*);
bool FireFlame(RE::Actor* a_actor, RE::Actor*, const Breath& a_breath) {
    if (!g_fire_ok || !a_actor || !a_breath.weapon) return false;
    if (!Read<std::uintptr_t>(reinterpret_cast<std::uintptr_t>(a_actor) + 0xb0)) return false;   // no cell
    auto* weap = RE::TESForm::LookupByID(a_breath.weapon);
    auto* ammo = a_breath.ammo ? RE::TESForm::LookupByID(a_breath.ammo) : nullptr;
    const auto service = Read<std::uintptr_t>(At(kFireService));
    if (!weap || !service) return false;
    void* inst[2] = { weap, nullptr };
    reinterpret_cast<FireStep_t*>(At(kFireStep))(service, inst, a_actor, Read<std::uint32_t>(At(kDefaultEquipIndex)), ammo);
    return true;
}
void CheckFire() {
    const auto site = At(kFireSite);
    g_fire_ok = Read<std::uint8_t>(site) == 0xE8 && site + 5 + Read<std::int32_t>(site + 1) == At(kFireStep);
    if (!g_fire_ok) {
        REX::ERROR("Weapon.Fire's call at {:X} isn't to {:X}: other game version? breath flame off", kFireSite, kFireStep);
        return;
    }
    for (const auto& pr : g_programs) {
        if (!pr->breath.on || !pr->breath.weapon) continue;
        auto* ammo = pr->breath.ammo ? RE::TESForm::LookupByID(pr->breath.ammo) : nullptr;
        const auto proj = ammo ? Read<std::uintptr_t>(reinterpret_cast<std::uintptr_t>(ammo) + 0x200) : 0;
        REX::INFO("{}: breath flame weapon {:08X} {} ammo {:08X} {} projectile {:X} type {} (3 flame, 4 cone)", pr->race,
                  pr->breath.weapon, RE::TESForm::LookupByID(pr->breath.weapon) ? "found" : "MISSING", pr->breath.ammo,
                  ammo ? "found" : "missing", proj, proj ? Read<std::uint8_t>(proj + 0x1b4) : -1);
    }
}

std::string ActiveStates(const Creature& c) {
    // the deepest active state of each live branch, at most 6
    const auto& p = *c.program;
    std::vector<char> has_child(p.state_names.size(), 0);
    for (std::size_t m = 0; m < p.machine_names.size(); ++m) {
        const int s = c.run->active_state(static_cast<int>(m));
        if (s < 0 || !c.run->state_active(s)) continue;
        for (const int q : p.machine_parents[m])
            if (q >= 0 && c.run->state_active(q)) has_child[q] = 1;
    }
    std::string out;
    int n = 0;
    for (std::size_t m = 0; m < p.machine_names.size() && n < 6; ++m) {
        const int s = c.run->active_state(static_cast<int>(m));
        if (s < 0 || !c.run->state_active(s) || has_child[s]) continue;
        out += (n++ ? " " : "") + p.state_names[s];
    }
    return out;
}

void LogCreature(Creature& c, std::chrono::steady_clock::time_point a_now) {
    std::string sent;
    for (const auto& [e, n] : c.sent) sent += std::format(" {}x{}", e, n);
    std::string vals;
    for (const char* v : { "Speed", "TargetSpeed", "TargetSpeedDamped", "IsFlapping", "IsFeathering", "IsGliding" }) {
        const auto it = c.program->var_index.find(v);
        if (it != c.program->var_index.end()) vals += std::format(" {} {:.1f}", v, c.run->values()[it->second]);
    }
    int live = 0;
    for (std::size_t m = 0; m < c.program->modifiers.size(); ++m) live += c.run->modifier_live(static_cast<int>(m));
    std::string heard;
    for (const auto& [e, n] : c.heard) heard += std::format(" {}x{}", e, n);
    std::string acc;
    for (const auto& [e, n] : c.accepted) acc += std::format(" {}x{}", e, n);
    REX::INFO("{:08X}: {} frames, {} graph events, {} modifiers live | {} |{} | sent{} | accepted{} | heard{}", c.form,
              c.frames, c.graph_events, live, ActiveStates(c), vals, sent.empty() ? " nothing" : sent,
              acc.empty() ? " nothing" : acc, heard.empty() ? " nothing" : heard);
    if (c.breath)
        REX::INFO("{:08X}: breath {} | {} breaths | flame {} | shots {} (failed {}){}", c.form,
                  c.breath->phase() == BreathRun::Idle ? "idle" : c.breath->phase() == BreathRun::Inhale ? "inhale"
                                                                                                          : "exhale",
                  c.breath->breaths(), c.breath->flaming() ? "on" : "off", c.shots, c.shots_failed,
                  c.breath_why.empty() ? "" : " | waiting: " + c.breath_why);
    REX::INFO("{:08X}: weapon state {} | equip queue {} | pending {} | wait-for-equip busy {} of {} frames | changes{}",
              c.form, c.wstate, c.equip_queue ? "set" : "empty", c.equip_pending, c.busy_frames, c.frames,
              c.wchanges.empty() ? " none" : c.wchanges);
    std::string rawl;
    for (std::size_t r = 0; r < kRawNames.size(); ++r)
        rawl += c.raw[r].n ? std::format(" {} {:.2f}..{:.2f}", kRawNames[r], c.raw[r].lo, c.raw[r].hi)
                           : std::format(" {} none", kRawNames[r]);
    REX::INFO("{:08X}: facing | {} |{} | to target {}", c.form, ActiveStates(c), rawl,
              c.facing.n ? std::format("{:.0f}..{:.0f} deg", c.facing.lo, c.facing.hi) : std::string("none"));
    c.raw = {};
    c.facing = {};
    c.wchanges.clear();
    c.busy_frames = 0;
    c.shots = c.shots_failed = 0;
    c.accepted.clear();
    c.sent.clear();
    c.heard.clear();
    c.frames = c.graph_events = 0;
    c.last_log = a_now;
}

RE::BSEventNotifyControl ProcessEvent(Sink* a_this, const RE::BSAnimationGraphEvent& a_event,
                                      RE::BSTEventSource<RE::BSAnimationGraphEvent>* a_source) {
    const auto actor = reinterpret_cast<std::uintptr_t>(a_this) - kAnimSink;
    const auto& tag = *reinterpret_cast<const RE::BSFixedString*>(reinterpret_cast<std::uintptr_t>(&a_event) + kTagOffset);
    if (const char* t = tag.c_str(); t && *t) {
        std::lock_guard l{ g_lock };
        const auto it = g_creatures.find(actor);
        if (it != g_creatures.end()) {
            it->second.run->on_event(t);
            if (it->second.breath) it->second.breath->on_event(t, Seconds());
            ++it->second.graph_events;
            if (it->second.heard.size() < 32) ++it->second.heard[t];
        }
    }
    return g_event_original(a_this, a_event, a_source);
}

void InstallSink(std::uintptr_t a_vtbl) {
    REL::Relocation<std::uintptr_t> vtbl{ a_vtbl };
    g_event_original = reinterpret_cast<ProcessEvent_t*>(vtbl.write_vfunc(1, &ProcessEvent));
    REX::INFO("animation event sink hooked: vtable {:X}", a_vtbl);
}

void Step(std::uintptr_t a_actor) {
    auto* actor = reinterpret_cast<RE::Actor*>(a_actor);
    const auto race = g_by_race.find(actor->race);
    if (race == g_by_race.end()) return;
    if (!g_sink_hooked) {
        // from this creature's own sink vtable (NPCs share it; the player's differs: S2SCombat and S2SDodge hook
        // that one)
        g_sink_hooked = true;
        InstallSink(Read<std::uintptr_t>(a_actor + kAnimSink));
    }
    auto first = [](int a_bit, const char* a_what, std::uint32_t a_form) {
        if (g_first & a_bit) return;
        g_first |= a_bit;
        REX::INFO("{:08X}: first {}", a_form, a_what);
    };
    first(1, "step: reading inputs", actor->GetFormID());
    void* holder = Holder(a_actor);
    const auto now = std::chrono::steady_clock::now();
    const auto pos = actor->GetPosition();
    const auto* p = race->second;

    // inputs (outside the lock: the getters take the graph manager's lock)
    std::vector<std::pair<int, float>> in;
    for (const auto& i : p->inputs)
        if (i.kind == Input::Graph)
            if (const auto v = GetValue(holder, i.graph.c_str())) in.emplace_back(i.var, *v * i.scale);

    std::array<std::optional<float>, 5> raw;
    for (std::size_t r = 0; r < kRawNames.size(); ++r) raw[r] = GetValue(holder, kRawNames[r]);
    std::optional<float> facing;
    if (const auto tgt = reinterpret_cast<const RE::BSPointerHandle<RE::Actor>*>(a_actor + kCombatTarget)->get()) {
        const auto tp = tgt->GetPosition();
        float d = std::atan2(tp.x - pos.x, tp.y - pos.y) - actor->data.angle.z;
        while (d > 3.14159265f) d -= 6.2831853f;
        while (d < -3.14159265f) d += 6.2831853f;
        facing = d * 57.2958f;
    }
    first(2, "inputs read", actor->GetFormID());
    std::vector<std::string> events, breath_events;
    RE::NiPointer<RE::Actor> fire_at;
    bool fire_due = false;
    std::vector<std::pair<std::size_t, float>> outs;
    std::vector<char> present;
    bool fresh = false;
    {
        std::lock_guard l{ g_lock };
        auto& c = g_creatures[a_actor];
        if (!c.run || c.form != actor->GetFormID() || c.program != p) {
            c = Creature{};
            c.form = actor->GetFormID();
            c.program = p;
            c.run = std::make_unique<Run>(p);
            if (p->breath.on) c.breath = std::make_unique<BreathRun>(&p->breath);
            c.last = c.last_log = now;
            c.last_pos = pos;
            fresh = true;
        }
        const float dt = fresh ? 1.0f / 60.0f
                               : std::clamp(std::chrono::duration<float>(now - c.last).count(), 0.0f, 0.1f);
        auto& v = c.run->values();
        for (const auto& [var, val] : in) v[var] = val;
        for (const auto& i : p->inputs) {
            if (i.kind == Input::TimeStep) {
                v[i.var] = dt;
            } else if (i.kind == Input::MoveDirZ) {
                const float dx = pos.x - c.last_pos.x, dy = pos.y - c.last_pos.y, dz = pos.z - c.last_pos.z;
                const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
                v[i.var] = len > 1e-4f ? dz / len : 0.0f;
            } else if (i.kind == Input::FlyState) {
                v[i.var] = static_cast<float>((Read<std::uint32_t>(a_actor + kFlyBits) >> 14) & 7);
            }
        }
        c.last = c.seen = now;
        c.last_pos = pos;
        for (std::size_t r = 0; r < raw.size(); ++r)
            if (raw[r]) c.raw[r].add(*raw[r]);
        if (facing) c.facing.add(*facing);
        events = c.run->step();
        {
            const int ws = Read<std::uint8_t>(a_actor + kWeaponState) & 7;
            if (ws != c.wstate) {
                c.wchanges += std::format(" {:.1f}:{}>{}", Seconds(), c.wstate, ws);
                c.wstate = ws;
            }
            const auto pm = Read<std::uintptr_t>(a_actor + kEquipHolder);
            const auto mh = pm ? Read<std::uintptr_t>(pm + 8) : 0;
            c.equip_queue = mh ? Read<std::uint64_t>(mh + 0x220) : 0;
            c.equip_pending = mh ? Read<std::uint32_t>(mh + 0x3d0) : 0;
            if (c.equip_queue || c.equip_pending || ws == 1) ++c.busy_frames;
        }
        if (c.breath) {
            BreathInput bi;
            bi.combat = actor->IsInCombat();
            bi.fly = static_cast<int>((Read<std::uint32_t>(a_actor + kFlyBits) >> 14) & 7);
            const auto tgt = reinterpret_cast<const RE::BSPointerHandle<RE::Actor>*>(a_actor + kCombatTarget)->get();
            bi.target = static_cast<bool>(tgt);
            if (tgt) {
                const auto tp = tgt->GetPosition();
                bi.dist = std::sqrt((tp.x - pos.x) * (tp.x - pos.x) + (tp.y - pos.y) * (tp.y - pos.y) +
                                    (tp.z - pos.z) * (tp.z - pos.z));
            }
            for (const int s : p->breath.follow_index)
                if (c.run->state_active(s)) bi.inhaling = true;
            const float t = Seconds();
            for (auto& e : c.breath->step(t, bi)) breath_events.push_back(std::move(e));
            c.breath_why = c.breath->why();
            if (c.breath->fire(t)) {
                fire_due = true;
                fire_at = tgt;
            }
        }
        // repeat gate: Skyrim's graph ignores an event repeated while its transition runs; in Starfield (2026-12-17
        // 17:05) Flap sent every frame never left Glide (supported hypothesis: each repeat restarts the transition).
        // An event is sent again only after 1 s.
        std::erase_if(events, [&](const std::string& e) {
            auto& t = c.last_sent[e];
            if (now - t < std::chrono::seconds(1)) return true;
            t = now;
            return false;
        });
        for (std::size_t o = 0; o < p->outputs.size(); ++o) outs.emplace_back(o, v[p->outputs[o].var]);
        present = c.out_present;
        for (const auto& e : events) ++c.sent[e];
        ++c.frames;
        if (now - c.last_log >= std::chrono::seconds(1)) LogCreature(c, now);
    }
    if (present.size() != p->outputs.size()) {
        present.clear();
        for (const auto& o : p->outputs) {
            present.push_back(GetValue(holder, o.graph.c_str()).has_value());
            if (!present.back())
                REX::WARN("{:08X}: the graph has no variable {}; not written", actor->GetFormID(), o.graph);
        }
        std::lock_guard l{ g_lock };
        g_creatures[a_actor].out_present = present;
    }
    for (const auto& [o, val] : outs)
        if (present[o]) SetValue(holder, p->outputs[o], val);
    first(4, "program step done", actor->GetFormID());
    std::vector<std::string> ok;
    for (const auto& e : events)
        if (Notify(holder, e)) ok.push_back(e);
    for (const auto& e : breath_events) {
        const bool took = Notify(holder, e);
        REX::INFO("{:08X}: breath {} -> {}", actor->GetFormID(), e, took ? "accepted" : "refused");
        if (took) ok.push_back(e);
    }
    if (fire_due) {
        const bool fired = FireFlame(actor, fire_at.get(), p->breath);
        std::lock_guard l{ g_lock };
        if (auto it = g_creatures.find(a_actor); it != g_creatures.end()) ++(fired ? it->second.shots : it->second.shots_failed);
    }
    if (!ok.empty()) {
        std::lock_guard l{ g_lock };
        if (auto it = g_creatures.find(a_actor); it != g_creatures.end())
            for (const auto& e : ok) ++it->second.accepted[e];
    }
    if (!events.empty()) first(8, std::format("events sent ({} ...)", events[0]).c_str(), actor->GetFormID());
}

// the main-thread task: every loaded actor whose race has a program
void RunAll() {
    g_task_queued = false;
    auto* pl = RE::ProcessLists::GetSingleton();
    if (!pl) return;
    const auto& high = *reinterpret_cast<const RE::BSTArray<RE::BSPointerHandle<RE::Actor>>*>(
        reinterpret_cast<std::uintptr_t>(pl) + kHighActors);
    for (auto& h : high) {
        auto actor = h.get();
        if (!actor || g_by_race.find(actor->race) == g_by_race.end()) continue;
        // no graph yet (3D not loaded): Speed is a variable of every Starfield creature graph
        if (!GetValue(Holder(reinterpret_cast<std::uintptr_t>(actor.get())), "Speed")) continue;
        Step(reinterpret_cast<std::uintptr_t>(actor.get()));
    }
    // forget creatures not stepped for 10 s (unloaded or deleted; the address may be reused)
    const auto now = std::chrono::steady_clock::now();
    std::lock_guard l{ g_lock };
    std::erase_if(g_creatures, [&](const auto& c) { return now - c.second.seen > std::chrono::seconds(10); });
}

void StartTicker() {
    std::thread([] {
        for (;;) {
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
            if (g_task_queued.exchange(true)) continue;       // the last one hasn't run yet: at most one per frame
            if (auto* t = SFSE::GetTaskInterface()) t->AddTask([] { RunAll(); });
            else g_task_queued = false;
        }
    }).detach();
}

void LoadPrograms() {
    const std::filesystem::path dir{ "Data/SFSE/Plugins/S2SBehavior" };
    std::error_code ec;
    for (const auto& e : std::filesystem::directory_iterator(dir, ec)) {
        if (e.path().extension() != ".txt") continue;
        std::ifstream f(e.path());
        auto p = parse(f);
        if (!p) {
            REX::ERROR("{}: not an S2SBehavior program", e.path().filename().string());
            continue;
        }
        auto* race = RE::TESForm::LookupByEditorID<RE::TESRace>(p->race);
        REX::INFO("{}: race {} {}, {} variables, {} modifiers, {} states, {} inputs, {} outputs, {} unread lines",
                  e.path().filename().string(), p->race, race ? std::format("{:08X}", race->GetFormID()) : "not found",
                  p->var_names.size(), p->modifiers.size(), p->state_names.size(), p->inputs.size(),
                  p->outputs.size(), p->errors.size());
        for (std::size_t i = 0; i < p->errors.size() && i < 10; ++i) REX::WARN("  {}", p->errors[i]);
        if (!race) continue;
        g_programs.push_back(std::make_unique<Program>(std::move(*p)));
        g_by_race[race] = g_programs.back().get();
    }
    if (ec) REX::WARN("{}: {}", dir.string(), ec.message());
}

bool Checked() {
    for (const auto& pr : kPrologues)
        if (std::memcmp(reinterpret_cast<const void*>(At(pr.va)), pr.bytes.data(), pr.bytes.size()) != 0) {
            REX::ERROR("{:X} doesn't start as in Starfield 1.16.244: other game version? S2SBehavior off", pr.va);
            return false;
        }
    const auto holder = At(kHolderVtbl);
    const std::array<std::pair<std::size_t, std::uintptr_t>, 4> slots{ { { 1, kNotify }, { 18, kGetFloat },
                                                                          { 19, kGetInt }, { 20, kGetBool } } };
    for (const auto& [slot, want] : slots)
        if (Read<std::uintptr_t>(holder + 8 * slot) != At(want)) {
            REX::ERROR("graph holder slot {} isn't {:X}: other game version? S2SBehavior off", slot, want);
            return false;
        }
    return true;
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (!a_msg || a_msg->type != SFSE::MessagingInterface::kPostDataLoad) return;
    if (!Checked()) return;
    LoadPrograms();
    if (g_by_race.empty()) {
        REX::INFO("no programs for loaded races: nothing to run");
        return;
    }
    CheckFire();
    StartTicker();
    REX::INFO("running {} programs, once a frame on the main thread", g_by_race.size());
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SBehavior loading (Skyrim behaviour-graph logic for converted creatures; weapon-draw log + breath follow (converted shouts) + machines under several states + facing log + fly-state input, build 2026-12-20d)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
