// S2SFlightDiag SFSE plugin: a read-only diagnostic for flying creatures (docs/spikes/dragon-flight.md, "What moves a
// cruising flyer", 2026-12-15). Our converted dragon reaches Starfield's cruising fly state but never moves, even when
// asked to path to the player. Once a second, for every high-process actor in a fly state, this logs the actor's fly
// state, position and movement controller fields, plus whether Starfield's flight path follower ran for it and held a
// path. Nothing is changed in the game apart from one vtable slot that calls the original and counts.
//
// Starfield 1.16.244 addresses (headless Ghidra, agent J r3 / r4; verified at load against the vtable contents):
//   MovementAgentPathFollowerFlight secondary vtable 0x144d986f0, slot 2 = FUN_142771e80 (the speed update:
//   `if (*(this+0x20) == 0) { out.speed = current speed; return; }`, so +0x20 is the path; +0x18 a state int;
//   path+0x98 a float checked != 0; path+0x60/+0x64/+0x68 + space index +0x6c the goal).
//   Actor +0xf8: fly state bits 0x1c000 (>> 14: 0 none, 1 takeoff, 2 cruising, 3 hovering, 4 landing, 5 perching, 6
//   action). Actor +0x240: movement controller; controller +0x5c (2 = the full flight agent set), +0xc0 (3 = full set,
//   0xb = the set without a handler), +0xc4 (flying flag).
// Corrections (agent K, 2026-12-15): ProcessLists' high actor handles are at +0x60 (CommonLibSF says +0x58, where a
// zeroed u32 sits); controller +0x5c is a byte (1 virtual, 2 AI-driven). Physics: actor +0x228 -> +8 -> +0x458 is the
// character controller: +0x328 the wanted state (4 = flying), +0xb0 the wanted velocity, +0xd0 the output velocity.
// bhkCharacterStateFlying's step (vtable 0x144d65978 slot 8 = 0x1402b56d0) is `ret 0`, so nothing moves a flying NPC.
// 3D reloads (agent N, 2026-12-15; verified: actor +0xB0 parent cell, cell +0x4f state 10 = attached in the base Set3D
// FUN_140b40430 that sends OnLoad; actor +0x228 -> +8 -> +0x458 reused by the havok re-attach FUN_141939630, which
// skips actors whose +0x290 life state is 2 or 4). Supported: actor +0xB8 loaded data (+8 the 3D root, +0x20 flags,
// bit 0x200 = no animation update), process +0xe7 process level, process data +0x250 the animation graph manager
// (+0x30 graphs, +0x78 active graph), controller +0x10 its physics world (null / changed = out of the world), +0x440
// its owner. The dragon froze for good right after an OnLoad at 59 m (2026-12-15 18:26): this line shows which of
// these changed when it did.
// Ground contact (agent O, 2026-12-15; checked by Claude against Starfield.exe: the three vtable slots below hold the
// named functions, and the Floating step begins `and eax, 0x8100 / cmp eax, 0x8100 / jne`): controller +0x320 bit 0x100
// supported, 0x8000 gravity, 0x20000 keyframed (no step); +0x170 the ground normal; the Floating step commits OnGround
// only with gravity, so a weightless dragon touching ground keeps floating. Three call counters show whether the actor's
// move, the controller's update and its Floating step still run when it freezes at ground height.
#include <atomic>
#include <cmath>
#include <chrono>
#include <cstring>
#include <format>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>

namespace {

constexpr std::uintptr_t kImageBase = 0x140000000;
constexpr std::uintptr_t kFollowerVtbl = 0x144d986f0 - kImageBase;
constexpr std::uintptr_t kFollowerUpdate = 0x142771e80 - kImageBase;
constexpr std::size_t kUpdateSlot = 2;

constexpr std::ptrdiff_t kActorFlyBits = 0xf8;
constexpr std::ptrdiff_t kActorController = 0x240;
constexpr std::ptrdiff_t kHighActors = 0x60;       // ProcessLists: BSTArray<BSPointerHandle<Actor>>
constexpr std::ptrdiff_t kActorCharProxy = 0x228;   // -> +0x8 -> +0x458 = character controller

struct FollowerSeen {
    std::uint32_t calls = 0;
    std::uint32_t with_path = 0;
    std::int32_t state = 0;
    std::uintptr_t path = 0;
    float path_98 = 0.0f;
    float goal[3]{};
    std::uint32_t goal_space = 0;
};

struct LoadSeen {
    std::uintptr_t root = 0, cc = 0, graph = 0, world = 0, cell = 0;
    std::uint32_t cell_state = 0;
};
std::unordered_map<std::uint32_t, LoadSeen> g_loads;   // actor FormID -> last second's 3D / physics / graph pointers

std::mutex g_lock;
std::unordered_map<std::uintptr_t, FollowerSeen> g_followers;   // follower (secondary this) -> this second's calls
std::atomic<std::uint64_t> g_total_calls{ 0 };
int g_empty_logs = 0;

using Update_t = void(std::uintptr_t a_this, std::uintptr_t a_out);
Update_t* g_update = nullptr;

template <class T>
T Read(std::uintptr_t a_addr) {
    T v{};
    std::memcpy(&v, reinterpret_cast<const void*>(a_addr), sizeof(T));
    return v;
}

// pass-through hooks: call the original first, then count by the first argument
using Pass_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
struct Counter {
    const char* name;
    std::uintptr_t slot, want;
    Pass_t* orig = nullptr;
    std::mutex lock;
    std::unordered_map<std::uintptr_t, std::uint32_t> calls;
};
Counter g_float{ "floating step", 0x144d69840, 0x1423f1d90 };    // (state, controller)
Counter g_proxy{ "controller update", 0x144d66060, 0x1423beb70 }; // (controller, ...)
Counter g_move{ "actor move", 0x144cb98e8, 0x1418eae50 };         // (actor, ...)
// v5 (agent P, checked by Claude): the move only runs from the actor's animation update, Actor slot 228
Counter g_anim{ "animation update", 0x144cb9968, 0x1418f1920 };   // (actor, ...)
// v7: the graph's own step and its motion output (agent P; both slots checked by Claude in the exe)
Counter g_graph{ "graph update", 0x144d4e6b0, 0x14221f6e0 };      // AnimationManager::Update (graph, ...)
Counter g_delta{ "transform delta", 0x144cb9f60, 0x1412b0170 };   // Actor's BSTransformDeltaEvent sink (actor+0x38)

void Count(Counter& c, std::uintptr_t key) {
    std::lock_guard l{ c.lock };
    ++c.calls[key];
}
// v21 (2026-12-18, agent T report; checked by Claude in the log): after take-off the dragon never leaves z 153.93
// although its path goals are 5-15 m above the player and the Floating step's output velocity (cc+0xd0) points down
// at up to 113 m/s; the hold began with controller flag cc+0x320 bit 0x40000, and from 9 s later bit 0x100
// (supported) is set too, with a contact normal that changes every second. Per frame of the flyer's Floating step:
// its z change since the last step, the output velocity's z before / after the step, and the flags. EXPERIMENT (not
// read-only): from 60 s after the dragon first flies, bits 0x100 and 0x40000 are cleared before each of its steps
// (agent T's candidate fix, a hypothesis), so one run shows the hold before and after.
std::atomic<std::uintptr_t> g_flyCC{ 0 };
std::atomic<std::uintptr_t> g_flyActor{ 0 };
std::atomic<bool> g_unlock{ false };
extern std::atomic<bool> g_fikOff;   // v23, defined with the foot-IK probe
void LogFik(std::uintptr_t a);
constexpr std::uint32_t kHoldBits = 0x40100;
std::atomic<std::uint32_t> g_moveCleared{ 0 };
struct StepSeen {
    std::uint32_t frames = 0, cleared = 0, supported = 0, moved = 0;
    float up = 0.0f, down = 0.0f, last_z = 0.0f;
    bool have_z = false;
    float vz_in_min = 1e9f, vz_in_max = -1e9f, vz_out_min = 1e9f, vz_out_max = -1e9f;
    std::uint32_t flags_or = 0, flags_and = ~0u;
};
std::mutex g_stepLock;
StepSeen g_step;
// v22 (2026-12-18): v21's run showed z locked (x / y moving, z unchanged to the hundredth for minutes) from the frame
// bit 0x40000 first appeared, and clearing it before each Floating step changed nothing: it was set again by the next
// step. So every hooked per-frame function of the flyer now reads the bit before and after the original runs and counts
// 0 -> 1 (sets) and 1 -> 0 (clears); and from 60 s on, the bits are cleared right before the actor's move too (the
// move is what turns the velocity into a position), not only before the Floating step.
struct BitWatch {
    const char* name;
    std::atomic<std::uint32_t> calls{ 0 }, sets{ 0 }, clears{ 0 }, z_moved{ 0 };
};
BitWatch g_wFloat{ "floating step" }, g_wDelta{ "transform delta (move + step)" };
std::uint32_t FlyBits() {
    const auto cc = g_flyCC.load(std::memory_order_relaxed);
    return cc ? Read<std::uint32_t>(cc + 0x320) : 0;
}
// The hooks pass the first four arguments through as integers, so any float argument of the original (xmm0-xmm3)
// only survives if nothing before the call touches the xmm registers: v22's first build read the position as a float
// before calling the original and crashed the game within a second (2026-12-18 20:09). Everything read before the
// original is therefore read as raw integer bits: z = TESObjectREFR data.location.z at +0x80 + 0x0c + 8.
constexpr std::ptrdiff_t kRefZ = 0x94;
std::uint32_t FlyZ() {
    const auto act = g_flyActor.load(std::memory_order_relaxed);
    return act ? Read<std::uint32_t>(act + kRefZ) : 0u;
}
void Watch(BitWatch& w, std::uint32_t before, std::uint32_t z0) {
    const auto after = FlyBits();
    ++w.calls;
    if (!(before & 0x40000) && (after & 0x40000)) ++w.sets;
    if ((before & 0x40000) && !(after & 0x40000)) ++w.clears;
    if (FlyZ() != z0) ++w.z_moved;
}
void LogWatch() {
    std::string line;
    for (BitWatch* w : { &g_wDelta, &g_wFloat }) {
        const auto c = w->calls.exchange(0);
        const auto se = w->sets.exchange(0);
        const auto cl = w->clears.exchange(0);
        const auto zm = w->z_moved.exchange(0);
        line += std::format(" | {} {} calls, 0x40000 set {} cleared {}, z changed in {}", w->name, c, se, cl, zm);
    }
    REX::INFO("  bit watch:{}", line);
}
std::uintptr_t FloatHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const bool fly = b && b == g_flyCC.load(std::memory_order_relaxed);
    std::uint32_t flags = 0;
    std::uint32_t vz_in_bits = 0;                    // integer bits: see FlyZ
    bool cleared = false;
    if (fly) {
        flags = Read<std::uint32_t>(b + 0x320);
        vz_in_bits = Read<std::uint32_t>(b + 0xd8);
        if (g_unlock.load(std::memory_order_relaxed) && (flags & kHoldBits)) {
            const std::uint32_t f = flags & ~kHoldBits;
            std::memcpy(reinterpret_cast<void*>(b + 0x320), &f, sizeof(f));
            cleared = true;
        }
    }
    const auto wb = fly ? FlyBits() : 0;
    const auto wz = fly ? FlyZ() : 0u;
    const auto r = g_float.orig(a, b, c, d);
    Count(g_float, b);
    if (fly) Watch(g_wFloat, wb, wz);
    if (fly) {
        const auto act = g_flyActor.load(std::memory_order_relaxed);
        const float z = act ? reinterpret_cast<RE::Actor*>(act)->GetPosition().z : 0.0f;
        const float vz_out = Read<float>(b + 0xd8);
        float vz_in;
        std::memcpy(&vz_in, &vz_in_bits, sizeof(vz_in));
        std::lock_guard l{ g_stepLock };
        auto& s = g_step;
        ++s.frames;
        if (cleared) ++s.cleared;
        if (flags & 0x100) ++s.supported;
        if (s.have_z) {
            const float dz = z - s.last_z;
            if (dz > 0) s.up += dz; else s.down -= dz;
            if (std::fabs(dz) > 1e-4f) ++s.moved;
        }
        s.last_z = z;
        s.have_z = true;
        s.vz_in_min = (std::min)(s.vz_in_min, vz_in);
        s.vz_in_max = (std::max)(s.vz_in_max, vz_in);
        s.vz_out_min = (std::min)(s.vz_out_min, vz_out);
        s.vz_out_max = (std::max)(s.vz_out_max, vz_out);
        s.flags_or |= flags;
        s.flags_and &= flags;
    }
    return r;
}
void LogSteps() {
    StepSeen s;
    {
        std::lock_guard l{ g_stepLock };
        s = g_step;
        g_step = StepSeen{};
        g_step.last_z = s.last_z;
        g_step.have_z = s.have_z;
    }
    if (!s.frames) return;
    REX::INFO("  steps: {} frames, z moved in {} (up {:.2f} down {:.2f}) | vz before {:.1f}..{:.1f} after {:.1f}..{:.1f} | "
              "flags or {:X} and {:X} | supported {} | hold bits cleared {}{}", s.frames, s.moved, s.up, s.down,
              s.vz_in_min, s.vz_in_max, s.vz_out_min, s.vz_out_max, s.flags_or, s.flags_and, s.supported, s.cleared,
              g_unlock.load() ? " (experiment on)" : "");
}
std::uintptr_t ProxyHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const auto r = g_proxy.orig(a, b, c, d);    // v22b: nothing first (a float frame time is possible)
    Count(g_proxy, a);
    return r;
}
std::uintptr_t AnimHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    // v22b: nothing before the original - the animation update probably takes a float (the frame time) in xmm1,
    // which these integer pass-throughs only keep if no float register is touched first (v22 crashed the game)
    const auto r = g_anim.orig(a, b, c, d);
    Count(g_anim, a);
    return r;
}
std::uintptr_t GraphHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const auto r = g_graph.orig(a, b, c, d);    // v22b: nothing first (a float frame time is possible)
    Count(g_graph, a);
    return r;
}
// v7b: ProcessEvent(this = actor+0x38, event, source); the source is the sending graph's event source, graph +0x78
// (agent P: FUN_14221e870 sends through graph +0x78), so the graph is source - 0x78. Kept per actor (last seen).
std::mutex g_graphOfLock;
std::unordered_map<std::uintptr_t, std::uintptr_t> g_graphOf;
std::uintptr_t DeltaHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const bool mine = a && a - 0x38 == g_flyActor.load(std::memory_order_relaxed);
    if (mine && g_unlock.load(std::memory_order_relaxed)) {   // only pointers are passed here, so integer work first is safe
        const auto cc = g_flyCC.load(std::memory_order_relaxed);
        const auto f = cc ? Read<std::uint32_t>(cc + 0x320) : 0;
        if (f & kHoldBits) {
            const std::uint32_t nf = f & ~kHoldBits;
            std::memcpy(reinterpret_cast<void*>(cc + 0x320), &nf, sizeof(nf));
            ++g_moveCleared;
        }
    }
    const auto wb = mine ? FlyBits() : 0;
    const auto wz = mine ? FlyZ() : 0u;
    const auto r = g_delta.orig(a, b, c, d);
    if (mine) Watch(g_wDelta, wb, wz);
    Count(g_delta, a - 0x38);
    if (c) {
        std::lock_guard l{ g_graphOfLock };
        g_graphOf[a - 0x38] = c - 0x78;
    }
    return r;
}
std::uintptr_t MoveHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    // v22b: nothing before the original (a float frame time is likely); the watch and the clearing are in DeltaHook,
    // the transform-delta event this move runs from (agent P)
    const auto r = g_move.orig(a, b, c, d);
    Count(g_move, a);
    return r;
}
bool HookSlot(Counter& c, Pass_t* fn) {
    const auto slot = REL::Offset(c.slot - kImageBase).address();
    const auto have = Read<std::uintptr_t>(slot);
    const auto want = REL::Offset(c.want - kImageBase).address();
    if (have != want) {
        REX::ERROR("{}: slot holds {:X}, not {:X}; not counted", c.name, have, want);
        return false;
    }
    REL::Relocation<std::uintptr_t> at{ REL::Offset(c.slot - kImageBase) };
    c.orig = reinterpret_cast<Pass_t*>(at.write_vfunc(0, fn));
    REX::INFO("{} counted at {:X}", c.name, slot);
    return true;
}
std::unordered_map<std::uintptr_t, std::uint32_t> Take(Counter& c) {
    std::unordered_map<std::uintptr_t, std::uint32_t> out;
    std::lock_guard l{ c.lock };
    out.swap(c.calls);
    return out;
}

void HoverFollow(std::uintptr_t a_this, std::uintptr_t a_out);   // v26, defined after SafeRead
void FollowerUpdate(std::uintptr_t a_this, std::uintptr_t a_out) {
    g_update(a_this, a_out);
    HoverFollow(a_this, a_out);
    ++g_total_calls;
    std::lock_guard l{ g_lock };
    auto& s = g_followers[a_this];
    ++s.calls;
    s.state = Read<std::int32_t>(a_this + 0x18);
    s.path = Read<std::uintptr_t>(a_this + 0x20);
    if (s.path) {
        ++s.with_path;
        s.path_98 = Read<float>(s.path + 0x98);
        s.goal[0] = Read<float>(s.path + 0x60);
        s.goal[1] = Read<float>(s.path + 0x64);
        s.goal[2] = Read<float>(s.path + 0x68);
        s.goal_space = Read<std::uint32_t>(s.path + 0x6c);
    }
}

void LogLoad(std::uint32_t a_id, std::uintptr_t a, std::uintptr_t a_cc) {
    LoadSeen now;
    now.cell = Read<std::uintptr_t>(a + 0xb0);
    std::uint32_t cell_id = 0, cell_flags = 0;
    if (now.cell) {
        now.cell_state = Read<std::uint8_t>(now.cell + 0x4f);
        cell_flags = Read<std::uint32_t>(now.cell + 0x20);
        cell_id = reinterpret_cast<RE::TESForm*>(now.cell)->GetFormID();
    }
    const auto loaded = Read<std::uintptr_t>(a + 0xb8);
    std::uint32_t loaded_flags = 0;
    if (loaded) {
        now.root = Read<std::uintptr_t>(loaded + 0x8);
        loaded_flags = Read<std::uint32_t>(loaded + 0x20);
    }
    int level = -1, graphs = -1, active = -1;
    std::uintptr_t data = 0;
    if (const auto proc = Read<std::uintptr_t>(a + 0x228)) {
        level = Read<std::uint8_t>(proc + 0xe7);
        data = Read<std::uintptr_t>(proc + 0x8);
    }
    if (data) {
        now.graph = Read<std::uintptr_t>(data + 0x250);
        if (now.graph) {
            graphs = Read<std::int32_t>(now.graph + 0x30);
            active = Read<std::int32_t>(now.graph + 0x78);
        }
    }
    now.cc = a_cc;
    std::uintptr_t owner = 0;
    if (a_cc) {
        now.world = Read<std::uintptr_t>(a_cc + 0x10);
        owner = Read<std::uintptr_t>(a_cc + 0x440);
    }
    auto& was = g_loads[a_id];
    std::string changed;
    if (was.root != now.root) changed += " 3D";
    if (was.cc != now.cc) changed += " controller";
    if (was.world != now.world) changed += " world";
    if (was.graph != now.graph) changed += " graph";
    if (was.cell != now.cell || was.cell_state != now.cell_state) changed += " cell";
    REX::INFO("  load: cell {:08X} state {} sky {} | loaded {:X} 3D {:X} flags {:X} noanim {} | form flags {:X} skip {} "
              "life {} | process level {} | graph {:X} graphs {} active {} | world {:X} owner ok {}{}{}",
              cell_id, now.cell_state, (cell_flags & 0x2000) ? 1 : 0, loaded, now.root, loaded_flags,
              (loaded_flags & 0x200) ? 1 : 0, Read<std::uint32_t>(a + 0x20), (Read<std::uint32_t>(a + 0x378) >> 21) & 1,
              Read<std::uint32_t>(a + 0x290), level, now.graph, graphs, active, now.world, owner == a ? 1 : 0,
              changed.empty() ? "" : " CHANGED:", changed);
    was = now;
}

std::unordered_map<std::uintptr_t, std::uint32_t> g_float_now, g_proxy_now, g_move_now, g_anim_now, g_graph_now,
    g_delta_now;

// v7b: the graph that last sent the actor a motion event (see DeltaHook; v7 read process data +0x250 -> +0x40[active],
// which gave an address inside the game image - wrong) and the fields AnimationManager::Update FUN_14221f6e0 returns early on (agent P r4: +0x280 / +0x2a8
// null; 0 <= +0x2dc, +0x2e0 < +0x2dc and +0x2e8 == +0x2f8), with its own call count and the transform-delta count.
void LogGraph(std::uintptr_t a) {
    auto n = [](const std::unordered_map<std::uintptr_t, std::uint32_t>& m, std::uintptr_t k) {
        const auto it = m.find(k);
        return it == m.end() ? 0u : it->second;
    };
    std::uintptr_t g = 0;
    {
        std::lock_guard l{ g_graphOfLock };
        if (const auto it = g_graphOf.find(a); it != g_graphOf.end()) g = it->second;
    }
    if (!g) {
        REX::INFO("  graph: none seen yet (no motion event so far)");
        return;
    }
    REX::INFO("  graph {:X}: steps {} deltas {} | 280 {:X} 2a8 {:X} | 2dc {:.3f} 2e0 {:.3f} 2e4 {:.3f} 2e8 {} 2f8 {} | "
              "270 {} 3bc {}",
              g, n(g_graph_now, g), n(g_delta_now, a), Read<std::uintptr_t>(g + 0x280), Read<std::uintptr_t>(g + 0x2a8),
              Read<float>(g + 0x2dc), Read<float>(g + 0x2e0), Read<float>(g + 0x2e4), Read<std::int32_t>(g + 0x2e8),
              Read<std::int32_t>(g + 0x2f8), Read<std::int32_t>(g + 0x270), Read<std::uint8_t>(g + 0x3bc));
}

// v5: the minimal-update gate FUN_141a850a0 checks (agent P): actor+0x378 bit 21 set = no animation update this frame,
// written from bMinimalUpdateOnFullOcclusion:AI (byte 0x145f44530) && actor+0x4d8 bit 0x4 (fully occluded; 0x1 3D not
// visible, 0x2 line of sight blocked, 0x8 faded). UpdateAnimation also needs byte +0xd2 == 2 and form flags without
// 0x20 / 0x800.
void LogGate(std::uintptr_t a) {
    const auto it = g_anim_now.find(a);
    const auto form = Read<std::uint32_t>(a + 0x20);
    const auto f208 = Read<std::uint32_t>(a + 0x208);
    REX::INFO("  gate: animation updates {} | minimal {} (378 {:X}) occlusion {:X} los timer {:.2f} | d2 {} form 20 {} "
              "800 {} | 208 bit0 {} bit26 {} | setting {}",
              it == g_anim_now.end() ? 0u : it->second, (Read<std::uint32_t>(a + 0x378) >> 21) & 1,
              Read<std::uint32_t>(a + 0x378), Read<std::uint32_t>(a + 0x4d8) & 0xF, Read<float>(a + 0x2bc),
              Read<std::uint8_t>(a + 0xd2), (form >> 5) & 1, (form >> 11) & 1, f208 & 1, (f208 >> 26) & 1,
              Read<std::uint8_t>(REL::Offset(0x145f44530 - kImageBase).address()));
}

void LogGround(std::uintptr_t a, std::uintptr_t cc) {
    auto n = [](const std::unordered_map<std::uintptr_t, std::uint32_t>& m, std::uintptr_t k) {
        const auto it = m.find(k);
        return it == m.end() ? 0u : it->second;
    };
    if (!cc) return;
    const auto flags = Read<std::uint32_t>(cc + 0x320);
    REX::INFO("  ground: calls move {} update {} floating {} | cc vtable {:X} flags {:X} supported {} gravity {} "
              "keyframed {} req {:X} | normal {:.2f} {:.2f} {:.2f} | 4b4 {} 4b5 {} | actor 37c {:X} 4b0 {:X}",
              n(g_move_now, a), n(g_proxy_now, cc), n(g_float_now, cc), Read<std::uintptr_t>(cc), flags,
              (flags >> 8) & 1, (flags >> 15) & 1, (flags >> 17) & 1, Read<std::uint32_t>(cc + 0x324),
              Read<float>(cc + 0x170), Read<float>(cc + 0x174), Read<float>(cc + 0x178),
              Read<std::uint8_t>(cc + 0x4b4), Read<std::uint8_t>(cc + 0x4b5), Read<std::uint32_t>(a + 0x37c),
              Read<std::uint32_t>(a + 0x4b0));
}

// v8: every event sent to a flyer's graph through the Actor's graph holder (IAnimationGraphManagerHolder at Actor+0x60,
// vtable 0x144cb8d18, slot 1 = 0x140f09f60, checked in the exe: it takes (holder, name, r8 byte) - the third argument
// is logged too, since v6 called it with one). Logged as it happens, repeats of the same event folded into a count.
using Notify_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
Notify_t* g_notify = nullptr;
std::mutex g_notifyLock;
std::string g_lastEvent;
std::uint32_t g_lastRepeats = 0;

std::uintptr_t NotifyHook(std::uintptr_t a_holder, std::uintptr_t a_name, std::uintptr_t a_arg, std::uintptr_t a_d) {
    const auto r = g_notify(a_holder, a_name, a_arg, a_d);
    const auto actor = a_holder - 0x60;
    if (((Read<std::uint32_t>(actor + kActorFlyBits) >> 14) & 7) == 0 || !a_name) return r;
    const char* name = reinterpret_cast<const RE::BSFixedString*>(a_name)->c_str();
    std::string ev = std::format("{:08X} {} arg {} -> {}", reinterpret_cast<RE::Actor*>(actor)->GetFormID(), name ? name : "(null)",
                                 a_arg & 0xFF, r & 0xFF);
    std::lock_guard l{ g_notifyLock };
    if (ev == g_lastEvent) {
        ++g_lastRepeats;
        return r;
    }
    if (g_lastRepeats) REX::INFO("  event: (previous repeated {} more times)", g_lastRepeats);
    REX::INFO("  event: {}", ev);
    g_lastEvent = ev;
    g_lastRepeats = 0;
    return r;
}

void HookNotify() {
    const auto slot = REL::Offset(0x144cb8d18 + 8 - kImageBase).address();
    const auto want = REL::Offset(0x140f09f60 - kImageBase).address();
    if (Read<std::uintptr_t>(slot) != want) {
        REX::ERROR("graph notify slot holds {:X}, not {:X}; events not logged", Read<std::uintptr_t>(slot), want);
        return;
    }
    REL::Relocation<std::uintptr_t> at{ REL::Offset(0x144cb8d18 + 8 - kImageBase) };
    g_notify = reinterpret_cast<Notify_t*>(at.write_vfunc(0, NotifyHook));
    REX::INFO("graph events of flyers logged (slot {:X})", slot);
}

// v6 freeze check (owner: "Yes", 2026-12-15; v9 order): a flyer that has not moved for 3 logging ticks (3 s) gets the
// graph event ActionEnd (the dodge exit), 5 s later AttackEnd, 5 s later FlyStartCruise if still stuck, through the graph holder's notify call (what the console's sae
// does; the holder is Actor+0x60, IAnimationGraphManagerHolder in the game's RTTI, checked). Logs what the graph
// accepted and when the flyer moves again. Papyrus PlayIdle of a parentless IDLE was refused by the game.
struct Stuck {
    float x = 0, y = 0, z = 0;
    int still = 0;
    int stage = 0;
};
std::unordered_map<std::uint32_t, Stuck> g_stuck;

void SendEvent(RE::Actor* a_actor, const char* a_name, int a_still) {
    auto* holder = static_cast<RE::IAnimationGraphManagerHolder*>(a_actor);
    RE::BSFixedString name(a_name);
    // v9: call the original with its third argument set (0x140f09f60 reads r8 as a byte; CommonLibSF's declaration
    // leaves it unset)
    const bool ok = g_notify ? (g_notify(reinterpret_cast<std::uintptr_t>(holder), reinterpret_cast<std::uintptr_t>(&name),
                                         0, 0) & 0xFF) != 0
                             : holder->NotifyAnimationGraphImpl(name);
    REX::INFO("  freeze check: {} s still, sent {} - graph accepted {}", a_still, a_name, ok ? 1 : 0);
}

void FreezeCheck(RE::Actor* a_actor, const RE::NiPoint3& a_pos) {
    auto& s = g_stuck[a_actor->GetFormID()];
    const bool moved = std::abs(a_pos.x - s.x) + std::abs(a_pos.y - s.y) + std::abs(a_pos.z - s.z) > 0.01f;
    s.x = a_pos.x;
    s.y = a_pos.y;
    s.z = a_pos.z;
    if (moved) {
        if (s.stage > 0) REX::INFO("  freeze check: moving again after {} s still (stage {})", s.still, s.stage);
        s.still = 0;
        s.stage = 0;
        return;
    }
    ++s.still;
    if (s.still == 3) {
        s.stage = 1;
        REX::INFO("  freeze check: frozen at {:.2f} {:.2f} {:.2f}", a_pos.x, a_pos.y, a_pos.z);
        SendEvent(a_actor, "ActionEnd", s.still);
    } else if (s.still == 8 && s.stage == 1) {
        s.stage = 2;
        SendEvent(a_actor, "AttackEnd", s.still);
    } else if (s.still == 13 && s.stage == 2) {
        s.stage = 3;
        SendEvent(a_actor, "FlyStartCruise", s.still);
    } else if (s.still == 18 && s.stage == 3) {
        s.stage = 4;
        REX::INFO("  freeze check: still stuck 5 s after FlyStartCruise");
    }
}

// v10 (2026-12-18): why the flight combat tree never leaves its Orbit (agent S, Ghidra; CanFly and the busy check
// decompiled and checked by Claude). The tree (FUN_141d2ea70) runs Orbit -> Attack Selector (hover / dive / flying
// attack ...) only while CanFly holds, and an Orbit ends after its timer only when the busy check is false. Called on
// the main thread (this logger runs as an SFSE task). CanFly FUN_1418db1e0: race flag +0x4b0 0x80, graph bool
// "Injured" false, +0xfc bit 0x80 (allow flying) set and bit 0x10 clear, health > 0. Busy FUN_14198be00: an item state,
// a magic caster with a spell in progress (casters +0x308..+0x320, caster +0x128), +0xfc bit 0x100, graph flags.
using ActorPred_t = std::uint8_t(std::uintptr_t);
using GraphFlag_t = std::uint8_t(std::uintptr_t, std::uint32_t);
void LogDecision(std::uintptr_t a) {
    static auto* canFly = reinterpret_cast<ActorPred_t*>(REL::Offset(0x1418db1e0 - kImageBase).address());
    static auto* busy = reinterpret_cast<ActorPred_t*>(REL::Offset(0x14198be00 - kImageBase).address());
    static auto* graphFlag = reinterpret_cast<GraphFlag_t*>(REL::Offset(0x140f0c480 - kImageBase).address());
    const auto fc = Read<std::uint32_t>(a + 0xfc);
    std::string casters;
    for (int i = 0; i < 4; ++i) {
        const auto c = Read<std::uintptr_t>(a + 0x308 + 8 * i);
        casters += c ? std::format(" {:X}", Read<std::uintptr_t>(c + 0x128)) : " -";
    }
    // v11: the combat Movement tree (FUN_141d84110, checked by Claude) runs "Cannot Move" (idle + track target) before
    // "Flight Link": its test is NOT Actor vfunc +0x618 (FUN_1418e4440) = vfunc +0x610 (FUN_1418e4320) && !(+0x37c bit
    // 15) && !FUN_1419160b0(actor, 1) (support-surface check). All three are read-only queries.
    using Vf_t = std::uint8_t(std::uintptr_t);
    using Surf_t = std::uint8_t(std::uintptr_t, std::uint8_t);
    static auto* surface = reinterpret_cast<Surf_t*>(REL::Offset(0x1419160b0 - kImageBase).address());
    const auto vt = Read<std::uintptr_t>(a);
    const auto canMove = reinterpret_cast<Vf_t*>(Read<std::uintptr_t>(vt + 0x618))(a) & 1;
    const auto canAct = reinterpret_cast<Vf_t*>(Read<std::uintptr_t>(vt + 0x610))(a) & 1;
    const auto ctrl = Read<std::uintptr_t>(a + 0x240);
    REX::INFO("  movement: canmove {} (610 {} 37c.15 {} surface {}) | +208 {} | controller set {} | +4b0 {:X}", canMove,
              canAct, (Read<std::uint32_t>(a + 0x37c) >> 15) & 1, surface(a, 1) & 1, Read<std::int32_t>(a + 0x208),
              ctrl ? Read<std::int32_t>(ctrl + 0xc0) : -1, Read<std::uint32_t>(a + 0x4b0));
    REX::INFO("  decision: canfly {} busy {} | race flies {} | fc {:X} (allow {} bit10 {} block {}) | casters{} | graph "
              "1000 {} 20000000 {}",
              canFly(a) & 1, busy(a) & 1, (Read<std::uint32_t>(a + 0x4b0) >> 7) & 1, fc, (fc >> 7) & 1, (fc >> 4) & 1,
              (fc >> 8) & 1, casters, graphFlag(a + 0x60, 0x1000) & 1, graphFlag(a + 0x60, 0x20000000) & 1);
}

// v20 (2026-12-18): the dragon's combat inventory (agent S report9; the slot fill FUN_140b601a0 checked by Claude: it
// copies the race's (vfunc +0x580) entries at race +0x5a8, count +0x5a0, 0x10 bytes each, first qword = the slot).
// Combat controller = actor +0x250, inventory = controller +0xa8. Arrays {u32 count, u32 cap, T* data}: slots +0x98 /
// +0xa0 (forms), items of type t at +0x08 + t*0x10 (pointers; item form +0x10, type (+0x24 >> 8) & 0xF, slot mask u16
// +0x30), usable-slot masks u16 +0x194 / +0x196. Race weapon-type mask u32 at (actor +0x358) +0x5b0. Every 5th second.
// the item layout is a supported reading, not verified: every read here is checked against committed, readable memory
extern "C" __declspec(dllimport) std::size_t __stdcall VirtualQuery(const void*, void*, std::size_t);
struct MemInfo { void* base; void* allocBase; std::uint32_t allocProtect; std::uint16_t partition; std::size_t size; std::uint32_t state, protect, type; };
template <class T>
T SafeRead(std::uintptr_t a_addr) {
    if (a_addr < 0x10000) return T{};
    MemInfo mi{};
    if (!VirtualQuery(reinterpret_cast<const void*>(a_addr), &mi, sizeof(mi)) || mi.state != 0x1000 /* MEM_COMMIT */ ||
        (mi.protect & (0x01 | 0x100)) /* NOACCESS | GUARD */ ||
        a_addr + sizeof(T) > reinterpret_cast<std::uintptr_t>(mi.base) + mi.size)
        return T{};
    return Read<T>(a_addr);
}
std::uint32_t FormId(std::uintptr_t f) { return f ? SafeRead<std::uint32_t>(f + 0x28) : 0; }

// v26 (2026-12-18): the flight follower on hover paths (agent V's layout, B = this - 0x38 of the speed step
// FUN_142771e80 hooked above: B+0x50 state, +0x54 progress, +0x58 request, +0x70 next node, +0x78/+0x80 chunk points,
// +0x88/+0x90 spline samples {x, y, z, length so far}, +0xb0). A hover request has (req+0x8a & 0x1c) == 4. Logged
// after the game's own step (nothing runs before it), on a state change, a new request and every half second.
struct HoverFollowSeen {
    std::uintptr_t req = 0;
    std::int32_t state = -1;
    std::chrono::steady_clock::time_point last{};
    std::uint32_t frames = 0;
};
std::mutex g_hfLock;
std::unordered_map<std::uintptr_t, HoverFollowSeen> g_hf;
float Wrap(float a) { const float t = 6.2831853f; a = std::fmod(a, t); return a < 0 ? a + t : a; }
void HoverFollow(std::uintptr_t a_this, std::uintptr_t a_out) {
    const auto req = SafeRead<std::uintptr_t>(a_this + 0x20);
    if (!req || (SafeRead<std::uint8_t>(req + 0x8a) & 0x1c) != 4) return;
    const auto B = a_this - 0x38;
    const auto state = SafeRead<std::int32_t>(B + 0x50);
    const auto now = std::chrono::steady_clock::now();
    {
        std::lock_guard l{ g_hfLock };
        auto& h = g_hf[a_this];
        ++h.frames;
        const bool fresh = h.req != req, changed = h.state != state;
        if (!fresh && !changed && now - h.last < std::chrono::milliseconds(500)) return;
        h.req = req; h.state = state; h.last = now;
        if (fresh) REX::INFO("follow: new hover request {:X} on follower {:X}", req, a_this);
        h.frames = 0;
    }
    const float prog = SafeRead<float>(B + 0x54);
    const auto s0 = SafeRead<std::uintptr_t>(B + 0x88), s1 = SafeRead<std::uintptr_t>(B + 0x90);
    const auto c0 = SafeRead<std::uintptr_t>(B + 0x78), c1 = SafeRead<std::uintptr_t>(B + 0x80);
    const bool sp = s1 > s0 && s1 - s0 < 0x100000;   // begin / end pointers (else logged raw)
    const float len = sp ? SafeRead<float>(s1 - 4) : -1.0f;
    const float gx = SafeRead<float>(req + 0x60), gy = SafeRead<float>(req + 0x64), gz = SafeRead<float>(req + 0x68);
    const float goalYaw = SafeRead<float>(req + 0x50);
    float lx = 0, ly = 0, lz = 0;
    if (c1 > c0 && c1 - c0 < 0x100000) {   // the last chunk point: 12- or 16-byte entries, both logged as the end - 16
        lx = SafeRead<float>(c1 - 16); ly = SafeRead<float>(c1 - 12); lz = SafeRead<float>(c1 - 8);
    }
    const auto act = g_flyActor.load(std::memory_order_relaxed);
    const float ax = act ? SafeRead<float>(act + 0x8c) : 0, ay = act ? SafeRead<float>(act + 0x90) : 0,
                az = act ? SafeRead<float>(act + 0x94) : 0, yaw = act ? SafeRead<float>(act + 0x88) : 0;
    float dyaw = std::fabs(Wrap(yaw) - Wrap(goalYaw));
    if (dyaw > 3.14159265f) dyaw = 6.2831853f - dyaw;
    const float d = std::sqrt((ax - gx) * (ax - gx) + (ay - gy) * (ay - gy) + (az - gz) * (az - gz));
    REX::INFO("follow: state {} | progress {:.1f} of {:.1f} m (samples {} {:X}..{:X}) | next node {} | goal speed {:.2f} | "
              "speed out {:.2f} | dragon {:.1f} m from the path end | yaw off the hover heading {:.1f} deg | "
              "last chunk point {:.1f} {:.1f} {:.1f} vs end {:.1f} {:.1f} {:.1f} | +0xb0 {:X}",
              state, prog, len, sp ? (s1 - s0) / 16 : 0, s0, s1, SafeRead<std::uint32_t>(B + 0x70),
              SafeRead<float>(req + 0x98), a_out > 0x10000 ? SafeRead<float>(a_out) : -1.0f, d, dyaw * 57.29578f,
              lx, ly, lz, gx, gy, gz, SafeRead<std::uintptr_t>(B + 0xb0));
}

// v26: the hover node's exit (vtable 0x144cec188 slot 3, FUN_141d36f50; agent V), with its combat path's state
using HoverExit_t = void(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);   // (?, context, ?, ?) as decompiled
HoverExit_t* g_hoverExit = nullptr;
void HoverExit(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    // integer reads only before the game's own exit runs; the line is written after it
    const auto node = b ? Read<std::uint32_t>(b + 0x120) + Read<std::uintptr_t>(b) : 0;
    const auto path = node ? Read<std::uintptr_t>(node) : 0;
    const auto st = path ? Read<std::int32_t>(path + 0x14) : -99;
    const auto t = node ? Read<std::uint32_t>(node + 0x14) : 0;
    g_hoverExit(a, b, c, d);
    float tf; std::memcpy(&tf, &t, sizeof(tf));
    REX::INFO("hover: node {:X} exits (combat path {:X} state {}, node timer {:.2f})", node, path, st, tf);
}

void LogInventory(std::uintptr_t a) {
    static int tick = 0;
    if (tick++ % 5) return;
    const auto race = SafeRead<std::uintptr_t>(a + 0x358);
    std::string rs;
    if (race) {
        const auto n = SafeRead<std::uint32_t>(race + 0x5a0);
        const auto d = SafeRead<std::uintptr_t>(race + 0x5a8);
        for (std::uint32_t i = 0; d && i < n && i < 16; ++i) rs += std::format(" {:X}", FormId(SafeRead<std::uintptr_t>(d + 0x10 * i)));
        rs = std::format("race {:X} slots {}:{} | weapon-type mask {:X}", FormId(race), n, rs, SafeRead<std::uint32_t>(race + 0x5b0));
    }
    const auto cc = SafeRead<std::uintptr_t>(a + 0x250);
    const auto inv = cc ? SafeRead<std::uintptr_t>(cc + 0xa8) : 0;
    if (!inv) {
        REX::INFO("  combat inventory: none (controller {:X}) | {}", cc, rs);
        return;
    }
    std::string sl;
    const auto sn = SafeRead<std::uint32_t>(inv + 0x98);
    const auto sd = SafeRead<std::uintptr_t>(inv + 0xa0);
    for (std::uint32_t i = 0; sd && i < sn && i < 16; ++i) sl += std::format(" {:X}", FormId(SafeRead<std::uintptr_t>(sd + 8 * i)));
    std::string it;
    for (int t = 0; t < 7; ++t) {
        const auto n = SafeRead<std::uint32_t>(inv + 0x08 + t * 0x10);
        const auto d = SafeRead<std::uintptr_t>(inv + 0x10 + t * 0x10);
        for (std::uint32_t i = 0; d && i < n && i < 8; ++i) {
            const auto item = SafeRead<std::uintptr_t>(d + 8 * i);
            if (!item) continue;
            it += std::format(" [{} {:X} type {} slots {:X}]", t, FormId(SafeRead<std::uintptr_t>(item + 0x10)),
                              (SafeRead<std::uint32_t>(item + 0x24) >> 8) & 0xF, SafeRead<std::uint16_t>(item + 0x30));
        }
    }
    REX::INFO("  combat inventory {:X}: slots {}:{} | masks {:X} {:X} | items{} | {}", inv, sn, sl,
              SafeRead<std::uint16_t>(inv + 0x194), SafeRead<std::uint16_t>(inv + 0x196), it.empty() ? " none" : it, rs);
}
// v29 (2026-12-19; agent W, the starred parts checked by Claude): *the actor's movement type is FUN_1418ed290(actor):
// the graph's name looked up by MNAM, else the race's WKMV / FLMV ...; *its speeds are the race's MTYP / SPED override
// for that exact type (race +0x950 count, +0x958 entries of 0x108 bytes {MOVT*, 63 floats}) or the type's own (+0x40);
// *the movement data cache is process (actor +0x228) +0x10 -> +0x150 (name), floats after it (agent W: +0x158), valid
// while +0x581 is 0. Logged every 5 s per flyer: what each of them holds, forward row stand / walk / jog / run / sprint.
std::string Fwd(std::uintptr_t f) {
    if (!f) return "-";
    return std::format("{:.1f} / {:.1f} / {:.1f} / {:.1f} / {:.1f}", SafeRead<float>(f), SafeRead<float>(f + 4),
                       SafeRead<float>(f + 8), SafeRead<float>(f + 12), SafeRead<float>(f + 16));
}
void LogSpeeds(RE::Actor* actor, std::uintptr_t a) {
    static std::unordered_map<std::uintptr_t, int> tick;
    if (tick[a]++ % 5) return;
    using Pick_t = std::uintptr_t(std::uintptr_t);
    const auto mt = reinterpret_cast<Pick_t*>(REL::Offset(0x1418ed290 - kImageBase).address())(a);
    const auto vt = Read<std::uintptr_t>(a);
    const auto race = (*reinterpret_cast<std::uintptr_t (**)(std::uintptr_t)>(vt + 0x580))(a);
    const auto n = race ? SafeRead<std::uint32_t>(race + 0x950) : 0;
    const auto ent = race ? SafeRead<std::uintptr_t>(race + 0x958) : 0;
    std::string over;
    for (std::uint32_t i = 0; i < n && i < 4 && ent; ++i) {
        const auto e = ent + i * 0x108;
        over += std::format(" [{:08X}: {}]", FormId(SafeRead<std::uintptr_t>(e)), Fwd(e + 8));
    }
    const auto proc = SafeRead<std::uintptr_t>(a + 0x228);
    const auto mid = proc ? SafeRead<std::uintptr_t>(proc + 0x10) : 0;
    REX::INFO("speed: actor {:08X} race {:08X} | movement type in use {:08X}: own {} | race overrides {}{} | cache "
              "(stale {}) {}", actor->GetFormID(), FormId(race), FormId(mt), Fwd(mt ? mt + 0x40 : 0), n, over,
              mid ? static_cast<int>(SafeRead<std::uint8_t>(mid + 0x581)) : -1, Fwd(mid ? mid + 0x158 : 0));
}

void HookDrawVf(std::uintptr_t a);
void LogFlyers() {
    auto* pl = RE::ProcessLists::GetSingleton();
    if (!pl) return;
    static bool counters = false;
    if (!counters) {   // after every plugin's load checks: S2SFlight checks the Floating slot at kPostDataLoad
        counters = true;
        HookSlot(g_float, FloatHook);
        HookSlot(g_proxy, ProxyHook);
        HookSlot(g_move, MoveHook);
        HookSlot(g_anim, AnimHook);
        HookSlot(g_graph, GraphHook);
        HookSlot(g_delta, DeltaHook);
        HookNotify();
    }
    g_float_now = Take(g_float);
    g_proxy_now = Take(g_proxy);
    g_move_now = Take(g_move);
    g_anim_now = Take(g_anim);
    g_graph_now = Take(g_graph);
    g_delta_now = Take(g_delta);
    int flyers = 0;
    const auto& high = *reinterpret_cast<const RE::BSTArray<RE::BSPointerHandle<RE::Actor>>*>(
        reinterpret_cast<std::uintptr_t>(pl) + kHighActors);
    for (auto& h : high) {
        auto actor = h.get();
        if (!actor) continue;
        const auto a = reinterpret_cast<std::uintptr_t>(actor.get());
        const auto fly = (Read<std::uint32_t>(a + kActorFlyBits) >> 14) & 7;
        if (fly == 0) continue;
        ++flyers;
        LogSpeeds(actor.get(), a);
        const auto ctrl = Read<std::uintptr_t>(a + kActorController);
        const auto pos = actor->GetPosition();
        const auto* base = actor->GetBaseObject().get();
        std::uintptr_t cc = 0;
        if (const auto p1 = Read<std::uintptr_t>(a + kActorCharProxy))
            if (const auto p2 = Read<std::uintptr_t>(p1 + 0x8)) cc = Read<std::uintptr_t>(p2 + 0x458);
        REX::INFO("actor {:08X} (base {:08X}) fly {} pos {:.2f} {:.2f} {:.2f} controller {:X} mode {} set {} flying {}",
                  actor->GetFormID(), base ? base->GetFormID() : 0, fly, pos.x, pos.y, pos.z, ctrl,
                  ctrl ? static_cast<int>(Read<std::uint8_t>(ctrl + 0x5c)) : -1,
                  ctrl ? Read<std::int32_t>(ctrl + 0xc0) : -1, ctrl ? static_cast<int>(Read<std::uint8_t>(ctrl + 0xc4)) : -1);
        if (cc)
            REX::INFO("  char controller {:X}: state {} pending {} +110 {:.2f} forward {:.2f} {:.2f} {:.2f} output velocity "
                      "{:.2f} {:.2f} {:.2f}", cc, Read<std::uint32_t>(cc + 0x2e8), Read<std::uint32_t>(cc + 0x328), Read<float>(cc + 0x110), Read<float>(cc + 0xb0),
                      Read<float>(cc + 0xb4), Read<float>(cc + 0xb8), Read<float>(cc + 0xd0), Read<float>(cc + 0xd4),
                      Read<float>(cc + 0xd8));
        else
            REX::INFO("  no character controller");
        g_flyCC.store(cc);
        g_flyActor.store(a);
        {
            static auto first = std::chrono::steady_clock::now();
            if (false && std::chrono::steady_clock::now() - first >= std::chrono::seconds(60)) {   // v24: no experiment
                g_fikOff.store(true);   // v23: the bit clearing (g_unlock) stays off - it changed nothing in runs 34 / 37
                REX::INFO("  EXPERIMENT ON: the foot-IK byte is now cleared around each position write of this flyer");
            }
        }
        LogSteps();
        LogFik(a);
        LogWatch();
        if (const auto mc = g_moveCleared.exchange(0)) REX::INFO("  hold bits cleared before the transform-delta event (the actor's move): {}", mc);
        LogLoad(actor->GetFormID(), a, cc);
        LogGround(a, cc);
        LogGate(a);
        LogDecision(a);
        HookDrawVf(a);
        LogInventory(a);
        LogGraph(a);
        FreezeCheck(actor.get(), pos);
    }
    if (flyers == 0 && ++g_empty_logs <= 5) REX::INFO("{} high actors, none in a fly state", high.size());
    std::unordered_map<std::uintptr_t, FollowerSeen> seen;
    {
        std::lock_guard l{ g_lock };
        seen.swap(g_followers);
    }
    if (flyers || !seen.empty())
        REX::INFO("  {} flying actors; flight path follower ran for {} agents this second ({} calls in all)", flyers,
                  seen.size(), g_total_calls.load());
    for (const auto& [self, s] : seen)
        REX::INFO("  follower {:X}: {} updates, {} with a path, state {}, path {:X} +98 {:.3f} goal {:.2f} {:.2f} {:.2f} "
                  "space {}", self, s.calls, s.with_path, s.state, s.path, s.path_98, s.goal[0], s.goal[1], s.goal[2],
                  s.goal_space);
}

// v12 (2026-12-18): every hover attempt of the flight combat tree (agent S; call sites checked by Claude). The Hover
// node (vtable 0x144cec188) slot 2 FUN_141d36ee0 bumps the hovering count DAT_1461f2b0c and calls the hover start
// FUN_141d30880, which needs an exterior worldspace and count < 2, then searches hover points (FUN_140bc2400, called
// at 0x141d30d4b: worldspace, centre xyz, clearance R x scale, ..., out {count, ..., data +0x10}) and tries up to 8 of
// them (FUN_1410f0640 at 0x141d31006: line of sight from the point to the target). Logged as they happen.
using HoverInit_t = void(std::uintptr_t, std::uintptr_t);
HoverInit_t* g_hoverInit = nullptr;
std::atomic<std::uint32_t> g_hoverStarts{ 0 };
void HoverInit(std::uintptr_t a, std::uintptr_t b) {
    const auto n = ++g_hoverStarts;
    REX::INFO("hover: start #{} (hovering count before {})", n,
              Read<std::int32_t>(REL::Offset(0x1461f2b0c - kImageBase).address()));
    g_hoverInit(a, b);
    REX::INFO("hover: start #{} returned (hovering count {})", n,
              Read<std::int32_t>(REL::Offset(0x1461f2b0c - kImageBase).address()));
}
using Points_t = void(std::uintptr_t, float*, float, float, float, float, std::uint32_t*);
Points_t* g_points = nullptr;
// v21: Skyrim's hover ring. Starfield searches hover points at a horizontal distance from the target in
// [inv+0x164 - 4, inv+0x168 + 4] (agent T; the loads at 0x141d30b0a..0x141d30b1e checked by Claude): XMM3 = min, the
// 5th argument = max; both inventory ranges are 0 for the dragon (no combat item chosen), so it hovered on top of the
// player. Skyrim's dragon stood exactly 21.1 m away horizontally in all 10 hovers of the Skyrim trace (run 9, 7.9 -
// 20.9 m up), so the search gets 21.1 +- 1 m here (an experiment in the diagnostic; the converter will carry it).
constexpr float kHoverRingM = 21.1f;
constexpr float kHoverRingTolM = 1.0f;
void Points(std::uintptr_t ws, float* c, float r, float p4, float p5, float p6, std::uint32_t* out) {
    // v24: log only - S2SFlight now sets Skyrim's ring (from the converted data) when the search has no item range
    g_points(ws, c, r, p4, p5, p6, out);
    REX::INFO("hover: point search world {:X} centre {:.1f} {:.1f} {:.1f} clearance {:.2f} args {:.2f} {:.2f} {:.2f} -> "
              "{} candidates", ws, c[0], c[1], c[2], r, p4, p5, p6, out ? out[0] : 0);
}
using Accept_t = std::uint8_t(std::uintptr_t, float*);
Points_t* g_points2 = nullptr;
void Points2(std::uintptr_t ws, float* c, float r, float p4, float p5, float p6, std::uint32_t* out) {
    g_points2(ws, c, r, p4, p5, p6, out);
    REX::INFO("hover: strafe point search (ring as asked {:.1f}..{:.1f}) -> {} candidates", p4, p5, out ? out[0] : 0);
}
Accept_t* g_accept = nullptr;
std::uint8_t Accept(std::uintptr_t a, float* p) {
    const auto r = g_accept(a, p);
    REX::INFO("hover: candidate {:.1f} {:.1f} {:.1f} -> {}", p[0], p[1], p[2], r & 1 ? "accepted" : "refused");
    return r;
}

// v23 (2026-12-18): the foot-IK height hold (agent U; the hold at 0x141b0321c..0x141b03301 checked by Claude). The
// actor's MoveFinish sink FUN_141953f60 calls FUN_141b031f0(actor, xyz) at 0x141954484, the one place physics writes a
// flying actor's position (data.location +0x8c..+0x94). It keeps the actor's current z (x / y still apply) when the
// controller is not keyframed, the active graph is an AnimationManager whose BGSFootIkImplementation (+0x2b8) has
// byte +0x15 set, and the graph flags (+0x350) lack 0x200000000 ("Disable Foot IK"). Logged per second; 60 s after the
// first flight the byte is cleared around the call for the dragon (restored after) - the experiment.
using SetPos_t = void(std::uintptr_t, const float*);
SetPos_t* g_setPos = nullptr;
std::atomic<bool> g_fikOff{ false };
struct FikSeen {
    std::uint32_t calls = 0, held = 0, fik = 0, has3ba = 0, noIkFlag = 0, lod = 0, fc = 0, noGraph = 0, cleared = 0;
    float maxHeld = 0;
};
std::mutex g_fikLock;
FikSeen g_fik;
std::uintptr_t FikGraph(std::uintptr_t actor) {
    const auto p1 = SafeRead<std::uintptr_t>(actor + 0x228);
    const auto p2 = p1 ? SafeRead<std::uintptr_t>(p1 + 0x8) : 0;
    if (!p2) return 0;
    // v23b: the holder's vfunc 0x18 (FUN_1418f0fc0) returns the pointer stored at +0x250, not its address (v23 missed)
    const auto mgr = SafeRead<std::uintptr_t>(p2 + 0x250);
    if (!mgr) return 0;
    const auto cnt = SafeRead<std::uint32_t>(mgr + 0x30);
    const auto idx = SafeRead<std::uint32_t>(mgr + 0x78);
    if (idx >= cnt || cnt > 64) return 0;
    const auto arr = SafeRead<std::int32_t>(mgr + 0x38) < 0 ? mgr + 0x40 : SafeRead<std::uintptr_t>(mgr + 0x40);
    const auto g = arr ? SafeRead<std::uintptr_t>(arr + 8 * idx) : 0;
    if (!g) return 0;
    if (SafeRead<std::uintptr_t>(g) != REL::Offset(0x144d4e678 - kImageBase).address()) {
        static std::atomic<int> told{ 0 };
        if (told++ < 3)
            REX::INFO("  foot IK: active graph {:X} has vtable {:X}, not AnimationManager's (manager {:X}, {} of {})", g,
                      SafeRead<std::uintptr_t>(g) - REL::Offset(0).address() + kImageBase, mgr, idx, cnt);
        return 0;
    }
    return g;
}
void SetPos(std::uintptr_t actor, const float* xyz) {   // pointer arguments only: work before the original is safe
    if (!actor || actor != g_flyActor.load(std::memory_order_relaxed)) {
        g_setPos(actor, xyz);
        return;
    }
    const auto g = FikGraph(actor);
    const auto fik = g ? SafeRead<std::uintptr_t>(g + 0x2b8) : 0;
    const auto on = fik ? SafeRead<std::uint8_t>(fik + 0x15) : 0;
    const bool clear = false;   // v24: log only - S2SFlight switches the hold off for flyers
    if (clear) *reinterpret_cast<std::uint8_t*>(fik + 0x15) = 0;
    const float want = xyz ? xyz[2] : 0.0f;
    g_setPos(actor, xyz);
    if (clear) *reinterpret_cast<std::uint8_t*>(fik + 0x15) = static_cast<std::uint8_t>(on);
    const float z = Read<float>(actor + 0x94);
    std::lock_guard l{ g_fikLock };
    auto& s = g_fik;
    ++s.calls;
    if (!g) ++s.noGraph;
    if (on) ++s.fik;
    if (clear) ++s.cleared;
    if (g && SafeRead<std::uint8_t>(g + 0x3ba)) ++s.has3ba;
    if (g && (SafeRead<std::uint64_t>(g + 0x350) & 0x200000000ull)) ++s.noIkFlag;
    if (SafeRead<std::uint32_t>(actor + 0x208) & 0x2000000) ++s.lod;
    if (SafeRead<std::uint32_t>(actor + 0xfc) & 0x4000) ++s.fc;
    const float d = want - z;
    if (d > 0.001f || d < -0.001f) {
        ++s.held;
        s.maxHeld = (std::max)(s.maxHeld, d < 0 ? -d : d);
    }
}
void LogFik(std::uintptr_t a) {
    FikSeen s;
    {
        std::lock_guard l{ g_fikLock };
        s = g_fik;
        g_fik = FikSeen{};
    }
    const auto pl = RE::PlayerCharacter::GetSingleton();
    float dist = -1;
    if (pl) {
        const auto pp = pl->GetPosition();
        const float dx = Read<float>(a + 0x8c) - pp.x, dy = Read<float>(a + 0x90) - pp.y, dz = Read<float>(a + 0x94) - pp.z;
        dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    }
    REX::INFO("  foot IK: {} position writes, z held in {} (max {:.2f} m) | foot-IK byte on {} | graph has IK nodes {} | "
              "'Disable Foot IK' flag {} | body-LOD IK bit {} | fc bit {} | no graph {} | byte cleared {} | player {:.1f} m{}",
              s.calls, s.held, s.maxHeld, s.fik, s.has3ba, s.noIkFlag, s.lod, s.fc, s.noGraph, s.cleared, dist,
              g_fikOff.load() ? " (experiment on)" : "");
}

template <class F>
F* WrapCall(std::uintptr_t a_site, std::uintptr_t a_target, F* a_fn, const char* a_what) {
    const auto site = REL::Offset(a_site - kImageBase).address();
    const auto want = REL::Offset(a_target - kImageBase).address();
    if (Read<std::uint8_t>(site) != 0xE8) {
        REX::ERROR("{}: call site {:X} is not a call; not logged", a_what, a_site);
        return nullptr;
    }
    if (site + 5 + Read<std::int32_t>(site + 1) != want)   // v24: S2SFlight may have wrapped it first
        REX::INFO("{}: call site {:X} already wrapped by another plugin ({:X}); logged around it", a_what, a_site, a_target);
    REL::Relocation<std::uintptr_t> at{ REL::Offset(a_site - kImageBase) };
    return reinterpret_cast<F*>(at.write_call<5>(a_fn));
}
void HookFik() {
    g_setPos = WrapCall<SetPos_t>(0x141954484, 0x141b031f0, SetPos, "position write (foot-IK hold)");
    REX::INFO("foot-IK hold watched: {}", g_setPos != nullptr);
}
void HookHover() {
    const auto slot = REL::Offset(0x144cec198 - kImageBase).address();
    if (Read<std::uintptr_t>(slot) != REL::Offset(0x141d36ee0 - kImageBase).address()) {
        REX::ERROR("hover node slot holds {:X}; hover attempts not logged", Read<std::uintptr_t>(slot));
        return;
    }
    REL::Relocation<std::uintptr_t> at{ REL::Offset(0x144cec198 - kImageBase) };
    g_hoverInit = reinterpret_cast<HoverInit_t*>(at.write_vfunc(0, HoverInit));
    g_points = WrapCall<Points_t>(0x141d30d4b, 0x140bc2400, Points, "hover point search");
    g_accept = WrapCall<Accept_t>(0x141d31006, 0x1410f0640, Accept, "hover point check");
    g_points2 = WrapCall<Points_t>(0x141d31fbe, 0x140bc2400, Points2, "hover strafe point search");
    REX::INFO("hover attempts logged (start {}, search {}, check {})", g_hoverInit != nullptr, g_points != nullptr,
              g_accept != nullptr);
}

// v13 (2026-12-18): what happens after a hover starts (agent S, report2; call sites checked by Claude). The hover
// node's update (slot 4 -> FUN_141d370a0 -> FUN_141d319d0(node)) waits on its combat path, state at *(*node)+0x14:
// 1..4 running, 6 failed, anything else = arrived -> 10 s timer. The path is a PathingRequestFlyHover built by
// FUN_140eac9a0 (called at 0x140eb4dfe, (request**, arg) -> bool), which needs a clip from an IDLE under
// ActionHoverStart. Only the actor's path-complete handler FUN_14194fd30 calls HoverStart FUN_141946c80(actor), at
// 0x14194fe2c; that is the one way to fly state 3.
using HoverUpd_t = void(std::uintptr_t, std::uintptr_t);
HoverUpd_t* g_hoverUpd = nullptr;
std::mutex g_hoverLock;
std::unordered_map<std::uintptr_t, std::int32_t> g_hoverState;
void HoverUpd(std::uintptr_t a, std::uintptr_t b) {
    g_hoverUpd(a, b);
    const auto node = Read<std::uint32_t>(b + 0x120) + Read<std::uintptr_t>(b);
    const auto path = Read<std::uintptr_t>(node);
    const auto st = path ? Read<std::int32_t>(path + 0x14) : -99;
    std::lock_guard l{ g_hoverLock };
    auto [it, fresh] = g_hoverState.try_emplace(node, st);
    if (fresh || it->second != st) {
        REX::INFO("hover: node {:X} combat path {:X} state {}", node, path, st);
        it->second = st;
    }
}
thread_local bool t_inBuild = false;   // v14: the hover builder is running on this thread (v28: or the landing builder)
using Build_t = std::uint8_t(std::uintptr_t, std::uintptr_t);
Build_t* g_build = nullptr;
std::uint8_t Build(std::uintptr_t req, std::uintptr_t arg) {
    t_inBuild = true;
    const auto r = g_build(req, arg);
    t_inBuild = false;
    REX::INFO("hover: hover path builder -> {}", r & 1 ? "built" : "NO PATH (0)");
    if ((r & 1) && req) {   // v25: what the path was given (agent V: +0x60 path end, +0x1e0 hover point, +0x98 goal speed, +0x1d0 clip speed)
        const auto q = SafeRead<std::uintptr_t>(req);
        if (q)
            REX::INFO("hover:   path end {:.1f} {:.1f} {:.1f} | hover point {:.1f} {:.1f} {:.1f} | goal speed {:.2f} | clip speed {:.2f}",
                      SafeRead<float>(q + 0x60), SafeRead<float>(q + 0x64), SafeRead<float>(q + 0x68),
                      SafeRead<float>(q + 0x1e0), SafeRead<float>(q + 0x1e4), SafeRead<float>(q + 0x1e8),
                      SafeRead<float>(q + 0x98), SafeRead<float>(q + 0x1d0));
    }
    return r;
}
using HoverStartFn_t = void(std::uintptr_t);
HoverStartFn_t* g_hoverStartFn = nullptr;
void HoverStartFn(std::uintptr_t actor) {
    REX::INFO("hover: path complete -> HoverStart for {:08X} (fly state {})", reinterpret_cast<RE::Actor*>(actor)->GetFormID(),
              (Read<std::uint32_t>(actor + kActorFlyBits) >> 14) & 7);
    g_hoverStartFn(actor);
    REX::INFO("hover: HoverStart done, fly state {}", (Read<std::uint32_t>(actor + kActorFlyBits) >> 14) & 7);
}

// v27 (2026-12-19, decompiled by Claude): the actor's path-complete handler FUN_14194fd30(actor, event) only starts the
// hover when the finished request (event+0x10) is still the actor's current movement request: it reads the current one
// with FUN_1412ab340(mover, &current) at 0x14194fd57 and skips everything when they differ; it always ends with
// FUN_14276cd10(mgr, finished request, 0) at 0x14194ff14. Both calls wrapped (integer arguments only) to log the pair.
// v29 (2026-12-19, decompiled by Claude): the handler starts by the finished request's type hash (vfunc +8):
// PathingRequestFlyTakeOff -> FUN_141945d10 / 141946eb0, FlyHover (FUN_140ea5730, DAT_1461eae00) -> HoverStart
// FUN_141946c80, FlyLand (FUN_140ea63d0, DAT_1461eae04) -> FUN_141945f40(actor, 0) (the landing start, call at
// 0x14194fe4f; it reads the current request again at 0x141946040 and lands only when that is a FlyLand request),
// FlyAction (FUN_140ea4ff0, DAT_1461eadfc) -> FUN_141946320.
std::uint32_t TypeHash(std::uintptr_t a_fill, std::uintptr_t a_global) {
    reinterpret_cast<void (*)()>(REL::Offset(a_fill - kImageBase).address())();
    return Read<std::uint32_t>(REL::Offset(a_global - kImageBase).address());
}
const char* ReqType(std::uintptr_t a_req) {
    if (!a_req) return "-";
    const auto vt = SafeRead<std::uintptr_t>(a_req);
    if (!vt) return "?";
    const auto t = (*reinterpret_cast<std::uint32_t (**)(std::uintptr_t)>(vt + 8))(a_req);
    if (t == TypeHash(0x140ea5730, 0x1461eae00)) return "hover";
    if (t == TypeHash(0x140ea63d0, 0x1461eae04)) return "land";
    if (t == TypeHash(0x140ea4ff0, 0x1461eadfc)) return "action";
    return "other";
}
using LandStart_t = void(std::uintptr_t, std::uint8_t);
LandStart_t* g_landStartFn = nullptr;
void LandStartFn(std::uintptr_t actor, std::uint8_t b) {
    REX::INFO("land: path complete -> landing start for {:08X} (fly state {})", reinterpret_cast<RE::Actor*>(actor)->GetFormID(),
              (Read<std::uint32_t>(actor + kActorFlyBits) >> 14) & 7);
    g_landStartFn(actor, b);
    REX::INFO("land: landing start done, fly state {}", (Read<std::uint32_t>(actor + kActorFlyBits) >> 14) & 7);
}
using LandCur_t = std::uintptr_t(std::uintptr_t, std::uintptr_t*);
LandCur_t* g_landCur = nullptr;
std::uintptr_t LandCur(std::uintptr_t a, std::uintptr_t* out) {
    const auto r = g_landCur(a, out);
    const auto cur = out ? *out : 0;
    REX::INFO("land:   landing start reads the current request {:X} [{}]{}", cur, ReqType(cur),
              std::strcmp(ReqType(cur), "land") == 0 ? "" : " - not a landing request: no landing");
    return r;
}

thread_local std::uintptr_t t_curReq = 0;
thread_local bool t_curSeen = false;
using CurReq_t = std::uintptr_t(std::uintptr_t, std::uintptr_t*);
CurReq_t* g_curReq = nullptr;
std::uintptr_t CurReq(std::uintptr_t a, std::uintptr_t* out) {
    const auto r = g_curReq(a, out);
    t_curSeen = true;
    t_curReq = out ? *out : 0;
    return r;
}
using DoneReq_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, std::uintptr_t);
DoneReq_t* g_doneReq = nullptr;
std::uintptr_t DoneReq(std::uintptr_t mgr, std::uintptr_t req, std::uintptr_t c) {
    const auto cur = t_curReq;
    const bool seen = t_curSeen;
    t_curSeen = false;
    t_curReq = 0;
    const char* reqType = ReqType(req);    // v29: by the request's type hash, before the manager may release it
    const char* curType = ReqType(cur);
    const auto r = g_doneReq(mgr, req, c);
    const bool hov = req && (SafeRead<std::uint8_t>(req + 0x8a) & 0x1c) == 4;
    const bool curHov = cur && (SafeRead<std::uint8_t>(cur + 0x8a) & 0x1c) == 4;
    const bool land = std::strcmp(reqType, "land") == 0 || std::strcmp(curType, "land") == 0;
    if (hov || curHov || land)
        REX::INFO("complete: finished request {:X}{} [{}] | actor's current request {:X}{} [{}]{} -> {}", req,
                  hov ? " (hover)" : "", reqType, cur, curHov ? " (hover)" : "", curType, seen ? "" : " (not read)",
                  !seen ? "?" : (!cur || cur == req) ? "same: its start should run" : "DIFFERENT: its start skipped");
    return r;
}

void HookHover2() {
    const auto slot = REL::Offset(0x144cec1a8 - kImageBase).address();
    if (Read<std::uintptr_t>(slot) == REL::Offset(0x141d370a0 - kImageBase).address()) {
        REL::Relocation<std::uintptr_t> at{ REL::Offset(0x144cec1a8 - kImageBase) };
        g_hoverUpd = reinterpret_cast<HoverUpd_t*>(at.write_vfunc(0, HoverUpd));
    } else {
        REX::ERROR("hover node update slot holds {:X}; not logged", Read<std::uintptr_t>(slot));
    }
    {
        const auto ex = REL::Offset(0x144cec1a0 - kImageBase).address();
        if (Read<std::uintptr_t>(ex) == REL::Offset(0x141d36f50 - kImageBase).address()) {
            REL::Relocation<std::uintptr_t> at{ REL::Offset(0x144cec1a0 - kImageBase) };
            g_hoverExit = reinterpret_cast<HoverExit_t*>(at.write_vfunc(0, HoverExit));
        } else {
            REX::ERROR("hover node exit slot holds {:X}; not logged", Read<std::uintptr_t>(ex));
        }
    }
    g_build = WrapCall<Build_t>(0x140eb4dfe, 0x140eac9a0, Build, "hover path builder");
    g_hoverStartFn = WrapCall<HoverStartFn_t>(0x14194fe2c, 0x141946c80, HoverStartFn, "HoverStart");
    g_curReq = WrapCall<CurReq_t>(0x14194fd57, 0x1412ab340, CurReq, "path-complete: current request");
    g_doneReq = WrapCall<DoneReq_t>(0x14194ff14, 0x14276cd10, DoneReq, "path-complete: finished request");
    g_landStartFn = WrapCall<LandStart_t>(0x14194fe4f, 0x141945f40, LandStartFn, "landing start");
    g_landCur = WrapCall<LandCur_t>(0x141946040, 0x1412ab340, LandCur, "landing start: current request");
    REX::INFO("hover follow-up logged (update {}, builder {}, HoverStart {})", g_hoverUpd != nullptr, g_build != nullptr,
              g_hoverStartFn != nullptr);
}

// v14 (2026-12-18): inside the hover path builder, where the clip comes from (agent S report3; call sites from Ghidra
// xrefs, checked here byte for byte by WrapCall). FUN_14062f4e0 (called at 0x140eacc78) -> FUN_14062edc0: the actor's
// graph list (BSTArray: u32 count @0, data @0x10, 0x20-byte entries holding two BSFixedStrings @0 / @8), then
// FUN_14062d840 (called at 0x14062ef18) picks the IDLEs under ActionHoverStart that pass their conditions into a list
// of {?, graph name @8, GNAM @0x10, IDLE* @0x18}, then FUN_14062e860 (called at 0x14062ef29) turns each into a clip:
// FUN_14030bbb0(&graph, &ENAM, &clip) at 0x14062e8e0 (the AnimEventInfo lookup) and FUN_1422b61e0 at 0x14062ea87 (the
// clip data). Logged only while the hover builder runs.
const char* Fs(std::uintptr_t a_str) {
    if (!a_str) return "(null)";
    const char* c = reinterpret_cast<const RE::BSFixedString*>(a_str)->c_str();
    return c ? c : "(empty)";
}
struct ArrayView {
    std::uint32_t count;
    std::uintptr_t data;
};
ArrayView View(std::uintptr_t a_arr) { return a_arr ? ArrayView{ Read<std::uint32_t>(a_arr), Read<std::uintptr_t>(a_arr + 0x10) } : ArrayView{}; }

using ClipList_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t,
                                std::uintptr_t, std::uintptr_t, std::uintptr_t);
ClipList_t* g_clipList = nullptr;
std::uint8_t ClipList(std::uintptr_t a1, std::uintptr_t a2, std::uintptr_t a3, std::uintptr_t a4, std::uintptr_t a5,
                      std::uintptr_t a6, std::uintptr_t a7, std::uintptr_t a8, std::uintptr_t a9) {
    const auto r = g_clipList(a1, a2, a3, a4, a5, a6, a7, a8, a9);
    if (t_inBuild) REX::INFO("hover:   clip list for action 0x{:X} -> {}", a5 & 0xFFFF, r & 1);
    return r;
}
using Pick_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t,
                            std::uintptr_t, std::uintptr_t);
Pick_t* g_pick = nullptr;
std::uint8_t Pick(std::uintptr_t graphs, std::uintptr_t a2, std::uintptr_t action, std::uintptr_t a4, std::uintptr_t a5,
                  std::uintptr_t a6, std::uintptr_t a7, std::uintptr_t out) {
    const auto r = g_pick(graphs, a2, action, a4, a5, a6, a7, out);
    if (!t_inBuild) return r;
    const auto g = View(graphs);
    std::string names;
    for (std::uint32_t i = 0; i < g.count && i < 6 && g.data; ++i)
        names += std::format("{}[{} | {}]", i ? ", " : "", Fs(g.data + i * 0x20), Fs(g.data + i * 0x20 + 8));
    const auto o = View(out);
    REX::INFO("hover:   IDLE pick: {} graphs ({}) action {:08X} -> {}, {} IDLEs", g.count, names,
              action ? reinterpret_cast<RE::TESForm*>(action)->GetFormID() : 0, r & 1, o.count);
    for (std::uint32_t i = 0; i < o.count && i < 8 && o.data; ++i) {
        const auto e = o.data + i * 0x20;
        const auto idle = Read<std::uintptr_t>(e + 0x18);
        REX::INFO("hover:     IDLE {:08X} graph '{}' GNAM '{}'", idle ? reinterpret_cast<RE::TESForm*>(idle)->GetFormID() : 0,
                  Fs(e + 8), Fs(e + 0x10));
    }
    return r;
}
using ToClip_t = std::uint8_t(std::uintptr_t, std::uintptr_t);
ToClip_t* g_toClip = nullptr;
std::uint8_t ToClip(std::uintptr_t list, std::uintptr_t out) {
    const auto before = View(list).count;
    const auto r = g_toClip(list, out);
    if (t_inBuild) REX::INFO("hover:   IDLE -> clip: {} IDLEs in, {} left -> {}", before, View(list).count, r & 1);
    return r;
}
using EventClip_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t);
EventClip_t* g_eventClip = nullptr;
std::uint8_t EventClip(std::uintptr_t graph, std::uintptr_t event, std::uintptr_t clip) {
    const auto r = g_eventClip(graph, event, clip);
    if (t_inBuild)
        REX::INFO("hover:     AnimEventInfo '{}' event '{}' -> {}{}", Fs(graph), Fs(event), r & 1,
                  r & 1 ? std::format(", clip '{}'", Fs(clip)) : std::string{});
    return r;
}
// the four steps inside the clip data lookup (FUN_1422b61e0, decompiled 2026-12-18): each is a hash-map find whose
// "not found" is the map's end value at map+0x18; logged only inside our hover build's clip data lookup
thread_local bool t_inClipData = false;
std::string Found(std::uintptr_t map, std::uintptr_t r) {
    if (!map) return "map null";
    const auto end = *reinterpret_cast<const std::uintptr_t*>(map + 0x18);
    return r != end ? std::format("found (index {})", r) : std::format("NOT FOUND (end value {})", end);
}
using Find_t = std::uintptr_t(std::uintptr_t, std::uintptr_t);
Find_t* g_findSet = nullptr;
Find_t* g_findFile = nullptr;
Find_t* g_findFileData = nullptr;
std::uintptr_t FindSet(std::uintptr_t m, std::uintptr_t k) {
    const auto r = g_findSet(m, k);
    if (t_inClipData) REX::INFO("hover:       1 set by number -> {}", Found(m, r));
    return r;
}
std::uintptr_t FindFile(std::uintptr_t m, std::uintptr_t k) {
    const auto r = g_findFile(m, k);
    if (t_inClipData) REX::INFO("hover:       3 clip's animation file -> {}", Found(m, r));
    return r;
}
std::uintptr_t FindFileData(std::uintptr_t m, std::uintptr_t k) {
    const auto r = g_findFileData(m, k);
    if (t_inClipData) REX::INFO("hover:       4 file's data -> {}", Found(m, r));
    return r;
}
using FindName_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t);
FindName_t* g_findName = nullptr;
std::uint8_t FindName(std::uintptr_t m, std::uintptr_t name, std::uintptr_t out) {
    const auto r = g_findName(m, name, out);
    if (t_inClipData) REX::INFO("hover:       2 clip name '{}' in the set -> {}", Fs(name), r & 1 ? "found" : "NOT FOUND");
    return r;
}
// the ranged fire step's gates (CombatBehaviorGunFire init FUN_1410907a0, decompiled 2026-12-18, agent report7): each
// returns a bool and the first false stops the shot silently. Counted per gate (reached / passed), a line every 20th
// time the first gate runs, so the log shows which gate blocks the breath - or that the fire step never runs.
constexpr int kGates = 6;
const char* kGateName[kGates] = { "ready (drawn, refire)", "ammo", "target / timing", "aim", "aim on target",
                                  "perform fire action" };
std::atomic<std::uint32_t> g_gateIn[kGates]{}, g_gatePass[kGates]{};
using Gate_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
Gate_t* g_gate[kGates]{};
void GateLine() {
    std::string s;
    for (int i = 0; i < kGates; ++i)
        s += std::format("{}{} {}/{}", i ? ", " : "", kGateName[i], g_gatePass[i].load(), g_gateIn[i].load());
    REX::INFO("gun fire gates (passed/reached): {}", s);
}
template <int I>
std::uint8_t Gate(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const auto r = g_gate[I](a, b, c, d);
    const auto n = ++g_gateIn[I];
    if (r & 1) ++g_gatePass[I];
    if (I == 0 && (n == 1 || n % 20 == 0)) GateLine();
    if (I > 0 && g_gateIn[I] == 1) GateLine();
    return r;
}
void HookGunFire() {
    const std::uintptr_t site[kGates] = { 0x1410908a5, 0x1410908b1, 0x1410908bd, 0x1410908cf, 0x1410908db,
                                          0x1410908e7 };
    const std::uintptr_t target[kGates] = { 0x14108edc0, 0x14108ef60, 0x14108f220, 0x141b67bc0, 0x14108f490,
                                            0x14108eac0 };
    g_gate[0] = WrapCall<Gate_t>(site[0], target[0], Gate<0>, kGateName[0]);
    g_gate[1] = WrapCall<Gate_t>(site[1], target[1], Gate<1>, kGateName[1]);
    g_gate[2] = WrapCall<Gate_t>(site[2], target[2], Gate<2>, kGateName[2]);
    g_gate[3] = WrapCall<Gate_t>(site[3], target[3], Gate<3>, kGateName[3]);
    g_gate[4] = WrapCall<Gate_t>(site[4], target[4], Gate<4>, kGateName[4]);
    g_gate[5] = WrapCall<Gate_t>(site[5], target[5], Gate<5>, kGateName[5]);
    REX::INFO("gun fire gates logged ({} {} {} {} {} {})", g_gate[0] != nullptr, g_gate[1] != nullptr,
              g_gate[2] != nullptr, g_gate[3] != nullptr, g_gate[4] != nullptr, g_gate[5] != nullptr);
}
// v19 (2026-12-18): does the AI ever ask the dragon to draw its weapon? (agent S report8; FUN_141c88210 decompiled and
// checked by Claude.) The combat Action tree's equip node update (vtable slots 0x144cdddb8 / 0x144cdde70 -> thunk
// 0x141c40480 -> FUN_141c88210) calls actor vfunc +0x9b0(actor, 1) (supported: draw weapon) and goes on only once the
// weapon state (actor +0xfc & 7) is above 2 and FUN_14195ce80 (call at 0x141c88303) passes. Runs 27 / 28 logged +0xfc =
// 0x2080 every second: state 0, never even "want to draw". Counted: equip node runs, draw requests for the dragon (with
// +0xfc before / after) and the second check's results.
std::atomic<std::uint32_t> g_equipRuns{}, g_drawCalls{}, g_drawnCheck{}, g_drawnPass{};
std::atomic<std::uintptr_t> g_dragonActor{};
using EquipNode_t = void(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
EquipNode_t* g_equipNode[2]{};
template <int I>
void EquipNode(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const auto n = ++g_equipRuns;
    if (n == 1 || n % 50 == 0)
        REX::INFO("equip node runs {} (slot {}) | dragon draw requests {} | drawn check {}/{}", n, I, g_drawCalls.load(),
                  g_drawnPass.load(), g_drawnCheck.load());
    g_equipNode[I](a, b, c, d);
}
using DrawVf_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
DrawVf_t* g_draw{};
std::uintptr_t DrawVf(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const bool dragon = a && a == g_dragonActor.load();
    const auto before = dragon ? Read<std::uint32_t>(a + 0xfc) : 0;
    const auto r = g_draw(a, b, c, d);
    if (dragon) {
        const auto n = ++g_drawCalls;
        if (n <= 5 || n % 20 == 0)
            REX::INFO("dragon draw request #{} (arg {}): fc {:X} -> {:X} (state {} -> {}), returned {:X}", n, b & 0xff,
                      before, Read<std::uint32_t>(a + 0xfc), before & 7, Read<std::uint32_t>(a + 0xfc) & 7, r & 0xff);
    }
    return r;
}
using DrawnCheck_t = std::uint8_t(std::uintptr_t);
DrawnCheck_t* g_drawnCheckFn{};
std::uint8_t DrawnCheck(std::uintptr_t a) {
    const auto r = g_drawnCheckFn(a);
    ++g_drawnCheck;
    if (r & 1) ++g_drawnPass;
    return r;
}
void HookDrawVf(std::uintptr_t a) {  // once, from the per-second line: the dragon's own vtable slot
    static bool done = false;
    g_dragonActor = a;
    if (done) return;
    done = true;
    const auto slot = Read<std::uintptr_t>(a) + 0x9b0;
    g_draw = reinterpret_cast<DrawVf_t*>(Read<std::uintptr_t>(slot));
    const auto fn = reinterpret_cast<std::uintptr_t>(&DrawVf);
    REL::WriteSafe(slot, &fn, sizeof(fn));
    REX::INFO("dragon draw requests logged (vtable {:X}, was {:X})", Read<std::uintptr_t>(a),
              reinterpret_cast<std::uintptr_t>(g_draw));
}
void HookEquip() {
    const std::uintptr_t slots[2] = { 0x144cdddb8, 0x144cdde70 };
    const auto thunk = REL::Offset(0x141c40480 - kImageBase).address();
    for (int i = 0; i < 2; ++i) {
        if (Read<std::uintptr_t>(REL::Offset(slots[i] - kImageBase).address()) != thunk) {
            REX::ERROR("equip node slot {:X} is not the expected thunk; not logged", slots[i]);
            continue;
        }
        REL::Relocation<std::uintptr_t> at{ REL::Offset(slots[i] - kImageBase) };
        if (i == 0) g_equipNode[0] = reinterpret_cast<EquipNode_t*>(at.write_vfunc(0, EquipNode<0>));
        else g_equipNode[1] = reinterpret_cast<EquipNode_t*>(at.write_vfunc(0, EquipNode<1>));
    }
    g_drawnCheckFn = WrapCall<DrawnCheck_t>(0x141c88303, 0x14195ce80, DrawnCheck, "drawn check");
    REX::INFO("equip node logged ({} {}, drawn check {})", g_equipNode[0] != nullptr, g_equipNode[1] != nullptr,
              g_drawnCheckFn != nullptr);
}
// five arguments: the fifth is a 16-byte value passed by address on the stack (v14 passed four and closed the game
// during loading, 2026-12-18: the first idle looked up read a garbage fifth argument)
using ClipData_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
ClipData_t* g_clipData = nullptr;
std::uint8_t ClipData(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d, std::uintptr_t e) {
    t_inClipData = t_inBuild;
    const auto r = g_clipData(a, b, c, d, e);
    t_inClipData = false;
    if (t_inBuild) {
        // b points at the IDLE-list entry; its first 8 bytes are the set id the clip map is searched by (report4)
        std::uint64_t sid = 0;
        if (b) std::memcpy(&sid, reinterpret_cast<const void*>(b), 8);
        REX::INFO("hover:     clip data lookup set {} (0x{:016X}) -> {}", sid, sid, r & 1);
    }
    return r;
}
void HookHover3() {
    g_clipList = WrapCall<ClipList_t>(0x140eacc78, 0x14062f4e0, ClipList, "hover clip list");
    g_pick = WrapCall<Pick_t>(0x14062ef18, 0x14062d840, Pick, "IDLE pick");
    g_toClip = WrapCall<ToClip_t>(0x14062ef29, 0x14062e860, ToClip, "IDLE to clip");
    g_eventClip = WrapCall<EventClip_t>(0x14062e8e0, 0x14030bbb0, EventClip, "AnimEventInfo lookup");
    g_clipData = WrapCall<ClipData_t>(0x14062ea87, 0x1422b61e0, ClipData, "clip data lookup");
    g_findSet = WrapCall<Find_t>(0x1422b622c, 0x1403499f0, FindSet, "clip data step 1 set");
    g_findName = WrapCall<FindName_t>(0x1422b63c0, 0x140320770, FindName, "clip data step 2 name");
    g_findFile = WrapCall<Find_t>(0x1422b6408, 0x140320ef0, FindFile, "clip data step 3 file");
    g_findFileData = WrapCall<Find_t>(0x1422b64b5, 0x140320ef0, FindFileData, "clip data step 4 file data");
    HookGunFire();
    HookEquip();
    REX::INFO("clip data steps logged ({}, {}, {}, {})", g_findSet != nullptr, g_findName != nullptr,
              g_findFile != nullptr, g_findFileData != nullptr);
    REX::INFO("hover clip lookup logged (list {}, pick {}, to clip {}, event {}, clip data {})", g_clipList != nullptr,
              g_pick != nullptr, g_toClip != nullptr, g_eventClip != nullptr, g_clipData != nullptr);
}

// v28 (2026-12-19, decompiled by Claude after run 46): how Starfield lands a flyer. The flight combat tree's Attack
// Selector (FUN_141d2ea70) picks Ground Attack by weight (CSFL ground-attack chance, style+0x11c). Its node
// (CombatBehaviorTreeNodeObject<CombatBehaviorGroundAttack>, vtable 0x144cec1e0: slot 2 start FUN_141d36d00 ->
// FUN_141d32de0, slot 3 exit FUN_141d36d60, slot 4 update FUN_141d36de0 -> FUN_141d33410) gives up when more than one
// actor is in a ground attack / land (counters DAT_1461f2b10 / b14), else asks for a CombatPathRequestLanding. That
// becomes a PathingRequestFlyLand whose builder FUN_140eb0340 (called at 0x140eb4c1e) looks the landing clips up for
// action 0x51 (FUN_14062fc20 at 0x140eb06c3, FUN_14062f4e0 at 0x140eb0710). The crash-land nodes (CombatBehaviorLand,
// vtables 0x144cec290 / 0x144cec080, slot 2 start) are logged too. Log only.
using Node_t = void(std::uintptr_t, std::uintptr_t);
using Node4_t = void(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
Node_t* g_gaStart = nullptr;
Node4_t* g_gaExit = nullptr;
Node_t* g_gaUpd = nullptr;
Node_t* g_landStart[2] = {};
std::atomic<std::uint32_t> g_gaStarts{ 0 }, g_landStarts{ 0 };
std::int32_t Landers(int which) { return Read<std::int32_t>(REL::Offset((which ? 0x1461f2b14 : 0x1461f2b10) - kImageBase).address()); }
std::uintptr_t NodeOf(std::uintptr_t b) { return b ? Read<std::uint32_t>(b + 0x120) + Read<std::uintptr_t>(b) : 0; }
void GaStart(std::uintptr_t a, std::uintptr_t b) {
    const auto n = ++g_gaStarts;
    REX::INFO("land: Ground Attack start #{} (in ground attack {}, landing {})", n, Landers(0), Landers(1));
    g_gaStart(a, b);
    const auto node = NodeOf(b);
    const auto path = node ? SafeRead<std::uintptr_t>(node) : 0;
    REX::INFO("land: Ground Attack start #{} returned: landing path {:X}{} (in ground attack {}, landing {})", n, path,
              path ? std::format(" state {}", SafeRead<std::int32_t>(path + 0x14)) : std::string{ " - none (gave up)" },
              Landers(0), Landers(1));
}
std::mutex g_gaLock;
std::unordered_map<std::uintptr_t, std::int32_t> g_gaState;
void GaUpd(std::uintptr_t a, std::uintptr_t b) {
    g_gaUpd(a, b);
    const auto node = NodeOf(b);
    const auto path = node ? SafeRead<std::uintptr_t>(node) : 0;
    const auto st = path ? SafeRead<std::int32_t>(path + 0x14) : -99;
    std::lock_guard l{ g_gaLock };
    auto [it, fresh] = g_gaState.try_emplace(node, st);
    if (fresh || it->second != st) {
        REX::INFO("land: Ground Attack node {:X} landing path {:X} state {}", node, path, st);
        it->second = st;
    }
}
void GaExit(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    g_gaExit(a, b, c, d);
    REX::INFO("land: Ground Attack node exits (in ground attack {}, landing {})", Landers(0), Landers(1));
}
template <int I>
void LandStart(std::uintptr_t a, std::uintptr_t b) {
    const auto n = ++g_landStarts;
    REX::INFO("land: Land{} start #{} (landing {})", I ? " (near)" : "", n, Landers(1));
    g_landStart[I](a, b);
}
using LandBuild_t = std::uint64_t(std::uintptr_t, std::uintptr_t);
LandBuild_t* g_landBuild = nullptr;
std::uint64_t LandBuild(std::uintptr_t req, std::uintptr_t arg) {
    REX::INFO("land: landing path builder starts");
    t_inBuild = true;
    const auto r = g_landBuild(req, arg);
    t_inBuild = false;
    REX::INFO("land: landing path builder -> {}", r & 1 ? "built" : "NO PATH (0)");
    if ((r & 1) && req) {
        const auto q = SafeRead<std::uintptr_t>(req);
        if (q)
            REX::INFO("land:   path end {:.1f} {:.1f} {:.1f} | point {:.1f} {:.1f} {:.1f}", SafeRead<float>(q + 0x60),
                      SafeRead<float>(q + 0x64), SafeRead<float>(q + 0x68), SafeRead<float>(q + 0x1e0),
                      SafeRead<float>(q + 0x1e4), SafeRead<float>(q + 0x1e8));
    }
    return r;
}
ClipList_t* g_landClipList[2] = {};
template <int I>
std::uint8_t LandClipList(std::uintptr_t a1, std::uintptr_t a2, std::uintptr_t a3, std::uintptr_t a4, std::uintptr_t a5,
                          std::uintptr_t a6, std::uintptr_t a7, std::uintptr_t a8, std::uintptr_t a9) {
    const auto r = g_landClipList[I](a1, a2, a3, a4, a5, a6, a7, a8, a9);
    REX::INFO("land:   clip list ({}) for action 0x{:X} -> {}", I ? "plain" : "with a second key", a5 & 0xFFFF, r & 1);
    return r;
}
template <class F>
F* HookVf(std::uintptr_t a_slot, std::uintptr_t a_want, F* a_fn, const char* a_what) {
    const auto slot = REL::Offset(a_slot - kImageBase).address();
    if (Read<std::uintptr_t>(slot) != REL::Offset(a_want - kImageBase).address()) {
        REX::ERROR("{}: slot {:X} holds {:X}; not logged", a_what, a_slot, Read<std::uintptr_t>(slot));
        return nullptr;
    }
    REL::Relocation<std::uintptr_t> at{ REL::Offset(a_slot - kImageBase) };
    return reinterpret_cast<F*>(at.write_vfunc(0, a_fn));
}
void HookLand() {
    g_gaStart = HookVf<Node_t>(0x144cec1f0, 0x141d36d00, GaStart, "Ground Attack start");
    g_gaExit = HookVf<Node4_t>(0x144cec1f8, 0x141d36d60, GaExit, "Ground Attack exit");
    g_gaUpd = HookVf<Node_t>(0x144cec200, 0x141d36de0, GaUpd, "Ground Attack update");
    g_landStart[0] = HookVf<Node_t>(0x144cec2a0, 0x141d37a80, LandStart<0>, "Land start");
    g_landStart[1] = HookVf<Node_t>(0x144cec090, 0x141d37900, LandStart<1>, "Land (near) start");
    g_landBuild = WrapCall<LandBuild_t>(0x140eb4c1e, 0x140eb0340, LandBuild, "landing path builder");
    g_landClipList[0] = WrapCall<ClipList_t>(0x140eb06c3, 0x14062fc20, LandClipList<0>, "landing clip list (2 keys)");
    g_landClipList[1] = WrapCall<ClipList_t>(0x140eb0710, 0x14062f4e0, LandClipList<1>, "landing clip list");
    REX::INFO("landing logged (ground attack {} {} {}, land {} {}, builder {}, clip lists {} {})", g_gaStart != nullptr,
              g_gaExit != nullptr, g_gaUpd != nullptr, g_landStart[0] != nullptr, g_landStart[1] != nullptr,
              g_landBuild != nullptr, g_landClipList[0] != nullptr, g_landClipList[1] != nullptr);
}

bool InstallHook() {
    REL::Relocation<std::uintptr_t> vtbl{ REL::Offset(kFollowerVtbl) };
    const auto slot = Read<std::uintptr_t>(vtbl.address() + sizeof(void*) * kUpdateSlot);
    const auto want = REL::Offset(kFollowerUpdate).address();
    if (slot != want) {
        REX::ERROR("flight path follower slot holds {:X}, not {:X}: other game version? S2SFlightDiag inactive", slot,
                   want);
        return false;
    }
    g_update = reinterpret_cast<Update_t*>(vtbl.write_vfunc(kUpdateSlot, FollowerUpdate));
    REX::INFO("flight path follower update hooked at {:X}", vtbl.address() + sizeof(void*) * kUpdateSlot);

    return true;
}

void StartLogger() {
    std::thread([] {
        for (;;) {
            std::this_thread::sleep_for(std::chrono::seconds(1));
            if (auto* t = SFSE::GetTaskInterface()) t->AddTask([] { LogFlyers(); });
        }
    }).detach();
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad && InstallHook()) {
        HookHover();
        HookFik();
        HookHover2();
        HookHover3();
        HookLand();
        StartLogger();
    }
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse, { .trampoline = true, .trampolineSize = 1024 });  // 14 bytes per wrapped call; v17 ran out at 128 (2026-12-18)
    REX::INFO("S2SFlightDiag v29 loading (flying-creature diagnostic, log only: the movement speeds in use, the landing start on a finished landing path, the landing chain - Ground Attack starts / path / exits, crash-land starts, the landing path builder and its clip lookup; the path-complete request check, the flight follower on hover paths, hover node exits, hover path ends and speeds, hover searches, the foot-IK height hold, the Disable Foot IK flag)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
