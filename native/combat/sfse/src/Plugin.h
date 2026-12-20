// The plugin's state: settings, the controller, and the bridge from game callbacks to controller calls and back.
#pragma once

#include "ClashApi.h"
#include "s2s/controller.h"
#include "s2s/hand_cast.h"
#include "s2s/left_blade.h"
#include "s2s/left_copy.h"

namespace s2s::sfse {

struct Settings {
    bool enabled = true;
    int log_input = 40;             // first N key / button events written to the log (device, code, user event)
    int log_events = 300;           // first N animation events of the player written to the log (tag, payload)
    bool ghost_during_iframes = true;   // Actor.SetGhost while i-frames run (until a hit hook exists)
    std::string stamina_value;      // actor value EditorID the dodge cost uses ("" = no cost)
    int log_menus = 60;             // first N menu open / close events written to the log (to check the menu names)
    int log_hits = 30;              // first N hits on the player written to the log (attacker, weapon, attack event)
    int log_commands = 60;          // first N actions carried out (event sent, keyword set, lock) with their result
    int perf_seconds = 60;          // for this long after loading, the plugin's own time per frame / event every 10 s
                                    // (and the frame times); -1 = all session
    bool probe_layout = false;      // find BSAnimationGraphEvent's layout again (after a game update moved it)
    // Timed-block feedback: an impact effect (ImpactDataSet EditorID; "" = the best spark set found by the list),
    // played from this node of the player toward the attacker, and a camera shake (strength, seconds; 0 = none).
    std::string timed_block_effect;
    std::string timed_block_effect_node = "Weapon";
    float timed_block_shake = 0.4f, timed_block_shake_time = 0.15f;
    bool list_effect_forms = true;  // once per session: log the spark-like impact sets / explosions the game has
    // Preview: each press plays the next impact data set onto the floor and shows its form ID (to find the sparks for
    // sTimedBlockEffect by eye); the other key goes back one. 0 = off. Key codes as in [Keys].
    std::uint32_t effect_next_key = 0, effect_prev_key = 0;
    // Dual wield: the worn left blade is taken off when the weapon is sheathed and put on again when it is drawn
    // (s2s/left_blade.h). left_blade_node: part of the blade's node name, for the 3D listing in the log.
    std::string left_blade_node = "longsword_left";
    bool hide_left_sheathed = true;
    // The pair weapon (both blades in one weapon): its left blade node is moved onto this bone every frame while the
    // weapon carries the dual keyword. Empty = off.
    std::string left_hand_node;                     // off by default: the game draws the weapon from its own copy
    bool dual_debug = false;                        // the 3D listing / bone search when dual turns on (slow: ~1 s)
    std::string left_hand_bone = "L_Wrist";
    // Left-hand copy test (s2s/left_copy.h): the key (0 = off), the right weapon node, the left nodes to try.
    std::uint32_t left_copy_key = 0;
    std::string left_copy_weapon_node = "Weapon";
    std::string left_copy_nodes = "L_Wrist, WeaponLeft";
    std::string left_copy_model;                                  // "" = first child not in left_copy_skip
    std::string left_copy_skip = "R_HandIk, L_HandIk";
    bool left_copy_dual = true;                    // the dual moveset while a copy is on
    std::string left_copy_grip_node = "L_Wrist";   // under this node the copy is held at the left grip ("" = never)
    int left_copy_turn = 0;                        // 0..23: s2s/left_copy.h turn()
    float left_copy_rotation[3] = {0, 0, 0};       // degrees about x, y, z, after the turn
    std::uint32_t left_copy_turn_key = 0;          // steps through the 24 turns while a copy is on (0 = off)
    // Native left-hand equip test: the key (0 = off), the weapon (0 = the one in the right hand), and whether its
    // BothHands slot is switched to EitherHand in memory first.
    std::uint32_t left_equip_key = 0;
    std::uint32_t left_equip_weapon = 0;
    bool left_equip_either_hand = true;
    bool left_equip_grip = true;                   // the game's left model moved to L_Wrist at the grip
    bool left_equip_grip_fp = true;                // ... in the 1st-person 3D too
    bool left_equip_same_copy = true;              // same weapon in both hands: the clone shows the left one
    bool log_weapon_attach = false;                // log the player's weapon attach / detach calls (Hooks.cpp)
    // Hand casting probe ([Casting], docs/magic/README.md "Hand casting", s2s/hand_cast.h): each hand's caster state
    // and the casting graph variables logged on change; a hand's key held charges its spell, let go fires it
    // (fire and forget) or stops it (concentration). Spell 0 = the hand's selected spell (Actor +0x328 + hand * 8).
    bool cast_probe = false;
    std::uint32_t cast_key[2] = {0, 0};             // left, right (0 = off)
    std::uint32_t cast_spell[2] = {0, 0};           // form IDs
    bool cast_hide_keys = true;                     // the cast keys do not reach the game's own controls
    bool cast_skip_checks = false;                  // the caster's cast check passes (cost, conditions): probe only
    bool cast_no_hand_action = true;                // the player's hand casts send no ActionLeft/RightAttack (block, punch)
    int cast_log = 400;                             // log lines at most
    float cast_turn_rate = 12.0f;                   // the body turns to the camera's aim while a hand casts (0 = off)
    // How much of the camera's turn the character takes while a melee attack plays (AttackStart .. AttackEnd):
    // 0 = locked into the animation as in Skyrim, 1 = Starfield's own (the body follows the camera). Applied in the
    // player's camera alignment (Starfield 1.16.244 0x1412c8d30, its one call at +12C629E; Hooks.cpp).
    float attack_turn_scale = 0.0f;
    // bNoAim and bNoHeadTrack set while a melee attack plays (the Dual Direct At chest / head twist toward the camera)
    bool attack_no_look = true;
    bool cast_animations = true;                    // the casting moves (S2S_Cast<Hand><Cue> events, scripts/magic/cast_pack.py)
    float cast_charge_time = 0.5f;                  // seconds of charge move before the ready move
    float cast_fire_timeout = 0.4f;                 // seconds the release waits for the clip's SpellFire before firing
    bool spell_attack = true;                       // a drawn spell weapon's button casts with its hand
    // the spell weapons' keywords (S2SStances.esm), left and right: GetEquippedWeapon(1) / (0) carrying it
    std::string spell_keyword[2] = {"S2S_AnimMagicLeft", "S2S_AnimMagicRight"};
};

class Plugin {
public:
    static Plugin& Get();

    void LoadSettings(const std::string& ini_path);
    const Settings& settings() const { return settings_; }
    // for the timing report (Hooks.cpp): the native left weapon on, a menu open
    bool left_weapon_on() const { return left_equipped_.load(); }
    bool menu_open() const { return menus_.blocked(); }

    // Game callbacks (Hooks.cpp). Input and tick come on the main thread; animation events may not.
    // true: hide this key event from the game (Controller::last_key_consumed)
    bool OnButton(std::uint32_t key, bool down, std::string_view user_event, std::uint32_t device,
                  std::int32_t id_code, float value, float held);
    // true: a press of `key` now must not reach the game's own controls (Controller::hides_power_press), in gameplay only
    bool HidesPowerPress(std::uint32_t key);
    std::uint32_t PowerKey() const { return controller_.config().power_key; }
    // A spell weapon's button (combat::spell_button_hand: PrimaryAttack the right hand's, SecondaryAttack the left
    // hand's): the hand, or -1. While that hand's spell weapon is drawn the game's controls must not see it (Hooks.cpp
    // ControlsInput; game test 2026-12-10: with only the UI-side answer the press punched).
    int SpellButtonHand(std::uint32_t key, std::string_view user_event) const {
        if (!settings_.enabled || !settings_.cast_probe || !settings_.spell_attack) return -1;
        const int h = combat::spell_button_hand(user_event, key == combat::key_from_mouse(0),
                                                key == combat::key_from_mouse(1));
        return h >= 0 && !settings_.spell_keyword[h].empty() ? h : -1;
    }
    bool SpellWeaponDrawn(int hand) const { return spell_weapon_[hand].load() == 1 && weapon_drawn_.load() == 1; }
    bool AnySpellWeaponDrawn() const { return SpellWeaponDrawn(0) || SpellWeaponDrawn(1); }
    // settings().attack_turn_scale while a melee attack plays, else 1 (see Settings::attack_turn_scale)
    float AttackTurnScale() const;
    void TickAttackTurn();
    void NoteHiddenKey();                   // logged (first iLogCommands): an event kept from the game's controls
    void OnStick(float x, float y);
    void OnAnimEvent(std::string_view tag, std::string_view payload);
    void OnMenu(std::string_view name, bool opening);
    // The player was hit (TESHitEvent, after the game handled the hit).
    void OnHit(std::string_view attack_event, std::uint32_t aggressor, std::uint32_t weapon);
    bool Blocking(bool* graph_state = nullptr);
    // The player hit another actor (TESHitEvent): passed to the clash add-on (bForceClashOnHit).
    void OnPlayerHit(std::uint32_t target);
    // The weapon clash add-on (S2SClash.dll, src/ClashApi.h): its callbacks once it registered, else none.
    void RegisterClash(const api::ClashCallbacks* cb) { clash_ = cb; }
    const api::ClashCallbacks* Clash() const { return clash_.load(); }
    bool ClashActive() const { auto* c = clash_.load(); return c && c->active(); }
    // A clash runs and this key press / the left stick must not reach the game's controls.
    bool ClashHidesKey(std::uint32_t key, std::string_view user_event) const;
    bool ClashHidesMovement() const { auto* c = clash_.load(); return c && c->hides_movement(); }
    const combat::ControllerConfig& ControllerConfig() { return controller_.config(); }
    void PlayEffect(std::uint32_t toward, std::string& result);   // the sTimedBlockEffect list (timed block, clash sparks)
    void Tick();
    // Animation events stop being read (the layout check in Hooks.cpp failed): logged once.
    void DisableAnimEvents(std::string_view why);

private:
    void Run(std::vector<combat::Command> commands);     // carried out on the main thread
    void DoLeftCopy(combat::LeftCopy::Action a);          // queued on the main thread; reports back to left_copy_
    void StartLeftEquip();                                // the native left equip (Papyrus right weapon, then a task)
    combat::PlayerState State();
    void TickCasting(double now);                        // main thread
    void CastLog(const std::string& line);

    // hand casting (index 0 left, 1 right = the game's casting sources)
    combat::HandCast hands_[2];
    std::atomic_bool cast_fire_event_[2] = {false, false};   // SpellFireLeftHand / RightHand seen (any thread)
    std::atomic_bool cast_held_[2] = {false, false};
    std::atomic_bool cast_cut_{false};                   // a blocking menu opened: held cast keys count as let go
    combat::SpellReadyKeeper spell_ready_;               // the drawn spell weapon stays in the Ready mood
    int spell_ready_logs_ = 0;
    combat::SpellAttack spell_attack_[2];                // each hand's spell weapon button as its cast key (lock_)
    std::atomic_int spell_weapon_[2] = {-1, -1};         // the hand holds its spell weapon (-1 not known yet)
    std::atomic_bool left_spell_{false};                 // the native left weapon asked for is the left spell weapon
    std::atomic_int weapon_drawn_{-1};                   // weaponDraw / weaponSheathe, or Papyrus IsWeaponDrawn
    std::atomic<double> attack_since_{-1.0};             // game::Now() of the playing attack's AttackStart, -1 = none
    bool attack_yaw_held_ = false;                       // TickAttackTurn holds the heading (main thread only)
    float attack_yaw_ = 0.0f;
    int attack_turn_logs_ = 0;
    int attack_look_frame_ = 0;
    bool attack_no_aim_before_ = false, attack_no_head_before_ = false;
    std::atomic_bool spell_changed_{false};
    double spell_poll_at_ = 0.0;
    bool spell_missing_logged_[2] = {false, false};
    std::atomic_bool cast_pressed_{false};               // a cast key went down: the spell slots go to the log
    int cast_state_[2] = {-2, -2};
    std::string cast_why_[2];
    bool cast_stall_logged_[2] = {false, false};
    int cast_graph_ = -1, cast_lines_ = 0, cast_dumps_ = 0;
    double cast_turn_last_ = -1.0;                       // last frame the body turned (dt)
    bool cast_turning_ = false;                          // logged once per cast
    int cast_turn_logs_ = 0;

    std::mutex lock_;
    combat::Controller controller_;
    combat::MenuGate menus_;
    Settings settings_;
    std::atomic_bool anim_events_ = true;
    int logged_menus_ = 0, logged_hits_ = 0, logged_player_hits_ = 0;
    std::atomic_int logged_commands_ = 0;
    std::vector<std::string> keyword_check_;     // keywords set last: checked on the player half a second later
    double keyword_check_due_ = -1.0;
    int keyword_checks_logged_ = 0;
    float stick_x_ = 0.0f, stick_y_ = 0.0f;
    int logged_input_ = 0, logged_events_ = 0, logged_hidden_ = 0, combat_logged_ = 0;
    std::atomic<bool> block_key_{false};
    std::atomic<double> block_key_at_{-10.0};
    int block_sig_ = 0, block_logs_ = 0;
    bool effects_listed_ = false;
    int effect_preview_ = -1;
    std::string auto_effect_;
    bool ghost_ = false;
    // dual wield: the worn-keyword poll (every 0.5 s) and its last answer (-1 none yet, 0 / 1)
    double dual_poll_at_ = 0.0;
    std::atomic_int dual_worn_{-1};
    int dual_applied_ = -1;
    bool dual_missing_logged_ = false;
    // the left blade put away while sheathed (left_blade_ under lock_). A poll answer counts only if no equip /
    // unequip of the blade happened since it was asked (poll_gen_): an older one says what was worn before.
    combat::LeftBlade left_blade_;
    combat::LeftCopy left_copy_;                  // the left-hand copy test (under lock_)
    int left_copy_turn_now_ = 0;                  // the turn in use (the turn key changes it; main thread)
    int dual_polled_ = -1;                        // the worn-keyword poll's last answer (-1 none yet)
    bool copy_dual_prev_ = false;
    std::atomic_bool left_equipped_{false};       // the native left-hand equip test put a weapon on (main thread)
    std::atomic_bool left_wanted_{false};         // the key asked for a native left weapon (dual stance from here)
    std::atomic<double> left_equip_due_{-1.0};    // when to equip it (after the dual stance's re-equip)
    std::atomic<double> left_restore_at_{-1.0};   // after a load: when to check the LeftHand weapon
    std::atomic<std::uint32_t> left_restore_id_{0};   // the saved left weapon, equipped again by StartLeftEquip
    // the last right / left pair (s2s HandPair), kept in S2SCombat_LeftHand.txt beside the INI; its records are set
    // when a loading screen opens (records_set_), and the after-load check expects expected_left_ in LeftHand
    std::string left_pair_path_;
    std::atomic_bool records_set_{false};
    std::atomic<std::uint32_t> expected_left_{0};
    std::optional<combat::HandPair> ReadHandPair() const;
    void WriteHandPair(const combat::HandPair* p) const;     // nullptr: clear it
    std::atomic<double> left_report_at_{-1.0};    // when to log what is equipped (1.5 s after the equip / unequip)
    std::atomic<std::uint32_t> left_report_id_{0};
    bool left_follow_holding_ = false;            // LeftWeaponFollow still holds a moved model (main thread)
    bool left_follow_fp_holding_ = false;         // LeftWeaponFollowFirstPerson the same (main thread)
    std::atomic_bool left_same_copy_{false};      // the clone was made for a same-weapon pair (main thread)
    std::atomic<double> left_same_copy_at_{-1.0}; // when to make it (a second after the equip: the right re-equip)
    double copy_report_at_ = 0.0;                 // LeftCopyReport every 2 s while a copy is on (first 40)
    int copy_reports_ = 0;                 // a left-hand copy was on at the last Tick (bLeftCopyDual)
    std::atomic_int poll_gen_{0}, worn_gen_{0};
    std::atomic_int left_action_{0};              // a LeftBlade::Action from the animation events, done in Tick
    std::atomic_int drawn_answer_{-1};            // Papyrus IsWeaponDrawn, asked once when the blade is first worn
    std::vector<std::uint32_t> blades_;           // the left blade ARMOs (S2SWeapons.esm)
    bool blades_searched_ = false;
    std::atomic<std::uint32_t> blade_id_{0};      // the one worn (or put away by us)
    // whether a worn (ARMO) blade is on, from the previous poll: only that one is put away while sheathed (the pair
    // weapon carries the keyword too and sheathes by itself)
    std::atomic_bool armor_blade_on_{false};
    std::atomic_int weapon_dual_{-1};             // the right-hand weapon carries the keyword (the pair weapon)
    std::atomic_int armor_hits_{0};
    double blade_ident_at_ = 0.0;
    // the stance re-equip takes the weapon off for a moment: the pair weapon's keyword is not worn then, so the polls
    // wait until it is back (owner's run 2026-10-26: dual -> one-handed right after every switch)
    combat::ReequipHold reequip_hold_;           // main thread (Tick, and Run's task)
    // after a load: 1 = to ask, 2 = asked (answers_ of blades_.size() item counts), 0 = done
    int restore_ = 1;
    std::atomic_int restore_answers_{0};
    std::atomic<std::uint32_t> blade_in_bag_{0};
    int dumps_ = 0, left_logs_ = 0;
    int follow_state_ = -9, follow_logs_ = 0;      // last FollowBone result (logged on change)
    double follow_report_at_ = 0.0;
    int follow_reports_ = 0;
    std::atomic_bool follow_invalid_{false};       // set from event threads, applied in Tick
    std::atomic<const api::ClashCallbacks*> clash_{nullptr};
};

// S2SCombat's side of src/ClashApi.h: sent to every plugin at SFSE's PostLoad (main.cpp).
const api::CombatServices* Services();

}  // namespace s2s::sfse
