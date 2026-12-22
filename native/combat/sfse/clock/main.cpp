// S2SClock: game-speed log for the headless test instance (2026-12-21, Claude; owner: "Yes" to measuring whether
// Starfield honours iFPSClamp, the speed-up tes4skyrim's quest runs use on Skyrim).
//
// A per-frame SFSE task (main thread) reads the GameHour and TimeScale globals (Starfield.esm GLOB 00000038 and
// 0000003A) into atomics; a background thread writes one line per second to S2SClock.log: frames per second, GameHour,
// and the game's speed against real time = (GameHour advance x 3600 / TimeScale) / real seconds. 1.0 = real speed.
#include <atomic>
#include <chrono>
#include <cmath>
#include <thread>

namespace {

constexpr RE::TESFormID kGameHour = 0x38;
constexpr RE::TESFormID kTimeScale = 0x3A;

std::atomic<std::uint32_t> g_frames{ 0 };
std::atomic<float> g_hour{ -1.0f }, g_scale{ 0.0f };
RE::TESGlobal* g_hourForm = nullptr;
RE::TESGlobal* g_scaleForm = nullptr;

std::int64_t NowUs() {
    return std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

void OnFrame() {
    g_frames.fetch_add(1, std::memory_order_relaxed);
    if (!g_hourForm) g_hourForm = RE::TESForm::LookupByID<RE::TESGlobal>(kGameHour);
    if (!g_scaleForm) g_scaleForm = RE::TESForm::LookupByID<RE::TESGlobal>(kTimeScale);
    if (g_hourForm) g_hour.store(g_hourForm->GetValue(), std::memory_order_relaxed);
    if (g_scaleForm) g_scale.store(g_scaleForm->GetValue(), std::memory_order_relaxed);
}

// Game seconds (at TimeScale) that passed for a GameHour step, with the midnight wrap.
double GameSeconds(float a_from, float a_to, float a_scale) {
    if (a_from < 0.0f || a_scale <= 0.0f) return 0.0;
    double d = static_cast<double>(a_to) - a_from;
    if (d < -12.0) d += 24.0;
    return d * 3600.0 / a_scale;
}

void Start() {
    if (auto* t = SFSE::GetTaskInterface()) {
        t->AddPermanentTask([] { OnFrame(); });
        REX::INFO("per-frame task added");
    }
    std::thread([] {
        auto t0 = NowUs();
        float h0 = g_hour.load();
        for (;;) {
            std::this_thread::sleep_for(std::chrono::seconds(1));
            const auto t1 = NowUs();
            const auto n = g_frames.exchange(0, std::memory_order_relaxed);
            const float h1 = g_hour.load(std::memory_order_relaxed);
            const float scale = g_scale.load(std::memory_order_relaxed);
            const double secs = (t1 - t0) / 1e6;
            const double speed = GameSeconds(h0, h1, scale) / secs;
            t0 = t1;
            h0 = h1;
            if (n) REX::INFO("fps {:.1f} | GameHour {:.5f} | TimeScale {:.1f} | speed {:.2f}x", n / secs, h1, scale, speed);
        }
    }).detach();
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) Start();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SClock v1 loading (game speed against real time, one line per second)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
