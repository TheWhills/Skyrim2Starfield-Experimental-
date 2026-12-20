#include "Plugin.h"

#include "Game.h"
#include "Lock.h"
#include "s2s/clash.h"

namespace s2s::sfse {
namespace {

int to_int(const std::map<std::string, std::string>& m, const char* key, int fallback) {
    auto it = m.find(key);
    if (it == m.end()) return fallback;
    try {
        return std::stoi(it->second);
    } catch (...) {
        REX::WARN("[Plugin] {} = {}: not a number, {} kept", key, it->second, fallback);
        return fallback;
    }
}

const char* kind_name(combat::Command::Kind k) {
    using K = combat::Command::Kind;
    switch (k) {
        case K::SendEvent: return "event";
        case K::SetVariable: return "variable";
        case K::AddKeyword: return "add keyword";
        case K::RemoveKeyword: return "remove keyword";
        case K::SpendStamina: return "stamina";
        case K::ToggleLock: return "lock";
        case K::SwitchTarget: return "switch";
        case K::UnequipWeapon: return "stance unequip";
        case K::EquipWeapon: return "stance equip";
        case K::Log: return "log";
        case K::RestoreHealth: return "restore health";
        case K::ActorEvents: return "actor events";
        case K::Feedback: return "feedback";
        case K::DeferKill: return "deferred kill";
        case K::ClashBegin: return "clash begin";
        case K::ClashEnd: return "clash end";
        case K::Notify: return "message";
        case K::Shake: return "shake";
        case K::Spark: return "clash spark";
        case K::ActorVariable: return "actor variable";
        case K::Guard: return "guard";
    }
    return "?";
}

}  // namespace

Plugin& Plugin::Get() {
    static Plugin instance;
    return instance;
}

std::optional<combat::HandPair> Plugin::ReadHandPair() const {
    if (left_pair_path_.empty()) return std::nullopt;
    std::ifstream f(left_pair_path_);
    if (!f) return std::nullopt;
    std::stringstream buf;
    buf << f.rdbuf();
    return combat::parse_hand_pair(buf.str());
}

void Plugin::WriteHandPair(const combat::HandPair* p) const {
    if (left_pair_path_.empty()) return;
    std::ofstream f(left_pair_path_, std::ios::trunc);
    if (f && p) f << combat::format_hand_pair(*p);
}

void Plugin::LoadSettings(const std::string& ini_path) {
    if (const auto slash = ini_path.find_last_of("\\/"); slash != std::string::npos)
        left_pair_path_ = ini_path.substr(0, slash + 1) + "S2SCombat_LeftHand.txt";
    std::ifstream in(ini_path);
    if (!in) {
        REX::WARN("{} not found: defaults used (see sfse/S2SCombat.ini in the repo)", ini_path);
        return;
    }
    std::stringstream buf;
    buf << in.rdbuf();
    const std::string ini = buf.str();

    std::vector<std::string> problems;
    auto cfg = combat::parse_config(ini, &problems);
    for (const auto& p : problems) REX::WARN("{}", p);
    auto bindings = combat::parse_bindings(ini, "Keys");

    const auto plugin = combat::ini_section(ini, "Plugin");
    settings_.enabled = to_int(plugin, "benabled", 1) != 0;
    settings_.log_input = to_int(plugin, "ilogkeys", settings_.log_input);
    settings_.log_events = to_int(plugin, "iloganimevents", settings_.log_events);
    settings_.ghost_during_iframes = to_int(plugin, "bghostduringiframes", 1) != 0;
    if (auto it = plugin.find("sstaminaactorvalue"); it != plugin.end()) settings_.stamina_value = it->second;
    settings_.log_menus = to_int(plugin, "ilogmenus", settings_.log_menus);
    settings_.log_hits = to_int(plugin, "iloghits", settings_.log_hits);
    settings_.log_commands = to_int(plugin, "ilogcommands", settings_.log_commands);
    settings_.perf_seconds = to_int(plugin, "iperfseconds", settings_.perf_seconds);
    settings_.probe_layout = to_int(plugin, "bprobeeventlayout", 0) != 0;
    auto to_float = [&](const char* key, float& out) {
        if (auto it = plugin.find(key); it != plugin.end() && !it->second.empty()) {
            try { out = std::stof(it->second); } catch (...) { REX::WARN("[Plugin] {} = {}: not a number", key, it->second); }
        }
    };
    if (auto it = plugin.find("stimedblockeffect"); it != plugin.end()) settings_.timed_block_effect = it->second;
    if (auto it = plugin.find("stimedblockeffectnode"); it != plugin.end()) settings_.timed_block_effect_node = it->second;
    to_float("fattackturnscale", settings_.attack_turn_scale);
    settings_.attack_no_look = to_int(plugin, "battacknolook", 1) != 0;
    to_float("ftimedblockshake", settings_.timed_block_shake);
    to_float("ftimedblockshaketime", settings_.timed_block_shake_time);
    settings_.list_effect_forms = to_int(plugin, "blisteffectforms", 1) != 0;
    settings_.effect_next_key = static_cast<std::uint32_t>(to_int(plugin, "ieffectnextkey", 0));
    settings_.effect_prev_key = static_cast<std::uint32_t>(to_int(plugin, "ieffectprevkey", 0));
    if (auto it = plugin.find("sleftbladenode"); it != plugin.end()) settings_.left_blade_node = it->second;
    settings_.hide_left_sheathed = to_int(plugin, "bhideleftbladesheathed", 1) != 0;
    left_blade_ = combat::LeftBlade(settings_.hide_left_sheathed);
    if (auto it = plugin.find("slefthandnode"); it != plugin.end()) settings_.left_hand_node = it->second;
    if (auto it = plugin.find("slefthandbone"); it != plugin.end()) settings_.left_hand_bone = it->second;
    settings_.dual_debug = to_int(plugin, "bdualdebug", 0) != 0;
    settings_.left_copy_key = static_cast<std::uint32_t>(to_int(plugin, "ileftcopykey", 0));
    if (auto it = plugin.find("sleftcopyweaponnode"); it != plugin.end() && !it->second.empty())
        settings_.left_copy_weapon_node = it->second;
    if (auto it = plugin.find("sleftcopynodes"); it != plugin.end() && !it->second.empty())
        settings_.left_copy_nodes = it->second;
    if (auto it = plugin.find("sleftcopymodel"); it != plugin.end()) settings_.left_copy_model = it->second;
    if (auto it = plugin.find("sleftcopyskip"); it != plugin.end()) settings_.left_copy_skip = it->second;
    settings_.left_copy_dual = to_int(plugin, "bleftcopydual", 1) != 0;
    if (auto it = plugin.find("sleftcopygripnode"); it != plugin.end()) settings_.left_copy_grip_node = it->second;
    settings_.left_copy_turn = ((to_int(plugin, "ileftcopyturn", 0) % 24) + 24) % 24;
    left_copy_turn_now_ = settings_.left_copy_turn;
    settings_.left_copy_turn_key = static_cast<std::uint32_t>(to_int(plugin, "ileftcopyturnkey", 0));
    settings_.left_equip_key = static_cast<std::uint32_t>(to_int(plugin, "ileftequipkey", 0));
    if (auto it = plugin.find("sleftequipweapon"); it != plugin.end())
        settings_.left_equip_weapon = combat::parse_form_id(it->second).value_or(0);
    // bLeftEquipHandSlots (named bLeftEquipEitherHand in the first builds of 2026-11-24)
    settings_.left_equip_either_hand =
        to_int(plugin, "bleftequiphandslots", to_int(plugin, "bleftequipeitherhand", 1)) != 0;
    settings_.left_equip_grip = to_int(plugin, "bleftequipgrip", 1) != 0;
    settings_.left_equip_grip_fp = to_int(plugin, "bleftequipgripfirstperson", 1) != 0;
    settings_.left_equip_same_copy = to_int(plugin, "bleftequipsamecopy", 1) != 0;
    settings_.log_weapon_attach = to_int(plugin, "blogweaponattach", 0) != 0;
    if (auto it = plugin.find("sleftcopyrotation"); it != plugin.end() && !it->second.empty() &&
        !combat::parse_degrees(it->second, settings_.left_copy_rotation))
        REX::WARN("[Plugin] sLeftCopyRotation = {}: not three numbers (x y z degrees)", it->second);
    left_copy_ = combat::LeftCopy(settings_.left_copy_key != 0);
    if (auto it = plugin.find("sblockingmenus"); it != plugin.end() && !it->second.empty())
        menus_ = combat::MenuGate(combat::MenuGate::parse_list(it->second));

    const auto cast = combat::ini_section(ini, "Casting");
    auto form_id = [&](const char* key, std::uint32_t& out) {   // hex, as the console shows them ("0021C90D", "0x...")
        if (auto it = cast.find(key); it != cast.end() && !it->second.empty()) {
            try {
                out = static_cast<std::uint32_t>(std::stoul(it->second, nullptr, 16));
            } catch (...) { REX::WARN("[Casting] {} = {}: not a form ID", key, it->second); }
        }
    };
    settings_.cast_probe = to_int(cast, "bcastprobe", 0) != 0;
    settings_.cast_key[0] = static_cast<std::uint32_t>(to_int(cast, "icastleftkey", 0));
    settings_.cast_key[1] = static_cast<std::uint32_t>(to_int(cast, "icastrightkey", 0));
    form_id("ucastspellleft", settings_.cast_spell[0]);
    form_id("ucastspellright", settings_.cast_spell[1]);
    settings_.cast_hide_keys = to_int(cast, "bcasthidekeys", 1) != 0;
    settings_.cast_skip_checks = to_int(cast, "bcastskipchecks", 0) != 0;
    settings_.cast_no_hand_action = to_int(cast, "bcastnohandaction", 1) != 0;
    settings_.cast_log = to_int(cast, "icastlog", settings_.cast_log);
    auto cast_float = [&](const char* key, float& out) {
        if (auto it = cast.find(key); it != cast.end() && !it->second.empty()) {
            try { out = std::stof(it->second); } catch (...) { REX::WARN("[Casting] {} = {}: not a number", key, it->second); }
        }
    };
    cast_float("fcastturnrate", settings_.cast_turn_rate);
    cast_float("fcastchargetime", settings_.cast_charge_time);
    cast_float("fcastfiretimeout", settings_.cast_fire_timeout);
    settings_.cast_animations = to_int(cast, "bcastanimations", 1) != 0;
    settings_.spell_attack = to_int(cast, "bspellweaponattack", 1) != 0;
    if (auto it = cast.find("sspellweaponkeyword"); it != cast.end()) settings_.spell_keyword[1] = it->second;
    if (auto it = cast.find("sspellweaponkeywordleft"); it != cast.end()) settings_.spell_keyword[0] = it->second;
    for (auto& h : hands_) h.set_animation(settings_.cast_animations, settings_.cast_charge_time, settings_.cast_fire_timeout);
    if (settings_.cast_probe)
        REX::INFO("casting probe: keys left {} right {}, spells left {:08X} right {:08X} (0 = the hand's own), skip checks {}, hand actions {}, body turn rate {}, moves {} (charge {} s, fire wait {} s)",
                  settings_.cast_key[0], settings_.cast_key[1], settings_.cast_spell[0], settings_.cast_spell[1],
                  settings_.cast_skip_checks ? "on" : "off", settings_.cast_no_hand_action ? "off" : "sent",
                  settings_.cast_turn_rate, settings_.cast_animations ? "on" : "off", settings_.cast_charge_time,
                  settings_.cast_fire_timeout);
    if (settings_.cast_probe)
        REX::INFO("spell weapons ({}): the attack button casts with the right hand while a right weapon with {} is "
                  "drawn, the aim / block button with the left hand while a left weapon with {} is",
                  settings_.spell_attack ? "on" : "off",
                  settings_.spell_keyword[1].empty() ? "(none)" : settings_.spell_keyword[1],
                  settings_.spell_keyword[0].empty() ? "(none)" : settings_.spell_keyword[0]);

    const auto lk = combat::ini_section(ini, "Lock");
    LockSettings ls;
    auto f = [&](const char* key, float& out) {
        if (auto it = lk.find(key); it != lk.end()) {
            try { out = std::stof(it->second); } catch (...) { REX::WARN("[Lock] {} = {}: not a number", key, it->second); }
        }
    };
    f("fmaxdistance", ls.max_distance);
    f("ftargetheight", ls.target_height);
    f("feyeheight", ls.eye_height);
    f("fyawrate", ls.yaw_rate);
    f("fpitchrate", ls.pitch_rate);
    f("fpitchgain", ls.pitch_gain);
    f("facquiretime", ls.acquire_time);
    f("fpitchsign", ls.pitch_sign);
    ls.steer_pitch = to_int(lk, "bsteerpitch", 1) != 0;
    ls.steer_player = to_int(lk, "bsteerplayer", 0) != 0;
    ls.steer_camera = to_int(lk, "bsteercamera", 1) != 0;
    ls.hard_lock = to_int(lk, "bhardlock", 1) != 0;
    ls.block_look = to_int(lk, "bblocklook", 1) != 0;
    ls.aim_from_camera = to_int(lk, "baimfromcamera", 1) != 0;
    ls.camera_samples = to_int(lk, "icamerasamples", ls.camera_samples);
    ls.hostile_only = to_int(lk, "bhostileonly", 1) != 0;
    ls.log_targets = to_int(lk, "ilogtargets", ls.log_targets);
    if (auto it = lk.find("slockvariable"); it != lk.end()) ls.lock_variable = it->second;
    Lock::Get().Configure(ls);

    std::scoped_lock l(lock_);
    controller_ = combat::Controller(cfg, bindings);
    REX::INFO("settings: {} key bindings, attack key {}, dodge key {}, buffer {}, plugin event host '{}'",
              bindings.size(), cfg.attack_key, cfg.dodge_key, cfg.buffer_attacks ? "on" : "off",
              cfg.plugin_event_host);
}

combat::PlayerState Plugin::State() {
    combat::PlayerState s;
    s.stick_x = stick_x_;
    s.stick_y = stick_y_;
    // Blocking: the melee graph's own variable for a held block (MeleeActions: BlockStart needs iWantBlock = 1); the
    // timed block (parry) window starts when it turns on.
    s.blocking = Blocking(&s.block_state);
    s.block_key = block_key_;
    s.health = game::PlayerHealth();
    if (!settings_.stamina_value.empty()) {
        float v = game::ActorValue(settings_.stamina_value);
        if (v >= 0.0f) s.stamina = v;
    }
    // UNVERIFIED / TODO: staggered state (no mapped flag yet): dodging out of a stagger is not blocked.
    return s;
}

bool Plugin::HidesPowerPress(std::uint32_t key) {
    if (!settings_.enabled || key == 0) return false;
    auto* player = game::Player();
    if (!player || !player->parentCell || menus_.blocked()) return false;
    std::scoped_lock l(lock_);
    return controller_.hides_power_press(key);
}

void Plugin::NoteHiddenKey() {
    if (ClashActive()) return;                    // a clash holds back attack / block / movement: logged by S2SClash
    if (logged_hidden_ < settings_.log_commands) {
        ++logged_hidden_;
        REX::INFO("{}", AnySpellWeaponDrawn() ? "spell weapon's button kept from the game's controls (it casts)"
                                           : "power attack key kept from the game's controls (combo power attack sent "
                                             "by the plugin)");
    }
}

bool Plugin::OnButton(std::uint32_t key, bool down, std::string_view user_event, std::uint32_t device,
                      std::int32_t id_code, float value, float held) {
    if (!settings_.enabled) return false;
    if (logged_input_ < settings_.log_input) {
        ++logged_input_;
        REX::INFO("key: device {} id 0x{:X} -> code {} {} (value {}, held {:.2f}) user event '{}'", device, id_code,
                  key, down ? "down" : "up", value, held, user_event);
    }
    // The block key (the game's SecondaryAttack: right mouse with a melee weapon): the timed-block window starts on its
    // press. The graph's own block variables come later (iWantBlock stayed 0 for the player in the owner's run: it is
    // the AI's "block without an event" switch) or not at all.
    // (not while the left spell weapon is drawn: the button casts with the left hand)
    if ((user_event == "SecondaryAttack" || key == combat::key_from_mouse(1)) && !SpellWeaponDrawn(0)) {
        if (down && !block_key_) block_key_at_ = game::Now();
        block_key_ = down;
    }
    if (key == 0) return false;
    // Presses only count in gameplay: a save loaded (the player is in a cell) and no menu that takes the keys open.
    // Releases always go through, so a key held into a menu is not left "down".
    if (down) {
        auto* player = game::Player();
        if (!player || !player->parentCell || menus_.blocked()) return false;
    }
    if (down && (key == settings_.effect_next_key || key == settings_.effect_prev_key)) {
        const auto& ids = game::ImpactSetIds();
        if (!ids.empty()) {
            const int n = static_cast<int>(ids.size());
            effect_preview_ = key == settings_.effect_next_key ? (effect_preview_ + 1) % n : (effect_preview_ + n - 1) % n;
            const auto id = std::format("{:08X}", ids[effect_preview_]);
            const auto node = settings_.timed_block_effect_node;
            SFSE::GetTaskInterface()->AddTask([id, node, i = effect_preview_, n]() {
                const auto r = game::PlayImpactToward(id, node, 0, true);
                game::Notify(std::format("Impact {}/{}: 0x{}", i + 1, n, id));
                REX::INFO("effect preview {}/{}: 0x{} -> {}", i + 1, n, id, r);
            });
        }
        return true;                                   // the preview keys do nothing else
    }
    // hand casting probe: a hand's key held charges its spell (TickCasting does the rest on the next frame)
    if (settings_.cast_probe) {
        for (int i = 0; i < 2; ++i) {
            if (settings_.cast_key[i] == 0 || key != settings_.cast_key[i]) continue;
            cast_held_[i] = down;
            if (down) cast_pressed_ = true;
            return settings_.cast_hide_keys;
        }
    }
    // The spell weapons (S2S_SpellWeapon<Hand>, scripts/armor/stance_plugin.py MAGIC_HANDS): drawn, the hand's button
    // (combat::spell_button_hand: the attack button the right hand's, aim / block the left hand's) is its cast key,
    // kept from the game's punch / block.
    if (const int h = SpellButtonHand(key, user_event); h >= 0) {
        bool mine, holding;
        {
            std::scoped_lock l(lock_);
            mine = spell_attack_[h].on_button(down, SpellWeaponDrawn(h));
            holding = spell_attack_[h].held();
        }
        if (mine) {
            cast_held_[h] = holding;
            if (down) cast_pressed_ = true;
            return true;
        }
    }
    if (down && key == settings_.left_copy_key) {
        combat::LeftCopy::Action a;
        {
            std::scoped_lock l(lock_);
            a = left_copy_.on_key();
        }
        DoLeftCopy(a);
        return true;                                   // the test key does nothing else
    }
    if (down && key == settings_.left_equip_key) {
        if (!left_wanted_.load()) {
            // the dual stance first (its re-equip of the right weapon), the left equip after it (owner's runs
            // 2026-11-24: the stance re-equip after the left equip rebuilt both models, once swapped between the hands)
            left_wanted_ = true;
            // a left spell weapon (S2S_SpellWeaponLeft) is no blade: no dual stance for it
            left_spell_ = !settings_.spell_keyword[0].empty() &&
                          game::WeaponHasKeyword(settings_.left_equip_weapon, settings_.spell_keyword[0]);
            const bool stance_first = settings_.left_copy_dual && dual_applied_ != 1 && !left_spell_.load();
            left_equip_due_ = game::Now() + (stance_first ? 1.2 : 0.0);
            REX::INFO("left equip: asked{}", stance_first ? " (dual stance first, the equip in 1.2 s)" : "");
        } else {
            left_wanted_ = false;
            left_equip_due_ = -1.0;
            WriteHandPair(nullptr);                                // no left weapon to restore at the next load
            if (left_equipped_.load()) {
                SFSE::GetTaskInterface()->AddTask([this]() {
                    REX::INFO("left equip: {}", game::LeftUnequip());
                    left_equipped_ = false;
                    left_same_copy_at_ = -1.0;
                    if (left_same_copy_.exchange(false)) DoLeftCopy(combat::LeftCopy::Action::Drop);
                    left_report_at_ = game::Now() + 1.5;
                });
            }
        }
        return true;
    }
    if (down && key == settings_.left_copy_turn_key) {
        left_copy_turn_now_ = (left_copy_turn_now_ + 1) % 24;
        float deg[3] = {settings_.left_copy_rotation[0], settings_.left_copy_rotation[1], settings_.left_copy_rotation[2]};
        SFSE::GetTaskInterface()->AddTask([t = left_copy_turn_now_, d0 = deg[0], d1 = deg[1], d2 = deg[2]]() {
            const float d[3] = {d0, d1, d2};
            const auto r = game::TurnLeftCopy(t, d);
            REX::INFO("left copy: {}", r.text);
            if (r.ok) game::Notify(std::format("Left copy turn {}", t));
        });
        return true;
    }
    // the weapon clash add-on takes the keys while a clash runs (the attack key pushes its meter)
    if (auto* c = clash_.load(); c && c->on_button(key, down, std::string(user_event).c_str())) return true;
    auto state = State();
    std::vector<combat::Command> cmds;
    bool consumed = false;
    {
        std::scoped_lock l(lock_);
        cmds = controller_.on_key(key, down, game::Now(), state);
        consumed = controller_.last_key_consumed();
    }
    Run(std::move(cmds));
    return consumed;
}

void Plugin::OnStick(float x, float y) {
    stick_x_ = x;
    stick_y_ = y;
}

void Plugin::OnMenu(std::string_view name, bool opening) {
    if (logged_menus_ < settings_.log_menus) {
        ++logged_menus_;
        REX::INFO("menu: '{}' {}", name, opening ? "opened" : "closed");
    }
    menus_.on_menu(name, opening);
    // A cast key held into a menu (the console, the pause menu) comes up inside it, and that release never reaches the
    // plugin: the key stayed "down", the hand kept casting and the body kept turning to the camera (owner's run
    // 2026-12-10: '-' pressed at 13:16:18, the console opened 1.4 s later, no key up). TickCasting lets go of it.
    if (opening && menus_.blocked() && (cast_held_[0] || cast_held_[1])) cast_cut_ = true;
    {
        combat::LeftCopy::Action a;
        {
            std::scoped_lock l(lock_);
            a = left_copy_.on_menu(name, opening);
        }
        DoLeftCopy(a);
    }
    follow_invalid_ = true;                            // equips happen in menus; loads rebuild the 3D
    game::RecheckHandNodes();
    if (name == "LoadingMenu" && opening) game::DropHandNodes();
    // after a load, what the game restored in each hand (owner's save / load test of the native left weapon, 2026-11-24)
    // a loading screen opens: set the remembered pair's records now, so the game builds both hands itself while loading
    if (name == "LoadingMenu" && opening && settings_.left_equip_key && settings_.left_equip_either_hand) {
        if (const auto pair = ReadHandPair()) {
            REX::INFO("left equip: loading: records for right {:08X} / left {:08X}: {}", pair->right, pair->left,
                      game::ApplyHandSlots(pair->left, pair->right));
            records_set_ = true;
            expected_left_ = pair->left;
        }
    }
    if (name == "LoadingMenu" && !opening && settings_.left_equip_key) {
        left_report_id_ = settings_.left_equip_weapon;
        left_report_at_ = game::Now() + 3.0;
        REX::INFO("left equip: a save loaded; the plugin's left weapon state: {} (reported in 3 s)",
                  left_equipped_.load() ? "on (from before the load)" : "off");
        left_restore_at_ = game::Now() + 0.3;            // then keep, redo or undo (s2s after_load)
    }
    if (name == "LoadingMenu" && !opening) {          // a save loaded: ask again whether the blade was put away
        std::scoped_lock l(lock_);
        left_blade_.reset();
        dual_polled_ = -1;
        restore_ = 1;
        dual_worn_ = -1;
        ++poll_gen_;
    }
    if (auto* c = clash_.load()) c->on_menu(std::string(name).c_str(), opening, menus_.blocked());
}

bool Plugin::ClashHidesKey(std::uint32_t key, std::string_view user_event) const {
    auto* c = clash_.load();
    return c && c->hides_key(key, std::string(user_event).c_str());
}

void Plugin::OnPlayerHit(std::uint32_t target) {
    if (!settings_.enabled) return;
    // dual wield: whether the second blade's HitFrame lands as a second hit (two lines per dual swing) or not
    if (logged_player_hits_ < settings_.log_hits * 2) {
        ++logged_player_hits_;
        REX::INFO("player hit {:08X} at {:.3f} s{}", target, game::Now(), controller_.dual() ? " (dual wielding)" : "");
    }
    if (auto* c = clash_.load()) c->on_player_hit(target);
}

// Blocking: the block key held, or the melee graph's block state (bIsBlocking: the State Variable of the block
// states in MeleeActions) or its AI switch (iWantBlock). Changes go to the log (first 30) to check which one moves.
bool Plugin::Blocking(bool* graph_state) {
    bool graph = false, want = false;
    if (auto* player = game::Player()) {
        static const RE::BSFixedString is_blocking("bIsBlocking"), want_block("iWantBlock");
        bool b = false;
        std::int32_t w = 0;
        if (player->GetGraphVariableImplBool(is_blocking, b)) graph = b;
        if (player->GetGraphVariableImplInt(want_block, w)) want = w != 0;
    }
    // The key alone counts only while the guard is still coming up (0.4 s): the same key aims a gun, and a held
    // block shows in bIsBlocking.
    const bool key = block_key_ && game::Now() - block_key_at_ < 0.4;
    const int sig = (key ? 1 : 0) | (graph ? 2 : 0) | (want ? 4 : 0);
    if (sig != block_sig_ && block_logs_ < 30) {
        ++block_logs_;
        REX::INFO("block: key {} bIsBlocking {} iWantBlock {}", key, graph, want);
    }
    block_sig_ = sig;
    if (graph_state) *graph_state = graph;
    return key || graph || want;
}

void Plugin::OnHit(std::string_view attack_event, std::uint32_t aggressor, std::uint32_t weapon) {
    if (!settings_.enabled) return;
    // Blocking: the melee graph's own variable for a held block (MeleeActions: BlockStart needs iWantBlock = 1).
    const std::int32_t want_block = Blocking() ? 1 : 0;
    const bool read = true;
    const auto kind = combat::hit_kind(attack_event);
    const double now = game::Now();
    std::vector<combat::Command> cmds;
    bool invulnerable = false;
    {
        std::scoped_lock l(lock_);
        invulnerable = controller_.invulnerable(now);
        cmds = controller_.on_hit(kind, want_block != 0, now, aggressor);
        // a perfect block starts a weapon clash (the add-on) instead of the attacker's parry stagger
        if (auto* c = clash_.load(); c && !c->active()) {
            auto without = cmds;
            if (combat::take_perfect_block(without, aggressor) && c->on_perfect_block(aggressor)) cmds = std::move(without);
        }
    }
    if (logged_hits_ < settings_.log_hits) {
        ++logged_hits_;
        REX::INFO("hit on player: attacker {:08X} weapon {:08X} attack event '{}' ({}) blocking {}{} i-frames {}",
                  aggressor, weapon, attack_event,
                  kind == combat::HitKind::Power ? "power" : kind == combat::HitKind::Normal ? "normal" : "unknown",
                  want_block, read ? "" : " (iWantBlock not readable)", invulnerable ? "on" : "off");
    }
    Run(std::move(cmds));
}

void Plugin::DisableAnimEvents(std::string_view why) {
    if (anim_events_.exchange(false)) REX::ERROR("animation events switched off: {}", why);
}

void Plugin::OnAnimEvent(std::string_view tag, std::string_view payload) {
    if (!settings_.enabled || !anim_events_) return;
    std::vector<combat::Command> cmds;
    auto left_copy_action = combat::LeftCopy::Action::None;
    {
        std::scoped_lock l(lock_);
        if (logged_events_ < settings_.log_events) {
            ++logged_events_;
            REX::INFO("anim event: '{}' payload '{}'", tag, payload);
        } else if (combat_logged_ < 300 && combat::is_combat_reaction_event(tag, payload)) {
            ++combat_logged_;                         // block / hit / stagger events stay visible after the cap
            REX::INFO("anim event: '{}' payload '{}'", tag, payload);
        }
        cmds = controller_.on_anim_event(tag, payload, game::Now());
        if (tag == "SpellFireLeftHand") cast_fire_event_[0] = true;      // the release clip's fire (TickCasting)
        if (tag == "SpellFireRightHand") cast_fire_event_[1] = true;
        if (tag == "weaponDraw" || tag == "weaponSheathe" || tag == "UnequipComplete" || tag == "BeginWeaponDraw")
            follow_invalid_ = true;                   // the weapon's 3D may be rebuilt
        if (tag == "weaponDraw" || tag == "weaponSheathe" || tag == "UnequipComplete" || tag == "BeginWeaponDraw")
            game::RecheckHandNodes();
        // the attack that plays (AttackTurnScale): a stop within 0.1 s of a start belongs to the attack before it
        // (Starfield sends MeleeAttackStart, attackStop, AttackStart in one frame when a combo goes on)
        if (tag == "AttackStart") attack_since_ = game::Now();
        else if ((tag == "AttackEnd" || tag == "attackStop") && attack_since_.load() >= 0.0 &&
                 game::Now() - attack_since_.load() > 0.1)
            attack_since_ = -1.0;
        if (tag == "weaponDraw") weapon_drawn_ = 1;      // the spell weapon's attack button (OnButton)
        if (tag == "BeginWeaponSheathe" || tag == "weaponSheathe" || tag == "UnequipComplete") weapon_drawn_ = 0;
        left_copy_action = left_copy_.on_event(tag);
        if (armor_blade_on_.load() || left_blade_.parked())          // a worn blade (not the pair weapon)
            if (const auto a = left_blade_.on_event(tag); a != combat::LeftBlade::Action::None)
                left_action_ = static_cast<int>(a);   // done in Tick (main thread)
    }
    DoLeftCopy(left_copy_action);
    Run(std::move(cmds));
}

// While a melee attack plays the character keeps its heading (fAttackTurnScale 0) or takes that part of the game's
// turn: whatever moved Actor::data.angle.z since the last frame is scaled and the heading written back, as the cast
// turn does. Logged (up to 200 lines): how far the game moved the heading in a frame, with the camera's yaw.
void Plugin::TickAttackTurn() {
    auto* player = game::Player();
    if (!player || settings_.attack_turn_scale >= 1.0f) return;
    const float k = AttackTurnScale();
    const float z = player->data.angle.z;
    // The upper body's twist toward the camera: player_melee.agx's "Dual Direct At" node (DirectAt bone, chest and
    // head) is off while bNoAim (chest) / bNoHeadTrack (head) are true. Logged every 6th frame of an attack, and both
    // set for the attack (the values from before are put back after it).
    auto look_state = [] {
        bool no_aim = false, no_head = false;
        float h = -99.0f, lh = -99.0f, delta = -99.0f;
        const bool a = game::GraphBool("bNoAim", no_aim);
        const bool b = game::GraphBool("bNoHeadTrack", no_head);
        game::GetVariable("DirectAtHeadingVar", h);
        game::GetVariable("LookAtHeadingVar", lh);
        game::GetVariable("DirectAt Heading Delta", delta);
        return std::format("bNoAim {} bNoHeadTrack {} DirectAtHeadingVar {:.2f} LookAtHeadingVar {:.2f} delta {:.2f}",
                           a ? (no_aim ? "1" : "0") : "-", b ? (no_head ? "1" : "0") : "-", h, lh, delta);
    };
    if (k >= 1.0f) {
        if (attack_yaw_held_ && attack_turn_logs_ < 200) {
            ++attack_turn_logs_;
            REX::INFO("attack turn: attack over, heading {:.1f} deg handed back; {}", z * 57.29578f, look_state());
        }
        if (attack_yaw_held_ && settings_.attack_no_look) {
            game::SetVariable({combat::VariableSet::Type::Bool, "bNoAim", attack_no_aim_before_ ? 1.0 : 0.0});
            game::SetVariable({combat::VariableSet::Type::Bool, "bNoHeadTrack", attack_no_head_before_ ? 1.0 : 0.0});
        }
        attack_yaw_held_ = false;
        return;
    }
    if (attack_yaw_held_ && ++attack_look_frame_ % 6 == 0 && attack_turn_logs_ < 200) {
        ++attack_turn_logs_;
        REX::INFO("attack turn: look {}", look_state());
    }
    if (!attack_yaw_held_) {
        attack_yaw_held_ = true;
        attack_yaw_ = z;
        attack_look_frame_ = 0;
        if (settings_.attack_no_look) {
            bool v = false;
            attack_no_aim_before_ = game::GraphBool("bNoAim", v) && v;
            attack_no_head_before_ = game::GraphBool("bNoHeadTrack", v) && v;
            game::SetVariable({combat::VariableSet::Type::Bool, "bNoAim", 1.0});
            game::SetVariable({combat::VariableSet::Type::Bool, "bNoHeadTrack", 1.0});
        }
        if (attack_turn_logs_ < 200) {
            ++attack_turn_logs_;
            REX::INFO("attack turn: before the switches: {}", look_state());
        }
        if (attack_turn_logs_ < 200) {
            ++attack_turn_logs_;
            const auto cam = Lock::Get().CameraYaw();
            REX::INFO("attack turn: attack starts, heading {:.1f} deg held (camera {:.1f})", z * 57.29578f,
                      cam ? *cam * 57.29578f : -999.0f);
        }
        return;
    }
    constexpr float kPi = 3.14159265f;
    float d = z - attack_yaw_;
    while (d > kPi) d -= 2 * kPi;
    while (d < -kPi) d += 2 * kPi;
    if (std::abs(d) > 0.0087f && attack_turn_logs_ < 200) {   // moves over 0.5 deg
        ++attack_turn_logs_;
        const auto cam = Lock::Get().CameraYaw();
        REX::INFO("attack turn: the game moved the heading {:+.2f} deg this frame (camera {:.1f}); kept {}",
                  d * 57.29578f, cam ? *cam * 57.29578f : -999.0f, k);
    }
    attack_yaw_ += d * k;
    player->data.angle.z = attack_yaw_;
}

float Plugin::AttackTurnScale() const {
    const float k = settings_.attack_turn_scale;
    if (k >= 1.0f || !settings_.enabled) return 1.0f;
    const double since = attack_since_.load();
    if (since < 0.0 || game::Now() - since > 6.0) return 1.0f;   // no attack, or its end was missed
    return k < 0.0f ? 0.0f : k;
}

void Plugin::StartLeftEquip() {
    const bool either = settings_.left_equip_either_hand;
    // the right-hand weapon (Papyrus) first: the left one is sLeftEquipWeapon, or a second copy of it
    // after a load the saved left weapon, else sLeftEquipWeapon
    const std::uint32_t restore = left_restore_id_.exchange(0);
    auto equip = [this, either, restore, chosen = restore ? restore : settings_.left_equip_weapon](std::uint32_t right_id) {
        SFSE::GetTaskInterface()->AddTask([this, right_id, either, restore, chosen]() {
            const std::uint32_t id = chosen ? chosen : right_id;
            // 000001F4 = UnarmedHuman (owner's run 2026-11-24: after a left equip bumped the sword, the fists
            // were the "right weapon" and went into LeftHand next)
            if (!chosen && right_id == 0x1F4u) {
                REX::INFO("left equip: the right hand holds fists (000001F4): draw a melee weapon first");
                return;
            }
            if (!id) {
                REX::INFO("left equip: no weapon in the right hand (set sLeftEquipWeapon or draw one)");
                return;
            }
            // fists in the right hand (000001F4, also a WEAP record): no right weapon, its record left alone
            left_spell_ = !settings_.spell_keyword[0].empty() && game::WeaponHasKeyword(id, settings_.spell_keyword[0]);
            const auto r = game::LeftEquip(id, right_id == 0x1F4u ? 0u : right_id, either);
            REX::INFO("left equip: {}", r);
            // the same weapon in both hands gets no left model from the game (owner's runs 2026-11-24: two
            // cutlasses, two axes): the clone shows it
            if (id == right_id && settings_.left_equip_same_copy) {
                bool make = false;
                {
                    std::scoped_lock l(lock_);
                    make = !left_copy_.attached() && !left_copy_.busy();
                }
                if (make) {
                    left_same_copy_ = true;
                    left_same_copy_at_ = game::Now() + 1.0;   // after the right weapon's re-equip
                    REX::INFO("left equip: same weapon in both hands: the clone will show the left one");
                }
            }
            if (!restore) game::Notify("Left equip: see S2SCombat.log");   // quiet when a load puts it back
            if (right_id && right_id != 0x1F4u) {                 // for the next load (also after a restart)
                const combat::HandPair pair{right_id, id};
                WriteHandPair(&pair);
            }
            left_equipped_ = true;
            left_report_id_ = id;
            left_report_at_ = game::Now() + 1.5;
        });
    };
    if (!game::RightWeaponId(equip)) REX::INFO("left equip: GetEquippedWeapon not dispatched");
}

void Plugin::DoLeftCopy(combat::LeftCopy::Action a) {
    using A = combat::LeftCopy::Action;
    if (a == A::None) return;
    REX::INFO("left copy: {} asked", a == A::Make ? "make" : "drop");
    game::LeftCopyOptions o;
    o.right_node = settings_.left_copy_weapon_node;
    o.left_nodes = settings_.left_copy_nodes;
    o.model = settings_.left_copy_model;
    o.skip = settings_.left_copy_skip;
    o.grip_node = settings_.left_copy_grip_node;
    o.turn = left_copy_turn_now_;
    for (int i = 0; i < 3; ++i) o.degrees[i] = settings_.left_copy_rotation[i];
    SFSE::GetTaskInterface()->AddTask([this, a, o]() {
        const auto r = a == A::Make ? game::MakeLeftCopy(o) : game::DropLeftCopy();
        REX::INFO("left copy: {} {}: {}", a == A::Make ? "make" : "drop", r.ok ? "ok" : "FAILED", r.text);
        if (a == A::Make) game::Notify(r.ok ? "Left copy on" : "Left copy failed (see S2SCombat.log)");
        std::scoped_lock l(lock_);
        left_copy_.on_result(a, r.ok);
    });
}

void Plugin::Tick() {
    if (!settings_.enabled) return;
    const double now = game::Now();
    auto state = State();
    std::vector<combat::Command> cmds;
    bool invulnerable = false;
    {
        std::scoped_lock l(lock_);
        cmds = controller_.tick(now, state);
        invulnerable = controller_.invulnerable(now);
    }
    if (auto* c = clash_.load()) {
        c->tick();
        if (c->wants_ghost()) invulnerable = true;
    }
    if (settings_.cast_probe) TickCasting(now);
    TickAttackTurn();
    // The spell weapons: does each hand hold its own? Asked every 0.5 s (Papyrus GetEquippedWeapon(1) left, (0) right,
    // + HasKeyword); when one comes on, whether it is drawn (after that the draw / sheathe events keep weapon_drawn_).
    if (settings_.cast_probe && settings_.spell_attack && now >= spell_poll_at_) {
        spell_poll_at_ = now + 0.5;
        auto* player = game::Player();
        if (player && player->parentCell && !menus_.blocked()) {
            for (int h = 0; h < 2; ++h) {
                if (settings_.spell_keyword[h].empty()) continue;
                const bool sent = game::EquippedWeaponHasKeyword(settings_.spell_keyword[h], [this, h](bool has) {
                    const int v = has ? 1 : 0;
                    if (spell_weapon_[h].exchange(v) != v) spell_changed_ = true;
                }, h == 0 ? 1 : 0);
                if (!sent && !spell_missing_logged_[h]) {
                    spell_missing_logged_[h] = true;
                    CastLog(std::format("spell weapon: keyword {} not found (S2SStances.esm without the {} hand's spell "
                                        "weapon?): its button stays the game's", settings_.spell_keyword[h],
                                        h ? "right" : "left"));
                }
            }
        }
    }
    // Drawn, a spell weapon stays in Skyrim's magic-ready stance: Starfield would relax the unarmed set (Relaxed_
    // clips, arms down) after a while; the Relaxed_ clips stay vanilla for the sheathed weapon.
    if (settings_.cast_probe && settings_.spell_attack && AnySpellWeaponDrawn() && !menus_.blocked()) {
        int mood = -1;
        if (game::GraphInt("iSyncRelaxReadySneak", mood) && spell_ready_.step(true, mood, now)) {
            const bool taken = game::SendEvent("ReadyStart");
            if (spell_ready_logs_ < 20) {
                ++spell_ready_logs_;
                CastLog(std::format("spell weapon drawn, mood {} (0 relaxed, 3 alert): ReadyStart {}", mood,
                                    taken ? "taken by the graph" : "not taken"));
            }
        }
    }
    if (spell_changed_.exchange(false)) {
        const bool l = spell_weapon_[0].load() == 1, r = spell_weapon_[1].load() == 1;
        if (l || r) game::IsWeaponDrawn([this](bool d) { weapon_drawn_ = d ? 1 : 0; });
        CastLog(std::format("spell weapons: right hand {}, left hand {}",
                            r ? "holds one (the attack button casts with it)" : "none",
                            l ? "holds one (the aim / block button casts with it)" : "none"));
    }
    // Dual wield: is the left blade (sDualWornKeyword) worn? Asked every 0.5 s; a change switches the stance group
    // (the controller), the moveset following on the re-equip. The blade put away while sheathed counts as worn.
    const auto& dual_kw = controller_.config().dual_worn_keyword;
    using LB = combat::LeftBlade::Action;
    if (!dual_kw.empty() && now >= dual_poll_at_ && reequip_hold_.may_poll(now)) {
        dual_poll_at_ = now + 0.5;
        auto* player = game::Player();
        if (player && player->parentCell && !menus_.blocked()) {
            const int gen = poll_gen_.load();
            // worn (the ARMO blade) or the weapon's own keyword (the pair weapon): asked one after the other, so
            // Tick sees both answers of the same poll
            const int asked = game::WornHasKeyword(dual_kw, [this, gen, kw = dual_kw](bool worn) {
                if (gen != poll_gen_.load()) return;          // asked before the blade was taken off / put on
                const bool sent = game::EquippedWeaponHasKeyword(kw, [this, gen, worn](bool weapon) {
                    if (gen != poll_gen_.load()) return;
                    weapon_dual_ = weapon ? 1 : 0;
                    armor_hits_ = worn && !weapon ? 1 : 0;    // the keyword worn, not on the weapon: the ARMO blade
                    dual_worn_ = worn || weapon ? 1 : 0;
                    worn_gen_ = gen + 1;                      // a fresh answer for Tick
                });
                if (!sent) {
                    armor_hits_ = worn ? 1 : 0;
                    dual_worn_ = worn ? 1 : 0;
                    worn_gen_ = gen + 1;
                }
            });
            if (asked < 0 && !dual_missing_logged_) {
                dual_missing_logged_ = true;
                REX::INFO("dual wield: keyword {} not found (S2SWeapons.esm not loaded?): dual moveset switching off",
                          dual_kw);
            }
            if (asked > 0 && !blades_searched_) {
                blades_searched_ = true;
                blades_ = game::ArmorsBesideKeyword(dual_kw);
                REX::INFO("dual wield: {} left blade(s) in the plugin that has {}", blades_.size(), dual_kw);
            }
            // the worn (ARMO) blade on? (the previous poll's answer: worn keyword, the weapon without it). Owner's run
            // 2026-10-27: Papyrus Actor.IsEquipped on the blade never said yes, so sheathing put nothing away.
            const bool armor_on = armor_hits_.load() > 0;
            if (armor_on && !armor_blade_on_.load() && settings_.hide_left_sheathed) {   // just put on: sheathed?
                drawn_answer_ = -1;
                game::IsWeaponDrawn([this](bool d) { drawn_answer_ = d ? 1 : 0; });
            }
            armor_blade_on_ = armor_on;
            if (blades_.size() == 1 && !blade_id_.load()) blade_id_ = blades_[0];
            // several blades: which one is on (to put that one away), by its own keyword S2S_LB_<its local FormID>
            // (weapon_test_pack.BLADE_TAG; Papyrus IsEquipped never answered yes). Every 2 s while one is on.
            if (blades_.size() > 1 && armor_on && now >= blade_ident_at_) {
                blade_ident_at_ = now + 2.0;
                for (const auto id : blades_) {
                    const std::uint32_t top = id >> 24;
                    const std::uint32_t local = id & (top == 0xFE ? 0xFFFu : top == 0xFD ? 0xFFFFu : 0xFFFFFFu);
                    game::WornHasKeyword(std::format("S2S_LB_{:06X}", local),
                                         [this, id](bool worn) { if (worn) blade_id_ = id; });
                }
            }
            if (restore_ == 1 && blades_searched_) {          // after a load: was the blade put away in the save?
                restore_ = blades_.empty() ? 0 : 2;
                restore_answers_ = 0;
                blade_in_bag_ = 0;
                for (const auto id : blades_)
                    game::ItemCount(id, [this, id](int n) {
                        if (n > 0) blade_in_bag_ = id;
                        ++restore_answers_;
                    });
            }
        }
    }
    if (restore_ == 2 && restore_answers_.load() >= static_cast<int>(blades_.size()) && worn_gen_.load() > 0) {
        restore_ = 0;
        const bool kw = game::HasKeyword(controller_.config().dual_stance_keyword) == 1;
        std::scoped_lock l(lock_);
        left_blade_.on_load(kw, blade_in_bag_.load() != 0, dual_worn_.load() == 1);
        if (left_blade_.parked()) {
            blade_id_ = blade_in_bag_.load();
            REX::INFO("dual wield: the left blade was put away in the save ({:08X}): it comes back when you draw",
                      blade_id_.load());
        }
    }
    // the poll's fresh answer -> worn (or put away by us) -> the stance group
    if (const int g = worn_gen_.exchange(0); g > 0 && restore_ == 0) {
        std::scoped_lock l(lock_);
        dual_polled_ = left_blade_.on_worn(dual_worn_.load() == 1) ? 1 : 0;
    }
    // ... or a left-hand copy on (bLeftCopyDual): it needs the dual moveset's left grip, and works without
    // S2SWeapons.esm (owner's run 2026-11-23: keyword S2S_LeftBlade not found, the poll never answers)
    bool copy_on = false;
    if (settings_.left_copy_dual) {
        std::scoped_lock l(lock_);
        copy_on = left_copy_.attached();
    }
    // a native left weapon too (asked), unless it is the left spell weapon
    copy_on = copy_on || (settings_.left_copy_dual && left_wanted_.load() && !left_spell_.load());
    // the game's own left model onto L_Wrist at the grip (bLeftEquipGrip), and let go of again
    if (settings_.left_equip_grip && (left_equipped_.load() || left_follow_holding_)) {
        const auto r = game::LeftWeaponFollow(left_equipped_.load(), left_copy_turn_now_, settings_.left_copy_rotation);
        left_follow_holding_ = r.holding;
        if (!r.log.empty()) REX::INFO("left equip: {}", r.log);
    }
    // ... and in the 1st-person 3D, except the left spell weapon (its model brings the MagicNode the cast reads)
    if (const auto fc = combat::follow_call(settings_.left_equip_grip_fp, left_equipped_.load(), left_spell_.load(),
                                            true, left_follow_fp_holding_);
        fc.call) {
        const auto r = game::LeftWeaponFollowFirstPerson(fc.active, left_copy_turn_now_, settings_.left_copy_rotation);
        left_follow_fp_holding_ = r.holding;
        if (!r.log.empty()) REX::INFO("left equip (1st person): {}", r.log);
    }
    // after a load: a weapon in LeftHand (saved with it) gets the whole sequence again, so both models are built
    if (const double due = left_restore_at_.load(); due >= 0.0 && now >= due) {
        left_restore_at_ = -1.0;
        // drawn is only logged: whether the re-equip of a sheathed save draws the weapons
        game::LeftWeaponId([this](std::uint32_t left_id) {
            const bool asked = game::IsWeaponDrawn([this, left_id](bool drawn) {
              SFSE::GetTaskInterface()->AddTask([this, left_id, drawn]() {
                using A = combat::AfterLoad;
                const auto models = game::HandModelsNow();
                const bool records = records_set_.exchange(false);
                const auto step = combat::after_load(records, expected_left_.load(), left_id, models.left, models.right);
                const char* what = step == A::Keep ? "keep" : step == A::Redo ? "redo" : step == A::UndoRecords ? "undo records"
                                                                                                             : "nothing";
                REX::INFO("left equip: after the load: LeftHand {:08X}, drawn {}, models right {} left {}, "
                          "records set {} -> {}", left_id, drawn, models.right, models.left, records, what);
                if (step == A::UndoRecords) {
                    REX::INFO("left equip: {}", game::UndoHandSlots());
                    left_wanted_ = false;
                    left_equipped_ = false;
                } else if (step == A::Keep) {               // the game built both hands itself
                    left_equipped_ = true;
                    left_wanted_ = true;
                    left_report_id_ = left_id;
                    left_report_at_ = game::Now() + 1.0;
                } else if (step == A::Redo) {
                    REX::INFO("left equip: {:08X} equipped again; {}", left_id, game::LeftRestorePrepare(left_id));
                    left_equipped_ = false;
                    left_restore_id_ = left_id;
                    left_wanted_ = true;                   // the dual stance (if off), then StartLeftEquip
                    // soon, so it is done before the player draws (owner's 14:17 run: drawn 1 s after the load)
                    left_equip_due_ = game::Now() + (dual_applied_ == 1 ? 0.5 : 1.2);
                }
              });
            });
            if (!asked) REX::INFO("left equip: after the load: IsWeaponDrawn not dispatched");
        });
    }
    if (const double due = left_equip_due_.load(); due >= 0.0 && now >= due) {
        left_equip_due_ = -1.0;
        if (left_wanted_.load() && !left_equipped_.load()) StartLeftEquip();
    }
    if (const double due = left_same_copy_at_.load(); due >= 0.0 && now >= due) {
        left_same_copy_at_ = -1.0;
        if (left_equipped_.load()) DoLeftCopy(combat::LeftCopy::Action::Make);
    }
    if (const double due = left_report_at_.load(); due >= 0.0 && now >= due) {
        left_report_at_ = -1.0;
        game::LeftEquipReport(left_report_id_.load(), [](const std::string& s) { REX::INFO("left equip: {}", s); });
    }
    if (copy_on && now >= copy_report_at_ && copy_reports_ < 40) {
        copy_report_at_ = now + 2.0;
        if (const auto r = game::LeftCopyReport(); !r.empty()) {
            ++copy_reports_;
            REX::INFO("left copy where: {}", r);
        }
    }
    // the poll counts once the after-load restore is done (as before); the copy counts at once, and its going off is
    // applied too (without S2SWeapons.esm the restore never finishes)
    const bool poll_ready = restore_ == 0 && dual_polled_ >= 0;
    const bool copy_changed = copy_on != copy_dual_prev_;
    copy_dual_prev_ = copy_on;
    if (poll_ready || copy_on || copy_changed) {
        const bool effective = (poll_ready && dual_polled_ == 1) || copy_on;
        if (const int worn = effective ? 1 : 0; worn != dual_applied_) {
            dual_applied_ = worn;
            std::vector<combat::Command> more;
            {
                std::scoped_lock l(lock_);
                more = controller_.on_dual_worn(worn == 1, now);
            }
            if (!more.empty()) REX::INFO("dual wield: left blade {}{} -> stance {}", worn ? "worn" : "off",
                                         copy_on ? " (left-hand weapon)"
                                                 : weapon_dual_.load() == 1 ? " (the weapon's keyword)" : "",
                                         worn ? controller_.config().dual_stance_keyword : "before");
            if (worn && settings_.dual_debug && dumps_ < 3) {   // the player's 3D (a ~1 s hitch: debug only)
                ++dumps_;
                REX::INFO("dual wield: player 3D (looking for '{}'):{}", settings_.left_blade_node,
                          game::DumpPlayer3D(500));
                if (dumps_ == 1) REX::INFO("dual wield: bone search:{}", game::DumpBoneSearch());
            }
            cmds.insert(cmds.end(), more.begin(), more.end());
        }
    }
    if (const int d = drawn_answer_.exchange(-1); d >= 0) {
        std::scoped_lock l(lock_);
        if (const auto a = left_blade_.on_drawn(d == 1); a != LB::None) left_action_ = static_cast<int>(a);
    }
    // the pair weapon's left blade onto the left hand (every frame; the game places only the right-hand weapon)
    if (!settings_.left_hand_node.empty() && weapon_dual_.load() == 1) {
        if (follow_invalid_.exchange(false)) game::InvalidateBoneFollow();
        const int st = game::FollowBone(settings_.left_hand_node, settings_.left_hand_bone);
        if (st == 1 && follow_reports_ < 6 && now >= follow_report_at_) {
            if (follow_report_at_ > 0.0) {
                ++follow_reports_;
                REX::INFO("dual wield: left blade follow: {}", game::BoneFollowReport());
            } else {
                game::BoneFollowReport();                       // start counting
            }
            follow_report_at_ = now + 5.0;
        }
        if (st != follow_state_ && follow_logs_ < 20) {
            ++follow_logs_;
            REX::INFO("dual wield: pair weapon's '{}' {}", settings_.left_hand_node,
                      st == 1 ? "follows " + settings_.left_hand_bone
                      : st == 0 ? std::string("or the bone not found (yet)") : std::string("not reachable (no 3D)"));
        }
        follow_state_ = st;
    }
    // put the blade away / back (the animation events and the drawn answer above decide; main thread)
    if (const auto a = static_cast<LB>(left_action_.exchange(0)); a != LB::None) {
        const auto id = blade_id_.load();
        const bool put_on = a == LB::Unpark;
        ++poll_gen_;                                  // older poll answers no longer count
        // The game's answer is only logged: owner's run 2026-10-26, the unequip answered false and still took the
        // blade off. The next poll says whether it is worn (LeftBlade decides from that).
        const bool ok = id && game::EquipForm(id, put_on);
        if (!id) {
            std::scoped_lock l(lock_);
            left_blade_.on_failed(a);
        }
        if (left_logs_ < 20 || !id) {
            ++left_logs_;
            REX::INFO("dual wield: left blade {:08X} {} (the game answered {}){}", id,
                      put_on ? "put on (drawn)" : "taken off (sheathed)", ok, id ? "" : ": not known which blade");
        }
    }
    Run(std::move(cmds));
    if (settings_.list_effect_forms && !effects_listed_) {
        auto* player = game::Player();
        if (player && player->parentCell) {
            effects_listed_ = true;
            auto best = game::ListSparkForms();
            if (!best.empty()) auto_effect_ = best;
        }
    }
    game::CleanupEffects();
    Lock::Get().Update();                                    // main thread (the input hook)
    if (keyword_check_due_ >= 0.0 && now >= keyword_check_due_) {
        keyword_check_due_ = -1.0;
        if (keyword_checks_logged_ < 20) {
            ++keyword_checks_logged_;
            std::string line;
            for (const auto& k : keyword_check_) {
                const int has = game::HasKeyword(k);
                line += std::format(" {} {}", k, has < 0 ? "(not found)" : has ? "yes" : "no");
            }
            REX::INFO("keywords on the player:{}", line);
        }
        keyword_check_.clear();
    }
    if (settings_.ghost_during_iframes && invulnerable != ghost_) {
        ghost_ = invulnerable;
        SFSE::GetTaskInterface()->AddTask([g = ghost_]() { game::SetGhost(g); });
    }
}

void Plugin::Run(std::vector<combat::Command> commands) {
    if (commands.empty()) return;
    const std::string stamina = settings_.stamina_value;
    const int limit = settings_.log_commands;
    SFSE::GetTaskInterface()->AddTask([this, cmds = std::move(commands), stamina, limit]() {
        using K = combat::Command::Kind;
        for (const auto& c : cmds) {
            std::string result;
            switch (c.kind) {
                case K::SendEvent:
                    result = game::SendEvent(c.name) ? "taken by the graph" : "not taken by the graph";
                    break;
                case K::SetVariable:
                    result = game::SetVariable(c.variable) ? std::format("{} = {} dispatched", c.variable.name, c.variable.value)
                                                           : std::format("{}: not dispatched", c.variable.name);
                    break;
                case K::AddKeyword:
                case K::RemoveKeyword:
                    result = game::SetKeyword(c.name, c.kind == K::AddKeyword) ? "dispatched" : "failed";
                    if (std::find(keyword_check_.begin(), keyword_check_.end(), c.name) == keyword_check_.end())
                        keyword_check_.push_back(c.name);
                    keyword_check_due_ = game::Now() + 0.5;     // the VM runs the call within a frame or two
                    break;
                case K::SpendStamina:
                    if (!stamina.empty()) game::DamageActorValue(stamina, c.amount);
                    result = stamina.empty() ? "no stamina value set" : std::format("{}", c.amount);
                    break;
                case K::Log: REX::INFO("{}", c.name); continue;
                case K::RestoreHealth:
                    game::DamageActorValue("Health", -c.amount);           // a negative damage gives it back
                    result = std::format("{:.0f}", c.amount);
                    break;
                case K::ActorEvents: result = game::SendActorEvents(c.target, c.name); break;
                case K::DeferKill:
                    result = game::DeferKill(c.amount != 0.0f) ? (c.amount != 0.0f ? "on" : "off") : "not dispatched";
                    break;
                case K::Feedback: {
                    result = c.name.empty() ? "no message" : (game::Notify(c.name) ? "message" : "message not dispatched");
                    PlayEffect(c.target, result);
                    if (settings_.timed_block_shake > 0.0f)
                        result += game::ShakeCamera(settings_.timed_block_shake, settings_.timed_block_shake_time)
                                      ? "; shake" : "; shake not dispatched";
                    break;
                }
                case K::ClashBegin:
                case K::ClashEnd:
                case K::Notify:
                case K::Shake:
                case K::Spark:
                case K::Guard:
                case K::ActorVariable:
                    result = "a clash command (S2SClash carries these out): ignored";
                    break;
                case K::ToggleLock: Lock::Get().Toggle(); result = "lock-on toggled (result in the lock-on line)"; break;
                case K::SwitchTarget: Lock::Get().Switch(c.dx, c.dy); result = "switch"; break;
                case K::UnequipWeapon:
                    reequip_hold_.on_unequip(game::Now());         // the pair weapon's keyword is off meanwhile
                    follow_invalid_ = true;
                    ++poll_gen_;
                    result = game::UnequipWeapon([](const std::string& r) { REX::INFO("stance re-equip: {}", r); })
                                 ? "dispatched" : "not dispatched";
                    break;
                case K::EquipWeapon:
                    reequip_hold_.on_equip(game::Now());
                    follow_invalid_ = true;
                    ++poll_gen_;
                    result = game::EquipWeapon([](const std::string& r) { REX::INFO("stance re-equip: {}", r); })
                                 ? "dispatched" : "not dispatched";
                    break;
            }
            // the clash's per-press shakes, sparks and guard refreshes would fill the command log in one clash
            const bool chatty = c.kind == K::Shake || c.kind == K::Spark;
            if (!chatty && logged_commands_.fetch_add(1) < limit)
                REX::INFO("command: {} {} -> {}", kind_name(c.kind), c.name, result);
        }
    });
}

void Plugin::PlayEffect(std::uint32_t toward, std::string& result) {
    std::string effect = settings_.timed_block_effect.empty() ? auto_effect_ : settings_.timed_block_effect;
    if (effect.empty()) {
        result += "; no effect (none named, no spark set found)";
        return;
    }
    // a comma-separated list: the first that plays wins (each tried with every aim)
    std::vector<std::string> list;
    std::size_t start = 0;
    while (start <= effect.size()) {
        auto end = effect.find(',', start);
        if (end == std::string::npos) end = effect.size();
        std::string one = effect.substr(start, end - start);
        while (!one.empty() && one.front() == ' ') one.erase(one.begin());
        while (!one.empty() && one.back() == ' ') one.pop_back();
        if (!one.empty()) list.push_back(one);
        start = end + 1;
    }
    if (list.empty()) return;
    const std::vector<std::string> rest(list.begin() + 1, list.end());
    result += "; effect " + game::PlayImpactToward(list[0], settings_.timed_block_effect_node, toward, false, rest);
}

// ---------------------------------------------------------------------------------------------- the clash add-on
namespace {
void SvcRegister(const api::ClashCallbacks* cb) {
    if (!cb || cb->version != api::kVersion) {
        REX::ERROR("S2SClash's callbacks are version {}, this S2SCombat needs {}: not used", cb ? cb->version : 0,
                   api::kVersion);
        return;
    }
    Plugin::Get().RegisterClash(cb);
    REX::INFO("S2SClash registered: weapon clashes on");
}
bool SvcLockHold(std::uint32_t id, float yaw, float pitch, bool fixed) {
    return Lock::Get().Hold(id, yaw, fixed ? std::optional<float>(pitch) : std::nullopt);
}
void SvcLockRelease(const char* why) { Lock::Get().Release(why ? why : "S2SClash"); }
void SvcLockClearOffset() { Lock::Get().ClearOffset(); }
void SvcPlayEffect(std::uint32_t toward) {
    std::string ignored;
    Plugin::Get().PlayEffect(toward, ignored);
}
std::uint32_t SvcAttackKey() { return Plugin::Get().ControllerConfig().attack_key; }
std::uint32_t SvcPowerKey() { return Plugin::Get().ControllerConfig().power_key; }
std::uint32_t SvcMoveKey(int i) {
    const auto& k = Plugin::Get().ControllerConfig().move_keys;
    return i >= 0 && i < 4 ? k[static_cast<std::size_t>(i)] : 0;
}
}  // namespace

const api::CombatServices* Services() {
    static const api::CombatServices services = [] {
        api::CombatServices s;
        s.register_clash = &SvcRegister;
        s.lock_hold = &SvcLockHold;
        s.lock_release = &SvcLockRelease;
        s.lock_clear_offset = &SvcLockClearOffset;
        s.play_effect = &SvcPlayEffect;
        s.attack_key = &SvcAttackKey;
        s.power_key = &SvcPowerKey;
        s.move_key = &SvcMoveKey;
        return s;
    }();
    return &services;
}

void Plugin::CastLog(const std::string& line) {
    if (cast_lines_ >= settings_.cast_log) return;
    if (++cast_lines_ == settings_.cast_log) REX::INFO("casting: log limit (iCastLog) reached");
    REX::INFO("casting: {}", line);
}

// Hand casting probe (docs/magic/README.md "Hand casting"): every frame, each hand's caster is read and its state
// changes logged; with a cast key held the hand's HandCast decides what to ask the game's caster for.
void Plugin::TickCasting(double now) {
    static const char* hand_name[2] = {"left", "right"};
    if (cast_cut_.exchange(false)) {
        for (int i = 0; i < 2; ++i) {
            if (!cast_held_[i].exchange(false)) continue;
            hands_[i].cancel();
            CastLog(std::format("{} hand: a menu opened over the held cast key: let go, the cast is cancelled",
                                hand_name[i]));
        }
        std::scoped_lock l(lock_);
        for (auto& a : spell_attack_) a.cut();
    }
    if (cast_pressed_.exchange(false) && cast_dumps_ < 20) {
        ++cast_dumps_;
        CastLog("player's spell pointers:" + game::DumpSpellSlots());
    }
    for (int i = 0; i < 2; ++i) {
        const auto c = game::ReadCaster(i);
        const int state = c.ok ? c.state : -1;
        if (state != cast_state_[i] || (!c.ok && c.why != cast_why_[i])) {
            if (c.ok)
                CastLog(std::format("{} hand {} -> {} (casting {:08X}, timer {:.2f})", hand_name[i],
                                    combat::caster_state_name(cast_state_[i]), combat::caster_state_name(state),
                                    c.casting, c.timer));
            else
                CastLog(std::format("{} hand: {}", hand_name[i], c.why));
            cast_state_[i] = state;
            cast_why_[i] = c.why;
        }
        if (settings_.cast_key[i] == 0 && !(i == 1 && settings_.spell_attack)) continue;
        if (!c.ok && c.why != "no caster yet") continue;          // something unexpected: read only
        const bool held = cast_held_[i];
        if (!held && !hands_[i].active()) continue;               // nothing to do: no spell lookups every frame
        std::uint32_t spell = settings_.cast_spell[i] ? settings_.cast_spell[i] : game::SelectedSpell(i);
        int type = 1;
        std::string name;
        if (spell && !game::SpellInfo(spell, &type, &name)) spell = 0;
        if (held && !hands_[i].active() && !spell) {
            if (!cast_stall_logged_[i]) CastLog(std::format("{} hand: no spell to cast (uCastSpell{} or EquipSpell)",
                                                            hand_name[i], i ? "Right" : "Left"));
            cast_stall_logged_[i] = true;
            continue;
        }
        const bool was_waiting = hands_[i].waiting_for_clip();
        if (cast_fire_event_[i].exchange(false) && was_waiting) {
            hands_[i].on_fire_event();
            CastLog(std::format("{} hand: the release clip's SpellFire{}Hand arrived", hand_name[i], i ? "Right" : "Left"));
        }
        const auto action = hands_[i].step(held, c.ok ? c.state : 0, static_cast<combat::CastType>(type), now);
        if (was_waiting && !hands_[i].waiting_for_clip() && action == combat::CastAction::None)
            CastLog(std::format("{} hand: the caster left Ready during the release clip ({}): the game fired it itself",
                                hand_name[i], combat::caster_state_name(c.ok ? c.state : -1)));
        if (const auto cue = hands_[i].take_cue(); cue != combat::AnimCue::None) {
            const auto ev = std::format("S2S_Cast{}{}", i ? "Right" : "Left", combat::anim_cue_name(cue));
            const bool taken = game::SendEvent(ev);
            CastLog(std::format("{} hand move {}: {} {}", hand_name[i], combat::anim_cue_name(cue), ev,
                                taken ? "taken by the graph" : "not taken"));
            // no release move (no clip for this hand, or the graph refused it): fire now instead of waiting
            if (cue == combat::AnimCue::Release && !taken) hands_[i].on_fire_event();
        }
        if (action == combat::CastAction::Request) cast_stall_logged_[i] = false;
        if (action != combat::CastAction::None) {
            const int code = action == combat::CastAction::Request ? 1 : action == combat::CastAction::Fire ? 2 : 3;
            std::string r = game::CasterCommand(i, code, spell, settings_.cast_skip_checks);
            // the caster still holds the last cast's spell ("Already Casting a different spell"): clear it, ask again
            if (code == 1) {
                if (const auto after = game::ReadCaster(i); after.ok && after.state == 8) {
                    r += "; busy, interrupt: " + game::CasterCommand(i, 3, 0);
                    r += "; again: " + game::CasterCommand(i, 1, spell, settings_.cast_skip_checks);
                }
            }
            CastLog(std::format("{} hand {} {:08X} {} (type {}): {}", hand_name[i], combat::cast_action_name(action),
                                spell, name, type, r));
        }
        if (!cast_stall_logged_[i] && c.ok && hands_[i].stalled(c.state, now)) {
            cast_stall_logged_[i] = true;
            CastLog(std::format("{} hand: requested 1 s ago, still {} (never started charging)", hand_name[i],
                                combat::caster_state_name(c.state)));
        }
    }
    // The body faces the aim while a hand casts (Skyrim's third person). Starfield's third-person camera turns on its
    // own, so the cast went along the camera while the body faced elsewhere (Claude's run 2026-12-09). Not while the
    // lock-on holds the view (it steers on its own) or outside the third-person camera (CameraYaw: nullopt).
    const bool casting = cast_held_[0] || cast_held_[1] || hands_[0].active() || hands_[1].active();
    const float dt = cast_turn_last_ < 0 ? 0.0f : static_cast<float>(std::min(0.1, now - cast_turn_last_));
    cast_turn_last_ = now;
    if (!casting) cast_turning_ = false;
    if (casting && settings_.cast_turn_rate > 0 && !Lock::Get().active()) {
        auto* player = game::Player();
        if (const auto aim = Lock::Get().CameraYaw(); player && aim) {
            const float before = player->data.angle.z;
            player->data.angle.z = combat::cast_turn_yaw(before, *aim, dt, settings_.cast_turn_rate);
            if (!cast_turning_ && cast_turn_logs_ < 20) {
                ++cast_turn_logs_;
                CastLog(std::format("body turns toward the aim: camera yaw {:.1f} deg, body {:.1f} deg", *aim * 57.29578f,
                                    before * 57.29578f));
            }
            cast_turning_ = true;
        }
    }
    // the casting graph variables the caster sets (RequestCastImpl: bWantCast<hand>) and the graph would set
    bool v[4] = {};
    int sig = 0;
    static const char* vars[4] = {"bWantCastLeft", "bWantCastRight", "bLeftHandCasting", "bRightHandCasting"};
    for (int k = 0; k < 4; ++k) sig |= (game::GraphBool(vars[k], v[k]) ? (v[k] ? 2 : 1) : 0) << (2 * k);
    if (sig != cast_graph_) {
        cast_graph_ = sig;
        std::string s;
        for (int k = 0; k < 4; ++k) {
            const int b = (sig >> (2 * k)) & 3;
            s += std::format(" {} {}", vars[k], b == 0 ? "(none)" : b == 2 ? "1" : "0");
        }
        CastLog("graph:" + s);
    }
}

}  // namespace s2s::sfse
