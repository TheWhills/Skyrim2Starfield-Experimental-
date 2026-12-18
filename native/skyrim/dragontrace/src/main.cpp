// S2SDragonTrace (Skyrim SE, SKSE): logs what Skyrim's own dragon does, as the yardstick for the converted dragon in
// Starfield (docs/spikes/dragon-expected-behaviour.md). Log: Documents\My Games\Skyrim Special Edition\SKSE\
// S2SDragonTrace.log.
//
// * Once a second, every actor in high process whose race has the Flies flag: position, distance from and height over
//   the player (metres = units / 70, as S2SProbe logs on the Starfield side), speed, fly state (0 none, 1 take-off,
//   2 cruising, 3 hovering, 4 landing, 5 perching, 6 action), combat state and target, health.
// * Every animation event the graph sends (BSAnimationGraphEvent: Flight*, attack hit frames, shout ...) and every
//   event sent to the graph (IAnimationGraphManagerHolder::NotifyAnimationGraph: the AI's idles and actions -
//   HoverStart, FlyStop*, attackStart*, shoutStart ...). A run of the same event is folded into one line with a count.
// * Automatic test (scripts/game/auto_test_skyrim.ps1): if S2SDragonTrace_auto.ini exists next to the log, its `go`
//   console command (e.g. `cow Tamriel 4 -2`) runs 3 s after the main menu opens, and `delay`
//   seconds after that loading screen closes the player's health goes to 100000 and the `spawn` NPC is placed
//   `distance` units in front of the player. Without the file it only logs.
#include <RE/Skyrim.h>
#include <SKSE/SKSE.h>
#include <spdlog/sinks/basic_file_sink.h>
#include <ShlObj.h>

#include <atomic>
#include <chrono>
#include <cmath>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>

namespace {
constexpr float kUnitsPerMetre = 70.0f;

std::shared_ptr<spdlog::logger> g_log;
std::chrono::steady_clock::time_point g_start = std::chrono::steady_clock::now();
std::atomic<double> g_spawnAt{ -1.0 };

double Now() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - g_start).count();
}

void Log(const std::string& a_line) {
    if (g_log) g_log->info("{}", a_line);
}

// Documents\My Games\Skyrim Special Edition\SKSE. Not SKSE::log::log_directory(): CommonLibSSE-NG 3.7.0 builds the
// folder name from an INI setting and on 1.6.1170 gets "My Games\Skyrim.INI" (run 2026-12-18 10:08: the log went
// there and the auto-test ini next to the right folder was never read).
std::optional<std::filesystem::path> LogDir() {
    wchar_t* docs = nullptr;
    if (FAILED(SHGetKnownFolderPath(FOLDERID_Documents, KF_FLAG_DEFAULT, nullptr, &docs)) || !docs) return std::nullopt;
    std::filesystem::path dir = std::filesystem::path(docs) / "My Games" / "Skyrim Special Edition" / "SKSE";
    CoTaskMemFree(docs);
    std::error_code ec;
    std::filesystem::create_directories(dir, ec);
    return dir;
}

void SetupLog() {
    auto dir = LogDir();
    if (!dir) return;
    auto sink = std::make_shared<spdlog::sinks::basic_file_sink_mt>((*dir / "S2SDragonTrace.log").string(), true);
    g_log = std::make_shared<spdlog::logger>("S2SDragonTrace", sink);
    g_log->set_pattern("[%H:%M:%S.%e] %v");
    g_log->flush_on(spdlog::level::info);
}

std::string SinceSpawn() {
    const double s = g_spawnAt.load();
    return s < 0 ? std::string("t -") : fmt::format("t {:.1f}", Now() - s);
}

// --- automatic test ---------------------------------------------------------------------------------------------
struct Auto {
    bool on = false;
    std::string go = "cow Tamriel 4 -2";   // the Whiterun plain, Skyrim cell (4, -2): the Starfield test spot (S2SDragonTest)
    std::string spawn = "0001CA03";   // EncDragon01Fire (Skyrim.esm): csDragon, lands
    int delay = 5;
    int distance = 1750;               // units (25 m)
    float clear = 0;                   // metres: other actors this close are disabled for the test (0 = off)
    bool fight = false;                // start the dragon's combat with the player after the spawn
    float aggression = -1;             // >= 0: set the spawned dragon's Aggression actor value (2 = very aggressive)
} g_auto;
std::atomic<bool> g_went{ false };
std::atomic<bool> g_spawned{ false };

void ReadAuto() {
    auto dir = LogDir();
    if (!dir) return;
    std::ifstream in(*dir / "S2SDragonTrace_auto.ini");
    if (!in) return;
    g_auto.on = true;
    for (std::string line; std::getline(in, line);) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        const auto eq = line.find('=');
        if (eq == std::string::npos || line.starts_with(';')) continue;
        const auto k = line.substr(0, eq), v = line.substr(eq + 1);
        if (k == "go") g_auto.go = v;
        else if (k == "spawn") g_auto.spawn = v;
        else if (k == "delay") g_auto.delay = std::stoi(v);
        else if (k == "distance") g_auto.distance = std::stoi(v);
        else if (k == "clear") g_auto.clear = std::stof(v);
        else if (k == "fight") g_auto.fight = v == "1";
        else if (k == "aggression") g_auto.aggression = std::stof(v);
    }
    Log(fmt::format("auto test: go '{}', spawn {} at {} units, {} s after loading, clear other actors within {} m",
                    g_auto.go, g_auto.spawn, g_auto.distance, g_auto.delay, g_auto.clear));
}

// Console commands. Not RE::Script::CompileAndRun from CommonLibSSE-NG 3.7.0: it calls the game's compiler by
// Address Library ID 21890, which does not exist in 1.6.1170's library (checked: versionlib-1-6-1170-0.bin has 21891
// at 0x33d880 and 441582 at 0x33d6a0, no 21890), and crashed (run 2, 2026-12-18 10:14). From 1.6.1130 the function
// is ID 441582 (as ConsoleUtilSSE NG calls it). The game's own sStartingConsoleCommand was not taken either (runs 3
// and 4: set in memory, then in the profile's skyrimcustom.ini; the game sat at the main menu both times).
void RunConsole(const std::string& a_cmd, RE::TESObjectREFR* a_target = nullptr) {
    auto* factory = RE::IFormFactory::GetConcreteFormFactoryByType<RE::Script>();
    auto* script = factory ? factory->Create() : nullptr;
    if (!script) {
        Log("console: no script factory, cannot run '" + a_cmd + "'");
        return;
    }
    script->SetCommand(a_cmd);
    using Compile_t = void(RE::Script*, RE::ScriptCompiler*, RE::COMPILER_NAME, RE::TESObjectREFR*);
    const auto ver = REL::Module::get().version();
    const bool newer = ver.major() == 1 && ver.minor() == 6 && ver.patch() >= 1130;
    REL::Relocation<Compile_t> compile{ newer ? REL::ID(441582) : REL::ID(ver.minor() == 5 ? 21416 : 21890) };
    RE::ScriptCompiler compiler;
    compile(script, &compiler, RE::COMPILER_NAME::kSystemWindowCompiler, a_target);
    delete script;
    Log(a_target ? fmt::format("console: {:08X}.{}", a_target->GetFormID(), a_cmd) : "console: " + a_cmd);
}

void Later(int a_seconds, std::function<void()> a_fn) {
    std::thread([a_seconds, fn = std::move(a_fn)] {
        std::this_thread::sleep_for(std::chrono::seconds(a_seconds));
        if (auto* t = SKSE::GetTaskInterface()) t->AddTask(fn);
    }).detach();
}

// Keep the fight between the dragon and the player (run 6: two Whiterun guards joined and killed it in 93 s): every
// other actor within `clear` metres of the player is disabled - at the spawn and then once a second, so patrols that
// walk in later go too. Only in this test game; nothing is saved.
std::unordered_set<RE::FormID> g_cleared;
void ClearOthers() {
    if (g_auto.clear <= 0) return;
    auto* lists = RE::ProcessLists::GetSingleton();
    auto* player = RE::PlayerCharacter::GetSingleton();
    if (!lists || !player) return;
    const auto pp = player->GetPosition();
    for (auto* arr : { &lists->highActorHandles, &lists->middleHighActorHandles, &lists->middleLowActorHandles }) {
        for (auto& h : *arr) {
            auto a = h.get();
            if (!a || a.get() == player || a->IsDisabled()) continue;
            auto* race = a->GetRace();
            if (race && race->data.flags.any(RE::RACE_DATA::Flag::kFlies)) continue;   // the dragons under test
            if (a->GetPosition().GetDistance(pp) / kUnitsPerMetre > g_auto.clear) continue;
            a->Disable();
            if (g_cleared.insert(a->GetFormID()).second) {
                auto* base = a->GetActorBase();
                Log(fmt::format("auto test: disabled {:08X} {} (base {:08X}) {:.0f} m from the player | {}", a->GetFormID(),
                                a->GetName(), base ? base->GetFormID() : 0, a->GetPosition().GetDistance(pp) / kUnitsPerMetre,
                                SinceSpawn()));
            }
        }
    }
}

// tgm / placeatme without the console: raise the player's health and place the dragon `distance` units in front
void SpawnDragon() {
    auto* player = RE::PlayerCharacter::GetSingleton();
    std::uint32_t id = 0;
    try { id = static_cast<std::uint32_t>(std::stoul(g_auto.spawn, nullptr, 16)); } catch (...) {}
    auto* npc = RE::TESForm::LookupByID<RE::TESNPC>(id);
    if (!player || !npc) {
        Log(fmt::format("auto test: cannot spawn {} (player {}, base {})", g_auto.spawn, player != nullptr, npc != nullptr));
        return;
    }
    player->AsActorValueOwner()->SetBaseActorValue(RE::ActorValue::kHealth, 100000.0f);
    ClearOthers();
    const auto pp = player->GetPosition();
    const float yaw = player->GetAngleZ();
    auto ref = player->PlaceObjectAtMe(npc, false);
    if (!ref) {
        Log("auto test: PlaceObjectAtMe returned nothing");
        return;
    }
    ref->SetPosition(pp.x + std::sin(yaw) * g_auto.distance, pp.y + std::cos(yaw) * g_auto.distance, pp.z);
    g_spawnAt = Now();
    // Run 8: forced combat left the dragon with no target for 246 s. Very aggressive (2) makes it attack anything it
    // sees, the player included, and start the fight itself.
    if (g_auto.aggression >= 0) {
        if (auto* a = ref->As<RE::Actor>()) {
            a->AsActorValueOwner()->SetActorValue(RE::ActorValue::kAggression, g_auto.aggression);
            Log(fmt::format("auto test: dragon aggression set to {:.0f}", g_auto.aggression));
        }
    }
    // EncDragon01Fire's aggression is 1 (attacks enemies only) and in a game started from the main menu the player is
    // not one: alone with the player it stood still for 303 s (run 7); in run 6 the Whiterun guards started the fight.
    // So the fight is started the way the console's `startcombat player` does, 2 s after the spawn.
    if (g_auto.fight) {
        RE::ObjectRefHandle h = ref->GetHandle();
        Later(2, [h] { if (auto r = h.get()) RunConsole("startcombat player", r.get()); });
    }
    Log(fmt::format("auto test: player health 100000, spawned {:08X} (base {:08X}) {} units ahead; player at {:.1f} {:.1f} {:.1f} m",
                    ref->GetFormID(), id, g_auto.distance, pp.x / kUnitsPerMetre, pp.y / kUnitsPerMetre, pp.z / kUnitsPerMetre));
}

struct MenuSink final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* a_event,
                                          RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        if (!a_event) return RE::BSEventNotifyControl::kContinue;
        const std::string name = a_event->menuName.c_str();
        if (name == RE::MainMenu::MENU_NAME || name == RE::LoadingMenu::MENU_NAME)
            Log(fmt::format("menu: '{}' {}", name, a_event->opening ? "opened" : "closed"));
        if (!g_auto.on) return RE::BSEventNotifyControl::kContinue;
        if (name == RE::MainMenu::MENU_NAME && a_event->opening && !g_went.exchange(true))
            Later(3, [] { RunConsole(g_auto.go); });
        // the first loading screen that closes with the player in a cell is the `go` command's
        else if (name == RE::LoadingMenu::MENU_NAME && !a_event->opening && !g_spawned) {
            auto* player = RE::PlayerCharacter::GetSingleton();
            if (player && player->GetParentCell() && !g_spawned.exchange(true)) Later(g_auto.delay, SpawnDragon);
        }
        return RE::BSEventNotifyControl::kContinue;
    }
} g_menuSink;

// --- animation events --------------------------------------------------------------------------------------------
std::mutex g_eventLock;
std::string g_lastEvent;
std::uint32_t g_repeats = 0;

void LogEvent(const std::string& a_line) {
    std::lock_guard l{ g_eventLock };
    if (a_line == g_lastEvent) {
        ++g_repeats;
        return;
    }
    if (g_repeats) Log(fmt::format("  (previous event repeated {} more times)", g_repeats));
    Log(a_line);
    g_lastEvent = a_line;
    g_repeats = 0;
}

std::mutex g_trackLock;
std::unordered_set<const RE::IAnimationGraphManagerHolder*> g_holders;   // tracked flyers' graph holders
std::unordered_set<RE::FormID> g_tracked;

struct AnimSink final : RE::BSTEventSink<RE::BSAnimationGraphEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::BSAnimationGraphEvent* a_event,
                                          RE::BSTEventSource<RE::BSAnimationGraphEvent>*) override {
        if (a_event && a_event->holder)
            LogEvent(fmt::format("graph -> {:08X} {}{}{} | {}", a_event->holder->GetFormID(), a_event->tag.c_str(),
                                 a_event->payload.empty() ? "" : " ", a_event->payload.c_str(), SinceSpawn()));
        return RE::BSEventNotifyControl::kContinue;
    }
} g_animSink;

using Notify_t = bool(RE::IAnimationGraphManagerHolder*, const RE::BSFixedString&);
REL::Relocation<Notify_t> g_notify;

bool NotifyHook(RE::IAnimationGraphManagerHolder* a_this, const RE::BSFixedString& a_event) {
    const bool r = g_notify(a_this, a_event);
    bool ours = false;
    {
        std::lock_guard l{ g_trackLock };
        ours = g_holders.contains(a_this);
    }
    if (ours)
        LogEvent(fmt::format("to graph <- {} -> {} | {}", a_event.c_str(), r ? "accepted" : "refused", SinceSpawn()));
    return r;
}

void HookNotify() {
    REL::Relocation<std::uintptr_t> vtbl{ RE::VTABLE_Character[3] };   // IAnimationGraphManagerHolder in Character
    g_notify = vtbl.write_vfunc(0x1, NotifyHook);
    Log("events sent to flyers' graphs logged (Character IAnimationGraphManagerHolder::NotifyAnimationGraph)");
}

// --- once a second -----------------------------------------------------------------------------------------------
struct Last {
    RE::NiPoint3 pos;
    double at = 0;
};
std::unordered_map<RE::FormID, Last> g_last;

std::uint32_t g_ticks = 0;
void Tick() {
    auto* lists = RE::ProcessLists::GetSingleton();
    auto* player = RE::PlayerCharacter::GetSingleton();
    if (!lists || !player || !player->Is3DLoaded()) return;
    if (g_spawned) ClearOthers();
    const auto pp = player->GetPosition();
    if (++g_ticks % 10 == 0)   // so a log that stops early shows whether the game or the logger stopped (run 8)
        Log(fmt::format("heartbeat | {} | player {:.1f} {:.1f} {:.1f} m, health {:.0f}", SinceSpawn(), pp.x / kUnitsPerMetre,
                        pp.y / kUnitsPerMetre, pp.z / kUnitsPerMetre, player->AsActorValueOwner()->GetActorValue(RE::ActorValue::kHealth)));
    for (auto& handle : lists->highActorHandles) {
        auto actor = handle.get();
        if (!actor) continue;
        auto* race = actor->GetRace();
        if (!race || !race->data.flags.any(RE::RACE_DATA::Flag::kFlies)) continue;
        const auto id = actor->GetFormID();
        {
            std::lock_guard l{ g_trackLock };
            if (g_tracked.insert(id).second) {
                actor->AddAnimationGraphEventSink(&g_animSink);
                g_holders.insert(static_cast<RE::IAnimationGraphManagerHolder*>(actor.get()));
                auto* base = actor->GetActorBase();
                Log(fmt::format("tracking {:08X} {} (base {:08X}, race {})", id, actor->GetName(),
                                base ? base->GetFormID() : 0, race->GetFormEditorID()));
            }
        }
        const auto pos = actor->GetPosition();
        const double now = Now();
        float speed = 0;
        if (auto it = g_last.find(id); it != g_last.end() && now > it->second.at)
            speed = pos.GetDistance(it->second.pos) / kUnitsPerMetre / static_cast<float>(now - it->second.at);
        g_last[id] = { pos, now };
        const float dx = pos.x - pp.x, dy = pos.y - pp.y, dz = pos.z - pp.z;
        auto target = actor->GetActorRuntimeData().currentCombatTarget.get();
        const auto fly = static_cast<int>(actor->AsActorState()->actorState1.flyState);
        Log(fmt::format("{:08X} {} | pos {:.1f} {:.1f} {:.1f} | dist {:.1f} m flat {:.1f} m up {:.1f} m | speed {:.1f} m/s"
                        " | fly {} | combat {} target {:08X} | health {:.0f}",
                        id, SinceSpawn(), pos.x / kUnitsPerMetre, pos.y / kUnitsPerMetre, pos.z / kUnitsPerMetre,
                        std::sqrt(dx * dx + dy * dy + dz * dz) / kUnitsPerMetre, std::sqrt(dx * dx + dy * dy) / kUnitsPerMetre,
                        dz / kUnitsPerMetre, speed, fly, actor->IsInCombat() ? 1 : 0, target ? target->GetFormID() : 0,
                        actor->AsActorValueOwner()->GetActorValue(RE::ActorValue::kHealth)));
    }
}

void StartTicker() {
    std::thread([] {
        for (;;) {
            std::this_thread::sleep_for(std::chrono::seconds(1));
            if (auto* t = SKSE::GetTaskInterface()) t->AddTask(Tick);
        }
    }).detach();
}

void OnMessage(SKSE::MessagingInterface::Message* a_msg) {
    if (!a_msg) return;
    if (a_msg->type != SKSE::MessagingInterface::kDataLoaded) return;
    if (auto* ui = RE::UI::GetSingleton()) ui->AddEventSink<RE::MenuOpenCloseEvent>(&g_menuSink);
    HookNotify();
    StartTicker();
    Log("data loaded; logging flyers once a second");
}
}  // namespace

SKSEPluginLoad(const SKSE::LoadInterface* a_skse) {
    SKSE::Init(a_skse);
    SetupLog();
    Log(fmt::format("S2SDragonTrace loaded (game {})", a_skse->RuntimeVersion().string()));
    ReadAuto();
    SKSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
