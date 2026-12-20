# Why the player turns with the camera mid-swing (Starfield 1.16.244)

Claude, 2026-12-20. Starfield.exe 1.16.244 (MD5 0a73ecdc1d54b14a91818cddeb03aa9e) in the owner's analysed Ghidra
project "Starfiled 44", queried headless with `scripts/re/ghidra_query.py`.

## Question
In Skyrim a swing keeps the facing its animation gives the character; in Starfield the converted swings turn the body
toward wherever the camera points while they play (owner, 2026-12-20). What makes it follow the camera?

## Findings
- **verified (code):** `FUN_1412c8d30(controls, source, char align, float out[])` is the player's camera alignment.
  At its end, when aligning, `out[6] = controls+0x64` (the camera's yaw this frame) and `player+0x1014 = 1`; when not,
  `out[6] = 0`, `controls+0x2f2 = 1`, `player+0x1014 = 0`.
- **verified (code):** its only caller, the movement handler `FUN_1412c5e60` (call at `0x1412c629e`), passes
  `align = 1` for the player unless `player+0x112a & 8`. So the player aligns every frame, attacks included.
- **verified (code):** inside, `align` is replaced only when the graph reports clip flag `0x800` (`FUN_140f0c480`):
  then the graph variable `LockAlignementToCameraDuringTurnAnimation` (bool, default true when missing) decides.
  `biped_idlelocomotion.agx` sets that variable with an Evaluate Condition Variable node:
  `(iSyncIdleLocomotion!=0 & ShouldUseTurnOnSpotGraph=0)`.
- **verified (code):** the descriptor flag names, in bit order (`FUN_140202360`): 0 Block Translation, 1 Block
  Rotation, 2 No IK, 3 Additive, 4 Motion Driven, 5 Animation Driven, 6 Ragdoll, 7 Allow Rotation, 8 Equip Not OK,
  9 Is Attack Not Ready, 10 Is Sprinting, 11 Turn Animation (0x800), ... Table bit 5 matches Animation Driven on
  30960 vanilla clips, bit 7 Allow Rotation on 629 (earlier).
- **verified (game, owner 2026-12-20):** clearing Allow Rotation on the mace swings (descriptor, tables,
  DisableAllowRotation over the clip) stopped the game's StartAllowRotation events (log) but the body still followed
  the camera. Adding "Turn Animation" (descriptor + table bit 0x800) to the swings changed nothing either.
- "Cumulative Rotation" is a descriptor flag found only on gun clips with spinning parts (revolver cylinders); not
  tried yet for the mace's 396-degree third swing.

## Change
S2SCombat wraps the call at `0x1412c629e` and scales `out[6]` by `fAttackTurnScale` while a melee attack plays
(AttackStart .. AttackEnd): 0 keeps the animation's facing. **Unresolved** until the owner's run: whether zeroing
`out[6]` alone keeps the character still and the camera free.

## Owner's run 2026-12-20 13:19 (heading hold)
- **verified (log):** during swings the alignment call ran with `align = 0` and `out[6] = 0`; the game moved the
  heading by at most 1.5 degrees a frame. Holding `Actor::data.angle.z` kept the feet planted, but the owner saw the
  upper body and head still turning toward the camera.
- **verified (data):** player_melee.agx has a "Dual Direct At" node (source bone DirectAt, chest C_Chest, head C_Head,
  Aim Vector Variable AimAtLocation, No Aim Variable bNoAim, No Head Track Variable bNoHeadTrack, outputs
  DirectAtHeadingVar / DirectAtPitchVar / LookAtHeadingVar). directat.agx blends look-direction poses by
  DirectAtHeadingVar (-3.14..3.14) and DirectAtPitchVar. The DirectAt bone points straight ahead (x axis, 0 degrees
  against Root) in Starfield's swings and in ours alike.
- **supported hypothesis:** the twist toward the camera is that node; with a 396-degree body spin the heading offset
  it computes wraps at +-180 degrees, which would flip the twist between sides at the end of the third swing.
  Next build logs bNoAim / bNoHeadTrack / DirectAtHeadingVar during swings and sets both switches (bAttackNoLook).

## Owner's run 2026-12-20 13:29 (look switches): fixed
- **verified (game):** owner: "The third swing DID NOT cut and twist that time" (heading hold + bNoAim / bNoHeadTrack
  set by the plugin for each attack).
- **verified (log):** at AttackStart bNoAim was 1 (our clips' window) but bNoHeadTrack 0, LookAtHeadingVar non-zero:
  the head track was on. With bNoHeadTrack 1 the look outputs stayed 0. bNoAim fell back to 0 about 0.4 s into a
  swing and DirectAtHeadingVar still stayed 0.
- Conclusion (**supported**): the twist toward the camera and the end-of-spin cut came from the head track of
  "Dual Direct At" (bNoHeadTrack was never set); the run before, with only the heading held, still twisted.
