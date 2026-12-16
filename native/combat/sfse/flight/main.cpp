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
#include <array>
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

void LogKept() {
    for (;;) {
        std::this_thread::sleep_for(std::chrono::seconds(1));
        const auto kept = g_kept.exchange(0);
        const auto occ = g_occluded.exchange(0);
        if (kept || occ)
            REX::INFO("kept a flyer on full update: {} frames asked for minimal update ({} frames fully occluded)", kept, occ);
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
    return true;
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) Install();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse, { .trampoline = true, .trampolineSize = 64 });
    REX::INFO("S2SFlight loading");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
