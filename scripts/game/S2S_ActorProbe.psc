Scriptname S2S_ActorProbe extends Actor
{In-game test probe (scripts/game/actor_probe.py): logs what a creature does to the Papyrus log, lines "S2SProbe ...".
Every 0.25 s: real time, position, distance and height to the player, flying, combat state and target, 3D loaded.
Every animation event in EVENTS the graph sends (re-registered after each one), and combat state changes.}

float t0
int ticks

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
	Log("registered: " + ok + "| refused: " + no)
EndFunction

Event OnInit()
	t0 = Utility.GetCurrentRealTime()
	Log("init " + self)
	StartTimer(0.25, 1)
	StartTimer(6.0, 2)
EndEvent

Event OnLoad()
	Actor p = Game.GetPlayer()
	Log("load 3D=" + Is3DLoaded() + " world " + GetWorldSpace() + " cell " + GetParentCell() + " player " + p.GetPositionX() + " " + p.GetPositionY() + " " + p.GetPositionZ() + " player canfly " + p.CanFlyHere())
	RegisterAll()
EndEvent

Event OnUnload()
	Log("unload")
EndEvent

Event OnTimer(int aiTimerID)
	Actor p = Game.GetPlayer()
	if aiTimerID == 2
		; 6 s in: ask the creature to move to the player itself (the same path request its AI would make), so a creature
		; that stands still shows whether it cannot move or is never asked to (docs/spikes/dragon-flight.md, agent J)
		Log("path to player: start, fly state " + GetFlyingState())
		int r = PathToReference(p, 1.0, 1.0, 10.0)
		Log("path to player: result " + r + " at " + GetPositionX() + " " + GetPositionY() + " " + GetPositionZ() + " dist " + GetDistance(p))
		return
	endif
	ticks += 1
	Log("pos " + GetPositionX() + " " + GetPositionY() + " " + GetPositionZ() + " dist " + GetDistance(p) + " up " + (GetPositionZ() - p.GetPositionZ()) + " fly " + IsFlying() + " combat " + GetCombatState() + " target " + GetCombatTarget() + " 3D " + Is3DLoaded() + " speed " + GetAnimationVariableFloat("Speed") + " fstate " + GetFlyingState() + " allowed " + IsAllowedToFly() + " canfly " + CanFlyHere())
	if ticks % 40 == 0
		RegisterAll()
	endif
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
