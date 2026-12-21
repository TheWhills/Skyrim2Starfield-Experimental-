// S2SFlightEvents: flight-state event log for tests (2026-12-19, Claude; owner: "Yes"). Log only, and only when
// something happens - no per-frame work (S2SFlightDiag's per-frame counters stalled the game, docs/ai/optimization.md).
//
// Run 58: the dragon's event sink heard FlightLanded, yet its fly state stayed 4 (landing). Starfield maps FlightLanded
// to FlightLandHandler through Meshes/Responses/actorresponse.txt, and that handler's functor (FUN_141ae69a0) asks for
// fly state 0 through FUN_1418c45e0 -> the writer FUN_141944c20, which applies any new state. This logs:
//   - each call of the flight handlers' functors (vtable slot 1 of FlightTakeOff / Cruising / Hovering / Landing /
//     Perching / Land / LandEnd Handler): which one, the actor, its fly state before and after;
//   - each call of the fly-state writer from its 13 call sites (by site): the actor, old -> new state.
// So one run shows whether FlightLandHandler runs for the dragon and what sets the state to 4 again after it.
#include <atomic>
#include <chrono>
#include <mutex>
#include <thread>
#include <iterator>
#include <utility>
#include <intrin.h>
#include <cstring>
#include <cmath>
#include <array>
#include <string>

namespace {

constexpr std::uintptr_t kImageBase = 0x140000000;
constexpr std::ptrdiff_t kFlyBits = 0xf8;   // actor +0xf8, bits 0x1c000 >> 14 (docs/spikes/dragon-flight.md)
constexpr std::uintptr_t kWriter = 0x141944c20 - kImageBase;

std::uint32_t Fly(std::uintptr_t a) {
    std::uint32_t v;
    std::memcpy(&v, reinterpret_cast<const void*>(a + kFlyBits), sizeof(v));
    return (v >> 14) & 7;
}
std::uint32_t Id(std::uintptr_t a) { return a ? reinterpret_cast<RE::TESForm*>(a)->GetFormID() : 0; }

// --- handlers ---
using Functor_t = std::uint8_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
struct Handler {
    const char* name;
    std::uintptr_t slot;   // vtable + 8
    std::uintptr_t want;   // the functor there
    Functor_t* orig;
};
Handler g_handlers[] = {
    { "FlightTakeOff", 0x144cc63f0, 0x141ae6900, nullptr }, { "FlightCruising", 0x144cc6408, 0x141ae6920, nullptr },
    { "FlightHovering", 0x144cc6480, 0x141ae6940, nullptr }, { "FlightLanding", 0x144cc6498, 0x141ae6960, nullptr },
    { "FlightPerching", 0x144cc6450, 0x141ae6980, nullptr }, { "FlightLand", 0x144cc6468, 0x141ae69a0, nullptr },
    { "FlightLandEnd", 0x144cc64e0, 0x141ae69c0, nullptr },
};
template <int I>
std::uint8_t HandlerHook(std::uintptr_t a, std::uintptr_t actor, std::uintptr_t c, std::uintptr_t d) {
    const auto before = actor ? Fly(actor) : 9;
    const auto r = g_handlers[I].orig(a, actor, c, d);
    REX::INFO("handler {}Handler: actor {:08X} fly state {} -> {} (returned {})", g_handlers[I].name, Id(actor), before,
              actor ? Fly(actor) : 9, r);
    return r;
}
template <int... I>
void HookHandlers(std::integer_sequence<int, I...>) {
    ((void)[] {
        auto& h = g_handlers[I];
        const auto slot = REL::Offset(h.slot - kImageBase).address();
        const auto have = *reinterpret_cast<std::uintptr_t*>(slot);
        if (have != REL::Offset(h.want - kImageBase).address()) {
            REX::ERROR("{}Handler: slot holds {:X}; not logged", h.name, have);
            return;
        }
        h.orig = reinterpret_cast<Functor_t*>(have);   // before the write: other threads may call it at once
        REL::Relocation<std::uintptr_t> at{ REL::Offset(h.slot - kImageBase) };
        at.write_vfunc(0, &HandlerHook<I>);
    }(), ...);
}

// --- the fly-state writer's call sites ---
using Writer_t = std::uint64_t(std::uintptr_t, std::uint32_t);
struct Site {
    std::uintptr_t at;
    const char* what;
    Writer_t* orig;
};
Site g_sites[] = {
    { 0x141945d36, "take-off start FUN_141945d10", nullptr }, { 0x141945f6d, "landing start FUN_141945f40", nullptr },
    { 0x1418c4716, "handler, direct FUN_1418c45e0", nullptr }, { 0x1418ce180, "handler, queued FUN_1418ce170", nullptr },
    { 0x1419463cb, "flight action FUN_141946320", nullptr }, { 0x141946e2f, "HoverStart FUN_141946c80", nullptr },
    { 0x1418ccce7, "FUN_1418ccce0", nullptr }, { 0x140ddd080, "procedure FUN_140ddcfb0", nullptr },
    { 0x140e05833, "procedure FUN_140e055f0 (1)", nullptr }, { 0x140e05c75, "procedure FUN_140e055f0 (2)", nullptr },
    { 0x140de9fdf, "procedure FUN_140de9ce0", nullptr }, { 0x140ded30c, "procedure FUN_140deceb0", nullptr },
    { 0x140e03434, "procedure FUN_140e03200", nullptr },
};
template <int I>
std::uint64_t WriterHook(std::uintptr_t actor, std::uint32_t state) {
    const auto before = actor ? Fly(actor) : 9;
    const auto r = g_sites[I].orig(actor, state);
    if (actor && before != state)
        REX::INFO("writer from {}: actor {:08X} fly state {} -> asked {} -> now {}", g_sites[I].what, Id(actor), before,
                  state, Fly(actor));
    return r;
}
template <int... I>
void WrapSites(std::integer_sequence<int, I...>) {
    ((void)[] {
        auto& s = g_sites[I];
        const auto site = REL::Offset(s.at - kImageBase).address();
        const auto* b = reinterpret_cast<const std::uint8_t*>(site);
        std::int32_t rel;
        std::memcpy(&rel, b + 1, sizeof(rel));
        if (b[0] != 0xE8 || site + 5 + rel != REL::Offset(kWriter).address()) {
            REX::ERROR("writer call at {:X} is not a plain call to the writer; not logged", s.at);
            return;
        }
        REL::Relocation<std::uintptr_t> at{ REL::Offset(s.at - kImageBase) };
        s.orig = reinterpret_cast<Writer_t*>(at.write_call<5>(&WriterHook<I>));
    }(), ...);
}

// --- v2: the flight combat AI's choice to land (decompiled for S2SFlightDiag v28; run 61: no landing in two runs) ---
// Ground Attack node (CombatBehaviorTreeNodeObject<CombatBehaviorGroundAttack>, vtable 0x144cec1e0): slot 2 start
// FUN_141d36d00, slot 3 exit FUN_141d36d60 (the update, slot 4, runs every frame: not hooked). It gives up when another
// actor is in a ground attack / landing (counters DAT_1461f2b10 / b14), else asks for a landing path, built by
// FUN_140eb0340 (called at 0x140eb4c1e, which S2SFlight wraps too: this wraps whatever is there). The crash-land nodes
// (CombatBehaviorLand, vtables 0x144cec290 / 0x144cec080, slot 2 start) are logged too.
using Node_t = void(std::uintptr_t, std::uintptr_t);
using Node4_t = void(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
Node_t* g_gaStart = nullptr;
Node4_t* g_gaExit = nullptr;
Node_t* g_landStart[2] = {};
std::atomic<std::uint32_t> g_gaStarts{ 0 }, g_landStarts{ 0 };
std::int32_t Landers(int which) {
    std::int32_t v;
    std::memcpy(&v, reinterpret_cast<const void*>(REL::Offset((which ? 0x1461f2b14 : 0x1461f2b10) - kImageBase).address()), 4);
    return v;
}
// v3: the ranges the landing uses. FUN_141d32de0 asks for the landing path to the target with the radius at +0x16c of
// the object at CombatController+0xa8 (FUN_14102f5c0); the ground phase walks when the target is farther than +0x160 to
// +0x164 (FUN_141d33410). CombatController+0xa8 is its combat inventory (S2SFlightDiag v20, run 30). Run 66 landed 1.2 m from the player (Skyrim: 7 - 9 m): these say what that radius was.
extern "C" __declspec(dllimport) std::size_t __stdcall VirtualQuery(const void*, void*, std::size_t);
struct MemInfo { void* base; void* allocBase; std::uint32_t allocProtect; std::uint16_t partition; std::size_t size; std::uint32_t state, protect, type; };
bool Readable(std::uintptr_t a, std::size_t n) {   // as S2SFlightDiag's SafeRead: committed, not NOACCESS / GUARD
    MemInfo mi{};
    if (a < 0x10000 || !VirtualQuery(reinterpret_cast<const void*>(a), &mi, sizeof(mi)) || mi.state != 0x1000 ||
        (mi.protect & (0x01 | 0x100)))
        return false;
    return a + n <= reinterpret_cast<std::uintptr_t>(mi.base) + mi.size;
}
template <class T>
T At(std::uintptr_t a) {
    T v{};
    if (Readable(a, sizeof(T))) std::memcpy(&v, reinterpret_cast<const void*>(a), sizeof(T));
    return v;
}
// v5 (2026-12-20): which weapon, ammo and projectile each combat item resolves to. Run 69 (auto53: the dragon carries its
// own weapon / ammo / projectile copy, projectile range 31.74) still rated its best item 10.8 (= 0.9 x the vanilla
// projectile's 12). The ranged range FUN_141c246f0 (decompiled, agent V v6) takes the projectile from the weapon's
// ammo component (weapon +0x248 -> +0x20): its +0x20 (override), else its +0x18 ammo's +0x200; the range = proj +0x184
// when it has no gravity. Items: inventory +0x08 + t*0x10 {count, data}; item +0x10 the form; ranged +0x40 / +0x44 /
// +0x48 min / max / optimal, melee +0x38 reach (agent V). Inventory +0x184 is the range an item must beat in flight.
std::uint32_t FormId(std::uintptr_t f) { return f ? At<std::uint32_t>(f + 0x28) : 0; }
void LogItems(std::uintptr_t inv) {
    std::string it;
    for (int t = 0; t < 7; ++t) {
        const auto n = At<std::uint32_t>(inv + 0x08 + t * 0x10);
        const auto d = At<std::uintptr_t>(inv + 0x10 + t * 0x10);
        for (std::uint32_t i = 0; d && i < n && i < 8; ++i) {
            const auto item = At<std::uintptr_t>(d + 8 * i);
            const auto w = item ? At<std::uintptr_t>(item + 0x10) : 0;
            if (!w) continue;
            const auto comp = At<std::uintptr_t>(At<std::uintptr_t>(w + 0x248) + 0x20);
            const auto ammo = comp ? At<std::uintptr_t>(comp + 0x18) : 0;
            const auto over = comp ? At<std::uintptr_t>(comp + 0x20) : 0;
            const auto proj = over ? over : (ammo ? At<std::uintptr_t>(ammo + 0x200) : 0);
            it += std::format(" [list {} weapon {:08X} ammo {:08X} override {:08X} projectile {:08X} range {:.2f} gravity {:.2f} | "
                              "item +0x38 {:.2f} +0x40 {:.2f} +0x44 {:.2f} +0x48 {:.2f}]", t, FormId(w), FormId(ammo),
                              FormId(over), FormId(proj), proj ? At<float>(proj + 0x184) : -1.0f,
                              proj ? At<float>(proj + 0x17c) : -1.0f, At<float>(item + 0x38), At<float>(item + 0x40),
                              At<float>(item + 0x44), At<float>(item + 0x48));
        }
    }
    REX::INFO("ai:   items{} | must beat +0x184 {:.2f}, +0x188 {:.2f}", it.empty() ? " none" : it, At<float>(inv + 0x184),
              At<float>(inv + 0x188));
}
void LogRanges(std::uint32_t n) {
    const auto tlsArray = __readgsqword(0x58);
    const auto tls = At<std::uintptr_t>(tlsArray);
    if (!tls || !At<std::uint8_t>(tls + 0xbc)) return;
    const auto ctrl = At<std::uintptr_t>(At<std::uintptr_t>(At<std::uintptr_t>(tls + 0x1e0) + 0x160) + 0x60);
    const auto inv = At<std::uintptr_t>(ctrl + 0xa8);
    if (!inv) {
        REX::INFO("ai: Ground Attack start #{}: no combat range object", n);
        return;
    }
    const auto vt = At<std::uintptr_t>(inv);
    const auto base = REL::Offset(0).address();
    REX::INFO("ai: Ground Attack start #{}: range object vtable {:X}, +0x150..+0x17c: {:.2f} {:.2f} {:.2f} {:.2f} | "
              "{:.2f} {:.2f} {:.2f} {:.2f} | {:.2f} {:.2f} {:.2f} {:.2f} (landing radius +0x16c, walk +0x160 / +0x164)",
              n, vt ? vt - base + 0x140000000 : 0, At<float>(inv + 0x150), At<float>(inv + 0x154), At<float>(inv + 0x158),
              At<float>(inv + 0x15c), At<float>(inv + 0x160), At<float>(inv + 0x164), At<float>(inv + 0x168),
              At<float>(inv + 0x16c), At<float>(inv + 0x170), At<float>(inv + 0x174), At<float>(inv + 0x178),
              At<float>(inv + 0x17c));
    LogItems(inv);
}
// v6 (2026-12-20): the ground fight. Run 81: landed, the graph put the weapon away (as Skyrim's) and the AI never
// drew again or bit (agent G: only the equip nodes draw, and a slot's thread re-enters its equip node only when the
// slot's chosen item changes, FUN_141c878a0). Open: is the bite (slot CreatureBase, 7.17 m) chosen at all on the ground,
// where the 24 m flight floor is off? While a Ground Attack runs and its actor is landed, a log thread writes every
// 0.5 s: weapon state, the process's action blocks (+0xe8 / +0xe9), the range an item must beat (+0x184) and the
// chosen items per slot (sets A +0xf8 and B +0x120: {u32 count, items at +8, u16 slot mask at +0x20}; item +0x10 the
// form, +0x20 score, +0x30 slot mask, +0x38 reach, +0x44 max range; FUN_141bb2640) and the AI-equipped list (+0x148).
// Reads only (each through Readable); the pointers are taken at the node's start and dropped at its exit.
std::mutex g_snapLock;
std::uintptr_t g_snapActor = 0, g_snapInv = 0;
// v9's landed-walk counters (WalkDist / GroundPath below), read by the snapshots
std::atomic<std::uint32_t> g_walkChecks{ 0 }, g_walkFar{ 0 }, g_walkAsks{ 0 }, g_walkBuilt{ 0 };
std::atomic<std::uintptr_t> g_walkReq{ 0 };
std::atomic<std::uintptr_t> g_walkActor{ 0 };   // v12: the actor of the last ground path ask
std::array<std::atomic<std::uintptr_t>, 16> g_walkPr{};   // v13: pathing requests of the last 16 walk asks
std::atomic<std::uint32_t> g_walkPrAt{ 0 };
std::string SetItems(std::uintptr_t set) {
    const auto n = At<std::uint32_t>(set);
    const auto d = At<std::uintptr_t>(set + 8);
    std::string out = std::format("mask {:04X} n {}", At<std::uint16_t>(set + 0x20), n);
    for (std::uint32_t i = 0; d && i < n && i < 6; ++i) {
        const auto item = At<std::uintptr_t>(d + 8 * i);
        if (!item) continue;
        out += std::format(" [{:08X} slots {:04X} score {:.2f} reach {:.2f} max {:.2f}]", FormId(At<std::uintptr_t>(item + 0x10)),
                           At<std::uint16_t>(item + 0x30), At<float>(item + 0x20), At<float>(item + 0x38), At<float>(item + 0x44));
    }
    return out;
}
void Snapshots() {
    for (;;) {
        std::this_thread::sleep_for(std::chrono::milliseconds(500));
        std::uintptr_t actor, inv;
        {
            std::lock_guard l{ g_snapLock };
            actor = g_snapActor;
            inv = g_snapInv;
        }
        if (!actor || !inv || (At<std::uint32_t>(actor + kFlyBits) >> 14 & 7) != 0) continue;
        const auto proc = At<std::uintptr_t>(actor + 0x228);
        const auto eq = At<std::uintptr_t>(inv + 0x150);
        std::string equipped;
        for (std::uint32_t i = 0; eq && i < At<std::uint32_t>(inv + 0x148) && i < 4; ++i)
            equipped += std::format(" {:08X}", FormId(At<std::uintptr_t>(At<std::uintptr_t>(eq + 8 * i) + 0x10)));
        REX::INFO("ground: weapon state {} | action blocks {} {} | must beat +0x184 {:.2f} (+0x170 {:.2f} +0x178 {:.2f}) "
                  "+0x198 {:X} | set A {} | set B {} | AI-equipped n {}{}", At<std::uint8_t>(actor + 0xfc) & 7,
                  proc ? At<std::uint8_t>(proc + 0xe8) : 0xff, proc ? At<std::uint8_t>(proc + 0xe9) : 0xff,
                  At<float>(inv + 0x184), At<float>(inv + 0x170), At<float>(inv + 0x178), At<std::uint32_t>(inv + 0x198),
                  SetItems(inv + 0xf8), SetItems(inv + 0x120), At<std::uint32_t>(inv + 0x148), equipped);
        if (const auto req = g_walkReq.load())
            REX::INFO("ground: last walk request {:X} state {} | walk checks {} far {} asks {} built {}", req,
                      At<std::int32_t>(req + 0x14), g_walkChecks.load(), g_walkFar.load(), g_walkAsks.load(),
                      g_walkBuilt.load());
    }
}
std::uintptr_t ComCtrl() {
    const auto tls = At<std::uintptr_t>(__readgsqword(0x58));
    if (!tls || !At<std::uint8_t>(tls + 0xbc)) return 0;
    return At<std::uintptr_t>(At<std::uintptr_t>(At<std::uintptr_t>(tls + 0x1e0) + 0x160) + 0x60);
}
// the Equip Weapon / Equip Ranged Weapon node's start (CombatBehaviorEquipObject vtable slot 0x144cddda8 -> FUN_141c40460
// -> FUN_141c87de0), for an actor of a flying race (+0x4b0 bit 0x80): the only AI path that draws (agent G)
using Start_t = std::uint64_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
Start_t* g_equipStart = nullptr;
std::uint64_t EquipStart(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    const auto ctrl = ComCtrl();
    const auto actor = ctrl ? At<std::uintptr_t>(ctrl + 0x1c0) : 0;
    const bool flyer = actor && (At<std::uint8_t>(actor + 0x4b0) & 0x80);
    const auto before = flyer ? At<std::uint8_t>(actor + 0xfc) & 7 : 0;
    const auto r = g_equipStart(a, b, c, d);
    if (flyer)
        REX::INFO("ai: Equip Weapon start (fly state {}, weapon state {} -> {})", At<std::uint32_t>(actor + kFlyBits) >> 14 & 7,
                  before, At<std::uint8_t>(actor + 0xfc) & 7);
    return r;
}
// v7 (2026-12-20): every event sent to a flying-race actor's graph, in the air and on the ground, with what the graph
// answered. Run 82: landed, the graph reached Skyrim's ground combat state but the breath stuck in its inhale (no
// release) and no bite came; Skyrim's trace shows shoutStart -> shoutRelease 1.2 s later and attackStartBite. The
// Actor's graph holder (IAnimationGraphManagerHolder at Actor+0x60, vtable 0x144cb8d18, slot 1 = 0x140f09f60, taking
// (holder, name, r8 byte)) is where S2SFlightDiag v8 saw the AI's Equip / shoutStart / FireSingleStart_Mouth1 /
// IdleTaunt. Whatever the slot holds is chained (S2SCombat filters the same slot). Repeats are folded into a count.
using Notify_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
Notify_t* g_notify = nullptr;
std::mutex g_notifyLock;
std::string g_lastEvent;
std::uint32_t g_lastRepeats = 0;
std::uintptr_t NotifyHook(std::uintptr_t a_holder, std::uintptr_t a_name, std::uintptr_t a_arg, std::uintptr_t a_d) {
    const auto r = g_notify(a_holder, a_name, a_arg, a_d);
    const auto actor = a_holder - 0x60;
    if (!a_name || !(At<std::uint8_t>(actor + 0x4b0) & 0x80)) return r;
    const char* name = reinterpret_cast<const RE::BSFixedString*>(a_name)->c_str();
    std::string ev = std::format("{:08X} {} -> {} (fly state {}, weapon state {})", Id(actor), name ? name : "(null)",
                                 (r & 0xFF) ? "accepted" : "refused", At<std::uint32_t>(actor + kFlyBits) >> 14 & 7,
                                 At<std::uint8_t>(actor + 0xfc) & 7);
    std::lock_guard l{ g_notifyLock };
    if (ev == g_lastEvent) {
        ++g_lastRepeats;
        return r;
    }
    if (g_lastRepeats) REX::INFO("to graph: (previous repeated {} more times)", g_lastRepeats);
    REX::INFO("to graph: {}", ev);
    g_lastEvent = ev;
    g_lastRepeats = 0;
    return r;
}
bool HookNotify() {
    const auto slot = REL::Offset(0x144cb8d18 + 8 - kImageBase).address();
    const auto have = *reinterpret_cast<std::uintptr_t*>(slot);
    if (!have) return false;
    g_notify = reinterpret_cast<Notify_t*>(have);
    REL::Relocation<std::uintptr_t> at{ REL::Offset(0x144cb8d18 + 8 - kImageBase) };
    at.write_vfunc(0, NotifyHook);
    REX::INFO("events to flying-race actors' graphs logged (slot {:X} held {:X}{})", slot - REL::Offset(0).address() + kImageBase,
              have - REL::Offset(0).address() + kImageBase,
              have == REL::Offset(0x140f09f60 - kImageBase).address() ? ", the game's" : ", another plugin's: chained");
    return true;
}
void GaStart(std::uintptr_t a, std::uintptr_t b) {
    {
        const auto ctrl = ComCtrl();
        std::lock_guard l{ g_snapLock };
        g_snapActor = ctrl ? At<std::uintptr_t>(ctrl + 0x1c0) : 0;
        g_snapInv = ctrl ? At<std::uintptr_t>(ctrl + 0xa8) : 0;
    }
    const auto n = ++g_gaStarts;
    REX::INFO("ai: Ground Attack start #{} (in ground attack {}, landing {})", n, Landers(0), Landers(1));
    LogRanges(n);
    g_gaStart(a, b);
    REX::INFO("ai: Ground Attack start #{} returned (in ground attack {}, landing {})", n, Landers(0), Landers(1));
}
void GaExit(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d) {
    g_gaExit(a, b, c, d);
    {
        std::lock_guard l{ g_snapLock };
        g_snapActor = g_snapInv = 0;
    }
    REX::INFO("ai: Ground Attack exits (in ground attack {}, landing {})", Landers(0), Landers(1));
}
template <int I>
void LandStart(std::uintptr_t a, std::uintptr_t b) {
    REX::INFO("ai: Land{} start #{} (landing {})", I ? " (near)" : "", ++g_landStarts, Landers(1));
    g_landStart[I](a, b);
}
using LandBuild_t = std::uint64_t(std::uintptr_t, std::uintptr_t);
LandBuild_t* g_landBuild = nullptr;
std::uint64_t LandBuild(std::uintptr_t req, std::uintptr_t arg) {
    const auto r = g_landBuild(req, arg);
    REX::INFO("ai: landing path builder -> {}", r & 1 ? "built" : "NO PATH");
    return r;
}
template <class F>
F* VSlot(std::uintptr_t a_slot, std::uintptr_t a_want, F* a_fn, const char* a_what) {
    const auto slot = REL::Offset(a_slot - kImageBase).address();
    const auto have = *reinterpret_cast<std::uintptr_t*>(slot);
    if (have != REL::Offset(a_want - kImageBase).address()) {
        REX::ERROR("{}: slot holds {:X}; not logged", a_what, have);
        return nullptr;
    }
    auto* orig = reinterpret_cast<F*>(have);
    REL::Relocation<std::uintptr_t> at{ REL::Offset(a_slot - kImageBase) };
    at.write_vfunc(0, a_fn);
    return orig;
}
// v4 (2026-12-20): which flight-tree step runs after take-off. Run 67: after its take-off the dragon flew straight out
// to 220 m, lost the player (combat 2) and left combat; the flight tree FUN_141d2ea70 has "Orbit Distant" (condition
// FUN_141d2e9b0: the combat area, CombatController+0x138 vfunc 0x30, against the target) before the Attack Sequence
// (fly state 2: Orbit, then the Attack Selector). Each node's start (vtable slot 2) is logged with the actor's spot.
struct NodeLog { std::uintptr_t slot, want; const char* name; Node_t* orig; };
NodeLog g_nodes[] = {
    { 0x144cec540, 0x141d36a10, "Orbit Distant", nullptr }, { 0x144cec4e8, 0x141d36a90, "Orbit", nullptr },
    { 0x144cec198, 0x141d36ee0, "Hover", nullptr },         { 0x144cec140, 0x141d37210, "Dive Bomb", nullptr },
    { 0x144cec350, 0x141d37530, "Flying Attack", nullptr }, { 0x144cec3a8, 0x141d37250, "Perch Attack", nullptr },
    { 0x144cec598, 0x141d36850, "Takeoff", nullptr },       { 0x144cf42a0, 0x141da1940, "Search", nullptr },
    { 0x144ceb8a0, 0x141d08140, "Flee", nullptr },
};
std::uintptr_t CombatActor() {
    const auto tls = At<std::uintptr_t>(__readgsqword(0x58));
    if (!tls || !At<std::uint8_t>(tls + 0xbc)) return 0;
    const auto ctrl = At<std::uintptr_t>(At<std::uintptr_t>(At<std::uintptr_t>(tls + 0x1e0) + 0x160) + 0x60);
    return ctrl ? At<std::uintptr_t>(ctrl + 0x1c0) : 0;
}
template <int I>
void NodeStart(std::uintptr_t a, std::uintptr_t b) {
    const auto actor = CombatActor();
    REX::INFO("ai: {} start (actor at {:.1f} {:.1f} {:.1f}, fly state {})", g_nodes[I].name, At<float>(actor + 0x8c),
              At<float>(actor + 0x90), At<float>(actor + 0x94), (At<std::uint32_t>(actor + 0xf8) >> 14) & 7);
    g_nodes[I].orig(a, b);
}
template <std::size_t... I>
int HookNodes(std::index_sequence<I...>) {
    int n = 0;
    ([&] {
        auto& d = g_nodes[I];
        const auto have = *reinterpret_cast<std::uintptr_t*>(REL::Offset(d.slot - kImageBase).address());
        if (have != REL::Offset(d.want - kImageBase).address()) {
            REX::ERROR("{} start: slot holds {:X}; not logged", d.name, have);
            return;
        }
        d.orig = reinterpret_cast<Node_t*>(have);
        REL::Relocation<std::uintptr_t> at{ REL::Offset(d.slot - kImageBase) };
        at.write_vfunc(0, &NodeStart<static_cast<int>(I)>);
        ++n;
    }(), ...);
    return n;
}

void HookAi() {
    // the originals are stored before each write (other threads may call at once): VSlot returns the old pointer
    // only after writing, so set the globals from the slots first
    g_gaStart = *reinterpret_cast<Node_t**>(REL::Offset(0x144cec1f0 - kImageBase).address());
    g_gaExit = *reinterpret_cast<Node4_t**>(REL::Offset(0x144cec1f8 - kImageBase).address());
    g_landStart[0] = *reinterpret_cast<Node_t**>(REL::Offset(0x144cec2a0 - kImageBase).address());
    g_landStart[1] = *reinterpret_cast<Node_t**>(REL::Offset(0x144cec090 - kImageBase).address());
    const bool ga = VSlot<Node_t>(0x144cec1f0, 0x141d36d00, GaStart, "Ground Attack start") != nullptr;
    const bool gx = VSlot<Node4_t>(0x144cec1f8, 0x141d36d60, GaExit, "Ground Attack exit") != nullptr;
    for (auto [slot, fn] : { std::pair{ 0x144cec2a0ull, &LandStart<0> }, std::pair{ 0x144cec090ull, &LandStart<1> } }) {
        REL::Relocation<std::uintptr_t> at{ REL::Offset(slot - kImageBase) };   // whatever they hold (originals above)
        at.write_vfunc(0, fn);
    }
    const auto site = REL::Offset(0x140eb4c1e - kImageBase).address();
    if (*reinterpret_cast<const std::uint8_t*>(site) == 0xE8) {
        REL::Relocation<std::uintptr_t> at{ REL::Offset(0x140eb4c1e - kImageBase) };
        g_landBuild = reinterpret_cast<LandBuild_t*>(at.write_call<5>(LandBuild));
    }
    const auto nodes = HookNodes(std::make_index_sequence<std::size(g_nodes)>{});
    g_equipStart = *reinterpret_cast<Start_t**>(REL::Offset(0x144cddda8 - kImageBase).address());
    const bool eq = VSlot<Start_t>(0x144cddda8, 0x141c40460, EquipStart, "Equip Weapon start") != nullptr;
    if (!eq) g_equipStart = nullptr;
    std::thread(Snapshots).detach();
    HookNotify();
    REX::INFO("AI logged: Ground Attack start {} / exit {}, landing path builder {}, {} of {} other flight-tree steps, "
              "Equip Weapon start {}, ground snapshots every 0.5 s", ga, gx, g_landBuild != nullptr, nodes,
              std::size(g_nodes), eq);
}

// --- v8: the melee attack picker (agent M's trace, docs/spikes/dragon-expected-behaviour.md 2026-12-20; owner:
// "Yes"). Run 86: the race now carries Skyrim's attacks, yet no attack event reached the graph. FUN_141d42350 picks an
// attack (context, ...): it returns null when the melee controller's max reach ctl+0x84 is negative (ctl =
// *(context + 0x10); FUN_141d436e0 resets +0x80 / +0x84 to -FLT_MAX and only attacks with hit data raise them), else
// tests distance, cool-down, angle and chance. Logged at its 3 call sites: calls, picks, +0x80 / +0x84 and the picked
// attack's event (+0x10), a line whenever that changes and a count every 5 s while it is called. Log only.
using Pick_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t,
                              std::uintptr_t);
struct PickSite {
    std::uintptr_t at;
    const char* what;
    Pick_t* orig = nullptr;
    std::atomic<std::uint32_t> calls{ 0 }, picked{ 0 };
    std::atomic<std::int64_t> lastKey{ -1 };
};
PickSite g_pick[] = { { 0x141d441ca, "attack start" }, { 0x141c6440f, "FUN_141c641e0" },
                      { 0x141d44ddc, "FUN_141d44cf0" } };
std::atomic<std::int64_t> g_pickSummary{ 0 };

bool ReadFloat(std::uintptr_t a, float& out) {
    __try {
        std::memcpy(&out, reinterpret_cast<const void*>(a), sizeof(out));
        return true;
    } __except (1) {
        return false;
    }
}
bool ReadPtr(std::uintptr_t a, std::uintptr_t& out) {
    __try {
        std::memcpy(&out, reinterpret_cast<const void*>(a), sizeof(out));
        return true;
    } __except (1) {
        return false;
    }
}
bool EventName(std::uintptr_t fixed, char (&buf)[64]) {   // a BSFixedString at fixed: its text, or false
    __try {
        const char* t = reinterpret_cast<const RE::BSFixedString*>(fixed)->c_str();
        if (!t) return false;
        std::size_t i = 0;
        for (; i + 1 < sizeof(buf) && t[i]; ++i) buf[i] = t[i];
        buf[i] = 0;
        return true;
    } __except (1) {
        return false;
    }
}

template <int I>
std::uintptr_t PickHook(std::uintptr_t a, std::uintptr_t b, std::uintptr_t c, std::uintptr_t d, std::uintptr_t e,
                        std::uintptr_t f) {
    auto& s = g_pick[I];
    const auto r = s.orig(a, b, c, d, e, f);
    const auto n = ++s.calls;
    if (r) ++s.picked;
    std::uintptr_t ctl = 0;
    float lo = 0, hi = 0;
    const bool have = a && ReadPtr(a + 0x10, ctl) && ctl && ReadFloat(ctl + 0x80, lo) && ReadFloat(ctl + 0x84, hi);
    char ev[64] = "-";
    if (r && !EventName(r + 0x10, ev)) strcpy_s(ev, "?");
    // a line when the outcome changes: picked or not, and +0x84 by the metre
    const std::int64_t key = (r ? 1 : 0) | (static_cast<std::int64_t>(have ? (hi < -1e30f ? -1 : static_cast<int>(hi)) : -2)
                                            << 1);
    if (s.lastKey.exchange(key) != key)
        REX::INFO("picker at {}: call {} -> {} {} | controller {} +0x80 {:.2f} +0x84 {:.2f}", s.what, n,
                  r ? "picked" : "nothing", ev, have ? "ok" : "unreadable", lo, hi);
    const auto now = std::chrono::duration_cast<std::chrono::seconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    auto last = g_pickSummary.load();
    if (now - last >= 5 && g_pickSummary.compare_exchange_strong(last, now))
        REX::INFO("picker counts: attack start {} calls {} picked | FUN_141c641e0 {} / {} | FUN_141d44cf0 {} / {}",
                  g_pick[0].calls.load(), g_pick[0].picked.load(), g_pick[1].calls.load(), g_pick[1].picked.load(),
                  g_pick[2].calls.load(), g_pick[2].picked.load());
    return r;
}
template <int... I>
int WrapPicker(std::integer_sequence<int, I...>) {
    int n = 0;
    ((void)[&n] {
        auto& s = g_pick[I];
        const auto site = REL::Offset(s.at - kImageBase).address();
        const auto* b = reinterpret_cast<const std::uint8_t*>(site);
        std::int32_t rel;
        std::memcpy(&rel, b + 1, sizeof(rel));
        if (b[0] != 0xE8 || site + 5 + rel != REL::Offset(0x141d42350 - kImageBase).address()) {
            REX::ERROR("picker call at {:X} is not a plain call to FUN_141d42350; not logged", s.at);
            return;
        }
        REL::Relocation<std::uintptr_t> at{ REL::Offset(s.at - kImageBase) };
        s.orig = reinterpret_cast<Pick_t*>(at.write_call<5>(&PickHook<I>));
        ++n;
    }(), ...);
    return n;
}

// --- v9: the landed walk (docs/spikes/dragon-expected-behaviour.md 2026-12-20, runs 93 / 94; owner: "It needs to be
// able to walk"). Question: with the player 40 m from the landed dragon, does the Ground Attack node's walk step ask
// for a ground path, and is the path built, run or failed? In its update FUN_141d33410, during the ground phase with
// no path, 0x141d336db calls FUN_141c21dc0(actor, target) = squared distance, compared with the combat inventory's
// +0x160 squared; when farther, 0x141d33708 calls FUN_141e43000(actor, target, +0x164, 4) for a ground path request
// (its state at +0x14: 1 - 4 live, 6 failed). Both calls are wrapped; a line on the first call and then every 2 s
// while called; the last request's state is added to the ground snapshot. Log only.
using Dist_t = float(std::uintptr_t, std::uintptr_t);
using GroundPath_t = std::uintptr_t(std::uintptr_t, std::uintptr_t, float, std::uint32_t);
Dist_t* g_walkDist = nullptr;
GroundPath_t* g_groundPath = nullptr;
std::atomic<std::int64_t> g_walkLogAt{ -100 };
std::int64_t NowS() {
    return std::chrono::duration_cast<std::chrono::seconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
bool WalkLogDue(std::uint32_t n) {
    const auto now = NowS();
    auto last = g_walkLogAt.load();
    return (n == 1 || now - last >= 2) && g_walkLogAt.compare_exchange_strong(last, now);
}
// v14 TEST SWITCH (runs 102, 104: the AI kept the breath selected, so it never asked for a walk and the question
// "which arbiter call ends the walk path" got no data; owner 2026-12-21: "Yes, add the walk switch and run it"). For a
// landed actor of a flying race (+0x4b0 bit 0x80, fly state 0) the walk check uses the bite's distances whatever item
// is selected: farther than 9 m it is told the target is beyond the walk distance, and the path asked for ends 7.17 m
// from the target (the bite's +0x160 / +0x164). It changes what the AI asks for: tests only, never for the dragon's
// normal build.
constexpr bool kForceWalk = true;
constexpr float kBiteWalk = 9.0f, kBiteReach = 7.17f;
std::atomic<std::uint32_t> g_forced{ 0 };
bool ForceWalkFor(std::uintptr_t actor) {
    return kForceWalk && actor && (At<std::uint32_t>(actor + 0x4b0) & 0x80) && Fly(actor) == 0;
}
float WalkDist(std::uintptr_t actor, std::uintptr_t target) {
    const float d2 = g_walkDist(actor, target);
    const auto ctrl = ComCtrl();
    const auto inv = ctrl ? At<std::uintptr_t>(ctrl + 0xa8) : 0;
    const float walkAt = inv ? At<float>(inv + 0x160) : -1.0f;
    const auto n = ++g_walkChecks;
    if (walkAt * walkAt <= d2) ++g_walkFar;
    if (WalkLogDue(n))
        REX::INFO("walk: check {} (far {}) actor {:08X} fly state {} | target {:.1f} m, walks beyond +0x160 {:.2f} m "
                  "(+0x164 {:.2f}) | ground path asks {} built {}", n, g_walkFar.load(), Id(actor),
                  actor ? Fly(actor) : 9, d2 > 0 ? std::sqrt(d2) : 0.0f, walkAt, inv ? At<float>(inv + 0x164) : -1.0f,
                  g_walkAsks.load(), g_walkBuilt.load());
    if (ForceWalkFor(actor) && walkAt > kBiteWalk && d2 > kBiteWalk * kBiteWalk && d2 <= walkAt * walkAt) {
        ++g_forced;
        return walkAt * walkAt * 1.01f + 1.0f;   // just past the check, no other use of the value
    }
    return d2;
}
// v10 (run 95: 648 asks, each replaced a frame later, speed 0): the state the previous request ended in, read when the
// next one is asked (the node asks only after releasing it: state outside 1 - 4, or the give-up check below true;
// the memory may be freed by then, so the value is a supported reading), counted by state; and the give-up check
// FUN_141c2c5b0 at 0x141d335e2 (called only for a live request), counted by answer.
std::array<std::atomic<std::uint32_t>, 9> g_walkEnd{};   // 0 - 7 by state, 8 any other
std::atomic<std::uint32_t> g_giveUpTrue{ 0 }, g_giveUpFalse{ 0 };
using GiveUp_t = std::uint64_t();
GiveUp_t* g_giveUp = nullptr;
std::uint64_t GiveUp() {
    const auto r = g_giveUp();
    ((r & 0xff) ? g_giveUpTrue : g_giveUpFalse)++;
    return r;
}
std::string WalkEnds() {
    std::string t;
    for (std::size_t i = 0; i < g_walkEnd.size(); ++i)
        if (const auto n = g_walkEnd[i].load()) t += std::format(" {}:{}", i < 8 ? std::to_string(i) : "other", n);
    return t.empty() ? " none" : t;
}
std::uintptr_t GroundPath(std::uintptr_t actor, std::uintptr_t target, float range, std::uint32_t flags) {
    if (const auto prev = g_walkReq.load()) {
        const auto st = At<std::int32_t>(prev + 0x14);
        g_walkEnd[st >= 0 && st < 8 ? st : 8]++;
    }
    if (ForceWalkFor(actor) && range > kBiteReach) range = kBiteReach;   // v14 test switch: the bite's reach
    const auto r = g_groundPath(actor, target, range, flags);
    const auto n = ++g_walkAsks;
    if (r) ++g_walkBuilt;
    g_walkActor = actor;
    if (r) {   // v13: remember the walk request's pathing request (request vfunc +0x90), as the arbiter holds it
        const auto vt = At<std::uintptr_t>(r);
        const auto f = vt ? At<std::uintptr_t>(vt + 0x90) : 0;
        if (f) g_walkPr[g_walkPrAt++ % g_walkPr.size()] = reinterpret_cast<std::uintptr_t (*)(std::uintptr_t)>(f)(r);
    }
    g_walkReq = r;
    if (n <= 5 || WalkLogDue(n))
        REX::INFO("walk: ground path ask {} actor {:08X} fly state {} range {:.2f} flags {} -> request {:X} state {} | "
                  "earlier requests ended in state{} | give-up check true {} false {}", n, Id(actor),
                  actor ? Fly(actor) : 9, range, flags, r, r ? At<std::int32_t>(r + 0x14) : -1, WalkEnds(),
                  g_giveUpTrue.load(), g_giveUpFalse.load());
    return r;
}
int WrapWalk() {
    int n = 0;
    for (auto [at, want] : { std::pair{ 0x141d336dbull, 0x141c21dc0ull }, std::pair{ 0x141d33708ull, 0x141e43000ull },
                             std::pair{ 0x141d335e2ull, 0x141c2c5b0ull } }) {
        const auto site = REL::Offset(at - kImageBase).address();
        const auto* b = reinterpret_cast<const std::uint8_t*>(site);
        std::int32_t rel;
        std::memcpy(&rel, b + 1, sizeof(rel));
        if (b[0] != 0xE8 || site + 5 + rel != REL::Offset(want - kImageBase).address()) {
            REX::ERROR("walk call at {:X} is not a plain call to {:X}; not logged", at, want);
            continue;
        }
        REL::Relocation<std::uintptr_t> r{ REL::Offset(at - kImageBase) };
        if (want == 0x141c21dc0ull) g_walkDist = reinterpret_cast<Dist_t*>(r.write_call<5>(WalkDist));
        else if (want == 0x141c2c5b0ull) g_giveUp = reinterpret_cast<GiveUp_t*>(r.write_call<5>(GiveUp));
        else g_groundPath = reinterpret_cast<GroundPath_t*>(r.write_call<5>(GroundPath));
        ++n;
    }
    return n;
}

// --- v11 (run 96: 180 of 268 walk requests ended in state 6; agent W's trace, docs/spikes/dragon-expected-behaviour.md
// 2026-12-20). Question: which branch fails the landed dragon's ground path, and with what start location? The update
// FUN_141e20380 asks the path follower for the status: 0 -> FUN_141e20750 (not held; fails when the start location is
// unresolved, the goal is in an avoid sphere, or the request is still in state 1), -1 -> FUN_141e20920 (search
// failed); FUN_141e20280 also calls FUN_141e20750. The three calls are wrapped; for the dragon's walk requests only
// (the one GroundPath last returned) each call is counted, and logged (the first 3 per branch, then every 3 s) with the
// pathing request (request vfunc +0x90): the start location (+0x18) resolved (FUN_1426731d0), its type byte (+0x40;
// 2 = spatial graph / flight builder, supported), the raw words +0x18 .. +0x58, radius +0x148, traversal flags
// +0x164 (0x10 = large actor) and +0x160, and the request's state before and after. Log only.
using Branch_t = void(std::uintptr_t);
using Resolved_t = bool(std::uintptr_t);
struct WalkBranch {
    std::uintptr_t at, want;
    const char* what;
    Branch_t* orig = nullptr;
    std::atomic<std::uint32_t> n{ 0 };
    std::atomic<std::int64_t> logAt{ -100 };
};
WalkBranch g_branch[] = { { 0x141e20491, 0x141e20750, "status 0, not held (FUN_141e20750)" },
                          { 0x141e204a3, 0x141e20920, "status -1, search failed (FUN_141e20920)" },
                          { 0x141e20365, 0x141e20750, "update, not held (FUN_141e20280 -> FUN_141e20750)" } };
std::string PathingDump(std::uintptr_t req) {
    const auto vt = At<std::uintptr_t>(req);
    const auto f = vt ? At<std::uintptr_t>(vt + 0x90) : 0;
    if (!f) return "no pathing request";
    const auto pr = reinterpret_cast<std::uintptr_t (*)(std::uintptr_t)>(f)(req);
    if (!pr) return "pathing request null";
    const bool resolved = reinterpret_cast<Resolved_t*>(REL::Offset(0x1426731d0 - kImageBase).address())(pr + 0x18);
    std::string raw;
    for (int i = 0; i < 9; ++i) raw += std::format(" {:X}", At<std::uint64_t>(pr + 0x18 + 8 * i));
    return std::format("pathing request {:X}: start resolved {} type {} | +0x18..+0x58{} | radius +0x148 {:.2f} "
                       "traversal +0x164 {:X} +0x160 {:X} | goal +0x60 {:.1f} {:.1f} {:.1f}", pr, resolved,
                       At<std::uint8_t>(pr + 0x40), raw, At<float>(pr + 0x148), At<std::uint32_t>(pr + 0x164),
                       At<std::uint32_t>(pr + 0x160), At<float>(pr + 0x60), At<float>(pr + 0x64), At<float>(pr + 0x68));
}
template <int I>
void BranchHook(std::uintptr_t req) {
    auto& b = g_branch[I];
    if (!req || req != g_walkReq.load()) {
        b.orig(req);
        return;
    }
    const auto n = ++b.n;
    const auto before = At<std::int32_t>(req + 0x14);
    std::string dump;
    const auto now = NowS();
    auto last = b.logAt.load();
    const bool log = (n <= 3 || now - last >= 3) && b.logAt.compare_exchange_strong(last, now);
    if (log) {
        dump = PathingDump(req);
        // v12 (agent W follow-up #3, 2026-12-21): the path follower that holds a ground path is in the ground agent
        // set (movement controller actor+0x240, +0xc0 = 2 / 7 / 8 / 0xa / 0xc); the flight set (3 / 0xb) has only the
        // flight follower, and run 75 showed set 0 (no follower) through landings. Which set is the landed dragon on?
        const auto actor = g_walkActor.load();
        const auto ctrl = actor ? At<std::uintptr_t>(actor + 0x240) : 0;
        dump += ctrl ? std::format(" | agent set +0xc0 {} +0xc4 {} mode +0x5c {} | fly state {}", At<std::int32_t>(ctrl + 0xc0),
                                   At<std::uint8_t>(ctrl + 0xc4), At<std::uint8_t>(ctrl + 0x5c),
                                   (At<std::uint32_t>(actor + 0xf8) >> 14) & 7)
                     : " | no movement controller";
    }
    b.orig(req);
    if (log)
        REX::INFO("walk branch {}: call {} request {:X} state {} -> {} | {} | counts: not held {} search failed {} "
                  "update not held {}", b.what, n, req, before, At<std::int32_t>(req + 0x14), dump,
                  g_branch[0].n.load(), g_branch[1].n.load(), g_branch[2].n.load());
}
template <int... I>
int WrapBranches(std::integer_sequence<int, I...>) {
    int n = 0;
    ((void)[&n] {
        auto& b = g_branch[I];
        const auto site = REL::Offset(b.at - kImageBase).address();
        const auto* p = reinterpret_cast<const std::uint8_t*>(site);
        std::int32_t rel;
        std::memcpy(&rel, p + 1, sizeof(rel));
        if (p[0] != 0xE8 || site + 5 + rel != REL::Offset(b.want - kImageBase).address()) {
            REX::ERROR("walk branch call at {:X} is not a plain call to {:X}; not logged", b.at, b.want);
            return;
        }
        REL::Relocation<std::uintptr_t> r{ REL::Offset(b.at - kImageBase) };
        b.orig = reinterpret_cast<Branch_t*>(r.write_call<5>(&BranchHook<I>));
        ++n;
    }(), ...);
    return n;
}

// --- v13 (run 103: with the large-actor filter off, 3561 walk requests still "not held"; agent W follow-up #3). The
// arbiter (MovementPathManagerArbiter) holds the pathing request at +0x40 and its state at +0x60; only FUN_142708e50
// (arbiter, failed) sets it back to 0 (failed 1: PathFailed, 0: PathCleared). Question: which of its 10 callers ends
// the dragon's walk paths - the update's search result (FUN_142707540, 2 sites) or follower check, the event handler
// (FUN_1427095a0, 2), the submit refusing (FUN_142707dc0), clear / stop / fail (FUN_142708000 / 100 / 250, 142709370)?
// Each call site is wrapped; calls whose held request is one of the last 16 walk asks' are counted per site and flag,
// logged every 3 s with the arbiter's state before. Log only.
using ArbFail_t = std::uint64_t(std::uintptr_t, char, std::uintptr_t, std::uintptr_t);
struct ArbSite {
    std::uintptr_t at;
    const char* what;
    ArbFail_t* orig = nullptr;
    std::atomic<std::uint32_t> failed{ 0 }, cleared{ 0 };
};
ArbSite g_arb[] = { { 0x1427075d1, "update 1 (FUN_142707540)" }, { 0x14270768e, "update 2 (FUN_142707540)" },
                    { 0x14270966f, "event 1 (FUN_1427095a0)" }, { 0x1427096e9, "event 2 (FUN_1427095a0)" },
                    { 0x142707f52, "submit (FUN_142707dc0)" }, { 0x1427080a4, "FUN_142708000" },
                    { 0x1427081ee, "FUN_142708100" }, { 0x1427093cc, "FUN_142709370 a" },
                    { 0x142709480, "FUN_142709370 b" }, { 0x142708256, "FUN_142708250" } };
std::atomic<std::int64_t> g_arbLogAt{ -100 };
std::atomic<std::uint32_t> g_arbStateBefore[4]{};
bool IsWalkPr(std::uintptr_t pr) {
    if (!pr) return false;
    for (auto& w : g_walkPr)
        if (w.load() == pr) return true;
    return false;
}
// v15 TEST (run 106: with Walks set, 403 of 425 walk paths still ended in the search). Question: at which builder stage do
// they fail, and does the same kind of request pass with a 2 m radius instead of the dragon's 4.64 m? The navmesh path
// builder's run (CombatPathBuilderNavmeshStandard vtable slot 0x144c299d0 -> FUN_141e29710, rcx = builder, builder+8 = the
// pathing request) leaves its status at +0x48 (4 ok, 5 fail, 3 paused) and the stage it stopped at in +0x4c (agent W:
// 0 no navmesh / route, 2 start or goal, 4 A*, 5 smoothing or goal check), retries +0x64, blocked portals +0x68. Every
// second walk request gets radius (+0x148) 2 m before its run. Tests only.
constexpr bool kRadiusTest = true;
constexpr float kSmallRadius = 2.0f;
constexpr std::uintptr_t kBuilderRunSlot = 0x144c299d0, kBuilderRun = 0x141e29710;
using BuilderRun_t = bool(std::uintptr_t);
BuilderRun_t* g_builderRun = nullptr;
std::atomic<std::uint32_t> g_stage[2][3][8]{};   // [small radius][ok, failed, other][stage 0 - 6, 7 any other]
std::atomic<std::uint32_t> g_builderRuns{ 0 };
std::atomic<std::int64_t> g_stageLogAt{ -100 };
int WalkPrIndex(std::uintptr_t pr) {             // the newest ask that used this request address, or -1
    if (!pr) return -1;
    const auto at = g_walkPrAt.load();
    for (std::uint32_t k = 1; k <= g_walkPr.size() && k <= at; ++k)
        if (g_walkPr[(at - k) % g_walkPr.size()].load() == pr) return static_cast<int>((at - k) & 0x7fffffff);
    return -1;
}
std::string StageCounts() {
    std::string t;
    const char* kinds[] = { "ok", "failed", "other" };
    for (int r = 0; r < 2; ++r) {
        t += r ? " | radius 2 m:" : " | own radius:";
        for (int k = 0; k < 3; ++k)
            for (int i = 0; i < 8; ++i)
                if (const auto n = g_stage[r][k][i].load()) t += std::format(" {} at stage {}: {}", kinds[k], i, n);
    }
    return t;
}
bool BuilderRun(std::uintptr_t builder) {
    const auto pr = builder ? At<std::uintptr_t>(builder + 8) : 0;
    const int ask = WalkPrIndex(pr);
    if (ask < 0) return g_builderRun(builder);
    const bool small = kRadiusTest && (ask & 1);
    const float own = At<float>(pr + 0x148);
    if (small && own > kSmallRadius) *reinterpret_cast<float*>(pr + 0x148) = kSmallRadius;
    const float used = At<float>(pr + 0x148);
    const bool r = g_builderRun(builder);
    const auto status = At<std::uint32_t>(builder + 0x48), stage = At<std::uint32_t>(builder + 0x4c);
    if (status != 3)   // 3: paused, runs again
        g_stage[small][status == 4 ? 0 : status == 5 ? 1 : 2][stage < 7 ? stage : 7]++;
    const auto n = ++g_builderRuns;
    const auto now = NowS();
    auto last = g_stageLogAt.load();
    if (n <= 12 || (now - last >= 3 && g_stageLogAt.compare_exchange_strong(last, now)))
        REX::INFO("path builder run {} ask {} radius {:.2f} (was {:.2f}): status {} stage {} retries +0x64 {} blocked "
                  "+0x68 {} | so far{}", n, ask, used, own, status, stage, At<std::uint32_t>(builder + 0x64),
                  At<std::uint32_t>(builder + 0x68), StageCounts());
    return r;
}
bool WrapBuilder() {
    REL::Relocation<std::uintptr_t> at{ REL::Offset(kBuilderRunSlot - kImageBase) };
    const auto want = REL::Offset(kBuilderRun - kImageBase).address();
    if (At<std::uintptr_t>(at.address()) != want) return false;
    g_builderRun = reinterpret_cast<BuilderRun_t*>(want);
    at.write_vfunc(0, &BuilderRun);
    return true;
}
template <int I>
std::uint64_t ArbHook(std::uintptr_t arb, char failed, std::uintptr_t p3, std::uintptr_t p4) {
    auto& site = g_arb[I];
    if (arb && IsWalkPr(At<std::uintptr_t>(arb + 0x40))) {
        (failed ? site.failed : site.cleared)++;
        const auto st = At<std::uint32_t>(arb + 0x60);
        g_arbStateBefore[st < 3 ? st : 3]++;
        const auto now = NowS();
        auto last = g_arbLogAt.load();
        if (now - last >= 3 && g_arbLogAt.compare_exchange_strong(last, now)) {
            std::string sites;
            for (const auto& a : g_arb)
                if (a.failed.load() || a.cleared.load())
                    sites += std::format(" | {}: failed {} cleared {}", a.what, a.failed.load(), a.cleared.load());
            REX::INFO("arbiter ended a walk path at {} (failed {}, state before {}); so far{} | states before: 0 {} "
                      "1 searching {} 2 following {} other {}", site.what, static_cast<int>(failed), st, sites,
                      g_arbStateBefore[0].load(), g_arbStateBefore[1].load(), g_arbStateBefore[2].load(),
                      g_arbStateBefore[3].load());
        }
    }
    return site.orig(arb, failed, p3, p4);
}
template <int... I>
int WrapArb(std::integer_sequence<int, I...>) {
    int n = 0;
    ((void)[&n] {
        auto& a = g_arb[I];
        const auto site = REL::Offset(a.at - kImageBase).address();
        const auto* p = reinterpret_cast<const std::uint8_t*>(site);
        std::int32_t rel;
        std::memcpy(&rel, p + 1, sizeof(rel));
        if (p[0] != 0xE8 || site + 5 + rel != REL::Offset(0x142708e50 - kImageBase).address()) {
            REX::ERROR("arbiter call at {:X} is not a plain call to FUN_142708e50; not logged", a.at);
            return;
        }
        REL::Relocation<std::uintptr_t> r{ REL::Offset(a.at - kImageBase) };
        a.orig = reinterpret_cast<ArbFail_t*>(r.write_call<5>(&ArbHook<I>));
        ++n;
    }(), ...);
    return n;
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) {
        HookHandlers(std::make_integer_sequence<int, std::size(g_handlers)>{});
        WrapSites(std::make_integer_sequence<int, std::size(g_sites)>{});
        HookAi();
        REX::INFO("melee attack picker logged at {} of {} call sites",
                  WrapPicker(std::make_integer_sequence<int, std::size(g_pick)>{}), std::size(g_pick));
        REX::INFO("landed walk logged at {} of 3 call sites", WrapWalk());
        REX::INFO("walk failure branches logged at {} of {} call sites",
                  WrapBranches(std::make_integer_sequence<int, std::size(g_branch)>{}), std::size(g_branch));
        REX::INFO("arbiter path ends logged at {} of {} call sites",
                  WrapArb(std::make_integer_sequence<int, std::size(g_arb)>{}), std::size(g_arb));
        REX::INFO("path builder stage {}", WrapBuilder() ? "logged" : "NOT logged: the slot holds another function");
        int h = 0, w = 0;
        for (auto& x : g_handlers) h += x.orig != nullptr;
        for (auto& x : g_sites) w += x.orig != nullptr;
        REX::INFO("logging {} of {} flight handlers and {} of {} fly-state writer calls", h, std::size(g_handlers), w,
                  std::size(g_sites));
    }
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse, { .trampoline = true, .trampolineSize = 768 });   // 14 bytes per wrapped call, 33 calls
    REX::INFO("S2SFlightEvents v15 TEST (walk forced beyond 9 m for a landed flyer; 2 m path radius on every second walk request) loading (flight-state event log for tests: flight handler calls, fly-state writes, the AI's Ground Attack / Land starts, their ranges, landing paths, the flight tree's other steps, Equip Weapon starts, ground snapshots and events sent to flying-race actors' graphs, the melee attack picker, the landed walk step)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
