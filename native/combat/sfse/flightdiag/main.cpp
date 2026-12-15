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
#include <atomic>
#include <chrono>
#include <cstring>
#include <mutex>
#include <thread>
#include <unordered_map>

namespace {

constexpr std::uintptr_t kImageBase = 0x140000000;
constexpr std::uintptr_t kFollowerVtbl = 0x144d986f0 - kImageBase;
constexpr std::uintptr_t kFollowerUpdate = 0x142771e80 - kImageBase;
constexpr std::size_t kUpdateSlot = 2;

constexpr std::ptrdiff_t kActorFlyBits = 0xf8;
constexpr std::ptrdiff_t kActorController = 0x240;

struct FollowerSeen {
    std::uint32_t calls = 0;
    std::uint32_t with_path = 0;
    std::int32_t state = 0;
    std::uintptr_t path = 0;
    float path_98 = 0.0f;
    float goal[3]{};
    std::uint32_t goal_space = 0;
};

std::mutex g_lock;
std::unordered_map<std::uintptr_t, FollowerSeen> g_followers;   // follower (secondary this) -> this second's calls
std::atomic<std::uint64_t> g_total_calls{ 0 };

using Update_t = void(std::uintptr_t a_this, std::uintptr_t a_out);
Update_t* g_update = nullptr;

template <class T>
T Read(std::uintptr_t a_addr) {
    T v{};
    std::memcpy(&v, reinterpret_cast<const void*>(a_addr), sizeof(T));
    return v;
}

void FollowerUpdate(std::uintptr_t a_this, std::uintptr_t a_out) {
    g_update(a_this, a_out);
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

void LogFlyers() {
    auto* pl = RE::ProcessLists::GetSingleton();
    if (!pl) return;
    int flyers = 0;
    for (auto& h : pl->highActorHandles) {
        auto actor = h.get();
        if (!actor) continue;
        const auto a = reinterpret_cast<std::uintptr_t>(actor.get());
        const auto fly = (Read<std::uint32_t>(a + kActorFlyBits) >> 14) & 7;
        if (fly == 0) continue;
        ++flyers;
        const auto ctrl = Read<std::uintptr_t>(a + kActorController);
        const auto pos = actor->GetPosition();
        const auto* base = actor->GetBaseObject().get();
        if (ctrl)
            REX::INFO("actor {:08X} (base {:08X}) fly {} pos {:.2f} {:.2f} {:.2f} controller {:X} +5c {} +c0 {} +c4 {}",
                      actor->GetFormID(), base ? base->GetFormID() : 0, fly, pos.x, pos.y, pos.z, ctrl,
                      Read<std::int32_t>(ctrl + 0x5c), Read<std::int32_t>(ctrl + 0xc0),
                      static_cast<int>(Read<std::uint8_t>(ctrl + 0xc4)));
        else
            REX::INFO("actor {:08X} fly {} pos {:.2f} {:.2f} {:.2f}: no movement controller", actor->GetFormID(), fly,
                      pos.x, pos.y, pos.z);
    }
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
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad && InstallHook()) StartLogger();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SFlightDiag loading (read-only flying-creature diagnostic)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
