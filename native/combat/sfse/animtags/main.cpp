// S2SAnimTags: our looping clips loop.
//
// A graph's animation node plays a clip by its tag, and every tag in Starfield's registry carries one byte (+8): 1 for
// the names of tables\anim_actions.xtbl, 0 for those of anim_states.xtbl (Starfield.exe 1.16.244: the table reader
// 0x142210006 passes 1 or 0 to 0x142213F50, GetOrCreateTag 0x1422171C0 stores it). Of the 19,303 shipped descriptors no
// play-once clip is in anim_states and all 9,760 are in anim_actions. The game reads both tables from its own archive only;
// new names come in through SAM (Starfield Animation Merger), which gives every name 1, those of a fragment's
// anim_states.xtbl too. In game such a loop played one round and held its last frame: the first troll on its own Skyrim
// graph stood still for minutes and ran without moving its legs (2026-12-21, docs/npc/creatures.md).
//
// This reads Meshes\AnimTextData\Fragments\S2S*\tables\anim_states.xtbl and, just before the first graph file is read,
// registers each name with 0 (or sets the 0 when SAM was first). Names of other mods are left alone.
#include <atomic>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <mutex>
#include <string>
#include <vector>

namespace {

constexpr std::uintptr_t kGetOrCreateTag = 0x22171C0;     // (registry, BSFixedString*, create, play once) -> tag
constexpr std::uintptr_t kRegistry = 0x61DD750;           // pointer to the registry
constexpr std::uintptr_t kGraphVtbl = 0x4D4DF60;          // BSAnimationGraphDBData
constexpr std::uintptr_t kGraphLoad = 0x2210750;          // its Load(path, stream), slot 2
constexpr std::size_t kLoadSlot = 2;
constexpr std::ptrdiff_t kPlayOnce = 0x08;                // u8 on a tag
constexpr std::uint8_t kGetOrCreateBytes[] = { 0x48, 0x89, 0x5C, 0x24, 0x10, 0x44, 0x88, 0x4C, 0x24, 0x20, 0x55, 0x56, 0x57 };

using GetOrCreateTag_t = std::uint8_t*(void*, const RE::BSFixedString*, bool, std::uint8_t);
using Load_t = std::uintptr_t(void*, const char*, void**);

Load_t* g_load = nullptr;
std::vector<std::string> g_names;
std::mutex g_lock;
std::atomic<bool> g_done{ false };

std::string ReadFile(const std::filesystem::path& a_path) {
    std::ifstream in(a_path, std::ios::binary);
    return { std::istreambuf_iterator<char>(in), {} };
}

// the <name> entries of a table
void ReadNames(const std::string& a_text) {
    constexpr std::string_view open = "<name>", close = "</name>";
    for (auto at = a_text.find(open); at != std::string::npos; at = a_text.find(open, at)) {
        at += open.size();
        const auto end = a_text.find(close, at);
        if (end == std::string::npos) return;
        if (end > at) g_names.push_back(a_text.substr(at, end - at));
        at = end;
    }
}

void FindNames() {
    std::error_code ec;
    for (const auto& dir : std::filesystem::directory_iterator("Data\\Meshes\\AnimTextData\\Fragments", ec)) {
        const auto name = dir.path().filename().wstring();
        if (_wcsnicmp(name.c_str(), L"S2S", 3) != 0) continue;
        const auto table = dir.path() / "tables" / "anim_states.xtbl";
        if (!std::filesystem::is_regular_file(table, ec)) continue;
        const auto before = g_names.size();
        ReadNames(ReadFile(table));
        REX::INFO("{}: {} looping clip names", table.string(), g_names.size() - before);
    }
}

void Register() {
    if (g_done.load(std::memory_order_acquire)) return;
    std::lock_guard l{ g_lock };
    if (g_done.load(std::memory_order_relaxed)) return;
    void* registry = *reinterpret_cast<void**>(REL::Offset(kRegistry).address());
    if (!registry) return;                                 // not built yet: at the next graph file
    const auto get = reinterpret_cast<GetOrCreateTag_t*>(REL::Offset(kGetOrCreateTag).address());
    std::size_t looping = 0, corrected = 0, failed = 0;
    for (const auto& n : g_names) {
        const RE::BSFixedString name(n.c_str());
        auto* tag = get(registry, &name, true, 0);
        if (!tag) {
            ++failed;
            continue;
        }
        if (tag[kPlayOnce]) {
            tag[kPlayOnce] = 0;
            ++corrected;
        }
        ++looping;
    }
    REX::INFO("{} clip names loop ({} were registered as play-once), {} failed", looping, corrected, failed);
    g_done.store(true, std::memory_order_release);
}

std::uintptr_t Load(void* a_this, const char* a_path, void** a_stream) {
    Register();
    return g_load(a_this, a_path, a_stream);
}

void OnMessage(SFSE::MessagingInterface::Message* a_msg) {
    // after every plugin has loaded: SAM hooks the same slot at load and gives up when it does not find the game's own
    // function there
    if (!a_msg || a_msg->type != SFSE::MessagingInterface::kPostLoad) return;
    FindNames();
    if (g_names.empty()) {
        REX::INFO("no looping clip names of ours: nothing to do");
        return;
    }
    const auto get = REL::Offset(kGetOrCreateTag).address();
    if (std::memcmp(reinterpret_cast<const void*>(get), kGetOrCreateBytes, sizeof(kGetOrCreateBytes)) != 0) {
        REX::ERROR("Starfield's code is not the 1.16.244 code this plugin was made for: S2SAnimTags inactive");
        return;
    }
    REL::Relocation<std::uintptr_t> vtbl{ REL::Offset(kGraphVtbl) };
    const auto was = reinterpret_cast<const std::uintptr_t*>(vtbl.address())[kLoadSlot];
    g_load = reinterpret_cast<Load_t*>(was);
    vtbl.write_vfunc(kLoadSlot, Load);
    REX::INFO("graph loading hooked ({})", was == REL::Offset(kGraphLoad).address() ? "first" : "after another plugin's hook");
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    REX::INFO("S2SAnimTags v1 loading");
    SFSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
