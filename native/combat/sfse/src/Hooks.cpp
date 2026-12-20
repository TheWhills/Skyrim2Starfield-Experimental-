#include "Hooks.h"

#include "Game.h"
#include "Plugin.h"
#include "Lock.h"

#include "s2s/controller.h"

namespace s2s::sfse::hooks {
namespace {

// ------------------------------------------------------------------------------------------------ timing
// The plugin's own time, to tell its share of a stutter: per frame (input + tick) and per animation event. Reported
// every 10 s for iPerfSeconds after the hooks are installed.
struct Perf {
    std::atomic<std::uint64_t> n{0}, total_us{0}, max_us{0};
    void add(std::chrono::steady_clock::time_point t0) {
        const auto us = static_cast<std::uint64_t>(
            std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count());
        ++n;
        total_us += us;
        auto m = max_us.load();
        while (us > m && !max_us.compare_exchange_weak(m, us)) {}
    }
    std::string take() {
        const auto count = n.exchange(0), total = total_us.exchange(0), mx = max_us.exchange(0);
        return std::format("{} calls, avg {} us, max {} us", count, count ? total / count : 0, mx);
    }
};
Perf g_perf_frame, g_perf_event;
// The time from one frame to the next (the game's whole frame, not only ours): owner's run 2026-11-24, menus felt less
// smooth with the native left weapon on. Labelled with that state, to compare on / off.
struct FrameGaps {
    std::chrono::steady_clock::time_point last{};
    std::uint64_t n = 0, total_us = 0, max_us = 0, slow = 0;   // slow: over 25 ms
    void add(std::chrono::steady_clock::time_point t) {
        if (last.time_since_epoch().count() != 0) {
            const auto us = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::microseconds>(t - last).count());
            if (us < 1'000'000) {                               // a loading screen or alt-tab: not a frame
                ++n;
                total_us += us;
                max_us = std::max(max_us, us);
                if (us > 25'000) ++slow;
            }
        }
        last = t;
    }
    std::string take() {
        const auto s = std::format("{} frames, avg {:.1f} ms, max {:.1f} ms, over 25 ms {}", n,
                                   n ? total_us / 1000.0 / static_cast<double>(n) : 0.0, max_us / 1000.0, slow);
        n = total_us = max_us = slow = 0;
        return s;
    }
};
FrameGaps g_frame_gaps;
std::chrono::steady_clock::time_point g_perf_start, g_perf_last;

// ------------------------------------------------------------------------------------------------ input
// UI's BSInputEventReceiver::PerformInputProcessing sees every input event once per frame (supported: OSF Animation
// hooks the same function for its scene controls). The hook only watches: events still reach the game unchanged.
// The vtable is read from the live UI object (its BSInputEventReceiver base, UI + 0x10 in CommonLibSF's layout), so
// no vtable index from the Address Library is needed.
using PerformInputProcessing_t = void(RE::BSInputEventReceiver*, const RE::InputEvent*);
PerformInputProcessing_t* g_input_original = nullptr;

// ThumbstickEvent is not mapped in CommonLibSF. Layout (supported: OSF Animation's in-game notes): IDEvent idCode at
// +0x30 = 0x0B left stick / 0x0C right stick, then x / y floats at +0x38 / +0x3C (-1..1).
// UNVERIFIED: y > 0 is "forward" (XInput convention). The key log shows it on the first run.
constexpr std::ptrdiff_t kStickId = 0x30, kStickX = 0x38, kStickY = 0x3C;
constexpr std::int32_t kLeftStick = 0x0B;

std::uint32_t KeyCode(const RE::ButtonEvent* e) {
    const auto id = static_cast<std::uint32_t>(e->idCode);
    switch (e->deviceType) {
        case RE::InputEvent::DeviceType::kKeyboard: return combat::key_from_vk(id);
        case RE::InputEvent::DeviceType::kMouse: return combat::key_from_mouse(id);
        case RE::InputEvent::DeviceType::kGamepad: {
            const auto code = SFSE::InputMap::GamepadMaskToKeycode(id);
            return code < SFSE::InputMap::kMaxMacros ? code : 0;
        }
        default: return 0;
    }
}

void PerformInputProcessing(RE::BSInputEventReceiver* a_this, const RE::InputEvent* a_head) {
    auto& plugin = Plugin::Get();
    const auto t0 = std::chrono::steady_clock::now();
    for (auto* e = a_head; e; e = e->next) {
        if (e->eventType == RE::InputEvent::EventType::kButton) {
            const auto* b = static_cast<const RE::ButtonEvent*>(e);
            // Skyrim's convention (IsDown: value != 0 and held 0; IsUp: value 0 and held != 0). UNVERIFIED for
            // Starfield: the key log on the first run shows value / held for presses and releases.
            const bool down = b->value != 0.0f && b->heldDownSecs == 0.0f;
            const bool up = b->value == 0.0f && b->heldDownSecs != 0.0f;
            if (!down && !up) continue;          // held repeats
            if (b->deviceType == RE::InputEvent::DeviceType::kMouse && (b->idCode == 0x800 || b->idCode == 0x900) &&
                !down)
                continue;                        // the wheel sends a zero "release" after each notch
            const auto user = std::string_view(b->strUserEvent);
            // The return value (hide this key) is acted on in ControlsInput below: UI is not where the game's
            // controls read the key (owner 2026-10-23: zeroing the event here did not stop the queued power attack).
            plugin.OnButton(KeyCode(b), down, user, static_cast<std::uint32_t>(b->deviceType), b->idCode, b->value,
                            b->heldDownSecs);
        } else if (e->eventType == RE::InputEvent::EventType::kThumbstick) {
            const auto* bytes = reinterpret_cast<const std::byte*>(e);
            if (*reinterpret_cast<const std::int32_t*>(bytes + kStickId) == kLeftStick)
                plugin.OnStick(*reinterpret_cast<const float*>(bytes + kStickX),
                               *reinterpret_cast<const float*>(bytes + kStickY));
        }
    }
    // UNVERIFIED: this runs every frame, also without input (the tick depends on it). If the log shows buffered
    // attacks or i-frames that never end, move Tick to a per-frame hook (e.g. the player's update).
    plugin.Tick();
    g_perf_frame.add(t0);
    g_frame_gaps.add(t0);
    const int secs = plugin.settings().perf_seconds;
    const auto limit = std::chrono::seconds(secs);
    if ((secs < 0 || t0 - g_perf_start < limit + std::chrono::seconds(1)) && t0 - g_perf_last >= std::chrono::seconds(10)) {
        g_perf_last = t0;
        REX::INFO("timing (the plugin's own work): per frame {}; per animation event {}; {}; game frames {} (left weapon "
                  "{}, menu {})", g_perf_frame.take(), g_perf_event.take(), game::TakeHandNodeTimes(), g_frame_gaps.take(),
                  plugin.left_weapon_on() ? "on" : "off", plugin.menu_open() ? "open" : "closed");
    }
    g_input_original(a_this, a_head);
}

// ------------------------------------------------------------------------------------------------ player controls
// PlayerControls::Manager is the game's own gameplay input receiver (attacks, movement); like UI it is a
// BSInputEventReceiver and gets the frame's events through PerformInputProcessing (slot 1). Its vtables come from the
// Address Library (RE::VTABLE::PlayerControls__Manager, 9 for its bases); which one is the BSInputEventReceiver base
// is read from the class's RTTI at run time, so a wrong guess is logged instead of patched.
// The power attack key pressed during a combo (Controller::hides_power_press), its repeats and its release are
// unlinked from the list this receiver gets, and linked back right after: the game's controls never see the press, so
// they do not queue the standing power attack; UI and everyone else still get every event.
// Supported, not verified: Fallout 4's PlayerControls is a BSInputEventReceiver that reads attacks this way.
PerformInputProcessing_t* g_controls_original = nullptr;
bool g_hiding_power_key = false;                  // a press was hidden: hide its repeats and release too
bool g_hiding_spell_key[2] = {false, false};      // a spell weapon's button press was hidden (per hand): its repeats / release too

bool HideFromControls(Plugin& plugin, const RE::InputEvent* e) {
    // While locked on, mouse look and the right stick are kept from the controls so they do not pull the camera off
    // the target between the lock's writes (owner's run 2026-10-23: the view slid away and back). Supported, not
    // verified: the controls' look handler turns the third-person camera, as Skyrim's LookHandler does.
    if (e->eventType != RE::InputEvent::EventType::kButton) {
        const auto stick = e->eventType == RE::InputEvent::EventType::kThumbstick
                               ? *reinterpret_cast<const std::int32_t*>(reinterpret_cast<const std::byte*>(e) + kStickId)
                               : 0;
        // a weapon clash holds both fighters in place: the left stick does not walk the player off
        if (stick == kLeftStick && plugin.ClashHidesMovement()) return true;
        if (!Lock::Get().BlocksLook()) return false;
        const auto type = static_cast<std::uint32_t>(e->eventType);
        return combat::hides_look_event(type, stick);
    }
    const auto* b = static_cast<const RE::ButtonEvent*>(e);
    const auto key = KeyCode(b);
    // presses and repeats only: a release always goes through, so nothing is left "down" after the clash
    if (b->value != 0.0f && plugin.ClashHidesKey(key, std::string_view(b->strUserEvent))) return true;
    // The spell weapon drawn: the attack button casts (Plugin::OnButton) and never reaches the game's attack
    if (const int h = plugin.SpellButtonHand(key, std::string_view(b->strUserEvent)); h >= 0) {
        const bool pressed = b->value != 0.0f && b->heldDownSecs == 0.0f;
        if (pressed) g_hiding_spell_key[h] = plugin.SpellWeaponDrawn(h);
        const bool hide = g_hiding_spell_key[h];
        if (b->value == 0.0f) g_hiding_spell_key[h] = false;   // released
        if (hide) return true;
    }
    if (key == 0 || key != plugin.PowerKey()) return false;
    const bool down = b->value != 0.0f && b->heldDownSecs == 0.0f;
    if (down) g_hiding_power_key = plugin.HidesPowerPress(key);
    const bool hide = g_hiding_power_key;
    if (b->value == 0.0f) g_hiding_power_key = false;          // released
    return hide;
}

void ControlsInput(RE::BSInputEventReceiver* a_this, const RE::InputEvent* a_head) {
    auto& plugin = Plugin::Get();
    const RE::InputEvent* head = a_head;
    std::vector<std::pair<RE::InputEvent*, RE::InputEvent*>> relink;     // (event, its original next)
    RE::InputEvent* prev = nullptr;
    for (auto* e = a_head; e; e = e->next) {
        if (HideFromControls(plugin, e)) {
            if (prev) {
                relink.emplace_back(prev, prev->next);
                prev->next = e->next;
            } else {
                head = e->next;
            }
            if (e->eventType == RE::InputEvent::EventType::kButton) plugin.NoteHiddenKey();
        } else {
            prev = const_cast<RE::InputEvent*>(e);
        }
    }
    g_controls_original(a_this, head);
    for (auto it = relink.rbegin(); it != relink.rend(); ++it) it->first->next = it->second;
}

void InstallControls() {
    std::vector<std::uintptr_t> vtables;
    for (const auto& id : RE::VTABLE::PlayerControls__Manager) vtables.push_back(id.address());
    auto found = combat::rtti_base_vtable(vtables, ".?AVBSInputEventReceiver@@",
                                          [](const void* p, std::size_t n) { return game::Readable(p, n); });
    if (!found) {
        REX::WARN("player controls: no BSInputEventReceiver vtable found in PlayerControls::Manager's RTTI: the power "
                  "attack key mid-combo still reaches the game (it may play its standing power attack afterwards)");
        return;
    }
    REL::Relocation<std::uintptr_t> vtbl{found->vtable};
    g_controls_original = reinterpret_cast<PerformInputProcessing_t*>(vtbl.write_vfunc(1, &ControlsInput));
    REX::INFO("player controls: input receiver hooked ({} vtable {} of {}, {:X})", found->complete_class, found->index,
              vtables.size(), found->vtable);
}

// ------------------------------------------------------------------------------------------------ safe reads
bool Readable(const void* a_ptr, std::size_t a_len) { return game::Readable(a_ptr, a_len); }

// The BSFixedString at a_addr: nullopt when anything on the way is unreadable or not printable text, "" for an empty
// string (null entry).
std::optional<std::string> SafeText(std::uintptr_t a_addr) {
    return combat::pool_string_at(a_addr, [](const void* p, std::size_t n) { return Readable(p, n); });
}

// A BSFixedString at a_addr, or "" when anything on the way is not readable or not printable text.
std::string SafeFixedString(std::uintptr_t a_addr) { return SafeText(a_addr).value_or(std::string()); }

// ------------------------------------------------------------------------------------------------ animation events
// The player is a BSTEventSink<BSAnimationGraphEvent> (TESObjectREFR base at +0x50 in CommonLibSF's layout); its graph
// calls ProcessEvent (vtable slot 1) for every clip / graph event. Patching that vtable from the live player object
// affects only the player's class. BSAnimationGraphEvent is not mapped in CommonLibSF.
// The layout is found at run time (Probe below): Skyrim's (holder, tag, payload) did not hold in Starfield.

using Sink = RE::BSTEventSink<RE::BSAnimationGraphEvent>;
using ProcessEvent_t = RE::BSEventNotifyControl(Sink*, const RE::BSAnimationGraphEvent&,
                                                RE::BSTEventSource<RE::BSAnimationGraphEvent>*);
ProcessEvent_t* g_event_original = nullptr;
constexpr std::ptrdiff_t kAnimSinkOffset = 0x50;

std::string_view View(const RE::BSFixedString& s) {
    const char* p = s.c_str();
    return p ? std::string_view(p) : std::string_view();
}

// Layout probe (owner's first run, 2026-10-21: Skyrim's holder / tag / payload order did not hold, the first field was
// not the player). Only PlayerCharacter's vtable is patched, so every event here is the player's. For the first events
// each 8-byte slot is classified with memory checks (Self / name / empty string / other) and logged; the core's
// LayoutProbe settles on the tag and payload slots once 3 events in a row agree, then events are read from there.
constexpr int kProbeSlots = 8, kProbeLogged = 8;
std::mutex g_probe_lock;
combat::LayoutProbe g_probe;
int g_probe_count = 0;
std::atomic_int g_state{0};                       // 0 probing, 1 found, -1 given up
std::atomic<std::ptrdiff_t> g_tag_off{-1}, g_payload_off{-1};

void Probe(std::uintptr_t ev, const void* self, const void* as_holder) {
    std::lock_guard lock(g_probe_lock);
    if (g_state.load() != 0) return;
    std::vector<combat::LayoutProbe::Slot> slots;
    std::string line;
    const bool readable = Readable(reinterpret_cast<const void*>(ev), kProbeSlots * 8);
    for (int i = 0; readable && i < kProbeSlots; ++i) {
        const auto addr = ev + static_cast<std::uintptr_t>(i) * 8;
        const auto value = *reinterpret_cast<const std::uintptr_t*>(addr);
        using S = combat::LayoutProbe::Slot;
        S kind = S::Other;
        std::string shown = std::format("{:X}", value);
        if (value && (reinterpret_cast<const void*>(value) == self || reinterpret_cast<const void*>(value) == as_holder)) {
            kind = S::Self;
            shown = "SELF";
        } else if (auto text = SafeText(addr)) {
            kind = text->empty() ? S::EmptyText : S::Text;
            shown = "'" + *text + "'";
        }
        slots.push_back(kind);
        line += std::format(" +{:02X}={}", i * 8, shown);
    }
    if (g_probe_count++ < kProbeLogged) REX::INFO("anim probe:{}", readable ? line : std::string(" event not readable"));
    switch (g_probe.feed(slots)) {
        case combat::LayoutProbe::State::Found:
            g_tag_off = g_probe.tag() * 8;
            g_payload_off = g_probe.payload() < 0 ? -1 : g_probe.payload() * 8;
            g_state = 1;
            REX::INFO("animation event layout found: tag +{:02X}, payload {}, holder {}", g_tag_off.load(),
                      g_probe.payload() < 0 ? std::string("none") : std::format("+{:02X}", g_payload_off.load()),
                      g_probe.holder() < 0 ? std::string("not seen") : std::format("+{:02X}", g_probe.holder() * 8));
            break;
        case combat::LayoutProbe::State::Failed:
            g_state = -1;
            Plugin::Get().DisableAnimEvents("no consistent event name slot in the first events: BSAnimationGraphEvent "
                                            "layout unknown (the 'anim probe' lines show what was there)");
            break;
        default: break;
    }
}

RE::BSEventNotifyControl ProcessEvent(Sink* a_this, const RE::BSAnimationGraphEvent& a_event,
                                      RE::BSTEventSource<RE::BSAnimationGraphEvent>* a_source) {
    const auto ev = reinterpret_cast<std::uintptr_t>(&a_event);
    const int state = g_state.load();
    if (state == 0) {
        const auto* self = reinterpret_cast<const RE::TESObjectREFR*>(reinterpret_cast<std::uintptr_t>(a_this) -
                                                                      kAnimSinkOffset);
        // the holder may be stored as the player or as its IAnimationGraphManagerHolder base (+0x60): both count
        const auto* as_holder = static_cast<const void*>(static_cast<const RE::IAnimationGraphManagerHolder*>(self));
        Probe(ev, self, as_holder);
    } else if (state == 1) {
        // Plain reads: both slots held real strings in every event of the owner's runs. The checked reads (VirtualQuery
        // on the animation threads, several per event) were the likely cause of the stutter in the second run.
        const auto t0 = std::chrono::steady_clock::now();
        const auto tag = View(*reinterpret_cast<const RE::BSFixedString*>(ev + g_tag_off.load()));
        const auto poff = g_payload_off.load();
        const auto payload = poff < 0 ? std::string_view() : View(*reinterpret_cast<const RE::BSFixedString*>(ev + poff));
        if (!tag.empty()) Plugin::Get().OnAnimEvent(tag, payload);
        g_perf_event.add(t0);
    }
    return g_event_original(a_this, a_event, a_source);
}

// ------------------------------------------------------------------------------------------------ hits
// BGSAttackData is not mapped in CommonLibSF. Fallout 4's layout (NiRefObject 0x10, then BSFixedString event) is the
// UNVERIFIED guess: the attack event name (MeleeAttackStart / MeleeAttackPowerStart ...) tells normal from power
// attacks. Read with SafeFixedString, so a wrong guess only logs an empty name.
constexpr std::ptrdiff_t kAttackDataEvent = 0x10;

int g_any_hits_logged = 0;

// The TESHitEvent layout is not CommonLibSF's on 1.16 (owner's run 2026-10-25: target / cause at +F0 / +F8 read null
// on every event). Until it is known, each event's first 0x140 bytes are searched: 8-byte slots pointing at objects
// whose RTTI class is an actor (Actor / PlayerCharacter), in order, and 4-byte slots that resolve as reference handles
// to actors. The first actor found is taken as the target and the next as the attacker (CommonLibSF's order:
// HitData's aggressor handle comes before its target handle, the event's target pointer before its cause), and the
// first events are logged slot by slot to fix the layout.
struct ActorSlot { std::ptrdiff_t offset; bool handle; RE::Actor* actor; };

std::vector<ActorSlot> ActorSlots(const void* event, std::size_t span) {
    std::vector<ActorSlot> out;
    const auto base = reinterpret_cast<std::uintptr_t>(event);
    if (!game::Readable(event, span)) return out;
    auto readable = [](const void* p, std::size_t n) { return game::Readable(p, n); };
    for (std::size_t off = 0; off + 8 <= span; off += 8) {
        std::uintptr_t v = 0;
        std::memcpy(&v, reinterpret_cast<const void*>(base + off), 8);
        if (v < 0x10000 || (v & 7) || !game::Readable(reinterpret_cast<const void*>(v), 8)) continue;
        std::uintptr_t vt = 0;
        std::memcpy(&vt, reinterpret_cast<const void*>(v), 8);
        const auto cls = combat::rtti_class_name(vt, readable);
        if (cls == ".?AVActor@@" || cls == ".?AVPlayerCharacter@@")
            out.push_back({static_cast<std::ptrdiff_t>(off), false, reinterpret_cast<RE::Actor*>(v)});
    }
    for (std::size_t off = 0; off + 4 <= span; off += 4) {
        std::uint32_t raw = 0;
        std::memcpy(&raw, reinterpret_cast<const void*>(base + off), 4);
        if (raw == 0 || raw == 0xFFFFFFFFu) continue;
        RE::BSPointerHandle<RE::Actor> h;
        std::memcpy(&h, &raw, 4);
        auto ptr = h.get();
        auto* a = ptr.get();
        if (a && static_cast<RE::TESObjectREFR*>(a)->IsActor())
            out.push_back({static_cast<std::ptrdiff_t>(off), true, a});
    }
    return out;
}

class HitSink : public RE::BSTEventSink<RE::TESHitEvent> {
public:
    RE::BSEventNotifyControl ProcessEvent(const RE::TESHitEvent& a_event,
                                          RE::BSTEventSource<RE::TESHitEvent>*) override {
        auto* player = game::Player();
        if (!player) return RE::BSEventNotifyControl::kContinue;
        RE::Actor* target = nullptr;
        RE::Actor* cause = nullptr;
        if (auto* t = a_event.target.get()) {                         // CommonLibSF's layout, if it ever matches
            target = t->IsActor() ? static_cast<RE::Actor*>(t) : nullptr;
            auto* c = a_event.cause.get();
            cause = c && c->IsActor() ? static_cast<RE::Actor*>(c) : nullptr;
        } else {
            // 1.16's layout (combat::hit_handles): the hit data's aggressor / target handles
            auto resolve = [](std::uint32_t raw) -> RE::Actor* {
                if (raw == 0 || raw == 0xFFFFFFFFu) return nullptr;
                RE::BSPointerHandle<RE::Actor> h;
                std::memcpy(&h, &raw, 4);
                auto ptr = h.get();
                auto* a = ptr.get();
                return a && static_cast<RE::TESObjectREFR*>(a)->IsActor() ? a : nullptr;
            };
            const auto hh = combat::hit_handles(&a_event);
            target = resolve(hh.target);
            cause = resolve(hh.aggressor);
        }
        if (!target && g_any_hits_logged < 6) {                       // the layout moved again: show the slots
            const auto slots = ActorSlots(&a_event, 0x140);
            std::vector<RE::Actor*> pointers;
            for (const auto& sl : slots)
                if (!sl.handle && std::find(pointers.begin(), pointers.end(), sl.actor) == pointers.end())
                    pointers.push_back(sl.actor);
            {
                ++g_any_hits_logged;
                std::string list;
                for (const auto& sl : slots)
                    list += std::format(" +{:03X}{}={:08X}{}", sl.offset, sl.handle ? "(handle)" : "",
                                        sl.actor->GetFormID(), sl.actor == player ? "(player)" : "");
                REX::INFO("hit event slots:{} -> target {:08X}, attacker {:08X}", list.empty() ? std::string(" none") : list,
                          target ? target->GetFormID() : 0, cause ? cause->GetFormID() : 0);
            }
        }
        if (target != player) {
            if (cause == player && target) Plugin::Get().OnPlayerHit(target->GetFormID());   // bForceClashOnHit
            return RE::BSEventNotifyControl::kContinue;
        }
        const auto attack = a_event.hitData.attackData;
        const std::string event = attack ? SafeFixedString(static_cast<std::uintptr_t>(attack) + kAttackDataEvent) : "";
        Plugin::Get().OnHit(event, cause ? cause->GetFormID() : 0, a_event.sourceFormID);
        return RE::BSEventNotifyControl::kContinue;
    }
};
HitSink g_hit_sink;

// TESHitEvent::GetEventSource has no Address Library ID on 1.16, but the source's class vtable does
// (RE::VTABLE::BSTEventSource_TESHitEvent_): the source is a static object in the game's writable data, so the image's
// writable pages are searched for that vtable (once, at load; supported, not verified: the log names what was found).
// Each object found gets the sink through BSTEventSource::RegisterSink (mapped).
void RegisterHitSinkByVtable() {
    const auto vtable = RE::VTABLE::BSTEventSource_TESHitEvent_[0].address();
    const auto base = reinterpret_cast<std::uintptr_t>(REX::W32::GetModuleHandleW(nullptr));
    std::vector<std::uintptr_t> found;
    std::size_t scanned = 0;
    const auto t0 = std::chrono::steady_clock::now();
    for (std::uintptr_t at = base;;) {
        REX::W32::MEMORY_BASIC_INFORMATION mbi{};
        if (!REX::W32::VirtualQuery(reinterpret_cast<void*>(at), &mbi, sizeof(mbi))) break;
        if (reinterpret_cast<std::uintptr_t>(mbi.allocationBase) != base) break;      // past the game's image
        const auto start = reinterpret_cast<std::uintptr_t>(mbi.baseAddress);
        const bool writable = mbi.state == REX::W32::MEM_COMMIT &&
                              (mbi.protect & (REX::W32::PAGE_READWRITE | REX::W32::PAGE_WRITECOPY)) &&
                              !(mbi.protect & (REX::W32::PAGE_NOACCESS | 0x100u));
        if (writable) {
            auto part = combat::find_vtable_objects(start, mbi.regionSize, vtable,
                                                    [](const void* p, std::size_t n) { return game::Readable(p, n); });
            found.insert(found.end(), part.begin(), part.end());
            scanned += mbi.regionSize;
        }
        at = start + mbi.regionSize;
    }
    const auto ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    if (found.empty()) {
        REX::WARN("hit events: no TESHitEvent source found ({} MB of the game's data searched in {:.0f} ms): hit "
                  "handling (block hits, parries) off", scanned >> 20, ms);
        return;
    }
    for (auto a : found) reinterpret_cast<RE::BSTEventSource<RE::TESHitEvent>*>(a)->RegisterSink(&g_hit_sink);
    REX::INFO("hit events: {} TESHitEvent source(s) found by vtable at {} ({} MB searched in {:.0f} ms); sink registered",
              found.size(), [&] {
                  std::string s;
                  for (auto a : found) s += std::format("{}+{:X}", s.empty() ? "" : ", ", a - base);
                  return s;
              }(), scanned >> 20, ms);
}

// Menu open / close (CommonLibSF maps MenuOpenCloseEvent: name, opening): input gating in Plugin::OnButton.
class MenuSink : public RE::BSTEventSink<RE::MenuOpenCloseEvent> {
public:
    RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent& a_event,
                                          RE::BSTEventSource<RE::MenuOpenCloseEvent>*) override {
        Plugin::Get().OnMenu(View(a_event.menuName), a_event.opening);
        return RE::BSEventNotifyControl::kContinue;
    }
};
MenuSink g_menu_sink;

// ------------------------------------------------------------------------------------------------ weapon attach log
// bLogWeaponAttach (owner's question 2026-11-24: why does a left weapon need a re-equip after a load, when a normal
// weapon does not?). Logs the player's calls of the draw / sheathe path (docs/re/findings.md section 3): the animation
// handlers WeaponAttachHandler / WeaponDetachHandler (slot 1 of vtables 453937 / 453939) and the Actor virtuals
// AttachWeapon / DetachWeapon (slots 232 / 233 = 0xE8 / 0xE9, on the player's own vtable). Only watches: every call
// goes to the original first, with all its arguments. The exact signatures are not known, so six integer arguments
// are passed through (four registers and two stack slots; extra ones are ignored by the original) and the original's
// rax is returned; nothing is logged before the call, so the float registers reach it untouched.
using Pass6 = std::uint64_t(std::uint64_t, std::uint64_t, std::uint64_t, std::uint64_t, std::uint64_t, std::uint64_t);
Pass6* g_attach_original[4] = {};
constexpr const char* kAttachNames[4] = {"AttachWeapon vE8", "DetachWeapon vE9", "WeaponAttachHandler",
                                         "WeaponDetachHandler"};
std::atomic_int g_attach_logged{0};

template <int K>
std::uint64_t AttachLogged(std::uint64_t a, std::uint64_t b, std::uint64_t c, std::uint64_t d, std::uint64_t e,
                           std::uint64_t f) {
    const auto r = g_attach_original[K](a, b, c, d, e, f);
    // the virtuals: this = the player (its own vtable); the handlers are shared by all actors: the actor is argument 2
    const auto* player = game::Player();
    const bool mine = K < 2 || reinterpret_cast<const void*>(b) == player;
    if (mine && g_attach_logged.fetch_add(1) < 600)
        REX::INFO("attach log: {} ({}, {}, {}, {}) -> {:X} at {:.3f} s, thread {}", kAttachNames[K], game::DescribeArg(b),
                  game::DescribeArg(c), game::DescribeArg(d), game::DescribeArg(e), r, game::Now(),
                  REX::W32::GetCurrentThreadId());
    return r;
}

void InstallAttachLog(RE::PlayerCharacter* player) {
    const auto base = reinterpret_cast<std::uintptr_t>(REX::W32::GetModuleHandleW(nullptr));   // Starfield.exe
    REL::Relocation<std::uintptr_t> pc_vtbl{*reinterpret_cast<std::uintptr_t*>(player)};
    g_attach_original[0] = reinterpret_cast<Pass6*>(pc_vtbl.write_vfunc(0xE8, &AttachLogged<0>));
    g_attach_original[1] = reinterpret_cast<Pass6*>(pc_vtbl.write_vfunc(0xE9, &AttachLogged<1>));
    REL::Relocation<std::uintptr_t> attach_vtbl{REL::ID(453937)}, detach_vtbl{REL::ID(453939)};
    g_attach_original[2] = reinterpret_cast<Pass6*>(attach_vtbl.write_vfunc(1, &AttachLogged<2>));
    g_attach_original[3] = reinterpret_cast<Pass6*>(detach_vtbl.write_vfunc(1, &AttachLogged<3>));
    // findings.md: vE8 0x140b41240, attach handler vtable 0x144cc5068 -> 0x141aebca0, detach 0x144cc5080 -> 0x141aebd20
    auto rva = [base](auto v) { return static_cast<std::uintptr_t>(reinterpret_cast<std::uintptr_t>(v)) - base; };
    REX::INFO("attach log: on. player vtable +{:X}: vE8 +{:X}, vE9 +{:X}; attach handler vtable +{:X} -> +{:X}, detach "
              "handler vtable +{:X} -> +{:X}", pc_vtbl.address() - base, rva(g_attach_original[0]),
              rva(g_attach_original[1]), attach_vtbl.address() - base, rva(g_attach_original[2]),
              detach_vtbl.address() - base, rva(g_attach_original[3]));
}

// A hand cast's "Cast Action" (ActorMagicCaster vtable slot 5, +0x28: 0x141744ff0, ID 96375), run when a hand starts
// charging: it sends the hand's ActionLeftAttack / ActionRightAttack (default objects 33 / 37, table 0x1459188a0) to
// the actor's graph and, when the graph takes it, goes to Ready (0x1417572e0, ID 96609); when the graph does not, the
// cast is dropped. Starfield's melee graph answers those actions with its block (left) and attack (right): the owner's
// run 2026-12-08 ("a punching animation on numpad 3 and a block on numpad 1"). bCastNoHandAction: for the player's
// two hands the same Ready step without the action (what the original does on success), so no melee move plays and
// no cast is dropped; the casting animation comes from us later. Every other caster runs the original.
using CastAction_t = std::uint64_t(void*);
CastAction_t* g_cast_action_original = nullptr;
std::atomic_int g_cast_action_logged{0};

std::uint64_t CastActionNoAnimation(void* caster) {
    auto* b = static_cast<std::byte*>(caster);
    const void* actor = *reinterpret_cast<void**>(b + 0x1C0);
    const auto source = *reinterpret_cast<std::uint8_t*>(b + 0x254);
    const void* spell = *reinterpret_cast<void**>(b + 0x128);
    if (actor != game::Player() || source > 1 || !spell) return g_cast_action_original(caster);
    *reinterpret_cast<std::uint32_t*>(b + 0x250) = 0;   // as the original before its action
    *reinterpret_cast<std::uint32_t*>(b + 0x140) = 0;   // and after it, on success
    *reinterpret_cast<std::uint32_t*>(b + 0x134) = 0;
    reinterpret_cast<void (*)(void*)>(REL::ID(96609).address())(caster);   // Start Ready
    if (g_cast_action_logged.fetch_add(1) < 20)
        REX::INFO("casting: {} hand's cast action skipped (no ActionLeft/RightAttack to the graph): state {}",
                  source ? "right" : "left", *reinterpret_cast<std::int32_t*>(b + 0x130));
    return 1;
}

void InstallCastAction() {
    REL::Relocation<std::uintptr_t> vtbl{REL::ID(448530)};   // ActorMagicCaster
    const auto want = REL::ID(96375).address();
    const auto have = *reinterpret_cast<const std::uintptr_t*>(vtbl.address() + 5 * 8);
    if (have != want) {
        REX::WARN("casting: ActorMagicCaster slot 5 is {:X}, not the cast action {:X}: hand actions left as they are",
                  have, want);
        return;
    }
    g_cast_action_original = reinterpret_cast<CastAction_t*>(vtbl.write_vfunc(5, &CastActionNoAnimation));
    REX::INFO("casting: the player's hand casts send no ActionLeft/RightAttack (bCastNoHandAction)");
}

// The caster's hand node lookup (ActorMagicCaster vtable slot 15, +0x78: 0x1417455d0, which caches its answer at
// +0x1C8). s2s/hand_cast.h use_third_person_node: for the player's two hand casters, with the camera not in first
// person, a node outside the 3rd-person 3D (the 1st-person skeleton's, which sits by the other hand in third person)
// is replaced by the same hand's node in the 3rd-person 3D, cached as the game caches its own.
using MagicNode_t = RE::NiAVObject*(void*);
MagicNode_t* g_magic_node_original = nullptr;
std::atomic_int g_magic_node_logged{0};
std::atomic_int g_magic_node_seen{0};

RE::NiAVObject* MagicNodeThirdPerson(void* caster) {
    auto* node = g_magic_node_original(caster);
    auto* b = static_cast<std::byte*>(caster);
    const void* actor = *reinterpret_cast<void**>(b + 0x1C0);
    const int source = *reinterpret_cast<std::uint8_t*>(b + 0x254);
    const bool player = actor && actor == game::Player();
    if (!player || source > 1) return node;
    const bool first = game::PlayerInFirstPerson();
    const bool in3p = node && game::InPlayer3D(node);
    if (g_magic_node_seen.fetch_add(1) < 40)
        REX::INFO("casting: {} hand's node lookup (first person {}): {}", source ? "right" : "left", first,
                  game::NodeLookupReport(node));
    if (!combat::use_third_person_node(player, source, first, in3p)) return node;
    auto* fixed = game::PlayerNodeNamed(source ? "NPC R MagicNode [RMag]" : "NPC L MagicNode [LMag]");
    if (g_magic_node_logged.fetch_add(1) < 40)
        REX::INFO("casting: {} hand's node lookup gave {} outside the 3rd-person 3D in third person: {}",
                  source ? "right" : "left", node ? "a node" : "none",
                  fixed ? "the 3rd-person node used instead" : "no 3rd-person node to use, left as it was");
    if (!fixed) return node;
    *reinterpret_cast<RE::NiAVObject**>(b + 0x1C8) = fixed;
    return fixed;
}

void InstallMagicNode() {
    REL::Relocation<std::uintptr_t> vtbl{REL::ID(448530)};   // ActorMagicCaster
    const auto want = REL::Offset(0x17455d0).address();
    const auto have = *reinterpret_cast<const std::uintptr_t*>(vtbl.address() + 15 * 8);
    if (have != want) {
        REX::WARN("casting: ActorMagicCaster slot 15 is {:X}, not the node lookup {:X}: hand nodes left as they are",
                  have, want);
        return;
    }
    g_magic_node_original = reinterpret_cast<MagicNode_t*>(vtbl.write_vfunc(15, &MagicNodeThirdPerson));
    REX::INFO("casting: the player's hand casts launch from the 3rd-person hand nodes when not in first person");
}

// Where a magic projectile really starts (research log 2026-12-10, games 5-9): the caster's projectile cast
// (0x14175db40) builds the launch data from the hand node's world position (0x1402d0620: origin x, y, z first) and
// calls the projectile launch 0x141b3bd50 (handle out, launch data, flag) at 0x14175df17. That one call is routed
// through LaunchLogged, which logs the origin next to the player's hand nodes (game::LaunchReport) and goes on. Hooked
// by offset in Starfield 1.16.244 (no Address Library ID at hand), only when the bytes there are that call.
using Launch_t = std::uint64_t(void*, void*, std::uint64_t);
Launch_t* g_launch_original = nullptr;
std::atomic_int g_launch_logged{0};

std::uint64_t LaunchLogged(void* handle_out, void* data, std::uint64_t flag) {
    if (data && g_launch_logged.load() < 60) {
        if (const auto r = game::LaunchReport(static_cast<const float*>(data)); !r.empty()) {
            ++g_launch_logged;
            REX::INFO("casting: {}", r);
        }
    }
    return g_launch_original(handle_out, data, flag);
}

void InstallLaunchLog() {
    const auto site = REL::Offset(0x175df17).address();
    const auto want = REL::Offset(0x1b3bd50).address();
    const auto* b = reinterpret_cast<const std::uint8_t*>(site);
    std::int32_t rel = 0;
    std::memcpy(&rel, b + 1, 4);
    if (b[0] != 0xE8 || site + 5 + rel != want) {
        REX::WARN("casting: no projectile launch call at +175DF17 (not this game version?): launch log off");
        return;
    }
    g_launch_original = reinterpret_cast<Launch_t*>(REL::GetTrampoline().write_call<5>(site, &LaunchLogged));
    REX::INFO("casting: projectile launch points logged (up to 60, within 4 m of the player)");
}

// The projectile cast 0x14175db40 (caster, ..., float* origin, ...): s2s/hand_cast.h hand_launch.
// Both of its callers are wrapped: the hand cast 0x141758740 (call at +1759FEF) and the aimed cast 0x14175d170 (call
// at +175DAF5), which aims from a node the caster's lookup never picks (game 12). For the player's hand casters in
// third person the origin is set to that hand's MagicNode in the 3rd-person 3D before the projectile is built; in
// first person to the node the caster's lookup finds in the 1st-person 3D.
// Arguments 5-9 are stack slots, passed through as 64-bit values whatever they hold.
using ProjectileCast_t = std::uint8_t(void*, void*, void*, void*, float*, std::uint64_t, std::uint64_t, std::uint64_t,
                                      void*);
ProjectileCast_t* g_projectile_cast_original[2] = {};
std::atomic_int g_projectile_cast_logged{0};
constexpr const char* kProjectileCastSite[2] = {"the hand cast", "the aimed cast"};

void LaunchFromHand(int site, void* caster, float* origin) {
    if (!caster || !origin || !game::Readable(caster, 0x260)) return;
    auto* b = static_cast<std::byte*>(caster);
    if (*reinterpret_cast<std::uintptr_t*>(b) != REL::ID(448530).address()) return;   // ActorMagicCaster
    const bool player = *reinterpret_cast<void**>(b + 0x1C0) == game::Player();
    if (!player) return;
    const int source = *reinterpret_cast<std::uint8_t*>(b + 0x254);
    const bool first = game::PlayerInFirstPerson();
    const bool log = g_projectile_cast_logged.fetch_add(1) < 40;
    const std::string was = log ? game::PlayerFrame(origin) : std::string();
    const auto how = combat::hand_launch(player, source, first);
    if (how == combat::HandLaunch::Leave) {
        if (log)
            REX::INFO("casting: projectile cast via {}, source {}, first person {}: origin left at {}",
                      kProjectileCastSite[site], source, first, was);
        return;
    }
    const char* name = combat::hand_magic_node(source);
    RE::NiAVObject* node = nullptr;
    const char* view = "3rd-person";
    if (how == combat::HandLaunch::ThirdPersonNode) {
        node = game::PlayerNodeNamed(name);
    } else {
        // the caster's own lookup (vtable slot 15) in the view's 3D, its cache cleared first as its slot 16 does, so a
        // node found in third person is not reused; a node in the 3rd-person 3D is not used in first person
        view = "1st-person";
        *reinterpret_cast<void**>(b + 0x1C8) = nullptr;
        const auto* vt = *reinterpret_cast<const std::uintptr_t* const*>(b);
        node = reinterpret_cast<RE::NiAVObject* (*)(void*)>(vt[15])(caster);
        if (node && game::InPlayer3D(node)) node = nullptr;
    }
    if (!node || !game::Readable(node, 0xC0)) {
        if (log) REX::INFO("casting: projectile cast via {}: no '{}' in the {} 3D, origin left at {}",
                           kProjectileCastSite[site], name, view, was);
        return;
    }
    std::memcpy(origin, reinterpret_cast<const std::byte*>(node) + 0xB0, 3 * sizeof(float));
    if (log)
        REX::INFO("casting: projectile cast via {}, {} hand: origin moved from {} to the {} '{}' at {}",
                  kProjectileCastSite[site], source ? "right" : "left", was, view, name, game::PlayerFrame(origin));
}

template <int Site>
std::uint8_t ProjectileCastFromHand(void* caster, void* a2, void* a3, void* a4, float* origin, std::uint64_t a6,
                                    std::uint64_t a7, std::uint64_t a8, void* a9) {
    LaunchFromHand(Site, caster, origin);
    return g_projectile_cast_original[Site](caster, a2, a3, a4, origin, a6, a7, a8, a9);
}

void InstallLaunchFromHand() {
    const auto want = REL::Offset(0x175db40).address();
    const std::uintptr_t sites[2] = {REL::Offset(0x1759fef).address(), REL::Offset(0x175daf5).address()};
    for (const auto site : sites) {
        const auto* b = reinterpret_cast<const std::uint8_t*>(site);
        std::int32_t rel = 0;
        std::memcpy(&rel, b + 1, 4);
        if (b[0] != 0xE8 || site + 5 + rel != want) {
            REX::WARN("casting: no projectile cast call at {:X} (not this game version?): hand launch points left as "
                      "they are", site);
            return;
        }
    }
    auto& t = REL::GetTrampoline();
    g_projectile_cast_original[0] = reinterpret_cast<ProjectileCast_t*>(t.write_call<5>(sites[0], &ProjectileCastFromHand<0>));
    g_projectile_cast_original[1] = reinterpret_cast<ProjectileCast_t*>(t.write_call<5>(sites[1], &ProjectileCastFromHand<1>));
    REX::INFO("casting: the player's hand casts launch from the hand nodes of the view, 1st or 3rd person (both cast paths)");
}

// The player's camera alignment 0x1412c8d30 (controls, source, bool align, float out[]), called only from the
// movement handler 0x1412c5e60 at +12C629E (Ghidra, Starfield 1.16.244). For the player the caller always asks to
// align, so out[6], the camera's yaw for this frame, turns the character: the body follows the camera even mid-swing
// (Allow Rotation does not take part). Its one exception is a "Turn Animation" clip with the graph variable
// LockAlignementToCameraDuringTurnAnimation false. While a melee attack plays, out[6] is scaled by
// fAttackTurnScale (0 = the character keeps the animation's facing, as in Skyrim). docs/re/camera-alignment.md.
using Align_t = void(void*, void*, std::uint8_t, float*);
Align_t* g_align_original = nullptr;
std::atomic_int g_align_logged{0};

void AlignDuringAttacks(void* controls, void* source, std::uint8_t align, float* out) {
    g_align_original(controls, source, align, out);
    if (!out) return;
    const float k = Plugin::Get().AttackTurnScale();
    if (k >= 1.0f) return;
    if (g_align_logged.load() < 40 && (out[6] != 0.0f || g_align_logged.load() < 10)) {
        ++g_align_logged;
        REX::INFO("attack turn: alignment call, out[6] {:.4f} scaled by {} (align asked {})", out[6], k, align);
    }
    out[6] *= k;
}

void InstallAttackTurn() {
    const auto site = REL::Offset(0x12c629e).address();
    const auto want = REL::Offset(0x12c8d30).address();
    const auto* b = reinterpret_cast<const std::uint8_t*>(site);
    std::int32_t rel = 0;
    std::memcpy(&rel, b + 1, 4);
    if (b[0] != 0xE8 || site + 5 + rel != want) {
        REX::WARN("attack turn: no camera alignment call at +12C629E (not this game version?): fAttackTurnScale off");
        return;
    }
    g_align_original = reinterpret_cast<Align_t*>(REL::GetTrampoline().write_call<5>(site, &AlignDuringAttacks));
    REX::INFO("attack turn: the character takes {} of the camera's turn while a melee attack plays",
              Plugin::Get().settings().attack_turn_scale);
}

}  // namespace

bool Install() {
    static bool installed = false;
    if (installed) return true;

    auto* ui = RE::UI::GetSingleton();
    auto* player = game::Player();
    if (!ui || !player) {
        REX::ERROR("hooks: UI {} / player {} not ready", static_cast<void*>(ui), static_cast<void*>(player));
        return false;
    }

    auto* receiver = static_cast<RE::BSInputEventReceiver*>(ui);
    REL::Relocation<std::uintptr_t> input_vtbl{*reinterpret_cast<std::uintptr_t*>(receiver)};
    g_input_original = reinterpret_cast<PerformInputProcessing_t*>(input_vtbl.write_vfunc(1, &PerformInputProcessing));

    auto* sink = reinterpret_cast<Sink*>(reinterpret_cast<std::uintptr_t>(player) + kAnimSinkOffset);
    REL::Relocation<std::uintptr_t> sink_vtbl{*reinterpret_cast<std::uintptr_t*>(sink)};
    g_event_original = reinterpret_cast<ProcessEvent_t*>(sink_vtbl.write_vfunc(1, &ProcessEvent));

    InstallControls();
    if (Plugin::Get().settings().log_weapon_attach) InstallAttachLog(player);
    if (Plugin::Get().settings().cast_probe && Plugin::Get().settings().cast_no_hand_action) InstallCastAction();
    const bool attack_turn = Plugin::Get().settings().attack_turn_scale < 1.0f;
    if (Plugin::Get().settings().cast_probe || attack_turn) REL::GetTrampoline().create(128);   // the call patches below
    if (attack_turn) InstallAttackTurn();
    if (Plugin::Get().settings().cast_probe) InstallLaunchLog();
    if (Plugin::Get().settings().cast_probe) InstallLaunchFromHand();
    if (Plugin::Get().settings().cast_probe) InstallMagicNode();

    ui->RegisterSink<RE::MenuOpenCloseEvent>(&g_menu_sink);
    // CommonLibSF (9d090c4, its latest as of 2026-10-21) has no Address Library ID for this on Starfield 1.16: ID 0, and
    // calling it stops the game with "Failed to find offset for Address Library ID ... Invalid ID: 0" (owner's first run).
    if constexpr (RE::ID::TESHitEvent::GetEventSource.id() != 0) {
        if (auto* hits = RE::TESHitEvent::GetEventSource()) hits->RegisterSink(&g_hit_sink);
        else REX::WARN("no TESHitEvent source: hit handling off");
    } else {
        RegisterHitSinkByVtable();
    }

    g_perf_start = g_perf_last = std::chrono::steady_clock::now();
    if (!Plugin::Get().settings().probe_layout) {
        // Starfield 1.16.244 (owner's run 2026-10-21): tag +0x08, payload +0x10
        g_tag_off = 0x08;
        g_payload_off = 0x10;
        g_state = 1;
        REX::INFO("animation events: Starfield 1.16 layout (tag +08, payload +10); bProbeEventLayout = 1 to probe again");
    }

    installed = true;
    REX::INFO("hooks installed: input receiver vtable {:X}, player animation sink vtable {:X}", input_vtbl.address(),
              sink_vtbl.address());
    return true;
}

}  // namespace s2s::sfse::hooks
