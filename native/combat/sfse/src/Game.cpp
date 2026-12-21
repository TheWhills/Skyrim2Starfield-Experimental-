#include "Game.h"

#include <cmath>
#include <set>
#include "s2s/controller.h"
#include "s2s/hand_cast.h"
#include "s2s/left_copy.h"
#include "s2s/xform.h"

namespace s2s::sfse::game {
namespace {

// Calls a Papyrus method on the player (ObjectReference / Actor scripts). The VM queues the call; it runs within a
// frame or two, which is soon enough for MCO routing variables and stance keywords.
// UNVERIFIED: the native names exist in Starfield's Papyrus (ObjectReference.SetAnimationVariableBool / Int / Float,
// AddKeyword / RemoveKeyword, Actor.SetGhost: Fallout 4 has all of them). pc_checklist.ps1 step 1 lists which of these
// strings Starfield.exe contains; the plugin log shows "dispatch failed" when a call is refused.
// Receives a Papyrus call's return value (on the VM's thread).
class Callback final : public RE::BSScript::IStackCallbackFunctor {
public:
    explicit Callback(std::function<void(const RE::BSScript::Variable&)> fn) : fn_(std::move(fn)) {}
    void CallQueued() override {}
    void CallCanceled() override {}
    void StartMultiDispatch() override {}
    void EndMultiDispatch() override {}
    void operator()(RE::BSScript::Variable result) override { if (fn_) fn_(result); }
private:
    std::function<void(const RE::BSScript::Variable&)> fn_;
};

using Packer = std::function<void(RE::BSScrapArray<RE::BSScript::Variable>&)>;

bool DispatchOn(RE::TESObjectREFR* self, const char* script, const char* function, Packer pack,
                std::function<void(const RE::BSScript::Variable&)> on_result = {}) {
    auto* game = RE::GameVM::GetSingleton();
    auto* vm = game ? game->GetVM() : nullptr;
    if (!self || !vm) return false;
    const auto handle = self->IsActor()
                            ? vm->GetObjectHandlePolicy().GetHandleForObject(RE::BSScript::GetVMTypeID<RE::Actor>(),
                                                                             static_cast<RE::Actor*>(self))
                            : vm->GetObjectHandlePolicy().GetHandleForObject(RE::BSScript::GetVMTypeID<RE::TESObjectREFR>(),
                                                                             self);
    if (!handle) {
        REX::WARN("{}.{}: no script handle for {:08X}", script, function, self->GetFormID());
        return false;
    }
    auto args = [pack = std::move(pack)](RE::BSScrapArray<RE::BSScript::Variable>& out) {
        out.clear();
        pack(out);
        return true;
    };
    RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor> cb;
    if (on_result) cb = RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor>(new Callback(std::move(on_result)));
    if (!vm->DispatchMethodCall(handle, RE::BSFixedString(script), RE::BSFixedString(function), args, cb, 0)) {
        REX::WARN("{}.{}: dispatch failed", script, function);
        return false;
    }
    return true;
}

bool Dispatch(const char* script, const char* function, Packer pack,
              std::function<void(const RE::BSScript::Variable&)> on_result = {}) {
    return DispatchOn(Player(), script, function, std::move(pack), std::move(on_result));
}

template <class... Args>
bool CallOnPlayer(const char* script, const char* function, Args... args) {
    return Dispatch(script, function, [=](RE::BSScrapArray<RE::BSScript::Variable>& out) {
        out.resize(sizeof...(Args));
        std::size_t i = 0;
        ((RE::BSScript::PackVariable(out[static_cast<std::uint32_t>(i++)], args)), ...);
    });
}

}  // namespace

// Reads memory only after VirtualQuery says it is committed and readable: for layouts CommonLibSF may not match on the
// running game version. A system call per check: fine for rare paths (a key press), not per frame.
std::atomic<std::uint64_t> g_vq_us{0}, g_vq_calls{0}, g_readable_calls{0};

// Readable regions VirtualQuery found are kept for 10 s per thread (64 of them). Owner's run 2026-11-24 15:34: the left weapon
// follower took ~5 ms per frame and each Player3D ~19 ms with only a few checks each; VirtualQuery measures the whole
// region (the game's memory pools are large). Verified 15:41: 199 VirtualQuery calls took 381 ms (~2 ms each); with
// 16 regions for 2 s the follower fell to ~0.4 ms per frame, the twice-a-second root check still took ~12 ms.
bool Readable(const void* a_ptr, std::size_t a_len) {
    if (!a_ptr) return false;
    ++g_readable_calls;
    const auto a = reinterpret_cast<std::uintptr_t>(a_ptr);
    struct Region { std::uintptr_t start = 0, end = 0; double until = 0.0; };
    thread_local std::array<Region, 64> cache{};
    thread_local std::size_t next = 0;
    const double now = Now();
    for (const auto& r : cache)
        if (combat::in_range(r.start, r.end, a, a_len) && now < r.until) return true;
    const auto t0 = std::chrono::steady_clock::now();
    REX::W32::MEMORY_BASIC_INFORMATION mbi{};
    const auto got = REX::W32::VirtualQuery(a_ptr, &mbi, sizeof(mbi));
    g_vq_us += static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count());
    ++g_vq_calls;
    if (!got || mbi.state != REX::W32::MEM_COMMIT) return false;
    if (mbi.protect & (REX::W32::PAGE_NOACCESS | 0x100u)) return false;            // no access / guard page
    const auto ok = mbi.protect & (REX::W32::PAGE_READONLY | REX::W32::PAGE_READWRITE | REX::W32::PAGE_WRITECOPY |
                                   REX::W32::PAGE_EXECUTE_READ | REX::W32::PAGE_EXECUTE_READWRITE | 0x80u);
    const auto start = reinterpret_cast<std::uintptr_t>(mbi.baseAddress), end = start + mbi.regionSize;
    if (!ok || !combat::in_range(start, end, a, a_len)) return false;
    cache[next] = {start, end, now + 10.0};
    next = (next + 1) % cache.size();
    return true;
}

double Now() {
    using clock = std::chrono::steady_clock;
    static const auto start = clock::now();
    return std::chrono::duration<double>(clock::now() - start).count();
}

RE::PlayerCharacter* Player() { return RE::PlayerCharacter::GetSingleton(); }


namespace {
thread_local bool g_own_event = false;      // a graph event the plugin itself is sending (the clash filter lets it pass)
struct OwnEvent {
    OwnEvent() { g_own_event = true; }
    ~OwnEvent() { g_own_event = false; }
};
}  // namespace

bool SendingOwnEvent() { return g_own_event; }

bool SendEvent(std::string_view name) {
    auto* player = Player();
    if (!player) return false;
    // IAnimationGraphManagerHolder::NotifyAnimationGraphImpl (vtable slot 1, mapped in CommonLibSF). Returns false
    // when the graph has no transition for the event in its current state.
    OwnEvent own;
    return player->NotifyAnimationGraphImpl(RE::BSFixedString(std::string(name).c_str()));
}

bool GetVariable(std::string_view name, float& out) {
    auto* player = Player();
    return player && player->GetGraphVariableImplFloat(RE::BSFixedString(std::string(name).c_str()), out);
}

bool SetVariable(const combat::VariableSet& v) {
    const std::string name = v.name;
    switch (v.type) {
        case combat::VariableSet::Type::Bool:
            return CallOnPlayer("ObjectReference", "SetAnimationVariableBool", RE::BSFixedString(name.c_str()), v.value != 0.0);
        case combat::VariableSet::Type::Int:
            return CallOnPlayer("ObjectReference", "SetAnimationVariableInt", RE::BSFixedString(name.c_str()),
                         static_cast<std::int32_t>(v.value));
        case combat::VariableSet::Type::Float:
            return CallOnPlayer("ObjectReference", "SetAnimationVariableFloat", RE::BSFixedString(name.c_str()),
                         static_cast<float>(v.value));
    }
    return false;
}

bool SetKeyword(std::string_view editor_id, bool add) {
    auto* keyword = RE::TESForm::LookupByEditorID<RE::BGSKeyword>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!keyword) {
        REX::WARN("keyword {} not found by EditorID (is the plugin that adds it loaded?)", editor_id);
        return false;
    }
    return CallOnPlayer("ObjectReference", add ? "AddKeyword" : "RemoveKeyword", keyword);
}

int HasKeyword(std::string_view editor_id) {
    auto* player = Player();
    auto* keyword = RE::TESForm::LookupByEditorID<RE::BGSKeyword>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!player || !keyword) return -1;
    return player->HasKeyword(keyword) ? 1 : 0;
}

bool SetGhost(bool ghost) { return CallOnPlayer("Actor", "SetGhost", ghost); }

bool IsWeaponDrawn(std::function<void(bool)> result) {
    return Dispatch("Actor", "IsWeaponDrawn", [](RE::BSScrapArray<RE::BSScript::Variable>& out) { out.clear(); },
                    [result](const RE::BSScript::Variable& v) {
                        if (result) result(v.is<bool>() && RE::BSScript::get<bool>(v));
                    });
}

namespace {
RE::NiAVObject* Player3D() {
    auto* p = Player();
    if (!p || !Readable(&p->loadedData, 16)) return nullptr;
    auto g = p->loadedData.LockRead();
    const RE::LOADED_REF_DATA* d = *g;
    if (!d || !Readable(d, 0x10)) return nullptr;
    auto* o = d->data3D.get();
    return o && Readable(o, 0x120) ? o : nullptr;
}

// Where a node keeps its children on this game version. Owner's run 2026-10-26: CommonLibSF's NiNode::children read
// as empty on the player's root (the dump showed the root only). Found on a node that has children: the 8-byte
// aligned offset in [0x110, 0x200) holding a BSTArray in either layout ({u32 size, u32 cap, T* data} or {T* data, u32
// cap, u32 size}) whose elements are readable objects whose parent (NiAVObject +0x38) is that node.
// kind 0: {u32 size, u32 cap, T* data}; 1: {T* data, u32 cap, u32 size}; 2: {T* data, u16 size, u16 cap} (the
// owner's 1.16 dump 2026-10-26: HumanExportRoot +0x138 a pointer to its children, +0x140 0E 00 0E 00: 14 of 14)
struct ChildLayout { std::ptrdiff_t offset = -1; int kind = 0; };
ChildLayout g_children;
int g_layout_tries = 0;                 // the search costs VirtualQuery calls: at most a few tries per session

// One look at a node's memory for the log (owner's run 2026-10-26: no child list found at +0x110..0x200 with the
// parent at +0x38): its first 0x200 bytes as 8-byte words, and for each word that points at readable memory the
// first four words there. The layout can then be read off the log.
std::string NodeMemory(const void* node) {
    std::string out;
    for (std::ptrdiff_t off = 0; off < 0x200; off += 8) {
        const auto* at = reinterpret_cast<const std::byte*>(node) + off;
        if (!Readable(at, 8)) break;
        std::uint64_t v = 0;
        std::memcpy(&v, at, 8);
        out += std::format("\n  +{:03X} {:016X}", off, v);
        const void* p = reinterpret_cast<const void*>(v);
        if (v > 0x10000 && v < 0x7FFFFFFFFFFF && Readable(p, 32)) {
            std::uint64_t w[4];
            std::memcpy(w, p, 32);
            out += std::format(" -> {:016X} {:016X} {:016X} {:016X}", w[0], w[1], w[2], w[3]);
        }
    }
    return out;
}

bool ReadChildren(const void* node, const ChildLayout& l, RE::NiAVObject**& data, std::uint32_t& size) {
    const auto* b = reinterpret_cast<const std::byte*>(node) + l.offset;
    if (!Readable(b, 16)) return false;
    std::uint32_t cap = 0;
    if (l.kind == 2) {
        std::uint16_t n = 0, c = 0;
        std::memcpy(&data, b, 8);
        std::memcpy(&n, b + 8, 2);
        std::memcpy(&c, b + 10, 2);
        // which u16 is the count is not known: the owner's dumps read 14 / 14, then 14 / 13 (an item off): the
        // smaller one is the count (null entries are skipped by the walk anyway)
        size = std::min(n, c);
        cap = std::max(n, c);
    } else if (l.kind == 1) {
        std::memcpy(&data, b, 8);
        std::memcpy(&cap, b + 8, 4);
        std::memcpy(&size, b + 12, 4);
    } else {
        std::memcpy(&size, b, 4);
        std::memcpy(&cap, b + 4, 4);
        std::memcpy(&data, b + 8, 8);
    }
    if (size == 0) return true;
    return size <= cap && size <= 1024 && cap <= 4096 && Readable(data, size * sizeof(void*));
}

bool FindChildLayout(RE::NiAVObject* node) {
    for (std::ptrdiff_t off = 0x110; off < 0x200; off += 8) {
        for (int kind : {0, 1, 2}) {
            ChildLayout l{off, kind};
            RE::NiAVObject** data = nullptr;
            std::uint32_t size = 0;
            if (!ReadChildren(node, l, data, size) || size == 0) continue;
            int ok = 0;
            for (std::uint32_t i = 0; i < size && i < 8; ++i) {
                auto* c = data[i];
                if (!c || !Readable(c, 0x40)) continue;
                RE::NiNode* parent = nullptr;
                std::memcpy(&parent, reinterpret_cast<const std::byte*>(c) + 0x38, 8);
                if (reinterpret_cast<void*>(parent) == reinterpret_cast<void*>(node)) ++ok;
            }
            if (ok >= 1) {
                g_children = l;
                REX::INFO("3D: a node's children are at +{:X} (layout {}), {} on the player's root", off, kind, size);
                return true;
            }
        }
    }
    return false;
}

// depth-first over a node's children (layout found at run time), every pointer memory-checked
template <class F>
void Walk(RE::NiAVObject* o, int depth, int& budget, F&& f) {
    if (!o || budget <= 0 || depth > 64 || !Readable(o, 0x150)) return;
    --budget;
    f(o, depth);
    if (g_children.offset < 0) return;
    RE::NiAVObject** data = nullptr;
    std::uint32_t size = 0;
    if (!ReadChildren(o, g_children, data, size) || size == 0) return;
    for (std::uint32_t i = 0; i < size; ++i) {
        auto* c = data[i];
        if (!c || !Readable(c, 0x40)) continue;
        RE::NiNode* parent = nullptr;                   // a leaf's bytes at that offset are not a child list
        std::memcpy(&parent, reinterpret_cast<const std::byte*>(c) + 0x38, 8);
        if (reinterpret_cast<void*>(parent) != reinterpret_cast<void*>(o)) continue;
        Walk(c, depth + 1, budget, f);
    }
}

}  // namespace

std::string DumpPlayer3D(int max_nodes) {
    auto* root = Player3D();
    if (!root) return "no player 3D";
    if (g_children.offset < 0) {
        if (g_layout_tries >= 3) return " (no child list found on the player's root)";
        ++g_layout_tries;
        if (!FindChildLayout(root))
            return " (no child list found on the player's root; its memory:" + NodeMemory(root) + ")";
    }
    std::string out;
    int budget = max_nodes;
    Walk(root, 0, budget, [&](RE::NiAVObject* o, int depth) {
        const char* name = o->name.c_str();
        out += std::format("\n{}{} flags {:X}", std::string(static_cast<std::size_t>(depth), ' '), name ? name : "",
                           o->flags);
    });
    return out;
}

namespace {
std::string Floats(const std::byte* at, std::ptrdiff_t from, std::ptrdiff_t to) {
    std::string out;
    for (std::ptrdiff_t off = from; off < to; off += 16) {
        if (!Readable(at + off, 16)) continue;
        float f[4];
        std::memcpy(f, at + off, 16);
        out += std::format("\n    {:+05X}: {:12.4f} {:12.4f} {:12.4f} {:12.4f}", off, f[0], f[1], f[2], f[3]);
    }
    return out;
}
}  // namespace

std::string DumpBoneSearch() {
    auto* root = Player3D();
    if (!root || g_children.offset < 0) return " (no player 3D / child list)";
    RE::NiAVObject* rig = nullptr;
    RE::NiAVObject* weapon = nullptr;
    int budget = 64;
    Walk(root, 0, budget, [&](RE::NiAVObject* o, int depth) {
        if (depth != 1) return;
        const char* n = o->name.c_str();
        const std::string_view name(n ? n : "");
        if (name.find("rigRoot") != std::string_view::npos) rig = o;
        if (name == "Longsword") weapon = o;
    });
    std::string out;
    auto* player = Player();
    if (player)
        out += std::format("\n  player at {:.2f} {:.2f} {:.2f}", player->data.location.x, player->data.location.y,
                           player->data.location.z);
    if (weapon)
        out += "\n  weapon node 'Longsword' (local +40, world +80):" +
               Floats(reinterpret_cast<const std::byte*>(weapon), 0x40, 0xC0);
    if (!rig) return out + "\n  no rigRoot under the root";
    out += "\n  rigRoot memory:" + NodeMemory(rig);
    // the skeleton's bones are not child nodes (the walk lists none under rigRoot): look for where their names are
    // kept. Pooled strings: every "L_Wrist" BSFixedString holds the same pointer, so search for that value.
    const char* names[] = {"L_Wrist", "R_Wrist", "WEAPON", "COM", "Root"};
    std::uint64_t want[5];
    std::vector<RE::BSFixedString> keep;
    for (int i = 0; i < 5; ++i) {
        keep.emplace_back(names[i]);
        std::memcpy(&want[i], &keep.back(), 8);
    }
    out += std::format("\n  name values: L_Wrist {:X} R_Wrist {:X} WEAPON {:X}", want[0], want[1], want[2]);
    std::set<std::uintptr_t> seen;
    std::size_t scanned = 0;
    int hits = 0;
    const std::byte* first_lwrist = nullptr;
    std::function<void(const std::byte*, std::size_t, const std::string&, int)> scan =
        [&](const std::byte* base, std::size_t len, const std::string& path, int depth) {
            if (!seen.insert(reinterpret_cast<std::uintptr_t>(base)).second || scanned > (32u << 20)) return;
            REX::W32::MEMORY_BASIC_INFORMATION mbi{};
            if (!REX::W32::VirtualQuery(base, &mbi, sizeof(mbi)) || mbi.state != REX::W32::MEM_COMMIT) return;
            const auto end = reinterpret_cast<std::uintptr_t>(mbi.baseAddress) + mbi.regionSize;
            len = std::min<std::size_t>(len, end - reinterpret_cast<std::uintptr_t>(base));
            if (!Readable(base, len)) return;
            scanned += len;
            for (std::size_t off = 0; off + 8 <= len; off += 8) {
                std::uint64_t v;
                std::memcpy(&v, base + off, 8);
                for (int i = 0; i < 5; ++i)
                    if (v == want[i] && hits < 40) {
                        ++hits;
                        out += std::format("\n  '{}' at {}+{:X} ({:X})", names[i], path, off,
                                           reinterpret_cast<std::uintptr_t>(base + off));
                        if (i == 0 && !first_lwrist) first_lwrist = base + off;
                    }
                if (depth < 2 && v > 0x10000 && v < 0x7FFFFFFFFFFF && (v & 7) == 0)
                    scan(reinterpret_cast<const std::byte*>(v), depth == 0 ? 0x10000 : 0x4000,
                         path + std::format("+{:X}>", off), depth + 1);
            }
        };
    scan(reinterpret_cast<const std::byte*>(rig), 0x400, "rigRoot", 0);
    out += std::format("\n  searched {} KB, {} hit(s)", scanned >> 10, hits);
    if (first_lwrist) out += "\n  around the first 'L_Wrist' (floats):" + Floats(first_lwrist, -0x100, 0x100);
    return out;
}

namespace {
// NiAVObject transforms on 1.16 (owner's dump 2026-10-27: local at +0x40, world at +0x80; each 3 rows of 16 bytes,
// translation +0x30, scale +0x3C; the root's world translation was the player's position)
// (stored in the engine's row-vector layout: combat::load_engine / store_engine)
combat::Xform ReadXform(const void* node, std::ptrdiff_t at) {
    float f[16];
    std::memcpy(f, reinterpret_cast<const std::byte*>(node) + at, sizeof(f));
    return combat::load_engine(f);
}

void WriteXform(void* node, std::ptrdiff_t at, const combat::Xform& x) {
    float f[16];
    combat::store_engine(x, f);
    auto* b = reinterpret_cast<std::byte*>(node) + at;
    for (int i = 0; i < 3; ++i) std::memcpy(b + 0x10 * i, f + 4 * i, 12);   // the rows' 4th lane is left as it is
    std::memcpy(b + 0x30, f + 12, 16);
}

bool NameIs(const RE::NiAVObject* o, std::string_view want) {
    const char* n = o->name.c_str();
    const std::string_view name(n ? n : "");
    return name.size() == want.size() && std::equal(name.begin(), name.end(), want.begin(), [](char a, char b) {
               return std::tolower(static_cast<unsigned char>(a)) == std::tolower(static_cast<unsigned char>(b));
           });
}
}  // namespace

namespace {
struct Follow {
    RE::NiAVObject *root = nullptr, *node = nullptr, *bone = nullptr, *parent = nullptr;
    double root_at = -10.0, looked_at = -10.0;
    bool wrote = false;
    combat::Xform written;                 // the local written last frame
    // diagnostics (owner's run 2026-10-27: "follows" logged, yet the blade stayed by the right sword, and the
    // plugin's frame time went to ~23 ms): read-backs of last frame's write, and our time per call
    int frames = 0, local_kept = 0, world_ours = 0;
    double us_total = 0.0, us_max = 0.0;
    std::string last;                      // positions of the last frame, for the report
} g_follow;

float Dist(const std::array<float, 3>& a, const std::array<float, 3>& b) {
    const float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return std::sqrt(x * x + y * y + z * z);
}
}  // namespace

void InvalidateBoneFollow() {
    g_follow.node = g_follow.bone = g_follow.parent = nullptr;
    g_follow.root = nullptr;
    g_follow.wrote = false;
}

std::string BoneFollowReport() {
    auto& f = g_follow;
    if (!f.frames) return "no frames";
    std::string out = std::format("{} frames: our local still there next frame {}, our world still there {}; "
                                  "{:.0f} us per frame on average (max {:.0f}){}",
                                  f.frames, f.local_kept, f.world_ours, f.us_total / f.frames, f.us_max, f.last);
    f.frames = f.local_kept = f.world_ours = 0;
    f.us_total = f.us_max = 0.0;
    return out;
}

// ---- Left-hand copy test (s2s/left_copy.h; addresses and slots: docs/re/findings.md, Starfield 1.16.244) ----
namespace {
// Address Library IDs (v22 table, 1.16.244.0)
constexpr std::uint64_t kIdAttachChild = 147173;      // NiNode vtable slot 84 AttachChild(child, bool firstAvailable)
constexpr std::uint64_t kIdDetachChild = 147177;      // NiNode vtable slot 87 DetachChild(child)
constexpr std::uint64_t kIdCopyType = 884304;         // u32 default NiCloningProcess copy type
constexpr std::uint64_t kIdCloneMapFreeNode = 38088;  // (map, node): frees a clone-map subtree
constexpr std::uint64_t kIdFreeSized = 35771;         // (ptr, size): the engine's sized free
constexpr int kSlotCreateClone = 41, kSlotProcessClone = 47, kSlotAttachChild = 84, kSlotDetachChild = 87;

struct LeftCopyState {
    RE::NiAVObject* copy = nullptr;       // one reference of ours (IncRefCount at the clone)
    RE::NiAVObject* parent = nullptr;     // the node it hangs under
    combat::Xform original;               // the copy's local transform as cloned (the right weapon's)
} g_left_copy;

// The weapon node and the left node, found once per player 3D (owner's run 2026-11-23: the walk cost 550-590 ms per
// press, a memory check per node). Checked before use: same root, still readable, same name.
struct LeftCopyLookup {
    RE::NiAVObject* root = nullptr;
    RE::NiAVObject* weapon = nullptr;
    RE::NiAVObject* left = nullptr;
    std::string weapon_name, left_name;
} g_left_lookup;

bool StillNamed(RE::NiAVObject* o, std::string_view name) {
    if (!o || !Readable(o, 0x150)) return false;
    const char* n = o->name.c_str();
    return n && name == n;
}

std::uintptr_t VSlot(const void* obj, int slot) {
    std::uintptr_t vtbl = 0;
    std::memcpy(&vtbl, obj, 8);
    if (!Readable(reinterpret_cast<const void*>(vtbl + 8 * slot), 8)) return 0;
    return reinterpret_cast<const std::uintptr_t*>(vtbl)[slot];
}

RE::NiAVObject* ParentOf(const RE::NiAVObject* o) {
    RE::NiAVObject* p = nullptr;
    std::memcpy(&p, reinterpret_cast<const std::byte*>(o) + 0x38, 8);
    return p;
}

std::string Describe(const RE::NiAVObject* o) {
    const char* n = o->name.c_str();
    std::uintptr_t vtbl = 0;
    std::memcpy(&vtbl, o, 8);
    const auto base = REX::FModule::GetExecutingModule().GetBaseAddress();
    return std::format("'{}' (vtable +0x{:X}, flags 0x{:X}: hidden {} selective {} transforms {} controllers {})",
                       n ? n : "", vtbl - base, o->flags, o->flags & 1, (o->flags >> 1) & 1, (o->flags >> 2) & 1,
                       (o->flags >> 3) & 1);
}

// The engine's cleanup after a clone (findings.md section 2, "Cleanup").
void FreeCloningProcess(std::uint8_t* cp) {
    using L = combat::CloningProcessLayout;
    std::uint64_t count = 0;
    void* root = nullptr;
    void* spare = nullptr;
    std::memcpy(&count, cp + L::kMapCount, 8);
    std::memcpy(&root, cp + L::kMapRoot, 8);
    if (count != 0 && root) {
        reinterpret_cast<void (*)(void*, void*)>(REL::ID(kIdCloneMapFreeNode).address())(cp, root);
        std::memset(cp, 0, 0x18);
    }
    std::memcpy(&spare, cp + L::kMapSpare, 8);
    if (spare) reinterpret_cast<void (*)(void*, std::size_t)>(REL::ID(kIdFreeSized).address())(spare, L::kNodeSize);
}
}  // namespace

LeftCopyResult MakeLeftCopy(const LeftCopyOptions& opt) {
    const std::string_view right_node = opt.right_node, model_name = opt.model, skip_names = opt.skip;
    if (g_left_copy.copy) return {true, "a copy is already on"};
    auto* root = Player3D();
    if (!root) return {false, "no player 3D"};
    if (g_children.offset < 0) {
        if (g_layout_tries >= 3 || (++g_layout_tries, !FindChildLayout(root))) return {false, "no child list found"};
    }
    const double t0 = Now();
    const auto left_names = combat::split_names(opt.left_nodes);
    auto& lk = g_left_lookup;
    bool cached = lk.root == root && lk.weapon_name == right_node && StillNamed(lk.weapon, right_node) &&
                  StillNamed(lk.left, lk.left_name) &&
                  std::find(left_names.begin(), left_names.end(), std::string_view(lk.left_name)) != left_names.end();
    RE::NiAVObject* weapon_node = cached ? lk.weapon : nullptr;
    RE::NiAVObject* left = cached ? lk.left : nullptr;
    std::string tried;
    if (!cached) {
        // one walk for every name (owner's run 2026-11-23: a walk per name cost ~250 ms)
        std::vector<RE::NiAVObject*> left_hits(left_names.size(), nullptr);
        int budget = 4000;
        Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
            const char* n = o->name.c_str();
            if (!n || !*n) return;
            if (!weapon_node && right_node == n) weapon_node = o;
            for (std::size_t i = 0; i < left_names.size(); ++i)
                if (!left_hits[i] && left_names[i] == n) left_hits[i] = o;
        });
        for (std::size_t i = 0; i < left_names.size() && !left; ++i) {
            tried += std::format(" '{}'", left_names[i]);
            if ((left = left_hits[i])) lk.left_name = std::string(left_names[i]);
        }
        if (weapon_node && left) {
            lk.root = root;
            lk.weapon = weapon_node;
            lk.left = left;
            lk.weapon_name = std::string(right_node);
        }
    }
    if (!weapon_node) return {false, std::format("no node '{}' in the player's 3D (weapon drawn?)", right_node)};
    // the weapon node's subtree (names, depth), for the log: shows where the drawn model hangs
    std::string subtree;
    {
        int budget = 40;
        Walk(weapon_node, 0, budget, [&](RE::NiAVObject* o, int depth) {
            const char* n = o->name.c_str();
            subtree += std::format(" {}{}", std::string(static_cast<std::size_t>(depth), '>'), n ? n : "");
        });
    }
    // the drawn weapon's model: a child of the weapon node (pick_model: the override, else the first not skipped)
    RE::NiAVObject** data = nullptr;
    std::uint32_t size = 0;
    std::vector<RE::NiAVObject*> kids;
    std::vector<std::string_view> kid_names;
    if (ReadChildren(weapon_node, g_children, data, size)) {
        for (std::uint32_t i = 0; i < size; ++i) {
            auto* c = data[i];
            if (!c || !Readable(c, 0x150) || ParentOf(c) != weapon_node) continue;
            const char* n = c->name.c_str();
            kids.push_back(c);
            kid_names.emplace_back(n ? n : "");
        }
    }
    const int pick = combat::pick_model(kid_names, model_name, combat::split_names(skip_names));
    if (pick < 0)
        return {false, std::format("no model child under '{}' (model '{}', skipped '{}'); subtree:{}", right_node,
                                   model_name, skip_names, subtree)};
    auto* model = kids[static_cast<std::size_t>(pick)];
    if (!left) return {false, std::format("none of the left nodes found:{}", tried)};
    const double t_find = Now() - t0;
    // AttachChild / DetachChild must be NiNode's own (verified slots); a class that overrides them is not tried
    const auto attach = VSlot(left, kSlotAttachChild), detach = VSlot(left, kSlotDetachChild);
    const auto want_attach = REL::ID(kIdAttachChild).address(), want_detach = REL::ID(kIdDetachChild).address();
    if (attach != want_attach || detach != want_detach)
        return {false, std::format("left node {} slots 84 / 87 are not NiNode's (0x{:X} / 0x{:X}, expected 0x{:X} / "
                                   "0x{:X}): not attached",
                                   Describe(left), attach, detach, want_attach, want_detach)};
    const auto create = VSlot(model, kSlotCreateClone), process = VSlot(model, kSlotProcessClone);
    if (!create || !process) return {false, "model's vtable not readable"};

    // clone as the engine does: CreateClone, then ProcessClone, then free the cloning process
    std::uint32_t copy_type = 0;
    std::memcpy(&copy_type, reinterpret_cast<const void*>(REL::ID(kIdCopyType).address()), 4);
    alignas(16) auto cp = combat::cloning_process_bytes(copy_type);
    auto* copy = reinterpret_cast<RE::NiAVObject* (*)(void*, void*)>(create)(model, cp.data());
    if (copy) {
        copy->IncRefCount();                                  // ours, until DropLeftCopy
        reinterpret_cast<void (*)(void*, void*)>(process)(model, cp.data());
    }
    FreeCloningProcess(cp.data());
    if (!copy) return {false, std::format("CreateClone returned nothing for {}", Describe(model))};
    // rename the copy's nodes before it joins the player's 3D, so no lookup by name ("Weapon", "ProjectileNode") finds
    // it instead of the game's own
    int renamed = 0;
    {
        int budget = 400;
        Walk(copy, 0, budget, [&](RE::NiAVObject* o, int) {
            const char* n = o->name.c_str();
            if (!n || !*n) return;
            const auto name = combat::copy_node_name(n);
            if (name == n) return;
            o->name = RE::BSFixedString(name.c_str());
            ++renamed;
        });
    }

    std::uint32_t left_before = 0, left_after = 0;
    if (ReadChildren(left, g_children, data, size)) left_before = size;
    reinterpret_cast<void (*)(void*, void*, bool)>(attach)(left, copy, true);
    if (ReadChildren(left, g_children, data, size)) left_after = size;
    const bool hung = ParentOf(copy) == left;
    // under the grip node (L_Wrist) the copy is held at WeaponLeft's rest grip, as the worn blade; elsewhere it keeps
    // the right weapon's local transform
    const bool at_grip = !opt.grip_node.empty() && lk.left_name == opt.grip_node;
    const auto original = at_grip ? combat::left_grip() : ReadXform(copy, 0x40);
    WriteXform(copy, 0x40, combat::oriented(original, opt.turn, opt.degrees));
    g_left_copy = {copy, left, original};
    const auto base = REX::FModule::GetExecutingModule().GetBaseAddress();
    return {hung, std::format("weapon node '{}' subtree:{}; model {} cloned ({} at 0x{:X}, CreateClone +0x{:X}); copy "
                              "{} attached under {} (children {} -> {}, parent {}){}; {} node(s) renamed {}*; turn {}, rotation {} {} {}; local t ({:.2f} {:.2f} {:.2f}) "
                              "scale {:.2f}; lookup {:.1f} ms{}, copy {:.1f} ms",
                              right_node, subtree, Describe(model), copy == model ? "SAME OBJECT" : "new object",
                              reinterpret_cast<std::uintptr_t>(copy), create - base, Describe(copy), Describe(left),
                              left_before, left_after, hung ? "set" : "NOT SET", at_grip ? " at the left grip" : "",
                              renamed, combat::kCopyNamePrefix,
                              opt.turn, opt.degrees[0],
                              opt.degrees[1], opt.degrees[2], original.t[0], original.t[1], original.t[2], original.s,
                              t_find * 1000.0, cached ? " (cached)" : "",
                              (Now() - t0 - t_find) * 1000.0)};
}

LeftCopyResult DropLeftCopy() {
    auto* copy = g_left_copy.copy;
    auto* parent = g_left_copy.parent;
    if (!copy) return {true, "no copy on"};
    g_left_copy = {};
    std::string how;
    if (parent && Readable(parent, 0x150) && Readable(copy, 0x150) && ParentOf(copy) == parent) {
        const auto detach = VSlot(parent, kSlotDetachChild);
        if (detach == REL::ID(kIdDetachChild).address()) {
            reinterpret_cast<void (*)(void*, void*)>(detach)(parent, copy);
            how = ParentOf(copy) ? "detached, but its parent is still set" : "detached";
        } else {
            how = "NOT detached (left node's slot 87 changed)";
        }
    } else {
        how = "not under the left node any more (nothing detached)";
    }
    copy->DecRefCount();                                       // our reference: the copy goes when the last one does
    return {true, how};
}

std::string LeftCopyReport() {
    const auto& c = g_left_copy;
    if (!c.copy || !Readable(c.copy, 0x150) || !c.parent || !Readable(c.parent, 0x150)) return {};
    const auto local = ReadXform(c.copy, 0x40), world = ReadXform(c.copy, 0x80), pw = ReadXform(c.parent, 0x80);
    const auto expect = combat::compose(pw, local);
    auto dist = [](const std::array<float, 3>& a, const std::array<float, 3>& b) {
        return std::sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]) + (a[2] - b[2]) * (a[2] - b[2]));
    };
    float rot = 0;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) rot = std::max(rot, std::fabs(world.r[i][j] - expect.r[i][j]));
    const char* pn = c.parent->name.c_str();
    return std::format("world t ({:.3f} {:.3f} {:.3f}), parent '{}' world * our local gives ({:.3f} {:.3f} {:.3f}): {:.3f} "
                       "apart, rotation off by up to {:.3f}; {:.3f} from the parent's origin; our local t ({:.3f} {:.3f} "
                       "{:.3f}) scale {:.2f}",
                       world.t[0], world.t[1], world.t[2], pn ? pn : "", expect.t[0], expect.t[1], expect.t[2],
                       dist(world.t, expect.t), rot, dist(world.t, pw.t), local.t[0], local.t[1], local.t[2], local.s);
}

LeftCopyResult TurnLeftCopy(int turn, const float degrees[3]) {
    auto& c = g_left_copy;
    if (!c.copy || !Readable(c.copy, 0x150) || ParentOf(c.copy) != c.parent) return {false, "no copy on"};
    WriteXform(c.copy, 0x40, combat::oriented(c.original, turn, degrees));
    return {true, std::format("turn {} (iLeftCopyTurn = {}), rotation {} {} {}", turn, turn, degrees[0], degrees[1],
                              degrees[2])};
}

int FollowBone(std::string_view node_name, std::string_view bone_name) {
    const auto t0 = std::chrono::steady_clock::now();
    auto& f = g_follow;
    const double now = Now();
    auto done = [&](int r) {
        const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        f.us_total += us;
        f.us_max = std::max(f.us_max, us);
        ++f.frames;
        return r;
    };
    // the player's root and the two nodes are looked up twice a second, not every frame (Player3D takes the 3D's
    // lock and the checks query memory): the plugin also drops them on equips, menus and loads
    // (InvalidateBoneFollow), when the 3D may be rebuilt
    if (!f.node || now - f.root_at > 0.5) {
        f.root_at = now;
        auto* root = Player3D();
        if (!root) return done(-1);
        if (g_children.offset < 0) {
            if (g_layout_tries >= 3) return done(-2);
            ++g_layout_tries;
            if (!FindChildLayout(root)) return done(-2);
        }
        auto attached = [&](RE::NiAVObject* o) {
            for (int i = 0; i < 64 && o; ++i) {
                if (o == root) return true;
                if (!Readable(o, 0x40)) return false;
                o = reinterpret_cast<RE::NiAVObject*>(o->parent);
            }
            return false;
        };
        const bool ok = root == f.root && f.node && f.bone && attached(f.node) && attached(f.bone) &&
                        NameIs(f.node, node_name) && NameIs(f.bone, bone_name);
        if (!ok) {
            InvalidateBoneFollow();
            f.root = root;
            if (now - f.looked_at < 1.0) return done(0);
            f.looked_at = now;
            int budget = 4000;
            RE::NiAVObject *node = nullptr, *bone = nullptr;
            Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
                if (!node && NameIs(o, node_name)) node = o;
                if (!bone && NameIs(o, bone_name)) bone = o;
            });
            if (!node || !bone) return done(0);
            auto* parent = reinterpret_cast<RE::NiAVObject*>(node->parent);
            if (!parent || !Readable(parent, 0xC0)) return done(0);
            f.node = node, f.bone = bone, f.parent = parent;
        }
    }
    if (reinterpret_cast<RE::NiAVObject*>(f.node->parent) != f.parent) {   // moved elsewhere: look again
        InvalidateBoneFollow();
        return done(0);
    }
    // read-back: is last frame's write still there (the game neither reset it nor recomputed it)?
    const auto local_now = ReadXform(f.node, 0x40);
    const auto bone_world = ReadXform(f.bone, 0x80);
    const auto parent_world = ReadXform(f.parent, 0x80);
    if (f.wrote) {
        if (Dist(local_now.t, f.written.t) < 1e-4f) ++f.local_kept;
        if (Dist(ReadXform(f.node, 0x80).t, combat::compose(parent_world, f.written).t) < 1e-3f) ++f.world_ours;
    }
    f.written = combat::local_for(parent_world, bone_world);
    WriteXform(f.node, 0x40, f.written);
    WriteXform(f.node, 0x80, bone_world);
    f.wrote = true;
    f.last = std::format("; last frame: local before our write t ({:.3f} {:.3f} {:.3f}), ours ({:.3f} {:.3f} {:.3f}); "
                         "bone world ({:.2f} {:.2f} {:.2f}), parent (the weapon) world ({:.2f} {:.2f} {:.2f})",
                         local_now.t[0], local_now.t[1], local_now.t[2], f.written.t[0], f.written.t[1],
                         f.written.t[2], bone_world.t[0], bone_world.t[1], bone_world.t[2], parent_world.t[0],
                         parent_world.t[1], parent_world.t[2]);
    return done(1);
}

int WornHasKeyword(std::string_view editor_id, std::function<void(bool)> result) {
    auto* keyword = RE::TESForm::LookupByEditorID<RE::BGSKeyword>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!keyword) return -1;
    return Dispatch("Actor", "WornHasKeyword",
                    [keyword](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                        out.resize(1);
                        RE::BSScript::PackVariable(out[0], keyword);
                    },
                    [result](const RE::BSScript::Variable& v) {
                        if (result) result(v.is<bool>() && RE::BSScript::get<bool>(v));
                    })
               ? 1 : 0;
}

namespace {
std::atomic<std::uint32_t> g_weapon_id{0};   // FormID of the weapon UnequipWeapon took off (0: none)
// While the native left-hand equip test has a weapon in LeftHand, the right weapon's re-equips go through the RightHand
// slot: owner's run 2026-11-24, the dual stance's re-equip (no slot) of the then EitherHand cutlass pushed the axe out
// of LeftHand (GetEquippedWeapon(1) = none right after "stance re-equip: equip ... done").
std::atomic_bool g_right_hand_only{false};

// Native equip / unequip through ActorEquipManager (mapped on 1.16: Singleton, EquipObject, UnequipObject,
// BGSObjectInstance ctor), base form without instance data, as the console's equipitem / unequipitem do (owner,
// 2026-10-23: those console commands re-pick the stance; Papyrus UnequipItem returned but changed nothing).
bool EquipNative(std::uint32_t form_id, bool equip) {
    auto* player = Player();
    auto* mgr = RE::ActorEquipManager::GetSingleton();
    auto* form = form_id ? RE::TESForm::LookupByID(form_id) : nullptr;
    if (!player || !mgr || !form) return false;
    RE::BGSObjectInstance item(form, nullptr);
    auto* slot = g_right_hand_only.load() ? RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotRightHand) : nullptr;
    return equip ? mgr->EquipObject(player, item, slot, false, false, true, true, false)
                 : mgr->UnequipObject(player, item, slot, false, false, true, true, nullptr);
}
}  // namespace

bool EquipForm(std::uint32_t form_id, bool equip) { return EquipNative(form_id, equip); }

std::vector<std::uint32_t> ArmorsBesideKeyword(std::string_view editor_id) {
    std::vector<std::uint32_t> out;
    auto* keyword = RE::TESForm::LookupByEditorID<RE::BGSKeyword>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!keyword) return out;
    // the keyword's file: full (index in the top byte), medium (0xFD, 16-bit local IDs) or light (0xFE, 12-bit)
    const std::uint32_t id = keyword->GetFormID();
    const std::uint32_t top = id >> 24;
    const std::uint32_t base = top == 0xFE ? id & 0xFFFFF000u : top == 0xFD ? id & 0xFFFF0000u : id & 0xFF000000u;
    const std::uint32_t span = top == 0xFE ? 0x1000u : 0x10000u;    // S2SWeapons.esm numbers its records from 0x800
    for (std::uint32_t local = 0; local < span; ++local) {
        auto* f = RE::TESForm::LookupByID(base | local);
        if (f && f->GetFormType() == RE::FormType::kARMO) out.push_back(base | local);
    }
    return out;
}

bool WeaponHasKeyword(std::uint32_t form_id, std::string_view editor_id) {
    auto* keyword = RE::TESForm::LookupByEditorID<RE::BGSKeyword>(RE::BSFixedString(std::string(editor_id).c_str()));
    auto* weap = form_id ? RE::TESForm::LookupByID<RE::TESObjectWEAP>(form_id) : nullptr;
    return keyword && weap && static_cast<const RE::BGSKeywordForm*>(weap)->HasKeyword(keyword);
}

bool EquippedWeaponHasKeyword(std::string_view editor_id, std::function<void(bool)> result, int equip_index) {
    auto* keyword = RE::TESForm::LookupByEditorID<RE::BGSKeyword>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!keyword) return false;
    return Dispatch("Actor", "GetEquippedWeapon",
        [equip_index](RE::BSScrapArray<RE::BSScript::Variable>& out) {
            out.resize(1);
            RE::BSScript::PackVariable(out[0], static_cast<std::int32_t>(equip_index));
        },
        [keyword, result](const RE::BSScript::Variable& weapon) {
            auto obj = weapon.is<RE::BSScript::Object>() ? RE::BSScript::get<RE::BSScript::Object>(weapon) : nullptr;
            auto* game = RE::GameVM::GetSingleton();
            auto* vm = game ? game->GetVM() : nullptr;
            if (!obj || !vm) {
                if (result) result(false);
                return;
            }
            // Form.HasKeyword on the weapon's own script object (its base form: the keyword in the WEAP record)
            auto args = [keyword](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                out.resize(1);
                RE::BSScript::PackVariable(out[0], keyword);
                return true;
            };
            RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor> cb(new Callback(
                [result](const RE::BSScript::Variable& v) { if (result) result(v.is<bool>() && RE::BSScript::get<bool>(v)); }));
            if (!vm->DispatchMethodCall(obj->GetHandle(), RE::BSFixedString("Form"), RE::BSFixedString("HasKeyword"), args,
                                        cb, 0) && result)
                result(false);
        });
}

bool IsEquipped(std::uint32_t form_id, std::function<void(bool)> result) {
    auto* armo = RE::TESForm::LookupByID<RE::TESObjectARMO>(form_id);
    if (!armo) return false;
    return Dispatch("Actor", "IsEquipped",
                    [armo](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                        out.resize(1);
                        RE::BSScript::PackVariable(out[0], armo);
                    },
                    [result](const RE::BSScript::Variable& v) {
                        if (result) result(v.is<bool>() && RE::BSScript::get<bool>(v));
                    });
}

bool ItemCount(std::uint32_t form_id, std::function<void(int)> result) {
    auto* armo = RE::TESForm::LookupByID<RE::TESObjectARMO>(form_id);
    if (!armo) return false;
    return Dispatch("ObjectReference", "GetItemCount",
                    [armo](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                        out.resize(1);
                        RE::BSScript::PackVariable(out[0], armo);
                    },
                    [result](const RE::BSScript::Variable& v) {
                        if (result) result(v.is<std::int32_t>() ? RE::BSScript::get<std::int32_t>(v) : 0);
                    });
}

// Stance re-equip, in two steps the controller spaces out: Papyrus Actor.GetEquippedWeapon(0) finds the weapon (its
// VM handle carries the FormID in the low 32 bits), then the native unequip on the main thread; EquipWeapon equips
// that FormID again.
bool UnequipWeapon(std::function<void(const std::string&)> report) {
    return Dispatch("Actor", "GetEquippedWeapon",
        [](RE::BSScrapArray<RE::BSScript::Variable>& out) {
            out.resize(1);
            RE::BSScript::PackVariable(out[0], static_cast<std::int32_t>(0));
        },
        [report](const RE::BSScript::Variable& weapon) {
            auto obj = weapon.is<RE::BSScript::Object>() ? RE::BSScript::get<RE::BSScript::Object>(weapon) : nullptr;
            if (!obj) {
                if (report) report("no weapon equipped");
                return;
            }
            const auto id = static_cast<std::uint32_t>(obj->GetHandle() & 0xFFFFFFFFull);
            g_weapon_id = id;
            SFSE::GetTaskInterface()->AddTask([id, report]() {
                const bool ok = EquipNative(id, false);
                if (report) report(std::format("unequip {:08X}{}: {}", id, g_right_hand_only.load() ? " (RightHand)" : "",
                                               ok ? "done" : "refused"));
            });
        });
}

bool EquipWeapon(std::function<void(const std::string&)> report) {
    const auto id = g_weapon_id.exchange(0);
    if (!id) {
        if (report) report("nothing to equip (no weapon was unequipped)");
        return false;
    }
    const bool ok = EquipNative(id, true);         // already on the main thread (Plugin::Run's task)
    if (report) report(std::format("equip {:08X}{}: {}", id, g_right_hand_only.load() ? " (RightHand)" : "",
                                   ok ? "done" : "refused"));
    return ok;
}

// ---- Native left-hand equip test (s2s/left_copy.h kSlot*) ----
// Owner's run 2026-11-24: equipping into LeftHand works (the model hangs under WeaponLeft by itself,
// GetEquippedWeapon(1) = the weapon), but the right-hand weapon went away: a melee weapon's own slot is BothHands
// (RightHand + LeftHand), so anything in LeftHand bumps it. EitherHand mode switches the weapons to EitherHand and
// re-equips the right one into RightHand before the left one goes into LeftHand.
namespace {
struct LeftEquipState {
    std::uint32_t left = 0, right = 0;        // the weapons of the test (the same FormID for two of one sword)
    bool equipped = false;                    // the game said yes to the LeftHand equip
    std::vector<std::pair<RE::TESObjectWEAP*, RE::BGSEquipSlot*>> changed;   // slots switched to EitherHand
} g_left_equip;

std::string SlotName(const RE::BGSEquipSlot* s) {
    if (!s) return "none";
    const auto id = s->GetFormID();
    const char* n = id == combat::kSlotRightHand  ? "RightHand"
                    : id == combat::kSlotLeftHand ? "LeftHand"
                    : id == combat::kSlotEitherHand ? "EitherHand"
                    : id == combat::kSlotBothHands  ? "BothHands"
                                                    : "other";
    return std::format("{} {:08X}", n, id);
}

std::atomic_bool g_hand_recheck{true}, g_hand_drop{false};
std::atomic<std::uint64_t> g_player3d_us{0}, g_player3d_calls{0}, g_follow_us{0}, g_follow_calls{0};

// WeaponLeft and Weapon, found in one walk per player 3D (owner's run: two walks per report froze the game ~1 s)
struct HandNodes {
    RE::NiAVObject* root = nullptr;
    RE::NiAVObject* left = nullptr;     // WeaponLeft
    RE::NiAVObject* right = nullptr;    // Weapon (the bone)
    RE::NiAVObject* wrist = nullptr;    // L_Wrist
} g_hand_nodes;
// the same nodes in the player's 1st-person 3D (Weapon unused there); FindFirstPersonHandNodes
HandNodes g_fp_hand_nodes;
std::atomic_bool g_fp_recheck{true}, g_fp_drop{false};

std::string Subtree(RE::NiAVObject* node) {
    std::string out;
    int budget = 40;
    Walk(node, 0, budget, [&](RE::NiAVObject* o, int depth) {
        const char* n = o->name.c_str();
        out += std::format(" {}{}", std::string(static_cast<std::size_t>(depth), '>'), n ? n : "");
    });
    return out;
}

// WeaponLeft, Weapon and L_Wrist of the player's 3D, looked up once per 3D and checked before use. "" = ok.
std::string FindHandNodes() {
    auto& h = g_hand_nodes;
    if (g_hand_drop.exchange(false)) h = {};
    auto same = [](RE::NiAVObject* o, std::string_view n) { return !o || StillNamed(o, n); };
    static double s_walked_at = -1.0, s_root_at = -1.0;
    static int s_missing_logged = 0;
    const double now = Now();
    const bool missing = !h.left || !h.right || !h.wrist;
    // Player3D takes the read lock on the player's 3D, and the follower calls this every frame (owner's run 2026-11-24
    // 15:10: with the left weapon on the plugin took 2 ms, then 58 ms per frame). The found nodes are used without it;
    // the root is checked every 2 s, after a menu / equip / draw (RecheckHandNodes) and after a load (DropHandNodes).
    if (h.root && !g_hand_recheck.load() && now - s_root_at < 2.0 && !(missing && now - s_walked_at >= 2.0) &&
        same(h.left, "WeaponLeft") && same(h.right, "Weapon") && same(h.wrist, "L_Wrist"))
        return {};
    g_hand_recheck = false;
    s_root_at = now;
    const auto t0 = std::chrono::steady_clock::now();
    auto* root = Player3D();
    g_player3d_us += static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count());
    ++g_player3d_calls;
    if (!root) return "no player 3D";
    if (g_children.offset < 0) {
        if (g_layout_tries >= 3 || (++g_layout_tries, !FindChildLayout(root))) return "no child list found";
    }
    // the found nodes stand while the 3D is the same and each one still has its name. A node not found is searched
    // for at most every 2 s (owner's run 2026-11-24 14:55: 20-40 ms per frame, supported hypothesis: the walk)
    const bool kept = h.root == root && same(h.left, "WeaponLeft") && same(h.right, "Weapon") && same(h.wrist, "L_Wrist");
    if (!kept || (missing && now - s_walked_at >= 2.0)) {
        s_walked_at = now;
        h = {root, nullptr, nullptr, nullptr};
        int budget = 4000;
        Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
            const char* n = o->name.c_str();
            if (!n) return;
            if (!h.left && std::string_view(n) == "WeaponLeft") h.left = o;
            if (!h.wrist && std::string_view(n) == "L_Wrist") h.wrist = o;
            if (!h.right && std::string_view(n) == "Weapon") {
                // the bone, not a weapon model's root (also "Weapon") hanging under WeaponLeft
                auto* p = ParentOf(o);
                const char* pn = p && Readable(p, 0x40) ? p->name.c_str() : nullptr;
                if (!pn || std::string_view(pn) != "WeaponLeft") h.right = o;
            }
        });
        if ((!h.left || !h.right || !h.wrist) && s_missing_logged < 5) {
            ++s_missing_logged;
            REX::INFO("hand nodes: not found in the player's 3D:{}{}{} (searched again at most every 2 s)",
                      h.left ? "" : " WeaponLeft", h.right ? "" : " Weapon", h.wrist ? "" : " L_Wrist");
        }
    }
    return {};
}

std::string HandNodesReport() {
    if (auto err = FindHandNodes(); !err.empty()) return err;
    const auto& h = g_hand_nodes;
    return std::format("under WeaponLeft:{}; under Weapon:{}", h.left ? Subtree(h.left) : " (not found)",
                       h.right ? Subtree(h.right) : " (not found)");
}

bool HasChild(RE::NiAVObject* parent, RE::NiAVObject* child) {
    RE::NiAVObject** data = nullptr;
    std::uint32_t size = 0;
    if (!parent || !ReadChildren(parent, g_children, data, size)) return false;
    for (std::uint32_t i = 0; i < size; ++i)
        if (data[i] == child) return true;
    return false;
}

// The game's left-hand model, moved from WeaponLeft to L_Wrist by LeftWeaponFollow (not owned by us: no reference
// kept; only touched while it is still one of L_Wrist's children)
struct LeftFollow {
    RE::NiAVObject* node = nullptr;
    long refs_at_move = 0;              // its reference count right after the move (the game's + L_Wrist's)
} g_left_follow, g_fp_left_follow;      // 3rd-person 3D, 1st-person 3D
}  // namespace

namespace {
// Each weapon's record to its own hand (s2s hand_slots): RightHand attaches to "Weapon", LeftHand to WeaponLeft. The
// original slots go into g_left_equip.changed once (LeftUnequip / UndoHandSlots put them back).
std::string SetHandRecords(std::uint32_t left_id, std::uint32_t right_id) {
    auto* weap_l = RE::TESForm::LookupByID<RE::TESObjectWEAP>(left_id);
    auto* weap_r = right_id ? RE::TESForm::LookupByID<RE::TESObjectWEAP>(right_id) : nullptr;
    auto* left = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotLeftHand);
    auto* right = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotRightHand);
    if (!weap_l || !left || !right) return "records: weapon or slot not found; ";
    auto& st = g_left_equip;
    std::string out;
    const auto hs = combat::hand_slots(left_id, weap_r ? right_id : 0);
    for (auto [w, slot_id] : {std::pair{weap_r, hs.right_weapon}, std::pair{weap_l, hs.left_weapon}}) {
        if (!w || !slot_id) continue;
        auto* slot = slot_id == combat::kSlotRightHand ? right : left;
        auto* type = static_cast<RE::BGSEquipType*>(w);
        if (type->equipSlot == slot) continue;
        out += std::format("{:08X} slot {} -> {} (in memory); ", w->GetFormID(), SlotName(type->equipSlot),
                           SlotName(slot));
        const bool listed = std::any_of(st.changed.begin(), st.changed.end(), [w](const auto& c) { return c.first == w; });
        if (!listed) st.changed.emplace_back(w, type->equipSlot);
        type->equipSlot = slot;
    }
    return out;
}
}  // namespace

std::string ApplyHandSlots(std::uint32_t left_id, std::uint32_t right_id) {
    auto out = SetHandRecords(left_id, right_id);
    g_right_hand_only = true;                               // the stance re-equips keep to RightHand
    return out.empty() ? "records already set" : out;
}

std::string UndoHandSlots() {
    auto& st = g_left_equip;
    std::string out;
    for (auto& [w, slot] : st.changed) {
        static_cast<RE::BGSEquipType*>(w)->equipSlot = slot;
        out += std::format("{:08X} slot back to {}; ", w->GetFormID(), SlotName(slot));
    }
    st = {};
    g_right_hand_only = false;
    return out.empty() ? "no records were changed" : out;
}

void RecheckHandNodes() {
    g_hand_recheck = true;
    g_fp_recheck = true;
}
void DropHandNodes() {
    g_hand_drop = true;
    g_hand_recheck = true;
    g_fp_drop = true;
    g_fp_recheck = true;
}
std::string TakeHandNodeTimes() {
    const auto us = g_player3d_us.exchange(0), n = g_player3d_calls.exchange(0);
    const auto fus = g_follow_us.exchange(0), fn = g_follow_calls.exchange(0);
    const auto vus = g_vq_us.exchange(0), vn = g_vq_calls.exchange(0), rn = g_readable_calls.exchange(0);
    return std::format("left follower {} calls ({} us), player 3D lookups {} ({} us), memory checks {} ({} VirtualQuery, "
                       "{} us)", fn, fus, n, us, rn, vn, vus);
}

HandModels HandModelsNow() {
    HandModels m;
    if (!FindHandNodes().empty()) return m;
    const auto& h = g_hand_nodes;
    auto any_child = [](RE::NiAVObject* node, bool skip_ik) {
        RE::NiAVObject** data = nullptr;
        std::uint32_t size = 0;
        if (!node || !ReadChildren(node, g_children, data, size)) return false;
        for (std::uint32_t i = 0; i < size; ++i) {
            auto* c = data[i];
            if (!c || !Readable(c, 0x150) || ParentOf(c) != node) continue;
            const char* n = c->name.c_str();
            const std::string_view name(n ? n : "");
            if (skip_ik && (name == "R_HandIk" || name == "L_HandIk")) continue;
            return true;
        }
        return false;
    };
    m.right = any_child(h.right, true);
    m.left = any_child(h.left, false) || (g_left_follow.node && HasChild(h.wrist, g_left_follow.node));
    return m;
}

std::string LeftEquip(std::uint32_t left_id, std::uint32_t right_id, bool either_hand) {
    auto* player = Player();
    auto* mgr = RE::ActorEquipManager::GetSingleton();
    auto* weap_l = RE::TESForm::LookupByID<RE::TESObjectWEAP>(left_id);
    auto* weap_r = right_id ? RE::TESForm::LookupByID<RE::TESObjectWEAP>(right_id) : nullptr;
    auto* left = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotLeftHand);
    auto* right = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotRightHand);
    auto* either = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotEitherHand);
    if (!player || !mgr) return "no player / ActorEquipManager";
    if (!weap_l) return std::format("{:08X} is not a weapon", left_id);
    if (!left || !right || !either) return "RightHand / LeftHand / EitherHand slot form not found";
    auto& st = g_left_equip;
    auto keep = std::move(st.changed);                       // records already set (at a loading screen) stay listed
    st = {};
    st.changed = std::move(keep);
    st.left = left_id;
    st.right = weap_r ? right_id : 0;
    std::string out;
    if (either_hand) {
        out += SetHandRecords(left_id, weap_r ? right_id : 0);
        if (weap_r) {   // the right one again, into RightHand only, so LeftHand is free
            RE::BGSObjectInstance item_r(weap_r, nullptr);
            const bool ok = mgr->EquipObject(player, item_r, right, false, false, false, true, false);
            out += std::format("{:08X} re-equipped into RightHand: {}; ", right_id, ok ? "yes" : "NO");
        }
    }
    // Starfield 1.16 (CommonLibSF): EquipObject(actor, instance, slot, queue, force, sounds, applyNow, locked)
    RE::BGSObjectInstance item(weap_l, nullptr);
    st.equipped = mgr->EquipObject(player, item, left, false, false, true, true, false);
    g_right_hand_only = st.equipped && either_hand;          // the stance re-equips keep to RightHand from now on
    out += std::format("{:08X} into LeftHand: {} (its slot now {})", left_id, st.equipped ? "yes" : "NO",
                       SlotName(static_cast<RE::BGSEquipType*>(weap_l)->equipSlot));
    return out;
}

std::string LeftUnequip() {
    auto& st = g_left_equip;
    auto* player = Player();
    auto* mgr = RE::ActorEquipManager::GetSingleton();
    auto* weap_l = st.left ? RE::TESForm::LookupByID<RE::TESObjectWEAP>(st.left) : nullptr;
    auto* weap_r = st.right ? RE::TESForm::LookupByID<RE::TESObjectWEAP>(st.right) : nullptr;
    auto* left = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotLeftHand);
    std::string out;
    if (player && mgr && weap_l && left && st.equipped) {
        RE::BGSObjectInstance item(weap_l, nullptr);
        // (owner's run 2026-11-24: answered NO and still took it off, as the stance re-equip's unequip)
        const bool ok = mgr->UnequipObject(player, item, left, false, false, true, true, nullptr);
        out += std::format("unequip {:08X} from LeftHand: {}; ", st.left, ok ? "yes" : "NO (may still be off)");
    }
    g_right_hand_only = false;
    for (auto& [w, slot] : st.changed) {
        static_cast<RE::BGSEquipType*>(w)->equipSlot = slot;
        out += std::format("{:08X} slot back to {}; ", w->GetFormID(), SlotName(slot));
    }
    // the right weapon back in its own (restored) slot: the run without EitherHand ended with fists in the right hand
    if (player && mgr && weap_r) {
        RE::BGSObjectInstance item_r(weap_r, nullptr);
        const bool ok = mgr->EquipObject(player, item_r, nullptr, false, false, false, true, false);
        out += std::format("{:08X} equipped again (right): {}", st.right, ok ? "yes" : "NO");
    }
    st = {};
    return out.empty() ? "nothing equipped by the test" : out;
}

std::string LeftRestorePrepare(std::uint32_t left_id) {
    // the plugin still has the sequence from before the load (same session): undo it fully (left off, records back,
    // the right weapon equipped again); else (a restart) only take the saved left weapon off LeftHand
    if (g_left_equip.left) return LeftUnequip();
    auto* player = Player();
    auto* mgr = RE::ActorEquipManager::GetSingleton();
    auto* weap = RE::TESForm::LookupByID<RE::TESObjectWEAP>(left_id);
    auto* left = RE::TESForm::LookupByID<RE::BGSEquipSlot>(combat::kSlotLeftHand);
    if (!player || !mgr || !weap || !left) return std::format("{:08X}: nothing to take off", left_id);
    RE::BGSObjectInstance item(weap, nullptr);
    const bool ok = mgr->UnequipObject(player, item, left, false, false, false, true, nullptr);
    return std::format("unequip saved {:08X} from LeftHand: {}", left_id, ok ? "yes" : "NO (may still be off)");
}

bool LeftWeaponId(std::function<void(std::uint32_t)> result) {
    return Dispatch("Actor", "GetEquippedWeapon",
        [](RE::BSScrapArray<RE::BSScript::Variable>& out) {
            out.resize(1);
            RE::BSScript::PackVariable(out[0], static_cast<std::int32_t>(1));     // 1 = the LeftHand weapon
        },
        [result](const RE::BSScript::Variable& weapon) {
            auto obj = weapon.is<RE::BSScript::Object>() ? RE::BSScript::get<RE::BSScript::Object>(weapon) : nullptr;
            if (result) result(obj ? static_cast<std::uint32_t>(obj->GetHandle() & 0xFFFFFFFFull) : 0u);
        });
}

bool RightWeaponId(std::function<void(std::uint32_t)> result) {
    return Dispatch("Actor", "GetEquippedWeapon",
        [](RE::BSScrapArray<RE::BSScript::Variable>& out) {
            out.resize(1);
            RE::BSScript::PackVariable(out[0], static_cast<std::int32_t>(0));
        },
        [result](const RE::BSScript::Variable& weapon) {
            auto obj = weapon.is<RE::BSScript::Object>() ? RE::BSScript::get<RE::BSScript::Object>(weapon) : nullptr;
            if (result) result(obj ? static_cast<std::uint32_t>(obj->GetHandle() & 0xFFFFFFFFull) : 0u);
        });
}

std::string FirstPersonHandNodes();   // below, beside the other 1st-person 3D readers

void LeftEquipReport(std::uint32_t form_id, std::function<void(const std::string&)> log) {
    if (!log) return;
    // Papyrus Actor.GetEquippedWeapon(i) (owner's run 2026-11-24: 1 = the LeftHand weapon, 0 = the right one)
    for (int i = 0; i < 2; ++i)
        Dispatch("Actor", "GetEquippedWeapon",
            [i](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                out.resize(1);
                RE::BSScript::PackVariable(out[0], static_cast<std::int32_t>(i));
            },
            [i, log](const RE::BSScript::Variable& weapon) {
                auto obj = weapon.is<RE::BSScript::Object>() ? RE::BSScript::get<RE::BSScript::Object>(weapon) : nullptr;
                log(obj ? std::format("GetEquippedWeapon({}) = {:08X}", i, obj->GetHandle() & 0xFFFFFFFFull)
                        : std::format("GetEquippedWeapon({}) = none", i));
            });
    if (auto* weap = RE::TESForm::LookupByID<RE::TESObjectWEAP>(form_id))
        log(std::format("{:08X} record's slot: {}", form_id, SlotName(static_cast<RE::BGSEquipType*>(weap)->equipSlot)));
    if (auto* weap = RE::TESForm::LookupByID<RE::TESObjectWEAP>(form_id))
        Dispatch("ObjectReference", "GetItemCount",
            [weap](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                out.resize(1);
                RE::BSScript::PackVariable(out[0], static_cast<RE::TESForm*>(weap));
            },
            [form_id, log](const RE::BSScript::Variable& v) {
                log(v.is<std::int32_t>() ? std::format("copies of {:08X} carried: {}", form_id,
                                                       RE::BSScript::get<std::int32_t>(v))
                                         : std::format("copies of {:08X} carried: (no answer)", form_id));
            });
    log("3D " + HandNodesReport());
    log(FirstPersonHandNodes());
}

namespace {
struct FollowTimer {
    std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
    ~FollowTimer() {
        g_follow_us += static_cast<std::uint64_t>(
            std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count());
        ++g_follow_calls;
    }
};

// The game's left model of one 3D (h: its WeaponLeft and L_Wrist) onto L_Wrist at the grip, and let go of again.
LeftFollowResult FollowOnto(const HandNodes& h, LeftFollow& f, bool active, int turn, const float degrees[3],
                            const combat::Xform& grip) {
    LeftFollowResult r;
    if (!h.left || !h.wrist) {
        r.holding = f.node != nullptr;
        return r;
    }
    const auto attach = REL::ID(kIdAttachChild).address(), detach = REL::ID(kIdDetachChild).address();
    if (VSlot(h.left, kSlotAttachChild) != attach || VSlot(h.left, kSlotDetachChild) != detach ||
        VSlot(h.wrist, kSlotAttachChild) != attach || VSlot(h.wrist, kSlotDetachChild) != detach) {
        r.log = "WeaponLeft / L_Wrist slots 84 / 87 are not NiNode's: not moved";
        return r;
    }
    // a model the game (newly) hung under WeaponLeft
    RE::NiAVObject* model = nullptr;
    {
        RE::NiAVObject** data = nullptr;
        std::uint32_t size = 0;
        if (ReadChildren(h.left, g_children, data, size))
            for (std::uint32_t i = 0; i < size && !model; ++i)
                if (data[i] && Readable(data[i], 0x150) && ParentOf(data[i]) == h.left) model = data[i];
    }
    // the node we moved: still on the wrist? Let go of it when the game released its own reference (unequipped,
    // sheathed), when the left weapon is off, or when the game hung a new model under WeaponLeft (a redraw)
    if (f.node) {
        const bool on_wrist = HasChild(h.wrist, f.node);
        const long refs = on_wrist ? static_cast<long>(f.node->refCount) : 0;
        const auto step = combat::follow_step(on_wrist, active, refs, f.refs_at_move, model && model != f.node);
        if (step == combat::FollowStep::Forget) {
            r.log = "the game took the left model off L_Wrist itself";
            f = {};
        } else {
            if (step == combat::FollowStep::LetGo) {
                r.log = std::format("left model let go (references {} -> {}{}{})", f.refs_at_move, refs,
                                    active ? "" : ", left weapon off", model ? ", a new one under WeaponLeft" : "");
                reinterpret_cast<void (*)(void*, void*)>(detach)(h.wrist, f.node);
                f = {};
            }
        }
    }
    r.holding = f.node != nullptr;
    if (!active || !model || f.node) return r;
    // onto the wrist at the left grip (as the copy, which stays in the hand in every clip; under WeaponLeft it swung
    // outward in idles, owner's run 2026-11-24)
    model->IncRefCount();                                   // alive between the detach and the attach
    reinterpret_cast<void (*)(void*, void*)>(detach)(h.left, model);
    reinterpret_cast<void (*)(void*, void*, bool)>(attach)(h.wrist, model, true);
    WriteXform(model, 0x40, combat::oriented(grip, turn, degrees));
    // its root is named "Weapon" like the right-hand bone, and the game finds attach nodes by name: under L_Wrist it is
    // found first, and the right weapon's re-equip hung the cutlass into the axe (owner's run 2026-11-24, both in the
    // left hand); renamed as the copy is (S2SL_*)
    std::string renamed;
    if (const char* n0 = model->name.c_str(); n0 && *n0) {
        const auto name = combat::copy_node_name(n0);
        if (name != n0) {
            renamed = std::format(", root renamed '{}' -> '{}'", n0, name);
            model->name = RE::BSFixedString(name.c_str());
        }
    }
    model->DecRefCount();
    const bool on_wrist = ParentOf(model) == h.wrist;
    f.node = on_wrist ? model : nullptr;
    f.refs_at_move = model->refCount;
    const char* n = model->name.c_str();
    // which weapon it is (its first child: "Cutlass", "RescueAxe_Fixed"): owner's run 2026-11-24 had them swapped
    std::string inner;
    {
        RE::NiAVObject** kids = nullptr;
        std::uint32_t nk = 0;
        if (ReadChildren(model, g_children, kids, nk))
            for (std::uint32_t i = 0; i < nk && inner.empty(); ++i)
                if (kids[i] && Readable(kids[i], 0x40)) {
                    const char* kn = kids[i]->name.c_str();
                    inner = kn ? kn : "";
                }
    }
    r.log += std::format("{}left model '{}' ({}) moved from WeaponLeft to L_Wrist at the grip: {} (references {}){}",
                         r.log.empty() ? "" : "; ", n ? n : "", inner, on_wrist ? "ok" : "FAILED", f.refs_at_move,
                         renamed);
    r.holding = f.node != nullptr;
    return r;
}
}  // namespace

LeftFollowResult LeftWeaponFollow(bool active, int turn, const float degrees[3]) {
    FollowTimer timer;
    if (auto err = FindHandNodes(); !err.empty()) {
        LeftFollowResult r;
        r.holding = g_left_follow.node != nullptr;
        return r;
    }
    return FollowOnto(g_hand_nodes, g_left_follow, active, turn, degrees, combat::left_grip());
}

float ActorValue(std::string_view editor_id) {
    auto* player = Player();
    auto* info = RE::TESForm::LookupByEditorID<RE::ActorValueInfo>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!player || !info) return -1.0f;
    return static_cast<RE::ActorValueOwner*>(player)->GetActorValue(*info);
}

float PlayerHealth() {
    static const RE::ActorValueInfo* info = RE::TESForm::LookupByEditorID<RE::ActorValueInfo>(RE::BSFixedString("Health"));
    auto* player = Player();
    if (!player || !info) return -1.0f;
    return static_cast<RE::ActorValueOwner*>(player)->GetActorValue(*info);
}

bool Notify(std::string_view text) {
    auto* game = RE::GameVM::GetSingleton();
    auto* vm = game ? game->GetVM() : nullptr;
    if (!vm) return false;
    auto args = [msg = std::string(text)](RE::BSScrapArray<RE::BSScript::Variable>& out) {
        out.clear();
        out.resize(1);
        RE::BSScript::PackVariable(out[0], msg);
        return true;
    };
    RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor> cb;
    return vm->DispatchStaticCall(RE::BSFixedString("Debug"), RE::BSFixedString("Notification"), args, cb, 0);
}

bool ShakeCamera(float strength, float seconds) {
    auto* game = RE::GameVM::GetSingleton();
    auto* vm = game ? game->GetVM() : nullptr;
    if (!vm) return false;
    auto args = [strength, seconds](RE::BSScrapArray<RE::BSScript::Variable>& out) {
        out.clear();
        out.resize(3);                                  // [0] stays None: the shake is not tied to a source
        RE::BSScript::PackVariable(out[1], strength);
        RE::BSScript::PackVariable(out[2], seconds);
        return true;
    };
    RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor> cb;
    return vm->DispatchStaticCall(RE::BSFixedString("Game"), RE::BSFixedString("ShakeCamera"), args, cb, 0);
}

// An impact data set by EditorID or by form ID ("0x00137372" / "00137372"): Starfield keeps no EditorIDs for these at
// run time (owner's log 2026-10-26: all 275 sets nameless), so the INI and the preview key use form IDs.
RE::BGSImpactDataSet* ImpactSet(std::string_view name) {
    std::string s(name);
    while (!s.empty() && s.back() == ' ') s.pop_back();
    if (s.empty()) return nullptr;
    std::string hex = s.starts_with("0x") || s.starts_with("0X") ? s.substr(2) : s;
    if (!hex.empty() && hex.size() <= 8 && hex.find_first_not_of("0123456789abcdefABCDEF") == std::string::npos) {
        if (auto* f = RE::TESForm::LookupByID(static_cast<std::uint32_t>(std::stoul(hex, nullptr, 16))))
            if (f->GetFormType() == RE::FormType::kIPDS) return static_cast<RE::BGSImpactDataSet*>(f);
    }
    return RE::TESForm::LookupByEditorID<RE::BGSImpactDataSet>(RE::BSFixedString(s.c_str()));
}

std::mutex g_spawned_lock;
std::vector<std::pair<RE::NiPointer<RE::TESObjectREFR>, double>> g_spawned;     // effect objects to delete, and when

// A placed object as the effect: owner's pick 0x000550C3 is a placed reference (form type REFR), so its base object
// is placed at the player's node (ObjectReference.PlaceAtNode, FO4's signature; supported) and deleted 1.5 s later.
std::string PlaceEffectObject(RE::TESForm* form, std::string_view node) {
    RE::TESForm* base = form;
    if (form->GetFormType() == RE::FormType::kREFR) {
        auto b = static_cast<RE::TESObjectREFR*>(form)->GetBaseObject();
        base = b.get();
    }
    if (!base) return "the reference has no base object";
    const auto base_id = base->GetFormID();
    const auto base_type = static_cast<int>(base->GetFormType());
    const bool ok = Dispatch("ObjectReference", "PlaceAtNode",
                             [node = std::string(node), base](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                                 out.resize(7);
                                 RE::BSScript::PackVariable(out[0], RE::BSFixedString(node.c_str()));
                                 RE::BSScript::PackVariable(out[1], base);
                                 RE::BSScript::PackVariable(out[2], 1);
                                 RE::BSScript::PackVariable(out[3], false);
                                 RE::BSScript::PackVariable(out[4], false);
                                 RE::BSScript::PackVariable(out[5], true);
                                 RE::BSScript::PackVariable(out[6], false);
                             },
                             [](const RE::BSScript::Variable& v) {
                                 // The placed reference, to delete later. Owner's run 2026-10-26: the beer cans stayed,
                                 // so UnpackVariable likely gave nothing; the VM object's handle carries the FormID in
                                 // its low 32 bits (as GetEquippedWeapon's result does), tried when it does not.
                                 RE::TESObjectREFR* ref = RE::BSScript::UnpackVariable<RE::TESObjectREFR>(v);
                                 std::uint32_t id = ref ? ref->GetFormID() : 0;
                                 if (!ref && v.is<RE::BSScript::Object>())
                                     if (auto obj = RE::BSScript::get<RE::BSScript::Object>(v)) {
                                         id = static_cast<std::uint32_t>(obj->GetHandle() & 0xFFFFFFFFull);
                                         ref = id ? RE::TESForm::LookupByID<RE::TESObjectREFR>(id) : nullptr;
                                     }
                                 static int logged = 0;
                                 if (logged < 10) {
                                     ++logged;
                                     REX::INFO("effect object placed: {} ({:08X})", ref ? "will be deleted in 1.5 s"
                                                                                      : "reference not found, cannot delete", id);
                                 }
                                 if (!ref) return;
                                 std::scoped_lock l(g_spawned_lock);
                                 g_spawned.emplace_back(RE::NiPointer<RE::TESObjectREFR>(ref), Now() + 1.5);
                             });
    return std::format("base object {:08X} (form type {}) placed at node {}: {}", base_id, base_type, node,
                       ok ? "dispatched" : "not dispatched");
}

void CleanupEffects() {
    std::vector<RE::NiPointer<RE::TESObjectREFR>> due;
    {
        std::scoped_lock l(g_spawned_lock);
        const double now = Now();
        for (auto it = g_spawned.begin(); it != g_spawned.end();) {
            if (now >= it->second) {
                due.push_back(it->first);
                it = g_spawned.erase(it);
            } else {
                ++it;
            }
        }
    }
    for (auto& r : due) {
        if (!r) continue;
        DispatchOn(r.get(), "ObjectReference", "Disable", [](RE::BSScrapArray<RE::BSScript::Variable>& out) {
            out.resize(1);
            RE::BSScript::PackVariable(out[0], false);
        });
        DispatchOn(r.get(), "ObjectReference", "Delete", [](RE::BSScrapArray<RE::BSScript::Variable>& out) { out.clear(); });
    }
}

bool DeferKill(bool on) {
    return Dispatch("Actor", on ? "StartDeferredKill" : "EndDeferredKill",
                    [](RE::BSScrapArray<RE::BSScript::Variable>& out) { out.clear(); });
}

std::string PlayImpactToward(std::string_view editor_id, std::string_view node, std::uint32_t toward, bool down,
                             const std::vector<std::string>& extra_sets) {
    auto* set = ImpactSet(editor_id);
    if (!set) {
        std::string hex(editor_id);
        if (hex.starts_with("0x") || hex.starts_with("0X")) hex = hex.substr(2);
        RE::TESForm* f = nullptr;
        if (!hex.empty() && hex.size() <= 8 && hex.find_first_not_of("0123456789abcdefABCDEF") == std::string::npos)
            f = RE::TESForm::LookupByID(static_cast<std::uint32_t>(std::stoul(hex, nullptr, 16)));
        return f ? std::format("'{}' (form type {}, not an impact data set): {}", editor_id,
                               static_cast<int>(f->GetFormType()), PlaceEffectObject(f, node))
                 : std::format("'{}': no impact data set by that form ID / EditorID (no form with that ID)", editor_id);
    }
    auto* player = Player();
    if (!player) return "no player";
    // the pick ray: from the node toward the attacker's chest height (owner's NPCs: within 1-3 m), else ahead
    float dx = 0.0f, dy = 1.0f, dz = 0.0f;
    if (auto* a = toward ? RE::TESForm::LookupByID<RE::Actor>(toward) : nullptr) {
        dx = a->data.location.x - player->data.location.x;
        dy = a->data.location.y - player->data.location.y;
        dz = 0.0f;
        const float len = std::sqrt(dx * dx + dy * dy);
        if (len > 1e-3f) { dx /= len; dy /= len; } else { dx = 0.0f; dy = 1.0f; }
    }
    // PlayImpactEffect returns false when its pick ray hits nothing (or the node is not found). Owner's run
    // 2026-10-26: dispatched on every timed block, nothing seen: the result is now logged and, on false, the next
    // aim is tried - toward the attacker, then down between the two, then straight down from the root node.
    struct Aim { std::string node; float x, y, z, len; const char* what; };
    auto aims = std::make_shared<std::vector<Aim>>();
    if (down) {
        aims->push_back({std::string(node), 0.0f, 0.0f, -1.0f, 10.0f, "down from the node"});
    } else {
        const float s = 0.6f;
        aims->push_back({std::string(node), dx, dy, 0.0f, 5.0f, "toward the attacker"});
        aims->push_back({std::string(node), dx * s, dy * s, -0.8f, 10.0f, "down toward the attacker"});
    }
    aims->push_back({std::string(), 0.0f, 0.0f, -1.0f, 10.0f, "straight down from the root"});
    // Every listed set is tried with every aim until one plays (owner's run 2026-10-26: the blade-block set returned
    // false for every aim, even straight down onto a metal floor - it likely holds only weapon-vs-weapon entries).
    auto sets = std::make_shared<std::vector<std::pair<RE::BGSImpactDataSet*, std::string>>>();
    sets->emplace_back(set, std::string(editor_id));
    for (const auto& extra : extra_sets)
        if (auto* s2 = ImpactSet(extra)) sets->emplace_back(s2, extra);
    auto try_aim = std::make_shared<std::function<void(std::size_t)>>();
    const std::size_t n_aims = aims->size();
    *try_aim = [sets, aims, try_aim, n_aims](std::size_t k) {
        if (k >= n_aims * sets->size()) {
            REX::INFO("effect: none of the {} impact sets played with any aim", sets->size());
            return;
        }
        auto* set = (*sets)[k / n_aims].first;
        const auto id = (*sets)[k / n_aims].second;
        const std::size_t i = k;
        const auto a = (*aims)[k % n_aims];
        Dispatch("ObjectReference", "PlayImpactEffect",
                 [set, a](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                     out.resize(8);
                     RE::BSScript::PackVariable(out[0], set);
                     RE::BSScript::PackVariable(out[1], RE::BSFixedString(a.node.c_str()));
                     RE::BSScript::PackVariable(out[2], a.x);
                     RE::BSScript::PackVariable(out[3], a.y);
                     RE::BSScript::PackVariable(out[4], a.z);
                     RE::BSScript::PackVariable(out[5], a.len);
                     RE::BSScript::PackVariable(out[6], false);
                     RE::BSScript::PackVariable(out[7], false);
                 },
                 [try_aim, a, i, id](const RE::BSScript::Variable& v) {
                     const bool played = v.is<bool>() && RE::BSScript::get<bool>(v);
                     static std::atomic<int> logged{0};
                     if (logged.fetch_add(1) < 150)
                         REX::INFO("effect '{}' {} (node '{}'): {}", id, a.what, a.node,
                                   played ? "played" : (v.is<bool>() ? "returned false" : "no bool result"));
                     if (!played) (*try_aim)(i + 1);
                 });
    };
    (*try_aim)(0);
    return std::format("'{}' dispatched (result in the 'effect' line)", editor_id);
}

std::vector<std::uint32_t> g_impact_ids;
const std::vector<std::uint32_t>& ImpactSetIds() { return g_impact_ids; }

std::string ListSparkForms() {
    // Form IDs of the master files' first 4M records, looked up one by one (once; the log gives the time). Starfield
    // keeps EditorIDs for these record types (LookupByEditorID works for actor values and keywords).
    const auto t0 = std::chrono::steady_clock::now();
    REX::INFO("effects: listing spark-like impact sets and explosions (once per session; bListEffectForms = 0 to skip)");
    std::vector<std::pair<int, std::string>> sets;
    std::vector<std::string> explosions, all_sets;
    g_impact_ids.clear();
    int n_sets = 0, n_expl = 0;
    for (std::uint32_t id = 1; id < 0x00400000u; ++id) {
        auto* f = RE::TESForm::LookupByID(id);
        if (!f) continue;
        const auto type = f->GetFormType();
        if (type != RE::FormType::kIPDS && type != RE::FormType::kEXPL) continue;
        const char* ed = f->GetFormEditorID();
        const std::string name = ed ? ed : "";
        if (type == RE::FormType::kIPDS) {
            ++n_sets;
            all_sets.push_back(name.empty() ? std::format("[{:08X}]", id) : name);
            g_impact_ids.push_back(id);
            if (int sc = combat::spark_score(name)) sets.emplace_back(sc, name);
        } else {
            ++n_expl;
            if (combat::spark_score(name)) explosions.push_back(name);
        }
    }
    std::stable_sort(sets.begin(), sets.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    std::string list;
    for (std::size_t i = 0; i < sets.size() && i < 40; ++i) list += " " + sets[i].second;
    std::string elist;
    for (std::size_t i = 0; i < explosions.size() && i < 20; ++i) elist += " " + explosions[i];
    const auto ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    REX::INFO("effects: {} impact data sets ({} with 'spark':{}), {} explosions (spark-like:{}) in {:.0f} ms", n_sets,
              sets.size(), list.empty() ? std::string(" none") : list, n_expl, elist.empty() ? std::string(" none") : elist,
              ms);
    // every impact data set by name (or form ID when it has no EditorID), 40 per line: to pick sTimedBlockEffect by hand
    for (std::size_t i = 0; i < all_sets.size(); i += 40) {
        std::string line;
        for (std::size_t j = i; j < all_sets.size() && j < i + 40; ++j) line += " " + all_sets[j];
        REX::INFO("effects: impact data sets {}-{}:{}", i + 1, std::min(all_sets.size(), i + 40), line);
    }
    if (!sets.empty()) REX::INFO("effects: timed-block sparks will use '{}' (sTimedBlockEffect names another)", sets[0].second);
    return sets.empty() ? std::string() : sets[0].second;
}

std::string SendActorEvents(std::uint32_t form_id, std::string_view events) {
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    if (!actor) return std::format("{:08X}: no such actor", form_id);
    std::string tried;
    std::size_t start = 0;
    while (start <= events.size()) {
        auto end = events.find(',', start);
        if (end == std::string_view::npos) end = events.size();
        auto name = events.substr(start, end - start);
        while (!name.empty() && name.front() == ' ') name.remove_prefix(1);
        while (!name.empty() && name.back() == ' ') name.remove_suffix(1);
        start = end + 1;
        if (name.empty()) continue;
        bool taken = false;
        {
            OwnEvent own;
            taken = actor->NotifyAnimationGraphImpl(RE::BSFixedString(std::string(name).c_str()));
        }
        if (taken)
            return std::format("{:08X}: '{}' taken{}", form_id, name, tried.empty() ? "" : " (not taken: " + tried + ")");
        tried += (tried.empty() ? "" : ", ") + std::string(name);
    }
    return std::format("{:08X}: none taken ({})", form_id, tried);
}

// Through Papyrus (ObjectReference.DamageValue / RestoreValue, queued by the VM), not ActorValueOwner::ModActorValue:
// the owner's game crashed right after the first native call to it (2026-10-25, a held-block hit's give-back), and
// CommonLibSF's two ModActorValue overloads (slots 06 / 07) are not verified on 1.16.
void DamageActorValue(std::string_view editor_id, float amount) {
    auto* info = RE::TESForm::LookupByEditorID<RE::ActorValueInfo>(RE::BSFixedString(std::string(editor_id).c_str()));
    if (!info || amount == 0.0f) return;
    if (amount > 0.0f) CallOnPlayer("ObjectReference", "DamageValue", info, amount);
    else CallOnPlayer("ObjectReference", "RestoreValue", info, -amount);
}

// ------------------------------------------------------------------------------------------------ weapon clash
std::string ClashCheck(std::uint32_t form_id, float max_distance) {
    auto* player = Player();
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    if (!player || !player->parentCell) return "no player in a cell";
    if (!actor) return std::format("{:08X} is not an actor", form_id);
    if (actor == player) return "the player";
    if (actor->IsDead()) return "dead";
    const auto& a = actor->data.location;
    const auto& p = player->data.location;
    const float d = std::sqrt((a.x - p.x) * (a.x - p.x) + (a.y - p.y) * (a.y - p.y) + (a.z - p.z) * (a.z - p.z));
    if (d > max_distance) return std::format("too far ({:.1f} > {:.1f})", d, max_distance);
    return {};
}

// The opponent in front of the player, facing them: ObjectReference.MoveTo(player, x, y, 0, false) with the offset
// along the player's heading (angle.z: 0 = +Y, clockwise; the lock-on's convention), then SetAngle (degrees) turned
// round. Papyrus, queued; FO4 signatures (supported, not verified on Starfield).
std::string PlaceFacing(std::uint32_t form_id, float distance) {
    auto* player = Player();
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    if (!player || !actor) return "no actor";
    const float yaw = player->data.angle.z;
    const float ox = std::sin(yaw) * distance, oy = std::cos(yaw) * distance;
    constexpr float kPi = 3.14159265f;
    float face = (yaw + kPi) * 180.0f / kPi;
    while (face >= 360.0f) face -= 360.0f;
    const bool moved = DispatchOn(actor, "ObjectReference", "MoveTo",
                                  [player, ox, oy](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                                      out.resize(5);
                                      RE::BSScript::PackVariable(out[0], static_cast<RE::TESObjectREFR*>(player));
                                      RE::BSScript::PackVariable(out[1], ox);
                                      RE::BSScript::PackVariable(out[2], oy);
                                      RE::BSScript::PackVariable(out[3], 0.0f);
                                      RE::BSScript::PackVariable(out[4], false);
                                  });
    const bool turned = DispatchOn(actor, "ObjectReference", "SetAngle",
                                   [face](RE::BSScrapArray<RE::BSScript::Variable>& out) {
                                       out.resize(3);
                                       RE::BSScript::PackVariable(out[0], 0.0f);
                                       RE::BSScript::PackVariable(out[1], 0.0f);
                                       RE::BSScript::PackVariable(out[2], face);
                                   });
    return std::format("placed {:.2f} ahead ({}), facing {:.0f} deg ({})", distance, moved ? "dispatched" : "not dispatched",
                       face, turned ? "dispatched" : "not dispatched");
}

void FaceEachOther(std::uint32_t form_id) {
    auto* player = Player();
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    if (!player || !actor) return;
    const auto& p = player->data.location;
    const auto& a = actor->data.location;
    const float dx = a.x - p.x, dy = a.y - p.y;
    if (dx * dx + dy * dy < 1e-6f) return;
    const float yaw = std::atan2(dx, dy);                  // 0 = +Y, clockwise (the lock-on's convention)
    player->data.angle.z = yaw;
    actor->data.angle.z = combat::wrap_pi(yaw + 3.14159265f);
}

std::string GuardActor(std::uint32_t form_id, std::string_view guard_events, std::string_view interrupt_events) {
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    if (!actor) return std::format("{:08X}: no such actor", form_id);
    static const RE::BSFixedString is_blocking("bIsBlocking");
    bool blocking = false;
    if (actor->GetGraphVariableImplBool(is_blocking, blocking) && blocking) return {};
    std::string out;
    if (!interrupt_events.empty()) out = "interrupt " + SendActorEvents(form_id, interrupt_events) + "; ";
    return out + "guard " + SendActorEvents(form_id, guard_events);
}

bool SetRestrained(std::uint32_t form_id, bool on) {
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    return actor && DispatchOn(actor, "Actor", "SetRestrained", [on](RE::BSScrapArray<RE::BSScript::Variable>& out) {
               out.resize(1);
               RE::BSScript::PackVariable(out[0], on);
           });
}

bool SetActorVariable(std::uint32_t form_id, const combat::VariableSet& v) {
    auto* actor = form_id ? RE::TESForm::LookupByID<RE::Actor>(form_id) : nullptr;
    if (!actor) return false;
    const std::string name = v.name;
    const char* fn = v.type == combat::VariableSet::Type::Bool  ? "SetAnimationVariableBool"
                     : v.type == combat::VariableSet::Type::Int ? "SetAnimationVariableInt"
                                                                : "SetAnimationVariableFloat";
    return DispatchOn(actor, "ObjectReference", fn, [name, v](RE::BSScrapArray<RE::BSScript::Variable>& out) {
        out.resize(2);
        RE::BSScript::PackVariable(out[0], RE::BSFixedString(name.c_str()));
        if (v.type == combat::VariableSet::Type::Bool) RE::BSScript::PackVariable(out[1], v.value != 0.0);
        else if (v.type == combat::VariableSet::Type::Int) RE::BSScript::PackVariable(out[1], static_cast<std::int32_t>(v.value));
        else RE::BSScript::PackVariable(out[1], static_cast<float>(v.value));
    });
}

// ---- Hand casting ---------------------------------------------------------------------------------------------
// Starfield 1.16.244 (Ghidra on the owner's analysed project, MD5 0a73ecdc..., 2026-12-08; Address Library IDs from
// versionlib-1-16-244-0.bin). Names from the game's own debug log strings in each function. docs/magic/README.md.
namespace {
namespace mc {
constexpr std::uint64_t kIdVtable = 448530;          // ActorMagicCaster::vftable 0x144ca2c98 (= CommonLibSF's)
constexpr std::uint64_t kIdGetCaster = 101844;       // 0x141995d30 (actor, source): the caster, made on first use
constexpr std::uint64_t kIdRequestCast = 96607;      // 0x141756e70 (caster, spell, target, flag): "Request Cast"
constexpr std::uint64_t kIdStartCast = 96610;        // 0x141757380 (caster): "Start Cast", run by SpellFire<Hand>
constexpr std::uint64_t kIdInterruptCast = 96617;    // 0x141757ef0 (caster, flag): state 9, sounds stopped
constexpr std::uint64_t kIdCostValue = 96707;        // 0x14176bb20 (spell, source): the actor value a spell spends
constexpr std::uint64_t kIdSpellCost = 44534;        // 0x1404fbd20 (spell, actor): its cost for that actor
constexpr std::ptrdiff_t kCheckCast = 0x58;          // vtable: 0x141746f30 (caster, spell, dual, &eff, &reason, flag)
constexpr std::ptrdiff_t kSpellType = 0x410;         // spell vtable: the spell type (0 spell, 2 power, 3 lesser power)
constexpr std::ptrdiff_t kFlags = 0x258;             // bit 1: the cast check passes at once
constexpr std::ptrdiff_t kActorCasters = 0x308;      // Actor: ActorMagicCaster* [4]
constexpr std::ptrdiff_t kSpell = 0x128, kState = 0x130, kTimer = 0x134, kActor = 0x1C0, kSource = 0x254;
constexpr std::ptrdiff_t kNodeCache = 0x1C8;         // the hand node found by vtable +0x78; vtable +0x80 zeroes it
constexpr std::size_t kSize = 0x260;
}  // namespace mc

const void* g_checked_caster[3] = {};               // casters already checked (they live as long as the actor)

template <class T>
T At(const void* base, std::ptrdiff_t off) {
    T v;
    std::memcpy(&v, reinterpret_cast<const std::byte*>(base) + off, sizeof(T));
    return v;
}

// "" when `caster` is the player's ActorMagicCaster for `source`.
std::string CheckCaster(const void* caster, int source, const RE::PlayerCharacter* player) {
    if (!caster) return "no caster yet";
    if (source >= 0 && source < 3 && g_checked_caster[source] == caster) return {};
    if (!Readable(caster, mc::kSize)) return "caster not readable";
    if (At<std::uintptr_t>(caster, 0) != REL::ID(mc::kIdVtable).address()) return "not an ActorMagicCaster (vtable)";
    if (At<const void*>(caster, mc::kActor) != player) return "caster's actor is not the player";
    if (const int s = At<std::uint8_t>(caster, mc::kSource); s != source) return std::format("caster's source byte is {}", s);
    if (source >= 0 && source < 3) g_checked_caster[source] = caster;
    return {};
}

RE::TESForm* SpellForm(const void* p) {
    if (!p || !Readable(p, 0x40)) return nullptr;
    auto* f = const_cast<RE::TESForm*>(static_cast<const RE::TESForm*>(p));
    return f->GetFormType() == RE::FormType::kSPEL ? f : nullptr;
}
}  // namespace

CasterInfo ReadCaster(int source) {
    CasterInfo c;
    auto* player = Player();
    if (!player) { c.why = "no player"; return c; }
    if (source < 0 || source > 2) { c.why = "bad source"; return c; }
    static bool array_ok = false;
    if (!array_ok && !(array_ok = Readable(reinterpret_cast<const std::byte*>(player) + mc::kActorCasters, 32))) {
        c.why = "caster array not readable";
        return c;
    }
    const void* caster = At<const void*>(player, mc::kActorCasters + source * 8);
    if (c.why = CheckCaster(caster, source, player); !c.why.empty()) return c;
    c.ok = true;
    c.state = At<std::int32_t>(caster, mc::kState);
    c.timer = At<float>(caster, mc::kTimer);
    if (auto* spell = At<const RE::TESForm*>(caster, mc::kSpell); spell && Readable(spell, 0x40))
        c.casting = spell->GetFormID();
    return c;
}

bool GraphBool(std::string_view name, bool& out) {
    auto* player = Player();
    return player && player->GetGraphVariableImplBool(RE::BSFixedString(std::string(name).c_str()), out);
}

bool GraphInt(std::string_view name, int& out) {
    auto* player = Player();
    std::int32_t v = 0;
    if (!player || !player->GetGraphVariableImplInt(RE::BSFixedString(std::string(name).c_str()), v)) return false;
    out = v;
    return true;
}

std::uint32_t SpellInfo(std::uint32_t form_id, int* cast_type, std::string* name) {
    auto* form = form_id ? RE::TESForm::LookupByID(form_id) : nullptr;
    if (!form || form->GetFormType() != RE::FormType::kSPEL) return 0;
    auto* spell = static_cast<RE::SpellItem*>(form);
    if (cast_type) *cast_type = static_cast<int>(spell->GetCastingType());
    if (name) {
        const char* ed = form->GetFormEditorID();
        *name = ed && *ed ? ed : "";
    }
    return form_id;
}

std::string DumpSpellSlots() {
    auto* player = Player();
    if (!player) return " no player";
    std::string out;
    for (std::ptrdiff_t off = 0x300; off <= 0x360; off += 8) {
        if (!Readable(reinterpret_cast<const std::byte*>(player) + off, 8)) break;
        if (auto* f = SpellForm(At<const void*>(player, off))) {
            std::string name;
            SpellInfo(f->GetFormID(), nullptr, &name);
            out += std::format("\n  +0x{:X} SPEL {:08X} {}", off, f->GetFormID(), name);
        }
    }
    return out.empty() ? " no spell pointers at +0x300..+0x360" : out;
}

std::uint32_t SelectedSpell(int source) {
    auto* player = Player();
    if (!player || source < 0 || source > 3) return 0;
    const auto off = 0x328 + source * 8;
    if (!Readable(reinterpret_cast<const std::byte*>(player) + off, 8)) return 0;
    auto* f = SpellForm(At<const void*>(player, off));
    return f ? f->GetFormID() : 0;
}

// What the caster's own cast check says about a spell before RequestCast asks it (RequestCast runs the same check and,
// when it fails, interrupts with the reason: the fail sound, and a message for the player). The reasons are
// 0x1404fc490's strings: Skyrim's, with 8 added for star power.
std::string CastCheck(void* caster, RE::TESForm* spell, RE::Actor* actor, int source) {
    static constexpr const char* kReason[] = {"none given", "magicka", "a power, once a day", "ranged under water",
                                              "multiple casts", "item charge", "casting while shouting",
                                              "shouting while casting", "star power"};
    std::string out;
    const auto* svt = At<const std::uintptr_t*>(spell, 0);
    if (Readable(svt + mc::kSpellType / 8, 8)) {
        const auto t = reinterpret_cast<std::uint8_t (*)(const void*)>(svt[mc::kSpellType / 8])(spell);
        out += std::format("spell type {}", t);
    }
    auto* av = reinterpret_cast<RE::TESForm* (*)(const void*, std::uint8_t)>(REL::ID(mc::kIdCostValue).address())(
        spell, static_cast<std::uint8_t>(source));
    const float cost = reinterpret_cast<float (*)(const void*, const void*)>(REL::ID(mc::kIdSpellCost).address())(
        spell, actor);
    out += std::format(", cost {:.1f}", cost);
    if (av) {
        auto* owner = reinterpret_cast<std::byte*>(actor) + 0x70;   // ActorValueOwner, vtable +8 = current value
        const auto* ovt = At<const std::uintptr_t*>(owner, 0);
        const float have = reinterpret_cast<float (*)(void*, const void*)>(ovt[1])(owner, av);
        out += std::format(" of actor value {:08X} (player has {:.1f})", av->GetFormID(), have);
    } else {
        out += " (no actor value)";
    }
    float eff = 0.0f;
    std::uint8_t reason = 0;
    const auto* cvt = At<const std::uintptr_t*>(caster, 0);
    auto* flags = reinterpret_cast<std::uint32_t*>(static_cast<std::byte*>(caster) + mc::kFlags);
    const std::uint32_t saved = *flags;
    *flags = saved & ~2u;   // the check itself, even after bCastSkipChecks set the skip bit on an earlier request
    const bool ok = reinterpret_cast<bool (*)(void*, void*, bool, float*, std::uint8_t*, bool)>(
        cvt[mc::kCheckCast / 8])(caster, spell, false, &eff, &reason, false);
    *flags = saved;
    out += std::format(", flags {:X}, check: {}", saved, ok ? "passes" : "fails");
    if (!ok) out += std::format(" (reason {}: {})", reason, reason < std::size(kReason) ? kReason[reason] : "other");
    return out;
}

// One of the player's two 3Ds the way the caster's magic node lookup asks for it: actor vtable +0x558 (actor, &holder,
// flag); the holder is a counted reference (count at +8, vtable slot 1 frees it), released after `f` has seen the root
// (null when there is none).
template <class F>
static void WithPlayer3D(RE::Actor* player, bool flag, F&& f) {
    const auto* avt = At<const std::uintptr_t*>(player, 0);
    void* holder = nullptr;
    auto** got = reinterpret_cast<void** (*)(RE::Actor*, void**, bool)>(avt[0x558 / 8])(player, &holder, flag);
    auto* root = got ? static_cast<RE::NiAVObject*>(*got) : nullptr;
    f(root && Readable(root, 0x120) ? root : nullptr);
    if (holder) {
        auto* rc = reinterpret_cast<volatile long*>(static_cast<std::byte*>(holder) + 8);
        if (_InterlockedDecrement(rc) == 0) {
            const auto* hvt = At<const std::uintptr_t*>(holder, 0);
            reinterpret_cast<void (*)(void*)>(hvt[1])(holder);
        }
    }
}

// WeaponLeft and L_Wrist of the player's 1st-person 3D (the one of the two 3Ds that is not loadedData's), looked up
// at most every 2 s, after a menu / equip / draw and after a load, as FindHandNodes. "" = ok.
static std::string FindFirstPersonHandNodes() {
    auto& h = g_fp_hand_nodes;
    if (g_fp_drop.exchange(false)) h = {};
    auto same = [](RE::NiAVObject* o, std::string_view n) { return o && StillNamed(o, n); };
    static double s_root_at = -1.0;
    const double now = Now();
    if (!g_fp_recheck.load() && now - s_root_at < 2.0) {
        if (!h.root) return "no 1st-person 3D";
        if (same(h.left, "WeaponLeft") && same(h.wrist, "L_Wrist")) return {};
        if (h.left || h.wrist) h = {};      // renamed / gone: looked up again in at most 2 s
        return "1st-person WeaponLeft / L_Wrist not found";
    }
    g_fp_recheck = false;
    s_root_at = now;
    auto* player = Player();
    if (!player) {
        h = {};
        return "no player";
    }
    const auto t0 = std::chrono::steady_clock::now();
    auto* third = Player3D();
    RE::NiAVObject* root = nullptr;
    for (const bool flag : {false, true}) WithPlayer3D(player, flag, [&](RE::NiAVObject* fp) {
        if (!root && fp && fp != third) root = fp;
    });
    g_player3d_us += static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count());
    ++g_player3d_calls;
    if (!root) {
        h = {};
        return "no 1st-person 3D";
    }
    if (g_children.offset < 0) return "no child list found";
    if (h.root != root || !same(h.left, "WeaponLeft") || !same(h.wrist, "L_Wrist")) {
        h = {root, nullptr, nullptr, nullptr};
        int budget = 6000;
        Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
            const char* n = o->name.c_str();
            if (!n) return;
            if (!h.left && std::string_view(n) == "WeaponLeft") h.left = o;
            if (!h.wrist && std::string_view(n) == "L_Wrist") h.wrist = o;
        });
    }
    return h.left && h.wrist ? std::string{} : "1st-person WeaponLeft / L_Wrist not found";
}

LeftFollowResult LeftWeaponFollowFirstPerson(bool active, int turn, const float degrees[3]) {
    FollowTimer timer;
    if (auto err = FindFirstPersonHandNodes(); !err.empty()) {
        LeftFollowResult r;
        r.holding = g_fp_left_follow.node != nullptr;
        return r;
    }
    // the first-person dual clips are Starfield's own, the left hand its right hand mirrored: that grip (owner)
    return FollowOnto(g_fp_hand_nodes, g_fp_left_follow, active, turn, degrees, combat::left_grip_first_person());
}

// The 1st-person 3D's WeaponLeft and Weapon subtrees, for first-person dual wield: does the game hang the LeftHand
// model (and the right one) under the 1st-person skeleton too? Its skeleton has both nodes under C_Chest, as the
// 3rd-person one (research log 2026-12-11). Read only.
std::string FirstPersonHandNodes() {
    auto* player = Player();
    if (!player) return "1st-person 3D: no player";
    std::string out = "1st-person 3D: none apart from the 3rd-person one";
    for (const bool flag : {false, true}) WithPlayer3D(player, flag, [&](RE::NiAVObject* fp) {
        if (!fp || fp == Player3D()) return;
        RE::NiAVObject* left = nullptr;
        RE::NiAVObject* right = nullptr;
        int budget = 6000;
        Walk(fp, 0, budget, [&](RE::NiAVObject* o, int) {
            const char* n = o->name.c_str();
            if (!n) return;
            if (!left && std::string_view(n) == "WeaponLeft") left = o;
            if (!right && std::string_view(n) == "Weapon") {
                // the bone, not a weapon model's root (also "Weapon") hanging under WeaponLeft
                auto* p = ParentOf(o);
                const char* pn = p && Readable(p, 0x40) ? p->name.c_str() : nullptr;
                if (!pn || std::string_view(pn) != "WeaponLeft") right = o;
            }
        });
        out = std::format("1st-person 3D: under WeaponLeft:{}; under Weapon:{}", left ? Subtree(left) : " (not found)",
                          right ? Subtree(right) : " (not found)");
    });
    return out;
}

// Where the caster launches from: its own magic node lookup (vtable +0x78, 0x1417455d0: the node named NPC L/R
// MagicNode in the 3D the actor's vtable +0x558 gives, cached at +0x1C8; none = the actor's position), that node's
// world position (+0xB0), and what the player's 3D holds: the MagicNode nodes, L_Wrist, R_Wrist (world positions).
std::string MagicNodeReport(void* caster, RE::Actor* player) {
    const auto world = [](const void* o) {
        const auto* t = reinterpret_cast<const float*>(static_cast<const std::byte*>(o) + 0xB0);
        return std::format("({:.2f} {:.2f} {:.2f})", t[0], t[1], t[2]);
    };
    std::string out = std::format("player at ({:.2f} {:.2f} {:.2f}); ", player->data.location.x,
                                  player->data.location.y, player->data.location.z);
    const auto* cvt = At<const std::uintptr_t*>(caster, 0);
    auto* node = reinterpret_cast<RE::NiAVObject* (*)(void*)>(cvt[0x78 / 8])(caster);
    if (node && Readable(node, 0xC0)) {
        const char* n = node->name.c_str();
        out += std::format("caster's node '{}' at {}", n ? n : "?", world(node));
    } else {
        out += "caster's node: none (launches from the actor)";
    }
    // both of the player's 3Ds the way the lookup asks for one: actor vtable +0x558 (actor, &holder, flag), the flag
    // being "not +0x568" for the player; the holder is a counted reference (count at +8, vtable slot 1 frees it)
    const auto* avt = At<const std::uintptr_t*>(player, 0);
    const bool v568 = reinterpret_cast<bool (*)(RE::Actor*)>(avt[0x568 / 8])(player);
    out += std::format("; actor +0x568 = {} (the lookup asks for 3D flag {})", v568, !v568);
    for (const bool flag : {false, true}) WithPlayer3D(player, flag, [&](RE::NiAVObject* root) {
        if (!root) {
            out += std::format("; 3D flag {}: none", flag);
        } else {
            const char* rn = root->name.c_str();
            out += std::format("; 3D flag {} '{}'{}:", flag, rn ? rn : "?", root == Player3D() ? " (= loadedData)" : "");
            int budget = 6000, found = 0, seen = 0;
            Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
                ++seen;
                const char* n = o->name.c_str();
                if (!n) return;
                const std::string_view v(n);
                if (v.find("MagicNode") != std::string_view::npos || v == "L_Wrist" || v == "R_Wrist") {
                    ++found;
                    out += std::format(" '{}' {}", n, world(o));
                }
            });
            out += std::format(" ({} nodes walked{})", seen, found ? "" : ", no MagicNode or wrist");
        }
    });
    return out;
}

// The caster's hand node (its own lookup, vtable +0x78, which caches it) and the 3D it hangs in: loadedData's is the
// 3rd-person one; any other is the 1st-person one.
static std::string MagicNodeWhere(void* caster) {
    const auto* cvt = At<const std::uintptr_t*>(caster, 0);
    auto* node = reinterpret_cast<RE::NiAVObject* (*)(void*)>(cvt[0x78 / 8])(caster);
    if (!node || !Readable(node, 0xC0)) return "hand node: none (launches from the actor)";
    const char* n = node->name.c_str();
    const auto* root = Player3D();
    const char* where = "other 3D (1st person)";
    auto* o = node;
    for (int i = 0; i < 64 && o; ++i) {
        if (o == root) { where = "3rd-person 3D"; break; }
        if (!Readable(o, 0x40)) break;
        o = reinterpret_cast<RE::NiAVObject*>(o->parent);
    }
    return std::format("hand node '{}' in the {}", n ? n : "?", where);
}

bool InPlayer3D(const RE::NiAVObject* node) {
    const auto* root = Player3D();
    auto* o = const_cast<RE::NiAVObject*>(node);
    for (int i = 0; i < 64 && o && root; ++i) {
        if (o == root) return true;
        if (!Readable(o, 0x40)) return false;
        o = reinterpret_cast<RE::NiAVObject*>(o->parent);
    }
    return false;
}

RE::NiAVObject* PlayerNodeNamed(std::string_view name) {
    auto* root = Player3D();
    if (!root) return nullptr;
    RE::NiAVObject* found = nullptr;
    int budget = 6000;
    Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
        const char* n = o->name.c_str();
        if (!found && n && name == n) found = o;
    });
    return found;
}

bool PlayerInFirstPerson() {
    auto* cam = RE::PlayerCamera::GetSingleton();
    return cam && cam->IsInFirstPerson();
}

std::string PlayerFrame(const float* w) {
    auto* player = Player();
    if (!player || !w) return "?";
    const auto& p = player->data.location;
    const auto o = combat::body_offset(w[0] - p.x, w[1] - p.y, player->data.angle.z);
    return std::format("right {:+.2f} forward {:+.2f} up {:.2f}", o.right, o.forward, w[2] - p.z);
}

std::string NodeLookupReport(const RE::NiAVObject* node) {
    std::string cam_state = "no camera";
    if (auto* cam = RE::PlayerCamera::GetSingleton()) {
        cam_state = "camera state ?";
        for (int i = 0; i < RE::CameraState::kTotal; ++i)
            if (cam->cameraStates[i] && cam->currentState == cam->cameraStates[i]) cam_state = std::format("camera state {}", i);
    }
    if (!node || !Readable(node, 0xC0)) return cam_state + "; node: none";
    auto* player = Player();
    const char* n = node->name.c_str();
    std::string where = InPlayer3D(node) ? "in the 3rd-person 3D" : "outside the 3rd-person 3D";
    if (player) {
        const auto& p = player->data.location;
        const auto* t = reinterpret_cast<const float*>(reinterpret_cast<const std::byte*>(node) + 0xB0);
        const auto o = combat::body_offset(t[0] - p.x, t[1] - p.y, player->data.angle.z);
        where += std::format(", right {:+.2f} forward {:+.2f} up {:.2f}", o.right, o.forward, t[2] - p.z);
    }
    return std::format("{}; node '{}' {}", cam_state, n ? n : "?", where);
}

std::string LaunchReport(const float* origin) {
    auto* player = Player();
    if (!player || !origin) return {};
    const auto& p = player->data.location;
    const float dx = origin[0] - p.x, dy = origin[1] - p.y, dz = origin[2] - p.z;
    if (dx * dx + dy * dy + dz * dz > 16.0f) return {};
    const double heading = player->data.angle.z;
    const auto frame = [&](float x, float y, float z) {
        const auto o = combat::body_offset(x - p.x, y - p.y, heading);
        return std::format("right {:+.2f} forward {:+.2f} up {:.2f}", o.right, o.forward, z - p.z);
    };
    std::string out = std::format("launch point ({:.2f} {:.2f} {:.2f}): {}; player heading {:.0f} deg",
                                  origin[0], origin[1], origin[2], frame(origin[0], origin[1], origin[2]),
                                  heading * 57.29578);
    // Where on screen the ball starts: the launch point in the camera's own frame (PlayerCamera::cameraRoot, its world
    // at +0x80 in the engine's row layout, s2s/xform.h; no axis is assumed: the log gives local x y z) and, in first
    // person, the 1st-person 3D's Camera node, wrists and magic nodes in that frame too (the drawn arms: the research
    // log, 2026-12-10).
    auto* cam = RE::PlayerCamera::GetSingleton();
    auto* croot = cam ? cam->cameraRoot.get() : nullptr;
    if (croot && Readable(croot, 0xC0)) {
        const auto cw = combat::load_engine(
            reinterpret_cast<const float*>(reinterpret_cast<const std::byte*>(croot) + 0x80));
        const auto in_cam = [&](const float* t) {
            const auto l = combat::local_point(cw, {t[0], t[1], t[2]});
            return std::format("({:+.3f} {:+.3f} {:+.3f})", l[0], l[1], l[2]);
        };
        const bool first = cam->IsInFirstPerson();
        out += std::format("; camera {} ({}), launch point in its frame {}", frame(cw.t[0], cw.t[1], cw.t[2]),
                           first ? "first person" : "not first person", in_cam(origin));
        if (first) {
            for (const bool flag : {false, true}) WithPlayer3D(player, flag, [&](RE::NiAVObject* fp) {
                if (!fp || fp == Player3D()) return;
                int budget = 6000;
                Walk(fp, 0, budget, [&](RE::NiAVObject* o, int) {
                    const char* n = o->name.c_str();
                    if (!n) return;
                    const std::string_view v(n);
                    if (v != "Camera" && v != "R_Wrist" && v != "L_Wrist" && v.find("MagicNode") == std::string_view::npos)
                        return;
                    const auto* t = reinterpret_cast<const float*>(reinterpret_cast<const std::byte*>(o) + 0xB0);
                    out += std::format("; 1st-person '{}' {}", n, in_cam(t));
                });
            });
        }
    }
    auto* root = Player3D();
    if (!root) return out + "; no 3rd-person 3D";
    int budget = 6000;
    Walk(root, 0, budget, [&](RE::NiAVObject* o, int) {
        const char* n = o->name.c_str();
        if (!n) return;
        const std::string_view v(n);
        if (v.find("MagicNode") == std::string_view::npos && v != "L_Wrist" && v != "R_Wrist") return;
        const auto* t = reinterpret_cast<const float*>(reinterpret_cast<const std::byte*>(o) + 0xB0);
        out += std::format("; '{}' {}", n, frame(t[0], t[1], t[2]));
    });
    return out;
}

std::string CasterCommand(int source, int action, std::uint32_t spell_id, bool skip_checks) {
    auto* player = Player();
    if (!player) return "no player";
    if (source < 0 || source > 2) return "bad source";
    void* caster = nullptr;
    if (action == 1) {   // asking for a cast makes the caster if the actor has none yet (as the game's own callers do)
        using get_t = void* (*)(RE::Actor*, std::uint8_t);
        caster = reinterpret_cast<get_t>(REL::ID(mc::kIdGetCaster).address())(player, static_cast<std::uint8_t>(source));
    } else {
        caster = At<void*>(player, mc::kActorCasters + source * 8);
    }
    if (auto why = CheckCaster(caster, source, player); !why.empty()) return why;
    const int state = At<std::int32_t>(caster, mc::kState);
    // the caster's cached hand node (s2s/hand_cast.h refreshes_magic_node): cleared the way its own vtable +0x80 does,
    // so the next lookup picks the node in the 3D of the current view (the vtable was checked by CheckCaster)
    if (combat::refreshes_magic_node(static_cast<combat::CastAction>(action)))
        *reinterpret_cast<void**>(static_cast<std::byte*>(caster) + mc::kNodeCache) = nullptr;
    switch (action) {
        case 1: {
            auto* form = spell_id ? RE::TESForm::LookupByID(spell_id) : nullptr;
            if (!form || form->GetFormType() != RE::FormType::kSPEL) return std::format("{:08X} is not a spell", spell_id);
            std::string check = CastCheck(caster, form, player, source) + "; ";
            if (skip_checks) {   // bCastSkipChecks: the caster's own skip bit, so the rest of the cast can be seen
                *reinterpret_cast<std::uint32_t*>(static_cast<std::byte*>(caster) + mc::kFlags) |= 2u;
                check += "check skipped (flag bit 1 set); ";
            }
            using req_t = bool (*)(void*, RE::TESForm*, void*, bool);
            const bool ok = reinterpret_cast<req_t>(REL::ID(mc::kIdRequestCast).address())(caster, form, nullptr, false);
            return check + std::format("request {:08X}: {} (state {} -> {}); {}", spell_id, ok ? "accepted" : "refused",
                               state, At<std::int32_t>(caster, mc::kState), MagicNodeWhere(caster));
        }
        case 2: {
            if (state != 3) return std::format("fire skipped: state {} (not Ready)", state);
            using start_t = void (*)(void*);
            const std::string where = MagicNodeReport(caster, player);
            reinterpret_cast<start_t>(REL::ID(mc::kIdStartCast).address())(caster);
            return std::format("fire: state 3 -> {}; {}", At<std::int32_t>(caster, mc::kState), where);
        }
        case 3: {
            using stop_t = void (*)(void*, bool);
            reinterpret_cast<stop_t>(REL::ID(mc::kIdInterruptCast).address())(caster, false);
            return std::format("interrupt: state {} -> {}", state, At<std::int32_t>(caster, mc::kState));
        }
        default: return "unknown action";
    }
}

std::string DescribeArg(std::uint64_t v) {
    if (v < 0x10000) return std::format("{}", v);
    const auto* p = reinterpret_cast<const void*>(v);
    if (p == Player()) return "player";
    static const std::uintptr_t weap_vt = [] {
        auto* w = RE::TESForm::LookupByID(0x1F4);   // UnarmedHuman, a WEAP record in Starfield.esm
        return w ? *reinterpret_cast<const std::uintptr_t*>(w) : 0;
    }();
    static const std::uintptr_t slot_vt = [] {
        auto* s = RE::TESForm::LookupByID(combat::kSlotRightHand);
        return s ? *reinterpret_cast<const std::uintptr_t*>(s) : 0;
    }();
    if (!Readable(p, 8)) return std::format("{:X}", v);
    const auto vt = *reinterpret_cast<const std::uintptr_t*>(p);
    if (weap_vt && vt == weap_vt)
        return std::format("WEAP {:08X}", static_cast<const RE::TESForm*>(p)->GetFormID());
    if (slot_vt && vt == slot_vt) return "slot " + SlotName(static_cast<const RE::BGSEquipSlot*>(p));
    const auto* q = reinterpret_cast<const void*>(vt);
    if (vt > 0x10000 && Readable(q, 8) && weap_vt && *reinterpret_cast<const std::uintptr_t*>(q) == weap_vt)
        return std::format("{:X}->WEAP {:08X}", v, static_cast<const RE::TESForm*>(q)->GetFormID());
    return std::format("{:X}", v);
}

}  // namespace s2s::sfse::game
