-- S2SCombat: the Starfield (SFSE) side of the combat plugin (docs/armor/combat-plugin-spec.md, sfse/README.md).
-- Build on Windows with Visual Studio 2022 Build Tools and xmake 3:
--   git submodule update --init --recursive
--   cd native\combat\sfse
--   xmake f -m releasedbg
--   xmake
-- The game-independent core (../src, ../include) is compiled in; its tests run anywhere with CMake (../CMakeLists.txt).
set_xmakever("3.0.0")

includes("lib/commonlibsf")

set_project("S2SCombat")
set_version("0.1.0")
set_license("MIT")
set_languages("c++23")
set_warnings("allextra")

add_rules("mode.debug", "mode.releasedbg")
add_rules("plugin.vsxmake.autoupdate")

target("S2SCombat")
    add_rules("commonlibsf.plugin", {
        name = "S2SCombat",
        author = "Skyrim2Starfield",
        description = "Skyrim modded melee combat systems (MCO / BFCO input buffer, Payload Interpreter, TK Dodge, Key Utils stances) for Starfield"
    })

    add_files("src/**.cpp", "../src/*.cpp")
    add_headerfiles("src/**.h", "../include/s2s/*.h")
    add_includedirs("src", "../include")
    set_pcxxheader("src/pch.h")

-- S2SClash: the weapon clash (Cinematic Clash style standoff) as an add-on to S2SCombat (src/ClashApi.h). Needs
-- S2SCombat installed; S2SCombat works without it. Its own INI: S2SClash.ini.
target("S2SClash")
    add_rules("commonlibsf.plugin", {
        name = "S2SClash",
        author = "Skyrim2Starfield",
        description = "Weapon clash standoffs for S2SCombat (perfect block -> locked blades, mash attack)"
    })

    add_files("clash/**.cpp", "src/Game.cpp", "../src/*.cpp")
    add_headerfiles("clash/**.h", "src/Game.h", "src/ClashApi.h", "../include/s2s/*.h")
    add_includedirs("clash", "src", "../include")
    set_pcxxheader("src/pch.h")

-- S2SDodge: the dodge alone, standalone (sfse/dodge, s2s/dodge_only.h): the same controller as S2SCombat with every
-- other system off. Not built by a plain `xmake`: `xmake build S2SDodge`. Its INI: S2SDodge.ini. Switches itself off
-- when S2SCombat.dll is loaded (both would dodge).
target("S2SDodge")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SDodge",
        author = "Skyrim2Starfield",
        description = "TK Dodge style dodging for Starfield (standalone; dodge animations through SAM)"
    })

    add_files("dodge/**.cpp", "src/Game.cpp", "../src/*.cpp")
    add_headerfiles("dodge/**.h", "src/Game.h", "../include/s2s/*.h")
    add_includedirs("dodge", "src", "../include")
    set_pcxxheader("src/pch.h")

-- S2SGrass: every converted Skyrim ground texture grows its own Skyrim grass (docs/re/ground-cover-density.md route B):
-- a hook after the game builds an overlay world's palette fills in the ground covers listed in S2SGrass.ini (written
-- by scripts/terrain/skyrim_grass_native.py --palette-hook). Not built by a plain `xmake`: `xmake build S2SGrass`.
target("S2SGrass")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SGrass",
        author = "Skyrim2Starfield",
        description = "Skyrim's grass on every converted Skyrim ground texture (overlay palette ground covers)"
    })

    add_files("grass/**.cpp")
    add_headerfiles("../include/s2s/grass_covers.h")
    add_includedirs("src", "../include")
    set_pcxxheader("src/pch.h")

-- The S2SGrass core's test (no game): `xmake build test_grass_covers` then `xmake run test_grass_covers`.
target("test_grass_covers")
    set_default(false)
    set_kind("binary")
    add_files("../tests/test_grass_covers.cpp")
    add_includedirs("../include")

-- S2SFlightDiag: a read-only diagnostic for flying creatures (docs/spikes/dragon-flight.md): logs each flying actor's
-- fly state and movement controller once a second, and whether the flight path follower ran with a path. Not built by
-- a plain `xmake`: `xmake build S2SFlightDiag`.
target("S2SFlightDiag")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SFlightDiag",
        author = "Skyrim2Starfield",
        description = "Flying-creature diagnostic log (fly state, movement controller, flight path follower)"
    })

    add_files("flightdiag/**.cpp")
    add_includedirs("src")
    set_pcxxheader("src/pch.h")

-- S2SFlight: lets flying NPCs move - gives Starfield's empty Flying character-state step the pending-state commit every
-- other state has, so the engine's own Floating request goes through (docs/spikes/dragon-flight.md). Not built by a
-- plain `xmake`: `xmake build S2SFlight`.
target("S2SFlight")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SFlight",
        author = "Skyrim2Starfield",
        description = "Flying NPCs (converted Skyrim dragons) move: commit pending character states in the Flying state"
    })

    add_files("flight/**.cpp")
    add_includedirs("src")
    set_pcxxheader("src/pch.h")

-- S2SBehavior: runs the logic converted Skyrim creatures' graphs computed in modifiers (the dragon's speed model,
-- its Flap / Feather / Glide events) from the converter's SFSE/Plugins/S2SBehavior/<race>.txt programs
-- (docs/spikes/dragon-expected-behaviour.md). Not built by a plain `xmake`: `xmake build S2SBehavior`.
target("S2SBehavior")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SBehavior",
        author = "Skyrim2Starfield",
        description = "Converted Skyrim creatures: run their behaviour-graph expressions (speed, wing events)"
    })

    add_files("behavior/**.cpp")
    add_includedirs("src", "behavior")
    set_pcxxheader("src/pch.h")

-- S2SBehavior's core test (no game): `xmake build test_behavior_program` then
-- `xmake run test_behavior_program [a program .txt from a creature build]`.
target("test_behavior_program")
    set_default(false)
    set_kind("binary")
    add_files("../tests/test_behavior_program.cpp", "behavior/program.cpp")

-- S2SCrashLog: logs the faulting module, address, registers and call stack when the game crashes
-- (SFSE/Logs/S2SCrashLog.log), for in-game tests. Not built by a plain `xmake`: `xmake build S2SCrashLog`.
target("S2SCrashLog")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SCrashLog",
        author = "Skyrim2Starfield",
        description = "Crash log for tests: faulting module, address, registers and call stack"
    })

    add_files("crashlog/**.cpp")
    add_includedirs("src")
    set_pcxxheader("src/pch.h")

-- S2SAnimTags: registers our looping clip names as looping (SAM registers every new name as play-once). Goes with the
-- creatures mod. Not built by a plain `xmake`: `xmake build S2SAnimTags`.
target("S2SAnimTags")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SAnimTags",
        author = "Skyrim2Starfield",
        description = "Registers the converted creatures' looping clips as looping"
    })

    add_files("animtags/**.cpp")
    add_includedirs("src")
    set_pcxxheader("src/pch.h")

-- S2SFrameRate: frame-rate log for tests (one line per second: fps, average and longest frame). Not built by a plain
-- `xmake`: `xmake build S2SFrameRate`.
target("S2SFrameRate")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SFrameRate",
        author = "Skyrim2Starfield",
        description = "Frame-rate log for tests"
    })

    add_files("framerate/**.cpp")
    add_includedirs("src")
    set_pcxxheader("src/pch.h")

-- S2SFlightEvents: flight-state event log for tests (flight handler calls and fly-state writes, nothing per frame).
-- Not built by a plain `xmake`: `xmake build S2SFlightEvents`.
target("S2SFlightEvents")
    set_default(false)
    add_rules("commonlibsf.plugin", {
        name = "S2SFlightEvents",
        author = "Skyrim2Starfield",
        description = "Flight-state event log for tests"
    })

    add_files("flightevents/**.cpp")
    add_includedirs("src")
    set_pcxxheader("src/pch.h")
