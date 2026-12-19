// S2SFrameRate: frame-rate log for tests (2026-12-19, Claude; owner: "Yes" to measuring the frame-rate drop).
//
// An SFSE permanent task runs once per frame on the main thread; it counts frames and the longest gap between two,
// and a background thread writes one line per second to S2SFrameRate.log: fps, average and longest frame in ms.
// Atomics only, a few instructions per frame. (v1 / v2 counted the player's animation update through the Actor and
// PlayerCharacter vtable slots 0x144cb9968 / 0x144cbcb68; neither is called for the player, so both logged nothing.)
#include <atomic>
#include <chrono>
#include <thread>

namespace {

std::atomic<std::uint32_t> g_frames{ 0 };
std::atomic<std::int64_t> g_last{ 0 }, g_maxGap{ 0 };

std::int64_t NowUs() {
    return std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

void OnFrame() {
    const auto now = NowUs();
    const auto last = g_last.exchange(now, std::memory_order_relaxed);
    if (last) {
        const auto gap = now - last;
        if (gap > g_maxGap.load(std::memory_order_relaxed)) g_maxGap.store(gap, std::memory_order_relaxed);
    }
    g_frames.fetch_add(1, std::memory_order_relaxed);
}

void Start() {
    if (auto* t = SFSE::GetTaskInterface()) {
        t->AddPermanentTask([] { OnFrame(); });
        REX::INFO("frame counter added as a permanent task");
    }
    std::thread([] {
        auto t0 = NowUs();
        for (;;) {
            std::this_thread::sleep_for(std::chrono::seconds(1));
            const auto t1 = NowUs();
            const auto n = g_frames.exchange(0, std::memory_order_relaxed);
            const auto gap = g_maxGap.exchange(0, std::memory_order_relaxed);
            const double secs = (t1 - t0) / 1e6;
            t0 = t1;
            if (n)
                REX::INFO("fps {:.1f} | frame {:.1f} ms average, {:.1f} ms longest", n / secs, secs * 1000.0 / n, gap / 1000.0);
        }
    }).detach();
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) Start();
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SFrameRate v3 loading (frame-rate log for tests: frames per second from a per-frame task)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
