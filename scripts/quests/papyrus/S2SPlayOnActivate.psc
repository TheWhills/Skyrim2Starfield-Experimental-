ScriptName Skyrim:S2SPlayOnActivate extends ObjectReference
{A lever Skyrim keeps as furniture: the person using it moves it there. Here it moves by itself when activated.
Written by fo4sf.questobjects.}

String Property Animation Auto Const

Event OnActivate(ObjectReference akActionRef)
	PlayAnimation(Skyrim:Compat.Anim(Animation))
EndEvent
