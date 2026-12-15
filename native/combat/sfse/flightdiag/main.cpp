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
#include <atomic>
#include <chrono>
#include <cstring>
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
              (loaded_flags & 0x200) ? 1 : 0, Read<std::uint32_t>(a + 0x20), (Read<std::uint32_t>(a + 0x37c) >> 21) & 1,
              Read<std::uint32_t>(a + 0x290), level, now.graph, graphs, active, now.world, owner == a ? 1 : 0,
              changed.empty() ? "" : " CHANGED:", changed);
    was = now;
}

void LogFlyers() {
    auto* pl = RE::ProcessLists::GetSingleton();
    if (!pl) return;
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
        LogLoad(actor->GetFormID(), a, cc);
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
