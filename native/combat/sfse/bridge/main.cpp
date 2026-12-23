// S2SBridge: a named pipe that runs console commands in the game and returns their console output (2026-12-21,
// Claude; owner: "Yes" to building the control pipe for the headless test instance). Replaces typed keystrokes and
// OCR (scripts/game) and Console Command Runner's fixed lists for scripted tests.
//
// Protocol (UTF-8 text, one request per line; every reply ends with a line "<<end>>"):
//   ping               -> "pong S2SBridge v3"
//   console <command>  -> the console lines the command printed, then "<<ok>>", or "<<timeout>>" when the main
//                         thread did not run it within kTimeout (a loading screen that never ends, a hang)
//   nodes <FormID hex> -> "<depth> <name> | <world x y z> | <world rotation, 9 numbers>" per named scene node of a
//                         loaded reference, then "<<ok>>" ("<<no 3D>>" first when it has none): where a gate or a
//                         lever really stands
//   stage <FormID hex> -> "<current stage> running|ended <flags, hex>" of a quest, then "<<ok>>" ("<<no such quest>>")
//   stage <FormID hex> <n> -> "1" or "0": whether the quest has been through that stage (the current stage is the
//                         highest one, so a lower one reached later never shows there)
//   answers            -> the answers the dialogue menu offers now, one "<index> <1|0 can be chosen> <text>" a line;
//                         "<<no dialogue>>" when the menu is closed, "<<no answers>>" while somebody speaks
//   answer <index>     -> picks that answer the way a click does, then "<<picked>>"
//   skip               -> goes on to the next line the way a click does while somebody speaks, then "<<skipped>>"
// Pipe name: the environment variable S2S_BRIDGE_PIPE (the test instance sets one per instance), else
// \\.\pipe\s2s_bridge.
//
// Running a command: Starfield's console executor is called the way Console Command Runner v1.11 calls it, read from
// its ConsoleCommandRunner.dll (CCRUtility::ConsoleExecute, 0x18001e390): executor(*REL::ID(938528), text) with the
// executor at REL::ID(113576). It runs on the main thread through an SFSE task.
// Dialogue: the menu's list (interface/dialoguemenu.swf, DialogueList_mc, a BSScrollingContainer) offers everything as
// public members: entryCount, GetDataForEntry(i) -> {sChoiceText, bCanBeChosen, uEntryID}, selectedIndex, and
// onEntryPress, which is what a click runs. It fires ITEM_PRESS first and only then touches its event argument, so a
// null argument ends in a script error after the answer is taken.
// Quest stage: the console's GetStage (1.16.244, 0x140C2E4F0) reads a 16-bit number at TESQuest+0x328; GetQuestRunning
// (0x140C2E200) wants bit 0 of the 32-bit flags at +0x114 set and bit 7 clear. CommonLibSF's QUEST_DATA at +0x108 is
// not where this version has it. Stage done: what GetStageDone calls, REL::ID(68530) (0x140D0DBD0).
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

constexpr std::size_t kQuestStage = 0x328, kQuestFlags = 0x114;

std::vector<std::string> Stage(const std::string& a_id) {
    char* end = nullptr;
    const auto id = std::strtoul(a_id.c_str(), &end, 16);
    auto* form = id && end && (!*end || *end == ' ') ? RE::TESForm::LookupByID(id) : nullptr;
    if (!form || form->GetFormType() != RE::FormType::kQUST) return { "<<no such quest>>" };
    if (*end) {
        static REL::Relocation<bool (*)(void*, std::uint16_t)> done{ REL::ID(68530) };
        return { done(form, static_cast<std::uint16_t>(std::strtoul(end, nullptr, 10))) ? "1" : "0" };
    }
    std::uint16_t stage = 0;
    std::memcpy(&stage, reinterpret_cast<const std::byte*>(form) + kQuestStage, sizeof(stage));
    std::uint32_t flags = 0;
    std::memcpy(&flags, reinterpret_cast<const std::byte*>(form) + kQuestFlags, sizeof(flags));
    return { std::format("{} {} {:x}", stage, (flags & 0x81) == 1 ? "running" : "ended", flags) };
}

using GfxValue = RE::Scaleform::GFx::Value;

bool True(const GfxValue& a_value) { return a_value.IsBoolean() && a_value.GetBoolean(); }

int Whole(const GfxValue& a_value) {
    if (a_value.IsInt()) return a_value.GetInt();
    if (a_value.IsUInt()) return static_cast<int>(a_value.GetUInt());
    if (a_value.IsNumber()) return static_cast<int>(a_value.GetNumber());
    return -1;
}

// The dialogue menu's list while it offers answers; else why not.
std::string DialogueList(GfxValue& a_list, int& a_count) {
    static const RE::BSFixedString name("DialogueMenu");
    auto* ui = RE::UI::GetSingleton();
    if (!ui || !ui->IsMenuOpen(name)) return "<<no dialogue>>";
    auto menu = ui->GetMenu(name);
    if (!menu || !menu->menuObj.IsObject()) return "<<no dialogue>>";
    GfxValue visible, count;
    if (!menu->menuObj.GetMember("DialogueList_mc", &a_list) || !a_list.IsObject()) return "<<no list in the menu>>";
    if (!a_list.GetMember("visible", &visible) || !True(visible)) return "<<no answers>>";
    if (!a_list.GetMember("entryCount", &count) || (a_count = Whole(count)) <= 0) return "<<no answers>>";
    return {};
}

bool Entry(GfxValue& a_list, int a_index, bool& a_can, std::string& a_text) {
    GfxValue entry, text, can;
    const GfxValue index(static_cast<std::int32_t>(a_index));
    if (!a_list.Invoke("GetDataForEntry", &entry, &index, 1) || !entry.IsObject()) return false;
    a_can = entry.GetMember("bCanBeChosen", &can) && True(can);
    a_text = entry.GetMember("sChoiceText", &text) && text.IsString() ? text.GetString() : "";
    for (auto& c : a_text)
        if (c == '\n' || c == '\r') c = ' ';
    return true;
}

std::vector<std::string> Answers() {
    GfxValue list;
    int count = 0;
    if (auto why = DialogueList(list, count); !why.empty()) return { why };
    std::vector<std::string> out;
    for (int i = 0; i < count; ++i) {
        bool can = false;
        std::string text;
        if (!Entry(list, i, can, text)) return { "<<unreadable answer>>" };
        out.push_back(std::format("{} {} {}", i, can ? 1 : 0, text));
    }
    return out;
}

std::vector<std::string> Answer(const std::string& a_index) {
    GfxValue list, now;
    int count = 0;
    if (auto why = DialogueList(list, count); !why.empty()) return { why };
    char* end = nullptr;
    const auto index = static_cast<int>(std::strtol(a_index.c_str(), &end, 10));
    bool can = false;
    std::string text;
    if (a_index.empty() || *end || index < 0 || index >= count || !Entry(list, index, can, text)) return { "<<no such answer>>" };
    if (!can) return { "<<cannot be chosen>>" };
    if (!list.SetMember("selectedIndex", GfxValue(static_cast<std::int32_t>(index))) ||
        !list.GetMember("selectedIndex", &now) || Whole(now) != index)
        return { "<<not selected>>" };
    const GfxValue none(nullptr);
    list.Invoke("onEntryPress", nullptr, &none, 1);
    return { "<<picked>>" };
}

// The menu's own handler of the Accept key (public ProcessUserEvent): while no list is shown it skips the line.
std::vector<std::string> Skip() {
    GfxValue list;
    int count = 0;
    const auto why = DialogueList(list, count);
    if (why.empty()) return { "<<answers wait>>" };
    if (why != "<<no answers>>") return { why };
    auto menu = RE::UI::GetSingleton()->GetMenu("DialogueMenu");
    const GfxValue args[2]{ GfxValue("Accept"), GfxValue(false) };
    if (!menu || !menu->menuObj.Invoke("ProcessUserEvent", nullptr, args, 2)) return { "<<not skipped>>" };
    return { "<<skipped>>" };
}

std::vector<std::string> Menu(const std::string& a_name) {
    auto ui = RE::UI::GetSingleton();
    return { ui && ui->IsMenuOpen(a_name.c_str()) ? "open" : "closed" };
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
        if (a_command.rfind('\x01', 0) == 0) {                      // not a console command: one of our own requests
            const auto request = a_command.substr(1);
            const auto space = request.find(' ');
            const auto verb = request.substr(0, space);
            const auto rest = space == std::string::npos ? std::string() : request.substr(space + 1);
            auto lines = verb == "nodes" ? Nodes(rest) : verb == "stage" ? Stage(rest) : verb == "answer" ? Answer(rest) :
                         verb == "skip"  ? Skip() : verb == "menu" ? Menu(rest) : Answers();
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
        out = "pong S2SBridge v3\n";
    } else if (a_request.rfind("console ", 0) == 0 || a_request.rfind("nodes ", 0) == 0 ||
               a_request.rfind("stage ", 0) == 0 || a_request == "answers" || a_request == "skip" || a_request.rfind("answer ", 0) == 0 ||
               a_request.rfind("menu ", 0) == 0) {
        const auto command = a_request[0] == 'c' ? a_request.substr(8) : "\x01" + a_request;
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
    REX::INFO("S2SBridge v3 loading (console commands over a named pipe)");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
