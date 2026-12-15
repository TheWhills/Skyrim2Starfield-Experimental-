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
#include <array>
#include <cstring>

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

using Commit_t = void(void* a_controller);
Commit_t* g_commit = nullptr;

template <std::size_t N>
bool Matches(std::uintptr_t a_addr, const std::array<std::uint8_t, N>& a_bytes) {
    return std::memcmp(reinterpret_cast<const void*>(a_addr), a_bytes.data(), N) == 0;
}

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
    return true;
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) Install();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SFlight loading");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
