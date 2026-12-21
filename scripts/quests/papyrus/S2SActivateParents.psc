ScriptName Skyrim:S2SActivateParents extends ObjectReference
{Skyrim's activate parents (XAPR), which Starfield does not have: when one of Parents is activated, this object is
activated after that parent's delay. Written by fo4sf.questobjects.}

ObjectReference[] Property Parents Auto Const
Float[] Property Delays Auto Const

Event OnInit()
	Listen()
EndEvent

Event OnLoad()
	Listen()
EndEvent

Function Listen()
	Int i = 0
	While i < Parents.Length
		If Parents[i]
			RegisterForRemoteEvent(Parents[i], "OnActivate")
		EndIf
		i += 1
	EndWhile
EndFunction

Event ObjectReference.OnActivate(ObjectReference akSender, ObjectReference akActionRef)
	Int i = Parents.Find(akSender)
	If i >= 0 && Delays[i] > 0.0
		Utility.Wait(Delays[i])
	EndIf
	Activate(akSender)
EndEvent
