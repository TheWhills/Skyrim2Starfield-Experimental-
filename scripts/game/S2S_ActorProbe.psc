Scriptname S2S_ActorProbe extends Actor
{In-game test probe (scripts/game/actor_probe.py): logs what a creature does to the Papyrus log, lines "S2SProbe ...".
Every 0.25 s: real time, position, distance and height to the player, flying, combat state and target, 3D loaded.
Every animation event in EVENTS the graph sends (re-registered after each one), and combat state changes.
Freeze check: when the creature is in a fly state and has not moved for 3 s, it sends the graph AttackEnd (the probe
plugin's IDLE 000800, via PlayIdle), then FlyStartCruise (000801) 5 s later if it is still stuck, logging whether it
moves again - the dragon's freezes (docs/spikes/dragon-flight.md, 2026-12-15).
Player hold (2026-12-19): now and then the player falls through the ground within 2 s of the test save's load (the
ground's collision is not ready yet; 4 of 46 runs, 616 m to the world's floor, then the game's rescue loading screen).
For the first 15 s after the creature appears, the player is put back where they stood whenever they drop more than
0.3 m, checked every 0.05 s; the count is logged ("player hold").
Walk check (2026-12-20): Starfield's AI walks a landed flyer only while its target is farther than the combat
inventory's +0x160 (the dragon's: 21.6 m; Ground Attack update FUN_141d33410), and the test player stands 5 - 8 m from
where it lands. 3 s after each touch-down of a creature that has flown, the player is moved 40 m away from it, at most
4 times a run; logged ("walk check"). The player is moved in 2 m steps (20 SetPosition calls, one per 0.05 s):
MoveTo, and a single 40 m SetPosition, bring up a loading screen, after which the test's spawn command places another
creature (run 93: MoveTo, each new creature's own walk check, 313 spawns; run 94: SetPosition, one). For 4 s after the
move, a fall of more than 25 m (through the ground) puts the player back where they stood.
Walk check off (2026-12-21, WALK_MOVES_MAX 0): every 2 m step still brought a loading screen (owner saw the player
backed up through repeated loads), and the AI asks for ground paths without it (runs 95 - 100: whenever the target is
out of bite range). Set WALK_MOVES_MAX above 0 to use it again.
One creature per test (2026-12-20): the first probed creature sets itself as the player's linked reference; a later
one that finds another live creature there deletes itself at once (the spawn command runs after every loading screen;
runs 93 - 95 filled with 98 - 313 dragons).}

float t0
int ticks
float lastX
float lastY
float lastZ
int still      ; ticks without moving while flying
int stage      ; 0 watching, 1 AttackEnd sent, 2 FlyStartCruise sent, 3 both sent
int freezes
float holdX
float holdY
float holdZ
int holds
float lastHold
bool hasFlown
int landedTicks
int walkMoves
int WALK_MOVES_MAX = 0   ; the walk check's player moves per run (0: off)
float backX
float backY
float backZ
float walkZ
float walkT
float stepX
float stepY
int steps

Function SendEvent(int offset, string name)
	Idle i = Game.GetFormFromFile(0x800 + offset, "S2SProbe.esm") as Idle
	if !i
		Log("freeze check: no IDLE " + name + " in S2SProbe.esm")
		return
	endif
	Log("freeze check: send " + name + " after " + (still / 4.0) + " s still, PlayIdle " + PlayIdle(i))
EndFunction

Function FreezeCheck()
	float nx = GetPositionX()
	float ny = GetPositionY()
	float nz = GetPositionZ()
	bool moved = Math.Abs(nx - lastX) + Math.Abs(ny - lastY) + Math.Abs(nz - lastZ) > 0.01
	lastX = nx
	lastY = ny
	lastZ = nz
	if moved || GetFlyingState() == 0
		if stage > 0 && moved
			Log("freeze check: moving again after " + (still / 4.0) + " s still (stage " + stage + ")")
		endif
		still = 0
		stage = 0
		return
	endif
	still += 1
	if still == 12
		freezes += 1
		Log("freeze check: freeze " + freezes + " at " + nx + " " + ny + " " + nz + " combat " + GetCombatState())
		stage = 1
		SendEvent(0, "AttackEnd")
	elseif still == 32 && stage == 1
		stage = 2
		SendEvent(1, "FlyStartCruise")
	elseif still == 52 && stage == 2
		stage = 3
		Log("freeze check: still stuck 5 s after FlyStartCruise")
	endif
EndFunction

string[] Function Events()
	string[] e = new string[30]
	e[0] = "FireSingleStart_Mouth1"
	e[1] = "WeaponFire"
	e[2] = "WeaponFireEnd"
	e[3] = "weaponSwing"
	e[4] = "WeaponSwing"
	e[5] = "HitFrame"
	e[6] = "preHitFrame"
	e[7] = "attackStart"
	e[8] = "AttackStart"
	e[9] = "attackStop"
	e[10] = "FireSingle_Mouth1"
	e[11] = "MeleeAttackPower01"
	e[12] = "MeleeAttack_Head01"
	e[13] = "MeleeAttack_Claw01"
	e[14] = "staggerStart"
	e[15] = "TakeOff"
	e[16] = "Land"
	e[17] = "FlyStart"
	e[18] = "FlyStop"
	e[19] = "GraphDeleting"
	e[20] = "RangedCombatStart"
	e[21] = "WeaponDraw"
	e[22] = "weaponDraw"
	e[23] = "Unequip"
	e[24] = "FlightTakeOff"
	e[25] = "FlightCruising"
	e[26] = "FlightHovering"
	e[27] = "FlightLanding"
	e[28] = "FlightPerching"
	e[29] = "FlightAction"
	return e
EndFunction

Function Log(string msg)
	Debug.Trace("S2SProbe " + (Utility.GetCurrentRealTime() - t0) + " " + msg)
EndFunction

Function RegisterAll()
	string[] e = Events()
	string ok = ""
	string no = ""
	int i = 0
	while i < e.Length
		if RegisterForAnimationEvent(self, e[i])
			ok += e[i] + " "
		else
			no += e[i] + " "
		endif
		i += 1
	endwhile
	; the state tags of a creature_build --state-tags build: S2SSt0, S2SSt1 ... (its report maps each to a state)
	int st = 0
	int stOk = 0
	while st < 400
		if RegisterForAnimationEvent(self, "S2SSt" + st)
			stOk += 1
		endif
		st += 1
	endwhile
	Log("registered: " + ok + "| refused: " + no + "| state tags " + stOk)
EndFunction

Event OnInit()
	t0 = Utility.GetCurrentRealTime()
	Log("init " + self)
	Actor p = Game.GetPlayer()
	Actor first = p.GetLinkedRef() as Actor
	if first && first != self && !first.IsDead()
		Log("extra spawn: " + first + " is already probed, deleting " + self)
		Disable()
		Delete()
		return
	endif
	p.SetLinkedRef(self)
	holdX = p.GetPositionX()
	holdY = p.GetPositionY()
	holdZ = p.GetPositionZ()
	Log("player hold: at " + holdX + " " + holdY + " " + holdZ + " for 15 s")
	StartTimer(0.25, 1)
	StartTimer(0.05, 2)
EndEvent

Function HoldPlayer()
	Actor p = Game.GetPlayer()
	float pz = p.GetPositionZ()
	if pz < holdZ - 0.3
		p.SetPosition(holdX, holdY, holdZ)
		holds += 1
		lastHold = Utility.GetCurrentRealTime() - t0
		if holds == 1 || holds % 20 == 0
			Log("player hold: put back from z " + pz + " (" + holds + " so far)")
		endif
	endif
	if Utility.GetCurrentRealTime() - t0 < 15.0
		StartTimer(0.05, 2)
	else
		Log("player hold: done, " + holds + " put-backs, the last at " + lastHold + " s, player z now " + p.GetPositionZ())
	endif
EndFunction

Function WalkCheck(Actor p)
	if GetFlyingState() != 0
		hasFlown = true
		landedTicks = 0
		return
	endif
	if !hasFlown || walkMoves >= WALK_MOVES_MAX || IsDead()
		return
	endif
	landedTicks += 1
	if landedTicks != 12
		return
	endif
	float d = GetDistance(p)
	if d >= 25.0
		Log("walk check: landed " + d + " m from the player, not moved")
		return
	endif
	float dx = p.GetPositionX() - GetPositionX()
	float dy = p.GetPositionY() - GetPositionY()
	float flat = Math.sqrt(dx * dx + dy * dy)
	if flat < 0.5
		dx = 1.0
		dy = 0.0
		flat = 1.0
	endif
	float k = 40.0 / flat
	backX = p.GetPositionX()
	backY = p.GetPositionY()
	backZ = p.GetPositionZ()
	walkZ = backZ + 0.5
	; from where the player stands to 40 m from the creature, in 20 steps
	stepX = (GetPositionX() + dx * k - backX) / 20.0
	stepY = (GetPositionY() + dy * k - backY) / 20.0
	steps = 0
	walkT = Utility.GetCurrentRealTime()
	walkMoves += 1
	Log("walk check " + walkMoves + ": moving the player from " + d + " m to 40 m from the landed creature in 20 steps")
	StartTimer(0.05, 3)
EndFunction

Function WalkGuard()
	Actor p = Game.GetPlayer()
	if steps < 20
		steps += 1
		p.SetPosition(backX + stepX * steps, backY + stepY * steps, p.GetPositionZ() + 0.5)
		if steps == 20
			walkZ = p.GetPositionZ()
			walkT = Utility.GetCurrentRealTime()
			Log("walk check " + walkMoves + ": player now " + GetDistance(p) + " m from the creature, at " + p.GetPositionX() + " " + p.GetPositionY() + " " + p.GetPositionZ())
		endif
		StartTimer(0.05, 3)
		return
	endif
	if p.GetPositionZ() < walkZ - 25.0
		Log("walk check: player fell to z " + p.GetPositionZ() + ", put back at " + backX + " " + backY + " " + backZ)
		p.SetPosition(backX, backY, backZ)
		return
	endif
	if Utility.GetCurrentRealTime() - walkT < 4.0
		StartTimer(0.05, 3)
	endif
EndFunction

Event OnLoad()
	Actor p = Game.GetPlayer()
	Log("load 3D=" + Is3DLoaded() + " world " + GetWorldSpace() + " cell " + GetParentCell() + " player " + p.GetPositionX() + " " + p.GetPositionY() + " " + p.GetPositionZ() + " player canfly " + p.CanFlyHere())
	RegisterAll()
EndEvent

Event OnUnload()
	Log("unload")
EndEvent

Event OnTimer(int aiTimerID)
	if aiTimerID == 2
		HoldPlayer()
		return
	endif
	if aiTimerID == 3
		WalkGuard()
		return
	endif
	Actor p = Game.GetPlayer()
	ticks += 1
	Log("pos " + GetPositionX() + " " + GetPositionY() + " " + GetPositionZ() + " dist " + GetDistance(p) + " up " + (GetPositionZ() - p.GetPositionZ()) + " fly " + IsFlying() + " combat " + GetCombatState() + " target " + GetCombatTarget() + " 3D " + Is3DLoaded() + " speed " + GetAnimationVariableFloat("Speed") + " fstate " + GetFlyingState() + " allowed " + IsAllowedToFly() + " canfly " + CanFlyHere())
	if ticks % 40 == 0
		RegisterAll()
	endif
	FreezeCheck()
	WalkCheck(p)
	if !IsDead()
		StartTimer(0.25, 1)
	endif
EndEvent

Event OnAnimationEvent(ObjectReference akSource, string asEventName)
	Log("anim " + asEventName)
	RegisterForAnimationEvent(self, asEventName)
EndEvent

Event OnCombatStateChanged(ObjectReference akTarget, int aeCombatState)
	Log("combat " + aeCombatState + " " + akTarget)
EndEvent

Event OnDeath(ObjectReference akKiller)
	Log("death")
EndEvent
