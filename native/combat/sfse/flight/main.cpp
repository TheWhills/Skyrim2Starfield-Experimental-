// S2SFlight SFSE plugin: lets flying NPCs move (docs/spikes/dragon-flight.md, 2026-12-15). Starfield's AI, flight paths
// and steering work for an NPC in a fly state (verified in game with S2SFlightDiag: a ~10 m/s velocity toward each path
// goal on the character controller), but the controller then sits in state 4 (Flying), whose per-frame step is an empty
// `ret 0`, and in that state the controller update (FUN_1423ad990) takes a kinematic branch that never moves the actor.
// The engine itself asks for state 6 (Floating) every frame for a weightless actor (FUN_1418f2f40 at 0x1418f3be5), but a
// pending state is only committed by a state's step - and Flying's does nothing. This plugin gives Flying the step every
// other simple state has (Climbing's 0x1423f3790: commit a pending state via FUN_1423ad7b0), so the engine's own request
// goes through and the controller moves the NPC with Floating's physics and collision.
//
// Starfield 1.16.244 (headless Ghidra, agent L; every check below verified by Claude in Starfield.exe): the patch is
// refused unless all of them hold.
//
// Second patch (agent P, checked by Claude): an actor's move and its controller step only run from its animation update
// (the graph's transform-delta event), and the per-actor job FUN_141a850a0 skips that update when the actor is put on
// "minimal update" - FUN_14195acd0(actor, bMinimalUpdateOnFullOcclusion:AI && actor+0x4d8 bit 0x4 "fully occluded"),
// recomputed every frame at 0x141a85424. A flyer put there mid-air can never move out again (the dragon froze at its
// pull-out points). The call is wrapped: an actor in a fly state is never put on minimal update; everything else as
// before. Each override is counted and logged once a second.
//
// Third patch (2026-12-18, agent U; checked by Claude, verified in game in run 39): physics writes an actor's position
// in one place, FUN_141b031f0(actor, xyz), called only at 0x141954484 from the actor's MoveFinish event sink. It keeps
// the actor's height (x / y still apply) while the active graph's foot IK is on - an AnimationManager whose
// BGSFootIkImplementation (+0x2b8) has byte +0x15 set - unless an active node carries "Disable Foot IK". A flyer has no
// ground for foot IK, so its height froze for minutes. The converter flags a flyer's airborne states (behavior_to_agx);
// as a backup, the byte is cleared around the write for an actor in a fly state (and put back after), and for a
// landed actor of a flying race too: its rig matches none of the root graph's foot-IK leg sets, so with the hold on
// it stayed where the landing ended, 4 m up, and could never follow the ground (run 65, 2026-12-19).
//
// Fourth patch: the hover ring. Starfield searches hover points at a ground distance in [min - 4, max + 4] m, from the
// chosen combat item's range (agent T); a flyer whose AI picks no item gets [-4, 4] and hovers on top of its target.
// Where the converter wrote a race's Skyrim hover distance (Data/SFSE/Plugins/S2SFlight/*.txt, "hover_ring <m>"), that
// zero-range search uses Skyrim's distance +- 1 m instead (Skyrim's dragon: 21.1 m in all 10 measured hovers).
//
// (The hover arrival speed tried in v3 is gone: with it the dragon flew through the hover point and no hover
// started at all, run 41.)
//
// Fifth patch: the hover start (2026-12-19, decompiled by Claude, verified in game with S2SFlightDiag v27, run 43).
// When a hover path finishes, the actor's path-complete handler FUN_14194fd30(actor, event) starts the hover only if
// the finished request (event+0x10) is still the actor's current movement request (read with FUN_1412ab340 at
// 0x14194fd57), and HoverStart FUN_141946c80 reads the current request again (at 0x141946d60) for the hover point, its
// heading and the hover-enter IDLE. But the combat AI's hover node starts its next path within 0.15 s of the follower
// finishing, before the completion reaches the handler: in run 43 all three of the dragon's finished hover paths were
// already replaced, and no hover started. For an actor in fly state 2 whose finished request is a FlyHover request,
// this plugin lets both reads see the finished request (the handler's current request is released and cleared, so its
// "same request" test passes; HoverStart's is swapped for the finished one, with the reference counts kept). Nothing
// changes for any other actor or request. The handler is registered per actor as a functor (lea at 0x1419505fa in
// FUN_1419502b0); that lea is pointed at a jump to this plugin's handler, which calls the game's.
//
// Sixth patch: the landing arrival (2026-12-19, decompiled by Claude; runs 47 - 49). The landing path builder
// FUN_140eb0340 (called at 0x140eb4c1e, (request**, arg) -> bool) ends the path the landing clip's travel short of the
// landing point, stores the clip's speed (its ground travel / its length) at +0x1d0 (0x140eb1740) and sets the goal
// speed +0x98 to 0 (0x140eb0586). With goal speed 0 the flight follower crawls the last ~6 m at 0.6 m/s, and the
// Ground Attack node dropped the path ~12 s after it started, 1 m short (run 49): the landing clip never started.
// A landing path whose clip travels (0.1 - 100 m/s) is given that clip speed as its goal speed, so the flyer arrives
// at the speed the landing clip carries on (Skyrim's dragon: 29.3 m in 3.33 s, 8.8 m/s). A clip that does not
// travel keeps the game's 0.
//
// Seventh patch: the landing start (2026-12-19, decompiled by Claude; run 53). A finished FlyLand request goes the same
// way as a hover: the path-complete handler skips it when the request was already replaced (all 8 finished landing
// paths in run 53 were), and the landing start FUN_141945f40 (called at 0x14194fe4f) reads the current request again
// at 0x141946040 and lands only on a FlyLand request. The fifth patch's handling now covers FlyLand requests too
// (type hash FUN_140ea63d0 / DAT_1461eae04), for an actor in fly state 2; the landing start's read is swapped like
// HoverStart's.
//
// Eighth patch: the redraw after a landing (2026-12-20, agent G's trace, checked by Claude; run 81 and the Skyrim trace
// dragon03_aggro). At the end of a landing Skyrim's own dragon graph enters its non-combat ground idle, whose enter event
// weaponSheathe puts the weapon away (state 0); Skyrim's AI draws again 0.7 s later (Equip -> the graph's ground combat
// state, which holds the bite / tail / wing attacks) and bites. Starfield's AI calls DrawWeapon only from its equip
// nodes, which a slot's thread re-enters only when the slot's chosen item changes (FUN_141c878a0), so after the graph's
// sheathe nothing ever draws: the converted dragon stood 10 s with its weapon away and never bit. While the Ground
// Attack node runs for a landed actor of a flying race (fly state 0) whose weapon is away, its update now calls the
// game's DrawWeapon (Actor vfunc 0x9b0, FUN_141913c50; the same call the equip node makes), so the draw goes through
// the game's own action and graph event, as in Skyrim.
#include <array>
#include <intrin.h>
#include <climits>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <atomic>
#include <chrono>
#include <cstring>
#include <mutex>
#include <thread>
#include <unordered_map>

namespace {

constexpr std::uintptr_t kImageBase = 0x140000000;
constexpr std::uintptr_t kFlyingVtbl = 0x144d65978 - kImageBase;   // bhkCharacterStateFlying
constexpr std::size_t kStepSlot = 8;                               // (state, controller) per-frame step
constexpr std::uintptr_t kEmptyStep = 0x1402b56d0 - kImageBase;    // c2 00 00: ret 0
constexpr std::uintptr_t kCommit = 0x1423ad7b0 - kImageBase;       // commit the pending state (+0x328 -> +0x2e8)
constexpr std::uintptr_t kFloatingStepSlot = 0x144d69840 - kImageBase;
constexpr std::uintptr_t kFloatingStep = 0x1423f1d90 - kImageBase;
constexpr std::uintptr_t kFloatRequest = 0x1418f3be5 - kImageBase;  // mov dword [r13+0x328], 6
constexpr std::ptrdiff_t kPending = 0x328;
constexpr std::uint32_t kNothingPending = 0xB;

constexpr std::array<std::uint8_t, 3> kEmptyBytes{ 0xC2, 0x00, 0x00 };
constexpr std::array<std::uint8_t, 18> kCommitBytes{ 0x40, 0x53, 0x48, 0x83, 0xEC, 0x40, 0x83, 0xB9, 0x28,
                                                     0x03, 0x00, 0x00, 0x0B, 0x48, 0x8B, 0xD9, 0x74, 0x56 };
constexpr std::array<std::uint8_t, 11> kFloatRequestBytes{ 0x41, 0xC7, 0x85, 0x28, 0x03, 0x00, 0x00, 0x06, 0x00, 0x00, 0x00 };

template <std::size_t N>
bool Matches(std::uintptr_t a_addr, const std::array<std::uint8_t, N>& a_bytes) {
    return std::memcmp(reinterpret_cast<const void*>(a_addr), a_bytes.data(), N) == 0;
}

constexpr std::uintptr_t kMinimalSite = 0x141a85408 - kImageBase;  // cmp byte [setting],dil ... call FUN_14195acd0
constexpr std::ptrdiff_t kMinimalCall = 0x1c;                       // the call's offset in the checked bytes
constexpr std::uintptr_t kSetMinimal = 0x14195acd0 - kImageBase;
constexpr std::ptrdiff_t kFlyerRace = 0x4b0;                        // bit 0x80: the race flies (FUN_1418db1e0)
constexpr std::ptrdiff_t kFlyState = 0xf8;                          // bits 0x1c000 >> 14: 0 not flying
constexpr std::ptrdiff_t kOccluded = 0x4d8;
constexpr std::array<std::uint8_t, 33> kMinimalSiteBytes{ 0x40, 0x38, 0x3D, 0x21, 0xF1, 0x4B, 0x04, 0x74, 0x11, 0x8B, 0x81,
                                                          0xD8, 0x04, 0x00, 0x00, 0xC1, 0xE8, 0x02, 0xA8, 0x01, 0x74, 0x04,
                                                          0xB2, 0x01, 0xEB, 0x02, 0x32, 0xD2, 0xE8, 0xA7, 0x58, 0xED, 0xFF };
constexpr std::array<std::uint8_t, 14> kSetMinimalBytes{ 0x40, 0x53, 0x55, 0x56, 0x57, 0x41, 0x56,
                                                         0x48, 0x83, 0xEC, 0x40, 0x0F, 0xB6, 0xFA };

using SetMinimal_t = void(std::uint8_t* a_actor, bool a_minimal);
SetMinimal_t* g_setMinimal = nullptr;
std::atomic<std::uint32_t> g_kept{ 0 };      // flyer calls with minimal asked and refused, since the last log
std::atomic<std::uint32_t> g_occluded{ 0 };  // flyer calls with the fully-occluded bit set, since the last log

std::uint32_t U32(const std::uint8_t* a_at) {
    std::uint32_t v;
    std::memcpy(&v, a_at, sizeof(v));
    return v;
}

void SetMinimal(std::uint8_t* a_actor, bool a_minimal) {
    if (a_actor && ((U32(a_actor + kFlyState) >> 14) & 7) != 0) {
        if (U32(a_actor + kOccluded) & 4) g_occluded.fetch_add(1, std::memory_order_relaxed);
        if (a_minimal) {
            g_kept.fetch_add(1, std::memory_order_relaxed);
            a_minimal = false;
        }
    }
    g_setMinimal(a_actor, a_minimal);
}


// third patch: the foot-IK height hold
constexpr std::uintptr_t kPosWriteSite = 0x141954484 - kImageBase;
constexpr std::uintptr_t kPosWrite = 0x141b031f0 - kImageBase;
constexpr std::uintptr_t kAnimManagerVtbl = 0x144d4e678 - kImageBase;
using PosWrite_t = void(std::uint8_t* a_actor, const float* a_xyz);
PosWrite_t* g_posWrite = nullptr;
std::atomic<std::uint32_t> g_ikCleared{ 0 };

template <class T>
T Get(const std::uint8_t* a_at) {
    T v;
    std::memcpy(&v, a_at, sizeof(v));
    return v;
}

// the actor's active graph when it is an AnimationManager (FUN_141b04850's walk), else null
std::uint8_t* FootIk(std::uint8_t* a_actor) {
    const auto* p1 = Get<std::uint8_t*>(a_actor + 0x228);
    const auto* p2 = p1 ? Get<std::uint8_t*>(p1 + 0x8) : nullptr;
    auto* mgr = p2 ? Get<std::uint8_t*>(p2 + 0x250) : nullptr;
    if (!mgr) return nullptr;
    const auto count = U32(mgr + 0x30), idx = U32(mgr + 0x78);
    if (idx >= count || count > 64) return nullptr;
    auto* arr = static_cast<std::int32_t>(U32(mgr + 0x38)) < 0 ? mgr + 0x40 : Get<std::uint8_t*>(mgr + 0x40);
    auto* g = arr ? Get<std::uint8_t*>(arr + 8 * idx) : nullptr;
    if (!g || Get<std::uintptr_t>(g) != REL::Offset(kAnimManagerVtbl).address()) return nullptr;
    return Get<std::uint8_t*>(g + 0x2b8);
}

void PosWrite(std::uint8_t* a_actor, const float* a_xyz) {   // pointer arguments only
    std::uint8_t* fik = nullptr;
    std::uint8_t was = 0;
    if (a_actor && (((U32(a_actor + kFlyState) >> 14) & 7) != 0 || (U32(a_actor + kFlyerRace) & 0x80))) {
        fik = FootIk(a_actor);
        was = fik ? fik[0x15] : 0;
        if (was) {
            fik[0x15] = 0;
            g_ikCleared.fetch_add(1, std::memory_order_relaxed);
        }
    }
    g_posWrite(a_actor, a_xyz);
    if (was) fik[0x15] = was;
}

// fourth patch: the hover ring
float g_ring = 0;
std::atomic<std::uint32_t> g_ringUsed{ 0 };
using Points_t = void(std::uintptr_t, float*, float, float, float, float, std::uint32_t*);
std::array<Points_t*, 2> g_points{};
template <int I>
void Points(std::uintptr_t a_ws, float* a_c, float a_r, float a_min, float a_max, float a_ceil, std::uint32_t* a_out) {
    if (g_ring > 0 && a_min > -4.01f && a_min < -3.99f && a_max > 3.99f && a_max < 4.01f) {   // no combat item range
        a_min = g_ring - 1.0f;
        a_max = g_ring + 1.0f;
        g_ringUsed.fetch_add(1, std::memory_order_relaxed);
    }
    g_points[I](a_ws, a_c, a_r, a_min, a_max, a_ceil, a_out);
}

void LoadRing() {
    std::error_code ec;
    for (const auto& e : std::filesystem::directory_iterator(std::filesystem::path{ "Data/SFSE/Plugins/S2SFlight" }, ec)) {
        if (e.path().extension() != ".txt") continue;
        std::ifstream f(e.path());
        std::string line;
        while (std::getline(f, line)) {
            std::istringstream w(line);
            std::string k;
            float v = 0;
            if (w >> k && k == "hover_ring" && w >> v && v > 0 && v < 200) {
                REX::INFO("{}: hover ring {:.1f} m", e.path().filename().string(), v);
                g_ring = (std::max)(g_ring, v);
            }
        }
    }
}


// a 5-byte call at a_site: wrapped whatever it calls now (another plugin may have wrapped it first)
template <class F>
F* WrapCall(std::uintptr_t a_site, std::uintptr_t a_target, F* a_fn, const char* a_what) {
    const auto site = REL::Offset(a_site).address();
    const auto* b = reinterpret_cast<const std::uint8_t*>(site);
    if (b[0] != 0xE8) {
        REX::ERROR("{}: {:X} is not a call; not patched", a_what, a_site + kImageBase);
        return nullptr;
    }
    const auto now = site + 5 + static_cast<std::intptr_t>(Get<std::int32_t>(b + 1));
    REL::Relocation<std::uintptr_t> at{ REL::Offset(a_site) };
    auto* orig = reinterpret_cast<F*>(at.write_call<5>(a_fn));
    REX::INFO("{}: call at {:X} wrapped{}", a_what, a_site + kImageBase,
              now == REL::Offset(a_target).address() ? "" : " (it was already wrapped by another plugin)");
    return orig;
}


// sixth patch: the landing arrival
constexpr std::uintptr_t kLandBuildSite = 0x140eb4c1e - kImageBase;
constexpr std::uintptr_t kLandBuild = 0x140eb0340 - kImageBase;
using LandBuild_t = std::uint8_t(std::uint8_t** a_req, std::uintptr_t a_arg);
LandBuild_t* g_landBuild = nullptr;
std::atomic<std::uint32_t> g_landGoals{ 0 }, g_landStill{ 0 };
std::atomic<float> g_landSpeed{ 0.0f };
std::uint8_t LandBuild(std::uint8_t** a_req, std::uintptr_t a_arg) {
    const auto r = g_landBuild(a_req, a_arg);
    if ((r & 1) && a_req && *a_req) {
        auto* req = *a_req;
        const float clip = Get<float>(req + 0x1d0);
        if (clip > 0.1f && clip < 100.0f) {
            std::memcpy(req + 0x98, &clip, sizeof(clip));
            g_landSpeed.store(clip, std::memory_order_relaxed);
            g_landGoals.fetch_add(1, std::memory_order_relaxed);
        } else {
            g_landStill.fetch_add(1, std::memory_order_relaxed);
        }
    }
    return r;
}


// fifth patch: the hover start
constexpr std::uintptr_t kRegLea = 0x1419505fa - kImageBase;       // lea rax, [FUN_14194fd30]
constexpr std::uintptr_t kHandler = 0x14194fd30 - kImageBase;
constexpr std::uintptr_t kHandlerCurSite = 0x14194fd57 - kImageBase;
constexpr std::uintptr_t kStartCurSite = 0x141946d60 - kImageBase;
constexpr std::uintptr_t kLandStartCurSite = 0x141946040 - kImageBase;   // FUN_141945f40's own current-request read
constexpr std::uintptr_t kLandTypeFn = 0x140ea63d0 - kImageBase;         // fills the "PathingRequestFlyLand" hash
constexpr std::uintptr_t kLandType = 0x1461eae04 - kImageBase;
constexpr std::uintptr_t kCurReq = 0x1412ab340 - kImageBase;
constexpr std::uintptr_t kHoverTypeFn = 0x140ea5730 - kImageBase;  // fills the "PathingRequestFlyHover" hash
constexpr std::uintptr_t kHoverType = 0x1461eae00 - kImageBase;
constexpr std::uintptr_t kHandlerMgr = 0x1461efeb0 - kImageBase;   // FUN_1419502b0 stores its manager here (a singleton)
using Handler_t = std::uint64_t(std::uintptr_t, std::uintptr_t, std::uintptr_t, std::uintptr_t);
using CurReq_t = std::uintptr_t(std::uintptr_t, std::uintptr_t*);
Handler_t* g_handler = nullptr;
CurReq_t* g_curHandler = nullptr;
CurReq_t* g_curStart = nullptr;
CurReq_t* g_curLandStart = nullptr;
thread_local std::uintptr_t t_force = 0;
thread_local bool t_forceLand = false;
std::atomic<std::uint32_t> g_hoverDone{ 0 }, g_hoverCleared{ 0 }, g_hoverSwapped{ 0 }, g_handlerCalls{ 0 };
std::atomic<std::uint32_t> g_landDone{ 0 }, g_landCleared{ 0 }, g_landSwapped{ 0 };

void Release(std::uintptr_t a_obj) {   // the game's own pattern: int at +0x10, deleted by vfunc 0 (obj, 1) at zero
    if (_InterlockedDecrement(reinterpret_cast<volatile long*>(a_obj + 0x10)) == 0)
        (*reinterpret_cast<void (**)(std::uintptr_t, int)>(Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(a_obj))))(a_obj, 1);
}
bool IsType(std::uintptr_t a_req, std::uintptr_t a_fill, std::uintptr_t a_global) {
    reinterpret_cast<void (*)()>(REL::Offset(a_fill).address())();
    const auto want = Get<std::uint32_t>(reinterpret_cast<const std::uint8_t*>(REL::Offset(a_global).address()));
    const auto vt = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(a_req));
    const auto type = (*reinterpret_cast<std::uint32_t (**)(std::uintptr_t)>(vt + 8))(a_req);
    return want != 0 && type == want;
}
bool IsFlyHover(std::uintptr_t a_req) { return IsType(a_req, kHoverTypeFn, kHoverType); }
bool IsFlyLand(std::uintptr_t a_req) { return IsType(a_req, kLandTypeFn, kLandType); }
std::uint64_t Handler(std::uintptr_t a_actor, std::uintptr_t a_event, std::uintptr_t c, std::uintptr_t d) {
    std::uintptr_t force = 0;
    if (a_actor && a_event) {
        const auto req = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(a_event + 0x10));
        const auto fly = (Get<std::uint32_t>(reinterpret_cast<const std::uint8_t*>(a_actor + kFlyState)) >> 14) & 7;
        if (req && fly == 2) {
            if (IsFlyHover(req)) force = req;
            else if (IsFlyLand(req)) { force = req; t_forceLand = true; }
        }
    }
    g_handlerCalls.fetch_add(1, std::memory_order_relaxed);
    t_force = force;
    const auto r = g_handler(a_actor, a_event, c, d);
    t_force = 0;
    if (force) (t_forceLand ? g_landDone : g_hoverDone).fetch_add(1, std::memory_order_relaxed);
    t_forceLand = false;
    return r;
}
std::uintptr_t CurHandler(std::uintptr_t a, std::uintptr_t* a_out) {
    const auto r = g_curHandler(a, a_out);
    if (t_force && a_out && *a_out && *a_out != t_force) {   // replaced by the hover node's next path: let it count
        Release(*a_out);
        *a_out = 0;
        (t_forceLand ? g_landCleared : g_hoverCleared).fetch_add(1, std::memory_order_relaxed);
    }
    return r;
}
template <bool Land>
std::uintptr_t CurStart(std::uintptr_t a, std::uintptr_t* a_out) {
    const auto r = (Land ? g_curLandStart : g_curStart)(a, a_out);
    if (t_forceLand != Land) return r;   // HoverStart swaps only a hover, the landing start only a landing
    if (t_force && a_out && *a_out != t_force) {   // HoverStart reads the hover point / heading / IDLE from it
        if (*a_out) Release(*a_out);
        _InterlockedIncrement(reinterpret_cast<volatile long*>(t_force + 0x10));
        *a_out = t_force;
        (Land ? g_landSwapped : g_hoverSwapped).fetch_add(1, std::memory_order_relaxed);
    }
    return r;
}

void InstallHoldAndRing() {
    g_posWrite = WrapCall<PosWrite_t>(kPosWriteSite, kPosWrite, PosWrite, "foot-IK height hold off for flyers");
    LoadRing();
    if (g_ring > 0) {
        g_points[0] = WrapCall<Points_t>(0x141d30d4b - kImageBase, 0x140bc2400 - kImageBase, Points<0>, "hover ring");
        g_points[1] = WrapCall<Points_t>(0x141d31fbe - kImageBase, 0x140bc2400 - kImageBase, Points<1>, "hover strafe ring");
        if (!g_points[0] || !g_points[1]) g_ring = 0;
    } else {
        REX::INFO("no hover ring in Data/SFSE/Plugins/S2SFlight: Starfield's own hover ring");
    }
}


void InstallHoverStart() {
    const auto lea = REL::Offset(kRegLea).address();
    const auto* b = reinterpret_cast<const std::uint8_t*>(lea);
    const auto target = lea + 7 + static_cast<std::intptr_t>(Get<std::int32_t>(b + 3));
    if (b[0] != 0x48 || b[1] != 0x8D || b[2] != 0x05 || target != REL::Offset(kHandler).address()) {
        REX::ERROR("hover start: the handler's registration at {:X} is not the 1.16.244 code; not patched", kRegLea + kImageBase);
        return;
    }
    auto* stub = static_cast<std::uint8_t*>(REL::GetTrampoline().allocate(14));
    const auto disp = reinterpret_cast<std::intptr_t>(stub) - static_cast<std::intptr_t>(lea + 7);
    if (disp < INT32_MIN || disp > INT32_MAX) {
        REX::ERROR("hover start: no jump room near the game code; not patched");
        return;
    }
    g_curHandler = WrapCall<CurReq_t>(kHandlerCurSite, kCurReq, CurHandler, "hover start: path-complete request check");
    g_curStart = WrapCall<CurReq_t>(kStartCurSite, kCurReq, CurStart<false>, "hover start: HoverStart's request");
    g_curLandStart = WrapCall<CurReq_t>(kLandStartCurSite, kCurReq, CurStart<true>, "landing start: its request");
    if (!g_curHandler || !g_curStart || !g_curLandStart) return;
    g_handler = reinterpret_cast<Handler_t*>(REL::Offset(kHandler).address());
    const std::uint8_t jmp[6]{ 0xFF, 0x25, 0, 0, 0, 0 };   // jmp [rip+0]; dq Handler
    const auto fn = reinterpret_cast<std::uintptr_t>(&Handler);
    std::memcpy(stub, jmp, 6);
    std::memcpy(stub + 6, &fn, 8);
    const auto d32 = static_cast<std::int32_t>(disp);
    REL::WriteSafe(lea + 3, &d32, sizeof(d32));
    const auto mgr = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(REL::Offset(kHandlerMgr).address()));
    REX::INFO("hover start: path-complete handler registered through S2SFlight (lea at {:X}); its manager {}",
              kRegLea + kImageBase, mgr ? "ALREADY BUILT: too late, the game keeps its own handler" : "not built yet (in time)");
}

// seventh patch (2026-12-19, agent trace checked by Claude): the flight AI's Ground Attack node
// (CombatBehaviorTreeNodeObject<CombatBehaviorGroundAttack>, vtable 0x144cec1e0) does Skyrim's whole ground visit:
// landing path -> fly state 0 -> a ground phase of random(fCombatGroundAttackTimeMin, ... CSFL ground attack time)
// seconds in which it walks to the target (FUN_141e43000) -> take-off (FUN_1419459e0). But its update FUN_141d33410
// ends the node as a success when it has no path request and the fly state is still 2, which is the case for the one
// tick between the landing path finishing (request released) and the path-complete handler starting the landing
// (run 65: the node ended 2 ms before the landing start, so no ground phase and no take-off ever ran). While a
// landing path has just finished and the actor still cruises, its update is skipped (at most 1 s), so the landing
// start comes first and the node's own ground phase follows.
constexpr std::uintptr_t kGroundAttackUpdateSlot = 0x144cec200 - kImageBase;   // slot 4 -> FUN_141d36de0
constexpr std::uintptr_t kGroundAttackUpdate = 0x141d36de0 - kImageBase;
using NodeUpd_t = void(std::uintptr_t, std::uintptr_t);
NodeUpd_t* g_gaUpdate = nullptr;
std::mutex g_gaLock;
std::unordered_map<std::uintptr_t, std::chrono::steady_clock::time_point> g_gaWait;   // actor -> landing path finished
std::atomic<std::uint32_t> g_gaHeld{ 0 }, g_gaArmed{ 0 }, g_gaNoActor{ 0 };
std::uint8_t* CombatActor() {   // as FUN_141d33410: TLS +0x1e0 -> +0x160 -> +0x60 = the CombatController, +0x1c0 its actor
    const auto tlsArray = __readgsqword(0x58);
    const auto tls = tlsArray ? Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(tlsArray)) : 0;
    if (!tls || !Get<std::uint8_t>(reinterpret_cast<const std::uint8_t*>(tls + 0xbc))) return nullptr;
    const auto a = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(tls + 0x1e0));
    const auto b = a ? Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(a + 0x160)) : 0;
    const auto ctrl = b ? Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(b + 0x60)) : 0;
    return ctrl ? Get<std::uint8_t*>(reinterpret_cast<const std::uint8_t*>(ctrl + 0x1c0)) : nullptr;
}
constexpr std::uintptr_t kActorVtbl = 0x144cb9248 - kImageBase;     // Actor (not the player's class)
constexpr std::uintptr_t kDrawSlot = 0x144cb9bf8 - kImageBase;      // Actor vtable +0x9b0
constexpr std::uintptr_t kDraw = 0x141913c50 - kImageBase;          // DrawWeapon(actor, draw)
constexpr std::ptrdiff_t kWeaponState = 0xfc;                       // & 7: 0 away, 1 want to draw, 2 drawing, 3 drawn
using Draw_t = std::uint8_t(std::uint8_t* a_actor, bool a_draw);
Draw_t* g_draw = nullptr;
std::atomic<std::uint32_t> g_redraws{ 0 }, g_redrawStarted{ 0 };
void Redraw(std::uint8_t* a_actor) {   // after the node's update: a landed flyer whose graph put its weapon away
    if (!g_draw || Get<std::uintptr_t>(a_actor) != REL::Offset(kActorVtbl).address()) return;
    if (!(Get<std::uint8_t>(a_actor + kFlyerRace) & 0x80) || ((U32(a_actor + kFlyState) >> 14) & 7) != 0) return;
    if ((Get<std::uint8_t>(a_actor + kWeaponState) & 7) != 0) return;
    g_redraws.fetch_add(1, std::memory_order_relaxed);
    g_draw(a_actor, true);
    if ((Get<std::uint8_t>(a_actor + kWeaponState) & 7) == 2) g_redrawStarted.fetch_add(1, std::memory_order_relaxed);
}
void GroundAttackUpdate(std::uintptr_t a, std::uintptr_t b) {
    const auto node = b ? Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(b)) +
                              Get<std::uint32_t>(reinterpret_cast<const std::uint8_t*>(b + 0x120)) : 0;
    auto* actor = CombatActor();
    if (!node || !actor) {
        g_gaNoActor.fetch_add(1, std::memory_order_relaxed);
        g_gaUpdate(a, b);
        return;
    }
    const auto fly = [&] { return (U32(actor + kFlyState) >> 14) & 7; };
    const auto req = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(node));
    const auto key = reinterpret_cast<std::uintptr_t>(actor);
    const auto now = std::chrono::steady_clock::now();
    if (!req && fly() == 2) {
        std::lock_guard l{ g_gaLock };
        const auto it = g_gaWait.find(key);
        if (it != g_gaWait.end()) {
            if (now - it->second < std::chrono::seconds(1)) {
                g_gaHeld.fetch_add(1, std::memory_order_relaxed);
                return;   // the landing start is due: do not end the node yet
            }
            g_gaWait.erase(it);   // no landing came: let the node end as before
        }
    }
    g_gaUpdate(a, b);
    Redraw(actor);
    const bool released = req && !Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(node));
    std::lock_guard l{ g_gaLock };
    if (released && fly() == 2) {
        g_gaWait[key] = now;
        g_gaArmed.fetch_add(1, std::memory_order_relaxed);
    } else if (fly() != 2) {
        g_gaWait.erase(key);
    }
}
void InstallGroundAttack() {
    const auto slot = REL::Offset(kGroundAttackUpdateSlot).address();
    const auto have = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(slot));
    if (have != REL::Offset(kGroundAttackUpdate).address()) {
        REX::ERROR("ground attack: update slot holds {:X}, not the 1.16.244 code; not patched", have);
        return;
    }
    g_gaUpdate = reinterpret_cast<NodeUpd_t*>(have);
    if (Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(REL::Offset(kDrawSlot).address())) ==
        REL::Offset(kDraw).address())
        g_draw = reinterpret_cast<Draw_t*>(REL::Offset(kDraw).address());
    else
        REX::ERROR("ground attack: Actor's DrawWeapon slot is not the 1.16.244 code; no redraw after landing");
    REL::Relocation<std::uintptr_t> vt{ REL::Offset(kGroundAttackUpdateSlot) };
    vt.write_vfunc(0, GroundAttackUpdate);
    REX::INFO("ground attack: the node waits for the landing start after its landing path finishes (slot {:X}); "
              "a landed flyer whose weapon is away draws it {}", kGroundAttackUpdateSlot + kImageBase,
              g_draw ? "(DrawWeapon found)" : "(off)");
}

// the movement controller's agent set (2026-12-20, trace agent W; docs/spikes/dragon-expected-behaviour.md): when the
// controller re-picks its agents (FUN_142738c60, on a MotionDriven graph event), it takes the flight set (3, with "Path
// Follower Flight") only if the character state is exactly 4 (Flying), else the default set (2: the ground "Path
// Follower"). Our Flying step (above) lets the engine's own Floating request (6) commit, so a flyer is in 6 and the
// first re-pick after a take-off put it on the ground set for good: no flight follower, every later flight path
// unserved, the dragon frozen in the air (runs 75, 77). Vanilla flyers never leave state 4, so they always got 3. So
// the default choice gives the flight set to an actor that is flying by the fly-state writer's own rule (FUN_141944c20:
// bits 0x1c000 neither 0 nor 0x14000), in the one branch where it would give the plain ground set.
constexpr std::uintptr_t kDefaultChoiceSlot = 0x144cc0de8 - kImageBase;  // MovementControllerNPC vtable +0x38
constexpr std::uintptr_t kDefaultChoice = 0x141ab7d80 - kImageBase;     // +0xc0 = 2 (DAT_1461efd90)
constexpr std::uintptr_t kFlightChoice = 0x141ab7e60 - kImageBase;      // +0xc0 = 3 (DAT_1461efd98)
constexpr std::ptrdiff_t kCtrlMode = 0x5c, kCtrlActor = 0xb8;
using Choice_t = std::uint8_t(std::uint8_t* a_ctrl);
Choice_t* g_defaultChoice = nullptr;
Choice_t* g_flightChoice = nullptr;
std::atomic<std::uint32_t> g_setFlight{ 0 }, g_setOther{ 0 };

std::uint8_t DefaultChoice(std::uint8_t* a_ctrl) {
    const auto* actor = a_ctrl ? Get<std::uint8_t*>(a_ctrl + kCtrlActor) : nullptr;
    const auto bits = actor ? U32(actor + kFlyState) & 0x1c000 : 0;
    if (actor && a_ctrl[kCtrlMode] == 2 && !a_ctrl[0xc5] && !a_ctrl[0xc6] && !a_ctrl[0xc7] && bits != 0 &&
        bits != 0x14000) {
        g_setFlight.fetch_add(1, std::memory_order_relaxed);
        return g_flightChoice(a_ctrl);
    }
    g_setOther.fetch_add(1, std::memory_order_relaxed);
    return g_defaultChoice(a_ctrl);
}
void InstallAgentSet() {
    const auto slot = REL::Offset(kDefaultChoiceSlot).address();
    const auto have = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(slot));
    if (have != REL::Offset(kDefaultChoice).address()) {
        REX::ERROR("agent set: default-choice slot holds {:X}, not the 1.16.244 code; not patched", have);
        return;
    }
    g_defaultChoice = reinterpret_cast<Choice_t*>(have);
    g_flightChoice = reinterpret_cast<Choice_t*>(REL::Offset(kFlightChoice).address());
    REL::Relocation<std::uintptr_t> vt{ REL::Offset(kDefaultChoiceSlot) };
    vt.write_vfunc(0, DefaultChoice);
    REX::INFO("agent set: a flying actor's movement controller keeps the flight set when it re-picks (slot {:X})",
              kDefaultChoiceSlot + kImageBase);
}

// not weightless when landed (2026-12-21; runs 97 and 100, agent W's traces; docs/spikes/dragon-expected-behaviour.md):
// the engine picks an actor's path start from its "weightless" check, actor vfunc 0x3c0 = FUN_141960ab0 (race flag
// Floats, bit 34, or zero gravity): true -> a flight-space (spatial graph) location, false -> a navmesh one, re-picked
// on every query. The dragon's race keeps Floats (without it touch-downs failed: a 50 m fall, run 98; thrown 1.7 km,
// run 99), so every ground path of the landed dragon started from an unresolved flight-space location and died before
// any search (run 100: 1569 of 1569, on the ground agent set). For an actor of a flying race (+0x4b0 bit 0x80) in fly
// state 0 the check answers false; everyone else gets the original. The slot is +0x3c0 in three actor vtables (each
// referenced by its class constructor); only those holding FUN_141960ab0 are patched. Logged each second.
constexpr std::uintptr_t kWeightless = 0x141960ab0 - kImageBase;
constexpr std::uintptr_t kWeightlessSlots[] = { 0x144c7f120 - kImageBase, 0x144cb9608 - kImageBase,
                                                0x144cbc808 - kImageBase };
using Weightless_t = bool(std::uint8_t* a_actor);
Weightless_t* g_weightless = nullptr;
std::atomic<std::uint32_t> g_groundedAsks{ 0 }, g_weightlessTrue{ 0 };

bool Weightless(std::uint8_t* a_actor) {
    if (a_actor && (U32(a_actor + kFlyerRace) & 0x80) && ((U32(a_actor + kFlyState) >> 14) & 7) == 0) {
        g_groundedAsks.fetch_add(1, std::memory_order_relaxed);
        return false;
    }
    const bool r = g_weightless(a_actor);
    if (r && a_actor && (U32(a_actor + kFlyerRace) & 0x80))
        g_weightlessTrue.fetch_add(1, std::memory_order_relaxed);
    return r;
}
void InstallWeightless() {
    g_weightless = reinterpret_cast<Weightless_t*>(REL::Offset(kWeightless).address());
    int n = 0;
    for (const auto slot : kWeightlessSlots) {
        const auto at = REL::Offset(slot).address();
        const auto have = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(at));
        if (have != REL::Offset(kWeightless).address()) {
            REX::ERROR("weightless: slot {:X} holds {:X}, not the 1.16.244 check; not patched", slot + kImageBase, have);
            continue;
        }
        REL::Relocation<std::uintptr_t> vt{ REL::Offset(slot) };
        vt.write_vfunc(0, Weightless);
        ++n;
    }
    REX::INFO("weightless: a landed flyer counts as not weightless (its paths start on the navmesh); {} of 3 slots", n);
}

// walking size of a landed flyer (2026-12-21; run 107; docs/spikes/dragon-expected-behaviour.md): the navmesh path
// search fits a circle of the actor's own radius (request +0x148, the dragon's 4.64 m, wings included) through the route
// it found, and gives up when it does not fit. Around Riverwood's test spot 9% of the walkable ground has that much room,
// so 140 of 141 walk paths failed; one walk of the dragon came from a 2 m path, but 2 m did not fit at the edges either.
// For a pathing request of a flying race (traversal +0x164 bit 0x04) in the combat navmesh builder the radius is capped
// at kWalkRadius before the search. Flight paths use the spatial-graph builder and keep the full radius. Cost: a landed
// dragon may brush past walls and trees. FUN_141e29710 (builder): +8 request, +0x48 status (4 ok, 5 fail, 3 paused),
// +0x4c stage. Logged each second.
constexpr float kWalkRadius = 1.0f;
constexpr std::uintptr_t kBuilderRun = 0x141e29710 - kImageBase, kBuilderRunSlot = 0x144c299d0 - kImageBase;
constexpr std::uintptr_t kReqRadius = 0x148, kReqTraversal = 0x164;
using BuilderRun_t = bool(std::uint8_t* a_builder);
BuilderRun_t* g_builderRun = nullptr;
std::atomic<std::uint32_t> g_walkOk{ 0 }, g_walkFail{ 0 }, g_walkFailStage{ 0 };
std::atomic<float> g_walkOwn{ 0.0f };

bool BuilderRun(std::uint8_t* a_builder) {
    auto* const req = a_builder ? Get<std::uint8_t*>(a_builder + 8) : nullptr;
    if (!req || !(U32(req + kReqTraversal) & 0x04)) return g_builderRun(a_builder);
    const float own = Get<float>(req + kReqRadius);
    if (own > kWalkRadius) {
        g_walkOwn.store(own, std::memory_order_relaxed);
        std::memcpy(req + kReqRadius, &kWalkRadius, sizeof(kWalkRadius));
    }
    const bool r = g_builderRun(a_builder);
    const auto status = U32(a_builder + 0x48);
    if (status == 4) {
        g_walkOk.fetch_add(1, std::memory_order_relaxed);
    } else if (status == 5) {
        g_walkFail.fetch_add(1, std::memory_order_relaxed);
        g_walkFailStage.store(U32(a_builder + 0x4c), std::memory_order_relaxed);
    }
    return r;
}
void InstallWalkRadius() {
    const auto have = Get<std::uintptr_t>(reinterpret_cast<const std::uint8_t*>(REL::Offset(kBuilderRunSlot).address()));
    if (have != REL::Offset(kBuilderRun).address()) {
        REX::ERROR("walk radius: slot {:X} holds {:X}, not the 1.16.244 path builder; not patched",
                   kBuilderRunSlot + kImageBase, have);
        return;
    }
    g_builderRun = reinterpret_cast<BuilderRun_t*>(have);
    REL::Relocation<std::uintptr_t> vt{ REL::Offset(kBuilderRunSlot) };
    vt.write_vfunc(0, BuilderRun);
    REX::INFO("walk radius: a flyer's ground paths are searched with at most {:.2f} m", kWalkRadius);
}

void LogKept() {
    for (;;) {
        std::this_thread::sleep_for(std::chrono::seconds(1));
        const auto kept = g_kept.exchange(0);
        const auto occ = g_occluded.exchange(0);
        if (kept || occ)
            REX::INFO("kept a flyer on full update: {} frames asked for minimal update ({} frames fully occluded)", kept, occ);
        const auto ik = g_ikCleared.exchange(0);
        const auto ring = g_ringUsed.exchange(0);
        const auto done = g_hoverDone.exchange(0), cleared = g_hoverCleared.exchange(0), swapped = g_hoverSwapped.exchange(0);
        const auto calls = g_handlerCalls.exchange(0);
        const auto ld = g_landDone.exchange(0), lc = g_landCleared.exchange(0), lw = g_landSwapped.exchange(0);
        if (ld)
            REX::INFO("flyers: {} landing paths finished ({} already replaced, {} landing starts given the finished path)",
                      ld, lc, lw);
        const auto gh = g_gaHeld.exchange(0), ga = g_gaArmed.exchange(0), gn = g_gaNoActor.exchange(0);
        if (gh || ga)
            REX::INFO("ground attack: {} landing paths finished while cruising, the node waited {} updates for the "
                      "landing start ({} updates without an actor)", ga, gh, gn);
        const auto rd = g_redraws.exchange(0), rs = g_redrawStarted.exchange(0);
        if (rd)
            REX::INFO("ground attack: {} draws asked for a landed flyer with its weapon away ({} started drawing)", rd, rs);
        const auto wg = g_groundedAsks.exchange(0), wt = g_weightlessTrue.exchange(0);
        if (wg)
            REX::INFO("weightless: {} checks answered no for a landed flyer ({} flyer checks in flight answered yes)", wg, wt);
        const auto wo = g_walkOk.exchange(0), wf = g_walkFail.exchange(0);
        if (wo || wf)
            REX::INFO("walk radius: {} ground paths of a flyer found, {} failed (last at stage {}); own radius {:.2f} m, "
                      "searched with {:.2f} m", wo, wf, g_walkFailStage.load(), g_walkOwn.load(), kWalkRadius);
        const auto sf = g_setFlight.exchange(0), so = g_setOther.exchange(0);
        if (sf)
            REX::INFO("agent set: {} re-picks gave a flying actor the flight set ({} other re-picks left as they were)",
                      sf, so);
        const auto lg = g_landGoals.exchange(0), ls = g_landStill.exchange(0);
        if (lg || ls)
            REX::INFO("landing paths: {} given the landing clip's speed as arrival speed (last {:.2f} m/s), {} left at 0 "
                      "(their clip does not travel)", lg, g_landSpeed.load(), ls);
        if (ik || ring || done)
            REX::INFO("flyers: foot-IK hold switched off for {} position writes, Skyrim hover ring used in {} searches, "
                      "{} hover paths finished ({} already replaced, {} hover starts given the finished path; "
                      "{} paths finished by any actor through S2SFlight)", ik, ring, done, cleared, swapped, calls);
    }
}

bool InstallMinimal() {
    const auto site = REL::Offset(kMinimalSite).address();
    if (!Matches(site, kMinimalSiteBytes) || !Matches(REL::Offset(kSetMinimal).address(), kSetMinimalBytes)) {
        REX::ERROR("minimal-update call site is not the 1.16.244 code: flyers may still be put on minimal update");
        return false;
    }
    REL::Relocation<std::uintptr_t> at{ REL::Offset(kMinimalSite + kMinimalCall) };
    g_setMinimal = reinterpret_cast<SetMinimal_t*>(at.write_call<5>(SetMinimal));
    std::thread(LogKept).detach();
    REX::INFO("flyers are never put on minimal update (call at {:X} wrapped)", at.address());
    return true;
}

using Commit_t = void(void* a_controller);
Commit_t* g_commit = nullptr;

std::uintptr_t Slot(std::uintptr_t a_vtbl, std::size_t a_idx) {
    std::uintptr_t v;
    std::memcpy(&v, reinterpret_cast<const void*>(REL::Offset(a_vtbl).address() + sizeof(void*) * a_idx), sizeof(v));
    return v;
}

void FlyingStep(void* /*a_state*/, std::uint8_t* a_controller) {
    std::uint32_t pending;
    std::memcpy(&pending, a_controller + kPending, sizeof(pending));
    if (pending != kNothingPending) g_commit(a_controller);
}

bool Install() {
    const auto empty = REL::Offset(kEmptyStep).address();
    const auto commit = REL::Offset(kCommit).address();
    const bool ok = Slot(kFlyingVtbl, kStepSlot) == empty && Matches(empty, kEmptyBytes) && Matches(commit, kCommitBytes) &&
                    Slot(kFloatingStepSlot, 0) == REL::Offset(kFloatingStep).address() &&
                    Matches(REL::Offset(kFloatRequest).address(), kFloatRequestBytes);
    if (!ok) {
        REX::ERROR("Starfield's code is not the 1.16.244 code this plugin was made for: S2SFlight inactive");
        return false;
    }
    g_commit = reinterpret_cast<Commit_t*>(commit);
    REL::Relocation<std::uintptr_t> vtbl{ REL::Offset(kFlyingVtbl) };
    vtbl.write_vfunc(kStepSlot, FlyingStep);
    REX::INFO("flying character state step installed (pending states now commit, as in every other state)");
    InstallMinimal();
    InstallHoldAndRing();
    g_landBuild = WrapCall<LandBuild_t>(kLandBuildSite, kLandBuild, LandBuild, "landing arrival speed");
    InstallGroundAttack();
    InstallAgentSet();
    InstallWeightless();
    InstallWalkRadius();
    return true;
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) Install();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse, { .trampoline = true, .trampolineSize = 256 });
    REX::INFO("S2SFlight v11 loading (fly-state step, full update for flyers, foot-IK hold off (landed flyers too), "
              "Skyrim hover ring, hover start on the finished path, landing arrival speed, landing start on the "
              "finished path, ground attack kept through the landing, flight agent set kept in flight, redraw after landing, landed flyers not weightless, 1 m walk radius for landed flyers)");
    InstallHoverStart();   // at load: the handler is registered once, when its manager is built (run 44)
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
