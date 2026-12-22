// S2SBridge: a named pipe that runs console commands in the game and returns their console output (2026-12-21,
// Claude; owner: "Yes" to building the control pipe for the headless test instance). Replaces typed keystrokes and
// OCR (scripts/game) and Console Command Runner's fixed lists for scripted tests.
//
// Protocol (UTF-8 text, one request per line; every reply ends with a line "<<end>>"):
//   ping               -> "pong S2SBridge v2"
//   console <command>  -> the console lines the command printed, then "<<ok>>", or "<<timeout>>" when the main
//                         thread did not run it within kTimeout (a loading screen that never ends, a hang)
//   nodes <FormID hex> -> "<depth> <name> | <world x y z> | <world rotation, 9 numbers>" per named scene node of a
//                         loaded reference, then "<<ok>>" ("<<no 3D>>" first when it has none): where a gate or a
//                         lever really stands
// Pipe name: the environment variable S2S_BRIDGE_PIPE (the test instance sets one per instance), else
// \\.\pipe\s2s_bridge.
//
// Running a command: Starfield's console executor is called the way Console Command Runner v1.11 calls it, read from
// its ConsoleCommandRunner.dll (CCRUtility::ConsoleExecute, 0x18001e390): executor(*REL::ID(938528), text) with the
// executor at REL::ID(113576). It runs on the main thread through an SFSE task.
// Capturing output: a sink on ConsoleLog's BSTEventSource<ConsoleLogAddEvent>. CommonLibSF leaves that event's layout
// undeclared, so the sink takes the first pointer-sized field of the event that points to readable, printable text
// (logged once with its offset, so the layout can be pinned down later).
#include <condition_variable>
#include <deque>
#include <string>
#include <vector>

#include <Windows.h>

namespace {

constexpr auto kTimeout = std::chrono::seconds(20);
constexpr std::size_t kMaxLine = 4096;

std::mutex g_captureLock;
bool g_capturing = false;
std::vector<std::string> g_captured;
std::atomic<bool> g_sinkReady{ false };
std::atomic<int> g_textOffset{ -1 };

// True when [p, p+n) is committed, readable memory.
bool Readable(const void* p, std::size_t n) {
    MEMORY_BASIC_INFORMATION mbi{};
    if (!p || !VirtualQuery(p, &mbi, sizeof(mbi)) || mbi.State != MEM_COMMIT) return false;
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
    const auto end = static_cast<const char*>(mbi.BaseAddress) + mbi.RegionSize;
    return static_cast<const char*>(p) + n <= end;
}

// The NUL-terminated printable text at p (tabs and newlines allowed), or nullopt.
std::optional<std::string> TextAt(const char* p) {
    if (!Readable(p, 1)) return std::nullopt;
    std::string s;
    for (std::size_t i = 0; i < kMaxLine; ++i) {
        if (!Readable(p + i, 1)) return std::nullopt;
        const unsigned char c = static_cast<unsigned char>(p[i]);
        if (c == 0) break;
        if (c < 0x20 && c != '\t' && c != '\n' && c != '\r') return std::nullopt;
        s.push_back(static_cast<char>(c));
    }
    return s;
}

std::optional<std::string> EventText(const void* a_event) {
    const auto* base = static_cast<const char*>(a_event);
    const int known = g_textOffset.load();
    if (known >= 0) {
        if (Readable(base + known, sizeof(void*))) {
            if (auto s = TextAt(*reinterpret_cast<const char* const*>(base + known))) return s;
        }
    }
    for (int off = 0; off < 0x40; off += 8) {
        if (!Readable(base + off, sizeof(void*))) break;
        if (auto s = TextAt(*reinterpret_cast<const char* const*>(base + off)); s && !s->empty()) {
            if (g_textOffset.exchange(off) != off) REX::INFO("console text found at event offset {:#x}", off);
            return s;
        }
    }
    return std::nullopt;
}

struct ConsoleSink : RE::BSTEventSink<RE::ConsoleLogAddEvent> {
    RE::BSEventNotifyControl ProcessEvent(const RE::ConsoleLogAddEvent& a_event,
                                          RE::BSTEventSource<RE::ConsoleLogAddEvent>*) override {
        std::lock_guard lock(g_captureLock);
        if (g_capturing) {
            if (auto s = EventText(&a_event)) {
                std::size_t start = 0;  // one event may carry several lines
                while (start <= s->size()) {
                    const auto nl = s->find('\n', start);
                    auto line = s->substr(start, nl == std::string::npos ? std::string::npos : nl - start);
                    if (!line.empty() && line.back() == '\r') line.pop_back();
                    if (!line.empty()) g_captured.push_back(std::move(line));
                    if (nl == std::string::npos) break;
                    start = nl + 1;
                }
            } else {
                g_captured.emplace_back("<<unreadable console event>>");
            }
        }
        return RE::BSEventNotifyControl::kContinue;
    }
};
ConsoleSink g_sink;

void RegisterSink() {
    if (g_sinkReady) return;
    if (auto* log = RE::ConsoleLog::GetSingleton()) {
        log->RegisterSink(&g_sink);
        g_sinkReady = true;
        REX::INFO("console sink registered");
    }
}

void Execute(const std::string& a_command) {
    static REL::Relocation<void**> manager{ REL::ID(938528) };
    static REL::Relocation<void (*)(void*, const char*)> executor{ REL::ID(113576) };
    executor(*manager.get(), a_command.c_str());
}

// A node's children on 1.16: {T* data, u16 size, u16 capacity} at +0x138 (native/combat/sfse/src/Game.cpp, layout 2).
// A child counts only when its parent (+0x38) is this node: a shape's bytes there are no child list.
void NodeLines(RE::NiAVObject* a_node, int a_depth, int& a_budget, std::vector<std::string>& a_out) {
    if (a_budget-- <= 0 || a_depth > 32 || !Readable(a_node, 0x148)) return;
    const auto& w = a_node->world;
    const char* name = a_node->name.c_str();
    auto line = std::format("{} {} | {:.4f} {:.4f} {:.4f} |", a_depth, name ? name : "", w.translate.x, w.translate.y,
                            w.translate.z);
    float rotation[12];
    std::memcpy(rotation, &w.rotate, sizeof(rotation));             // 3 rows of 4
    for (int i = 0; i < 12; ++i)
        if (i % 4 != 3) line += std::format(" {:.4f}", rotation[i]);
    a_out.push_back(std::move(line));
    const auto* at = reinterpret_cast<const std::byte*>(a_node) + 0x138;
    RE::NiAVObject** data = nullptr;
    std::uint16_t size = 0, capacity = 0;
    std::memcpy(&data, at, 8);
    std::memcpy(&size, at + 8, 2);
    std::memcpy(&capacity, at + 10, 2);
    const auto count = (std::min)(size, capacity);
    if (!count || count > 1024 || !Readable(data, count * sizeof(void*))) return;
    for (std::uint16_t i = 0; i < count; ++i) {
        auto* child = data[i];
        if (!child || !Readable(child, 0x148)) continue;
        if (reinterpret_cast<const void*>(child->parent) != reinterpret_cast<const void*>(a_node)) continue;
        NodeLines(child, a_depth + 1, a_budget, a_out);
    }
}

std::vector<std::string> Nodes(const std::string& a_id) {
    char* end = nullptr;
    const auto id = std::strtoul(a_id.c_str(), &end, 16);
    // LookupByID<TESObjectREFR> takes plain references only: the player (0x14) and other people are ACHR
    auto* form = id && end && !*end ? RE::TESForm::LookupByID(id) : nullptr;
    const auto type = form ? form->GetFormType() : RE::FormType::kNONE;
    auto* ref = type == RE::FormType::kREFR || type == RE::FormType::kACHR ? static_cast<RE::TESObjectREFR*>(form) : nullptr;
    if (!ref) return { "<<no such reference>>" };
    auto guard = ref->loadedData.LockRead();
    const RE::LOADED_REF_DATA* loaded = *guard;
    auto* root = loaded && Readable(loaded, 0x10) ? loaded->data3D.get() : nullptr;
    if (!root) return { "<<no 3D>>" };
    std::vector<std::string> out;
    int budget = 500;
    NodeLines(root, 0, budget, out);
    return out;
}

// Runs `a_command` on the main thread; the console lines it printed, or nullopt on timeout.
std::optional<std::vector<std::string>> RunConsole(const std::string& a_command) {
    struct State {
        std::mutex m;
        std::condition_variable cv;
        bool done = false;
        std::vector<std::string> lines;
    };
    auto state = std::make_shared<State>();
    SFSE::GetTaskInterface()->AddTask([state, a_command] {
        if (a_command.rfind("\x01nodes ", 0) == 0) {                 // not a console command: read the scene
            auto lines = Nodes(a_command.substr(7));
            std::lock_guard lock(state->m);
            state->lines = std::move(lines);
            state->done = true;
            state->cv.notify_all();
            return;
        }
        RegisterSink();
        {
            std::lock_guard lock(g_captureLock);
            g_captured.clear();
            g_capturing = true;
        }
        Execute(a_command);
        std::vector<std::string> lines;
        {
            std::lock_guard lock(g_captureLock);
            g_capturing = false;
            lines.swap(g_captured);
        }
        std::lock_guard lock(state->m);
        state->lines = std::move(lines);
        state->done = true;
        state->cv.notify_all();
    });
    std::unique_lock lock(state->m);
    if (!state->cv.wait_for(lock, kTimeout, [&] { return state->done; })) return std::nullopt;
    return state->lines;
}

std::string Reply(const std::string& a_request) {
    std::string out;
    if (a_request == "ping") {
        out = "pong S2SBridge v2\n";
    } else if (a_request.rfind("console ", 0) == 0 || a_request.rfind("nodes ", 0) == 0) {
        const auto command = a_request[0] == 'n' ? "\x01" + a_request : a_request.substr(8);
        REX::INFO(">> {}", a_request);
        if (auto lines = RunConsole(command)) {
            for (auto& l : *lines) out += l + "\n";
            out += "<<ok>>\n";
        } else {
            out += "<<timeout>>\n";
        }
    } else {
        out = "<<unknown request>>\n";
    }
    return out + "<<end>>\n";
}

std::wstring PipeName() {
    wchar_t buf[256]{};
    const auto n = GetEnvironmentVariableW(L"S2S_BRIDGE_PIPE", buf, 256);
    return (n > 0 && n < 256) ? std::wstring(buf, n) : std::wstring(LR"(\\.\pipe\s2s_bridge)");
}

void Serve() {
    const auto name = PipeName();
    REX::INFO("pipe {}", std::string(name.begin(), name.end()));
    for (;;) {
        HANDLE pipe = CreateNamedPipeW(name.c_str(), PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT,
                                       1, 1 << 16, 1 << 16, 0, nullptr);
        if (pipe == INVALID_HANDLE_VALUE) {
            REX::WARN("CreateNamedPipe failed: {}", GetLastError());
            std::this_thread::sleep_for(std::chrono::seconds(5));
            continue;
        }
        if (ConnectNamedPipe(pipe, nullptr) || GetLastError() == ERROR_PIPE_CONNECTED) {
            std::string pending;
            char buf[4096];
            DWORD got = 0;
            while (ReadFile(pipe, buf, sizeof(buf), &got, nullptr) && got) {
                pending.append(buf, got);
                std::size_t nl;
                while ((nl = pending.find('\n')) != std::string::npos) {
                    auto request = pending.substr(0, nl);
                    pending.erase(0, nl + 1);
                    if (!request.empty() && request.back() == '\r') request.pop_back();
                    if (request.empty()) continue;
                    const auto reply = Reply(request);
                    DWORD wrote = 0;
                    WriteFile(pipe, reply.data(), static_cast<DWORD>(reply.size()), &wrote, nullptr);
                }
            }
        }
        DisconnectNamedPipe(pipe);
        CloseHandle(pipe);
    }
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    if (a_msg && a_msg->type == SFSE::MessagingInterface::kPostDataLoad) {
        SFSE::GetTaskInterface()->AddTask([] { RegisterSink(); });
        std::thread(Serve).detach();
    }
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SBridge v2 loading (console commands over a named pipe)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
