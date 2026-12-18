-- S2SDragonTrace: a Skyrim SE (SKSE) logger for vanilla dragons, the yardstick for the converted dragon in Starfield
-- (docs/spikes/dragon-expected-behaviour.md; owner, 2026-12-18: "maybe we need to go in and trace a skyrims dragon
-- behavior in game so you can compare"). Logs, once a second, every flying-race actor near the player (fly state,
-- height over / distance from the player in metres, speed, combat, health) and every animation event its graph sends
-- and receives, in the same units as S2SFlightDiag / S2SProbe on the Starfield side.
-- Build on Windows with Visual Studio 2022 Build Tools and xmake 3:  cd native\skyrim\dragontrace; xmake -y
set_xmakever("3.0.0")

add_requires("commonlibsse-ng")

set_project("S2SDragonTrace")
set_version("0.1.0")
set_license("MIT")
set_languages("c++23")

add_rules("mode.releasedbg")

target("S2SDragonTrace")
    add_rules("@commonlibsse-ng/plugin", {
        name = "S2SDragonTrace",
        author = "Skyrim2Starfield",
        description = "Logs vanilla dragons' flight, combat and animation events (Skyrim side of the dragon comparison)"
    })
    add_packages("commonlibsse-ng")
    add_files("src/*.cpp")
    add_syslinks("shell32", "ole32")
