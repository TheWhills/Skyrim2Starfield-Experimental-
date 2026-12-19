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
// as a backup, the byte is cleared around the write for an actor in a fly state (and put back after).
//
// Fourth patch: the hover ring. Starfield searches hover points at a ground distance in [min - 4, max + 4] m, from the
// chosen combat item's range (agent T); a flyer whose AI picks no item gets [-4, 4] and hovers on top of its target.
// Where the converter wrote a race's Skyrim hover distance (Data/SFSE/Plugins/S2SFlight/*.txt, "hover_ring <m>"), that
// zero-range search uses Skyrim's distance +- 1 m instead (Skyrim's dragon: 21.1 m in all 10 measured hovers).
//
// Fifth patch: the hover arrival (agent V; the store at 0x140eacb56 checked by Claude). The hover path builder
// FUN_140eac9a0 (called at 0x140eb4dfe, (request**, arg) -> bool) sets the request's goal speed (+0x98) to 0, so the
// flight follower eases in to walk x fFlightStopGoalEaseInScale (0.6 m/s for the dragon) over the last 5.7 m and then
// steers until its heading is within 1 degree of the hover heading: the dragon crawled and its paths were dropped
// before they completed (run 40: 0 of 6). With a goal speed the follower skips both; the request's own clip speed
// (+0x1d0, the hover clip's ground travel / its length) is used, or 5 m/s when the clip does not travel.
#include <array>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <atomic>
#include <chrono>
#include <cstring>
#include <thread>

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
    if (a_actor && ((U32(a_actor + kFlyState) >> 14) & 7) != 0) {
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


// fifth patch: the hover arrival
constexpr std::uintptr_t kHoverBuildSite = 0x140eb4dfe - kImageBase;
constexpr std::uintptr_t kHoverBuild = 0x140eac9a0 - kImageBase;
constexpr float kHoverGoalSpeed = 5.0f;   // m/s, when the hover clip does not travel
using HoverBuild_t = std::uint8_t(std::uint8_t** a_req, std::uintptr_t a_arg);
HoverBuild_t* g_hoverBuild = nullptr;
std::atomic<std::uint32_t> g_hoverGoals{ 0 };
std::uint8_t HoverBuild(std::uint8_t** a_req, std::uintptr_t a_arg) {
    const auto r = g_hoverBuild(a_req, a_arg);
    if ((r & 1) && g_ring > 0 && a_req && *a_req) {
        auto* req = *a_req;
        const float clip = Get<float>(req + 0x1d0);
        const float v = clip > 0.1f && clip < 100.0f ? clip : kHoverGoalSpeed;
        std::memcpy(req + 0x98, &v, sizeof(v));
        g_hoverGoals.fetch_add(1, std::memory_order_relaxed);
    }
    return r;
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

void InstallHoldAndRing() {
    g_posWrite = WrapCall<PosWrite_t>(kPosWriteSite, kPosWrite, PosWrite, "foot-IK height hold off for flyers");
    LoadRing();
    if (g_ring > 0) {
        g_points[0] = WrapCall<Points_t>(0x141d30d4b - kImageBase, 0x140bc2400 - kImageBase, Points<0>, "hover ring");
        g_points[1] = WrapCall<Points_t>(0x141d31fbe - kImageBase, 0x140bc2400 - kImageBase, Points<1>, "hover strafe ring");
        if (!g_points[0] || !g_points[1]) g_ring = 0;
        g_hoverBuild = WrapCall<HoverBuild_t>(kHoverBuildSite, kHoverBuild, HoverBuild, "hover arrival speed");
    } else {
        REX::INFO("no hover ring in Data/SFSE/Plugins/S2SFlight: Starfield's own hover ring");
    }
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
        const auto goals = g_hoverGoals.exchange(0);
        if (ik || ring || goals)
            REX::INFO("flyers: foot-IK hold switched off for {} position writes, Skyrim hover ring used in {} searches, "
                      "{} hover paths given an arrival speed", ik, ring, goals);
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
    return true;
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) Install();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse, { .trampoline = true, .trampolineSize = 256 });
    REX::INFO("S2SFlight loading");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
